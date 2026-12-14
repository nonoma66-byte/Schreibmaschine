from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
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


class ToolsPanel(QWidget):
    """Rechter Tab 'Schreiben': Reiner Werkzeugkasten für Djot-Formatierung, Blöcke, Sprache & Glyphen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._updating_context: bool = False
        self._context_buttons: dict[str, QPushButton] = {}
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

    def _make_btn(self, text: str, tooltip: str = "", *, checkable: bool = False) -> QPushButton:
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

        # --- Zeichenformatierung ---
        layout.addWidget(self._section_label("Zeichenformat (Djot)"))
        grid_fmt = QGridLayout()
        grid_fmt.setSpacing(5)

        self.btn_bold = self._make_btn("Fett *", "Strg+B", checkable=True)
        self.btn_italic = self._make_btn("Kursiv _", "Strg+I", checkable=True)
        self.btn_sup = self._make_btn("Hoch ^", "Strg+Alt+H", checkable=True)
        self.btn_sub = self._make_btn("Tief ~", "Strg+Alt+T", checkable=True)
        self.btn_inline_code = self._make_btn("Code `…`", "Inline-Code einfügen / entfernen", checkable=True)
        self.btn_formula = self._make_btn("Formel $`…`", "Djot-Formel (LaTeX-Syntax)")
        self.btn_footnote = self._make_btn("Fußnote [^]", "Strg+Umschalt+F")
        self.btn_quick_note = self._make_btn("Notiz {%}", "Strg+Umschalt+N")

        grid_fmt.addWidget(self.btn_bold, 0, 0)
        grid_fmt.addWidget(self.btn_italic, 0, 1)
        grid_fmt.addWidget(self.btn_sup, 1, 0)
        grid_fmt.addWidget(self.btn_sub, 1, 1)
        grid_fmt.addWidget(self.btn_inline_code, 2, 0)
        grid_fmt.addWidget(self.btn_formula, 2, 1)
        grid_fmt.addWidget(self.btn_footnote, 3, 0)
        grid_fmt.addWidget(self.btn_quick_note, 3, 1)
        layout.addLayout(grid_fmt)

        layout.addWidget(self._divider())

        # --- Blöcke & Struktur ---
        layout.addWidget(self._section_label("Blöcke & Struktur"))

        # Überschriften H1–H3 schnell erreichbar (H1–H6 auch per Strg+1..6)
        h_row = QHBoxLayout()
        h_row.setSpacing(4)
        self.btn_h1 = self._make_btn("H1", "Überschrift 1 (Strg+1)", checkable=True)
        self.btn_h2 = self._make_btn("H2", "Überschrift 2 (Strg+2)", checkable=True)
        self.btn_h3 = self._make_btn("H3", "Überschrift 3 (Strg+3)", checkable=True)
        h_row.addWidget(self.btn_h1)
        h_row.addWidget(self.btn_h2)
        h_row.addWidget(self.btn_h3)
        layout.addLayout(h_row)

        # Div-Container mit Vorlagen-Dropdown
        div_row = QHBoxLayout()
        div_row.setSpacing(5)
        self.div_class_combo = QComboBox()
        self.div_class_combo.setEditable(True)
        self.div_class_combo.setFixedWidth(86)
        for cls_name in ("brief", "hinweis", "exkurs", "tagebuch", "inschrift"):
            self.div_class_combo.addItem(cls_name)
        self.btn_div = self._make_btn("Div :::", "Container-Block ::: klasse umschalten", checkable=True)
        div_row.addWidget(self.div_class_combo)
        div_row.addWidget(self.btn_div, stretch=1)
        layout.addLayout(div_row)

        # Weitere Djot-Blöcke
        grid_blocks = QGridLayout()
        grid_blocks.setSpacing(5)
        self.btn_code_block = self._make_btn("Codeblock ```", "Mehrzeiliger Codeblock")
        self.btn_quote = self._make_btn("Zitat >", "Zitatblock umschalten", checkable=True)
        self.btn_scene_break = self._make_btn("Trennlinie ---", "Szenenwechsel einfügen")
        self.btn_definition = self._make_btn("Definition :", "Glossar- / Definitionsliste")
        self.btn_table = self._make_btn(
            "⊞ Tabelle…",
            "Djot-Tabelle einfügen oder bestehende Tabelle am Cursor bearbeiten (Strg+Umschalt+T)",
        )

        grid_blocks.addWidget(self.btn_code_block, 0, 0)
        grid_blocks.addWidget(self.btn_quote, 0, 1)
        grid_blocks.addWidget(self.btn_scene_break, 1, 0)
        grid_blocks.addWidget(self.btn_definition, 1, 1)
        grid_blocks.addWidget(self.btn_table, 2, 0, 1, 2)
        layout.addLayout(grid_blocks)

        layout.addWidget(self._divider())

        # --- Sprache & Glyphen ---
        layout.addWidget(self._section_label("Sprache & Glyphen"))
        lang_row = QHBoxLayout()
        lang_row.setSpacing(5)
        self.lang_tag_combo = QComboBox()
        self.lang_tag_combo.setEditable(True)
        self.lang_tag_combo.setFixedWidth(68)
        self.lang_tag_combo.setToolTip("Sprachkürzel für [Text]{lang=...} (z. B. de, en, la, grc)")
        for code in ("la", "en", "fr", "de", "grc"):
            self.lang_tag_combo.addItem(code)
        self.btn_lang_tag = self._make_btn("Sprach-Tag {lang}", "Markierten Text mit [Text]{lang=...} versehen")
        lang_row.addWidget(self.lang_tag_combo)
        lang_row.addWidget(self.btn_lang_tag, stretch=1)
        layout.addLayout(lang_row)

        self.btn_glyphs = self._make_btn("ø Glyphen & Sonderzeichen (Strg+G)")
        layout.addWidget(self.btn_glyphs)

        layout.addWidget(self._divider())

        # --- Suche & Nachschlagen ---
        layout.addWidget(self._section_label("Suche & Nachschlagen"))
        grid_lookup = QGridLayout()
        grid_lookup.setSpacing(5)
        self.btn_find = self._make_btn("Suchen", "Strg+F")
        self.btn_find_proj = self._make_btn("Projektsuche", "Strg+Umschalt+H")
        self.btn_web_duden = self._make_btn("Duden", "Wort im Duden nachschlagen")
        self.btn_web_wikt = self._make_btn("Wiktionary", "Wort in Wiktionary nachschlagen")

        grid_lookup.addWidget(self.btn_find, 0, 0)
        grid_lookup.addWidget(self.btn_find_proj, 0, 1)
        grid_lookup.addWidget(self.btn_web_duden, 1, 0)
        grid_lookup.addWidget(self.btn_web_wikt, 1, 1)
        layout.addLayout(grid_lookup)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

        self._context_buttons = {
            "strong": self.btn_bold,
            "emphasis": self.btn_italic,
            "superscript": self.btn_sup,
            "subscript": self.btn_sub,
            "verbatim": self.btn_inline_code,
            "heading_1": self.btn_h1,
            "heading_2": self.btn_h2,
            "heading_3": self.btn_h3,
            "blockquote": self.btn_quote,
            "div": self.btn_div,
        }

    def update_active_context(self, spans: list) -> None:
        """Spiegelt die am Cursor aktiven Djot-Spans live auf die Format-Buttons wider."""
        if self._updating_context:
            return
        self._updating_context = True
        try:
            active_kinds = {getattr(s, "kind", "") for s in (spans or [])}
            for kind, btn in self._context_buttons.items():
                want = kind in active_kinds
                if btn.isChecked() != want:
                    prev = btn.blockSignals(True)
                    try:
                        btn.setChecked(want)
                    finally:
                        btn.blockSignals(prev)
        finally:
            self._updating_context = False

    def set_language_tags(self, tags: list[str]):
        current = self.lang_tag_combo.currentText().strip() or "la"
        self.lang_tag_combo.clear()
        for code in sorted(set(["de", "en", "fr", "la", "grc"] + list(tags))):
            self.lang_tag_combo.addItem(code)
        self.lang_tag_combo.setCurrentText(current)

    def apply_theme(self, theme: Theme):
        self.setStyleSheet(f"""
            ToolsPanel, QScrollArea, QWidget {{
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
                border: 1px solid {theme.heading_fg};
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
        """)
