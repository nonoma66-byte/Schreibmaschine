from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.themes import BUILTIN_THEMES, Theme


class ViewPanel(QWidget):
    """Rechter Tab 'Ansicht': Mechanik, Zoom, Theme, Schreibhilfen & App-Steuerung."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()
        self.apply_theme(BUILTIN_THEMES["papier"])

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sectionLabel")
        return lbl

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("dividerLine")
        return line

    def _make_btn(self, text: str, checkable: bool = False, tooltip: str = "") -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            btn.setToolTip(tooltip)
        return btn

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(10, 10, 10, 12)
        layout.setSpacing(7)

        # --- Ansicht & Mechanik ---
        layout.addWidget(self._section_label("Ansicht & Mechanik"))
        grid_view = QGridLayout()
        grid_view.setSpacing(5)

        self.btn_ruler = self._make_btn("Lineal (F6)", checkable=True)
        self.btn_ruler.setChecked(True)
        self.btn_mech = self._make_btn("Typenwerk (F7)", checkable=True)
        self.btn_mech.setChecked(True)
        self.btn_focus = self._make_btn("Fokus (F8)", checkable=True)
        self.btn_typewriter = self._make_btn("Walze (F9)", checkable=True)
        self.btn_typewriter.setChecked(True)
        self.btn_sound = self._make_btn("Tippsound", checkable=True)
        self.btn_sidebar = self._make_btn("Projekt (F10)", checkable=True)
        self.btn_sidebar.setChecked(True)

        grid_view.addWidget(self.btn_ruler, 0, 0)
        grid_view.addWidget(self.btn_mech, 0, 1)
        grid_view.addWidget(self.btn_focus, 1, 0)
        grid_view.addWidget(self.btn_typewriter, 1, 1)
        grid_view.addWidget(self.btn_sound, 2, 0)
        grid_view.addWidget(self.btn_sidebar, 2, 1)
        layout.addLayout(grid_view)

        self.chk_justify = QCheckBox("Blocksatz-Vorschau")
        self.chk_justify.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_justify.setToolTip(
            "Fließtext-Absätze im Blocksatz anzeigen (inkl. Live-Umbruch weicher Trennzeichen)"
        )
        layout.addWidget(self.chk_justify)

        self.chk_atmosphere = QCheckBox("Atmosphäre-Effekte")
        self.chk_atmosphere.setChecked(True)
        self.chk_atmosphere.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_atmosphere.setToolTip(
            "Texturen, Schreibtischbilder, Deko-Renderer, Einschlag-Effekte und Chassis-Shake ein-/ausschalten"
        )
        layout.addWidget(self.chk_atmosphere)

        # Schrift-Zoom & Theme
        zoom_row = QHBoxLayout()
        zoom_row.setSpacing(4)
        self.btn_zoom_out = self._make_btn("A−", tooltip="Strg+-")
        self.btn_zoom_reset = self._make_btn("100 %", tooltip="Strg+0")
        self.btn_zoom_in = self._make_btn("A+", tooltip="Strg++")
        zoom_row.addWidget(self.btn_zoom_out)
        zoom_row.addWidget(self.btn_zoom_reset)
        zoom_row.addWidget(self.btn_zoom_in)
        layout.addLayout(zoom_row)

        self.theme_combo = QComboBox()
        layout.addWidget(self.theme_combo)

        layout.addWidget(self._divider())

        # --- Schreibhilfen ---
        layout.addWidget(self._section_label("Schreibhilfen"))
        grid_assist = QGridLayout()
        grid_assist.setSpacing(5)
        self.btn_spellcheck = self._make_btn("Rechtschreibung", checkable=True)
        self.btn_spellcheck.setChecked(True)
        self.btn_ghostwriter = self._make_btn("Ghostwriter", checkable=True)
        self.btn_ghostwriter.setChecked(True)
        grid_assist.addWidget(self.btn_spellcheck, 0, 0)
        grid_assist.addWidget(self.btn_ghostwriter, 0, 1)
        layout.addLayout(grid_assist)

        layout.addWidget(self._divider())

        # --- Projekt & Datei ---
        layout.addWidget(self._section_label("Projekt & Datei"))
        grid_file = QGridLayout()
        grid_file.setSpacing(5)
        self.btn_new_proj = self._make_btn("Neues Projekt")
        self.btn_open_proj = self._make_btn("Projekt öffnen")
        self.btn_save = self._make_btn("Speichern", tooltip="Strg+S")
        self.btn_milestone = self._make_btn("Meilenstein", tooltip="Dauerhaften Snapshot sichern")
        grid_file.addWidget(self.btn_new_proj, 0, 0)
        grid_file.addWidget(self.btn_open_proj, 0, 1)
        grid_file.addWidget(self.btn_save, 1, 0)
        grid_file.addWidget(self.btn_milestone, 1, 1)
        layout.addLayout(grid_file)

        layout.addWidget(self._divider())

        # --- App & Hilfe ---
        layout.addWidget(self._section_label("App & Hilfe"))
        grid_extra = QGridLayout()
        grid_extra.setSpacing(5)
        self.btn_palette = self._make_btn("Befehle (Strg+P)")
        self.btn_settings = self._make_btn("Einstellungen…", tooltip="Strg+,")
        self.btn_help = self._make_btn("Hilfe (F1)")
        self.btn_menubar = self._make_btn("Menüleiste", checkable=True, tooltip="Strg+M")
        self.btn_menubar.setChecked(True)

        grid_extra.addWidget(self.btn_palette, 0, 0)
        grid_extra.addWidget(self.btn_settings, 0, 1)
        grid_extra.addWidget(self.btn_help, 1, 0)
        grid_extra.addWidget(self.btn_menubar, 1, 1)
        layout.addLayout(grid_extra)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def apply_theme(self, theme: Theme):
        self.setStyleSheet(f"""
            ViewPanel, QScrollArea, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLabel#sectionLabel {{
                color: {theme.comment_fg};
                font-size: 11px;
                font-weight: bold;
                padding-top: 2px;
            }}
            QFrame#dividerLine {{
                color: {theme.toolbar_border};
                background-color: {theme.toolbar_border};
                max-height: 1px;
            }}
            QPushButton {{
                background-color: {theme.button_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 7px;
                font-size: 11.5px;
            }}
            QPushButton:hover {{ background-color: {theme.button_hover}; }}
            QPushButton:checked {{
                background-color: {theme.button_checked};
                font-weight: bold;
            }}
            QComboBox {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 6px;
                font-size: 11.5px;
            }}
            QCheckBox {{
                color: {theme.toolbar_fg};
                font-size: 11.5px;
                spacing: 6px;
                padding: 2px 1px;
            }}
        """)