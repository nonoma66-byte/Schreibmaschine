from __future__ import annotations

import math
import re
import time
import traceback
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import quote, quote_plus

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QTextEdit, QWidget

from core.document_analyzer import DocumentAnalyzer
from core.pagination import PageProfile, PaginationStats, compute_pagination
from core.sound import TypewriterSound
from core.themes import BUILTIN_THEMES, Theme, get_app_root, resolve_theme_asset
from core.typography import PROFILES, TypographyEngine, TypographyProfile
from ui.capsule_manager import CapsuleManager
from ui.highlighter import DjotHighlighter
from ui.hover_preview import (
    HoverPreviewPopup,
    TypstSvgPreviewCache,
    detect_element_at,
    find_footnote_definition_pos,
    find_footnote_definition_text,
    resolve_image_file,
)

try:
    from PySide6.QtSvg import QSvgRenderer
except ImportError:
    QSvgRenderer = None  # type: ignore[assignment]

try:
    from core.spellchecker import SpellChecker
except ImportError:
    SpellChecker = None  # type: ignore[assignment]

try:
    from core.completer import GhostwriterCompleter
except ImportError:
    GhostwriterCompleter = None  # type: ignore[assignment]


KEY_ARC_POSITIONS: dict[str, float] = {
    "1": -0.95, "q": -0.90, "a": -0.85, "y": -0.80, "<": -0.92,
    "2": -0.75, "w": -0.72, "s": -0.68, "x": -0.64,
    "3": -0.55, "e": -0.52, "d": -0.48, "c": -0.44,
    "4": -0.35, "r": -0.32, "f": -0.28, "v": -0.24,
    "5": -0.15, "t": -0.12, "g": -0.08, "b": -0.04,
    "6":  0.05, "z":  0.08, "h":  0.12, "n":  0.16,
    "7":  0.25, "u":  0.28, "j":  0.32, "m":  0.36,
    "8":  0.45, "i":  0.48, "k":  0.52, ",":  0.56,
    "9":  0.65, "o":  0.68, "l":  0.72, ".":  0.76,
    "0":  0.82, "p":  0.85, "ö":  0.88, "-":  0.90,
    "ß":  0.92, "ü":  0.94, "ä":  0.96, "+":  0.95,
}

_WORD_TOKEN_RE = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ]{3,}$")


@dataclass
class TypebarStrike:
    char: str
    start_x: float
    start_y: float
    target_x: float
    target_y: float
    created_at: float
    duration_s: float = 0.125


class FixedTypewriterOverlay(QWidget):
    """Fest in der App verankertes Mechanik-Overlay (V4: Caching, Stile & Plugin-Renderer)."""

    def __init__(self, editor: TypewriterEditor):
        super().__init__(editor)
        self.editor = editor
        self.show_ruler = True
        self.show_typebars = True
        self.opacity_factor = 0.85

        self.strikes: list[TypebarStrike] = []
        self.carriage_flash_until: float = 0.0

        # Pixmap-Caches (Chassis & optionale Typenhebel-Grafik)
        self._chassis_source: QPixmap | None = None
        self._chassis_cache_key: tuple[int, int] = (0, 0)
        self._chassis_scaled: QPixmap | None = None
        self._typebar_pixmap: QPixmap | None = None

        # Plugin-Brücke für eigene Typenhebel-/Effekt-Renderer (z. B. Daisy Wheel)
        self._custom_typebar_renderers: dict[str, Callable] = {}

        self.reload_theme_assets(editor.theme)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

        self.sync_geometry()
        self.show()

    # ------------------------------------------------------------------
    # Plugin-Renderer-API (A2.2)
    # ------------------------------------------------------------------
    def register_typebar_renderer(self, style_name: str, draw_fn: Callable):
        if style_name and callable(draw_fn):
            self._custom_typebar_renderers[style_name] = draw_fn

    def clear_plugin_typebar_renderers(self):
        self._custom_typebar_renderers.clear()

    # ------------------------------------------------------------------
    # Theme-Assets & Pixmap-Caching (A3)
    # ------------------------------------------------------------------
    def reload_theme_assets(self, theme: Theme):
        """Lädt Chassis- und Typenhebel-Grafiken einmalig beim Theme-Wechsel."""
        self._chassis_cache_key = (0, 0)
        self._chassis_scaled = None
        self._chassis_source = self._load_chassis_image(theme)
        self._typebar_pixmap = self._load_typebar_image(theme)
        self.update()

    def _load_chassis_image(self, theme: Theme) -> QPixmap | None:
        """Lädt das Theme-Chassis (oder Standard-typenwerk.png/.jpg) Nuitka-sicher."""
        img_path: Path | None = None
        chassis_ref = str(getattr(theme, "chassis_image", "") or "").strip()

        if chassis_ref.lower() in ("none", "off", "aus"):
            return None

        if chassis_ref:
            img_path = resolve_theme_asset(chassis_ref, subdirs=("", "chassis", "images"))

        if img_path is None:
            root = get_app_root()
            for d in (root / "assets", root):
                for name in ("typenwerk.png", "typenwerk.jpg", "typenwerk.jpeg"):
                    cand = d / name
                    if cand.exists() and cand.is_file():
                        img_path = cand
                        break
                if img_path is not None:
                    break

        if img_path is None:
            return None

        img = QImage(str(img_path))
        if img.isNull():
            return None

        if img.width() > 1000:
            img = img.scaledToWidth(1000, Qt.TransformationMode.SmoothTransformation)
        img = img.convertToFormat(QImage.Format.Format_ARGB32)

        # Nur bei Bildern ohne echte Transparenz (z. B. JPG) den weißen oberen Rand freistellen
        if img_path.suffix.lower() in (".jpg", ".jpeg"):
            w, h = img.width(), img.height()
            for x in range(w):
                for y in range(h):
                    c = img.pixelColor(x, y)
                    if c.alpha() == 0:
                        continue
                    if c.red() >= 235 and c.green() >= 235 and c.blue() >= 235:
                        img.setPixelColor(x, y, QColor(0, 0, 0, 0))
                    else:
                        for k, alpha_cap in enumerate((110, 205)):
                            ny = y + k
                            if ny < h:
                                nc = img.pixelColor(x, ny)
                                nc.setAlpha(min(nc.alpha(), alpha_cap))
                                img.setPixelColor(x, ny, nc)
                        break

        return QPixmap.fromImage(img)

    def _load_typebar_image(self, theme: Theme) -> QPixmap | None:
        """Lädt eine freigestellte Typenhebel-Grafik (PNG oder SVG) einmalig in ein QPixmap."""
        tb_ref = str(getattr(theme, "typebar_image", "") or "").strip()
        if not tb_ref or tb_ref.lower() in ("none", "off"):
            return None

        tb_path = resolve_theme_asset(tb_ref, subdirs=("", "typebars", "images"))
        if tb_path is None:
            return None

        if tb_path.suffix.lower() == ".svg" and QSvgRenderer is not None:
            renderer = QSvgRenderer(str(tb_path))
            if renderer.isValid():
                default_sz = renderer.defaultSize()
                if default_sz.isEmpty():
                    default_sz = QSize(120, 960)
                pm = QPixmap(default_sz)
                pm.fill(Qt.GlobalColor.transparent)
                p = QPainter(pm)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                renderer.render(p)
                p.end()
                return pm

        pm = QPixmap(str(tb_path))
        return None if pm.isNull() else pm

    def sync_geometry(self):
        self.setGeometry(self.editor.viewport().geometry())
        self.raise_()

    def trigger_strike(self, char: str):
        if not self.show_typebars or not self.editor.typewriter_mode:
            return

        c_rect = self.editor.cursorRect()
        target_x = float(c_rect.left() + max(3, c_rect.width() // 2))
        target_y = float(self.editor.fixed_line_y - max(8, c_rect.height() // 2))

        w = float(self.width())
        h = float(self.height())

        arc_pos = KEY_ARC_POSITIONS.get(char.lower())
        if arc_pos is None:
            arc_pos = ((ord(char) % 19) - 9) / 9.5

        basket_rx = 75.0
        cx = w * 0.5
        start_x = cx + arc_pos * basket_rx
        start_y = h - 18.0 - (1.0 - arc_pos * arc_pos) * 18.0

        self.strikes.append(
            TypebarStrike(
                char=char,
                start_x=start_x,
                start_y=start_y,
                target_x=target_x,
                target_y=target_y,
                created_at=time.perf_counter(),
            )
        )

        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def trigger_carriage_return(self):
        if not self.editor.typewriter_mode or not self.show_ruler:
            return
        self.carriage_flash_until = time.perf_counter() + 0.18
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def _tick(self):
        now = time.perf_counter()
        self.strikes = [s for s in self.strikes if (now - s.created_at) < s.duration_s]
        if not self.strikes and now >= self.carriage_flash_until:
            self._timer.stop()
        self.update()

    def paintEvent(self, event):
        if not self.editor.typewriter_mode:
            return
        if not self.show_ruler and not self.show_typebars:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        now = time.perf_counter()

        if self.show_typebars:
            self._draw_typebasket_or_image(painter)

        if self.show_ruler:
            self._draw_fixed_ruler(painter, now)

        if self.show_typebars:
            self._draw_strikes(painter, now)

        painter.end()

    def _draw_fixed_ruler(self, painter: QPainter, now: float):
        y_top = float(self.editor.fixed_line_y)
        ruler_h = 13.0
        alpha = self.opacity_factor

        paper_left, paper_w = self.editor.paper_horizontal_bounds()
        bar_left = max(12.0, paper_left - 18.0)
        bar_w = min(float(self.width()) - 24.0, paper_w + 36.0)

        shadow = QLinearGradient(0, y_top + ruler_h, 0, y_top + ruler_h + 6)
        shadow.setColorAt(0.0, QColor(45, 40, 32, int(38 * alpha)))
        shadow.setColorAt(1.0, QColor(45, 40, 32, 0))
        painter.fillRect(QRectF(bar_left, y_top + ruler_h, bar_w, 6), shadow)

        bar_grad = QLinearGradient(0, y_top, 0, y_top + ruler_h)
        if now < self.carriage_flash_until:
            bar_grad.setColorAt(0.0, QColor(220, 200, 165, int(120 * alpha)))
            bar_grad.setColorAt(1.0, QColor(190, 170, 140, int(95 * alpha)))
        else:
            bar_grad.setColorAt(0.0, QColor(210, 204, 192, int(90 * alpha)))
            bar_grad.setColorAt(1.0, QColor(180, 174, 162, int(65 * alpha)))

        painter.fillRect(QRectF(bar_left, y_top, bar_w, ruler_h), bar_grad)

        painter.setPen(QPen(QColor(125, 118, 106, int(175 * alpha)), 1.0))
        painter.drawLine(QPointF(bar_left, y_top), QPointF(bar_left + bar_w, y_top))
        painter.setPen(QPen(QColor(105, 98, 86, int(150 * alpha)), 1.0))
        painter.drawLine(
            QPointF(bar_left, y_top + ruler_h),
            QPointF(bar_left + bar_w, y_top + ruler_h),
        )

        text_left = paper_left + self.editor.PAPER_TEXT_PADDING
        text_right = paper_left + paper_w - self.editor.PAPER_TEXT_PADDING
        char_w = max(6.0, float(self.editor.fontMetrics().horizontalAdvance("M")))

        painter.setPen(QPen(QColor(92, 86, 78, int(160 * alpha)), 1.0))
        painter.setFont(QFont("Courier New", 7))

        col = 0
        x = text_left
        while x <= text_right + 1.0 and col <= self.editor.TARGET_CHARS_PER_LINE:
            if col % 10 == 0 and col > 0:
                painter.drawLine(QPointF(x, y_top + 1), QPointF(x, y_top + 6))
                painter.drawText(
                    QRectF(x - 10, y_top + 4, 20, 9),
                    Qt.AlignmentFlag.AlignCenter,
                    str(col),
                )
            elif col % 5 == 0:
                painter.drawLine(QPointF(x, y_top + 1), QPointF(x, y_top + 5))
            else:
                painter.drawLine(QPointF(x, y_top + 1), QPointF(x, y_top + 3))
            x += char_w
            col += 1

        c_rect = self.editor.cursorRect()
        cx = float(c_rect.left() + max(2, c_rect.width() // 2))
        fork = QPainterPath()
        fork.moveTo(cx - 7.5, y_top + ruler_h)
        fork.lineTo(cx - 4.5, y_top - 2.0)
        fork.lineTo(cx - 2.0, y_top - 2.0)
        fork.lineTo(cx - 2.0, y_top + 3.0)
        fork.lineTo(cx + 2.0, y_top + 3.0)
        fork.lineTo(cx + 2.0, y_top - 2.0)
        fork.lineTo(cx + 4.5, y_top - 2.0)
        fork.lineTo(cx + 7.5, y_top + ruler_h)
        fork.closeSubpath()

        painter.setBrush(QBrush(QColor(68, 64, 59, int(215 * alpha))))
        painter.setPen(QPen(QColor(38, 35, 32, int(230 * alpha)), 1.0))
        painter.drawPath(fork)

        accent = QColor(getattr(self.editor.theme, "ribbon_accent", "#A8342E"))
        accent.setAlpha(int(205 * alpha))
        painter.setPen(QPen(accent, 2.0))
        painter.drawLine(QPointF(cx - 2.0, y_top + 1.0), QPointF(cx + 2.0, y_top + 1.0))

    def _draw_typebasket_or_image(self, painter: QPainter):
        w = float(self.width())
        h = float(self.height())
        lower_h = max(90.0, h - self.editor.fixed_line_y - 10.0)

        if self._chassis_source is not None and not self._chassis_source.isNull():
            target_w = max(1, int(min(w * 0.96, self.editor.paper_width() + 260)))
            target_h = max(1, int(lower_h * 1.56))
            cache_key = (target_w, target_h)
            if self._chassis_scaled is None or self._chassis_cache_key != cache_key:
                self._chassis_scaled = self._chassis_source.scaled(
                    target_w,
                    target_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._chassis_cache_key = cache_key

            painter.save()
            painter.setOpacity(self.opacity_factor)
            x = int((w - self._chassis_scaled.width()) * 0.5)
            y = int(h - self._chassis_scaled.height() + 4)
            painter.drawPixmap(x, y, self._chassis_scaled)
            painter.restore()
            return

        alpha = self.opacity_factor * 0.62
        basket_rx = min(self.editor.paper_width() * 0.48, 360.0)
        cx = w * 0.5

        pen_rest = QPen(QColor(78, 74, 68, int(85 * alpha)), 2.0)
        painter.setPen(pen_rest)
        for i in range(-12, 13):
            t = i / 12.0
            x_base = cx + t * basket_rx
            y_base = h + 18.0 - (1.0 - t * t) * 22.0
            angle = math.atan2(-120.0, -t * basket_rx * 0.35)
            x_tip = x_base + math.cos(angle) * 26.0
            y_tip = y_base + math.sin(angle) * 26.0
            painter.drawLine(QPointF(x_base, y_base), QPointF(x_tip, y_tip))

        arc_path = QPainterPath()
        arc_path.moveTo(cx - basket_rx, h + 14)
        arc_path.quadTo(cx, h - 22, cx + basket_rx, h + 14)
        painter.setPen(QPen(QColor(68, 64, 58, int(125 * alpha)), 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(arc_path)

    def _draw_strikes(self, painter: QPainter, now: float):
        theme = self.editor.theme
        style = str(getattr(theme, "typebar_style", "classic") or "classic").strip().lower()
        custom_fn = self._custom_typebar_renderers.get(style)

        painter.setFont(QFont("Courier New", 9, QFont.Weight.Bold))

        for strike in self.strikes:
            progress = (now - strike.created_at) / strike.duration_s
            if progress < 0.0 or progress > 1.0:
                continue

            if progress < 0.38:
                u = progress / 0.38
                extend = 1.0 - (1.0 - u) ** 3
                impact = 0.0
            elif progress < 0.50:
                extend = 1.0
                impact = 1.0 - (progress - 0.38) / 0.12
            else:
                u = (progress - 0.50) / 0.50
                extend = 1.0 - (u ** 2)
                impact = 0.0

            fade = min(1.0, (1.0 - progress) * 2.2)
            alpha = self.opacity_factor * fade

            # 1. Plugin-Renderer hat immer Vorrang (z. B. Daisy Wheel)
            if custom_fn is not None:
                try:
                    painter.save()
                    custom_fn(painter, strike, progress, extend, impact, alpha, self)
                    painter.restore()
                    continue
                except Exception:
                    painter.restore()
                    traceback.print_exc()

            # 2. Eingebaute Stile: Laser, Bild (PNG/SVG), Messing, Klassik
            if style == "laser":
                self._draw_laser_strike(painter, strike, extend, impact, alpha)
            elif (style == "image" or self._typebar_pixmap is not None) and self._typebar_pixmap is not None:
                self._draw_image_strike(painter, strike, extend, impact, alpha)
            elif style == "brass":
                self._draw_vector_strike(painter, strike, extend, impact, alpha, brass=True)
            else:
                self._draw_vector_strike(painter, strike, extend, impact, alpha, brass=False)

    def _draw_vector_strike(
        self,
        painter: QPainter,
        strike: TypebarStrike,
        extend: float,
        impact: float,
        alpha: float,
        brass: bool = False,
    ):
        tip_x = strike.start_x + (strike.target_x - strike.start_x) * extend
        tip_y = strike.start_y + (strike.target_y - strike.start_y) * extend

        mid_x = (strike.start_x + tip_x) * 0.5
        mid_y = (strike.start_y + tip_y) * 0.5 + 14.0 * (1.0 - extend)

        lever = QPainterPath()
        lever.moveTo(strike.start_x, strike.start_y)
        lever.quadTo(mid_x, mid_y, tip_x, tip_y)

        if brass:
            body_col = QColor(148, 108, 46, int(210 * alpha))
            hi_col = QColor(232, 198, 128, int(175 * alpha))
            slug_fill = QColor(122, 86, 36, int(225 * alpha))
            slug_border = QColor(72, 48, 18, int(235 * alpha))
            char_col = QColor(255, 244, 214, int(235 * alpha))
            ring_col = QColor(208, 162, 82, int(115 * impact * self.opacity_factor))
        else:
            body_col = QColor(58, 55, 51, int(195 * alpha))
            hi_col = QColor(168, 162, 154, int(130 * alpha))
            slug_fill = QColor(48, 45, 42, int(215 * alpha))
            slug_border = QColor(25, 23, 21, int(230 * alpha))
            char_col = QColor(235, 230, 220, int(225 * alpha))
            ring_col = QColor(45, 42, 38, int(90 * impact * self.opacity_factor))

        painter.setPen(
            QPen(QColor(35, 32, 28, int(45 * alpha)), 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawPath(lever.translated(2.0, 2.0))

        painter.setPen(QPen(body_col, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(lever)

        painter.setPen(QPen(hi_col, 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(lever)

        slug_rect = QRectF(tip_x - 6.5, tip_y - 8.5, 13.0, 15.0)
        painter.setBrush(QBrush(slug_fill))
        painter.setPen(QPen(slug_border, 1.0))
        painter.drawRoundedRect(slug_rect, 2.5, 2.5)

        painter.setPen(char_col)
        painter.drawText(slug_rect, Qt.AlignmentFlag.AlignCenter, strike.char)

        if impact > 0.0:
            ring_r = 4.0 + (1.0 - impact) * 9.0
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring_col, 1.5))
            painter.drawEllipse(QPointF(strike.target_x, strike.target_y), ring_r, ring_r)

    def _draw_laser_strike(
        self,
        painter: QPainter,
        strike: TypebarStrike,
        extend: float,
        impact: float,
        alpha: float,
    ):
        """Sci-Fi-Laserstrahl: hauchdünner Kern + roter Glüh-Halo + Einschlagfunken."""
        beam_hex = str(getattr(self.editor.theme, "typebar_color", "") or "#FF2A4B")
        base_col = QColor(beam_hex)
        if not base_col.isValid():
            base_col = QColor("#FF2A4B")

        tip_x = strike.start_x + (strike.target_x - strike.start_x) * extend
        tip_y = strike.start_y + (strike.target_y - strike.start_y) * extend
        p0 = QPointF(strike.start_x, strike.start_y)
        p1 = QPointF(tip_x, tip_y)

        # Äußerer Glüh-Halo
        halo = QColor(base_col)
        halo.setAlpha(int(75 * alpha))
        painter.setPen(QPen(halo, 7.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(p0, p1)

        # Mittlerer Strahl
        mid = QColor(base_col)
        mid.setAlpha(int(205 * alpha))
        painter.setPen(QPen(mid, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(p0, p1)

        # Heller heißer Kern
        core = QColor(255, 232, 236, int(240 * alpha))
        painter.setPen(QPen(core, 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(p0, p1)

        # Glühpunkt an der Spitze / beim Einschlag
        glow_r = 3.5 + impact * 5.0
        painter.setPen(Qt.PenStyle.NoPen)
        glow_col = QColor(base_col)
        glow_col.setAlpha(int(165 * alpha))
        painter.setBrush(QBrush(glow_col))
        painter.drawEllipse(p1, glow_r, glow_r)

        if impact > 0.0:
            ring_r = 5.0 + (1.0 - impact) * 12.0
            ring_col = QColor(base_col)
            ring_col.setAlpha(int(170 * impact * self.opacity_factor))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring_col, 1.6))
            painter.drawEllipse(QPointF(strike.target_x, strike.target_y), ring_r, ring_r)

    def _draw_image_strike(
        self,
        painter: QPainter,
        strike: TypebarStrike,
        extend: float,
        impact: float,
        alpha: float,
    ):
        """Dreht und skaliert eine senkrechte Typenhebel-Grafik (Kopf oben, Stange unten)."""
        pm = self._typebar_pixmap
        if pm is None or pm.isNull():
            return

        tip_x = strike.start_x + (strike.target_x - strike.start_x) * extend
        tip_y = strike.start_y + (strike.target_y - strike.start_y) * extend
        dx = tip_x - strike.start_x
        dy = tip_y - strike.start_y
        length = math.hypot(dx, dy)
        if length < 4.0:
            return

        angle_deg = math.degrees(math.atan2(dy, dx)) + 90.0
        draw_w = max(14.0, (pm.width() / max(1, pm.height())) * length)
        head_pad = min(14.0, draw_w * 0.35)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setOpacity(alpha)
        painter.translate(strike.start_x, strike.start_y)
        painter.rotate(angle_deg)
        painter.drawPixmap(
            QRectF(-draw_w * 0.5, -length - head_pad, draw_w, length + head_pad),
            pm,
            QRectF(pm.rect()),
        )
        painter.restore()

        # Aktuelles Zeichen mittig auf dem Typenkopf einblenden
        style = str(getattr(self.editor.theme, "typebar_style", "classic") or "classic").strip().lower()
        slug_rect = QRectF(tip_x - 6.5, tip_y - 7.5, 13.0, 15.0)
        if style == "brass":
            painter.setPen(QColor(255, 238, 195, int(230 * alpha)))
            ring_base = QColor(198, 150, 72, int(115 * impact * self.opacity_factor))
        else:
            painter.setPen(QColor(240, 235, 225, int(225 * alpha)))
            ring_base = QColor(45, 42, 38, int(90 * impact * self.opacity_factor))
        painter.drawText(slug_rect, Qt.AlignmentFlag.AlignCenter, strike.char)

        if impact > 0.0:
            ring_r = 4.0 + (1.0 - impact) * 9.0
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring_base, 1.5))
            painter.drawEllipse(QPointF(strike.target_x, strike.target_y), ring_r, ring_r)


class TypewriterEditor(QTextEdit):
    """Ablenkungsarmer Djot-Editor mit 80-Zeichen-Papier, Zoom, Ghostwriter, Mechanik & Normseiten."""

    TARGET_CHARS_PER_LINE = 80
    PAPER_TEXT_PADDING = 56
    PAPER_HEAD_MARGIN = 52
    FIXED_LINE_RATIO = 0.76
    MIN_FONT_PT = 10
    MAX_FONT_PT = 24
    DEFAULT_FONT_PT = 14

    fontSizeChanged = Signal(int)
    elementActivated = Signal(str, dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = BUILTIN_THEMES["papier"]
        self.focus_mode = False
        self.typewriter_mode = True
        self._use_mono_font = True
        self.font_size_pt = self.DEFAULT_FONT_PT
        self._aligning = False
        self._updating_margins = False
        self.fixed_line_y = 480

        # Textur-Pinsel (werden nur beim Theme-Wechsel geladen)
        self._paper_texture_brush: QBrush | None = None
        self._desk_texture_brush: QBrush | None = None

        # Normseiten- & Brief-Trenner (2D.3)
        self.page_profile = PageProfile()
        self.show_page_breaks = True
        self._page_break_offsets: list[tuple[int, int]] = []

        # Rechtschreibung, Ghostwriter & HTML->Djot-Konverter (2C / 3A.3)
        self.spellchecker = SpellChecker() if SpellChecker is not None else None
        self.completer = GhostwriterCompleter() if GhostwriterCompleter is not None else None
        self.ghostwriter_enabled = True
        self._ghost_suffix = ""
        self._html_to_djot_fn = None

        # Plugin-Hooks & ExtraSelections
        self._plugin_context_menu_hooks: list = []
        self._plugin_highlights: dict[str, list] = {}
        self._focus_selections: list = []

        self.setAcceptRichText(False)
        self.typography = TypographyEngine(PROFILES["deutsch"])
        self.sound = TypewriterSound(self, enabled=False)

        try:
            self.highlighter = DjotHighlighter(
                self.document(), self.theme, spellchecker=self.spellchecker
            )
        except TypeError:
            self.highlighter = DjotHighlighter(self.document(), self.theme)

        self.overlay = FixedTypewriterOverlay(self)
        self.viewport().installEventFilter(self)

        self._apply_font()
        self.apply_theme(self.theme)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setCursorWidth(3)

        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self.textChanged.connect(self._on_text_changed)
        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)

        # Nativer Djot-Analyzer (Spec 005 — mit sicherem Fallback bei fehlendem djot_core)
        self.analyzer = DocumentAnalyzer(self)
        if hasattr(self.highlighter, "set_analyzer"):
            self.highlighter.set_analyzer(self.analyzer)
        self.capsule_manager = CapsuleManager(self, self.analyzer)

        # Interaktives Papier: Hover-Vorschau, Typst-SVG-Cache & Plugin-Hooks (Spec 005 3.2 / Spec 004 AP 1)
        self._plugin_manager = None
        self._base_dirs_provider: Callable[[], list[Path]] | None = None
        self._typst_exe_provider: Callable[[], str | None] | None = None
        self._hover_viewport_pos: QPointF | None = None
        self._hover_global_pos: QPoint | None = None
        self._hover_last_anchor: QPointF | None = None
        self._hover_popup = HoverPreviewPopup(self, theme=self.theme)
        self._typst_svg_cache = TypstSvgPreviewCache(
            typst_exe_resolver=self._resolve_typst_exe,
            templates_dir=get_app_root() / "assets" / "templates",
            parent=self,
        )
        self._typst_svg_cache.svgReady.connect(self._hover_popup.update_pending_svg)
        self._typst_svg_cache.svgFailed.connect(self._hover_popup.update_pending_error)
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(250)
        self._hover_timer.timeout.connect(self._trigger_hover_preview)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

    # ------------------------------------------------------------------
    # Plugin-Brücke für Mechanik-Renderer (A2.2)
    # ------------------------------------------------------------------
    def register_typebar_renderer(self, style_name: str, draw_fn: Callable):
        self.overlay.register_typebar_renderer(style_name, draw_fn)

    def clear_plugin_typebar_renderers(self):
        self.overlay.clear_plugin_typebar_renderers()

    # ------------------------------------------------------------------
    # Themes, Texturen, Sounds, Schrift & Zoom
    # ------------------------------------------------------------------
    @staticmethod
    def _load_texture_brush(ref: str, subdirs: tuple[str, ...]) -> QBrush | None:
        if not ref:
            return None
        path = resolve_theme_asset(ref, subdirs=subdirs)
        if path is None:
            return None
        pm = QPixmap(str(path))
        return None if pm.isNull() else QBrush(pm)

    def apply_theme(self, theme: Theme):
        self.theme = theme
        self.setStyleSheet(f"""
            QTextEdit {{
                background-color: {theme.desk_bg};
                color: {theme.text_fg};
                border: none;
                selection-background-color: {theme.selection_bg};
                selection-color: {theme.text_fg};
            }}
            QScrollBar:vertical {{
                background: {theme.desk_bg};
                width: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {theme.paper_border};
                border-radius: 4px;
                min-height: 28px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)

        # 1. Papier- & Schreibtisch-Texturen einmalig cachen
        paper_tex = str(getattr(theme, "paper_texture", "") or "").strip()
        desk_tex = str(getattr(theme, "desk_texture", "") or "").strip()
        self._paper_texture_brush = self._load_texture_brush(
            paper_tex, ("", "textures", "textures/paper", "paper")
        )
        self._desk_texture_brush = self._load_texture_brush(
            desk_tex, ("", "textures", "textures/desk", "desk")
        )

        # 2. Live-Soundwechsel pro Theme
        if hasattr(self.sound, "set_sounds"):
            s_key = str(getattr(theme, "sound_key", "") or "").strip()
            s_bell = str(getattr(theme, "sound_bell", "") or "").strip()
            kp = resolve_theme_asset(s_key, subdirs=("", "sounds")) if s_key else None
            bp = resolve_theme_asset(s_bell, subdirs=("", "sounds")) if s_bell else None
            self.sound.set_sounds(kp, bp)

        # 3. Overlay-Chassis & Typenhebel-Grafik aktualisieren
        if hasattr(self, "overlay"):
            self.overlay.reload_theme_assets(theme)

        self.highlighter.apply_theme(theme)
        if getattr(self, "_hover_popup", None) is not None:
            self._hover_popup.apply_theme(theme)
        if self.focus_mode:
            self._update_focus_dimming()
        self.viewport().update()

    def _apply_font(self):
        if self._use_mono_font:
            font = QFont("Courier Prime", self.font_size_pt)
            font.setStyleHint(QFont.StyleHint.Monospace)
        else:
            font = QFont("Georgia", self.font_size_pt)
            font.setStyleHint(QFont.StyleHint.Serif)
        self.setFont(font)
        self.document().setDefaultFont(font)
        if hasattr(self.highlighter, "refresh_font_scale"):
            self.highlighter.refresh_font_scale()
        self._update_document_margins()
        QTimer.singleShot(0, self._align_cursor_to_platen)
        self.viewport().update()
        self.overlay.update()

    def set_font_size(self, pt: int):
        clamped = max(self.MIN_FONT_PT, min(self.MAX_FONT_PT, pt))
        if clamped != self.font_size_pt:
            self.font_size_pt = clamped
            self._apply_font()
            self.fontSizeChanged.emit(self.font_size_pt)

    def zoom_in(self):
        self.set_font_size(self.font_size_pt + 1)

    def zoom_out(self):
        self.set_font_size(self.font_size_pt - 1)

    def reset_zoom(self):
        self.set_font_size(self.DEFAULT_FONT_PT)

    def set_mono_font(self, enabled: bool):
        self._use_mono_font = enabled
        self._apply_font()

    def set_ruler_visible(self, enabled: bool):
        self.overlay.show_ruler = enabled
        self.overlay.update()

    def set_typebars_visible(self, enabled: bool):
        self.overlay.show_typebars = enabled
        self.overlay.update()

    def set_sound_enabled(self, enabled: bool):
        self.sound.enabled = enabled

    def set_typography_profile(self, profile: TypographyProfile):
        self.typography.profile = profile

    # ------------------------------------------------------------------
    # Normseiten- & Brief-Pagination (2D.3)
    # ------------------------------------------------------------------
    def set_page_profile(self, profile: PageProfile):
        self.page_profile = profile
        self._recompute_page_breaks()
        self.viewport().update()

    def set_page_breaks_visible(self, enabled: bool):
        self.show_page_breaks = enabled
        self.viewport().update()

    def set_capsules_enabled(self, enabled: bool):
        if getattr(self, "capsule_manager", None) is not None:
            self.capsule_manager.set_enabled(enabled)

    def toggle_capsules_enabled(self) -> bool:
        if getattr(self, "capsule_manager", None) is not None:
            return self.capsule_manager.toggle_enabled()
        return False

    def toggle_capsule_at_cursor(self) -> bool | None:
        if getattr(self, "capsule_manager", None) is not None:
            return self.capsule_manager.toggle_at_cursor()
        return None

    # ------------------------------------------------------------------
    # Interaktives Papier: Hover-Provider & Element-Handler (Spec 005 3.2 / Spec 004 AP 1)
    # ------------------------------------------------------------------
    def set_plugin_manager(self, plugin_manager) -> None:
        """Injiziert den PluginManager für hover_providers, element_handlers & capsule_providers (Artikel 5)."""
        self._plugin_manager = plugin_manager
        if (
            plugin_manager is not None
            and hasattr(plugin_manager, "capsule_providers")
            and getattr(self, "capsule_manager", None) is not None
        ):
            self.capsule_manager.set_plugin_providers(plugin_manager.capsule_providers)

    def set_resource_resolvers(
        self,
        *,
        base_dirs_provider: Callable[[], list[Path]] | None = None,
        typst_exe_provider: Callable[[], str | None] | None = None,
    ) -> None:
        self._base_dirs_provider = base_dirs_provider
        self._typst_exe_provider = typst_exe_provider

    def _resolve_base_dirs(self) -> list[Path]:
        if callable(self._base_dirs_provider):
            try:
                return [Path(p) for p in self._base_dirs_provider() if p]
            except Exception:
                return []
        return []

    def _resolve_typst_exe(self) -> str | None:
        if callable(self._typst_exe_provider):
            try:
                return self._typst_exe_provider()
            except Exception:
                return None
        return None

    def hide_hover_preview(self) -> None:
        if getattr(self, "_hover_timer", None) is not None and self._hover_timer.isActive():
            self._hover_timer.stop()
        if getattr(self, "_hover_popup", None) is not None and self._hover_popup.isVisible():
            self._hover_popup.hide()

    def _detect_interactive_at(self, viewport_pos: QPointF):
        cap = (
            self.capsule_manager.capsule_at_point(viewport_pos)
            if getattr(self, "capsule_manager", None) is not None and self.capsule_manager.enabled
            else None
        )
        doc_pos = self.cursorForPosition(viewport_pos.toPoint()).position()
        return detect_element_at(self, doc_pos, capsule=cap)

    def trigger_hover_at(self, viewport_pos: QPointF, global_pos: QPoint | None = None) -> bool:
        """Zeigt die passende Hover-Vorschau an `viewport_pos` an. Gibt True bei Treffer zurück."""
        hit = self._detect_interactive_at(viewport_pos)
        if hit is None:
            self.hide_hover_preview()
            return False

        etype, info = hit
        gpos = global_pos if global_pos is not None else self.viewport().mapToGlobal(viewport_pos.toPoint())

        # 1. Plugin-Hover-Provider zuerst (API v2.1; bei 'div:<cls>' auch generisches 'div' prüfen)
        pm = self._plugin_manager
        if pm is not None and hasattr(pm, "hover_providers"):
            lookup_keys = [etype, "div"] if etype.startswith("div:") else [etype]
            for lkey in lookup_keys:
                for cb in pm.hover_providers.get(lkey, ()):
                    try:
                        res = cb(info)
                    except TypeError:
                        try:
                            res = cb(info.get("text", ""))
                        except Exception:
                            res = None
                    except Exception:
                        res = None
                    if isinstance(res, str) and res.strip():
                        self._hover_popup.show_html(res, gpos, hint="Doppelklick / Strg+Klick: Öffnen / Bearbeiten")
                        return True

        # 2. Eingebaute Standard-Vorschauen
        if etype in ("table", "raw_block") and info.get("attrs", {}).get("format", "").lower() == "typst":
            snippet = info.get("content", "")
            title = info["capsule"].label if info.get("capsule") is not None else "Typst-Vorschau"
            hint = "Doppelklick oder Strg+Umschalt+T: Bearbeiten"
            base_dirs = self._resolve_base_dirs()
            root_dir = base_dirs[0] if base_dirs else None
            svg_key, cached = self._typst_svg_cache.request_svg(snippet, root_dir=root_dir)
            if cached:
                if self._hover_popup.show_svg(cached, gpos, title=title, hint=hint):
                    return True
            self._hover_popup.show_svg_loading(svg_key, gpos, title=title, hint=hint)
            return True

        if etype == "image":
            url = info.get("attrs", {}).get("url", "")
            alt = info.get("content", "")
            img_file = resolve_image_file(url, self._resolve_base_dirs())
            title = f"🖼 {alt or Path(url).name}" if (alt or url) else "🖼 Bild"
            hint = f"{url} · Doppelklick / Strg+Klick: Bearbeiten" if url else "Doppelklick / Strg+Klick: Bearbeiten"
            if img_file is not None and self._hover_popup.show_image_file(img_file, gpos, title=title, hint=hint):
                return True
            self._hover_popup.show_html(
                f"<b>Pfad:</b> {url or '(unbekannt)'}",
                gpos,
                title=title,
                hint="Doppelklick / Strg+Klick: Bearbeiten",
            )
            return True

        if etype == "image_row":
            matches = re.findall(r"!\[([^\]]*)\]\(([^)\s]+)", info.get("text", ""))
            title = f"🖼 Bildreihe ({len(matches)} Bilder)"
            hint = "Doppelklick / Strg+Klick: Bildreihe bearbeiten"
            if matches:
                first_img = resolve_image_file(matches[0][1], self._resolve_base_dirs())
                if first_img is not None and self._hover_popup.show_image_file(first_img, gpos, title=title, hint=hint):
                    return True
            names = ", ".join(Path(u).name for _a, u in matches[:4]) if matches else "—"
            self._hover_popup.show_html(f"<b>Bilder:</b> {names}", gpos, title=title, hint=hint)
            return True

        if etype == "footnote":
            label = info.get("key", "")
            fn_text = find_footnote_definition_text(self.toPlainText(), label)
            body = fn_text if fn_text else "<i>Keine Fußnoten-Definition im Dokument gefunden.</i>"
            self._hover_popup.show_html(
                body,
                gpos,
                title=f"Fußnote [^{label}]",
                hint="Strg+Klick: Zur Definition springen",
            )
            return True

        if etype == "table":
            self._hover_popup.show_html(
                "Djot-Tabelle am Cursor.",
                gpos,
                title="⊞ Tabelle",
                hint="Strg+Klick oder Strg+Umschalt+T: Tabelleneditor öffnen",
            )
            return True

        return False

    def _trigger_hover_preview(self) -> None:
        if self._hover_viewport_pos is None:
            return
        self.trigger_hover_at(self._hover_viewport_pos, self._hover_global_pos)

    def activate_element_at(self, viewport_pos: QPointF, *, capsule=None) -> bool:
        """Löst Plugin-Element-Handler oder eingebaute Aktionen für das Element an `viewport_pos` aus."""
        self.hide_hover_preview()
        if capsule is not None:
            doc_pos = capsule.start_pos
            hit = detect_element_at(self, doc_pos, capsule=capsule)
        else:
            hit = self._detect_interactive_at(viewport_pos)
        if hit is None:
            return False

        etype, info = hit

        # 1. Plugin-Element-Handler zuerst (API v2.1; bei 'div:<cls>' auch generisches 'div' prüfen)
        pm = self._plugin_manager
        if pm is not None and hasattr(pm, "element_handlers"):
            lookup_keys = [etype, "div"] if etype.startswith("div:") else [etype]
            for lkey in lookup_keys:
                for cb in pm.element_handlers.get(lkey, ()):
                    try:
                        handled = cb(info)
                    except TypeError:
                        try:
                            handled = cb(info.get("text", ""))
                        except Exception:
                            handled = False
                    except Exception:
                        handled = False
                    if handled is not False:
                        return True

        # 2. Eingebauter Sprung für Fußnoten
        if etype == "footnote":
            target_pos = find_footnote_definition_pos(self.toPlainText(), info.get("key", ""))
            if target_pos is not None:
                cur = self.textCursor()
                cur.setPosition(target_pos)
                self.setTextCursor(cur)
                self.ensureCursorVisible()
                return True

        # 3. Generische Divs ohne registrierten Plugin-Handler:
        #    - auf gefalteter Plugin-Kapsel: freundlich aufklappen
        #    - im normalen Layout-Div (z. B. ::: zentriert): Klick nicht verschlucken
        if etype.startswith("div:"):
            if capsule is not None and capsule.folded and getattr(self, "capsule_manager", None) is not None:
                self.capsule_manager.toggle_capsule(capsule)
                return True
            return False

        # 4. Kern-Signal für MainWindow (z. B. TableEditorDialog)
        self.elementActivated.emit(etype, info)
        return True

    def get_pagination_stats(self) -> PaginationStats:
        stats = compute_pagination(
            self.toPlainText(),
            self.textCursor().position(),
            self.page_profile,
        )
        self._page_break_offsets = stats.break_offsets
        return stats

    def _recompute_page_breaks(self):
        stats = compute_pagination(
            self.toPlainText(),
            self.textCursor().position(),
            self.page_profile,
        )
        self._page_break_offsets = stats.break_offsets

    # ------------------------------------------------------------------
    # Rechtschreibung, Projektwörterbuch & Ghostwriter (2C)
    # ------------------------------------------------------------------
    def set_project_context(self, dict_path: Path, doc_paths: list[Path]):
        if self.spellchecker is not None:
            if hasattr(self.spellchecker, "set_project_dictionary"):
                self.spellchecker.set_project_dictionary(dict_path)
            elif hasattr(self.spellchecker, "load_project_dictionary"):
                self.spellchecker.load_project_dictionary(dict_path.parent)
        if self.completer is not None and hasattr(self.completer, "build_from_files"):
            self.completer.build_from_files(doc_paths, dict_path)
        self.highlighter.rehighlight()

    def set_spellcheck_enabled(self, enabled: bool):
        if hasattr(self.highlighter, "spellcheck_enabled"):
            self.highlighter.spellcheck_enabled = enabled
            self.highlighter.rehighlight()

    def set_spellcheck_language(self, lang: str):
        if self.spellchecker is not None:
            if hasattr(self.spellchecker, "set_default_language"):
                self.spellchecker.set_default_language(lang)
            elif hasattr(self.spellchecker, "set_language"):
                self.spellchecker.set_language(lang)
            self.highlighter.rehighlight()

    def set_ghostwriter_enabled(self, enabled: bool):
        self.ghostwriter_enabled = enabled
        if not enabled:
            self._ghost_suffix = ""
            self.viewport().update()

    def _update_ghostwriter(self):
        self._ghost_suffix = ""
        if not self.ghostwriter_enabled:
            return

        cursor = self.textCursor()
        if cursor.hasSelection():
            return

        block_text = cursor.block().text()
        col = cursor.positionInBlock()

        if col < len(block_text) and block_text[col].isalpha():
            return

        match = _WORD_TOKEN_RE.search(block_text[:col])
        if not match:
            return
        prefix = match.group(0)

        suggestion = ""
        if self.completer is not None:
            for method_name in ("suggest", "complete", "get_suggestion"):
                fn = getattr(self.completer, method_name, None)
                if callable(fn):
                    try:
                        res = fn(prefix)
                    except TypeError:
                        res = fn(prefix, self.toPlainText())
                    if isinstance(res, str) and res:
                        suggestion = res
                        break

        if not suggestion:
            prefix_low = prefix.lower()
            words = re.findall(r"[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ]{5,}", self.toPlainText())
            for w in words:
                if w.lower().startswith(prefix_low) and len(w) > len(prefix):
                    suggestion = w
                    break

        if suggestion:
            if suggestion.lower().startswith(prefix.lower()) and len(suggestion) > len(prefix):
                self._ghost_suffix = suggestion[len(prefix):]
            elif len(suggestion) > 0 and not suggestion.lower().startswith(prefix.lower()):
                self._ghost_suffix = suggestion

    # ------------------------------------------------------------------
    # Bereinigtes Einfügen aus der Zwischenablage (3A.3)
    # ------------------------------------------------------------------
    def set_html_to_djot_converter(self, fn):
        """Registriert eine Funktion (html_str -> djot_str) für bereinigtes Einfügen."""
        self._html_to_djot_fn = fn

    def paste_plain_text(self):
        """Fügt die Zwischenablage als reinen, unformatierten Text ein."""
        text = QApplication.clipboard().text()
        if text:
            self.textCursor().insertText(text)
            self._align_cursor_to_platen()
            self.setFocus()

    def paste_cleaned_djot(self):
        """Wandelt HTML aus der Zwischenablage via Pandoc sauber nach Djot um (Fallback: Reintext)."""
        mime = QApplication.clipboard().mimeData()
        if mime is None:
            return
        if mime.hasHtml() and callable(self._html_to_djot_fn):
            try:
                cleaned = self._html_to_djot_fn(mime.html())
                if cleaned:
                    self.textCursor().insertText(cleaned)
                    self._align_cursor_to_platen()
                    self.setFocus()
                    return
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "Bereinigtes Einfügen",
                    f"HTML konnte nicht mit Pandoc konvertiert werden:\n{exc}\n\nFüge stattdessen reinen Text ein.",
                )
        self.paste_plain_text()

    def paste_special_dialog(self):
        """Fragt bei HTML in der Zwischenablage kurz nach: 'Bereinigt als Djot' vs. 'Reiner Text'."""
        mime = QApplication.clipboard().mimeData()
        if mime is None:
            return
        if not mime.hasHtml() or not callable(self._html_to_djot_fn):
            self.paste_plain_text()
            return

        box = QMessageBox(self)
        box.setWindowTitle("Aus Zwischenablage einfügen")
        box.setText("Die Zwischenablage enthält formatierten Text (HTML).\nWie möchtest du ihn einfügen?")
        btn_djot = box.addButton("Bereinigt als Djot (Pandoc)", QMessageBox.ButtonRole.AcceptRole)
        btn_plain = box.addButton("Nur reiner Text", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_djot)
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_djot:
            self.paste_cleaned_djot()
        elif clicked == btn_plain:
            self.paste_plain_text()

    # ------------------------------------------------------------------
    # Papierlayout, Zeichnen & Mechanik-Ausrichtung
    # ------------------------------------------------------------------
    def toPlainText(self) -> str:
        """Erhält feste Leerzeichen (\\u00A0), die Qt's Standard-toPlainText() sonst in ' ' wandelt."""
        return self.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")

    def setPlainText(self, text: str):
        super().setPlainText(text)
        self._apply_line_spacing()
        self._recompute_page_breaks()
        if getattr(self, "analyzer", None) is not None:
            self.analyzer.reparse_now()
        if self.completer is not None and hasattr(self.completer, "update_document_text"):
            self.completer.update_document_text(text)
        QTimer.singleShot(10, self._align_cursor_to_platen)

    def _apply_line_spacing(self):
        doc = self.document()
        was_modified = doc.isModified()
        self.blockSignals(True)
        doc.blockSignals(True)
        try:
            cursor = self.textCursor()
            pos = cursor.position()
            cursor.select(QTextCursor.SelectionType.Document)
            fmt = QTextBlockFormat()
            fmt.setLineHeight(138.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            cursor.mergeBlockFormat(fmt)
            cursor.clearSelection()
            cursor.setPosition(pos)
            self.setTextCursor(cursor)
            doc.setModified(was_modified)
        finally:
            doc.blockSignals(False)
            self.blockSignals(False)

    def paper_width(self) -> float:
        """Berechnet die Papierbreite dynamisch für exakt 80 Zeichen bei aktueller Schriftgröße."""
        char_w = max(6.0, float(self.fontMetrics().horizontalAdvance("M")))
        desired_paper_w = char_w * self.TARGET_CHARS_PER_LINE + 2.0 * self.PAPER_TEXT_PADDING
        max_avail = max(360.0, float(self.viewport().width()) - 32.0)
        return min(max_avail, desired_paper_w)

    def paper_horizontal_bounds(self) -> tuple[float, float]:
        pw = self.paper_width()
        left = max(16.0, (float(self.viewport().width()) - pw) * 0.5)
        return left, pw

    def _update_document_margins(self):
        if self._updating_margins:
            return
        self._updating_margins = True
        try:
            vh = max(240, self.viewport().height())
            self.fixed_line_y = int(vh * self.FIXED_LINE_RATIO)

            paper_left, _ = self.paper_horizontal_bounds()
            side_margin = paper_left + self.PAPER_TEXT_PADDING

            if self.typewriter_mode:
                top_margin = float(self.fixed_line_y + 24)
                bottom_margin = float(vh - self.fixed_line_y + 120)
            else:
                top_margin = 76.0
                bottom_margin = 90.0

            doc = self.document()
            root_frame = doc.rootFrame()
            fmt = root_frame.frameFormat()
            if (
                abs(fmt.leftMargin() - side_margin) > 0.5
                or abs(fmt.rightMargin() - side_margin) > 0.5
                or abs(fmt.topMargin() - top_margin) > 0.5
                or abs(fmt.bottomMargin() - bottom_margin) > 0.5
            ):
                was_modified = doc.isModified()
                self.blockSignals(True)
                doc.blockSignals(True)
                try:
                    fmt.setLeftMargin(side_margin)
                    fmt.setRightMargin(side_margin)
                    fmt.setTopMargin(top_margin)
                    fmt.setBottomMargin(bottom_margin)
                    root_frame.setFrameFormat(fmt)
                    doc.setModified(was_modified)
                finally:
                    doc.blockSignals(False)
                    self.blockSignals(False)
        finally:
            self._updating_margins = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.viewport() and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Move,
        ):
            self.overlay.sync_geometry()
            self._update_document_margins()
            QTimer.singleShot(0, self._align_cursor_to_platen)
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay.sync_geometry()
        self._update_document_margins()
        QTimer.singleShot(0, self._align_cursor_to_platen)

    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        vw = float(self.viewport().width())
        vh = float(self.viewport().height())
        scroll_y = float(self.verticalScrollBar().value())
        doc_top = float(self.document().rootFrame().frameFormat().topMargin())

        # Optionale Schreibtisch-Textur kacheln
        if self._desk_texture_brush is not None:
            painter.fillRect(QRectF(0.0, 0.0, vw, vh), self._desk_texture_brush)

        paper_left, paper_w = self.paper_horizontal_bounds()
        paper_top_y = doc_top - self.PAPER_HEAD_MARGIN - scroll_y

        visible_top = max(-10.0, paper_top_y)
        paper_rect = QRectF(paper_left, visible_top, paper_w, vh - visible_top + 12.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(30, 26, 20, 26))
        painter.drawRect(paper_rect.translated(0.0, 3.0).adjusted(-3.0, 0.0, 3.0, 0.0))

        painter.setBrush(QColor(self.theme.paper_bg))
        painter.drawRect(paper_rect)

        # Optionale halbtransparente Papier-Textur (mit Scroll-Versatz, damit das Korn mitwandert)
        if self._paper_texture_brush is not None:
            painter.save()
            painter.setBrushOrigin(int(paper_left), int(-scroll_y))
            painter.fillRect(paper_rect, self._paper_texture_brush)
            painter.restore()

        painter.setPen(QPen(QColor(self.theme.paper_border), 1.0))
        painter.drawLine(QPointF(paper_left, visible_top), QPointF(paper_left, vh))
        painter.drawLine(
            QPointF(paper_left + paper_w, visible_top),
            QPointF(paper_left + paper_w, vh),
        )
        if paper_top_y >= 0.0:
            painter.setPen(QPen(QColor(self.theme.paper_border), 1.2))
            painter.drawLine(
                QPointF(paper_left, paper_top_y),
                QPointF(paper_left + paper_w, paper_top_y),
            )

        # Optische Normseiten- & Brief-Trenner (2D.3)
        if self.show_page_breaks and self._page_break_offsets:
            self._draw_page_breaks(painter, paper_left, paper_w, vh)

        if self.typewriter_mode:
            lower_grad = QLinearGradient(0, self.fixed_line_y + 12, 0, vh)
            lower_grad.setColorAt(0.0, QColor(20, 18, 15, 0))
            lower_grad.setColorAt(1.0, QColor(20, 18, 15, 34))
            painter.fillRect(
                QRectF(paper_left, self.fixed_line_y + 12, paper_w, vh - self.fixed_line_y),
                lower_grad,
            )

        painter.end()
        super().paintEvent(event)

        # Eingeklappte Block-/Bild-Kapseln (Spec 005 Phase 3)
        if getattr(self, "capsule_manager", None) is not None and self.capsule_manager.enabled:
            cp = QPainter(self.viewport())
            self.capsule_manager.paint_capsules(cp, paper_left, paper_w)
            cp.end()

        # Ghostwriter-Geistertext dezent hinter dem Cursor zeichnen
        if self._ghost_suffix and self.hasFocus():
            gp = QPainter(self.viewport())
            gp.setFont(self.font())
            gp.setPen(QColor(self.theme.dim_fg))
            crect = self.cursorRect()
            fm = self.fontMetrics()
            baseline_y = crect.top() + fm.ascent() + 1
            gp.drawText(crect.right() + 1, baseline_y, self._ghost_suffix)
            gp.end()

    def _draw_page_breaks(self, painter: QPainter, paper_left: float, paper_w: float, vh: float):
        """Zeichnet optische Normseiten-/Brief-Trenner direkt auf das Papierblatt."""
        doc = self.document()
        doc_len = max(0, doc.characterCount() - 1)
        if doc_len <= 0:
            return

        desk_color = QColor(self.theme.desk_bg)
        border_color = QColor(self.theme.paper_border)
        label_color = QColor(self.theme.comment_fg)
        is_brief = self.page_profile.mode == "brief"

        painter.save()
        badge_font = QFont("Courier New", 8)
        painter.setFont(badge_font)

        for offset, page_num in self._page_break_offsets:
            cursor = QTextCursor(doc)
            cursor.setPosition(min(offset, doc_len))
            rect = self.cursorRect(cursor)
            y = float(rect.top()) - 2.0

            if y < -20.0 or y > vh + 20.0:
                continue

            if self.typewriter_mode:
                band_h = 6.0
                painter.fillRect(
                    QRectF(paper_left + 1.0, y - band_h * 0.5, paper_w - 2.0, band_h),
                    desk_color,
                )

                pen_edge = QPen(border_color, 1.0, Qt.PenStyle.DashLine)
                painter.setPen(pen_edge)
                painter.drawLine(
                    QPointF(paper_left + 10.0, y),
                    QPointF(paper_left + paper_w - 10.0, y),
                )

                badge = f" Brief S. {page_num} " if is_brief else f" Seite {page_num} "
                fm = painter.fontMetrics()
                bw = fm.horizontalAdvance(badge) + 8
                bh = fm.height() + 2
                bx = paper_left + paper_w - self.PAPER_TEXT_PADDING - bw
                by = y - bh * 0.5

                painter.fillRect(QRectF(bx, by, bw, bh), QColor(self.theme.paper_bg))
                painter.setPen(label_color)
                painter.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, badge)
            else:
                painter.setPen(QPen(desk_color, 2.0))
                painter.drawLine(
                    QPointF(paper_left + 1.0, y),
                    QPointF(paper_left + paper_w - 1.0, y),
                )

                short_lbl = f"S. {page_num}"
                painter.setPen(label_color)
                painter.drawText(
                    QRectF(paper_left + paper_w - self.PAPER_TEXT_PADDING + 6.0, y - 8.0, 44.0, 16.0),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    short_lbl,
                )

        painter.restore()

    def _align_cursor_to_platen(self):
        if not self.typewriter_mode or self._aligning:
            return
        self._aligning = True
        try:
            c_rect = self.cursorRect()
            target_bottom = self.fixed_line_y - 3
            delta = c_rect.bottom() - target_bottom
            if abs(delta) >= 1:
                sb = self.verticalScrollBar()
                sb.setValue(sb.value() + delta)
        finally:
            self._aligning = False
        self.viewport().update()
        self.overlay.update()

    # ------------------------------------------------------------------
    # Eingabe, Zoom, Ghostwriter & Kontextmenü
    # ------------------------------------------------------------------
    def keyPressEvent(self, event):
        self.hide_hover_preview()
        key = event.key()
        char = event.text()

        # Zuverlässiger Zoom (inkl. Nummernblock)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self.zoom_in()
                return
            if key == Qt.Key.Key_Minus:
                self.zoom_out()
                return
            if key == Qt.Key.Key_0:
                self.reset_zoom()
                return

        # Ghostwriter: Tab übernimmt, Esc blendet aus
        if key == Qt.Key.Key_Tab and self._ghost_suffix:
            suffix = self._ghost_suffix
            self._ghost_suffix = ""
            self.textCursor().insertText(suffix)
            self._align_cursor_to_platen()
            self.viewport().update()
            return

        if key == Qt.Key.Key_Escape and self._ghost_suffix:
            self._ghost_suffix = ""
            self.viewport().update()
            return

        # Kapseln: Pfeiltasten-Übersprung, atomares Löschen & Strg+Umschalt+K
        if getattr(self, "capsule_manager", None) is not None and self.capsule_manager.handle_key_press(event):
            self._align_cursor_to_platen()
            self.viewport().update()
            return

        handled_typo = False
        if char in ('"', "'", "-", "."):
            cursor = self.textCursor()
            line_before = cursor.block().text()[: cursor.positionInBlock()]
            result = self.typography.process(char, line_before)
            if result is not None:
                delete_count, replacement = result
                cursor.beginEditBlock()
                for _ in range(delete_count):
                    cursor.deletePreviousChar()
                cursor.insertText(replacement)
                cursor.endEditBlock()
                char = replacement
                handled_typo = True

        if not handled_typo:
            super().keyPressEvent(event)

        self._update_ghostwriter()
        self._align_cursor_to_platen()

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.overlay.trigger_carriage_return()
            self.sound.play_return()
        elif char and char.isprintable():
            if not char.isspace():
                self.overlay.trigger_strike(char)
            self.sound.play_key()

    def mousePressEvent(self, event):
        self.hide_hover_preview()
        if event.button() == Qt.MouseButton.LeftButton:
            if (
                getattr(self, "capsule_manager", None) is not None
                and self.capsule_manager.handle_mouse_press(event.position())
            ):
                return
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                if self.activate_element_at(event.position()):
                    return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.hide_hover_preview()
        if (
            event.button() == Qt.MouseButton.LeftButton
            and getattr(self, "capsule_manager", None) is not None
            and self.capsule_manager.enabled
        ):
            cap = self.capsule_manager.capsule_at_point(event.position())
            if cap is not None and cap.folded:
                if self.activate_element_at(event.position(), capsule=cap):
                    return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position()
        self._hover_viewport_pos = pos
        self._hover_global_pos = event.globalPosition().toPoint()

        if self._hover_last_anchor is None or (pos - self._hover_last_anchor).manhattanLength() > 8.0:
            if getattr(self, "_hover_popup", None) is not None and self._hover_popup.isVisible():
                self._hover_popup.hide()
            self._hover_last_anchor = pos
        self._hover_timer.start()

        # PointingHandCursor bei Strg-Hover über interaktivem Element oder über Kapsel/Badge
        want_hand = False
        if getattr(self, "capsule_manager", None) is not None and self.capsule_manager.enabled:
            if self.capsule_manager.capsule_at_point(pos) is not None:
                want_hand = True
            elif any(r.contains(pos) for r in self.capsule_manager._badge_rects.values()):
                want_hand = True
        if not want_hand and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            hit = self._detect_interactive_at(pos)
            if hit is not None:
                htype = hit[0]
                if htype.startswith("div:"):
                    pm = self._plugin_manager
                    if pm is not None:
                        want_hand = bool(
                            pm.element_handlers.get(htype)
                            or pm.element_handlers.get("div")
                            or pm.hover_providers.get(htype)
                            or pm.hover_providers.get("div")
                        )
                else:
                    want_hand = True

        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if want_hand else Qt.CursorShape.IBeamCursor
        )
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hide_hover_preview()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        self.hide_hover_preview()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y() > 0:
                self.zoom_in()
            elif event.angleDelta().y() < 0:
                self.zoom_out()
            return
        super().wheelEvent(event)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        cursor = self.cursorForPosition(event.pos())
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        word = cursor.selectedText().strip()

        first_action = menu.actions()[0] if menu.actions() else None

        # Rechtschreibvorschläge & Projektwörterbuch
        if word and self.spellchecker is not None:
            is_ok = True
            if hasattr(self.spellchecker, "is_correct"):
                is_ok = bool(self.spellchecker.is_correct(word))
            elif hasattr(self.spellchecker, "check"):
                is_ok = bool(self.spellchecker.check(word))

            if not is_ok:
                suggestions: list[str] = []
                if hasattr(self.spellchecker, "suggest"):
                    suggestions = list(self.spellchecker.suggest(word))[:5]
                elif hasattr(self.spellchecker, "suggestions"):
                    suggestions = list(self.spellchecker.suggestions(word))[:5]

                for sug in suggestions:
                    act = QAction(f"✓ {sug}", menu)
                    act.triggered.connect(
                        lambda _chk=False, c=QTextCursor(cursor), rep=sug: self._replace_word_cursor(c, rep)
                    )
                    menu.insertAction(first_action, act)

                act_add = QAction(f"＋ „{word}“ zum Projektwörterbuch hinzufügen", menu)
                act_add.triggered.connect(lambda _chk=False, w=word: self._add_to_dictionary(w))
                menu.insertAction(first_action, act_add)
                menu.insertSeparator(first_action)

        # Web-Nachschlagen (Duden, Wiktionary, Wikipedia, Google)
        lookup_term = self._current_or_selected_word() or word
        if lookup_term:
            web_menu = QMenu(f"Im Web nachschlagen: „{lookup_term}“", menu)
            for label, prov in (
                ("Duden", "duden"),
                ("Wiktionary (Worterklärung)", "wiktionary"),
                ("Wikipedia (DE)", "wikipedia"),
                ("Google", "google"),
            ):
                act_web = QAction(label, web_menu)
                act_web.triggered.connect(
                    lambda _chk=False, p=prov, t=lookup_term: self.lookup_web(p, t)
                )
                web_menu.addAction(act_web)
            menu.addSeparator()
            menu.addMenu(web_menu)

        # Bereinigtes Einfügen aus der Zwischenablage (3A.3)
        mime = QApplication.clipboard().mimeData()
        if mime is not None and (mime.hasHtml() or mime.hasText()):
            menu.addSeparator()
            if mime.hasHtml() and callable(self._html_to_djot_fn):
                act_djot = QAction("Bereinigt als Djot einfügen (Pandoc)", menu)
                act_djot.triggered.connect(self.paste_cleaned_djot)
                menu.addAction(act_djot)
            act_plain = QAction("Als reinen Text einfügen", menu)
            act_plain.triggered.connect(self.paste_plain_text)
            menu.addAction(act_plain)

        # Plugin-Kontextmenü-Hooks
        if self._plugin_context_menu_hooks:
            menu.addSeparator()
            for hook in self._plugin_context_menu_hooks:
                try:
                    hook(menu, self)
                except Exception:
                    pass

        menu.exec(event.globalPos())

    def add_context_menu_hook(self, hook_fn):
        if hook_fn not in self._plugin_context_menu_hooks:
            self._plugin_context_menu_hooks.append(hook_fn)

    def set_plugin_highlights(self, plugin_id: str, ranges: list[tuple[int, int]], color: str = "#F3E5AB"):
        selections = []
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(color))
        doc_len = len(self.toPlainText())
        for start, length in ranges:
            if start < 0 or length <= 0 or start >= doc_len:
                continue
            cur = self.textCursor()
            cur.setPosition(start)
            cur.setPosition(min(start + length, doc_len), QTextCursor.MoveMode.KeepAnchor)
            sel = QTextEdit.ExtraSelection()
            sel.cursor = cur
            sel.format = fmt
            selections.append(sel)

        self._plugin_highlights[plugin_id] = selections
        self._apply_plugin_highlights()

    def clear_plugin_highlights(self, plugin_id: str):
        self._plugin_highlights.pop(plugin_id, None)
        self._apply_plugin_highlights()

    def _apply_plugin_highlights(self):
        all_sels = list(self._focus_selections)
        for sels in self._plugin_highlights.values():
            all_sels.extend(sels)
        self.setExtraSelections(all_sels)

    def _replace_word_cursor(self, cursor: QTextCursor, replacement: str):
        cursor.beginEditBlock()
        cursor.insertText(replacement)
        cursor.endEditBlock()

    def _add_to_dictionary(self, word: str):
        if self.spellchecker is None:
            return
        for method_name in ("add_to_project_dictionary", "add_to_project_dict", "add_word"):
            fn = getattr(self.spellchecker, method_name, None)
            if callable(fn):
                fn(word)
                break
        if self.completer is not None and hasattr(self.completer, "add_word"):
            self.completer.add_word(word)
        self.highlighter.rehighlight()

    def lookup_web(self, provider: str = "duden", term: str | None = None) -> bool:
        """Öffnet Duden, Wiktionary, Wikipedia oder Google zuverlässig im Browser."""
        word = (term if term is not None else self._current_or_selected_word()).strip()
        word = word.strip(".,;:!?„“‚‘»«()[]{}\"'*_`~^- ")
        if not word:
            return False

        q_plus = quote_plus(word)
        q_path = quote(word)
        urls = {
            "duden": f"https://www.duden.de/suchen/dudenonline/{q_path}",
            "wiktionary": f"https://de.wiktionary.org/wiki/Spezial:Suche?search={q_plus}&go=Artikel",
            "wikipedia": f"https://de.wikipedia.org/wiki/Spezial:Suche?search={q_plus}&go=Artikel",
            "google": f"https://www.google.com/search?q={q_plus}",
        }
        webbrowser.open_new_tab(urls.get(provider, urls["google"]))
        return True

    def _current_or_selected_word(self) -> str:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return cursor.selectedText().replace("\u2029", " ").strip()
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        word = cursor.selectedText().strip()
        if not word:
            cursor = self.textCursor()
            if cursor.positionInBlock() > 0:
                cursor.movePosition(QTextCursor.MoveOperation.Left)
                cursor.select(QTextCursor.SelectionType.WordUnderCursor)
                word = cursor.selectedText().strip()
        return word

    # ------------------------------------------------------------------
    # Schreibmodi & Events
    # ------------------------------------------------------------------
    def set_typewriter_mode(self, enabled: bool):
        self.typewriter_mode = enabled
        self._update_document_margins()
        if enabled:
            QTimer.singleShot(0, self._align_cursor_to_platen)
        self.viewport().update()
        self.overlay.update()

    def set_focus_mode(self, enabled: bool):
        self.focus_mode = enabled
        self._update_focus_dimming()

    def _on_cursor_moved(self):
        self._align_cursor_to_platen()
        if self.focus_mode:
            self._update_focus_dimming()
        if getattr(self, "capsule_manager", None) is not None and self.capsule_manager.enabled:
            self.viewport().update()
        self.overlay.update()

    def _on_text_changed(self):
        self._recompute_page_breaks()
        if self.typewriter_mode:
            QTimer.singleShot(0, self._align_cursor_to_platen)

    def _on_scrolled(self):
        self.viewport().update()
        self.overlay.update()

    def _update_focus_dimming(self):
        if not self.focus_mode:
            self._focus_selections = []
            self._apply_plugin_highlights()
            return

        selections = []
        current_block_num = self.textCursor().blockNumber()
        dim_color = QColor(self.theme.dim_fg)

        block = self.document().begin()
        while block.isValid():
            if block.blockNumber() != current_block_num:
                sel = QTextEdit.ExtraSelection()
                sel.format.setForeground(dim_color)
                cursor = QTextCursor(block)
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock,
                    QTextCursor.MoveMode.KeepAnchor,
                )
                sel.cursor = cursor
                selections.append(sel)
            block = block.next()

        self._focus_selections = selections
        self._apply_plugin_highlights()

    # ------------------------------------------------------------------
    # Djot-Formatierungs- & Blockhelfer (2D.2)
    # ------------------------------------------------------------------
    def wrap_selection(self, prefix: str, suffix: str | None = None):
        suffix = prefix if suffix is None else suffix
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")

        cursor.beginEditBlock()
        if selected:
            cursor.insertText(f"{prefix}{selected}{suffix}")
        else:
            cursor.insertText(f"{prefix}{suffix}")
            cursor.movePosition(
                QTextCursor.MoveOperation.Left,
                QTextCursor.MoveMode.MoveAnchor,
                len(suffix),
            )
            self.setTextCursor(cursor)
        cursor.endEditBlock()
        self.setFocus()

    def smart_toggle_inline(self, kind: str, prefix: str, suffix: str | None = None) -> bool:
        """Schaltet eine Djot-Inline-Formatierung kontextsensitiv um (entpackt statt doppelt zu verschachteln).

        Gibt True zurück, wenn die Formatierung angewendet wurde, und False, wenn sie entfernt wurde.
        """
        suffix = prefix if suffix is None else suffix
        analyzer = getattr(self, "analyzer", None)
        if analyzer is not None and analyzer.is_native:
            analyzer.reparse_now()
            cursor = self.textCursor()
            has_sel = cursor.hasSelection()
            sel_start = cursor.selectionStart()
            sel_end = cursor.selectionEnd()
            old_pos = cursor.position()

            span = None
            if has_sel:
                s1 = analyzer.find_enclosing(sel_start, kind)
                s2 = analyzer.find_enclosing(sel_end, kind)
                if s1 is not None and s2 is not None and s1.start == s2.start and s1.end == s2.end:
                    span = s1
            else:
                span = analyzer.find_enclosing(old_pos, kind)

            if span is not None and (span.content_start > span.start or span.end > span.content_end):
                open_len = span.content_start - span.start
                inner_u16_len = max(0, span.content_end - span.content_start)

                read_cur = self.textCursor()
                read_cur.setPosition(span.content_start)
                read_cur.setPosition(span.content_end, QTextCursor.MoveMode.KeepAnchor)
                inner = read_cur.selectedText().replace("\u2029", "\n")

                cursor.beginEditBlock()
                cursor.setPosition(span.start)
                cursor.setPosition(span.end, QTextCursor.MoveMode.KeepAnchor)
                cursor.insertText(inner)
                cursor.endEditBlock()

                max_pos = span.start + inner_u16_len
                if has_sel:
                    new_s = max(span.start, min(max_pos, sel_start - open_len))
                    new_e = max(new_s, min(max_pos, sel_end - open_len))
                    cursor.setPosition(new_s)
                    cursor.setPosition(new_e, QTextCursor.MoveMode.KeepAnchor)
                else:
                    new_pos = max(span.start, min(max_pos, old_pos - open_len))
                    cursor.setPosition(new_pos)
                self.setTextCursor(cursor)
                analyzer.reparse_now()
                self.setFocus()
                return False

        self.wrap_selection(prefix, suffix)
        if analyzer is not None:
            analyzer.reparse_now()
        return True

    def smart_toggle_div(self, class_name: str = "brief", *, wrap_current_line: bool = False) -> bool:
        """Schaltet einen Djot-Div-Container (::: klasse) kontextsensitiv um.

        Steht der Cursor bereits in einem passenden ::: klasse-Block, werden die
        umschließenden Rahmenzeilen sauber entfernt statt doppelt zu verschachteln.
        Gibt True zurück, wenn eingefügt/umschlossen wurde, und False, wenn entfernt wurde.
        """
        cls = (class_name or "brief").strip().lstrip(".") or "brief"
        analyzer = getattr(self, "analyzer", None)
        if analyzer is not None and analyzer.is_native:
            analyzer.reparse_now()
            cursor = self.textCursor()
            probe_pos = cursor.selectionStart() if cursor.hasSelection() else cursor.position()
            span = analyzer.find_enclosing(probe_pos, "div", css_class=cls)
            if span is not None and span.content_start >= span.start and span.content_end <= span.end:
                raw_cur = self.textCursor()
                raw_cur.setPosition(span.start)
                raw_cur.setPosition(span.end, QTextCursor.MoveMode.KeepAnchor)
                raw_text = raw_cur.selectedText().replace("\u2029", "\n")

                inner_cur = self.textCursor()
                inner_cur.setPosition(span.content_start)
                inner_cur.setPosition(span.content_end, QTextCursor.MoveMode.KeepAnchor)
                inner_text = inner_cur.selectedText().replace("\u2029", "\n")

                if raw_text.endswith("\n") and not inner_text.endswith("\n"):
                    inner_text += "\n"
                elif not raw_text.endswith("\n") and inner_text.endswith("\n"):
                    inner_text = inner_text[:-1]

                cursor.beginEditBlock()
                cursor.setPosition(span.start)
                cursor.setPosition(span.end, QTextCursor.MoveMode.KeepAnchor)
                cursor.insertText(inner_text)
                cursor.endEditBlock()

                cursor.setPosition(span.start)
                self.setTextCursor(cursor)
                analyzer.reparse_now()
                self.setFocus()
                return False

        cursor = self.textCursor()
        if wrap_current_line and not cursor.hasSelection():
            block = cursor.block()
            line_text = block.text()
            b_start = block.position()
            b_end = b_start + len(line_text)
            cursor.beginEditBlock()
            if line_text.strip():
                cursor.setPosition(b_start)
                cursor.setPosition(b_end, QTextCursor.MoveMode.KeepAnchor)
                cursor.insertText(f"::: {cls}\n{line_text}\n:::")
                cursor.endEditBlock()
                cursor.setPosition(b_start + len(f"::: {cls}\n"))
            else:
                cursor.insertText(f"::: {cls}\n\n:::")
                cursor.endEditBlock()
                cursor.setPosition(b_start + len(f"::: {cls}\n"))
            self.setTextCursor(cursor)
            self.setFocus()
        else:
            self.insert_div_block(cls)

        if analyzer is not None:
            analyzer.reparse_now()
        return True

    def set_heading_level(self, level: int):
        """Setzt die aktuelle Zeile auf H1–H6 (erneutes Drücken entfernt die Überschrift wieder)."""
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)

        line = cursor.selectedText()
        stripped = line.lstrip("#").lstrip(" ")
        target_prefix = ("#" * level) + " "

        if line.startswith(target_prefix):
            cursor.insertText(stripped)
        else:
            cursor.insertText(f"{target_prefix}{stripped}")

        cursor.endEditBlock()
        if getattr(self, "analyzer", None) is not None:
            self.analyzer.reparse_now()
        self.setFocus()

    def insert_div_block(self, class_name: str = "brief"):
        """Umschließt die Auswahl (oder fügt einen neuen) Djot-Div-Container ::: ein."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n").strip()
        cursor.beginEditBlock()
        if selected:
            cursor.insertText(f"::: {class_name}\n{selected}\n:::\n")
        else:
            pos = cursor.position()
            cursor.insertText(f"::: {class_name}\n\n:::\n")
            cursor.setPosition(pos + len(f"::: {class_name}\n"))
            self.setTextCursor(cursor)
        cursor.endEditBlock()
        self.setFocus()

    def insert_code_block(self, language: str = ""):
        """Umschließt die Auswahl mit einem Djot-Codeblock ```."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")
        header = f"```{language.strip()}"
        cursor.beginEditBlock()
        if selected:
            cursor.insertText(f"{header}\n{selected}\n```\n")
        else:
            pos = cursor.position()
            cursor.insertText(f"{header}\n\n```\n")
            cursor.setPosition(pos + len(f"{header}\n"))
            self.setTextCursor(cursor)
        cursor.endEditBlock()
        self.setFocus()

    def toggle_blockquote(self):
        """Setzt oder entfernt '>' am Zeilenanfang der markierten Zeilen."""
        cursor = self.textCursor()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        while True:
            line = cursor.block().text()
            if line.startswith("> "):
                cursor.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, 2)
                cursor.removeSelectedText()
            else:
                cursor.insertText("> ")
            if cursor.block().position() + cursor.block().length() > end or not cursor.movePosition(
                QTextCursor.MoveOperation.NextBlock
            ):
                break
        cursor.endEditBlock()
        if getattr(self, "analyzer", None) is not None:
            self.analyzer.reparse_now()
        self.setFocus()

    def insert_scene_break(self):
        """Fügt eine saubere Djot-Trennlinie (Szenenwechsel) ein, ohne markierten Text zu löschen."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            cursor.setPosition(cursor.selectionEnd())
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        cursor.insertText("\n\n---\n\n")
        self.setTextCursor(cursor)
        self.setFocus()

    def insert_definition_item(self):
        """Fügt eine Djot-Definitionsliste (: Begriff) ein."""
        cursor = self.textCursor()
        selected = cursor.selectedText().replace("\u2029", " ").strip() or "Begriff"
        cursor.insertText(f": {selected}\n\n  Erläuterung hier eingeben.\n")
        self.setFocus()

    def insert_footnote(self):
        text = self.toPlainText()
        num = 1
        while f"[^{num}]" in text:
            num += 1

        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.insertText(f"[^{num}]")

        end_cursor = self.textCursor()
        end_cursor.movePosition(QTextCursor.MoveOperation.End)
        prefix = "\n\n" if text.strip() else ""
        end_cursor.insertText(f"{prefix}[^{num}]: ")
        cursor.endEditBlock()

        self.setTextCursor(end_cursor)
        self.setFocus()