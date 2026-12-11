"""
PySide6-Tabelleneditor für SchreibmaschinePY.

Die reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Logik liegt
entkoppelt in core/tables.py und wird hier aus Kompatibilitätsgründen re-exportiert.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.tables import (
    ALIGN_CENTER,
    ALIGN_DEFAULT,
    ALIGN_LEFT,
    ALIGN_RIGHT,
    ALIGN_SYMBOLS,
    DjotTableData,
    TableStyleOptions,
    _cell_has_linebreak,
    convert_typst_tables_for_fallback,
    extract_docx_tables,
    extract_odt_tables,
    find_djot_table_at_cursor,
    is_valid_typst_width,
    needs_typst_table,
    normalize_spans,
    parse_delimited_table,
    parse_djot_table,
    parse_html_table,
    parse_typst_table,
    render_djot_table,
    render_html_table,
    render_typst_table,
    span_crosses_header_boundary,
)

__all__ = [
    "ALIGN_DEFAULT",
    "ALIGN_LEFT",
    "ALIGN_CENTER",
    "ALIGN_RIGHT",
    "ALIGN_SYMBOLS",
    "DjotTableData",
    "TableStyleOptions",
    "needs_typst_table",
    "parse_djot_table",
    "render_typst_table",
    "render_djot_table",
    "render_html_table",
    "convert_typst_tables_for_fallback",
    "parse_typst_table",
    "find_djot_table_at_cursor",
    "parse_html_table",
    "parse_delimited_table",
    "extract_docx_tables",
    "extract_odt_tables",
    "TableGridWidget",
    "TableEditorDialog",
]

_BORDER_UI_OPTIONS: list[tuple[str, str]] = [
    ("Dokument-Standard", ""),
    ("Buchdruck (Booktabs)", "booktabs"),
    ("Horizontal", "horizontal"),
    ("Gitter (Grid)", "grid"),
    ("Ohne Linien", "none"),
]

_ZEBRA_UI_OPTIONS: list[tuple[str, str]] = [
    ("Dokument-Standard", ""),
    ("Ohne", "none"),
    ("Zeilen", "rows"),
    ("Spalten", "cols"),
]

_DENSITY_UI_OPTIONS: list[tuple[str, str]] = [
    ("Dokument-Standard", ""),
    ("Kompakt", "compact"),
    ("Normal", "normal"),
    ("Luftig", "airy"),
]

_CAPTION_POS_UI_OPTIONS: list[tuple[str, str]] = [
    ("Dokument-Standard", ""),
    ("Oben", "top"),
    ("Unten", "bottom"),
]

_FULL_WIDTH_UI_OPTIONS: list[tuple[str, bool | None]] = [
    ("Dokument-Standard", None),
    ("Volle Textbreite", True),
    ("Inhaltsbreite (kompakt)", False),
]

_STROKE_WIDTH_PRESETS = ["Standard", "0.3pt", "0.4pt", "0.5pt", "0.6pt", "0.8pt", "1.0pt", "1.2pt"]
_HEADER_BG_PRESETS = ["Standard", "Keine", "#EAE6DC", "#E8EEF5", "#EEF2EA", "#F2ECE6", "#E5E5E5"]
_ZEBRA_BG_PRESETS = ["Standard", "Keine", "#F5F3EE", "#F4F7FA", "#F5F7F2", "#F7F4F0"]


# ----------------------------------------------------------------------
# Tabellen-Widget mit Tab-Zeilenanhang & Strg+Enter
# ----------------------------------------------------------------------
class TableGridWidget(QTableWidget):
    """QTableWidget, das bei Tab in der letzten Zelle automatisch eine Zeile anhängt."""

    appendRowRequested = Signal()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mods = event.modifiers()

        if (mods & Qt.KeyboardModifier.ControlModifier) and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.appendRowRequested.emit()
            return

        if key == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ShiftModifier):
            cur_r = self.currentRow()
            cur_c = self.currentColumn()
            if cur_r >= 0 and cur_c >= 0:
                end_r = cur_r + max(1, self.rowSpan(cur_r, cur_c)) - 1
                end_c = cur_c + max(1, self.columnSpan(cur_r, cur_c)) - 1
                if end_r >= self.rowCount() - 1 and end_c >= self.columnCount() - 1:
                    self.appendRowRequested.emit()
                    self.setCurrentCell(self.rowCount() - 1, 0)
                    return

        super().keyPressEvent(event)


# ----------------------------------------------------------------------
# Hauptdialog: Tabelleneditor
# ----------------------------------------------------------------------
class TableEditorDialog(QDialog):
    """Tabelleneditor für einfache Djot-Tabellen und erweiterte Typst-Tabellen (colspan/rowspan & Stil)."""

    def __init__(self, initial_data: DjotTableData | None = None, parent=None):
        super().__init__(parent)
        self._is_edit_mode = initial_data is not None
        self._data = initial_data or DjotTableData()
        self._alignments: list[str] = list(self._data.alignments)
        self._col_widths: list[str] = list(self._data.col_widths)
        self._spans: list[tuple[int, int, int, int]] = list(self._data.spans)
        self._style: TableStyleOptions = self._clone_style(self._data.style)
        self._updating = False

        self.setWindowTitle("Tabelle bearbeiten" if self._is_edit_mode else "Tabelle einfügen")
        self.resize(880, 680)

        self._build_ui()
        self._load_data_into_ui()

    @staticmethod
    def _clone_style(src: TableStyleOptions) -> TableStyleOptions:
        return TableStyleOptions(
            border=src.border,
            zebra=src.zebra,
            header_bg=src.header_bg,
            zebra_bg=src.zebra_bg,
            density=src.density,
            stroke_width=src.stroke_width,
            caption_pos=src.caption_pos,
            full_width=src.full_width,
        )

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(8)

        # --- Obere Steuerleiste: Größe + Einfügen/Löschen + Import ---
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Zeilen:"))
        self.spin_rows = QSpinBox()
        self.spin_rows.setRange(1, 200)
        self.spin_rows.valueChanged.connect(self._on_dimensions_changed)
        top_row.addWidget(self.spin_rows)

        top_row.addWidget(QLabel("Spalten:"))
        self.spin_cols = QSpinBox()
        self.spin_cols.setRange(1, 30)
        self.spin_cols.valueChanged.connect(self._on_dimensions_changed)
        top_row.addWidget(self.spin_cols)

        # + Zeile mit Dropdown (darüber / darunter / am Ende)
        self.btn_add_row = QToolButton()
        self.btn_add_row.setText("+ Zeile")
        self.btn_add_row.setToolTip("Neue Zeile unterhalb einfügen (Pfeil für Darüber/Am Ende · Strg+Enter = anhängen)")
        self.btn_add_row.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_add_row.clicked.connect(self._insert_row_below)
        row_menu = QMenu(self.btn_add_row)
        row_menu.addAction("Zeile darüber einfügen", self._insert_row_above)
        row_menu.addAction("Zeile darunter einfügen", self._insert_row_below)
        row_menu.addAction("Zeile am Ende anhängen", self._append_row)
        self.btn_add_row.setMenu(row_menu)

        btn_del_row = QPushButton("− Zeile")
        btn_del_row.setToolTip("Aktuelle Zeile entfernen")
        btn_del_row.clicked.connect(self._remove_current_row)

        # + Spalte mit Dropdown (links / rechts / am Ende)
        self.btn_add_col = QToolButton()
        self.btn_add_col.setText("+ Spalte")
        self.btn_add_col.setToolTip("Neue Spalte rechts einfügen (Pfeil für Links/Am Ende)")
        self.btn_add_col.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_add_col.clicked.connect(self._insert_col_right)
        col_menu = QMenu(self.btn_add_col)
        col_menu.addAction("Spalte links einfügen", self._insert_col_left)
        col_menu.addAction("Spalte rechts einfügen", self._insert_col_right)
        col_menu.addAction("Spalte am Ende anhängen", self._append_col)
        self.btn_add_col.setMenu(col_menu)

        btn_del_col = QPushButton("− Spalte")
        btn_del_col.setToolTip("Aktuelle Spalte entfernen")
        btn_del_col.clicked.connect(self._remove_current_col)

        btn_paste = QPushButton("Zwischenablage")
        btn_paste.setToolTip("Tabellen aus Word, Writer, Excel, Calc oder HTML (inkl. verbundener Zellen) einfügen")
        btn_paste.clicked.connect(self._paste_from_clipboard)

        btn_office = QPushButton("Aus .docx/.odt…")
        btn_office.setToolTip("Tabelle direkt aus einer Word- (.docx) oder LibreOffice-Datei (.odt) importieren")
        btn_office.clicked.connect(self._import_from_office_file)

        top_row.addSpacing(6)
        top_row.addWidget(self.btn_add_row)
        top_row.addWidget(btn_del_row)
        top_row.addWidget(self.btn_add_col)
        top_row.addWidget(btn_del_col)
        top_row.addStretch()
        top_row.addWidget(btn_paste)
        top_row.addWidget(btn_office)
        root.addLayout(top_row)

        # --- Spaltenausrichtung, Spaltenbreite & Zellen verbinden ---
        align_row = QHBoxLayout()
        self.lbl_align_col = QLabel("Spalte 1:")
        align_row.addWidget(self.lbl_align_col)

        self.btn_align_default = QPushButton("Std")
        self.btn_align_default.setToolTip("Standard-Ausrichtung")
        self.btn_align_left = QPushButton("←")
        self.btn_align_left.setToolTip("Linksbündig")
        self.btn_align_center = QPushButton("↔")
        self.btn_align_center.setToolTip("Zentriert")
        self.btn_align_right = QPushButton("→")
        self.btn_align_right.setToolTip("Rechtsbündig")

        for btn, mode in (
            (self.btn_align_default, ALIGN_DEFAULT),
            (self.btn_align_left, ALIGN_LEFT),
            (self.btn_align_center, ALIGN_CENTER),
            (self.btn_align_right, ALIGN_RIGHT),
        ):
            btn.setCheckable(True)
            btn.setMaximumWidth(44)
            btn.clicked.connect(lambda _chk, m=mode: self._set_current_col_alignment(m))
            align_row.addWidget(btn)

        align_row.addSpacing(8)
        align_row.addWidget(QLabel("Breite:"))
        self.width_edit = QLineEdit()
        self.width_edit.setPlaceholderText("auto / 2.2cm")
        self.width_edit.setToolTip("Optionale Typst-Spaltenbreite (z. B. auto, 2.2cm, 30mm, 25% oder leer für flexibel)")
        self.width_edit.setMaximumWidth(95)
        self.width_edit.textEdited.connect(self._on_width_edited)
        align_row.addWidget(self.width_edit)

        align_row.addSpacing(12)
        self.btn_merge = QPushButton("Zellen verbinden")
        self.btn_merge.setToolTip("Markierte Zellen zu einer gemeinsamen Zelle (colspan/rowspan) verbinden")
        self.btn_merge.clicked.connect(self._merge_selected_cells)
        align_row.addWidget(self.btn_merge)

        self.btn_unmerge = QPushButton("Verbindung lösen")
        self.btn_unmerge.setToolTip("Zellverbindung an der aktuellen Auswahl wieder auflösen")
        self.btn_unmerge.clicked.connect(self._unmerge_selected_cells)
        align_row.addWidget(self.btn_unmerge)

        align_row.addStretch()
        root.addLayout(align_row)

        # --- Tabellen-Raster ---
        self.table = TableGridWidget()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setAlternatingRowColors(True)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_table_context_menu)
        self.table.itemChanged.connect(self._update_preview)
        self.table.currentCellChanged.connect(self._on_current_cell_changed)
        self.table.appendRowRequested.connect(self._append_row)
        root.addWidget(self.table, stretch=3)

        # --- Optionen: Kopfzeilen, Fußzeile, Format, Stil-Aufklapper ---
        opt_row = QHBoxLayout()
        opt_row.addWidget(QLabel("Kopfzeilen:"))
        self.spin_header_rows = QSpinBox()
        self.spin_header_rows.setRange(0, 4)
        self.spin_header_rows.setToolTip("Anzahl der Kopfzeilen (≥ 2 erzeugt automatisch einen wiederholbaren Typst-Kopf)")
        self.spin_header_rows.valueChanged.connect(self._on_header_rows_changed)
        opt_row.addWidget(self.spin_header_rows)

        opt_row.addSpacing(10)
        self.chk_footer = QCheckBox("Fuß-/Summenzeile (letzte Zeile fett)")
        self.chk_footer.toggled.connect(self._on_options_changed)
        opt_row.addWidget(self.chk_footer)

        opt_row.addSpacing(10)
        self.chk_force_typst = QCheckBox("Als Typst-Block")
        self.chk_force_typst.setToolTip("Erzwingt Typst-Ausgabe (bei verbundenen Zellen / Mehrzeilenkopf / eigenem Stil automatisch aktiv)")
        self.chk_force_typst.toggled.connect(self._on_options_changed)
        opt_row.addWidget(self.chk_force_typst)

        opt_row.addSpacing(10)
        self.btn_toggle_style = QPushButton("▸ Tabellenstil…")
        self.btn_toggle_style.setCheckable(True)
        self.btn_toggle_style.setToolTip("Rahmenart, Strichstärke, Zebra, Dichte und Farben speziell für diese Tabelle anpassen")
        self.btn_toggle_style.toggled.connect(self._on_toggle_style_panel)
        opt_row.addWidget(self.btn_toggle_style)

        opt_row.addStretch()
        self.lbl_mode = QLabel("Format: Djot")
        self.lbl_mode.setStyleSheet("color: #6B665C; font-size: 11px; font-weight: bold;")
        opt_row.addWidget(self.lbl_mode)
        root.addLayout(opt_row)

        # --- Aufklappbarer Pro-Tabelle-Stilbereich ---
        self.style_panel = self._build_style_panel()
        self.style_panel.setVisible(False)
        root.addWidget(self.style_panel)

        # --- Beschriftung ---
        cap_row = QHBoxLayout()
        cap_row.addWidget(QLabel("Beschriftung:"))
        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("Optionale Tabellenbeschriftung (z. B. Entwicklung der Betriebsarten)")
        self.caption_edit.textChanged.connect(self._update_preview)
        cap_row.addWidget(self.caption_edit, stretch=1)
        root.addLayout(cap_row)

        # --- Live-Vorschau ---
        prev_header = QHBoxLayout()
        lbl_prev = QLabel("Vorschau:")
        lbl_prev.setStyleSheet("font-weight: bold; color: #5C5850;")
        prev_header.addWidget(lbl_prev)
        prev_header.addStretch()
        hint = QLabel(r"Tipp: Rechtsklick für Zeilen/Spalten · \ = Umbruch in Zelle · Tab am Ende = neue Zeile")
        hint.setStyleSheet("color: #6B665C; font-size: 11px;")
        prev_header.addWidget(hint)
        root.addLayout(prev_header)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(118)
        mono = QFont("Consolas", 9)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.preview.setFont(mono)
        root.addWidget(self.preview, stretch=1)

        # --- Buttons unten ---
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Änderungen übernehmen" if self._is_edit_mode else "Tabelle einfügen")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        root.addLayout(btn_row)

    def _build_style_panel(self) -> QFrame:
        panel = QFrame()
        panel.setFrameShape(QFrame.Shape.StyledPanel)
        panel.setObjectName("tableStylePanel")
        grid = QGridLayout(panel)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)

        # Zeile 0: Rahmenart | Strichstärke | Zebra | Dichte
        grid.addWidget(QLabel("Rahmen:"), 0, 0)
        self.combo_border = QComboBox()
        for label, val in _BORDER_UI_OPTIONS:
            self.combo_border.addItem(label, userData=val)
        self.combo_border.currentIndexChanged.connect(self._on_style_ui_changed)
        grid.addWidget(self.combo_border, 0, 1)

        grid.addWidget(QLabel("Strichstärke:"), 0, 2)
        self.combo_stroke_w = QComboBox()
        self.combo_stroke_w.setEditable(True)
        self.combo_stroke_w.addItems(_STROKE_WIDTH_PRESETS)
        self.combo_stroke_w.setToolTip("Linienstärke für diese Tabelle (z. B. 0.4pt, 0.6pt, 1.0pt oder Standard)")
        self.combo_stroke_w.currentTextChanged.connect(self._on_style_ui_changed)
        grid.addWidget(self.combo_stroke_w, 0, 3)

        grid.addWidget(QLabel("Zebra:"), 0, 4)
        self.combo_zebra = QComboBox()
        for label, val in _ZEBRA_UI_OPTIONS:
            self.combo_zebra.addItem(label, userData=val)
        self.combo_zebra.currentIndexChanged.connect(self._on_style_ui_changed)
        grid.addWidget(self.combo_zebra, 0, 5)

        grid.addWidget(QLabel("Dichte:"), 0, 6)
        self.combo_density = QComboBox()
        for label, val in _DENSITY_UI_OPTIONS:
            self.combo_density.addItem(label, userData=val)
        self.combo_density.currentIndexChanged.connect(self._on_style_ui_changed)
        grid.addWidget(self.combo_density, 0, 7)

        # Zeile 1: Kopf-Farbe | Zebra-Farbe | Beschriftung | Breite + Zurücksetzen
        grid.addWidget(QLabel("Kopf-Farbe:"), 1, 0)
        hdr_color_box = QHBoxLayout()
        hdr_color_box.setSpacing(4)
        self.combo_header_bg = QComboBox()
        self.combo_header_bg.setEditable(True)
        self.combo_header_bg.addItems(_HEADER_BG_PRESETS)
        self.combo_header_bg.currentTextChanged.connect(self._on_style_ui_changed)
        btn_pick_hdr = QPushButton("…")
        btn_pick_hdr.setMaximumWidth(28)
        btn_pick_hdr.setToolTip("Kopf-Hintergrundfarbe wählen")
        btn_pick_hdr.clicked.connect(lambda: self._pick_color_into(self.combo_header_bg))
        hdr_color_box.addWidget(self.combo_header_bg, 1)
        hdr_color_box.addWidget(btn_pick_hdr)
        grid.addLayout(hdr_color_box, 1, 1)

        grid.addWidget(QLabel("Zebra-Farbe:"), 1, 2)
        zbr_color_box = QHBoxLayout()
        zbr_color_box.setSpacing(4)
        self.combo_zebra_bg = QComboBox()
        self.combo_zebra_bg.setEditable(True)
        self.combo_zebra_bg.addItems(_ZEBRA_BG_PRESETS)
        self.combo_zebra_bg.currentTextChanged.connect(self._on_style_ui_changed)
        btn_pick_zbr = QPushButton("…")
        btn_pick_zbr.setMaximumWidth(28)
        btn_pick_zbr.setToolTip("Zebra-Hintergrundfarbe wählen")
        btn_pick_zbr.clicked.connect(lambda: self._pick_color_into(self.combo_zebra_bg))
        zbr_color_box.addWidget(self.combo_zebra_bg, 1)
        zbr_color_box.addWidget(btn_pick_zbr)
        grid.addLayout(zbr_color_box, 1, 3)

        grid.addWidget(QLabel("Beschriftung:"), 1, 4)
        self.combo_caption_pos = QComboBox()
        for label, val in _CAPTION_POS_UI_OPTIONS:
            self.combo_caption_pos.addItem(label, userData=val)
        self.combo_caption_pos.currentIndexChanged.connect(self._on_style_ui_changed)
        grid.addWidget(self.combo_caption_pos, 1, 5)

        grid.addWidget(QLabel("Breite:"), 1, 6)
        width_reset_box = QHBoxLayout()
        width_reset_box.setSpacing(6)
        self.combo_full_width = QComboBox()
        for label, val in _FULL_WIDTH_UI_OPTIONS:
            self.combo_full_width.addItem(label, userData=val)
        self.combo_full_width.currentIndexChanged.connect(self._on_style_ui_changed)
        btn_reset_style = QPushButton("↺")
        btn_reset_style.setMaximumWidth(30)
        btn_reset_style.setToolTip("Alle Stil-Überschreibungen auf Dokument-Standard zurücksetzen")
        btn_reset_style.clicked.connect(self._reset_table_style)
        width_reset_box.addWidget(self.combo_full_width, 1)
        width_reset_box.addWidget(btn_reset_style)
        grid.addLayout(width_reset_box, 1, 7)

        return panel

    # ------------------------------------------------------------------
    # Stil-UI synchronisieren
    # ------------------------------------------------------------------
    def _on_toggle_style_panel(self, checked: bool):
        self.style_panel.setVisible(checked)
        self._update_style_toggle_label()

    def _update_style_toggle_label(self):
        arrow = "▾" if self.btn_toggle_style.isChecked() else "▸"
        suffix = " (angepasst)" if self._style.has_overrides() else ""
        self.btn_toggle_style.setText(f"{arrow} Tabellenstil{suffix}")

    def _pick_color_into(self, combo: QComboBox):
        cur_txt = combo.currentText().strip()
        init_color = QColor(cur_txt) if cur_txt.startswith("#") else QColor("#EAE6DC")
        picked = QColorDialog.getColor(init_color, self, "Tabellenfarbe wählen")
        if picked.isValid():
            combo.setCurrentText(picked.name().upper())

    @staticmethod
    def _color_combo_to_model(raw: str) -> str:
        t = raw.strip()
        low = t.lower()
        if not t or low == "standard":
            return ""
        if low in ("keine", "none"):
            return "none"
        return t

    @staticmethod
    def _model_to_color_combo(val: str) -> str:
        if not val:
            return "Standard"
        if val.lower() == "none":
            return "Keine"
        return val

    def _load_style_into_ui(self):
        b_idx = self.combo_border.findData(self._style.border)
        self.combo_border.setCurrentIndex(b_idx if b_idx >= 0 else 0)

        z_idx = self.combo_zebra.findData(self._style.zebra)
        self.combo_zebra.setCurrentIndex(z_idx if z_idx >= 0 else 0)

        d_idx = self.combo_density.findData(self._style.density)
        self.combo_density.setCurrentIndex(d_idx if d_idx >= 0 else 0)

        c_idx = self.combo_caption_pos.findData(self._style.caption_pos)
        self.combo_caption_pos.setCurrentIndex(c_idx if c_idx >= 0 else 0)

        fw_idx = 0
        for i, (_lbl, val) in enumerate(_FULL_WIDTH_UI_OPTIONS):
            if val is self._style.full_width:
                fw_idx = i
                break
        self.combo_full_width.setCurrentIndex(fw_idx)

        self.combo_stroke_w.setCurrentText(self._style.stroke_width or "Standard")
        self.combo_header_bg.setCurrentText(self._model_to_color_combo(self._style.header_bg))
        self.combo_zebra_bg.setCurrentText(self._model_to_color_combo(self._style.zebra_bg))

        # Stil-Leiste automatisch ausklappen, wenn die geladene Tabelle bereits Stil-Überschreibungen hat
        if self._style.has_overrides():
            self.btn_toggle_style.setChecked(True)
            self.style_panel.setVisible(True)
        self._update_style_toggle_label()

    def _on_style_ui_changed(self):
        if self._updating:
            return
        sw_raw = self.combo_stroke_w.currentText().strip()
        sw_val = "" if not sw_raw or sw_raw.lower() == "standard" else sw_raw
        fw_idx = self.combo_full_width.currentIndex()
        fw_val = _FULL_WIDTH_UI_OPTIONS[fw_idx][1] if 0 <= fw_idx < len(_FULL_WIDTH_UI_OPTIONS) else None

        self._style = TableStyleOptions(
            border=str(self.combo_border.currentData() or ""),
            zebra=str(self.combo_zebra.currentData() or ""),
            header_bg=self._color_combo_to_model(self.combo_header_bg.currentText()),
            zebra_bg=self._color_combo_to_model(self.combo_zebra_bg.currentText()),
            density=str(self.combo_density.currentData() or ""),
            stroke_width=sw_val,
            caption_pos=str(self.combo_caption_pos.currentData() or ""),
            full_width=fw_val,
        )
        self._update_style_toggle_label()
        self._update_preview()

    def _reset_table_style(self):
        self._updating = True
        self._style = TableStyleOptions()
        self._load_style_into_ui()
        self._updating = False
        self._update_style_toggle_label()
        self._update_preview()

    # ------------------------------------------------------------------
    # Daten laden & synchronisieren
    # ------------------------------------------------------------------
    def _sync_header_spin_limit(self, row_count: int):
        max_hdr = min(4, max(0, row_count))
        self.spin_header_rows.setMaximum(max_hdr)
        if self.spin_header_rows.value() > max_hdr:
            self.spin_header_rows.setValue(max_hdr)

    def _load_data_into_ui(self):
        self._updating = True
        rows = self._data.rows or [["", ""]]
        row_count = len(rows)
        col_count = max(len(r) for r in rows)

        self._alignments = list(self._data.alignments[:col_count])
        while len(self._alignments) < col_count:
            self._alignments.append(ALIGN_DEFAULT)

        self._col_widths = list(self._data.col_widths[:col_count])
        while len(self._col_widths) < col_count:
            self._col_widths.append("")

        self._spans = normalize_spans(self._data.spans, row_count, col_count)
        self._style = self._clone_style(self._data.style)

        self.spin_rows.setValue(row_count)
        self.spin_cols.setValue(col_count)
        self._sync_header_spin_limit(row_count)
        self.spin_header_rows.setValue(max(0, min(self.spin_header_rows.maximum(), self._data.header_rows)))
        self.chk_footer.setChecked(self._data.has_footer)
        self.chk_force_typst.setChecked(self._data.force_typst)
        self.caption_edit.setText(self._data.caption)
        self._load_style_into_ui()

        self.table.clearSpans()
        self.table.setRowCount(row_count)
        self.table.setColumnCount(col_count)
        for r in range(row_count):
            for c in range(col_count):
                val = rows[r][c] if c < len(rows[r]) else ""
                self.table.setItem(r, c, QTableWidgetItem(val))

        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self.table.setCurrentCell(0, 0)
        self._sync_col_controls(0)
        self._update_preview()

    def _apply_spans_to_widget(self):
        self.table.clearSpans()
        self._spans = normalize_spans(self._spans, self.table.rowCount(), self.table.columnCount())
        for r, c, rs, cs in self._spans:
            self.table.setSpan(r, c, rs, cs)

    def _on_dimensions_changed(self):
        if self._updating:
            return
        new_rows = self.spin_rows.value()
        new_cols = self.spin_cols.value()

        self._updating = True
        self.table.setRowCount(new_rows)
        self.table.setColumnCount(new_cols)
        self._sync_header_spin_limit(new_rows)
        while len(self._alignments) < new_cols:
            self._alignments.append(ALIGN_DEFAULT)
        self._alignments = self._alignments[:new_cols]

        while len(self._col_widths) < new_cols:
            self._col_widths.append("")
        self._col_widths = self._col_widths[:new_cols]

        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._sync_col_controls(max(0, self.table.currentColumn()))
        self._update_preview()

    # ------------------------------------------------------------------
    # Zeilen & Spalten gezielt einfügen / entfernen (span-sicher)
    # ------------------------------------------------------------------
    def _insert_row_at(self, idx: int):
        row_count = self.table.rowCount()
        if row_count >= self.spin_rows.maximum():
            return
        idx = max(0, min(row_count, idx))

        self._updating = True
        new_spans: list[tuple[int, int, int, int]] = []
        for r, c, rs, cs in self._spans:
            if r >= idx:
                new_spans.append((r + 1, c, rs, cs))
            elif r < idx < r + rs:
                new_spans.append((r, c, rs + 1, cs))
            else:
                new_spans.append((r, c, rs, cs))

        self.table.clearSpans()
        self.table.insertRow(idx)
        for c in range(self.table.columnCount()):
            self.table.setItem(idx, c, QTableWidgetItem(""))

        self._spans = new_spans
        self.spin_rows.setValue(self.table.rowCount())
        self._sync_header_spin_limit(self.table.rowCount())
        # Wenn innerhalb des Kopfbereichs eingefügt wurde, Kopfzeilen-Zähler mitwachsen lassen
        cur_hdr = self.spin_header_rows.value()
        if idx < cur_hdr and cur_hdr < self.spin_header_rows.maximum():
            self.spin_header_rows.setValue(cur_hdr + 1)

        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self.table.setCurrentCell(idx, max(0, self.table.currentColumn()))
        self._update_preview()

    def _insert_row_above(self):
        cur = self.table.currentRow()
        self._insert_row_at(cur if cur >= 0 else 0)

    def _insert_row_below(self):
        cur = self.table.currentRow()
        if cur < 0:
            self._append_row()
            return
        span_r = max(1, self.table.rowSpan(cur, max(0, self.table.currentColumn())))
        self._insert_row_at(cur + span_r)

    def _append_row(self):
        self._insert_row_at(self.table.rowCount())

    def _insert_col_at(self, idx: int):
        col_count = self.table.columnCount()
        if col_count >= self.spin_cols.maximum():
            return
        idx = max(0, min(col_count, idx))

        self._updating = True
        new_spans: list[tuple[int, int, int, int]] = []
        for r, c, rs, cs in self._spans:
            if c >= idx:
                new_spans.append((r, c + 1, rs, cs))
            elif c < idx < c + cs:
                new_spans.append((r, c, rs, cs + 1))
            else:
                new_spans.append((r, c, rs, cs))

        self.table.clearSpans()
        self.table.insertColumn(idx)
        for r in range(self.table.rowCount()):
            self.table.setItem(r, idx, QTableWidgetItem(""))

        self._alignments.insert(idx, ALIGN_DEFAULT)
        self._col_widths.insert(idx, "")
        self._spans = new_spans
        self.spin_cols.setValue(self.table.columnCount())
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self.table.setCurrentCell(max(0, self.table.currentRow()), idx)
        self._sync_col_controls(idx)
        self._update_preview()

    def _insert_col_left(self):
        cur = self.table.currentColumn()
        self._insert_col_at(cur if cur >= 0 else 0)

    def _insert_col_right(self):
        cur = self.table.currentColumn()
        if cur < 0:
            self._append_col()
            return
        span_c = max(1, self.table.columnSpan(max(0, self.table.currentRow()), cur))
        self._insert_col_at(cur + span_c)

    def _append_col(self):
        self._insert_col_at(self.table.columnCount())

    def _show_table_context_menu(self, pos: QPoint):
        item = self.table.itemAt(pos)
        if item is not None:
            r, c = item.row(), item.column()
            if not self.table.selectedRanges():
                self.table.setCurrentCell(r, c)

        menu = QMenu(self.table)
        menu.addAction("Zeile darüber einfügen", self._insert_row_above)
        menu.addAction("Zeile darunter einfügen", self._insert_row_below)
        act_del_row = QAction("Zeile entfernen", menu)
        act_del_row.setEnabled(self.table.rowCount() > 1)
        act_del_row.triggered.connect(self._remove_current_row)
        menu.addAction(act_del_row)
        menu.addSeparator()
        menu.addAction("Spalte links einfügen", self._insert_col_left)
        menu.addAction("Spalte rechts einfügen", self._insert_col_right)
        act_del_col = QAction("Spalte entfernen", menu)
        act_del_col.setEnabled(self.table.columnCount() > 1)
        act_del_col.triggered.connect(self._remove_current_col)
        menu.addAction(act_del_col)
        menu.addSeparator()
        menu.addAction("Zellen verbinden", self._merge_selected_cells)
        menu.addAction("Verbindung lösen", self._unmerge_selected_cells)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _remove_current_row(self):
        if self.table.rowCount() <= 1:
            return
        row = self.table.currentRow()
        if row < 0:
            row = self.table.rowCount() - 1

        self._updating = True
        new_spans: list[tuple[int, int, int, int]] = []
        for r, c, rs, cs in self._spans:
            if r + rs <= row:
                new_spans.append((r, c, rs, cs))
            elif r > row:
                new_spans.append((r - 1, c, rs, cs))
            else:
                if rs == 1:
                    continue
                if r == row:
                    src = self.table.item(r, c)
                    if src and src.text():
                        self.table.setItem(r + 1, c, QTableWidgetItem(src.text()))
                new_rs = rs - 1
                if new_rs > 1 or cs > 1:
                    new_spans.append((r, c, new_rs, cs))

        self.table.clearSpans()
        self.table.removeRow(row)
        self._spans = new_spans
        self.spin_rows.setValue(self.table.rowCount())
        self._sync_header_spin_limit(self.table.rowCount())
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._update_preview()

    def _remove_current_col(self):
        if self.table.columnCount() <= 1:
            return
        col = self.table.currentColumn()
        if col < 0:
            col = self.table.columnCount() - 1

        self._updating = True
        new_spans: list[tuple[int, int, int, int]] = []
        for r, c, rs, cs in self._spans:
            if c + cs <= col:
                new_spans.append((r, c, rs, cs))
            elif c > col:
                new_spans.append((r, c - 1, rs, cs))
            else:
                if cs == 1:
                    continue
                if c == col:
                    src = self.table.item(r, c)
                    if src and src.text():
                        self.table.setItem(r, c + 1, QTableWidgetItem(src.text()))
                new_cs = cs - 1
                if rs > 1 or new_cs > 1:
                    new_spans.append((r, c, rs, new_cs))

        self.table.clearSpans()
        self.table.removeColumn(col)
        if 0 <= col < len(self._alignments):
            self._alignments.pop(col)
        if 0 <= col < len(self._col_widths):
            self._col_widths.pop(col)
        self._spans = new_spans
        self.spin_cols.setValue(self.table.columnCount())
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._sync_col_controls(max(0, self.table.currentColumn()))
        self._update_preview()

    # ------------------------------------------------------------------
    # Zellen verbinden & Verbindung lösen
    # ------------------------------------------------------------------
    def _merge_selected_cells(self):
        ranges = self.table.selectedRanges()
        if not ranges:
            QMessageBox.information(self, "Zellen verbinden", "Bitte markiere mindestens zwei Zellen im Raster.")
            return

        top = min(rg.topRow() for rg in ranges)
        bottom = max(rg.bottomRow() for rg in ranges)
        left = min(rg.leftColumn() for rg in ranges)
        right = max(rg.rightColumn() for rg in ranges)

        # Bestehende Spans einbeziehen, falls die Markierung sie berührt
        changed = True
        while changed:
            changed = False
            for r, c, rs, cs in self._spans:
                r2, c2 = r + rs - 1, c + cs - 1
                if not (r2 < top or r > bottom or c2 < left or c > right):
                    if r < top:
                        top = r
                        changed = True
                    if r2 > bottom:
                        bottom = r2
                        changed = True
                    if c < left:
                        left = c
                        changed = True
                    if c2 > right:
                        right = c2
                        changed = True

        rs = bottom - top + 1
        cs = right - left + 1
        if rs == 1 and cs == 1:
            QMessageBox.information(
                self, "Zellen verbinden", "Bitte markiere mindestens zwei benachbarte Zellen (Maus oder Umschalt+Pfeiltasten)."
            )
            return

        # Typst-Schutz: Kopfzeilen und Datenzeilen dürfen nicht gemeinsam verbunden werden
        hdr = self.spin_header_rows.value()
        if hdr > 0 and top < hdr <= bottom:
            if bottom + 1 <= self.spin_header_rows.maximum():
                self._updating = True
                self.spin_header_rows.setValue(bottom + 1)
                self._updating = False
            else:
                QMessageBox.warning(
                    self,
                    "Kopfzeilen-Grenze",
                    "Eine verbundene Zelle darf in Typst nicht gleichzeitig im Tabellenkopf "
                    "und in den Datenzeilen liegen.\n\n"
                    "Bitte passe zuerst die Anzahl der Kopfzeilen an (z. B. auf 0).",
                )
                return

        self._updating = True
        parts: list[str] = []
        for rr in range(top, bottom + 1):
            for cc in range(left, right + 1):
                it = self.table.item(rr, cc)
                txt = it.text().strip() if it else ""
                if txt:
                    parts.append(txt)
                if (rr, cc) != (top, left) and it is not None:
                    it.setText("")

        merged_text = " ".join(parts)
        top_item = self.table.item(top, left)
        if top_item is None:
            top_item = QTableWidgetItem(merged_text)
            self.table.setItem(top, left, top_item)
        else:
            top_item.setText(merged_text)

        self._spans = [
            (r, c, r_s, c_s)
            for r, c, r_s, c_s in self._spans
            if (r + r_s - 1 < top or r > bottom or c + c_s - 1 < left or c > right)
        ]
        self._spans.append((top, left, rs, cs))
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._update_preview()

    def _unmerge_selected_cells(self):
        ranges = self.table.selectedRanges()
        if ranges:
            top = min(rg.topRow() for rg in ranges)
            bottom = max(rg.bottomRow() for rg in ranges)
            left = min(rg.leftColumn() for rg in ranges)
            right = max(rg.rightColumn() for rg in ranges)
        else:
            r, c = self.table.currentRow(), self.table.currentColumn()
            if r < 0 or c < 0:
                return
            top = bottom = r
            left = right = c

        before = len(self._spans)
        self._spans = [
            (r, c, rs, cs)
            for r, c, rs, cs in self._spans
            if (r + rs - 1 < top or r > bottom or c + cs - 1 < left or c > right)
        ]
        if len(self._spans) == before:
            return

        self._updating = True
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._update_preview()

    # ------------------------------------------------------------------
    # Zwischenablage & .docx / .odt Import
    # ------------------------------------------------------------------
    def _paste_from_clipboard(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        existing_caption = self.caption_edit.text().strip()

        if mime is not None and mime.hasHtml():
            parsed_html = parse_html_table(mime.html())
            if parsed_html is not None:
                if not parsed_html.caption and existing_caption:
                    parsed_html.caption = existing_caption
                self._data = parsed_html
                self._load_data_into_ui()
                return

        parsed_plain = parse_delimited_table(clipboard.text(), caption=existing_caption)
        if parsed_plain is None:
            QMessageBox.information(self, "Zwischenablage", "Die Zwischenablage enthält keine Tabellendaten.")
            return

        self._data = parsed_plain
        self._load_data_into_ui()

    def _import_from_office_file(self):
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            "Tabelle aus Word oder LibreOffice importieren",
            "",
            "Word / LibreOffice (*.docx *.odt);;Word-Dokument (*.docx);;LibreOffice Writer (*.odt)",
        )
        if not file_str:
            return

        path = Path(file_str)
        try:
            ext = path.suffix.lower()
            if ext == ".docx":
                tables = extract_docx_tables(path)
            elif ext == ".odt":
                tables = extract_odt_tables(path)
            else:
                tables = []
        except Exception as exc:
            QMessageBox.warning(self, "Importfehler", f"Die Datei konnte nicht gelesen werden:\n{exc}")
            return

        if not tables:
            QMessageBox.information(self, "Keine Tabelle gefunden", f"In „{path.name}“ wurden keine Tabellen gefunden.")
            return

        chosen = tables[0]
        if len(tables) > 1:
            labels: list[str] = []
            for idx, tbl in enumerate(tables, start=1):
                r_cnt = len(tbl.rows)
                c_cnt = len(tbl.rows[0]) if tbl.rows else 0
                sample = " | ".join(c for c in tbl.rows[0] if c.strip())[:55]
                span_hint = f", {len(tbl.spans)} verbunden" if tbl.spans else ""
                labels.append(f"Tabelle {idx} ({r_cnt}×{c_cnt}{span_hint}): {sample or '…'}")

            pick, ok = QInputDialog.getItem(
                self, "Tabelle auswählen", f"Welche Tabelle aus „{path.name}“ soll geladen werden?", labels, 0, False
            )
            if not ok:
                return
            chosen = tables[labels.index(pick)]

        self._data = chosen
        self._load_data_into_ui()

    # ------------------------------------------------------------------
    # Spaltenausrichtung, Breite & visuelle Hervorhebung
    # ------------------------------------------------------------------
    def _on_current_cell_changed(self, _row: int, col: int, _prev_r: int, _prev_c: int):
        if col >= 0:
            self._sync_col_controls(col)

    def _sync_col_controls(self, col: int):
        if col < 0 or col >= len(self._alignments):
            return
        self.lbl_align_col.setText(f"Spalte {col + 1}:")
        cur = self._alignments[col]
        self.btn_align_default.setChecked(cur == ALIGN_DEFAULT)
        self.btn_align_left.setChecked(cur == ALIGN_LEFT)
        self.btn_align_center.setChecked(cur == ALIGN_CENTER)
        self.btn_align_right.setChecked(cur == ALIGN_RIGHT)

        self.width_edit.blockSignals(True)
        self.width_edit.setText(self._col_widths[col] if col < len(self._col_widths) else "")
        self.width_edit.blockSignals(False)

    def _set_current_col_alignment(self, mode: str):
        col = max(0, self.table.currentColumn())
        if col < len(self._alignments):
            self._alignments[col] = mode
        self._sync_col_controls(col)
        self._refresh_headers_and_styles()
        self._update_preview()

    def _on_width_edited(self, text: str):
        col = max(0, self.table.currentColumn())
        if col < len(self._col_widths):
            self._col_widths[col] = text.strip()
        self._refresh_headers_and_styles()
        self._update_preview()

    def _on_header_rows_changed(self):
        if self._updating:
            return
        hdr = self.spin_header_rows.value()
        if span_crosses_header_boundary(self._spans, hdr):
            QMessageBox.information(
                self,
                "Kopfzeilen-Hinweis",
                "Mindestens eine verbundene Zelle überschreitet die neue Kopfzeilen-Grenze "
                "und wird beim Typst-Export an der Kopfgrenze abgeschnitten. "
                "Löse die Verbindung bei Bedarf vorher auf.",
            )
        self._refresh_headers_and_styles()
        self._update_preview()

    def _on_options_changed(self):
        if self._updating:
            return
        self._refresh_headers_and_styles()
        self._update_preview()

    def _refresh_headers_and_styles(self):
        self._updating = True
        cols = self.table.columnCount()
        rows = self.table.rowCount()
        header_rows = min(self.spin_header_rows.value(), rows)

        headers: list[str] = []
        for c in range(cols):
            w_txt = f" [{self._col_widths[c]}]" if c < len(self._col_widths) and self._col_widths[c] else ""
            headers.append(f"Spalte {c + 1}{ALIGN_SYMBOLS.get(self._alignments[c], '')}{w_txt}")
        self.table.setHorizontalHeaderLabels(headers)

        min_footer = header_rows + 1
        v_labels: list[str] = []
        for r in range(rows):
            if r < header_rows:
                v_labels.append("Kopf" if header_rows == 1 else f"Kopf {r + 1}")
            elif r == rows - 1 and self.chk_footer.isChecked() and rows >= min_footer:
                v_labels.append("Fuß")
            else:
                v_labels.append(str(r + 1))
        self.table.setVerticalHeaderLabels(v_labels)

        bold_font = QFont(self.table.font())
        bold_font.setBold(True)
        normal_font = QFont(self.table.font())
        normal_font.setBold(False)

        qt_align_map = {
            ALIGN_DEFAULT: Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            ALIGN_LEFT: Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            ALIGN_CENTER: Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            ALIGN_RIGHT: Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        }

        for r in range(rows):
            is_bold = (r < header_rows) or (r == rows - 1 and self.chk_footer.isChecked() and rows >= min_footer)
            for c in range(cols):
                item = self.table.item(r, c)
                if item is None:
                    item = QTableWidgetItem("")
                    self.table.setItem(r, c, item)
                item.setFont(bold_font if is_bold else normal_font)
                item.setTextAlignment(qt_align_map.get(self._alignments[c], qt_align_map[ALIGN_DEFAULT]))

        self._updating = False

    def collect_data(self) -> DjotTableData:
        rows: list[list[str]] = []
        for r in range(self.table.rowCount()):
            row_vals: list[str] = []
            for c in range(self.table.columnCount()):
                item = self.table.item(r, c)
                row_vals.append(item.text() if item else "")
            rows.append(row_vals)

        return DjotTableData(
            rows=rows,
            alignments=list(self._alignments),
            col_widths=list(self._col_widths),
            header_rows=self.spin_header_rows.value(),
            has_footer=self.chk_footer.isChecked(),
            caption=self.caption_edit.text().strip(),
            spans=normalize_spans(self._spans, self.table.rowCount(), self.table.columnCount()),
            force_typst=self.chk_force_typst.isChecked(),
            style=self._clone_style(self._style),
        )

    def get_djot(self) -> str:
        return render_djot_table(self.collect_data())

    def _update_preview(self):
        if self._updating:
            return
        data = self.collect_data()
        is_typst = needs_typst_table(data)

        # Ausrichtung bei Typst immer freischalten, bei reinem Djot nur mit Kopfzeile
        can_align = is_typst or data.header_rows > 0
        for btn in (self.btn_align_default, self.btn_align_left, self.btn_align_center, self.btn_align_right):
            btn.setEnabled(can_align)

        if is_typst:
            reasons: list[str] = []
            if data.spans:
                reasons.append("verbundene Zellen")
            if data.header_rows >= 2:
                reasons.append(f"{data.header_rows}-zeiliger Kopf")
            if any(is_valid_typst_width(w) for w in data.col_widths):
                reasons.append("Spaltenbreiten")
            if data.style.has_overrides():
                reasons.append("Stil")
            if not reasons and any(_cell_has_linebreak(c) for r in data.rows for c in r):
                reasons.append("Zell-Umbruch")
            detail = f" ({', '.join(reasons)})" if reasons else ""
            self.lbl_mode.setText(f"Format: Typst{detail}")
        else:
            self.lbl_mode.setText("Format: Djot")

        self.preview.setPlainText(render_djot_table(data))


if __name__ == "__main__":
    import sys

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    dlg = TableEditorDialog()
    if dlg.exec():
        print(dlg.get_djot())
