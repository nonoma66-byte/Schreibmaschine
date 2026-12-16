from __future__ import annotations

import traceback
from dataclasses import dataclass
from typing import Any, Callable

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTextCursor,
)
from PySide6.QtWidgets import QMenu, QToolTip, QWidget

from core.themes import VALID_RULER_STYLES, resolve_theme_asset

RULER_HEIGHT: float = 15.0
MARGIN_WARN_START_COL: int = 72
MARGIN_WARN_END_COL: int = 80

_BRASS_RULER_CACHE: dict[str, QPixmap | None] = {"loaded": None}


def _get_brass_ruler_pixmap() -> QPixmap | None:
    """Lädt die fotorealistische Antik-Messing-Linealtextur einmalig (Nuitka- & Portable-sicher)."""
    if "pm" not in _BRASS_RULER_CACHE:
        path = resolve_theme_asset("ruler_brass.png", subdirs=("", "textures"))
        pm = QPixmap(str(path)) if path is not None else QPixmap()
        _BRASS_RULER_CACHE["pm"] = pm if not pm.isNull() else None
    return _BRASS_RULER_CACHE["pm"]


@dataclass
class RulerAction:
    """Einzelne belegbare Aktion für die 3+3 runden Lineal-Endknöpfe."""

    action_id: str
    label: str
    title: str
    tooltip: str
    callback: Callable[[], Any]
    category: str = "Kern-Formatierung"
    is_active: Callable[[], bool] | None = None
    plugin_id: str = ""


def normalize_ruler_style(style: str | None) -> str:
    cleaned = str(style or "acryl").strip().lower()
    return cleaned if cleaned in VALID_RULER_STYLES else "acryl"


def compute_margin_warning_level(col: int, target_cols: int = MARGIN_WARN_END_COL) -> float:
    """
    Liefert die optische Randwarner-Intensität (0.0 bis 1.0):
      - Spalte 0..71  -> 0.0 (inaktiv)
      - Spalte 72..80 -> 0.35..1.0
      - > 80          -> 1.0
    """
    warn_start = max(1, target_cols - (MARGIN_WARN_END_COL - MARGIN_WARN_START_COL))
    if col < warn_start:
        return 0.0
    if col >= target_cols:
        return 1.0
    span = max(1, target_cols - warn_start)
    return 0.35 + 0.65 * ((col - warn_start) / float(span))


def _style_palette(style: str, theme: Any) -> dict[str, QColor | bool]:
    """Liefert eine abgestimmte Farbpalette für Lineal, Zeiger, Schieber und Knöpfe."""
    st = normalize_ruler_style(style)
    accent = QColor(str(getattr(theme, "ribbon_accent", "#A8342E") or "#A8342E"))
    if not accent.isValid():
        accent = QColor("#A8342E")
    tint = QColor(str(getattr(theme, "ruler_tint", "#EFECE2") or "#EFECE2"))
    if not tint.isValid():
        tint = QColor("#EFECE2")

    if st == "wood_brass":
        return {
            "bar_top": QColor("#744E30"),
            "bar_bot": QColor("#4A2F1B"),
            "bar_alpha": 232,
            "flash_top": QColor("#9C6E42"),
            "flash_bot": QColor("#6E4828"),
            "border_top": QColor("#DFB868"),  # polierte Messingkante
            "border_bot": QColor("#2D1A0E"),
            "tick": QColor("#EFE0BC"),
            "fork_fill": QColor("#C69B4B"),
            "fork_border": QColor("#4D3514"),
            "fork_accent": accent,
            "warn_color": QColor("#E8A438"),
            "warn_enabled": True,
            "slider_fill": QColor("#DFB868"),
            "slider_border": QColor("#4D3514"),
            "slider_glow": QColor("#E2B45A"),
            # End-Knöpfe (cremefarbene Emaille mit Messingring)
            "btn_bg": QColor("#F5EFE0"),
            "btn_bg_hover": QColor("#FBF7EC"),
            "btn_bg_active": QColor("#E6C886"),
            "btn_border": QColor("#B98E42"),
            "btn_border_active": QColor("#7B2428"),
            "btn_fg": QColor("#362619"),
            "btn_fg_active": QColor("#2A180D"),
        }

    if st == "brass":
        return {
            "bar_top": QColor("#D0A95C"),
            "bar_bot": QColor("#8D692C"),
            "bar_alpha": 236,
            "flash_top": QColor("#ECC87B"),
            "flash_bot": QColor("#B2873D"),
            "border_top": QColor("#F2D99B"),
            "border_bot": QColor("#4F3915"),
            "tick": QColor("#2D200B"),
            "fork_fill": QColor("#3C2D17"),
            "fork_border": QColor("#1E150A"),
            "fork_accent": QColor("#F0CA74"),
            "warn_color": QColor("#F0A830"),
            "warn_enabled": True,
            "slider_fill": QColor("#433118"),
            "slider_border": QColor("#F0CE82"),
            "slider_glow": QColor("#F0BC5E"),
            # End-Knöpfe (viktorianische Messingfassung mit kontrastreichem Ebenholz-Inlay & Elfenbein-Schrift)
            "btn_bg": QColor("#24190E"),
            "btn_bg_hover": QColor("#3A2815"),
            "btn_bg_active": QColor("#F3D78E"),
            "btn_border": QColor("#594018"),
            "btn_border_active": QColor("#FFF4CC"),
            "btn_fg": QColor("#FFF6DF"),
            "btn_fg_active": QColor("#1D1206"),
        }

    if st == "christmas":
        return {
            "bar_top": QColor("#244E36"),
            "bar_bot": QColor("#122B1D"),
            "bar_alpha": 240,
            "flash_top": QColor("#8F1F27"),
            "flash_bot": QColor("#581218"),
            "border_top": QColor("#E6C36B"),   # polierte Goldkante
            "border_bot": QColor("#6E521C"),
            "tick": QColor("#F3DBA0"),
            "fork_fill": QColor("#8E1C24"),
            "fork_border": QColor("#E6C36B"),
            "fork_accent": QColor("#FFF0B8"),
            "warn_color": QColor("#E5443C"),
            "warn_enabled": True,
            "slider_fill": QColor("#D9B25A"),
            "slider_border": QColor("#5A161B"),
            "slider_glow": QColor("#F5D37E"),
            # End-Knöpfe (glänzende rubinrote Christbaumkugel- / Siegelwachs-Bubbeln mit Goldfassung)
            "btn_bg": QColor("#961A24"),
            "btn_bg_hover": QColor("#B82530"),
            "btn_bg_active": QColor("#F0CD78"),
            "btn_border": QColor("#E4BE66"),
            "btn_border_active": QColor("#FFF5CF"),
            "btn_fg": QColor("#FFF7E2"),
            "btn_fg_active": QColor("#291308"),
        }

    if st == "hud":
        return {
            "bar_top": QColor("#0F2A3E"),
            "bar_bot": QColor("#0A1B2A"),
            "bar_alpha": 215,
            "flash_top": QColor("#1A4866"),
            "flash_bot": QColor("#113149"),
            "border_top": QColor("#3CE4FF"),
            "border_bot": QColor("#1D7896"),
            "tick": QColor("#6FEAFF"),
            "fork_fill": QColor("#143B54"),
            "fork_border": QColor("#4FE8FF"),
            "fork_accent": accent,
            "warn_color": QColor("#FF3355"),
            "warn_enabled": True,
            "slider_fill": QColor("#3CE4FF"),
            "slider_border": QColor("#0B2030"),
            "slider_glow": QColor("#3CE4FF"),
            # End-Knöpfe (runde Cyan-HUD-Nodes)
            "btn_bg": QColor("#102436"),
            "btn_bg_hover": QColor("#17364F"),
            "btn_bg_active": QColor("#1E4F6E"),
            "btn_border": QColor("#3CE4FF"),
            "btn_border_active": QColor("#FF3B5C"),
            "btn_fg": QColor("#A6F3FF"),
            "btn_fg_active": QColor("#FFFFFF"),
        }

    if st == "steel":
        return {
            "bar_top": QColor("#3E424A"),
            "bar_bot": QColor("#22252B"),
            "bar_alpha": 236,
            "flash_top": QColor("#535862"),
            "flash_bot": QColor("#343840"),
            "border_top": QColor("#737985"),
            "border_bot": QColor("#14161A"),
            "tick": QColor("#E6E9EF"),
            "fork_fill": QColor("#C62828"),
            "fork_border": QColor("#5E1111"),
            "fork_accent": QColor("#FF6B6B"),
            "warn_color": QColor("#D62828"),
            "warn_enabled": True,
            "slider_fill": QColor("#D62828"),
            "slider_border": QColor("#F0F2F5"),
            "slider_glow": QColor("#DF4B4B"),
            # End-Knöpfe (dunkler Werkzeugstahl)
            "btn_bg": QColor("#2D3037"),
            "btn_bg_hover": QColor("#3B3F48"),
            "btn_bg_active": QColor("#582528"),
            "btn_border": QColor("#6C727E"),
            "btn_border_active": QColor("#E54848"),
            "btn_fg": QColor("#EAECEF"),
            "btn_fg_active": QColor("#FFFFFF"),
        }

    # Standard: acryl (Büro / Papier — nutzt theme.ruler_tint deutlich sichtbar inkl. Kontrast-Skala)
    is_dark_tint = (0.299 * tint.red() + 0.587 * tint.green() + 0.114 * tint.blue()) < 128.0
    bar_top = tint.lighter(110) if not is_dark_tint else tint.lighter(122)
    bar_bot = tint.darker(112)
    return {
        "bar_top": bar_top,
        "bar_bot": bar_bot,
        "bar_alpha": 214,
        "flash_top": QColor("#DCC8A5"),
        "flash_bot": QColor("#BEAA8C"),
        "border_top": tint.darker(128) if not is_dark_tint else tint.lighter(150),
        "border_bot": tint.darker(148) if not is_dark_tint else tint.darker(140),
        "tick": QColor("#2D2A26") if not is_dark_tint else QColor("#EEF2F6"),
        "fork_fill": QColor("#44403B") if not is_dark_tint else QColor("#DCE4EC"),
        "fork_border": QColor("#262320") if not is_dark_tint else QColor("#182028"),
        "fork_accent": accent,
        "warn_color": QColor("#B0B8C2"),
        "warn_enabled": False,  # Bei Büro/Acryl neutral/aus
        "slider_fill": accent,
        "slider_border": QColor("#FFFFFF"),
        "slider_glow": accent,
        # End-Knöpfe (getöntes Acryl)
        "btn_bg": tint.lighter(108) if not is_dark_tint else tint.lighter(128),
        "btn_bg_hover": QColor("#FFFFFF") if not is_dark_tint else tint.lighter(148),
        "btn_bg_active": QColor("#DCE8F8") if not is_dark_tint else accent.darker(110),
        "btn_border": tint.darker(135) if not is_dark_tint else tint.lighter(155),
        "btn_border_active": accent,
        "btn_fg": QColor("#243B53") if not is_dark_tint else QColor("#F4F7FA"),
        "btn_fg_active": accent.darker(115) if not is_dark_tint else QColor("#FFFFFF"),
    }


def compute_selection_slider_span(
    editor: Any,
    text_left: float,
    text_right: float,
) -> tuple[float, float, bool] | None:
    """
    Berechnet die horizontale Ausdehnung der Auswahl-Schieber auf dem Lineal.
    Liefert (x_start, x_end, is_multiline) oder None ohne Auswahl.
    """
    cursor = editor.textCursor()
    if not cursor.hasSelection():
        return None

    sel_start = cursor.selectionStart()
    sel_end = cursor.selectionEnd()
    if sel_end <= sel_start:
        return None

    doc = editor.document()
    c_start = QTextCursor(doc)
    c_start.setPosition(sel_start)
    c_end = QTextCursor(doc)
    c_end.setPosition(sel_end)

    if c_start.blockNumber() != c_end.blockNumber():
        return (text_left, text_right, True)

    r_start = editor.cursorRect(c_start)
    r_end = editor.cursorRect(c_end)
    x1 = float(r_start.left())
    x2 = float(r_end.left())
    if x2 < x1:
        x1, x2 = x2, x1

    x1 = max(text_left, min(text_right, x1))
    x2 = max(text_left, min(text_right, x2))
    if x2 - x1 < 4.0:
        x2 = min(text_right, x1 + 4.0)
    return (x1, x2, False)


def draw_themed_ruler(
    painter: QPainter,
    editor: Any,
    *,
    y_top: float,
    overlay_width: float,
    opacity_factor: float,
    carriage_flash: bool = False,
    docked_bottom: bool = False,
) -> dict[str, float]:
    """
    Zeichnet das prozedurale Theme-Zeilenlineal inkl. Randwarner (Spalte 72–80),
    Auswahl-Schiebern und Zeigergabel. Gibt Geometrie-Metriken zurück.
    """
    theme = editor.theme
    style = normalize_ruler_style(getattr(theme, "ruler_style", "acryl"))
    pal = _style_palette(style, theme)

    ruler_h = RULER_HEIGHT
    alpha = max(0.2, min(1.0, float(opacity_factor)))

    paper_left, paper_w = editor.paper_horizontal_bounds()
    bar_left = max(12.0, paper_left - 18.0)
    bar_w = min(float(overlay_width) - 24.0, paper_w + 36.0)
    bar_rect = QRectF(bar_left, y_top, bar_w, ruler_h)

    # 1. Weicher Schatten (bei angedocktem unterem Lineal leicht nach oben & unten)
    if docked_bottom:
        top_shadow = QLinearGradient(0, y_top - 6, 0, y_top)
        top_shadow.setColorAt(0.0, QColor(20, 18, 15, 0))
        top_shadow.setColorAt(1.0, QColor(20, 18, 15, int(36 * alpha)))
        painter.fillRect(QRectF(bar_left, y_top - 6, bar_w, 6), top_shadow)
    shadow = QLinearGradient(0, y_top + ruler_h, 0, y_top + ruler_h + 6)
    shadow.setColorAt(0.0, QColor(25, 22, 18, int(46 * alpha)))
    shadow.setColorAt(1.0, QColor(25, 22, 18, 0))
    painter.fillRect(QRectF(bar_left, y_top + ruler_h, bar_w, 6), shadow)

    # 2. Grundkörper je nach ruler_style
    bar_alpha = int(int(pal["bar_alpha"]) * alpha)  # type: ignore[arg-type]
    c_top = QColor(pal["flash_top"] if carriage_flash else pal["bar_top"])  # type: ignore[arg-type]
    c_bot = QColor(pal["flash_bot"] if carriage_flash else pal["bar_bot"])  # type: ignore[arg-type]
    c_top.setAlpha(bar_alpha)
    c_bot.setAlpha(bar_alpha)
    bar_grad = QLinearGradient(0, y_top, 0, y_top + ruler_h)
    bar_grad.setColorAt(0.0, c_top)
    bar_grad.setColorAt(1.0, c_bot)

    painter.save()
    body_path = QPainterPath()
    body_path.addRoundedRect(bar_rect, 2.5, 2.5)
    brass_pm = _get_brass_ruler_pixmap() if style == "brass" else None
    if brass_pm is not None:
        painter.save()
        painter.setClipPath(body_path)
        painter.setOpacity(alpha)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(bar_rect.toRect(), brass_pm)
        if carriage_flash:
            painter.fillRect(bar_rect, QColor(255, 232, 165, 85))
        painter.restore()
    else:
        painter.fillPath(body_path, bar_grad)

    # Stilspezifische Materialdetails
    if style == "wood_brass":
        # Subtile Holzmaserung
        grain_pen = QPen(QColor(40, 22, 10, int(42 * alpha)), 0.8)
        painter.setPen(grain_pen)
        for dy in (4.0, 7.5, 11.0):
            painter.drawLine(QPointF(bar_left + 4, y_top + dy), QPointF(bar_left + bar_w - 4, y_top + dy))
        # Polierte Messing-Oberkante (2 px)
        brass_edge = QColor(pal["border_top"])  # type: ignore[arg-type]
        brass_edge.setAlpha(int(235 * alpha))
        painter.fillRect(QRectF(bar_left + 1, y_top, bar_w - 2, 2.2), brass_edge)
    elif style == "brass":
        # Feine Bürstenlinien + kleine Nieten links & rechts
        brush_pen = QPen(QColor(255, 236, 186, int(52 * alpha)), 0.7)
        painter.setPen(brush_pen)
        painter.drawLine(QPointF(bar_left + 8, y_top + 3.0), QPointF(bar_left + bar_w - 8, y_top + 3.0))
        rivet_col = QColor(78, 56, 20, int(210 * alpha))
        rivet_hi = QColor(248, 224, 162, int(190 * alpha))
        for rx in (bar_left + 7.0, bar_left + bar_w - 7.0):
            painter.setPen(QPen(rivet_col, 0.9))
            painter.setBrush(QBrush(rivet_hi))
            painter.drawEllipse(QPointF(rx, y_top + ruler_h * 0.5), 2.1, 2.1)
    elif style == "christmas":
        # Festliche Goldleiste oben & unten + winzige rote Beeren-Nieten in Goldfassung links/rechts
        gold_edge = QColor(pal["border_top"])  # type: ignore[arg-type]
        gold_edge.setAlpha(int(235 * alpha))
        painter.fillRect(QRectF(bar_left + 1.5, y_top + 0.5, bar_w - 3.0, 2.0), gold_edge)
        gold_low = QColor(pal["border_top"])  # type: ignore[arg-type]
        gold_low.setAlpha(int(110 * alpha))
        painter.fillRect(QRectF(bar_left + 3.0, y_top + ruler_h - 2.0, bar_w - 6.0, 1.0), gold_low)
        berry_pen = QPen(QColor(236, 202, 114, int(230 * alpha)), 0.9)
        berry_fill = QColor(178, 30, 42, int(240 * alpha))
        for rx in (bar_left + 7.5, bar_left + bar_w - 7.5):
            painter.setPen(berry_pen)
            painter.setBrush(QBrush(berry_fill))
            painter.drawEllipse(QPointF(rx, y_top + ruler_h * 0.5), 2.2, 2.2)
    elif style == "hud":
        # Feine HUD-Eckklammern
        hud_c = QColor(pal["border_top"])  # type: ignore[arg-type]
        hud_c.setAlpha(int(215 * alpha))
        painter.setPen(QPen(hud_c, 1.3))
        for sx, dx in ((bar_left + 1.0, 8.0), (bar_left + bar_w - 1.0, -8.0)):
            painter.drawLine(QPointF(sx, y_top), QPointF(sx + dx, y_top))
            painter.drawLine(QPointF(sx, y_top), QPointF(sx, y_top + ruler_h))
            painter.drawLine(QPointF(sx, y_top + ruler_h), QPointF(sx + dx, y_top + ruler_h))
    elif style == "steel":
        # Feiner metallischer Kantenreflex
        hi = QColor(255, 255, 255, int(36 * alpha))
        painter.fillRect(QRectF(bar_left + 1, y_top + 1, bar_w - 2, 1.5), hi)
    else:
        # Acryl-Lichtreflex
        glint = QColor(255, 255, 255, int(58 * alpha))
        painter.fillRect(QRectF(bar_left + 2, y_top + 1, bar_w - 4, 2.0), glint)

    # Ober- und Unterkante
    b_top = QColor(pal["border_top"])  # type: ignore[arg-type]
    b_top.setAlpha(int(195 * alpha))
    painter.setPen(QPen(b_top, 1.0))
    painter.drawLine(QPointF(bar_left + 1, y_top), QPointF(bar_left + bar_w - 1, y_top))

    b_bot = QColor(pal["border_bot"])  # type: ignore[arg-type]
    b_bot.setAlpha(int(175 * alpha))
    painter.setPen(QPen(b_bot, 1.0))
    painter.drawLine(QPointF(bar_left + 1, y_top + ruler_h), QPointF(bar_left + bar_w - 1, y_top + ruler_h))

    # 3. Skalenbereich berechnen
    text_left = paper_left + float(editor.PAPER_TEXT_PADDING)
    text_right = paper_left + paper_w - float(editor.PAPER_TEXT_PADDING)
    char_w = max(6.0, float(editor.fontMetrics().horizontalAdvance("M")))
    target_cols = int(getattr(editor, "TARGET_CHARS_PER_LINE", 80))

    # 4. Optischer Randwarner (Spalte 72–80)
    cur_col = int(editor.textCursor().positionInBlock())
    warn_level = compute_margin_warning_level(cur_col, target_cols)
    if warn_level > 0.0 and bool(pal["warn_enabled"]):
        w_start_x = min(text_right, text_left + MARGIN_WARN_START_COL * char_w)
        w_end_x = min(bar_left + bar_w - 3.0, max(w_start_x + 12.0, text_left + target_cols * char_w))
        warn_col = QColor(pal["warn_color"])  # type: ignore[arg-type]
        warn_grad = QLinearGradient(w_start_x, y_top, w_end_x, y_top)
        c0 = QColor(warn_col)
        c0.setAlpha(int(45 * warn_level * alpha))
        c1 = QColor(warn_col)
        c1.setAlpha(int(175 * warn_level * alpha))
        warn_grad.setColorAt(0.0, c0)
        warn_grad.setColorAt(1.0, c1)
        painter.fillRect(QRectF(w_start_x, y_top + 1.0, w_end_x - w_start_x, ruler_h - 2.0), warn_grad)

        # Kleiner Signalpunkt am rechten Rand (Spalte 80)
        dot_x = min(bar_left + bar_w - 7.0, w_end_x + 4.0)
        dot_col = QColor(warn_col)
        dot_col.setAlpha(int(235 * warn_level * alpha))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(dot_col))
        painter.drawEllipse(QPointF(dot_x, y_top + ruler_h * 0.5), 2.8, 2.8)

    # 5. Auswahl-Schieber-Leuchtstreifen (unter der Skala für gute Lesbarkeit)
    slider_span = compute_selection_slider_span(editor, text_left, text_right)
    if slider_span is not None:
        sx1, sx2, is_multiline = slider_span
        glow = QColor(pal["slider_glow"])  # type: ignore[arg-type]
        glow.setAlpha(int(78 * alpha))
        painter.fillRect(QRectF(sx1, y_top + 1.5, max(2.0, sx2 - sx1), ruler_h - 3.0), glow)

        # Feine Akzentlinie oben & unten im Auswahlbereich
        line_c = QColor(pal["slider_glow"])  # type: ignore[arg-type]
        line_c.setAlpha(int(210 * alpha))
        painter.setPen(QPen(line_c, 1.4))
        painter.drawLine(QPointF(sx1, y_top + 1.0), QPointF(sx2, y_top + 1.0))

        if is_multiline and (sx2 - sx1) > 26.0:
            mx = (sx1 + sx2) * 0.5
            ml_c = QColor(pal["tick"])  # type: ignore[arg-type]
            ml_c.setAlpha(int(200 * alpha))
            painter.setPen(QPen(ml_c, 1.1))
            for dy in (4.5, 7.5, 10.5):
                painter.drawLine(QPointF(mx - 6.0, y_top + dy), QPointF(mx + 6.0, y_top + dy))

    # 6. 80-Zeichen-Skala
    tick_col = QColor(pal["tick"])  # type: ignore[arg-type]
    tick_col.setAlpha(int(185 * alpha))
    painter.setPen(QPen(tick_col, 1.0))
    painter.setFont(QFont("Courier New", 7))

    col = 0
    x = text_left
    while x <= text_right + 1.0 and col <= target_cols:
        if col % 10 == 0 and col > 0:
            painter.drawLine(QPointF(x, y_top + 1.5), QPointF(x, y_top + 6.5))
            painter.drawText(
                QRectF(x - 10.0, y_top + 5.0, 20.0, 9.5),
                Qt.AlignmentFlag.AlignCenter,
                str(col),
            )
        elif col % 5 == 0:
            painter.drawLine(QPointF(x, y_top + 1.5), QPointF(x, y_top + 5.5))
        else:
            painter.drawLine(QPointF(x, y_top + 1.5), QPointF(x, y_top + 3.5))
        x += char_w
        col += 1

    # HUD-Zielmarkierung exakt bei Spalte 80
    if style == "hud":
        x80 = min(text_right, text_left + target_cols * char_w)
        ret_c = QColor(pal["border_top"])  # type: ignore[arg-type]
        ret_c.setAlpha(int(215 * alpha))
        painter.setPen(QPen(ret_c, 1.2))
        painter.drawLine(QPointF(x80, y_top - 1.5), QPointF(x80, y_top + ruler_h + 1.5))

    # 7. Auswahl-Schieber (die zwei thematischen Reiter auf der Skala)
    if slider_span is not None:
        sx1, sx2, _is_multi = slider_span
        _draw_selection_riders(painter, sx1, sx2, y_top, ruler_h, pal, alpha)

    # 8. Zeigergabel an der aktuellen Cursor-Position
    c_rect = editor.cursorRect()
    cx = float(c_rect.left() + max(2, c_rect.width() // 2))
    cx = max(bar_left + 8.0, min(bar_left + bar_w - 8.0, cx))
    _draw_cursor_fork(painter, cx, y_top, ruler_h, style, pal, alpha)

    painter.restore()
    return {
        "y_top": y_top,
        "ruler_h": ruler_h,
        "bar_left": bar_left,
        "bar_w": bar_w,
        "paper_left": paper_left,
        "paper_w": paper_w,
        "warn_level": warn_level,
    }


def _draw_selection_riders(
    painter: QPainter,
    x1: float,
    x2: float,
    y_top: float,
    ruler_h: float,
    pal: dict[str, QColor | bool],
    alpha: float,
) -> None:
    """Zeichnet zwei haptische Tab-Reiter an den linken und rechten Kanten der Textauswahl."""
    fill = QColor(pal["slider_fill"])  # type: ignore[arg-type]
    fill.setAlpha(int(235 * alpha))
    border = QColor(pal["slider_border"])  # type: ignore[arg-type]
    border.setAlpha(int(220 * alpha))

    painter.setBrush(QBrush(fill))
    painter.setPen(QPen(border, 1.0))

    # Linker Reiter (zeigt nach rechts auf den Auswahlbeginn)
    left_rider = QPainterPath()
    left_rider.moveTo(x1, y_top - 2.5)
    left_rider.lineTo(x1 + 5.0, y_top + 2.5)
    left_rider.lineTo(x1 + 5.0, y_top + ruler_h - 1.0)
    left_rider.lineTo(x1, y_top + ruler_h + 2.0)
    left_rider.lineTo(x1 - 2.5, y_top + ruler_h - 1.5)
    left_rider.lineTo(x1 - 2.5, y_top + 0.5)
    left_rider.closeSubpath()
    painter.drawPath(left_rider)

    # Rechter Reiter (zeigt nach links auf das Auswahlende)
    right_rider = QPainterPath()
    right_rider.moveTo(x2, y_top - 2.5)
    right_rider.lineTo(x2 - 5.0, y_top + 2.5)
    right_rider.lineTo(x2 - 5.0, y_top + ruler_h - 1.0)
    right_rider.lineTo(x2, y_top + ruler_h + 2.0)
    right_rider.lineTo(x2 + 2.5, y_top + ruler_h - 1.5)
    right_rider.lineTo(x2 + 2.5, y_top + 0.5)
    right_rider.closeSubpath()
    painter.drawPath(right_rider)


def _draw_cursor_fork(
    painter: QPainter,
    cx: float,
    y_top: float,
    ruler_h: float,
    style: str,
    pal: dict[str, QColor | bool],
    alpha: float,
) -> None:
    if style == "hud":
        # Schlankes Fadenkreuz-Dreieck für Sci-Fi-HUD
        hud_c = QColor(pal["fork_border"])  # type: ignore[arg-type]
        hud_c.setAlpha(int(230 * alpha))
        fill_c = QColor(pal["fork_fill"])  # type: ignore[arg-type]
        fill_c.setAlpha(int(220 * alpha))
        tri = QPainterPath()
        tri.moveTo(cx, y_top - 2.5)
        tri.lineTo(cx - 5.5, y_top + ruler_h + 1.0)
        tri.lineTo(cx + 5.5, y_top + ruler_h + 1.0)
        tri.closeSubpath()
        painter.setBrush(QBrush(fill_c))
        painter.setPen(QPen(hud_c, 1.1))
        painter.drawPath(tri)

        acc = QColor(pal["fork_accent"])  # type: ignore[arg-type]
        acc.setAlpha(int(230 * alpha))
        painter.setPen(QPen(acc, 1.6))
        painter.drawLine(QPointF(cx, y_top - 1.5), QPointF(cx, y_top + 5.0))
        return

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

    fill_c = QColor(pal["fork_fill"])  # type: ignore[arg-type]
    fill_c.setAlpha(int(220 * alpha))
    border_c = QColor(pal["fork_border"])  # type: ignore[arg-type]
    border_c.setAlpha(int(235 * alpha))
    painter.setBrush(QBrush(fill_c))
    painter.setPen(QPen(border_c, 1.0))
    painter.drawPath(fork)

    acc = QColor(pal["fork_accent"])  # type: ignore[arg-type]
    acc.setAlpha(int(215 * alpha))
    painter.setPen(QPen(acc, 2.0))
    painter.drawLine(QPointF(cx - 2.0, y_top + 1.0), QPointF(cx + 2.0, y_top + 1.0))


class RulerEndCapWidget(QWidget):
    """
    Eigenständiges, klickbares End-Kapsel-Widget links oder rechts am Zeilenlineal.
    Zeichnet bis zu 3 runde, thematisch gestaltete Bedienelemente — das große 60-FPS-Overlay
    bleibt dadurch zu 100 % maus-transparent.
    """

    slotChanged = Signal(str, int, str)  # side ('left'|'right'), slot_index (0..2), action_id ("" = leer)
    resetSlotsRequested = Signal()

    BTN_DIAMETER = 24
    BTN_GAP = 5
    PAD_X = 7
    PAD_Y = 4

    def __init__(self, side: str, editor: Any):
        super().__init__(editor)
        self.side = "left" if side == "left" else "right"
        self.editor = editor
        self._slot_ids: list[str] = ["", "", ""]
        self._actions_registry: dict[str, RulerAction] = {}
        self._visible_entries: list[tuple[int, RulerAction]] = []
        self._active_flags: dict[int, bool] = {}
        self._hover_idx: int = -1  # Index in _visible_entries (-1 = keiner)
        self._hover_empty_anchor: bool = False

        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._recompute_size()

    def set_data(
        self,
        slot_ids: list[str],
        actions_registry: dict[str, RulerAction],
    ) -> None:
        cleaned = [str(s or "").strip() for s in (slot_ids or [])[:3]]
        while len(cleaned) < 3:
            cleaned.append("")
        self._slot_ids = cleaned
        self._actions_registry = actions_registry
        self._rebuild_visible_entries()
        self.refresh_active_states()

    def _rebuild_visible_entries(self) -> None:
        self._visible_entries = []
        for idx, aid in enumerate(self._slot_ids):
            if not aid:
                continue
            action = self._actions_registry.get(aid)
            if action is not None:
                self._visible_entries.append((idx, action))
        self._recompute_size()

    def _recompute_size(self) -> None:
        count = len(self._visible_entries)
        if count > 0:
            w = 2 * self.PAD_X + count * self.BTN_DIAMETER + (count - 1) * self.BTN_GAP
        else:
            # Dezenter kleiner Rechtsklick-Anker, falls alle 3 Slots leer sind
            w = 18
        h = self.BTN_DIAMETER + 2 * self.PAD_Y
        self.setFixedSize(w, h)
        self.update()

    def visible_action_ids(self) -> list[str]:
        return [act.action_id for _idx, act in self._visible_entries]

    def refresh_active_states(self) -> None:
        changed = False
        new_flags: dict[int, bool] = {}
        for slot_idx, action in self._visible_entries:
            active = False
            if callable(action.is_active):
                try:
                    active = bool(action.is_active())
                except Exception:
                    active = False
            new_flags[slot_idx] = active
            if self._active_flags.get(slot_idx) != active:
                changed = True
        if len(new_flags) != len(self._active_flags):
            changed = True
        self._active_flags = new_flags
        if changed:
            self.update()

    def _button_rect(self, vis_idx: int) -> QRectF:
        x = float(self.PAD_X + vis_idx * (self.BTN_DIAMETER + self.BTN_GAP))
        y = float(self.PAD_Y)
        return QRectF(x, y, float(self.BTN_DIAMETER), float(self.BTN_DIAMETER))

    def _hit_test(self, pos: QPointF) -> int:
        for vis_idx in range(len(self._visible_entries)):
            r = self._button_rect(vis_idx)
            center = r.center()
            dx = pos.x() - center.x()
            dy = pos.y() - center.y()
            rad = self.BTN_DIAMETER * 0.5 + 1.5
            if dx * dx + dy * dy <= rad * rad:
                return vis_idx
        return -1

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        theme = self.editor.theme
        style = normalize_ruler_style(getattr(theme, "ruler_style", "acryl"))
        pal = _style_palette(style, theme)

        if not self._visible_entries:
            # Unauffälliger kleiner Punkt zum Wiederbelegen per Rechtsklick
            dot_alpha = 175 if self._hover_empty_anchor else 55
            c = QColor(pal["btn_border"])  # type: ignore[arg-type]
            c.setAlpha(dot_alpha)
            painter.setPen(QPen(c, 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            center = QPointF(self.width() * 0.5, self.height() * 0.5)
            painter.drawEllipse(center, 6.0, 6.0)
            painter.drawLine(QPointF(center.x() - 2.5, center.y()), QPointF(center.x() + 2.5, center.y()))
            painter.drawLine(QPointF(center.x(), center.y() - 2.5), QPointF(center.x(), center.y() + 2.5))
            painter.end()
            return

        # Stilspezifische Fassung/Halterung hinter den runden Knöpfen (bündig zum Zeilenlineal)
        self._draw_cap_housing(painter, style, pal)

        for vis_idx, (slot_idx, action) in enumerate(self._visible_entries):
            rect = self._button_rect(vis_idx)
            is_hover = vis_idx == self._hover_idx
            is_active = bool(self._active_flags.get(slot_idx, False))
            self._draw_round_button(painter, rect, action, style, pal, is_hover, is_active)

        painter.end()

    def _draw_cap_housing(
        self,
        painter: QPainter,
        style: str,
        pal: dict[str, QColor | bool],
    ) -> None:
        """Zeichnet die zum ruler_style passende End-Kapsel-Halterung unter den runden Knöpfen."""
        w = float(self.width())
        h = float(self.height())
        box = QRectF(1.5, 1.5, w - 3.0, h - 3.5)

        def _housing_path(rect: QRectF) -> QPainterPath:
            p = QPainterPath()
            if style == "hud":
                cut = 6.0
                p.moveTo(rect.left() + cut, rect.top())
                p.lineTo(rect.right() - cut, rect.top())
                p.lineTo(rect.right(), rect.top() + cut)
                p.lineTo(rect.right(), rect.bottom() - cut)
                p.lineTo(rect.right() - cut, rect.bottom())
                p.lineTo(rect.left() + cut, rect.bottom())
                p.lineTo(rect.left(), rect.bottom() - cut)
                p.lineTo(rect.left(), rect.top() + cut)
                p.closeSubpath()
            else:
                rad = min(rect.height() * 0.48, 13.0)
                p.addRoundedRect(rect, rad, rad)
            return p

        # 1. Dezenter Schlagschatten unter der Fassung
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 12, 10, 44))
        painter.drawPath(_housing_path(box.translated(0.0, 1.8)))

        # 2. Kleine Anschluss-Brücke zum Lineal-Ende (rechts bei linker Kapsel, links bei rechter)
        bridge_h = 11.0
        bridge_y = (h - bridge_h) * 0.5
        bridge_x = w - 6.0 if self.side == "left" else 0.0
        bridge_rect = QRectF(bridge_x, bridge_y, 6.0, bridge_h)

        c_top = QColor(pal["bar_top"])  # type: ignore[arg-type]
        c_bot = QColor(pal["bar_bot"])  # type: ignore[arg-type]
        base_alpha = min(240, int(pal["bar_alpha"]) + 18)  # type: ignore[arg-type]
        c_top.setAlpha(base_alpha)
        c_bot.setAlpha(base_alpha)

        grad = QLinearGradient(0.0, box.top(), 0.0, box.bottom())
        grad.setColorAt(0.0, c_top)
        grad.setColorAt(1.0, c_bot)

        b_top = QColor(pal["border_top"])  # type: ignore[arg-type]
        b_top.setAlpha(205)
        b_bot = QColor(pal["border_bot"])  # type: ignore[arg-type]
        b_bot.setAlpha(185)

        brass_pm = _get_brass_ruler_pixmap() if style == "brass" else None
        if brass_pm is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(bridge_rect.toRect(), brass_pm)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(b_bot, 0.9))
            painter.drawRect(bridge_rect)
        else:
            painter.setBrush(QBrush(grad))
            painter.setPen(QPen(b_bot, 0.9))
            painter.drawRect(bridge_rect)

        # 3. Haupt-Gehäuse der End-Kapsel
        hp = _housing_path(box)
        if brass_pm is not None:
            painter.save()
            painter.setClipPath(hp)
            painter.drawPixmap(box.toRect(), brass_pm)
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(b_bot, 1.3))
            painter.drawPath(hp)
        else:
            painter.setBrush(QBrush(grad))
            painter.setPen(QPen(b_top if style in ("hud", "wood_brass", "christmas") else b_bot, 1.15))
            painter.drawPath(hp)

        # 4. Stilspezifischer Oberflächen-Glanz
        painter.setClipPath(hp)
        if style == "wood_brass":
            painter.setPen(QPen(QColor(40, 22, 10, 44), 0.8))
            for dy in (7.0, 14.0, 21.0):
                painter.drawLine(QPointF(box.left(), box.top() + dy), QPointF(box.right(), box.top() + dy))
            brass_hi = QColor(pal["border_top"])  # type: ignore[arg-type]
            brass_hi.setAlpha(190)
            painter.fillRect(QRectF(box.left(), box.top(), box.width(), 2.0), brass_hi)
        elif style == "christmas":
            # Edle goldene Doppel-Zierlinie & festlicher Samt-Glanz
            gold_hi = QColor(pal["border_top"])  # type: ignore[arg-type]
            gold_hi.setAlpha(210)
            painter.fillRect(QRectF(box.left(), box.top(), box.width(), 2.0), gold_hi)
            painter.fillRect(QRectF(box.left(), box.bottom() - 1.6, box.width(), 1.6), QColor(230, 195, 107, 115))
            pin_x = box.left() + 3.8 if self.side == "left" else box.right() - 3.8
            painter.setPen(QPen(QColor(238, 206, 122, 220), 0.8))
            painter.setBrush(QColor(180, 32, 42, 235))
            painter.drawEllipse(QPointF(pin_x, box.center().y()), 1.6, 1.6)
        elif style == "brass":
            painter.fillRect(QRectF(box.left(), box.top() + 1.0, box.width(), 2.0), QColor(255, 240, 195, 78))
            rivet_x = box.left() + 3.5 if self.side == "left" else box.right() - 3.5
            painter.setPen(QPen(QColor(78, 56, 20, 190), 0.8))
            painter.setBrush(QColor(248, 224, 162, 200))
            painter.drawEllipse(QPointF(rivet_x, box.center().y()), 1.5, 1.5)
        elif style == "hud":
            glow = QColor(pal["border_top"])  # type: ignore[arg-type]
            glow.setAlpha(42)
            painter.fillRect(QRectF(box.left(), box.top(), box.width(), 3.0), glow)
        elif style == "steel":
            painter.fillRect(QRectF(box.left(), box.top() + 1.0, box.width(), 1.8), QColor(255, 255, 255, 42))
        else:
            painter.fillRect(QRectF(box.left(), box.top() + 1.0, box.width(), 3.0), QColor(255, 255, 255, 68))

        painter.restore()

    def _draw_round_button(
        self,
        painter: QPainter,
        rect: QRectF,
        action: RulerAction,
        style: str,
        pal: dict[str, QColor | bool],
        is_hover: bool,
        is_active: bool,
    ) -> None:
        # Dezenter Schlagschatten unter dem Knopf
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 12, 10, 46))
        painter.drawEllipse(rect.translated(0.0, 1.4))

        # Füllung
        if is_active:
            bg = QColor(pal["btn_bg_active"])  # type: ignore[arg-type]
        elif is_hover:
            bg = QColor(pal["btn_bg_hover"])  # type: ignore[arg-type]
        else:
            bg = QColor(pal["btn_bg"])  # type: ignore[arg-type]

        grad = QRadialGradient(rect.center() - QPointF(2.5, 3.0), rect.width() * 0.72)
        grad.setColorAt(0.0, bg.lighter(112))
        grad.setColorAt(1.0, bg.darker(106))

        border = QColor(pal["btn_border_active"] if is_active else pal["btn_border"])  # type: ignore[arg-type]
        pen_w = 1.8 if is_active else (1.4 if is_hover else 1.1)

        brass_pm = _get_brass_ruler_pixmap() if style == "brass" else None
        inner_rect = rect.adjusted(0.8, 0.8, -0.8, -0.8)
        if brass_pm is not None:
            # 1. Äußerer fotorealistischer Antik-Messing-Ring
            painter.save()
            circ = QPainterPath()
            circ.addEllipse(inner_rect)
            painter.setClipPath(circ)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(inner_rect.toRect(), brass_pm)
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(border, pen_w))
            painter.drawEllipse(inner_rect)

            # 2. Kontrastreiches Tasten-Inlay innen (Ebenholz-Bronze bzw. Gold-Elfenbein wenn aktiv)
            inlay_rect = inner_rect.adjusted(2.5, 2.5, -2.5, -2.5)
            inlay_grad = QRadialGradient(
                inlay_rect.center() - QPointF(2.0, 2.5), inlay_rect.width() * 0.78
            )
            inlay_grad.setColorAt(0.0, bg.lighter(122))
            inlay_grad.setColorAt(1.0, bg.darker(115))
            ring_col = QColor("#E8C87A") if not is_active else QColor("#6E4B18")
            ring_col.setAlpha(210)
            painter.setBrush(QBrush(inlay_grad))
            painter.setPen(QPen(ring_col, 0.9))
            painter.drawEllipse(inlay_rect)
        elif style == "christmas":
            # Festliche Christbaumkugel- / Siegelwachs-Bubbel mit Goldfassung & Glasglanz
            # 1. Äußere Goldfassung
            gold_grad = QLinearGradient(inner_rect.topLeft(), inner_rect.bottomRight())
            gold_grad.setColorAt(0.0, QColor("#F8DF98"))
            gold_grad.setColorAt(0.5, QColor("#CFA348"))
            gold_grad.setColorAt(1.0, QColor("#7D5B1C"))
            painter.setBrush(QBrush(gold_grad))
            painter.setPen(QPen(QColor("#5C4112") if not is_active else QColor("#FFF4C8"), 1.0))
            painter.drawEllipse(inner_rect)

            # 2. Innerer rubinroter / goldener Glaskugel-Körper
            bauble_rect = inner_rect.adjusted(2.0, 2.0, -2.0, -2.0)
            bauble_grad = QRadialGradient(
                bauble_rect.center() - QPointF(2.8, 3.2),
                bauble_rect.width() * 0.78,
            )
            bauble_grad.setColorAt(0.0, bg.lighter(145))
            bauble_grad.setColorAt(0.45, bg)
            bauble_grad.setColorAt(1.0, bg.darker(145))
            painter.setBrush(QBrush(bauble_grad))
            painter.setPen(QPen(QColor("#F4D88A") if not is_active else QColor("#8A1B24"), 0.85))
            painter.drawEllipse(bauble_rect)

            # 3. Glanzlicht oben links (typischer Glaskugel-Reflex)
            spec_rect = QRectF(
                bauble_rect.left() + bauble_rect.width() * 0.18,
                bauble_rect.top() + bauble_rect.height() * 0.12,
                bauble_rect.width() * 0.36,
                bauble_rect.height() * 0.22,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 252, 240, 125 if not is_active else 155))
            painter.drawEllipse(spec_rect)

            # 4. Warmes Gold-Leuchten bei Hover oder Aktiv-Status
            if is_hover or is_active:
                glow = QColor("#FFE394" if is_active else "#F0C86E")
                glow.setAlpha(115 if is_active else 75)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(glow, 2.4))
                painter.drawEllipse(rect.adjusted(0.4, 0.4, -0.4, -0.4))
        else:
            painter.setBrush(QBrush(grad))
            painter.setPen(QPen(border, pen_w))
            painter.drawEllipse(inner_rect)

        # HUD-Glow-Ring bei Hover/Aktiv
        if style == "hud" and (is_hover or is_active):
            glow = QColor(border)
            glow.setAlpha(75)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(glow, 3.0))
            painter.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))

        # Beschriftung (bei Steampunk-Messing & Weihnachten mit feinem Gravur-Schatten für maximale Schärfe)
        fg = QColor(pal["btn_fg_active"] if is_active else pal["btn_fg"])  # type: ignore[arg-type]
        font_size = 8 if len(action.label) >= 2 else 9
        font = QFont("Segoe UI", font_size, QFont.Weight.Bold if style in ("brass", "christmas") else QFont.Weight.DemiBold)
        if action.action_id == "italic":
            font.setItalic(True)
        elif action.action_id == "bold":
            font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        if style in ("brass", "christmas") and not is_active:
            painter.setPen(QColor(0, 0, 0, 165))
            painter.drawText(rect.translated(0.0, 0.8), Qt.AlignmentFlag.AlignCenter, action.label)
        painter.setPen(fg)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, action.label)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if not self._visible_entries:
            self._hover_empty_anchor = True
            QToolTip.showText(
                event.globalPosition().toPoint(),
                "Lineal-Endknöpfe (Rechtsklick zum Belegen)",
                self,
            )
            self.update()
            return

        idx = self._hit_test(pos)
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()
        if idx >= 0:
            _slot_idx, action = self._visible_entries[idx]
            tip = action.tooltip or action.title
            QToolTip.showText(
                event.globalPosition().toPoint(),
                f"{action.title} — {tip}\n(Rechtsklick zum Umbelegen)",
                self,
            )
        else:
            QToolTip.hideText()

    def leaveEvent(self, event):
        self._hover_idx = -1
        self._hover_empty_anchor = False
        QToolTip.hideText()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._hit_test(event.position())
            if idx >= 0:
                _slot_idx, action = self._visible_entries[idx]
                try:
                    action.callback()
                except Exception:
                    traceback.print_exc()
                self.refresh_active_states()
                event.accept()
                return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        hit = self._hit_test(QPointF(event.pos()))
        target_slot = self._visible_entries[hit][0] if hit >= 0 else None
        menu = self.build_context_menu(target_slot)
        menu.exec(event.globalPos())

    def build_context_menu(self, target_slot: int | None = None) -> QMenu:
        """Baut das Rechtsklick-Konfigurationsmenü für die Slots dieser Lineal-Seite."""
        menu = QMenu(self)
        side_label = "Links" if self.side == "left" else "Rechts"

        if target_slot is not None:
            current_id = self._slot_ids[target_slot]
            cur_act = self._actions_registry.get(current_id)
            cur_name = cur_act.title if cur_act else (current_id or "Leer")
            sub = menu.addMenu(f"Slot {target_slot + 1} ({cur_name}) belegen mit…")
            self._populate_action_submenu(sub, target_slot, current_id)
            act_clear = menu.addAction(f"Slot {target_slot + 1} leeren")
            act_clear.triggered.connect(
                lambda _checked=False, s=target_slot: self.slotChanged.emit(self.side, s, "")
            )
            menu.addSeparator()

        # Alle 3 Slots dieser Seite direkt erreichbar machen (auch leere!)
        all_sub = menu.addMenu(f"Alle Slots ({side_label}) konfigurieren")
        for s_idx in range(3):
            cid = self._slot_ids[s_idx]
            act = self._actions_registry.get(cid)
            label_cur = act.title if act else (f"{cid} (Plugin inaktiv)" if cid else "Leer")
            s_menu = all_sub.addMenu(f"Slot {s_idx + 1}: {label_cur}")
            self._populate_action_submenu(s_menu, s_idx, cid)
            s_menu.addSeparator()
            clear_a = s_menu.addAction("Slot leeren")
            clear_a.triggered.connect(
                lambda _checked=False, s=s_idx: self.slotChanged.emit(self.side, s, "")
            )

        menu.addSeparator()
        act_reset = menu.addAction("Standard-Belegung wiederherstellen")
        act_reset.triggered.connect(self.resetSlotsRequested.emit)
        return menu

    def _populate_action_submenu(self, menu: QMenu, slot_index: int, current_id: str) -> None:
        by_cat: dict[str, list[RulerAction]] = {}
        for act in self._actions_registry.values():
            by_cat.setdefault(act.category or "Sonstiges", []).append(act)

        ordered_cats = sorted(
            by_cat.keys(),
            key=lambda c: (0 if c == "Kern-Formatierung" else 1, c.lower()),
        )
        for c_idx, cat in enumerate(ordered_cats):
            if c_idx > 0:
                menu.addSeparator()
            hdr = menu.addAction(f"— {cat} —")
            hdr.setEnabled(False)
            for act in sorted(by_cat[cat], key=lambda a: a.title.lower()):
                item = menu.addAction(f"[{act.label}]  {act.title}")
                item.setCheckable(True)
                item.setChecked(act.action_id == current_id)
                item.triggered.connect(
                    lambda _checked=False, s=slot_index, aid=act.action_id: self.slotChanged.emit(
                        self.side, s, aid
                    )
                )
