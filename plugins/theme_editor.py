from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPixmap
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.sound import (
    AMBIENCE_PRESET_LABELS,
    VALID_AMBIENCE_PRESETS,
    _AMBIENCE_CACHE_VERSION,
    _AMBIENCE_DURATION_SEC,
    get_sound_cache_dir,
    has_audio_core_synth,
)
from core.themes import (
    BUILTIN_THEMES,
    Theme,
    copy_asset_to_user_themes,
    delete_user_theme,
    get_app_root,
    get_user_themes_dir,
    is_builtin_theme,
    is_user_theme,
    load_all_themes,
    parse_theme_json_text,
    resolve_theme_asset,
    save_user_theme,
    unique_user_theme_key,
    wcag_contrast_ratio,
)

PLUGIN_META = {
    "name": "Theme-Studio",
    "version": "1.0",
    "category": "Optik & UI",
    "modes": ["publication"],
    "description": (
        "Grafischer Live-Editor für eigene Themes: Farben mit WCAG-Kontrast-Ampel, "
        "Papier- & Schreibtisch-Texturen, Vollbild-Schreibtisch, Lineal-, Typenhebel- & "
        "Chassis-Auswahl mit Vorschau, Schriftart, Sound-Probehören, JSON-Import/-Export "
        "und direkte Projekt-Theme-Zuweisung."
    ),
}

IMAGE_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg"})
SOUND_EXTS: frozenset[str] = frozenset({".wav"})

RULER_STYLE_LABELS: list[tuple[str, str]] = [
    ("acryl", "Acryl (Büro / Standard)"),
    ("wood_brass", "Archiv-Holz & Messing (Historiker)"),
    ("brass", "Gebürstetes Messing (Steampunk)"),
    ("christmas", "Weihnachten (Tannengrün, Gold & Rubin-Kugeln)"),
    ("hud", "Cyan-HUD (Sci-Fi)"),
    ("steel", "Werkzeugstahl (Krimi / Noir)"),
]

PAGE_BREAK_STYLE_LABELS: list[tuple[str, str]] = [
    ("simple", "Schlicht (Büro / Standard)"),
    ("classic", "Klassische Zierlinie (Historiker / Buch)"),
    ("tech", "Technische Daten-Linie (Sci-Fi)"),
    ("dossier", "Akten-Strich & Stempel-Rahmen (Krimi)"),
]

STRIKE_EFFECT_LABELS: list[tuple[str, str]] = [
    ("none", "Keiner (schlicht)"),
    ("ribbon_shadow", "Farbband-Schatten (Historiker / Krimi)"),
    ("brass_sparks", "Messing-Fünkchen (Steampunk)"),
    ("laser_glow", "Laser-Glühpunkt (Sci-Fi)"),
]

BUILTIN_TYPEBAR_STYLES: list[tuple[str, str]] = [
    ("classic", "Klassik (Stahl-Vektor)"),
    ("brass", "Messing-Vektor (Steampunk)"),
    ("laser", "Laserstrahl (Sci-Fi)"),
    ("image", "Typenhebel-Grafik (SVG / PNG)"),
]


def evaluate_theme_contrast(theme: Theme) -> dict[str, dict[str, Any]]:
    """
    Bewertet die drei zentralen Lesbarkeits-Kontraste eines Themes nach WCAG 2.1:
      - text:       paper_bg <-> text_fg       (Ziel >= 4.5)
      - spellcheck: paper_bg <-> spellcheck_fg (Ziel >= 3.0)
      - editorial:  paper_bg <-> insert_fg & delete_fg (niedrigeres Paar, Ziel >= 3.0)
    Liefert je Paar {'ratio', 'level' ('green'|'yellow'|'red'), 'target', 'detail'}.
    """
    paper = str(getattr(theme, "paper_bg", "#FFFFFF") or "#FFFFFF")

    def _grade(ratio: float, good: float, warn: float) -> str:
        if ratio >= good:
            return "green"
        if ratio >= warn:
            return "yellow"
        return "red"

    r_text = wcag_contrast_ratio(paper, str(getattr(theme, "text_fg", "#000000") or "#000000"))
    r_spell = wcag_contrast_ratio(paper, str(getattr(theme, "spellcheck_fg", "#C83E37") or "#C83E37"))
    r_ins = wcag_contrast_ratio(paper, str(getattr(theme, "insert_fg", "#2E7D32") or "#2E7D32"))
    r_del = wcag_contrast_ratio(paper, str(getattr(theme, "delete_fg", "#B23B3B") or "#B23B3B"))
    r_edit = min(r_ins, r_del)

    return {
        "text": {
            "ratio": r_text,
            "level": _grade(r_text, 4.5, 3.0),
            "target": 4.5,
            "detail": f"Fließtext auf Papier: {r_text:.2f}:1 (Empfohlen ≥ 4,5:1)",
        },
        "spellcheck": {
            "ratio": r_spell,
            "level": _grade(r_spell, 3.0, 2.2),
            "target": 3.0,
            "detail": f"Rechtschreib-Wellenlinie auf Papier: {r_spell:.2f}:1 (Empfohlen ≥ 3,0:1)",
        },
        "editorial": {
            "ratio": r_edit,
            "level": _grade(r_edit, 3.0, 2.2),
            "target": 3.0,
            "detail": (
                f"Lektorat auf Papier: Einfügen {r_ins:.2f}:1, Streichen {r_del:.2f}:1 "
                f"(Empfohlen ≥ 3,0:1)"
            ),
        },
    }


def collect_asset_choices(
    subfolders: tuple[str, ...],
    exts: frozenset[str],
    *,
    include_none: bool = True,
    none_label: str = "— Keine —",
    extra_entries: list[tuple[str, str]] | None = None,
) -> list[tuple[str, str]]:
    """Sammelt verfügbare Assets aus Benutzer-Theme-Ordner (vorrangig) und assets/."""
    entries: list[tuple[str, str]] = []
    if include_none:
        entries.append((none_label, ""))
    if extra_entries:
        entries.extend(extra_entries)

    seen_names: set[str] = set()
    user_root = get_user_themes_dir()
    app_assets = get_app_root() / "assets"

    search_roots: list[tuple[str, Path]] = []
    for sub in subfolders:
        if sub:
            search_roots.append(("Benutzer", user_root / sub))
    for sub in subfolders:
        if sub:
            search_roots.append(("App", app_assets / sub))
        else:
            search_roots.append(("App", app_assets))

    for source_tag, folder in search_roots:
        if not folder.exists() or not folder.is_dir():
            continue
        for item in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            if not item.is_file() or item.suffix.lower() not in exts:
                continue
            key_low = item.name.lower()
            if key_low in seen_names:
                continue
            seen_names.add(key_low)
            entries.append((f"{item.name}  ({source_tag})", item.name))

    return entries


class ColorSwatchButton(QPushButton):
    """Kompakter Farb-Button mit Farbkästchen und Hex-Code; öffnet nativen QColorDialog."""

    colorChanged = Signal(str)

    def __init__(self, initial_hex: str = "#FFFFFF", allow_empty: bool = False, parent=None):
        super().__init__(parent)
        self._hex = str(initial_hex or "").strip()
        self._allow_empty = allow_empty
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(112)
        self.setFixedHeight(26)
        self.clicked.connect(self._pick_color)
        self._refresh_visual()

    def hex_color(self) -> str:
        return self._hex

    def set_hex_color(self, hex_str: str) -> None:
        self._hex = str(hex_str or "").strip()
        self._refresh_visual()

    def _refresh_visual(self) -> None:
        c = QColor(self._hex) if self._hex else QColor()
        if c.isValid():
            fg = "#111111" if (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) > 140 else "#FFFFFF"
            self.setText(c.name().upper())
            self.setStyleSheet(
                f"QPushButton {{ background-color: {c.name()}; color: {fg}; "
                f"border: 1px solid rgba(128,128,128,0.55); border-radius: 4px; "
                f"font-family: 'Courier New', monospace; font-size: 11px; font-weight: bold; }}"
            )
        else:
            self.setText("(Standard)")
            self.setStyleSheet(
                "QPushButton { border: 1px dashed rgba(128,128,128,0.55); "
                "border-radius: 4px; font-size: 11px; }"
            )

    def _pick_color(self) -> None:
        initial = QColor(self._hex) if self._hex and QColor(self._hex).isValid() else QColor("#888888")
        chosen = QColorDialog.getColor(initial, self, "Farbe wählen")
        if chosen.isValid():
            new_hex = chosen.name().upper()
            if new_hex != self._hex:
                self._hex = new_hex
                self._refresh_visual()
                self.colorChanged.emit(new_hex)


class ThemeStudioDialog(QDialog):
    """Nicht-modaler 4-Reiter-Live-Editor für SchreibmaschinePY-Themes (Spec 010)."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._loading = False
        self._applying_preview = False
        self._dirty = False
        self._sound_preview = QSoundEffect(self)
        self._sound_preview.setVolume(0.60)

        # Ausgangs-Theme beim Öffnen merken (für sauberes Wiederherstellen bei Verwerfen/Schließen)
        active = ctx.theme if ctx.theme is not None else BUILTIN_THEMES["papier"]
        self._baseline_theme: Theme = Theme(**asdict(active))
        self._working_theme: Theme = Theme(**asdict(active))
        self._current_key: str = self._working_theme.key

        self._color_buttons: dict[str, ColorSwatchButton] = {}
        self._contrast_labels: dict[str, QLabel] = {}

        self.setWindowTitle("Theme-Studio")
        self.resize(620, 680)
        self.setWindowModality(Qt.WindowModality.NonModal)

        self._build_ui()
        self._populate_theme_dropdown(select_key=self._current_key)
        self._load_theme_into_ui(self._working_theme)
        self.apply_theme(self._working_theme)

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        # --- Kopfzeile: Theme-Verwaltung ---
        hdr_box = QGroupBox("Theme-Verwaltung")
        hdr_layout = QVBoxLayout(hdr_box)
        hdr_layout.setSpacing(6)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Theme:"))
        self.combo_theme = QComboBox()
        self.combo_theme.currentIndexChanged.connect(self._on_theme_selected)
        row1.addWidget(self.combo_theme, 1)

        self.btn_duplicate = QPushButton("Als eigenes Theme kopieren…")
        self.btn_duplicate.clicked.connect(self._duplicate_theme)
        row1.addWidget(self.btn_duplicate)
        hdr_layout.addLayout(row1)

        self.lbl_lock_hint = QLabel("")
        self.lbl_lock_hint.setWordWrap(True)
        self.lbl_lock_hint.setStyleSheet("font-size: 11px;")
        hdr_layout.addWidget(self.lbl_lock_hint)

        row2 = QHBoxLayout()
        self.btn_save = QPushButton("Speichern")
        self.btn_save.clicked.connect(self._save_current_theme)
        self.btn_rename = QPushButton("Umbenennen…")
        self.btn_rename.clicked.connect(self._rename_current_theme)
        self.btn_delete = QPushButton("Löschen")
        self.btn_delete.clicked.connect(self._delete_current_theme)
        self.btn_revert = QPushButton("Verwerfen")
        self.btn_revert.clicked.connect(self._revert_changes)
        row2.addWidget(self.btn_save)
        row2.addWidget(self.btn_rename)
        row2.addWidget(self.btn_delete)
        row2.addWidget(self.btn_revert)
        hdr_layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.btn_import = QPushButton("Importieren (.json)…")
        self.btn_import.clicked.connect(self._import_theme_dialog)
        self.btn_export = QPushButton("Exportieren (.json)…")
        self.btn_export.clicked.connect(self._export_theme_dialog)
        self.btn_set_project = QPushButton("Als Projekt-Theme setzen")
        self.btn_set_project.setToolTip("Trägt dieses Theme direkt in projekt.yaml des geöffneten Buchprojekts ein")
        self.btn_set_project.clicked.connect(self._assign_to_project)
        row3.addWidget(self.btn_import)
        row3.addWidget(self.btn_export)
        row3.addStretch()
        row3.addWidget(self.btn_set_project)
        hdr_layout.addLayout(row3)

        root.addWidget(hdr_box)

        # --- Vier Reiter ---
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tab_colors(), "1. Farben & Kontrast")
        self.tabs.addTab(self._build_tab_paper_desk(), "2. Papier & Schreibtisch")
        self.tabs.addTab(self._build_tab_mechanics(), "3. Mechanik & Lineal")
        self.tabs.addTab(self._build_tab_font_sound(), "4. Schrift & Sound")
        root.addWidget(self.tabs, 1)

        # --- Fußzeile ---
        footer = QHBoxLayout()
        self.lbl_status = QLabel("Live-Vorschau aktiv: Änderungen sind sofort im Editor sichtbar.")
        self.lbl_status.setStyleSheet("font-size: 11px;")
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)
        footer.addWidget(self.lbl_status, 1)
        footer.addWidget(btn_close)
        root.addLayout(footer)

    def _build_tab_colors(self) -> QWidget:
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setSpacing(6)

        # WCAG-Kontrast-Ampel (immer sichtbar)
        amp_box = QGroupBox("Kontrast-Check (WCAG 2.1)")
        amp_row = QHBoxLayout(amp_box)
        amp_row.setSpacing(10)
        for key, caption in (
            ("text", "Fließtext"),
            ("spellcheck", "Rechtschreibung"),
            ("editorial", "Lektorat"),
        ):
            lbl = QLabel(f"● {caption}: —")
            lbl.setStyleSheet("font-size: 11.5px; font-weight: bold;")
            self._contrast_labels[key] = lbl
            amp_row.addWidget(lbl)
        amp_row.addStretch()
        outer.addWidget(amp_box)

        # Scrollbare Farbgruppen
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        vbox = QVBoxLayout(content)
        vbox.setSpacing(8)

        groups = [
            (
                "Papier & Schreibtisch",
                [
                    ("paper_bg", "Papierfarbe"),
                    ("text_fg", "Fließtext"),
                    ("desk_bg", "Schreibtisch"),
                    ("paper_border", "Blattkante"),
                    ("selection_bg", "Auswahlfarbe"),
                    ("dim_fg", "Fokus-Dimmung"),
                ],
            ),
            (
                "Djot-Syntax",
                [
                    ("heading_fg", "Überschriften"),
                    ("marker_fg", "Syntaxzeichen (*, _, #)"),
                    ("footnote_fg", "Fußnoten"),
                    ("sup_sub_fg", "Hoch-/Tiefgestellt"),
                    ("container_fg", "Container (:::)"),
                    ("code_fg", "Code-Text"),
                    ("code_bg", "Code-Hintergrund"),
                ],
            ),
            (
                "Lektorat & Rechtschreibung",
                [
                    ("spellcheck_fg", "Rechtschreib-Wellenlinie"),
                    ("insert_fg", "Eingefügt {+…+}"),
                    ("delete_fg", "Gestrichen {-…-}"),
                    ("comment_fg", "Notiz {% … %}"),
                    ("highlight_bg", "Textmarker {=…=}"),
                    ("nbsp_bg", "Festes Leerzeichen"),
                    ("thinspace_bg", "Schmales Leerzeichen"),
                ],
            ),
            (
                "Oberfläche & Panels",
                [
                    ("toolbar_bg", "Panel-Hintergrund"),
                    ("toolbar_fg", "Panel-Text"),
                    ("toolbar_border", "Rahmen & Trenner"),
                    ("button_hover", "Button-Hover"),
                    ("button_checked", "Button aktiv"),
                ],
            ),
        ]

        for group_title, fields in groups:
            gb = QGroupBox(group_title)
            grid = QGridLayout(gb)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(6)
            for idx, (field_name, label) in enumerate(fields):
                r, c = divmod(idx, 2)
                btn = ColorSwatchButton()
                btn.colorChanged.connect(
                    lambda val, fn=field_name: self._on_field_changed(fn, val)
                )
                self._color_buttons[field_name] = btn
                grid.addWidget(QLabel(label + ":"), r, c * 2)
                grid.addWidget(btn, r, c * 2 + 1)
            vbox.addWidget(gb)

        vbox.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        return tab

    def _build_tab_paper_desk(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        grp_tex = QGroupBox("Texturen & Schreibtischbild")
        form = QFormLayout(grp_tex)

        self.combo_paper_tex, btn_add_ptex = self._make_asset_row(
            "paper_texture", "textures/paper", "Eigenes Papierkorn-Bild hinzufügen"
        )
        form.addRow("Papier-Textur:", self._hbox(self.combo_paper_tex, btn_add_ptex))

        self.combo_desk_tex, btn_add_dtex = self._make_asset_row(
            "desk_texture", "textures/desk", "Eigene Schreibtisch-Textur hinzufügen"
        )
        form.addRow("Schreibtisch-Textur:", self._hbox(self.combo_desk_tex, btn_add_dtex))

        self.combo_desk_img, btn_add_dimg = self._make_asset_row(
            "desk_image", "textures/desk", "Eigenes Vollbild-Schreibtischfoto hinzufügen"
        )
        form.addRow("Vollbild-Schreibtisch:", self._hbox(self.combo_desk_img, btn_add_dimg))

        self.combo_page_break = QComboBox()
        for key, label in PAGE_BREAK_STYLE_LABELS:
            self.combo_page_break.addItem(label, key)
        self.combo_page_break.currentIndexChanged.connect(
            lambda _i: self._on_field_changed(
                "page_break_style", str(self.combo_page_break.currentData() or "simple")
            )
        )
        form.addRow("Normseiten-Trenner:", self.combo_page_break)
        layout.addWidget(grp_tex)

        grp_deco = QGroupBox("4-Ecken-Schreibtisch-Deko (optional)")
        form_d = QFormLayout(grp_deco)
        self.combo_deco_tl, btn_deco = self._make_asset_row(
            "desk_deco_tl", "deco", "Eigenes Deko-PNG für die Ecken hinzufügen"
        )
        self.combo_deco_tr = self._make_simple_combo("desk_deco_tr")
        self.combo_deco_bl = self._make_simple_combo("desk_deco_bl")
        self.combo_deco_br = self._make_simple_combo("desk_deco_br")
        form_d.addRow("Oben links:", self._hbox(self.combo_deco_tl, btn_deco))
        form_d.addRow("Oben rechts:", self.combo_deco_tr)
        form_d.addRow("Unten links:", self.combo_deco_bl)
        form_d.addRow("Unten rechts:", self.combo_deco_br)
        layout.addWidget(grp_deco)

        layout.addStretch()
        return tab

    def _build_tab_mechanics(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        # Lineal & Akzente
        grp_ruler = QGroupBox("Lineal & Farbband")
        f_r = QFormLayout(grp_ruler)
        self.combo_ruler_style = QComboBox()
        for key, label in RULER_STYLE_LABELS:
            self.combo_ruler_style.addItem(label, key)
        self.combo_ruler_style.currentIndexChanged.connect(
            lambda _i: self._on_field_changed(
                "ruler_style", str(self.combo_ruler_style.currentData() or "acryl")
            )
        )
        f_r.addRow("Lineal-Stil:", self.combo_ruler_style)

        btn_rtint = ColorSwatchButton()
        btn_rtint.setToolTip("Färbung des Zeilenlineals beim Lineal-Stil ‚Acryl‘")
        btn_rtint.colorChanged.connect(lambda v: self._on_field_changed("ruler_tint", v))
        self._color_buttons["ruler_tint"] = btn_rtint
        self.lbl_ruler_tint_hint = QLabel("")
        self.lbl_ruler_tint_hint.setStyleSheet("font-size: 11px;")
        btn_rib = ColorSwatchButton()
        btn_rib.colorChanged.connect(lambda v: self._on_field_changed("ribbon_accent", v))
        self._color_buttons["ribbon_accent"] = btn_rib
        f_r.addRow("Acryl-Tönung:", self._hbox(btn_rtint, self.lbl_ruler_tint_hint))
        f_r.addRow("Farbband-Akzent:", btn_rib)
        layout.addWidget(grp_ruler)

        # Typenhebel, Effekte & Chassis (ersetzt chassis_picker.py)
        grp_mech = QGroupBox("Typenhebel, Chassis & Effekte")
        f_m = QFormLayout(grp_mech)

        self.combo_typebar_style = QComboBox()
        self.combo_typebar_style.currentIndexChanged.connect(
            lambda _i: self._on_field_changed(
                "typebar_style", str(self.combo_typebar_style.currentData() or "classic")
            )
        )
        f_m.addRow("Typenhebel-Stil:", self.combo_typebar_style)

        btn_tbcol = ColorSwatchButton(allow_empty=True)
        btn_tbcol.colorChanged.connect(lambda v: self._on_field_changed("typebar_color", v))
        self._color_buttons["typebar_color"] = btn_tbcol
        f_m.addRow("Effekt-/Laserfarbe:", btn_tbcol)

        self.combo_typebar_img, btn_add_tb = self._make_asset_row(
            "typebar_image", "typebars", "Eigene Typenhebel-Grafik (SVG/PNG) hinzufügen"
        )
        f_m.addRow("Typenhebel-Grafik:", self._hbox(self.combo_typebar_img, btn_add_tb))

        self.combo_chassis, btn_add_ch = self._make_asset_row(
            "chassis_image", "chassis", "Eigenes Maschinen-Chassis-Bild hinzufügen"
        )
        f_m.addRow("Maschinen-Chassis:", self._hbox(self.combo_chassis, btn_add_ch))

        self.lbl_chassis_preview = QLabel("Chassis-Vorschau")
        self.lbl_chassis_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_chassis_preview.setFixedHeight(96)
        self.lbl_chassis_preview.setStyleSheet(
            "border: 1px solid rgba(128,128,128,0.4); border-radius: 4px;"
        )
        f_m.addRow("", self.lbl_chassis_preview)

        self.combo_strike_effect = QComboBox()
        for key, label in STRIKE_EFFECT_LABELS:
            self.combo_strike_effect.addItem(label, key)
        self.combo_strike_effect.currentIndexChanged.connect(
            lambda _i: self._on_field_changed(
                "strike_effect", str(self.combo_strike_effect.currentData() or "none")
            )
        )
        f_m.addRow("Einschlag-Effekt:", self.combo_strike_effect)

        self.chk_chassis_shake = QCheckBox("1-px-Chassis-Rückstoß bei Enter (Papier & Text bleiben ruhig)")
        self.chk_chassis_shake.toggled.connect(
            lambda checked: self._on_field_changed("chassis_shake", bool(checked))
        )
        f_m.addRow("", self.chk_chassis_shake)

        self.combo_splash, btn_add_sp = self._make_asset_row(
            "splash_image", "splash", "Eigenes Splash-Startbild hinzufügen"
        )
        f_m.addRow("Splash-Startbild:", self._hbox(self.combo_splash, btn_add_sp))
        layout.addWidget(grp_mech)

        layout.addStretch()
        return tab

    def _build_tab_font_sound(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        grp_font = QGroupBox("Theme-Standardschriftart")
        f_f = QFormLayout(grp_font)
        self.combo_font = QComboBox()
        self.combo_font.addItem("— Globale Editor-Schrift beibehalten —", "")
        preferred = [
            "Courier Prime",
            "Courier New",
            "Consolas",
            "Georgia",
            "Palatino Linotype",
            "Garamond",
            "Times New Roman",
            "Segoe UI",
        ]
        system_fonts = list(QFontDatabase.families())
        added: set[str] = set()
        for fam in preferred + system_fonts:
            if fam and fam not in added:
                added.add(fam)
                self.combo_font.addItem(fam, fam)
        self.combo_font.currentIndexChanged.connect(
            lambda _i: self._on_field_changed(
                "font_family", str(self.combo_font.currentData() or "")
            )
        )
        f_f.addRow("Schriftart:", self.combo_font)
        layout.addWidget(grp_font)

        grp_snd = QGroupBox("Tippsound, Klingel & Theme-Ambience")
        f_s = QFormLayout(grp_snd)

        self.combo_sound_key = self._make_simple_combo("sound_key")
        self.btn_play_key = QPushButton("▶")
        self.btn_play_key.setFixedWidth(34)
        self.btn_play_key.setToolTip("Tippsound probehören")
        self.btn_play_key.clicked.connect(lambda: self._play_preview_sound("key"))
        btn_add_skey = QPushButton("+ WAV…")
        btn_add_skey.clicked.connect(lambda: self._add_sound_asset("sound_key"))
        f_s.addRow("Tippsound:", self._hbox(self.combo_sound_key, self.btn_play_key, btn_add_skey))

        self.combo_sound_bell = self._make_simple_combo("sound_bell")
        self.btn_play_bell = QPushButton("▶")
        self.btn_play_bell.setFixedWidth(34)
        self.btn_play_bell.setToolTip("Wagenrücklauf-Klingel probehören")
        self.btn_play_bell.clicked.connect(lambda: self._play_preview_sound("bell"))
        btn_add_sbell = QPushButton("+ WAV…")
        btn_add_sbell.clicked.connect(lambda: self._add_sound_asset("sound_bell"))
        f_s.addRow("Klingel-Sound:", self._hbox(self.combo_sound_bell, self.btn_play_bell, btn_add_sbell))

        self.combo_sound_ambience = self._make_simple_combo("sound_ambience")
        self.combo_sound_ambience.addItem("— Keine (bewusst still) —", "")
        for pkey in VALID_AMBIENCE_PRESETS:
            self.combo_sound_ambience.addItem(AMBIENCE_PRESET_LABELS.get(pkey, pkey), pkey)
        self.btn_play_ambience = QPushButton("▶")
        self.btn_play_ambience.setFixedWidth(34)
        self.btn_play_ambience.setToolTip("Ambience-Loop probehören / stoppen (erfordert audio_core)")
        self.btn_play_ambience.setEnabled(has_audio_core_synth())
        self.btn_play_ambience.clicked.connect(self._toggle_preview_ambience)
        btn_stop_amb = QPushButton("■")
        btn_stop_amb.setFixedWidth(34)
        btn_stop_amb.setToolTip("Sound-Vorschau stoppen")
        btn_stop_amb.clicked.connect(self._stop_preview_sound)
        f_s.addRow(
            "Ambience-Preset:",
            self._hbox(self.combo_sound_ambience, self.btn_play_ambience, btn_stop_amb),
        )

        hint = QLabel(
            "Hinweis: Probehören (▶) spielt den gewählten WAV-Sound oder Ambience-Loop auch dann ab, "
            "wenn Sound/Ambience global gerade ausgeschaltet ist."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size: 11px;")
        f_s.addRow(hint)
        layout.addWidget(grp_snd)

        layout.addStretch()
        return tab

    @staticmethod
    def _hbox(*widgets: QWidget) -> QWidget:
        box = QWidget()
        hl = QHBoxLayout(box)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(5)
        for idx, w in enumerate(widgets):
            hl.addWidget(w, 1 if idx == 0 else 0)
        return box

    def _make_simple_combo(self, field_name: str) -> QComboBox:
        cb = QComboBox()
        cb.currentIndexChanged.connect(
            lambda _i, fn=field_name, c=cb: self._on_field_changed(fn, str(c.currentData() or ""))
        )
        return cb

    def _make_asset_row(
        self,
        field_name: str,
        user_subdir: str,
        tooltip: str,
    ) -> tuple[QComboBox, QPushButton]:
        cb = self._make_simple_combo(field_name)
        btn = QPushButton("+ Bild…")
        btn.setToolTip(tooltip)
        btn.clicked.connect(
            lambda _checked=False, fn=field_name, sd=user_subdir: self._add_image_asset(fn, sd)
        )
        return cb, btn

    # ------------------------------------------------------------------
    # Dropdowns & Asset-Listen befüllen
    # ------------------------------------------------------------------
    def _all_available_themes(self) -> dict[str, Theme]:
        win_themes = getattr(self.ctx.window, "themes", None)
        if isinstance(win_themes, dict) and win_themes:
            return dict(win_themes)
        return load_all_themes()

    def _populate_theme_dropdown(self, select_key: str = "") -> None:
        self._loading = True
        try:
            themes = self._all_available_themes()
            self.combo_theme.clear()
            ordered = sorted(
                themes.items(),
                key=lambda kv: (0 if is_builtin_theme(kv[0]) else 1, kv[1].name.lower()),
            )
            selected_idx = 0
            for idx, (key, th) in enumerate(ordered):
                tag = "Standard" if (is_builtin_theme(key) and not is_user_theme(key)) else "Eigenes"
                self.combo_theme.addItem(f"{th.name}  [{tag}]", key)
                if key == select_key:
                    selected_idx = idx
            self.combo_theme.setCurrentIndex(selected_idx)
        finally:
            self._loading = False

    def _populate_asset_combos(self) -> None:
        self._fill_combo(
            self.combo_paper_tex,
            collect_asset_choices(("textures/paper", "textures"), IMAGE_EXTS, none_label="— Keine —"),
        )
        self._fill_combo(
            self.combo_desk_tex,
            collect_asset_choices(("textures/desk", "textures"), IMAGE_EXTS, none_label="— Keine —"),
        )
        self._fill_combo(
            self.combo_desk_img,
            collect_asset_choices(("textures/desk", "textures", "images"), IMAGE_EXTS, none_label="— Kein Vollbild —"),
        )
        deco_choices = collect_asset_choices(("deco", "textures/deco"), IMAGE_EXTS, none_label="— Keine —")
        for cb in (self.combo_deco_tl, self.combo_deco_tr, self.combo_deco_bl, self.combo_deco_br):
            self._fill_combo(cb, deco_choices)

        # Typenhebel-Stile inkl. dynamisch registrierter Plugin-Renderer (z. B. daisy_wheel)
        tb_styles = list(BUILTIN_TYPEBAR_STYLES)
        known = {k for k, _ in tb_styles}
        pm = getattr(self.ctx.window, "plugin_manager", None)
        if pm is not None and hasattr(pm, "typebar_renderers"):
            for style_name in sorted(pm.typebar_renderers.keys()):
                if style_name not in known:
                    tb_styles.append((style_name, f"{style_name} (Plugin-Renderer)"))
                    known.add(style_name)
        self.combo_typebar_style.clear()
        for k, lbl in tb_styles:
            self.combo_typebar_style.addItem(lbl, k)

        self._fill_combo(
            self.combo_typebar_img,
            collect_asset_choices(("typebars",), IMAGE_EXTS, none_label="— Standard / Vektor —"),
        )
        self._fill_combo(
            self.combo_chassis,
            collect_asset_choices(
                ("chassis", ""),
                IMAGE_EXTS,
                include_none=True,
                none_label="— Standard (typenwerk) —",
                extra_entries=[("— Kein Foto-Chassis (nur Vektor) —", "none")],
            ),
        )
        self._fill_combo(
            self.combo_splash,
            collect_asset_choices(("splash",), IMAGE_EXTS, none_label="— Standard-Splash —"),
        )
        self._fill_combo(
            self.combo_sound_key,
            collect_asset_choices(("sounds",), SOUND_EXTS, none_label="— Standard (key.wav) —"),
        )
        self._fill_combo(
            self.combo_sound_bell,
            collect_asset_choices(("sounds",), SOUND_EXTS, none_label="— Standard (bell.wav) —"),
        )

    @staticmethod
    def _fill_combo(combo: QComboBox, entries: list[tuple[str, str]]) -> None:
        combo.clear()
        for label, val in entries:
            combo.addItem(label, val)

    @staticmethod
    def _select_combo_value(combo: QComboBox, value: str) -> None:
        val = str(value or "").strip()
        idx = combo.findData(val)
        if idx < 0 and val:
            combo.addItem(f"{val}  (benutzerdefiniert)", val)
            idx = combo.count() - 1
        combo.setCurrentIndex(max(0, idx))

    # ------------------------------------------------------------------
    # Theme <-> UI Synchronisation & Live-Vorschau
    # ------------------------------------------------------------------
    def _load_theme_into_ui(self, theme: Theme) -> None:
        self._loading = True
        try:
            self._populate_asset_combos()

            for field_name, btn in self._color_buttons.items():
                btn.set_hex_color(str(getattr(theme, field_name, "") or ""))

            self._select_combo_value(self.combo_paper_tex, theme.paper_texture)
            self._select_combo_value(self.combo_desk_tex, theme.desk_texture)
            self._select_combo_value(self.combo_desk_img, theme.desk_image)
            self._select_combo_value(self.combo_page_break, theme.page_break_style)
            self._select_combo_value(self.combo_deco_tl, theme.desk_deco_tl)
            self._select_combo_value(self.combo_deco_tr, theme.desk_deco_tr)
            self._select_combo_value(self.combo_deco_bl, theme.desk_deco_bl)
            self._select_combo_value(self.combo_deco_br, theme.desk_deco_br)

            self._select_combo_value(self.combo_ruler_style, theme.ruler_style)
            self._select_combo_value(self.combo_typebar_style, theme.typebar_style)
            self._select_combo_value(self.combo_typebar_img, theme.typebar_image)
            self._select_combo_value(self.combo_chassis, theme.chassis_image)
            self._select_combo_value(self.combo_strike_effect, theme.strike_effect)
            self.chk_chassis_shake.setChecked(bool(getattr(theme, "chassis_shake", False)))
            self._select_combo_value(self.combo_splash, theme.splash_image)

            self._select_combo_value(self.combo_font, theme.font_family)
            self._select_combo_value(self.combo_sound_key, theme.sound_key)
            self._select_combo_value(self.combo_sound_bell, theme.sound_bell)
            self._select_combo_value(self.combo_sound_ambience, getattr(theme, "sound_ambience", ""))

            self._update_chassis_preview(theme.chassis_image)
            self._update_ruler_tint_state()
            self._update_contrast_indicators()
            self._update_button_states()
        finally:
            self._loading = False

    def _is_editable_user_theme(self, key: str) -> bool:
        return is_user_theme(key) and not is_builtin_theme(key)

    def _update_button_states(self) -> None:
        editable = self._is_editable_user_theme(self._current_key)
        self.btn_save.setEnabled(editable)
        self.btn_rename.setEnabled(editable)
        self.btn_delete.setEnabled(editable)
        self.btn_revert.setEnabled(self._dirty)
        self.btn_set_project.setEnabled(self.ctx.project is not None)

        if editable:
            self.lbl_lock_hint.setText(
                f"Eigenes Benutzer-Theme ({self._current_key}.json) — Änderungen können direkt gespeichert werden."
            )
        else:
            self.lbl_lock_hint.setText(
                "Eingebautes Theme (schreibgeschützt) — Live-Test möglich; zum Speichern bitte „Als eigenes Theme kopieren…“ wählen."
            )

    def _update_contrast_indicators(self) -> None:
        results = evaluate_theme_contrast(self._working_theme)
        color_map = {"green": "#2E7D32", "yellow": "#B27B16", "red": "#C62828"}
        name_map = {"text": "Fließtext", "spellcheck": "Rechtschreibung", "editorial": "Lektorat"}
        for key, info in results.items():
            lbl = self._contrast_labels.get(key)
            if lbl is None:
                continue
            dot_c = color_map[info["level"]]
            lbl.setText(f"<span style='color:{dot_c};'>●</span> {name_map[key]}: {info['ratio']:.1f}:1")
            lbl.setToolTip(info["detail"])

    def _update_chassis_preview(self, value: str) -> None:
        val = str(value or "").strip()
        if val.lower() in ("none", "off", "aus"):
            self.lbl_chassis_preview.setPixmap(QPixmap())
            self.lbl_chassis_preview.setText("Kein Foto-Chassis aktiv (nur Vektor-Typenkorb)")
            return

        path = None
        if val:
            path = resolve_theme_asset(val, subdirs=("", "chassis", "images"))
        else:
            for name in ("typenwerk.png", "typenwerk.jpg", "typenwerk.jpeg"):
                cand = get_app_root() / "assets" / name
                if cand.is_file():
                    path = cand
                    break

        if path is None:
            self.lbl_chassis_preview.setPixmap(QPixmap())
            self.lbl_chassis_preview.setText("Keine Chassis-Bilddatei gefunden")
            return

        pm = QPixmap(str(path))
        if pm.isNull():
            self.lbl_chassis_preview.setPixmap(QPixmap())
            self.lbl_chassis_preview.setText("Bild konnte nicht geladen werden")
            return

        scaled = pm.scaled(
            360,
            88,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.lbl_chassis_preview.setText("")
        self.lbl_chassis_preview.setPixmap(scaled)

    def _apply_live_preview(self) -> None:
        win = self.ctx.window
        self._applying_preview = True
        try:
            if hasattr(win, "apply_theme"):
                win.apply_theme(self._working_theme)
            elif hasattr(self.ctx, "editor"):
                self.ctx.editor.apply_theme(self._working_theme)
        finally:
            self._applying_preview = False

    def _update_ruler_tint_state(self) -> None:
        btn = self._color_buttons.get("ruler_tint")
        if btn is None:
            return
        is_acryl = str(getattr(self._working_theme, "ruler_style", "acryl") or "acryl").strip().lower() == "acryl"
        btn.setEnabled(is_acryl)
        if hasattr(self, "lbl_ruler_tint_hint"):
            self.lbl_ruler_tint_hint.setText(
                "" if is_acryl else "(nur aktiv bei Stil „Acryl“)"
            )

    def _on_field_changed(self, field_name: str, value: Any) -> None:
        if self._loading:
            return
        if not hasattr(self._working_theme, field_name):
            return
        setattr(self._working_theme, field_name, value)
        self._dirty = True
        if field_name == "chassis_image":
            self._update_chassis_preview(str(value or ""))
        if field_name == "ruler_style":
            self._update_ruler_tint_state()
        if field_name in ("paper_bg", "text_fg", "spellcheck_fg", "insert_fg", "delete_fg"):
            self._update_contrast_indicators()
        self._update_button_states()
        self._apply_live_preview()

    def _on_theme_selected(self, _index: int) -> None:
        if self._loading:
            return
        key = str(self.combo_theme.currentData() or "")
        themes = self._all_available_themes()
        selected = themes.get(key)
        if selected is None:
            return
        self._current_key = key
        self._working_theme = Theme(**asdict(selected))
        self._dirty = False
        self._load_theme_into_ui(self._working_theme)
        self._apply_live_preview()

    # ------------------------------------------------------------------
    # Aktionen: Kopieren, Speichern, Umbenennen, Löschen, Verwerfen, Import/Export, Projekt
    # ------------------------------------------------------------------
    def duplicate_working_theme(self, new_name: str) -> Theme:
        """Legt eine kollisionsfreie Benutzer-Kopie des aktuellen Arbeits-Themes an."""
        clean_name = (new_name or "").strip() or f"{self._working_theme.name} (Kopie)"
        existing = set(self._all_available_themes().keys())
        new_key = unique_user_theme_key(clean_name, existing_keys=existing)

        copy_theme = Theme(**asdict(self._working_theme))
        copy_theme.key = new_key
        copy_theme.name = clean_name
        save_user_theme(copy_theme)

        self._current_key = new_key
        self._working_theme = Theme(**asdict(copy_theme))
        self._baseline_theme = Theme(**asdict(copy_theme))
        self._dirty = False

        self._sync_main_window_themes(activate_key=new_key)
        self._populate_theme_dropdown(select_key=new_key)
        self._load_theme_into_ui(self._working_theme)
        self.lbl_status.setText(f"Eigenes Theme „{clean_name}“ gespeichert ({new_key}.json).")
        return copy_theme

    def _duplicate_theme(self) -> None:
        suggested = f"{self._working_theme.name} (Eigenes)"
        name, ok = QInputDialog.getText(
            self,
            "Als eigenes Theme kopieren",
            "Name für das neue Theme:",
            text=suggested,
        )
        if not ok or not name.strip():
            return
        self.duplicate_working_theme(name.strip())

    def _save_current_theme(self) -> bool:
        if not self._is_editable_user_theme(self._current_key):
            self._duplicate_theme()
            return False
        save_user_theme(self._working_theme)
        self._baseline_theme = Theme(**asdict(self._working_theme))
        self._dirty = False
        self._sync_main_window_themes(activate_key=self._current_key)
        self._update_button_states()
        self.lbl_status.setText(f"Theme „{self._working_theme.name}“ gespeichert.")
        return True

    def _rename_current_theme(self) -> None:
        if not self._is_editable_user_theme(self._current_key):
            return
        new_name, ok = QInputDialog.getText(
            self,
            "Theme umbenennen",
            "Neuer Name:",
            text=self._working_theme.name,
        )
        if not ok or not new_name.strip():
            return
        old_key = self._current_key
        existing = set(self._all_available_themes().keys()) - {old_key}
        new_key = unique_user_theme_key(new_name.strip(), existing_keys=existing)

        self._working_theme.name = new_name.strip()
        self._working_theme.key = new_key
        save_user_theme(self._working_theme)
        if new_key != old_key:
            delete_user_theme(old_key)

        self._current_key = new_key
        self._baseline_theme = Theme(**asdict(self._working_theme))
        self._dirty = False
        self._sync_main_window_themes(activate_key=new_key)
        self._populate_theme_dropdown(select_key=new_key)
        self._update_button_states()
        self.lbl_status.setText(f"Theme umbenannt zu „{new_name.strip()}“.")

    def delete_theme_by_key(self, key: str) -> bool:
        """Löscht ein Benutzer-Theme; fällt bei aktivem Theme sauber auf 'buero' zurück."""
        if not self._is_editable_user_theme(key):
            return False
        delete_user_theme(key)

        win = self.ctx.window
        was_active = getattr(getattr(win, "theme", None), "key", "") == key or (
            getattr(getattr(win, "settings", None), "theme", "") == key
        )
        if was_active:
            if hasattr(win, "settings"):
                win.settings.theme = "buero"
                win.settings.save()
            fallback = BUILTIN_THEMES["buero"]
            self._current_key = "buero"
            self._working_theme = Theme(**asdict(fallback))
            self._baseline_theme = Theme(**asdict(fallback))
            self._dirty = False
            self._sync_main_window_themes(activate_key="buero")
        else:
            self._sync_main_window_themes(activate_key=None)
            self._current_key = self._baseline_theme.key
            self._working_theme = Theme(**asdict(self._baseline_theme))
            self._dirty = False

        self._populate_theme_dropdown(select_key=self._current_key)
        self._load_theme_into_ui(self._working_theme)
        self.lbl_status.setText("Benutzer-Theme gelöscht (Fallback auf Büro).")
        return True

    def _delete_current_theme(self) -> None:
        if not self._is_editable_user_theme(self._current_key):
            return
        ans = QMessageBox.question(
            self,
            "Theme löschen",
            f"Soll das eigene Theme „{self._working_theme.name}“ dauerhaft gelöscht werden?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.delete_theme_by_key(self._current_key)

    def _revert_changes(self) -> None:
        themes = self._all_available_themes()
        original = themes.get(self._current_key, self._baseline_theme)
        self._working_theme = Theme(**asdict(original))
        self._dirty = False
        self._load_theme_into_ui(self._working_theme)
        self._apply_live_preview()
        self.lbl_status.setText("Ungespeicherte Änderungen verworfen.")

    def _export_theme_dialog(self) -> None:
        suggested = str(Path.home() / f"{self._working_theme.key}.json")
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Theme exportieren",
            suggested,
            "Theme-JSON (*.json)",
        )
        if not dest:
            return
        try:
            Path(dest).write_text(
                json.dumps(asdict(self._working_theme), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self.lbl_status.setText(f"Theme exportiert nach {Path(dest).name}.")
        except OSError as exc:
            QMessageBox.warning(self, "Export fehlgeschlagen", str(exc))

    def import_theme_file(self, src_path: Path | str) -> Theme:
        """Importiert eine Theme-JSON-Datei defensiv als neues kollisionsfreies Benutzer-Theme."""
        p = Path(src_path)
        raw_text = p.read_text(encoding="utf-8")
        parsed = parse_theme_json_text(p.stem, raw_text)
        existing = set(self._all_available_themes().keys())
        new_key = unique_user_theme_key(parsed.key or parsed.name, existing_keys=existing)
        parsed.key = new_key
        save_user_theme(parsed)

        self._current_key = new_key
        self._working_theme = Theme(**asdict(parsed))
        self._baseline_theme = Theme(**asdict(parsed))
        self._dirty = False
        self._sync_main_window_themes(activate_key=new_key)
        self._populate_theme_dropdown(select_key=new_key)
        self._load_theme_into_ui(self._working_theme)
        self.lbl_status.setText(f"Theme „{parsed.name}“ importiert ({new_key}.json).")
        return parsed

    def _import_theme_dialog(self) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self,
            "Theme importieren",
            str(get_user_themes_dir()),
            "Theme-JSON (*.json)",
        )
        if not src:
            return
        try:
            self.import_theme_file(src)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Theme-Import fehlgeschlagen", str(exc))

    def assign_to_current_project(self) -> bool:
        """Setzt das aktuelle Theme als Projekt-Theme in projekt.yaml."""
        proj = self.ctx.project
        if proj is None:
            return False
        if self._dirty and self._is_editable_user_theme(self._current_key):
            self._save_current_theme()

        proj.theme = self._current_key
        if hasattr(proj, "save_config"):
            proj.save_config()

        win = self.ctx.window
        if hasattr(win, "refresh_themes"):
            win.refresh_themes(reload_disk=True)
        if hasattr(win, "project_settings") and hasattr(win.project_settings, "load_from_project"):
            win.project_settings.load_from_project(
                proj,
                win.settings.to_dict() if hasattr(win, "settings") else None,
            )
        self.lbl_status.setText(f"Projekt-Theme in projekt.yaml auf „{self._working_theme.name}“ gesetzt.")
        return True

    def _assign_to_project(self) -> None:
        if self.assign_to_current_project():
            self.ctx.show_status(f"Projekt-Theme gesetzt: {self._working_theme.name}", 3000)

    def _add_image_asset(self, field_name: str, user_subdir: str) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self,
            "Eigenes Bild hinzufügen",
            str(Path.home()),
            "Bilder (*.png *.jpg *.jpeg *.webp *.svg)",
        )
        if not src:
            return
        try:
            rel_name = copy_asset_to_user_themes(src, subdir=user_subdir)
        except OSError as exc:
            QMessageBox.warning(self, "Kopieren fehlgeschlagen", str(exc))
            return

        setattr(self._working_theme, field_name, rel_name)
        self._dirty = True
        self._load_theme_into_ui(self._working_theme)
        self._apply_live_preview()
        self.lbl_status.setText(f"Asset „{rel_name}“ portabel ins Benutzerverzeichnis kopiert.")

    def _add_sound_asset(self, field_name: str) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self,
            "Eigenen WAV-Sound hinzufügen",
            str(Path.home()),
            "WAV-Audio (*.wav)",
        )
        if not src:
            return
        try:
            rel_name = copy_asset_to_user_themes(src, subdir="sounds")
        except OSError as exc:
            QMessageBox.warning(self, "Kopieren fehlgeschlagen", str(exc))
            return

        setattr(self._working_theme, field_name, rel_name)
        self._dirty = True
        self._load_theme_into_ui(self._working_theme)
        self._apply_live_preview()
        self.lbl_status.setText(f"Sound „{rel_name}“ portabel ins Benutzerverzeichnis kopiert.")

    def preview_sound(self, kind: str) -> tuple[bool, str]:
        """Spielt den gewählten Tipp- oder Klingelsound sofort ab (auch bei stummem Tippsound)."""
        ref = self._working_theme.sound_key if kind == "key" else self._working_theme.sound_bell
        default_name = "key.wav" if kind == "key" else "bell.wav"
        if ref:
            path = resolve_theme_asset(ref, subdirs=("", "sounds"))
        else:
            path = resolve_theme_asset(default_name, subdirs=("sounds", ""))

        if path is None or not path.is_file():
            msg = f"Sound-Datei nicht gefunden: {ref or default_name}"
            self.lbl_status.setText(msg)
            return False, msg

        self._sound_preview.stop()
        self._sound_preview.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._sound_preview.play()
        msg = f"Probehören: {path.name}"
        self.lbl_status.setText(msg)
        return True, msg

    def _play_preview_sound(self, kind: str) -> None:
        self._sound_preview.setLoopCount(1)
        self._sound_preview.setVolume(0.60)
        self.preview_sound(kind)

    def _stop_preview_sound(self) -> None:
        self._sound_preview.stop()
        self.lbl_status.setText("Sound-Vorschau gestoppt.")

    def _toggle_preview_ambience(self) -> None:
        if self._sound_preview.isPlaying():
            self._stop_preview_sound()
            return
        preset = str(getattr(self._working_theme, "sound_ambience", "") or "").strip().lower()
        if not preset or preset not in VALID_AMBIENCE_PRESETS:
            self.lbl_status.setText("Kein Ambience-Preset für dieses Theme gewählt.")
            return
        if not has_audio_core_synth():
            self.lbl_status.setText("audio_core (synth) ist nicht geladen — Ambience-Vorschau nicht verfügbar.")
            return
        try:
            import audio_core

            amb_dir = get_sound_cache_dir() / "ambience"
            amb_dir.mkdir(parents=True, exist_ok=True)
            wav_path = amb_dir / f"ambience_{preset}_{_AMBIENCE_CACHE_VERSION}.wav"
            if not (wav_path.is_file() and wav_path.stat().st_size > 10_000):
                audio_core.generate_ambience(preset, str(wav_path), _AMBIENCE_DURATION_SEC, 44100, 42)
            self._sound_preview.stop()
            self._sound_preview.setSource(QUrl.fromLocalFile(str(wav_path.resolve())))
            self._sound_preview.setLoopCount(int(QSoundEffect.Loop.Infinite.value))
            self._sound_preview.setVolume(0.35)
            self._sound_preview.play()
            lbl = AMBIENCE_PRESET_LABELS.get(preset, preset)
            self.lbl_status.setText(f"Ambience-Vorschau läuft: {lbl} (■ zum Stoppen)")
        except Exception as exc:
            self.lbl_status.setText(f"Ambience-Vorschau fehlgeschlagen: {exc}")

    def _sync_main_window_themes(self, activate_key: str | None) -> None:
        win = self.ctx.window
        self._applying_preview = True
        try:
            if activate_key and hasattr(win, "settings"):
                win.settings.theme = activate_key
                win.settings.theme_user_selected = True
                win.settings.save()
            if hasattr(win, "refresh_themes"):
                win.refresh_themes(reload_disk=True)
            if activate_key and hasattr(win, "themes") and activate_key in win.themes and hasattr(win, "apply_theme"):
                win.apply_theme(win.themes[activate_key])
        finally:
            self._applying_preview = False

    def apply_theme(self, theme: Theme | None) -> None:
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
            QComboBox {{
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
                padding: 4px 9px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            QPushButton:disabled {{
                opacity: 0.5;
            }}
            """
        )

    def closeEvent(self, event) -> None:
        self._sound_preview.stop()
        # Ungespeicherte Live-Vorschau beim Schließen rückstandslos auf Baseline zurücksetzen
        if self._dirty:
            self._working_theme = Theme(**asdict(self._baseline_theme))
            self._dirty = False
            self._apply_live_preview()
        super().closeEvent(event)


def register(ctx) -> None:
    state: dict[str, Any] = {"dialog": None}

    def _open_studio() -> None:
        dlg = state.get("dialog")
        if dlg is None:
            parent_w = ctx.window if isinstance(ctx.window, QWidget) else None
            dlg = ThemeStudioDialog(ctx, parent=parent_w)
            state["dialog"] = dlg
        else:
            # Aktualisiere Baseline & Projekt-Button-Status beim erneuten Öffnen
            active = ctx.theme if ctx.theme is not None else BUILTIN_THEMES["papier"]
            dlg._baseline_theme = Theme(**asdict(active))
            dlg._current_key = active.key
            dlg._working_theme = Theme(**asdict(active))
            dlg._dirty = False
            dlg._populate_theme_dropdown(select_key=active.key)
            dlg._load_theme_into_ui(dlg._working_theme)
        dlg.apply_theme(ctx.theme)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_theme_changed(theme) -> None:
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

    ctx.on("on_theme_changed", _on_theme_changed)
    ctx.on_unload(_on_unload)

    ctx.add_command(
        title="Theme-Studio…",
        callback=_open_studio,
        keywords="theme studio farben kontrast textur chassis lineal sound editor optik",
        category="Optik & UI",
    )
