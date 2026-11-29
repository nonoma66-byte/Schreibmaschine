from __future__ import annotations

import re
from dataclasses import dataclass, field

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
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


ALIGN_DEFAULT = "default"
ALIGN_LEFT = "left"
ALIGN_CENTER = "center"
ALIGN_RIGHT = "right"

ALIGN_SYMBOLS = {
    ALIGN_DEFAULT: "",
    ALIGN_LEFT: " ←",
    ALIGN_CENTER: " ↔",
    ALIGN_RIGHT: " →",
}

_SEP_CELL_RE = re.compile(r"^:?-+:?$")


@dataclass
class DjotTableData:
    """Repräsentiert eine Djot-Tabelle samt Ausrichtung, Kopf-/Fußzeile und Beschriftung."""

    rows: list[list[str]] = field(default_factory=lambda: [["Spalte 1", "Spalte 2", "Spalte 3"], ["", "", ""], ["", "", ""]])
    alignments: list[str] = field(default_factory=lambda: [ALIGN_DEFAULT, ALIGN_DEFAULT, ALIGN_DEFAULT])
    has_header: bool = True
    has_footer: bool = False
    caption: str = ""


# ----------------------------------------------------------------------
# Djot-Tabellen-Parser & -Renderer
# ----------------------------------------------------------------------
def _split_djot_row(line: str) -> list[str]:
    """Zerlegt eine Djot-Tabellenzeile sauber an unescapten '|'-Zeichen."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]

    cells: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in s:
        if escaped:
            if ch == "|":
                buf.append("|")
            else:
                buf.append("\\" + ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if escaped:
        buf.append("\\")
    cells.append("".join(buf).strip())
    return cells


def _escape_cell(text: str) -> str:
    """Maskiert '|' und entfernt Zeilenumbrüche innerhalb einer Zelle."""
    clean = " ".join(text.splitlines()).strip()
    return clean.replace("|", r"\|")


def _is_separator_row(cells: list[str]) -> bool:
    return bool(cells) and all(bool(_SEP_CELL_RE.match(c.strip())) for c in cells)


def _parse_alignment(sep_cell: str) -> str:
    c = sep_cell.strip()
    left = c.startswith(":")
    right = c.endswith(":")
    if left and right:
        return ALIGN_CENTER
    if left:
        return ALIGN_LEFT
    if right:
        return ALIGN_RIGHT
    return ALIGN_DEFAULT


def _is_bold_cell(text: str) -> bool:
    t = text.strip()
    return len(t) >= 3 and t.startswith("*") and t.endswith("*") and not t.startswith("**")


def parse_djot_table(block_text: str) -> DjotTableData | None:
    """Parst einen Djot-Tabellenblock (inkl. optionaler '^ Beschriftung')."""
    raw_lines = [ln.rstrip() for ln in block_text.splitlines()]
    pipe_lines: list[str] = []
    caption = ""

    for ln in raw_lines:
        stripped = ln.strip()
        if not stripped:
            continue
        if stripped.startswith("^ "):
            caption = stripped[2:].strip()
        elif stripped.startswith("|") and stripped.endswith("|"):
            pipe_lines.append(stripped)
        else:
            return None

    if not pipe_lines:
        return None

    parsed_rows = [_split_djot_row(ln) for ln in pipe_lines]
    has_header = False
    alignments: list[str] = []

    if len(parsed_rows) >= 2 and _is_separator_row(parsed_rows[1]):
        has_header = True
        alignments = [_parse_alignment(c) for c in parsed_rows[1]]
        data_rows = [parsed_rows[0]] + parsed_rows[2:]
    else:
        data_rows = parsed_rows

    if not data_rows:
        return None

    col_count = max(len(r) for r in data_rows)
    if col_count == 0:
        return None

    # Alle Zeilen & Ausrichtungen auf gleiche Spaltenzahl normieren
    norm_rows = [r + [""] * (col_count - len(r)) for r in data_rows]
    if len(alignments) < col_count:
        alignments.extend([ALIGN_DEFAULT] * (col_count - len(alignments)))
    else:
        alignments = alignments[:col_count]

    # Prüfen, ob die letzte Zeile als fett formatierte Fuß-/Summenzeile markiert ist
    has_footer = False
    min_rows_for_footer = 2 if has_header else 1
    if len(norm_rows) >= min_rows_for_footer:
        last_non_empty = [c for c in norm_rows[-1] if c.strip()]
        if last_non_empty and all(_is_bold_cell(c) for c in last_non_empty):
            has_footer = True
            norm_rows[-1] = [c.strip()[1:-1] if _is_bold_cell(c) else c for c in norm_rows[-1]]

    return DjotTableData(
        rows=norm_rows,
        alignments=alignments,
        has_header=has_header,
        has_footer=has_footer,
        caption=caption,
    )


def find_djot_table_at_cursor(full_text: str, cursor_pos: int) -> tuple[int, int, DjotTableData] | None:
    """Sucht eine Djot-Tabelle an der Cursor-Position und liefert (start, end, DjotTableData)."""
    lines = full_text.splitlines(keepends=True)
    if not lines:
        return None

    # Zeilenoffsets berechnen
    offsets: list[tuple[int, int]] = []
    pos = 0
    for ln in lines:
        offsets.append((pos, pos + len(ln)))
        pos += len(ln)

    # Aktuelle Zeile finden
    cur_idx = len(lines) - 1
    for i, (s, e) in enumerate(offsets):
        if s <= cursor_pos < e or (i == len(lines) - 1 and cursor_pos == e):
            cur_idx = i
            break

    def is_pipe_line(idx: int) -> bool:
        st = lines[idx].strip()
        return st.startswith("|") and st.endswith("|") and len(st) >= 2

    def is_caption_line(idx: int) -> bool:
        return lines[idx].strip().startswith("^ ")

    # Wenn Cursor auf der Caption-Zeile steht, eins nach oben zur Tabelle springen
    anchor = cur_idx
    if is_caption_line(anchor) and anchor > 0 and is_pipe_line(anchor - 1):
        anchor -= 1
    elif not is_pipe_line(anchor):
        return None

    # Nach oben & unten ausdehnen
    start_idx = anchor
    while start_idx > 0 and is_pipe_line(start_idx - 1):
        start_idx -= 1

    end_idx = anchor
    while end_idx + 1 < len(lines) and is_pipe_line(end_idx + 1):
        end_idx += 1

    # Optionale Caption direkt darunter mitnehmen
    if end_idx + 1 < len(lines) and is_caption_line(end_idx + 1):
        end_idx += 1

    block_start = offsets[start_idx][0]
    block_end = offsets[end_idx][1]
    block_text = full_text[block_start:block_end]

    parsed = parse_djot_table(block_text)
    if parsed is None:
        return None
    return block_start, block_end, parsed


def render_djot_table(data: DjotTableData) -> str:
    """Erzeugt eine sauber spaltenbündige Djot-Tabelle."""
    if not data.rows or not data.rows[0]:
        return ""

    col_count = max(len(r) for r in data.rows)
    alignments = list(data.alignments[:col_count])
    while len(alignments) < col_count:
        alignments.append(ALIGN_DEFAULT)

    # Zellen vorbereiten & escapen
    formatted_rows: list[list[str]] = []
    min_rows_for_footer = 2 if data.has_header else 1
    for r_idx, row in enumerate(data.rows):
        padded = list(row) + [""] * (col_count - len(row))
        is_footer_row = data.has_footer and len(data.rows) >= min_rows_for_footer and (r_idx == len(data.rows) - 1)
        out_row: list[str] = []
        for cell in padded:
            txt = _escape_cell(cell)
            if is_footer_row and txt and not _is_bold_cell(txt):
                txt = f"*{txt}*"
            out_row.append(txt)
        formatted_rows.append(out_row)

    # Spaltenbreiten für Pretty-Printing berechnen
    widths = [3] * col_count
    for row in formatted_rows:
        for c_idx, cell in enumerate(row):
            widths[c_idx] = max(widths[c_idx], len(cell))

    def fmt_cell(text: str, width: int, align: str) -> str:
        if align == ALIGN_RIGHT:
            return text.rjust(width)
        if align == ALIGN_CENTER:
            return text.center(width)
        return text.ljust(width)

    def fmt_sep(width: int, align: str) -> str:
        total = width + 2
        if align == ALIGN_LEFT:
            return ":" + "-" * max(2, total - 1)
        if align == ALIGN_RIGHT:
            return "-" * max(2, total - 1) + ":"
        if align == ALIGN_CENTER:
            return ":" + "-" * max(1, total - 2) + ":"
        return "-" * total

    lines: list[str] = []
    for r_idx, row in enumerate(formatted_rows):
        cells_str = " | ".join(fmt_cell(row[c], widths[c], alignments[c]) for c in range(col_count))
        lines.append(f"| {cells_str} |")
        if r_idx == 0 and data.has_header:
            sep_str = "|".join(fmt_sep(widths[c], alignments[c]) for c in range(col_count))
            lines.append(f"|{sep_str}|")

    if data.caption.strip():
        lines.append(f"^ {data.caption.strip()}")

    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------
# Tabellen-Widget mit Tab-Zeilenanhang & Strg+Enter
# ----------------------------------------------------------------------
class TableGridWidget(QTableWidget):
    """QTableWidget, das bei Tab in der letzten Zelle automatisch eine Zeile anhängt."""

    appendRowRequested = Signal()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mods = event.modifiers()

        # Strg+Enter: überall neue Zeile anhängen
        if (mods & Qt.KeyboardModifier.ControlModifier) and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.appendRowRequested.emit()
            return

        # Tab in der allerletzten Zelle: neue Zeile anhängen und hinspringen
        if key == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ShiftModifier):
            if self.currentRow() == self.rowCount() - 1 and self.currentColumn() == self.columnCount() - 1:
                self.appendRowRequested.emit()
                self.setCurrentCell(self.rowCount() - 1, 0)
                return

        super().keyPressEvent(event)


# ----------------------------------------------------------------------
# Hauptdialog: Tabelleneditor
# ----------------------------------------------------------------------
class TableEditorDialog(QDialog):
    """Kompakter Djot-Tabelleneditor (neu anlegen & bestehende Tabellen bearbeiten)."""

    def __init__(self, initial_data: DjotTableData | None = None, parent=None):
        super().__init__(parent)
        self._is_edit_mode = initial_data is not None
        self._data = initial_data or DjotTableData()
        self._alignments: list[str] = list(self._data.alignments)
        self._updating = False

        self.setWindowTitle("Djot-Tabelle bearbeiten" if self._is_edit_mode else "Djot-Tabelle einfügen")
        self.resize(760, 560)

        self._build_ui()
        #self._apply_styles()
        self._load_data_into_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # --- Obere Steuerleiste: Größe + Aktionen ---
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

        btn_paste = QPushButton("Aus Zwischenablage")
        btn_paste.setToolTip("Tab- oder Semikolon-getrennte Daten (z. B. aus Excel/Calc) einfügen")
        btn_paste.clicked.connect(self._paste_from_clipboard)

        top_row.addSpacing(8)
        top_row.addWidget(btn_add_row)
        top_row.addWidget(btn_del_row)
        top_row.addWidget(btn_add_col)
        top_row.addWidget(btn_del_col)
        top_row.addStretch()
        top_row.addWidget(btn_paste)
        root.addLayout(top_row)

        # --- Ausrichtung der aktiven Spalte ---
        align_row = QHBoxLayout()
        self.lbl_align_col = QLabel("Spalte 1 ausrichten:")
        align_row.addWidget(self.lbl_align_col)

        self.btn_align_default = QPushButton("Standard")
        self.btn_align_left = QPushButton("← Links")
        self.btn_align_center = QPushButton("↔ Zentriert")
        self.btn_align_right = QPushButton("→ Rechts")

        for btn, mode in (
            (self.btn_align_default, ALIGN_DEFAULT),
            (self.btn_align_left, ALIGN_LEFT),
            (self.btn_align_center, ALIGN_CENTER),
            (self.btn_align_right, ALIGN_RIGHT),
        ):
            btn.setCheckable(True)
            btn.clicked.connect(lambda _chk, m=mode: self._set_current_col_alignment(m))
            align_row.addWidget(btn)

        align_row.addStretch()
        hint = QLabel("Tipp: Tab in letzter Zelle = neue Zeile")
        hint.setStyleSheet("color: #6B665C; font-size: 11px;")
        align_row.addWidget(hint)
        root.addLayout(align_row)

        # --- Tabellen-Raster ---
        self.table = TableGridWidget()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setAlternatingRowColors(True)
        self.table.itemChanged.connect(self._update_preview)
        self.table.currentCellChanged.connect(self._on_current_cell_changed)
        self.table.appendRowRequested.connect(self._append_row)
        root.addWidget(self.table, stretch=3)

        # --- Optionen: Kopfzeile, Fußzeile, Beschriftung ---
        opt_row = QHBoxLayout()
        self.chk_header = QCheckBox("Tabellenkopf (Zeile 1)")
        self.chk_header.toggled.connect(self._on_options_changed)
        self.chk_footer = QCheckBox("Tabellenfuß / Summenzeile (letzte Zeile fett)")
        self.chk_footer.toggled.connect(self._on_options_changed)
        opt_row.addWidget(self.chk_header)
        opt_row.addSpacing(12)
        opt_row.addWidget(self.chk_footer)
        opt_row.addStretch()
        root.addLayout(opt_row)

        cap_row = QHBoxLayout()
        cap_row.addWidget(QLabel("Beschriftung (^):"))
        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("Optionale Tabellenbeschriftung (z. B. Übersicht der Messwerte)")
        self.caption_edit.textChanged.connect(self._update_preview)
        cap_row.addWidget(self.caption_edit, stretch=1)
        root.addLayout(cap_row)

        # --- Live-Vorschau (Djot) ---
        lbl_prev = QLabel("Djot-Vorschau:")
        lbl_prev.setStyleSheet("font-weight: bold; color: #5C5850;")
        root.addWidget(lbl_prev)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(105)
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
    def _load_data_into_ui(self):
        self._updating = True
        rows = self._data.rows or [["", ""]]
        row_count = len(rows)
        col_count = max(len(r) for r in rows)

        self._alignments = list(self._data.alignments[:col_count])
        while len(self._alignments) < col_count:
            self._alignments.append(ALIGN_DEFAULT)

        self.spin_rows.setValue(row_count)
        self.spin_cols.setValue(col_count)
        self.chk_header.setChecked(self._data.has_header)
        self.chk_footer.setChecked(self._data.has_footer)
        self.caption_edit.setText(self._data.caption)

        self.table.setRowCount(row_count)
        self.table.setColumnCount(col_count)
        for r in range(row_count):
            for c in range(col_count):
                val = rows[r][c] if c < len(rows[r]) else ""
                self.table.setItem(r, c, QTableWidgetItem(val))

        self._updating = False
        self._refresh_headers_and_styles()
        self.table.setCurrentCell(0, 0)
        self._sync_alignment_buttons(0)
        self._update_preview()

    def _on_dimensions_changed(self):
        if self._updating:
            return
        new_rows = self.spin_rows.value()
        new_cols = self.spin_cols.value()

        self._updating = True
        self.table.setRowCount(new_rows)
        self.table.setColumnCount(new_cols)
        while len(self._alignments) < new_cols:
            self._alignments.append(ALIGN_DEFAULT)
        self._alignments = self._alignments[:new_cols]
        self._updating = False

        self._refresh_headers_and_styles()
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
        self.table.removeRow(row)
        self.spin_rows.setValue(self.table.rowCount())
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
        self.table.removeColumn(col)
        if 0 <= col < len(self._alignments):
            self._alignments.pop(col)
        self.spin_cols.setValue(self.table.columnCount())
        self._updating = False
        self._refresh_headers_and_styles()
        self._sync_alignment_buttons(max(0, self.table.currentColumn()))
        self._update_preview()

    def _paste_from_clipboard(self):
        raw = QApplication.clipboard().text().strip()
        if not raw:
            QMessageBox.information(self, "Zwischenablage", "Die Zwischenablage enthält keinen Text.")
            return

        lines = [ln for ln in raw.splitlines() if ln.strip()]
        sep = "\t" if any("\t" in ln for ln in lines) else (";" if any(";" in ln for ln in lines) else None)
        if sep is None:
            parsed = [[ln.strip()] for ln in lines]
        else:
            parsed = [[cell.strip() for cell in ln.split(sep)] for ln in lines]

        col_count = max(len(r) for r in parsed)
        self._data.rows = [r + [""] * (col_count - len(r)) for r in parsed]
        self._data.alignments = [ALIGN_DEFAULT] * col_count
        self._load_data_into_ui()

    # ------------------------------------------------------------------
    # Spaltenausrichtung & visuelle Kopf-/Fuß-Hervorhebung
    # ------------------------------------------------------------------
    def _on_current_cell_changed(self, _row: int, col: int, _prev_r: int, _prev_c: int):
        if col >= 0:
            self._sync_alignment_buttons(col)

    def _sync_alignment_buttons(self, col: int):
        if col < 0 or col >= len(self._alignments):
            return
        self.lbl_align_col.setText(f"Spalte {col + 1} ausrichten:")
        cur = self._alignments[col]
        self.btn_align_default.setChecked(cur == ALIGN_DEFAULT)
        self.btn_align_left.setChecked(cur == ALIGN_LEFT)
        self.btn_align_center.setChecked(cur == ALIGN_CENTER)
        self.btn_align_right.setChecked(cur == ALIGN_RIGHT)

    def _set_current_col_alignment(self, mode: str):
        col = max(0, self.table.currentColumn())
        if col < len(self._alignments):
            self._alignments[col] = mode
        self._sync_alignment_buttons(col)
        self._refresh_headers_and_styles()
        self._update_preview()

    def _on_options_changed(self):
        has_header = self.chk_header.isChecked()
        for btn in (self.btn_align_default, self.btn_align_left, self.btn_align_center, self.btn_align_right):
            btn.setEnabled(has_header)
        self._refresh_headers_and_styles()
        self._update_preview()

    def _refresh_headers_and_styles(self):
        self._updating = True
        cols = self.table.columnCount()
        rows = self.table.rowCount()

        # Spaltenköpfe mit Ausrichtungspfeilen beschriften
        headers = [f"Spalte {c + 1}{ALIGN_SYMBOLS.get(self._alignments[c], '')}" for c in range(cols)]
        self.table.setHorizontalHeaderLabels(headers)

        # Zeilennummern: Kopf/Fuß markieren
        v_labels: list[str] = []
        for r in range(rows):
            if r == 0 and self.chk_header.isChecked():
                v_labels.append("Kopf")
            elif r == rows - 1 and self.chk_footer.isChecked() and rows >= (2 if self.chk_header.isChecked() else 1):
                v_labels.append("Fuß")
            else:
                v_labels.append(str(r + 1))
        self.table.setVerticalHeaderLabels(v_labels)

        # Schriftgewicht & Ausrichtung in den Zellen optisch widerspiegeln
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

        min_footer = 2 if self.chk_header.isChecked() else 1
        for r in range(rows):
            is_bold = (r == 0 and self.chk_header.isChecked()) or (
                r == rows - 1 and self.chk_footer.isChecked() and rows >= min_footer
            )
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
            has_header=self.chk_header.isChecked(),
            has_footer=self.chk_footer.isChecked(),
            caption=self.caption_edit.text().strip(),
        )

    def get_djot(self) -> str:
        return render_djot_table(self.collect_data())

    def _update_preview(self):
        if self._updating:
            return
        self.preview.setPlainText(self.get_djot())

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog { background-color: #EFECE2; color: #2B2A27; }
            QLineEdit, QPlainTextEdit, QSpinBox, QTableWidget {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #D2C8B2;
                border-radius: 4px;
            }
            QTableWidget {
                gridline-color: #DFD9CA;
                alternate-background-color: #F1EDE2;
            }
            QHeaderView::section {
                background-color: #E5DFD0;
                color: #2B2A27;
                border: 1px solid #CFC7B4;
                padding: 4px 6px;
                font-weight: bold;
            }
            QPushButton {
                background-color: #E5DFD0;
                color: #2B2A27;
                border: 1px solid #CFC7B4;
                border-radius: 4px;
                padding: 4px 10px;
            }
            QPushButton:hover { background-color: #D8CEB8; }
            QPushButton:checked {
                background-color: #C9BD9F;
                border-color: #8C7F63;
                font-weight: bold;
            }
        """)


if __name__ == "__main__":
    import sys

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    dlg = TableEditorDialog()
    if dlg.exec():
        print(dlg.get_djot())
