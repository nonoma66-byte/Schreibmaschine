from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

_ENTRY_START_RE = re.compile(r"@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
_SKIP_TYPES = {"comment", "preamble", "string"}

SOURCE_TYPES: list[tuple[str, str]] = [
    ("book", "Buch (@book)"),
    ("article", "Zeitschriftenaufsatz (@article)"),
    ("incollection", "Sammelband-Beitrag (@incollection)"),
    ("online", "Internetquelle (@online)"),
]

TYPE_LABELS: dict[str, str] = {
    "book": "Buch",
    "article": "Zeitschrift",
    "incollection": "Sammelband",
    "online": "Online",
    "misc": "Sonstiges",
}


def _clean_bib_value(raw: str) -> str:
    """Glättet Whitespace und entfernt JabRef-Schutzklammern für die Anzeige."""
    cleaned = re.sub(r"\s+", " ", raw).strip()
    cleaned = cleaned.replace("{", "").replace("}", "")
    return cleaned.strip()


def _parse_bib_fields(body: str) -> dict[str, str]:
    """Parst BibTeX-Felder robust (verschachtelte {...}, "...", mehrzeilig, nackte Zahlen)."""
    fields: dict[str, str] = {}
    i = 0
    n = len(body)

    while i < n:
        # Whitespace und Kommas überspringen
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n or body[i] == "}":
            break

        # Feldname lesen
        name_start = i
        while i < n and (body[i].isalnum() or body[i] in "_-"):
            i += 1
        field_name = body[name_start:i].strip().lower()
        if not field_name:
            i += 1
            continue

        # Bis '=' vorrücken
        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n or body[i] != "=":
            continue
        i += 1
        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n:
            break

        # Feldwert lesen
        val = ""
        if body[i] == "{":
            depth = 1
            i += 1
            val_start = i
            while i < n and depth > 0:
                if body[i] == "{":
                    depth += 1
                elif body[i] == "}":
                    depth -= 1
                i += 1
            val = body[val_start : i - 1]
        elif body[i] == '"':
            i += 1
            val_start = i
            while i < n:
                if body[i] == '"' and body[i - 1] != "\\":
                    break
                i += 1
            val = body[val_start:i]
            if i < n and body[i] == '"':
                i += 1
        else:
            val_start = i
            while i < n and body[i] not in ",}\r\n":
                i += 1
            val = body[val_start:i]

        fields[field_name] = _clean_bib_value(val)

    return fields


def parse_bib_entries(bib_path: Path) -> list[dict[str, str]]:
    """Liest .bib-Einträge (auch JabRef-Dateien) ohne externe Parser-Abhängigkeit aus."""
    if not bib_path.exists():
        return []
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    matches = list(_ENTRY_START_RE.finditer(text))
    entries: list[dict[str, str]] = []

    for idx, m in enumerate(matches):
        entry_type = m.group(1).lower()
        if entry_type in _SKIP_TYPES:
            continue
        body_start = m.end()
        block_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[body_start:block_end]
        fields = _parse_bib_fields(body)

        author_display = fields.get("author", "") or fields.get("editor", "")
        entries.append(
            {
                "type": entry_type,
                "key": m.group(2).strip(),
                "author": author_display,
                "title": fields.get("title", ""),
                "year": fields.get("year", "") or fields.get("date", "")[:4],
                "journal": fields.get("journal", "") or fields.get("journaltitle", ""),
                "booktitle": fields.get("booktitle", ""),
                "address": fields.get("address", "") or fields.get("location", ""),
                "url": fields.get("url", ""),
            }
        )
    return entries


class BibDialog(QDialog):
    """Durchsucht projektbezogene literatur.bib, legt Einträge an und fügt [@key] ein."""

    citationInserted = Signal(str)

    def __init__(self, bib_path: Path | None, parent=None):
        super().__init__(parent)
        self.bib_path = bib_path
        self._entries: list[dict[str, str]] = []
        self._optional_rows: dict[str, tuple[QLabel, QLineEdit]] = {}

        self.setWindowTitle("Quellensammlung & Literaturverzeichnis (.bib)")
        self.resize(780, 620)
        self._build_ui()
        #self._apply_styles()
        self._on_type_changed()
        self._reload_entries()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        path_txt = str(self.bib_path) if self.bib_path else "Kein Projekt geöffnet (nur Sitzung)"
        self.lbl_path = QLabel(f"Datei: {path_txt}")
        self.lbl_path.setStyleSheet("color: #6E6A62; font-size: 11px;")
        root.addWidget(self.lbl_path)

        # Suchfeld
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Suche nach Citation-Key, Autor, Titel, Zeitschrift oder Jahr…")
        self.search_edit.textChanged.connect(self._apply_filter)
        root.addWidget(self.search_edit)

        # Treffer-Tabelle
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Typ", "Citation-Key", "Autor / Hrsg.", "Jahr", "Titel"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 95)
        self.table.setColumnWidth(1, 130)
        self.table.setColumnWidth(2, 165)
        self.table.setColumnWidth(3, 55)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._insert_selected())
        root.addWidget(self.table, stretch=1)

        # Optionale Seitenzahl / Fundstelle für das Zitat
        cite_opt_row = QHBoxLayout()
        cite_opt_row.addWidget(QLabel("Fundstelle für Zitat (optional):"))
        self.page_edit = QLineEdit()
        self.page_edit.setPlaceholderText("z. B. S. 42 oder S. 12–15")
        self.page_edit.setFixedWidth(220)
        cite_opt_row.addWidget(self.page_edit)
        cite_opt_row.addStretch()

        self.btn_insert = QPushButton("Zitat [@key] einfügen")
        self.btn_insert.setDefault(True)
        self.btn_insert.clicked.connect(self._insert_selected)
        cite_opt_row.addWidget(self.btn_insert)
        root.addLayout(cite_opt_row)

        # Trennlinie zur Schnelleingabe
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #D2C8B2;")
        root.addWidget(sep)

        lbl_new = QLabel("Neue Quelle in literatur.bib anlegen")
        lbl_new.setStyleSheet("font-weight: bold; color: #3B3934;")
        root.addWidget(lbl_new)

        # Schnelleingabe-Formular
        self.form = QFormLayout()
        self.form.setSpacing(6)

        self.type_combo = QComboBox()
        for bib_type, label in SOURCE_TYPES:
            self.type_combo.addItem(label, userData=bib_type)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)

        self.new_key = QLineEdit()
        self.new_key.setPlaceholderText("z. B. mueller1894 (ohne Umlaute/Leerzeichen)")
        self.new_year = QLineEdit()
        self.new_year.setPlaceholderText("1894")
        self.new_year.setFixedWidth(80)

        row_top = QHBoxLayout()
        row_top.addWidget(self.type_combo)
        row_top.addWidget(QLabel("Key:"))
        row_top.addWidget(self.new_key, stretch=1)
        row_top.addWidget(QLabel("Jahr:"))
        row_top.addWidget(self.new_year)
        self.form.addRow("Typ / Key:", row_top)

        self.new_author = QLineEdit()
        self.new_author.setPlaceholderText("Nachname, Vorname (mehrere mit 'and' trennen)")
        self.new_title = QLineEdit()
        self.new_title.setPlaceholderText("Titel der Publikation / des Beitrags")
        self.form.addRow("Autor:", self.new_author)
        self.form.addRow("Titel:", self.new_title)

        # Typ-spezifische Zusatzfelder (passend zur stadtarchiv.csl)
        self._add_optional_field("editor", "Herausgeber:", "Nachname, Vorname")
        self._add_optional_field("booktitle", "Buchtitel:", "Titel des Sammelbandes")
        self._add_optional_field("journal", "Zeitschrift:", "Name der Zeitschrift / des Jahrbuchs")
        self._add_optional_field("volume", "Jahrgang:", "z. B. 14")
        self._add_optional_field("number", "Heft:", "z. B. 2 (optional)")
        self._add_optional_field("address", "Verlagsort:", "z. B. Dessau")
        self._add_optional_field("pages", "Seiten:", "z. B. 12-34")
        self._add_optional_field("url", "URL:", "https://…")
        self._add_optional_field("urldate", "Abrufdatum:", "JJJJ-MM-TT (z. B. 2026-11-23)")
        self._optional_rows["urldate"][1].setText(date.today().isoformat())

        root.addLayout(self.form)

        # Untere Aktions-Buttons
        btn_row = QHBoxLayout()
        self.btn_add = QPushButton("+ In literatur.bib speichern")
        self.btn_add.clicked.connect(self._add_entry)
        btn_row.addWidget(self.btn_add)
        btn_row.addStretch()

        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.reject)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

    def _add_optional_field(self, field_key: str, label_text: str, placeholder: str):
        lbl = QLabel(label_text)
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        self.form.addRow(lbl, edit)
        self._optional_rows[field_key] = (lbl, edit)

    def _on_type_changed(self):
        bib_type = str(self.type_combo.currentData() or "book")
        visible_map: dict[str, set[str]] = {
            "book": {"address", "url"},
            "article": {"journal", "volume", "number", "pages"},
            "incollection": {"editor", "booktitle", "address", "pages"},
            "online": {"url", "urldate"},
        }
        active = visible_map.get(bib_type, set())
        for field_key, (lbl, edit) in self._optional_rows.items():
            show = field_key in active
            lbl.setVisible(show)
            edit.setVisible(show)

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog { background-color: #EFECE2; color: #2B2A27; }
            QLineEdit, QComboBox, QTableWidget {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #D2C8B2;
                border-radius: 4px;
                padding: 4px 6px;
            }
            QTableWidget::item:selected {
                background-color: #DED6C3;
                color: #1A1917;
            }
            QPushButton {
                background-color: #E5DFD0;
                color: #2B2A27;
                border: 1px solid #CFC7B4;
                border-radius: 4px;
                padding: 5px 12px;
            }
            QPushButton:hover { background-color: #D8CEB8; }
        """)

    def _reload_entries(self, select_key: str = ""):
        self._entries = parse_bib_entries(self.bib_path) if self.bib_path else []
        self._apply_filter(select_key=select_key)

    def _apply_filter(self, _text: str = "", select_key: str = ""):
        q = self.search_edit.text().strip().lower()
        filtered = [
            e
            for e in self._entries
            if not q
            or q in e["key"].lower()
            or q in e["type"].lower()
            or q in e["author"].lower()
            or q in e["title"].lower()
            or q in e["year"].lower()
            or q in e["journal"].lower()
            or q in e["booktitle"].lower()
        ]
        self.table.setRowCount(len(filtered))
        target_row = 0
        for r, item in enumerate(filtered):
            type_label = TYPE_LABELS.get(item["type"], item["type"])
            key_item = QTableWidgetItem(f"@{item['key']}")
            key_item.setData(Qt.ItemDataRole.UserRole, item["key"])

            self.table.setItem(r, 0, QTableWidgetItem(type_label))
            self.table.setItem(r, 1, key_item)
            self.table.setItem(r, 2, QTableWidgetItem(item["author"]))
            self.table.setItem(r, 3, QTableWidgetItem(item["year"]))
            self.table.setItem(r, 4, QTableWidgetItem(item["title"]))
            if select_key and item["key"] == select_key:
                target_row = r

        if filtered:
            self.table.selectRow(target_row)

    def _selected_key(self) -> str:
        row = self.table.currentRow()
        if row < 0:
            return ""
        item = self.table.item(row, 1)
        if not item:
            return ""
        raw = item.data(Qt.ItemDataRole.UserRole)
        return str(raw).strip() if raw else item.text().lstrip("@").strip()

    def _insert_selected(self):
        key = self._selected_key()
        if not key:
            return
        page = self.page_edit.text().strip()
        if page:
            self.citationInserted.emit(f"[@{key}, {page}]")
        else:
            self.citationInserted.emit(f"[@{key}]")
        self.accept()

    def _add_entry(self):
        if self.bib_path is None:
            QMessageBox.information(self, "Quellensammlung", "Bitte öffne zuerst ein Buchprojekt.")
            return

        bib_type = str(self.type_combo.currentData() or "book")
        key = self.new_key.text().strip()
        author = self.new_author.text().strip()
        year = self.new_year.text().strip()
        title = self.new_title.text().strip()

        if not key or not title:
            QMessageBox.warning(self, "Quellensammlung", "Bitte mindestens Citation-Key und Titel angeben.")
            return
        if any(ch.isspace() or ch in ",{}" for ch in key):
            QMessageBox.warning(
                self,
                "Ungültiger Citation-Key",
                "Der Citation-Key darf keine Leerzeichen, Kommas oder geschweiften Klammern enthalten.",
            )
            return
        if any(e["key"].lower() == key.lower() for e in self._entries):
            QMessageBox.warning(
                self,
                "Citation-Key existiert bereits",
                f"Der Key '{key}' ist bereits in literatur.bib vorhanden.",
            )
            return

        fields: list[tuple[str, str]] = []
        if author:
            fields.append(("author", author))
        fields.append(("title", title))

        for field_key in ("editor", "booktitle", "journal", "volume", "number", "address", "pages", "url", "urldate"):
            _lbl, edit = self._optional_rows[field_key]
            if edit.isVisible():
                val = edit.text().strip()
                if val:
                    fields.append((field_key, val))

        if year:
            fields.append(("year", year))

        field_lines = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields)
        snippet = f"\n@{bib_type}{{{key},\n{field_lines}\n}}\n"

        self.bib_path.parent.mkdir(parents=True, exist_ok=True)
        with self.bib_path.open("a", encoding="utf-8") as fh:
            fh.write(snippet)

        self.new_key.clear()
        self.new_author.clear()
        self.new_year.clear()
        self.new_title.clear()
        for field_key, (_lbl, edit) in self._optional_rows.items():
            if field_key == "urldate":
                edit.setText(date.today().isoformat())
            else:
                edit.clear()

        self._reload_entries(select_key=key)
