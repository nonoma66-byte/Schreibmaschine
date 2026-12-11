from __future__ import annotations

import math
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QPushButton

from core.themes import BUILTIN_THEMES, resolve_theme_asset

PLUGIN_META = {
    "name": "Typenrad / Daisy Wheel",
    "version": "2.0",
    "description": "Realistisches rotierendes Typenrad (Hell-/Dunkel-Grafik mit Vektor-Fallback) inkl. 80er-Büro-Theme & Ansicht-Schalter.",
    "category": "Optik & UI",
}

STYLE_ID = "daisywheel"
BTN_OBJ_NAME = "pluginDaisyWheelBtn"
NUM_SPOKES = 28

_WHEEL_PIXMAP_CACHE: dict[bool, QPixmap | None] = {}


def _get_wheel_pixmap(is_dark: bool) -> QPixmap | None:
    """Lädt und cached das passende freigestellte Typenrad-PNG (hell für dunkle, dunkel für helle Themes)."""
    if is_dark in _WHEEL_PIXMAP_CACHE:
        return _WHEEL_PIXMAP_CACHE[is_dark]

    filename = "daisywheel_light.png" if is_dark else "daisywheel_dark.png"
    path = resolve_theme_asset(filename, subdirs=("", "typebars", "images"))
    pm: QPixmap | None = None
    if path is not None:
        loaded = QPixmap(str(path))
        if not loaded.isNull():
            pm = loaded
    _WHEEL_PIXMAP_CACHE[is_dark] = pm
    return pm


def _draw_daisy_wheel(
    painter: QPainter,
    strike,
    progress: float,
    extend: float,
    impact: float,
    alpha: float,
    overlay,
) -> None:
    """60-FPS-Zeichenroutine für das rotierende Typenrad unter der Schreiblinie."""
    if getattr(overlay, "strikes", None) and strike is not overlay.strikes[-1]:
        return

    theme = overlay.editor.theme
    y_line = float(overlay.editor.fixed_line_y)
    cx = float(strike.target_x)

    paper_col = QColor(getattr(theme, "paper_bg", "#F7F4EC"))
    is_dark = paper_col.isValid() and paper_col.lightness() < 128

    accent = QColor(getattr(theme, "ribbon_accent", "#1A5FB4"))
    if not accent.isValid():
        accent = QColor("#1A5FB4")

    wheel_pm = _get_wheel_pixmap(is_dark)
    radius = 44.0 if wheel_pm is not None else 38.0
    hub_r = 11.0
    cy = y_line + radius + 10.0

    char_code = ord(strike.char) if strike.char else 65
    base_angle = ((char_code * 17) % NUM_SPOKES) * (2.0 * math.pi / NUM_SPOKES)
    spin_offset = (1.0 - extend) * 0.65 if progress < 0.38 else 0.0
    wheel_angle = base_angle - spin_offset

    if is_dark:
        shadow_col = QColor(0, 0, 0, int(90 * alpha))
        rim_col = QColor(185, 194, 208, int(95 * alpha))
        spoke_col = QColor(198, 206, 218, int(195 * alpha))
        pad_col = QColor(225, 230, 238, int(225 * alpha))
        hub_fill = QColor(48, 52, 60, int(240 * alpha))
        hub_ring = QColor(220, 226, 234, int(215 * alpha))
        slug_bg = QColor(28, 30, 36, int(245 * alpha))
        slug_fg = QColor(250, 250, 252, int(245 * alpha))
    else:
        shadow_col = QColor(20, 22, 26, int(38 * alpha))
        rim_col = QColor(90, 95, 105, int(75 * alpha))
        spoke_col = QColor(72, 76, 84, int(185 * alpha))
        pad_col = QColor(50, 54, 62, int(215 * alpha))
        hub_fill = QColor(42, 46, 54, int(235 * alpha))
        hub_ring = QColor(185, 190, 200, int(175 * alpha))
        slug_bg = QColor(34, 38, 46, int(235 * alpha))
        slug_fg = QColor(245, 245, 248, int(240 * alpha))

    # 1. Dezenter Schatten
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(shadow_col))
    painter.drawEllipse(QPointF(cx + 2.0, cy + 3.0), radius * 0.96, radius * 0.96)

    if wheel_pm is not None:
        # 2a. Echtes, freigestelltes Typenrad-PNG flüssig rotieren
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setOpacity(alpha)
        painter.translate(cx, cy)
        painter.rotate(math.degrees(wheel_angle))
        painter.drawPixmap(
            QRectF(-radius, -radius, radius * 2.0, radius * 2.0),
            wheel_pm,
            QRectF(wheel_pm.rect()),
        )
        painter.restore()
    else:
        # 2b. Vektor-Fallback (falls keine Typenrad-PNG vorhanden ist)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim_col, 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        for i in range(NUM_SPOKES):
            a = wheel_angle + i * (2.0 * math.pi / NUM_SPOKES)
            cos_a = math.cos(a)
            sin_a = math.sin(a)

            x0 = cx + cos_a * hub_r
            y0 = cy + sin_a * hub_r
            x1 = cx + cos_a * radius
            y1 = cy + sin_a * radius

            painter.setPen(QPen(spoke_col, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(pad_col))
            painter.drawEllipse(QPointF(x1, y1), 2.2, 2.2)

    # 3. Anschlagende oberste Type / Hammer-Akzent
    snap_lift = extend * 9.0
    tip_x = cx
    tip_y = (cy - radius) - snap_lift

    hi_spoke = QColor(accent)
    hi_spoke.setAlpha(int(235 * alpha))
    if wheel_pm is None:
        painter.setPen(QPen(hi_spoke, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(cx, cy - hub_r), QPointF(tip_x, tip_y + 4.0))
    else:
        # Dezenter Hammer-Steg hinter der anschlagenden Type
        hammer_col = QColor(accent)
        hammer_col.setAlpha(int(180 * alpha))
        painter.setPen(QPen(hammer_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(cx, cy - radius * 0.72), QPointF(tip_x, tip_y + 6.0))

    slug_rect = QRectF(tip_x - 7.0, tip_y - 8.0, 14.0, 15.0)
    painter.setBrush(QBrush(slug_bg))
    painter.setPen(QPen(hi_spoke, 1.3))
    painter.drawRoundedRect(slug_rect, 2.5, 2.5)

    painter.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
    painter.setPen(slug_fg)
    painter.drawText(slug_rect, Qt.AlignmentFlag.AlignCenter, strike.char)

    # 4. Nabe (nur im Vektor-Fallback; die echte PNG besitzt bereits eine Metallnabe)
    if wheel_pm is None:
        painter.setBrush(QBrush(hub_fill))
        painter.setPen(QPen(hub_ring, 1.6))
        painter.drawEllipse(QPointF(cx, cy), hub_r, hub_r)

        accent_dot = QColor(accent)
        accent_dot.setAlpha(int(230 * alpha))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(accent_dot))
        painter.drawEllipse(QPointF(cx, cy), 3.4, 3.4)

    # 5. Kurzer Anschlag-Impuls an der Schreibposition
    if impact > 0.0:
        ring_r = 4.0 + (1.0 - impact) * 10.0
        ring_col = QColor(accent)
        ring_col.setAlpha(int(165 * impact * overlay.opacity_factor))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring_col, 1.6))
        painter.drawEllipse(QPointF(strike.target_x, strike.target_y), ring_r, ring_r)


def register(ctx) -> None:
    """Registriert den Daisy-Wheel-Renderer, das 80er-Theme, den Befehl und den Panel-Button."""
    ctx.register_typebar_renderer(STYLE_ID, _draw_daisy_wheel)

    base = BUILTIN_THEMES.get("buero") or BUILTIN_THEMES["papier"]
    retro_theme = replace(
        base,
        key="buero80_daisywheel",
        name="80er Büro (Typenrad)",
        desk_bg="#D6D3C9",
        paper_bg="#FAF9F5",
        paper_border="#BDB9AC",
        toolbar_bg="#E8E5DC",
        toolbar_border="#C9C5B8",
        ribbon_accent="#1E5AA8",
        typebar_style=STYLE_ID,
        chassis_image="none",
        splash_image="splash_buero80.jpg",
    )
    ctx.register_theme(retro_theme)

    # Merker: {theme_key: (orig_typebar_style, orig_chassis_image)}
    saved_state: dict[str, tuple[str, str]] = {}
    panel_btn: QPushButton | None = None

    def _sync_button() -> None:
        if panel_btn is None:
            return
        is_active = getattr(ctx.editor.theme, "typebar_style", "") == STYLE_ID
        panel_btn.blockSignals(True)
        panel_btn.setChecked(is_active)
        panel_btn.blockSignals(False)

    def _toggle_on_current_theme() -> None:
        theme = ctx.editor.theme
        if theme.typebar_style == STYLE_ID:
            orig_style, orig_chassis = saved_state.pop(theme.key, ("classic", theme.chassis_image))
            theme.typebar_style = orig_style
            theme.chassis_image = orig_chassis
            ctx.editor.overlay.reload_theme_assets(theme)
            ctx.show_status(f"Typenrad deaktiviert (zurück auf '{theme.typebar_style}').")
        else:
            saved_state[theme.key] = (theme.typebar_style, theme.chassis_image)
            theme.typebar_style = STYLE_ID
            #theme.chassis_image = "none"
            ctx.editor.overlay.reload_theme_assets(theme)
            ctx.show_status(f"Typenrad (Daisy Wheel) für „{theme.name}“ aktiviert.")
        _sync_button()

    # Kleinen Toggle-Button direkt unter dem Theme-Dropdown im Ansicht-Panel einhängen
    vp = getattr(ctx.window, "view_panel", None)
    theme_combo = getattr(vp, "theme_combo", None) if vp is not None else None
    parent_layout = theme_combo.parentWidget().layout() if theme_combo is not None else None

    def _on_theme_changed(_index: int = -1) -> None:
        QTimer.singleShot(0, _sync_button)

    if parent_layout is not None and theme_combo is not None:
        # Eventuellen Rest-Button aus vorherigem Reload entfernen
        old_btn = vp.findChild(QPushButton, BTN_OBJ_NAME)
        if old_btn is not None:
            old_btn.setParent(None)
            old_btn.deleteLater()

        panel_btn = QPushButton("Typenrad (Daisy Wheel)")
        panel_btn.setObjectName(BTN_OBJ_NAME)
        panel_btn.setCheckable(True)
        panel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        panel_btn.setToolTip("Schaltet für das aktuelle Theme zwischen Typenhebel und Typenrad um")
        panel_btn.clicked.connect(_toggle_on_current_theme)

        idx = parent_layout.indexOf(theme_combo)
        if idx >= 0:
            parent_layout.insertWidget(idx + 1, panel_btn)
        else:
            parent_layout.addWidget(panel_btn)

        theme_combo.currentIndexChanged.connect(_on_theme_changed)
        QTimer.singleShot(0, _sync_button)

    def _cleanup() -> None:
        nonlocal panel_btn
        _WHEEL_PIXMAP_CACHE.clear()
        if theme_combo is not None:
            try:
                theme_combo.currentIndexChanged.disconnect(_on_theme_changed)
            except (RuntimeError, TypeError):
                pass
        if panel_btn is not None:
            panel_btn.setParent(None)
            panel_btn.deleteLater()
            panel_btn = None

        for tkey, (orig_style, orig_chassis) in list(saved_state.items()):
            t = ctx.window.themes.get(tkey)
            if t is not None and t.typebar_style == STYLE_ID:
                t.typebar_style = orig_style
                t.chassis_image = orig_chassis
                if ctx.editor.theme is t:
                    ctx.editor.overlay.reload_theme_assets(t)
        saved_state.clear()

    ctx.on_unload(_cleanup)
    ctx.add_command(
        title="Typenrad (Daisy Wheel) für aktuelles Theme umschalten",
        callback=_toggle_on_current_theme,
        keywords="daisy wheel typenrad mechanik retro 80er",
    )