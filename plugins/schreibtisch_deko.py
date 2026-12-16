from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.themes import get_app_root, get_user_themes_dir, resolve_theme_asset

PLUGIN_META = {
    "name": "Schreibtisch- & Papier-Deko",
    "version": "1.0",
    "category": "Optik & UI",
    "modes": ["publication"],
    "description": (
        "Atmosphärische Schreibtisch- und Papier-Details mit 60-FPS-Caching: "
        "Kreatives Chaos (Stufe 0–3, deterministischer Seed), 4-Ecken- & eigene PNG-Requisiten, "
        "Lampen-Lichtkegel, Sci-Fi-Scanlines, Papier-Vignette, Akten-Lochung, Korrekturrand, "
        "Mikrodots-Punktraster, Blattstapel-Kante und dezente Stempel/Wasserzeichen."
    ),
}

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "apply_in_buero": False,
    "chaos_level": 1,           # 0 = aufgeräumt, 1 = leicht belebt, 2 = kreativ, 3 = voll belebt
    "seed": 202612,
    "use_custom_pngs": True,
    "corner_deco": True,
    "lamp_cone": True,
    "scifi_scanlines": True,
    "paper_vignette": True,
    "paper_punch": "none",      # "none" | "2" | "4"
    "punch_scroll": True,
    "margin_line": "none",      # "none" | "red" | "blue"
    "microdots": False,
    "paper_stack": True,
    "watermark_text": "",
    "watermark_opacity": 6,     # 4..8 %
}

MIN_DECO_MARGIN_PX = 60.0


def normalize_deco_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if not isinstance(raw, dict):
        return cfg
    for key in (
        "enabled",
        "apply_in_buero",
        "use_custom_pngs",
        "corner_deco",
        "lamp_cone",
        "scifi_scanlines",
        "paper_vignette",
        "punch_scroll",
        "microdots",
        "paper_stack",
    ):
        if key in raw:
            cfg[key] = bool(raw[key])
    if "chaos_level" in raw:
        try:
            cfg["chaos_level"] = max(0, min(3, int(raw["chaos_level"])))
        except (TypeError, ValueError):
            pass
    if "seed" in raw:
        try:
            cfg["seed"] = int(raw["seed"])
        except (TypeError, ValueError):
            pass
    if "paper_punch" in raw:
        val = str(raw["paper_punch"]).strip().lower()
        cfg["paper_punch"] = val if val in ("none", "2", "4") else "none"
    if "margin_line" in raw:
        val = str(raw["margin_line"]).strip().lower()
        cfg["margin_line"] = val if val in ("none", "red", "blue") else "none"
    if "watermark_text" in raw:
        cfg["watermark_text"] = str(raw["watermark_text"] or "").strip()[:48]
    if "watermark_opacity" in raw:
        try:
            cfg["watermark_opacity"] = max(3, min(10, int(raw["watermark_opacity"])))
        except (TypeError, ValueError):
            pass
    return cfg


def _is_dark_color(hex_col: str) -> bool:
    c = QColor(hex_col)
    if not c.isValid():
        return False
    return (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) < 128.0


def _collect_custom_deco_pngs(theme_key: str = "") -> list[Path]:
    """
    Sammelt optionale freigestellte PNG-Requisiten aus Benutzer- & App-Deko-Ordnern.
    4-Ecken-Rahmen (*_tl/_tr/_bl/_br.png) werden ausgefiltert; themenspezifische Requisiten
    (prop_<theme>_*.png) werden bevorzugt dem jeweiligen Theme zugeordnet.
    """
    dirs = [get_user_themes_dir() / "deco", get_app_root() / "assets" / "deco"]
    corner_suffixes = ("_tl.png", "_tr.png", "_bl.png", "_br.png")
    tkey = (theme_key or "").strip().lower()
    theme_prefix = f"prop_{tkey}_" if tkey else ""

    themed_hits: list[Path] = []
    generic_hits: list[Path] = []
    seen: set[str] = set()
    for folder in dirs:
        if not folder.exists():
            continue
        for png in sorted(folder.glob("*.png")):
            key = png.name.lower()
            if key.endswith(corner_suffixes) or key in seen or not png.is_file():
                continue
            seen.add(key)
            if key.startswith("prop_"):
                if theme_prefix and key.startswith(theme_prefix):
                    themed_hits.append(png)
            else:
                generic_hits.append(png)
    return themed_hits + generic_hits


class _DeskDecoEngine:
    """Hält gecachte Ebenen (60 FPS) und rendert Schreibtisch- und Papier-Deko deterministisch."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.config: dict[str, Any] = normalize_deco_config(ctx.load_config(DEFAULT_CONFIG))
        self._desk_cache_key: tuple | None = None
        self._desk_cache_pixmap: QPixmap | None = None
        self._dots_cache_key: tuple | None = None
        self._dots_brush: QBrush | None = None
        self._png_cache: dict[str, QPixmap] = {}

    def invalidate_cache(self) -> None:
        self._desk_cache_key = None
        self._desk_cache_pixmap = None
        self._dots_cache_key = None
        self._dots_brush = None

    def clear_all_caches(self) -> None:
        self.invalidate_cache()
        self._png_cache.clear()

    def update_config(self, new_cfg: dict[str, Any], *, persist: bool = True) -> None:
        self.config = normalize_deco_config(new_cfg)
        self.invalidate_cache()
        if persist:
            self.ctx.save_config(self.config)
        ed = getattr(self.ctx, "editor", None)
        if ed is not None:
            ed.viewport().update()

    def reshuffle(self) -> int:
        new_seed = random.SystemRandom().randint(1000, 999999)
        updated = dict(self.config)
        updated["seed"] = new_seed
        self.update_config(updated, persist=True)
        return new_seed

    def _should_draw_for_theme(self, theme: Any) -> bool:
        if not self.config.get("enabled", True):
            return False
        tkey = str(getattr(theme, "key", "") or "").strip().lower()
        if tkey == "buero" and not self.config.get("apply_in_buero", False):
            return False
        return True

    def _load_cached_pixmap(self, path: Path) -> QPixmap | None:
        key = str(path)
        if key not in self._png_cache:
            pm = QPixmap(key)
            self._png_cache[key] = pm if not pm.isNull() else QPixmap()
        pm = self._png_cache[key]
        return None if pm.isNull() else pm

    # ------------------------------------------------------------------
    # 1. Schreibtisch-Ebene (unter Papierblatt & Blattschatten)
    # ------------------------------------------------------------------
    def render_desk(self, painter: QPainter, info: dict[str, Any]) -> None:
        theme = info.get("theme")
        if not self._should_draw_for_theme(theme):
            return

        vw = max(1, int(round(float(info.get("viewport_w", 0)))))
        vh = max(1, int(round(float(info.get("viewport_h", 0)))))
        paper_left = float(info.get("paper_left", 0.0))
        paper_w = float(info.get("paper_w", 0.0))
        paper_top_y = float(info.get("paper_top_y", 0.0))
        top_space = max(0, int(round(paper_top_y)) // 16)

        tkey = str(getattr(theme, "key", "") or "")
        cfg = self.config
        cache_key = (
            vw,
            vh,
            int(round(paper_left)),
            int(round(paper_w)),
            top_space,
            tkey,
            str(getattr(theme, "desk_bg", "")),
            str(getattr(theme, "ruler_style", "")),
            str(getattr(theme, "desk_deco_tl", "")),
            str(getattr(theme, "desk_deco_tr", "")),
            str(getattr(theme, "desk_deco_bl", "")),
            str(getattr(theme, "desk_deco_br", "")),
            int(cfg["chaos_level"]),
            int(cfg["seed"]),
            bool(cfg["use_custom_pngs"]),
            bool(cfg["corner_deco"]),
            bool(cfg["lamp_cone"]),
            bool(cfg["scifi_scanlines"]),
        )

        if self._desk_cache_pixmap is None or self._desk_cache_key != cache_key:
            pm = QPixmap(vw, vh)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            self._build_desk_layer(p, vw, vh, paper_left, paper_w, paper_top_y, theme)
            p.end()
            self._desk_cache_pixmap = pm
            self._desk_cache_key = cache_key

        painter.drawPixmap(0, 0, self._desk_cache_pixmap)

    def _build_desk_layer(
        self,
        painter: QPainter,
        vw: int,
        vh: int,
        paper_left: float,
        paper_w: float,
        paper_top_y: float,
        theme: Any,
    ) -> None:
        cfg = self.config
        tkey = str(getattr(theme, "key", "") or "").lower()
        dark_desk = _is_dark_color(str(getattr(theme, "desk_bg", "#222222")))

        # A) Schreibtischlampen-Lichtkegel (QRadialGradient)
        if cfg["lamp_cone"]:
            cx = float(vw) * 0.5
            cy = float(vh) * 0.16
            rad = max(float(vw), float(vh)) * 0.72
            grad = QRadialGradient(QPointF(cx, cy), rad)
            if tkey == "scifi":
                grad.setColorAt(0.0, QColor(60, 210, 255, 24))
                grad.setColorAt(0.55, QColor(20, 80, 120, 8))
                grad.setColorAt(1.0, QColor(0, 5, 12, 58))
            elif dark_desk:
                grad.setColorAt(0.0, QColor(255, 224, 168, 30))
                grad.setColorAt(0.52, QColor(255, 210, 145, 8))
                grad.setColorAt(1.0, QColor(6, 5, 4, 68))
            else:
                grad.setColorAt(0.0, QColor(255, 248, 228, 26))
                grad.setColorAt(0.65, QColor(255, 248, 228, 0))
                grad.setColorAt(1.0, QColor(35, 28, 20, 28))
            painter.fillRect(QRectF(0.0, 0.0, float(vw), float(vh)), grad)

        # B) Dezente Sci-Fi-HUD-Scanlines (2–3 % Deckkraft)
        if cfg["scifi_scanlines"] and (
            tkey == "scifi" or str(getattr(theme, "ruler_style", "")).lower() == "hud"
        ):
            painter.setPen(QPen(QColor(110, 230, 255, 7), 1.0))
            for y in range(0, vh, 3):
                painter.drawLine(0, y, vw, y)

        left_margin = paper_left
        right_edge = paper_left + paper_w
        right_margin = float(vw) - right_edge

        # C) 4-Ecken-Schreibtisch-Deko aus Theme (sichtbar ab >= 42 px Seitenrand oder oben ab >= 80 px Kopfraum)
        if cfg["corner_deco"]:
            self._draw_corner_decos(painter, vw, vh, left_margin, right_margin, paper_top_y, theme)

        # D) Deterministisches „Kreatives Chaos“ (Stufe 1..3)
        chaos = int(cfg["chaos_level"])
        if chaos <= 0:
            return

        rng = random.Random(int(cfg["seed"]))
        custom_pngs = _collect_custom_deco_pngs(tkey) if cfg["use_custom_pngs"] else []

        # Verfügbare Seiten mit genügend Rand (>= 60 px) sowie freier Schreibtisch oberhalb des Blattes
        sides: list[str] = []
        if left_margin >= MIN_DECO_MARGIN_PX:
            sides.append("left")
        if right_margin >= MIN_DECO_MARGIN_PX:
            sides.append("right")
        has_top_desk = paper_top_y >= 160.0 and vw >= 480
        if not sides and not has_top_desk:
            return

        # Anzahl Requisiten nach Chaos-Stufe
        count_map = {1: 3, 2: 6, 3: 10}
        total_items = count_map.get(chaos, 3)

        # Requisiten-Pool: in Steampunk & Weihnachten haben echte fotorealistische PNG-Requisiten Vorrang
        photoreal_prop_theme = tkey in ("steampunk", "christmas")
        if photoreal_prop_theme and custom_pngs:
            total_items = max(total_items, len(custom_pngs))
        prop_types = (
            ["under_sheet", "coffee_ring", "under_sheet"]
            if photoreal_prop_theme
            else ["under_sheet", "postit", "coffee_ring", "paperclip", "pencil_marks"]
        )
        used_y: dict[str, list[float]] = {"left": [], "right": []}
        png_deck = list(custom_pngs)
        rng.shuffle(png_deck)

        # 1) Freier oberer Schreibtisch (z. B. im Schreibmaschinen-Modus oder bei schmalen Seitenrändern):
        #    Fotorealistische Theme-Requisiten liegen organisch & natürlich verteilt auf dem Holz oberhalb des Blattes.
        if has_top_desk and png_deck and (not sides or photoreal_prop_theme):
            top_count = len(png_deck) if not sides else min(2, max(1, len(png_deck) // 2))
            top_props: list[Path] = []
            # Großen Tannenzweig bevorzugt auf den freien oberen Schreibtisch legen
            pine_idx = next(
                (i for i, p in enumerate(png_deck) if "tannenzweig" in p.stem.lower()),
                -1,
            )
            if pine_idx >= 0 and top_count > 0:
                top_props.append(png_deck.pop(pine_idx))
            while len(top_props) < top_count and png_deck:
                top_props.append(png_deck.pop(0))
            # Zufällige Reihenfolge, damit der Zweig nicht immer an derselben Ecke klebt
            rng.shuffle(top_props)

            corner_pad = 165.0 if cfg["corner_deco"] else 48.0
            span_left = min(float(vw) * 0.16, corner_pad)
            span_right = max(span_left + 160.0, float(vw) - span_left)
            usable_w = max(160.0, span_right - span_left)
            # Volle freie Holz-Tiefe oberhalb des Blattes nutzen (organisch gestaffelt statt Perlenkette)
            y_min_base = 82.0
            y_max_base = max(y_min_base + 40.0, min(paper_top_y - 78.0, float(vh) * 0.56))

            placed: list[tuple[float, float, float]] = []  # (cx, cy, radius)
            for png_path in top_props:
                is_pine = "tannenzweig" in png_path.stem.lower()
                # Großer, üppiger Tannenzweig (bis 320 px), übrige Requisiten harmonisch 120–152 px
                target_avail = (
                    min(320.0, max(180.0, paper_top_y - 26.0))
                    if is_pine
                    else min(152.0, max(96.0, paper_top_y * 0.42))
                )
                radius = target_avail * 0.48
                x_lo = max(span_left + radius * 0.65, 64.0)
                x_hi = max(x_lo + 10.0, min(span_right - radius * 0.65, float(vw) - 64.0))
                y_lo = max(y_min_base, radius * 0.62)
                y_hi = max(y_lo + 16.0, min(y_max_base, paper_top_y - radius * 0.55))

                best_pt = (rng.uniform(x_lo, x_hi), rng.uniform(y_lo, y_hi))
                best_clearance = -1e9
                for _attempt in range(28):
                    cand_x = rng.uniform(x_lo, x_hi)
                    cand_y = rng.uniform(y_lo, y_hi)
                    # Abstand zu den oberen Eckbeschlägen wahren
                    if cfg["corner_deco"] and cand_y < 145.0:
                        if cand_x < 185.0 or cand_x > float(vw) - 185.0:
                            continue
                    if not placed:
                        best_pt = (cand_x, cand_y)
                        break
                    min_gap = min(
                        math.hypot(cand_x - px, cand_y - py) - (radius + pr + 18.0)
                        for px, py, pr in placed
                    )
                    if min_gap >= 0.0:
                        best_pt = (cand_x, cand_y)
                        break
                    if min_gap > best_clearance:
                        best_clearance = min_gap
                        best_pt = (cand_x, cand_y)

                cx, cy = best_pt
                placed.append((cx, cy, radius))
                self._draw_custom_png_prop_at(painter, png_path, cx, cy, target_avail, rng)

            if not sides:
                return

        if not sides:
            return

        for idx in range(total_items):
            side = sides[idx % len(sides)]
            margin = left_margin if side == "left" else right_margin

            # Y-Position mit Abstandsschutz gegen Ecken & Klumpenbildung
            y_lo = 135.0 if (cfg["corner_deco"] and vh > 440) else 54.0
            y_hi = max(y_lo + 40.0, float(vh) - (145.0 if (cfg["corner_deco"] and vh > 440) else 96.0))
            y = rng.uniform(y_lo, y_hi)
            for _ in range(8):
                if all(abs(y - prev) > 95.0 for prev in used_y[side]):
                    break
                y = rng.uniform(y_lo, y_hi)
            used_y[side].append(y)

            # In Steampunk & Weihnachten zuerst alle themenspezifischen PNG-Requisiten zeigen
            if png_deck and (photoreal_prop_theme or idx % 3 == 2 or (chaos >= 2 and rng.random() < 0.35)):
                png_path = png_deck.pop(0)
                self._draw_custom_png_prop(
                    painter, png_path, side, margin, right_edge, y, rng
                )
                continue

            kind = prop_types[idx % len(prop_types)] if idx < len(prop_types) else rng.choice(prop_types)
            if kind == "under_sheet":
                self._draw_under_sheet(painter, side, paper_left, right_edge, y, rng, dark_desk)
            elif kind == "postit":
                self._draw_postit(painter, side, margin, right_edge, y, rng, dark_desk, tkey)
            elif kind == "coffee_ring":
                self._draw_coffee_ring(painter, side, margin, right_edge, y, rng, dark_desk)
            elif kind == "paperclip":
                self._draw_paperclip(painter, side, margin, right_edge, y, rng, dark_desk)
            else:
                self._draw_pencil_marks(painter, side, margin, right_edge, y, rng, dark_desk, theme)

    def _draw_corner_decos(
        self,
        painter: QPainter,
        vw: int,
        vh: int,
        left_margin: float,
        right_margin: float,
        paper_top_y: float,
        theme: Any,
    ) -> None:
        corners = (
            ("desk_deco_tl", "left", "top", left_margin),
            ("desk_deco_tr", "right", "top", right_margin),
            ("desk_deco_bl", "left", "bottom", left_margin),
            ("desk_deco_br", "right", "bottom", right_margin),
        )
        for field_name, h_side, v_side, avail in corners:
            has_top_room = v_side == "top" and paper_top_y >= 80.0
            if avail < 42.0 and not has_top_room:
                continue
            ref = str(getattr(theme, field_name, "") or "").strip()
            if not ref:
                continue
            path = resolve_theme_asset(ref, subdirs=("", "deco", "textures/deco", "images"))
            if path is None:
                continue
            pm = self._load_cached_pixmap(path)
            if pm is None:
                continue
            eff_space = max(avail - 6.0, (paper_top_y - 12.0) if has_top_room else 0.0)
            max_dim = int(min(176.0, max(54.0, eff_space)))
            scaled = pm.scaled(
                max_dim,
                max_dim,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = 0 if h_side == "left" else max(0, vw - scaled.width())
            y = 0 if v_side == "top" else max(0, vh - scaled.height())
            painter.save()
            painter.setOpacity(0.92)
            painter.drawPixmap(x, y, scaled)
            painter.restore()

    def _draw_custom_png_prop_at(
        self,
        painter: QPainter,
        path: Path,
        cx: float,
        cy: float,
        avail_space: float,
        rng: random.Random,
    ) -> None:
        pm = self._load_cached_pixmap(path)
        if pm is None:
            return
        is_pine = "tannenzweig" in path.stem.lower()
        max_cap = 320.0 if is_pine else 152.0
        max_dim = int(min(max_cap, max(72.0, avail_space)))
        scaled = pm.scaled(
            max_dim,
            max_dim,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        angle = rng.uniform(-34.0, 34.0) if is_pine else rng.uniform(-28.0, 28.0)
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(angle)
        shadow_r = min(scaled.width(), scaled.height()) * 0.42
        sh_grad = QRadialGradient(QPointF(4.0, 6.0), shadow_r)
        sh_grad.setColorAt(0.0, QColor(0, 0, 0, 88))
        sh_grad.setColorAt(0.7, QColor(0, 0, 0, 42))
        sh_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(sh_grad))
        painter.drawEllipse(QPointF(4.0, 6.0), shadow_r, shadow_r)

        painter.setOpacity(0.95)
        painter.drawPixmap(int(-scaled.width() * 0.5), int(-scaled.height() * 0.5), scaled)
        painter.restore()

    def _draw_custom_png_prop(
        self,
        painter: QPainter,
        path: Path,
        side: str,
        margin: float,
        right_edge: float,
        y: float,
        rng: random.Random,
    ) -> None:
        pm = self._load_cached_pixmap(path)
        if pm is None:
            return
        max_cap = 220.0 if "tannenzweig" in path.stem.lower() else 156.0
        max_dim = int(min(max_cap, max(54.0, margin - 10.0)))
        scaled = pm.scaled(
            max_dim,
            max_dim,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        cx = (
            rng.uniform(scaled.width() * 0.5 + 8.0, max(scaled.width() * 0.5 + 10.0, margin - scaled.width() * 0.5 - 8.0))
            if side == "left"
            else right_edge + rng.uniform(scaled.width() * 0.5 + 8.0, max(scaled.width() * 0.5 + 10.0, margin - scaled.width() * 0.5 - 8.0))
        )
        angle = rng.uniform(-18.0, 18.0)
        painter.save()
        painter.translate(cx, y)
        painter.rotate(angle)
        # Sanfter Schlagschatten unter dem fotorealistischen Objekt
        shadow_r = min(scaled.width(), scaled.height()) * 0.42
        sh_grad = QRadialGradient(QPointF(4.0, 6.0), shadow_r)
        sh_grad.setColorAt(0.0, QColor(0, 0, 0, 88))
        sh_grad.setColorAt(0.7, QColor(0, 0, 0, 42))
        sh_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(sh_grad))
        painter.drawEllipse(QPointF(4.0, 6.0), shadow_r, shadow_r)

        painter.setOpacity(0.95)
        painter.drawPixmap(int(-scaled.width() * 0.5), int(-scaled.height() * 0.5), scaled)
        painter.restore()

    @staticmethod
    def _draw_under_sheet(
        painter: QPainter,
        side: str,
        paper_left: float,
        right_edge: float,
        y: float,
        rng: random.Random,
        dark_desk: bool,
    ) -> None:
        """Halb unter dem Hauptblatt hervorschauende Karteikarte / Unterlage."""
        card_w = rng.uniform(86.0, 126.0)
        card_h = rng.uniform(58.0, 86.0)
        angle = rng.uniform(-14.0, 14.0)
        anchor_x = paper_left - rng.uniform(14.0, 32.0) if side == "left" else right_edge + rng.uniform(14.0, 32.0)

        painter.save()
        painter.translate(anchor_x, y)
        painter.rotate(angle)
        rect = QRectF(-card_w * 0.5, -card_h * 0.5, card_w, card_h)

        # Weicher Schlagschatten
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 52 if dark_desk else 32))
        painter.drawRoundedRect(rect.translated(3.0, 4.0), 2.0, 2.0)

        fill = QColor("#D7CEBC") if dark_desk else QColor("#F3ECE0")
        fill.setAlpha(218 if dark_desk else 235)
        border = QColor("#8D8270")
        border.setAlpha(155)
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(border, 0.9))
        painter.drawRoundedRect(rect, 2.0, 2.0)

        # Feine Karteikarten-Linierung
        painter.setPen(QPen(QColor(115, 130, 150, 70), 0.7))
        for ly in range(int(rect.top()) + 14, int(rect.bottom()) - 8, 10):
            painter.drawLine(QPointF(rect.left() + 7.0, float(ly)), QPointF(rect.right() - 7.0, float(ly)))
        painter.restore()

    @staticmethod
    def _draw_postit(
        painter: QPainter,
        side: str,
        margin: float,
        right_edge: float,
        y: float,
        rng: random.Random,
        dark_desk: bool,
        theme_key: str,
    ) -> None:
        """Leicht schräge Haftnotiz mit weichem Schatten und angedeuteten Notizzeilen."""
        sz = min(rng.uniform(54.0, 74.0), max(42.0, margin - 16.0))
        pad = sz * 0.5 + 8.0
        cx = (
            rng.uniform(pad, max(pad + 2.0, margin - pad))
            if side == "left"
            else right_edge + rng.uniform(pad, max(pad + 2.0, margin - pad))
        )
        angle = rng.uniform(-11.0, 11.0)

        if theme_key == "scifi":
            body = QColor("#1D4459")
            stripe = QColor("#35C2E3")
            ink = QColor("#9CE8FA")
        elif dark_desk:
            body = rng.choice([QColor("#C8B46C"), QColor("#B9A26B"), QColor("#9EB59B")])
            stripe = body.darker(114)
            ink = QColor("#3A3122")
        else:
            body = rng.choice([QColor("#F7E99B"), QColor("#F3D999"), QColor("#DCE8C8")])
            stripe = body.darker(108)
            ink = QColor("#4A4030")

        rect = QRectF(-sz * 0.5, -sz * 0.5, sz, sz)
        painter.save()
        painter.translate(cx, y)
        painter.rotate(angle)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 56 if dark_desk else 30))
        painter.drawRect(rect.translated(2.5, 3.5))

        body.setAlpha(224)
        painter.setBrush(QBrush(body))
        painter.setPen(QPen(stripe, 0.8))
        painter.drawRect(rect)

        stripe.setAlpha(155)
        painter.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 9.0), stripe)

        # Angedeutete handschriftliche Notizzeilen
        ink.setAlpha(85)
        painter.setPen(QPen(ink, 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for i in range(3):
            ly = rect.top() + 18.0 + i * 10.0
            if ly < rect.bottom() - 8.0:
                w_line = rng.uniform(rect.width() * 0.42, rect.width() * 0.72)
                painter.drawLine(QPointF(rect.left() + 8.0, ly), QPointF(rect.left() + 8.0 + w_line, ly))
        painter.restore()

    @staticmethod
    def _draw_coffee_ring(
        painter: QPainter,
        side: str,
        margin: float,
        right_edge: float,
        y: float,
        rng: random.Random,
        dark_desk: bool,
    ) -> None:
        """Dezenter, realistischer Kaffeetassen-Ring auf dem Schreibtisch."""
        radius = min(rng.uniform(22.0, 32.0), max(16.0, margin * 0.38))
        pad = radius + 8.0
        cx = (
            rng.uniform(pad, max(pad + 2.0, margin - pad))
            if side == "left"
            else right_edge + rng.uniform(pad, max(pad + 2.0, margin - pad))
        )
        stain = QColor("#8B5A2B") if not dark_desk else QColor("#C49464")
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        c1 = QColor(stain)
        c1.setAlpha(28 if not dark_desk else 22)
        painter.setPen(QPen(c1, 2.8))
        painter.drawEllipse(QPointF(cx, y), radius, radius * 0.96)

        c2 = QColor(stain)
        c2.setAlpha(42 if not dark_desk else 30)
        painter.setPen(QPen(c2, 1.1))
        painter.drawEllipse(QPointF(cx + 1.2, y - 0.8), radius - 1.5, radius * 0.95)

        # 2 winzige Kaffeespritzer daneben
        painter.setPen(Qt.PenStyle.NoPen)
        c3 = QColor(stain)
        c3.setAlpha(38)
        painter.setBrush(QBrush(c3))
        for _ in range(2):
            ang = rng.uniform(0, math.tau)
            dist = radius + rng.uniform(4.0, 9.0)
            painter.drawEllipse(QPointF(cx + math.cos(ang) * dist, y + math.sin(ang) * dist), 1.6, 1.4)
        painter.restore()

    @staticmethod
    def _draw_paperclip(
        painter: QPainter,
        side: str,
        margin: float,
        right_edge: float,
        y: float,
        rng: random.Random,
        dark_desk: bool,
    ) -> None:
        """Kleine metallische Büroklammer mit Schlagschatten."""
        pad = 22.0
        cx = (
            rng.uniform(pad, max(pad + 2.0, margin - pad))
            if side == "left"
            else right_edge + rng.uniform(pad, max(pad + 2.0, margin - pad))
        )
        angle = rng.uniform(0.0, 360.0)
        path = QPainterPath()
        path.moveTo(-10.0, -3.5)
        path.lineTo(10.0, -3.5)
        path.arcTo(QRectF(6.5, -3.5, 7.0, 7.0), 90, -180)
        path.lineTo(-8.0, 3.5)
        path.arcTo(QRectF(-11.0, -2.5, 6.0, 6.0), 270, -180)
        path.lineTo(6.5, -2.5)

        painter.save()
        painter.translate(cx, y)
        painter.rotate(angle)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 55 if dark_desk else 36), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(path.translated(1.2, 1.8))

        metal = QColor("#D4D8DF") if dark_desk else QColor("#7E8690")
        metal.setAlpha(210)
        painter.setPen(QPen(metal, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(path)
        painter.restore()

    @staticmethod
    def _draw_pencil_marks(
        painter: QPainter,
        side: str,
        margin: float,
        right_edge: float,
        y: float,
        rng: random.Random,
        dark_desk: bool,
        theme: Any,
    ) -> None:
        """Dezenter Korrekturstift / Randstrich-Satz auf dem Schreibtisch."""
        pad = 26.0
        cx = (
            rng.uniform(pad, max(pad + 2.0, margin - pad))
            if side == "left"
            else right_edge + rng.uniform(pad, max(pad + 2.0, margin - pad))
        )
        angle = rng.uniform(-35.0, 35.0)
        accent = QColor(str(getattr(theme, "ribbon_accent", "#A8342E") or "#A8342E"))
        if not accent.isValid():
            accent = QColor("#A8342E")
        accent.setAlpha(72 if dark_desk else 62)

        painter.save()
        painter.translate(cx, y)
        painter.rotate(angle)
        painter.setPen(QPen(accent, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(-16.0, -4.0), QPointF(14.0, -2.5))
        painter.drawLine(QPointF(-12.0, 2.0), QPointF(10.0, 3.5))
        painter.restore()

    # ------------------------------------------------------------------
    # 2. Papier-Ebene (geclippt auf paper_rect, unter dem Text)
    # ------------------------------------------------------------------
    def render_paper(self, painter: QPainter, info: dict[str, Any]) -> None:
        theme = info.get("theme")
        if not self._should_draw_for_theme(theme):
            return

        cfg = self.config
        paper_rect: QRectF = info["paper_rect"]
        paper_left = float(info["paper_left"])
        paper_w = float(info["paper_w"])
        paper_top_y = float(info["paper_top_y"])
        scroll_y = float(info["scroll_y"])
        editor = info.get("editor")
        dark_paper = _is_dark_color(str(getattr(theme, "paper_bg", "#FFFFFF")))

        # A) Blattstapel-Kante (1–2 minimal versetzte Unterblätter an der oberen Kante)
        if cfg["paper_stack"] and paper_top_y >= 2.0:
            border = QColor(str(getattr(theme, "paper_border", "#BDB6A8")))
            for idx, (dy, inset, alpha) in enumerate(((2.5, 4.0, 145), (5.0, 8.0, 95))):
                c = QColor(border)
                c.setAlpha(alpha)
                painter.setPen(QPen(c, 1.0))
                painter.drawLine(
                    QPointF(paper_left + inset, paper_top_y + dy),
                    QPointF(paper_left + paper_w - inset, paper_top_y + dy),
                )

        # B) Mikrodots / Bullet-Journal-Punktraster (gecachtes 20×20-Kachel-Muster)
        if cfg["microdots"]:
            dot_key = (dark_paper, str(getattr(theme, "text_fg", "#222222")))
            if self._dots_brush is None or self._dots_cache_key != dot_key:
                tile = QPixmap(20, 20)
                tile.fill(Qt.GlobalColor.transparent)
                dp = QPainter(tile)
                dot_c = QColor(str(getattr(theme, "text_fg", "#2B2A27")))
                dot_c.setAlpha(22 if not dark_paper else 26)
                dp.setPen(Qt.PenStyle.NoPen)
                dp.setBrush(QBrush(dot_c))
                dp.drawEllipse(QPointF(10.0, 10.0), 0.95, 0.95)
                dp.end()
                self._dots_brush = QBrush(tile)
                self._dots_cache_key = dot_key
            painter.save()
            painter.setBrushOrigin(int(paper_left), int(-scroll_y))
            painter.fillRect(paper_rect, self._dots_brush)
            painter.restore()

        # C) Papier-Vignette (hauchzarter, gealterter Randverlauf)
        if cfg["paper_vignette"]:
            edge_w = min(46.0, paper_w * 0.08)
            vig_c = QColor(28, 20, 12, 20) if not dark_paper else QColor(0, 0, 0, 30)
            vig_zero = QColor(vig_c.red(), vig_c.green(), vig_c.blue(), 0)

            lg = QLinearGradient(paper_left, 0, paper_left + edge_w, 0)
            lg.setColorAt(0.0, vig_c)
            lg.setColorAt(1.0, vig_zero)
            painter.fillRect(QRectF(paper_left, paper_rect.top(), edge_w, paper_rect.height()), lg)

            rg = QLinearGradient(paper_left + paper_w - edge_w, 0, paper_left + paper_w, 0)
            rg.setColorAt(0.0, vig_zero)
            rg.setColorAt(1.0, vig_c)
            painter.fillRect(
                QRectF(paper_left + paper_w - edge_w, paper_rect.top(), edge_w, paper_rect.height()),
                rg,
            )

        # D) Korrekturrand-Linie (rot oder blau)
        margin_line = cfg["margin_line"]
        if margin_line in ("red", "blue"):
            text_pad = float(getattr(editor, "PAPER_TEXT_PADDING", 56))
            line_x = paper_left + max(28.0, text_pad - 14.0)
            ml_col = QColor("#C64646") if margin_line == "red" else QColor("#4A78B8")
            ml_col.setAlpha(62 if not dark_paper else 52)
            painter.setPen(QPen(ml_col, 1.0))
            painter.drawLine(QPointF(line_x, paper_rect.top()), QPointF(line_x, paper_rect.bottom()))

        # E) Akten-Lochung (2-fach oder 4-fach links am Blatt)
        punch = cfg["paper_punch"]
        if punch in ("2", "4"):
            self._draw_paper_punch(
                painter,
                paper_left,
                paper_rect,
                scroll_y,
                theme,
                four_hole=(punch == "4"),
                scrolling=bool(cfg["punch_scroll"]),
            )

        # F) Dezentes Wasserzeichen / Stempel (4–8 % Deckkraft)
        wm_text = str(cfg.get("watermark_text") or "").strip()
        if wm_text:
            op_pct = max(3, min(10, int(cfg.get("watermark_opacity", 6))))
            wm_alpha = int(round(255 * (op_pct / 100.0)))
            wm_col = QColor(str(getattr(theme, "ribbon_accent", "#A8342E") or "#A8342E"))
            if not wm_col.isValid():
                wm_col = QColor("#A8342E")
            wm_col.setAlpha(wm_alpha)

            center = paper_rect.center()
            painter.save()
            painter.translate(center)
            painter.rotate(-26.0)
            font = QFont("Courier New", 30, QFont.Weight.Bold)
            font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 118.0)
            painter.setFont(font)
            fm = painter.fontMetrics()
            tw = float(fm.horizontalAdvance(wm_text)) + 34.0
            th = float(fm.height()) + 16.0
            box = QRectF(-tw * 0.5, -th * 0.5, tw, th)
            painter.setPen(QPen(wm_col, 2.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, 6.0, 6.0)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, wm_text)
            painter.restore()

    @staticmethod
    def _draw_paper_punch(
        painter: QPainter,
        paper_left: float,
        paper_rect: QRectF,
        scroll_y: float,
        theme: Any,
        *,
        four_hole: bool,
        scrolling: bool,
    ) -> None:
        hole_x = paper_left + 21.0
        hole_r = 7.2
        desk_c = QColor(str(getattr(theme, "desk_bg", "#DCD6CA")))
        ring_c = QColor(str(getattr(theme, "paper_border", "#B0A89A")))
        ring_c.setAlpha(155)

        if scrolling:
            page_h = 820.0
            offsets = (190.0, 330.0, 490.0, 630.0) if four_hole else (340.0, 480.0)
            first_page = max(0, int((scroll_y + paper_rect.top() - page_h) // page_h))
            last_page = int((scroll_y + paper_rect.bottom() + page_h) // page_h)
            ys = [p * page_h + off - scroll_y for p in range(first_page, last_page + 1) for off in offsets]
        else:
            mid = paper_rect.top() + paper_rect.height() * 0.5
            ys = [mid - 190.0, mid - 65.0, mid + 65.0, mid + 190.0] if four_hole else [mid - 65.0, mid + 65.0]

        for hy in ys:
            if hy < paper_rect.top() + 12.0 or hy > paper_rect.bottom() - 12.0:
                continue
            painter.setPen(QPen(ring_c, 1.0))
            painter.setBrush(QBrush(desk_c))
            painter.drawEllipse(QPointF(hole_x, hy), hole_r, hole_r)
            # Dezenter Innenschatten oben links
            painter.setPen(QPen(QColor(0, 0, 0, 38), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(
                QRectF(hole_x - hole_r + 0.8, hy - hole_r + 0.8, (hole_r - 0.8) * 2, (hole_r - 0.8) * 2),
                45 * 16,
                160 * 16,
            )


class DeskDecoDialog(QDialog):
    """Nicht-modaler, theme-fähiger Live-Konfigurationsdialog für Schreibtisch- & Papier-Deko."""

    def __init__(self, engine: _DeskDecoEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self._loading = False

        self.setWindowTitle("Schreibtisch- & Papier-Deko")
        self.setMinimumWidth(420)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self._build_ui()
        self._load_from_engine()
        self.apply_theme(engine.ctx.theme)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # --- Schreibtisch-Ebene ---
        grp_desk = QGroupBox("Schreibtisch & Kreatives Chaos")
        f_desk = QFormLayout(grp_desk)

        self.chk_enabled = QCheckBox("Deko-Plugin aktiv")
        self.chk_buero = QCheckBox("Auch im schlichten Büro-Theme anzeigen")
        f_desk.addRow(self.chk_enabled)
        f_desk.addRow(self.chk_buero)

        chaos_row = QHBoxLayout()
        self.slider_chaos = QSlider(Qt.Orientation.Horizontal)
        self.slider_chaos.setRange(0, 3)
        self.slider_chaos.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider_chaos.setTickInterval(1)
        self.lbl_chaos = QLabel("Stufe 1")
        self.lbl_chaos.setMinimumWidth(118)
        chaos_row.addWidget(self.slider_chaos, 1)
        chaos_row.addWidget(self.lbl_chaos)
        f_desk.addRow("Kreatives Chaos:", chaos_row)

        seed_row = QHBoxLayout()
        self.btn_reshuffle = QPushButton("Neu mischen")
        self.btn_reshuffle.setToolTip("Ordnet die Schreibtisch-Requisiten mit neuem Seed an")
        self.btn_open_deco_dir = QPushButton("Deko-Ordner öffnen…")
        self.btn_open_deco_dir.setToolTip("Ordner für eigene freigestellte PNG-Requisiten öffnen")
        seed_row.addWidget(self.btn_reshuffle)
        seed_row.addWidget(self.btn_open_deco_dir)
        f_desk.addRow("Requisiten:", seed_row)

        self.chk_custom_pngs = QCheckBox("Eigene PNG-Requisiten einbeziehen (assets/deco & Benutzerordner)")
        self.chk_corner_deco = QCheckBox("4-Ecken-Schreibtisch-Deko aus Theme anzeigen")
        self.chk_lamp = QCheckBox("Schreibtischlampen-Lichtkegel")
        self.chk_scanlines = QCheckBox("Dezente Sci-Fi-HUD-Scanlines (2–3 %)")
        f_desk.addRow(self.chk_custom_pngs)
        f_desk.addRow(self.chk_corner_deco)
        f_desk.addRow(self.chk_lamp)
        f_desk.addRow(self.chk_scanlines)
        root.addWidget(grp_desk)

        # --- Papier-Ebene ---
        grp_paper = QGroupBox("Papier-Details (hinter dem Text)")
        f_paper = QFormLayout(grp_paper)

        self.chk_vignette = QCheckBox("Papier-Vignette (zarter Randverlauf)")
        self.chk_stack = QCheckBox("Blattstapel-Kante oben am Blatt")
        self.chk_microdots = QCheckBox("Mikrodots / Punktraster (Bullet-Journal)")
        f_paper.addRow(self.chk_vignette)
        f_paper.addRow(self.chk_stack)
        f_paper.addRow(self.chk_microdots)

        self.combo_punch = QComboBox()
        self.combo_punch.addItem("Keine", "none")
        self.combo_punch.addItem("2-fach Akten-Lochung", "2")
        self.combo_punch.addItem("4-fach Akten-Lochung", "4")
        f_paper.addRow("Akten-Lochung:", self.combo_punch)

        self.chk_punch_scroll = QCheckBox("Lochung dezent mitscrollen")
        f_paper.addRow("", self.chk_punch_scroll)

        self.combo_margin = QComboBox()
        self.combo_margin.addItem("Keiner", "none")
        self.combo_margin.addItem("Roter Korrekturrand", "red")
        self.combo_margin.addItem("Blauer Korrekturrand", "blue")
        f_paper.addRow("Korrekturrand:", self.combo_margin)

        wm_row = QHBoxLayout()
        self.edit_watermark = QLineEdit()
        self.edit_watermark.setPlaceholderText("z. B. ENTWURF oder VERTRAULICH (leer = aus)")
        self.spin_wm_opacity = QSpinBox()
        self.spin_wm_opacity.setRange(4, 8)
        self.spin_wm_opacity.setSuffix(" %")
        self.spin_wm_opacity.setToolTip("Deckkraft des Stempels (4–8 %)")
        wm_row.addWidget(self.edit_watermark, 1)
        wm_row.addWidget(self.spin_wm_opacity)
        f_paper.addRow("Stempel / Wasserzeichen:", wm_row)
        root.addWidget(grp_paper)

        # --- Fußzeile ---
        footer = QHBoxLayout()
        self.btn_reset = QPushButton("Standardwerte")
        self.btn_close = QPushButton("Schließen")
        footer.addWidget(self.btn_reset)
        footer.addStretch()
        footer.addWidget(self.btn_close)
        root.addLayout(footer)

        # Signale verdrahten
        for chk in (
            self.chk_enabled,
            self.chk_buero,
            self.chk_custom_pngs,
            self.chk_corner_deco,
            self.chk_lamp,
            self.chk_scanlines,
            self.chk_vignette,
            self.chk_stack,
            self.chk_microdots,
            self.chk_punch_scroll,
        ):
            chk.toggled.connect(self._on_changed)

        self.slider_chaos.valueChanged.connect(self._on_chaos_slider)
        self.combo_punch.currentIndexChanged.connect(self._on_changed)
        self.combo_margin.currentIndexChanged.connect(self._on_changed)
        self.edit_watermark.textChanged.connect(self._on_changed)
        self.spin_wm_opacity.valueChanged.connect(self._on_changed)
        self.btn_reshuffle.clicked.connect(self._on_reshuffle)
        self.btn_open_deco_dir.clicked.connect(self._open_user_deco_dir)
        self.btn_reset.clicked.connect(self._on_reset)
        self.btn_close.clicked.connect(self.close)

    def _update_chaos_label(self, lvl: int) -> None:
        names = {
            0: "0 — Aufgeräumt",
            1: "1 — Leicht belebt",
            2: "2 — Kreativ",
            3: "3 — Voll belebt",
        }
        self.lbl_chaos.setText(names.get(lvl, f"Stufe {lvl}"))

    def _load_from_engine(self) -> None:
        self._loading = True
        try:
            cfg = self.engine.config
            self.chk_enabled.setChecked(bool(cfg["enabled"]))
            self.chk_buero.setChecked(bool(cfg["apply_in_buero"]))
            self.slider_chaos.setValue(int(cfg["chaos_level"]))
            self._update_chaos_label(int(cfg["chaos_level"]))
            self.chk_custom_pngs.setChecked(bool(cfg["use_custom_pngs"]))
            self.chk_corner_deco.setChecked(bool(cfg["corner_deco"]))
            self.chk_lamp.setChecked(bool(cfg["lamp_cone"]))
            self.chk_scanlines.setChecked(bool(cfg["scifi_scanlines"]))
            self.chk_vignette.setChecked(bool(cfg["paper_vignette"]))
            self.chk_stack.setChecked(bool(cfg["paper_stack"]))
            self.chk_microdots.setChecked(bool(cfg["microdots"]))
            self.chk_punch_scroll.setChecked(bool(cfg["punch_scroll"]))

            idx_p = self.combo_punch.findData(cfg["paper_punch"])
            self.combo_punch.setCurrentIndex(max(0, idx_p))
            idx_m = self.combo_margin.findData(cfg["margin_line"])
            self.combo_margin.setCurrentIndex(max(0, idx_m))

            self.edit_watermark.setText(str(cfg["watermark_text"]))
            self.spin_wm_opacity.setValue(max(4, min(8, int(cfg["watermark_opacity"]))))
        finally:
            self._loading = False

    def _on_chaos_slider(self, value: int) -> None:
        self._update_chaos_label(value)
        self._on_changed()

    def _on_changed(self, *_args) -> None:
        if self._loading:
            return
        updated = dict(self.engine.config)
        updated.update(
            {
                "enabled": self.chk_enabled.isChecked(),
                "apply_in_buero": self.chk_buero.isChecked(),
                "chaos_level": self.slider_chaos.value(),
                "use_custom_pngs": self.chk_custom_pngs.isChecked(),
                "corner_deco": self.chk_corner_deco.isChecked(),
                "lamp_cone": self.chk_lamp.isChecked(),
                "scifi_scanlines": self.chk_scanlines.isChecked(),
                "paper_vignette": self.chk_vignette.isChecked(),
                "paper_stack": self.chk_stack.isChecked(),
                "microdots": self.chk_microdots.isChecked(),
                "paper_punch": self.combo_punch.currentData() or "none",
                "punch_scroll": self.chk_punch_scroll.isChecked(),
                "margin_line": self.combo_margin.currentData() or "none",
                "watermark_text": self.edit_watermark.text().strip(),
                "watermark_opacity": self.spin_wm_opacity.value(),
            }
        )
        self.engine.update_config(updated, persist=True)

    def _on_reshuffle(self) -> None:
        new_seed = self.engine.reshuffle()
        self.engine.ctx.show_status(f"Schreibtisch neu gemischt (Seed {new_seed}).", 2500)

    def _open_user_deco_dir(self) -> None:
        folder = get_user_themes_dir() / "deco"
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _on_reset(self) -> None:
        self.engine.update_config(dict(DEFAULT_CONFIG), persist=True)
        self._load_from_engine()

    def apply_theme(self, theme: Any) -> None:
        if theme is None:
            return
        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
                color: {theme.toolbar_fg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 8px;
                padding: 0 4px;
            }}
            QLabel, QCheckBox {{
                color: {theme.toolbar_fg};
            }}
            QLineEdit, QComboBox, QSpinBox {{
                background-color: {getattr(theme, "input_bg", theme.paper_bg)};
                color: {getattr(theme, "input_fg", theme.text_fg)};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
            QPushButton {{
                background-color: {getattr(theme, "button_bg", theme.paper_bg)};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )


def register(ctx) -> None:
    engine = _DeskDecoEngine(ctx)
    state: dict[str, Any] = {"dialog": None}

    if hasattr(ctx, "register_desk_renderer"):
        ctx.register_desk_renderer(engine.render_desk)
    if hasattr(ctx, "register_paper_renderer"):
        ctx.register_paper_renderer(engine.render_paper)

    def _open_dialog() -> None:
        dlg = state.get("dialog")
        if dlg is None:
            parent_w = ctx.window if isinstance(ctx.window, QWidget) else None
            dlg = DeskDecoDialog(engine, parent=parent_w)
            state["dialog"] = dlg
        dlg.apply_theme(ctx.theme)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_theme_changed(theme) -> None:
        engine.invalidate_cache()
        dlg = state.get("dialog")
        if dlg is not None:
            dlg.apply_theme(theme)

    def _on_unload() -> None:
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg.close()
                dlg.deleteLater()
            except Exception:
                pass
            state["dialog"] = None
        engine.clear_all_caches()

    ctx.on("on_theme_changed", _on_theme_changed)
    ctx.on_unload(_on_unload)

    ctx.add_command(
        title="Schreibtisch- & Papier-Deko…",
        callback=_open_dialog,
        keywords="deko chaos schreibtisch papier lochung mikrodots lichtkegel wasserzeichen",
        category="Optik & UI",
    )
    ctx.add_command(
        title="Schreibtisch-Chaos neu mischen",
        callback=lambda: (
            engine.reshuffle(),
            ctx.show_status("Schreibtisch-Requisiten neu gemischt.", 2500),
        ),
        keywords="deko chaos mischen seed zufall",
        category="Optik & UI",
    )
