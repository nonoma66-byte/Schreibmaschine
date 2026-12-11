"""
PySide6-Tabelleneditor für SchreibmaschinePY.

Die reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Logik liegt
entkoppelt in core/tables.py und wird hier aus Kompatibilitätsgründen re-exportiert.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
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
    "parse_typst_table",
    "find_djot_table_at_cursor",
    "parse_html_table",
    "parse_delimited_table",
    "extract_docx_tables",
    "extract_odt_tables",
    "TableGridWidget",
    "TableEditorDialog",
]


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
    """Tabelleneditor für einfache Djot-Tabellen und erweiterte Typst-Tabellen (colspan/rowspan)."""

    def __init__(self, initial_data: DjotTableData | None = None, parent=None):
        super().__init__(parent)
        self._is_edit_mode = initial_data is not None
        self._data = initial_data or DjotTableData()
        self._alignments: list[str] = list(self._data.alignments)
        self._col_widths: list[str] = list(self._data.col_widths)
        self._spans: list[tuple[int, int, int, int]] = list(self._data.spans)
        self._style: TableStyleOptions = TableStyleOptions(
            border=self._data.style.border,
            zebra=self._data.style.zebra,
            header_bg=self._data.style.header_bg,
            zebra_bg=self._data.style.zebra_bg,
            density=self._data.style.density,
            stroke_width=self._data.style.stroke_width,
            caption_pos=self._data.style.caption_pos,
            full_width=self._data.style.full_width,
        )
        self._updating = False

        self.setWindowTitle("Tabelle bearbeiten" if self._is_edit_mode else "Tabelle einfügen")
        self.resize(840, 620)

        self._build_ui()
        self._load_data_into_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(9)

        # --- Obere Steuerleiste: Größe + Import ---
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

        btn_add_row = QPushButton("+ Zeile")
        btn_add_row.setToolTip("Neue Zeile anhängen (auch per Tab in letzter Zelle oder Strg+Enter)")
        btn_add_row.clicked.connect(self._append_row)
        btn_del_row = QPushButton("− Zeile")
        btn_del_row.setToolTip("Aktuelle Zeile entfernen")
        btn_del_row.clicked.connect(self._remove_current_row)

        btn_add_col = QPushButton("+ Spalte")
        btn_add_col.clicked.connect(self._append_col)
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
        top_row.addWidget(btn_add_row)
        top_row.addWidget(btn_del_row)
        top_row.addWidget(btn_add_col)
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
        self.table.itemChanged.connect(self._update_preview)
        self.table.currentCellChanged.connect(self._on_current_cell_changed)
        self.table.appendRowRequested.connect(self._append_row)
        root.addWidget(self.table, stretch=3)

        # --- Optionen: Kopfzeilen, Fußzeile, Format ---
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
        self.chk_force_typst = QCheckBox("Als Typst-Block ausgeben")
        self.chk_force_typst.setToolTip("Erzwingt Typst-Ausgabe (wird bei verbundenen Zellen / Mehrzeilenkopf automatisch aktiv)")
        self.chk_force_typst.toggled.connect(self._on_options_changed)
        opt_row.addWidget(self.chk_force_typst)

        opt_row.addStretch()
        self.lbl_mode = QLabel("Format: Djot")
        self.lbl_mode.setStyleSheet("color: #6B665C; font-size: 11px; font-weight: bold;")
        opt_row.addWidget(self.lbl_mode)
        root.addLayout(opt_row)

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
        hint = QLabel(r"Tipp: Markieren → Verbinden · \ = Zeilenumbruch in Zelle · Tab in letzter Zelle = neue Zeile")
        hint.setStyleSheet("color: #6B665C; font-size: 11px;")
        prev_header.addWidget(hint)
        root.addLayout(prev_header)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(125)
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
        self._style = TableStyleOptions(
            border=self._data.style.border,
            zebra=self._data.style.zebra,
            header_bg=self._data.style.header_bg,
            zebra_bg=self._data.style.zebra_bg,
            density=self._data.style.density,
            stroke_width=self._data.style.stroke_width,
            caption_pos=self._data.style.caption_pos,
            full_width=self._data.style.full_width,
        )

        self.spin_rows.setValue(row_count)
        self.spin_cols.setValue(col_count)
        self._sync_header_spin_limit(row_count)
        self.spin_header_rows.setValue(max(0, min(self.spin_header_rows.maximum(), self._data.header_rows)))
        self.chk_footer.setChecked(self._data.has_footer)
        self.chk_force_typst.setChecked(self._data.force_typst)
        self.caption_edit.setText(self._data.caption)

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

    def _append_row(self):
        self.spin_rows.setValue(self.spin_rows.value() + 1)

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
                # Span liegt genau in der gelöschten Zeile (rs == 1) -> vollständig entfernen
                if rs == 1:
                    continue
                # Mehrzeiliger Span schneidet die gelöschte Zeile -> um 1 kürzen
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

    def _append_col(self):
        self.spin_cols.setValue(self.spin_cols.value() + 1)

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
                # Span liegt genau in der gelöschten Spalte (cs == 1) -> vollständig entfernen
                if cs == 1:
                    continue
                # Mehrspaltiger Span schneidet die gelöschte Spalte -> um 1 kürzen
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
        # Inhalte nicht-leerer Zellen im Bereich zusammenführen, damit nichts verloren geht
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

        # Alle überlappenden alten Spans entfernen und neuen Span setzen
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

        # 1. HTML-Tabelle aus Word, LibreOffice Writer, Excel, Calc oder Browser bevorzugen
        if mime is not None and mime.hasHtml():
            parsed_html = parse_html_table(mime.html())
            if parsed_html is not None:
                if not parsed_html.caption and existing_caption:
                    parsed_html.caption = existing_caption
                self._data = parsed_html
                self._load_data_into_ui()
                return

        # 2. Fallback: Tab- oder Semikolon-getrennter Klartext (inkl. CSV-Quoting)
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
            style=TableStyleOptions(
                border=self._style.border,
                zebra=self._style.zebra,
                header_bg=self._style.header_bg,
                zebra_bg=self._style.zebra_bg,
                density=self._style.density,
                stroke_width=self._style.stroke_width,
                caption_pos=self._style.caption_pos,
                full_width=self._style.full_width,
            ),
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
