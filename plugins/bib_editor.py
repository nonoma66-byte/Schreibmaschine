from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.bib_dialog import SOURCE_TYPES, TYPE_LABELS

PLUGIN_META = {
    "name": "BibTeX-Editor",
    "version": "1.0",
    "description": "Bearbeitet bestehende Einträge in literatur.bib verlustfrei (inkl. Kurztitel, Verlag, Ort und schnellem Entfernen von URLs).",
}

_ENTRY_HEADER_RE = re.compile(r"@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
_SKIP_TYPES = {"comment", "preamble", "string"}

_STANDARD_FIELDS = (
    "author",
    "editor",
    "title",
    "shorttitle",
    "booktitle",
    "journal",
    "volume",
    "number",
    "pages",
    "publisher",
    "address",
    "year",
    "url",
    "urldate",
)


from core.themes import BUILTIN_THEMES, Theme


@dataclass
class BibRecord:
    entry_type: str
    key: str
    fields: dict[str, str]
    start: int
    end: int


def _find_entry_end(text: str, open_brace_pos: int) -> int:
    """Findet die schließende '}' eines BibTeX-Eintrags unter Berücksichtigung von Verschachtelung & Quotes."""
    depth = 0
    in_quotes = False
    i = open_brace_pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == '"' and (i == 0 or text[i - 1] != "\\"):
            in_quotes = not in_quotes
        elif not in_quotes:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
        i += 1
    return n


def _parse_fields_preserving_braces(body: str) -> dict[str, str]:
    """Parst BibTeX-Felder und entfernt nur die äußeren Begrenzer ({...} oder \"...\")."""
    fields: dict[str, str] = {}
    i = 0
    n = len(body)

    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n or body[i] == "}":
            break

        name_start = i
        while i < n and (body[i].isalnum() or body[i] in "_-"):
            i += 1
        field_name = body[name_start:i].strip().lower()
        if not field_name:
            i += 1
            continue

        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n or body[i] != "=":
            continue
        i += 1
        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n:
            break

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

        fields[field_name] = re.sub(r"\s+", " ", val).strip()

    return fields


def load_bib_records(bib_path: Path) -> list[BibRecord]:
    """Liest alle BibTeX-Einträge inklusive ihrer exakten Zeichen-Offsets in der Datei."""
    if not bib_path.exists():
        return []
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    records: list[BibRecord] = []

    for m in _ENTRY_HEADER_RE.finditer(text):
        entry_type = m.group(1).lower()
        if entry_type in _SKIP_TYPES:
            continue
        open_brace = text.find("{", m.start())
        if open_brace < 0:
            continue
        end_pos = _find_entry_end(text, open_brace)
        body = text[m.end() : max(m.end(), end_pos - 1)]
        fields = _parse_fields_preserving_braces(body)
        records.append(
            BibRecord(
                entry_type=entry_type,
                key=m.group(2).strip(),
                fields=fields,
                start=m.start(),
                end=end_pos,
            )
        )
    return records


def format_bib_record(entry_type: str, key: str, fields: dict[str, str]) -> str:
    """Formatiert einen BibTeX-Eintrag sauber mit stabiler Feldreihenfolge."""
    ordered_pairs: list[tuple[str, str]] = []
    seen: set[str] = set()

    for name in _STANDARD_FIELDS:
        val = (fields.get(name) or "").strip()
        if val:
            ordered_pairs.append((name, val))
            seen.add(name)

    for name, raw_val in fields.items():
        lname = name.strip().lower()
        val = (raw_val or "").strip()
        if lname and val and lname not in seen:
            ordered_pairs.append((lname, val))
            seen.add(lname)

    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in ordered_pairs)
    return f"@{entry_type}{{{key},\n{body}\n}}"


def _backup_bib(bib_path: Path) -> None:
    if bib_path.exists():
        bak = bib_path.with_suffix(bib_path.suffix + ".bak")
        try:
            shutil.copy2(bib_path, bak)
        except OSError:
            pass


class BibEditorDialog(QDialog):
    """Vollständiger Editor zum Durchsuchen, Bearbeiten, Bereinigen und Löschen von literatur.bib-Einträgen."""

    citationInserted = Signal(str)

    def __init__(self, bib_path: Path | None, parent=None, theme: Theme | None = None) -> None:
        super().__init__(parent)
        self.bib_path = bib_path
        self._theme: Theme = theme or getattr(parent, "theme", None) or BUILTIN_THEMES["papier"]
        self._records: list[BibRecord] = []
        self._filtered: list[BibRecord] = []
        self._active_record: BibRecord | None = None
        self._is_new_mode = False
        self._dirty = False
        self._loading_form = False

        self.setWindowTitle("BibTeX-Editor (literatur.bib)")
        self.resize(1040, 680)
        self._build_ui()
        self._apply_styles()
        self._reload_file()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        path_txt = str(self.bib_path) if self.bib_path else "Kein Projekt geöffnet"
        self.lbl_path = QLabel(f"Datei: {path_txt}")
        self.lbl_path.setObjectName("bibMutedLabel")
        root.addWidget(self.lbl_path)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # --- Linke Seite: Suche + Liste ---
        left_widget = QWidget()
        left_lay = QVBoxLayout(left_widget)
        left_lay.setContentsMargins(0, 0, 6, 0)
        left_lay.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Suchen nach Key, Autor, Titel, Kurztitel, Jahr, URL…")
        self.search_edit.textChanged.connect(self._apply_filter)
        left_lay.addWidget(self.search_edit)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Typ", "Key", "Jahr", "Autor / Titel"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 82)
        self.table.setColumnWidth(1, 118)
        self.table.setColumnWidth(2, 48)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.currentCellChanged.connect(self._on_row_changed)
        left_lay.addWidget(self.table, stretch=1)

        left_btns = QHBoxLayout()
        self.btn_new = QPushButton("+ Neuer Eintrag")
        self.btn_new.clicked.connect(self._start_new_record)
        left_btns.addWidget(self.btn_new)

        self.btn_delete = QPushButton("Eintrag löschen")
        self.btn_delete.clicked.connect(self._delete_current_record)
        left_btns.addWidget(self.btn_delete)

        left_btns.addStretch()
        self.lbl_count = QLabel("0 Einträge")
        self.lbl_count.setObjectName("bibMutedLabel")
        left_btns.addWidget(self.lbl_count)
        left_lay.addLayout(left_btns)

        splitter.addWidget(left_widget)

        # --- Rechte Seite: Scrollbares Formular + Vorschau ---
        right_widget = QWidget()
        right_lay = QVBoxLayout(right_widget)
        right_lay.setContentsMargins(6, 0, 0, 0)
        right_lay.setSpacing(8)

        self.lbl_form_head = QLabel("Eintrag auswählen oder neu anlegen")
        self.lbl_form_head.setObjectName("bibFormHead")
        right_lay.addWidget(self.lbl_form_head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setContentsMargins(2, 2, 8, 2)
        form.setSpacing(6)

        self.type_combo = QComboBox()
        for bib_type, label in SOURCE_TYPES:
            self.type_combo.addItem(label, userData=bib_type)
        self.type_combo.addItem("Sonstiges (@misc)", userData="misc")
        self.type_combo.currentIndexChanged.connect(self._on_field_edited)

        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("z. B. rahmede2008")
        self.key_edit.textChanged.connect(self._on_field_edited)

        self.year_edit = QLineEdit()
        self.year_edit.setFixedWidth(78)
        self.year_edit.setPlaceholderText("2026")
        self.year_edit.textChanged.connect(self._on_field_edited)

        top_row = QHBoxLayout()
        top_row.addWidget(self.type_combo)
        top_row.addWidget(QLabel("Key:"))
        top_row.addWidget(self.key_edit, stretch=1)
        top_row.addWidget(QLabel("Jahr:"))
        top_row.addWidget(self.year_edit)
        form.addRow("Typ / Key:", top_row)

        self.field_edits: dict[str, QLineEdit] = {}
        field_specs = [
            ("author", "Autor:", "Nachname, Vorname (mehrere mit 'and')"),
            ("editor", "Herausgeber:", "Optional (Nachname, Vorname)"),
            ("title", "Titel:", "Vollständiger Titel"),
            ("shorttitle", "Kurztitel:", "Optional für Folgebelege (z. B. Buchhandlung der Gelehrten)"),
            ("publisher", "Verlag:", "Optional (z. B. Thienemann)"),
            ("address", "Verlagsort:", "Optional (z. B. Dessau)"),
            ("journal", "Zeitschrift:", "Optional (für @article)"),
            ("booktitle", "Sammelband:", "Optional (für @incollection)"),
            ("volume", "Jahrgang:", "Optional (z. B. 14)"),
            ("number", "Heft:", "Optional (z. B. 2)"),
            ("pages", "Seiten:", "Optional (z. B. 12-34)"),
        ]
        for fname, label, placeholder in field_specs:
            ed = QLineEdit()
            ed.setPlaceholderText(placeholder)
            ed.textChanged.connect(self._on_field_edited)
            self.field_edits[fname] = ed
            form.addRow(label, ed)

        # URL-Zeile mit Schnell-Leeren-Button
        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://…")
        self.url_edit.textChanged.connect(self._on_field_edited)
        self.field_edits["url"] = self.url_edit
        url_row.addWidget(self.url_edit, stretch=1)

        self.btn_clear_url = QPushButton("URL & Abruf leeren")
        self.btn_clear_url.setToolTip("Entfernt URL und Abrufdatum aus diesem Eintrag")
        self.btn_clear_url.clicked.connect(self._clear_url_fields)
        url_row.addWidget(self.btn_clear_url)
        form.addRow("URL:", url_row)

        self.urldate_edit = QLineEdit()
        self.urldate_edit.setPlaceholderText("JJJJ-MM-TT")
        self.urldate_edit.textChanged.connect(self._on_field_edited)
        self.field_edits["urldate"] = self.urldate_edit
        form.addRow("Abrufdatum:", self.urldate_edit)

        self.extra_fields_edit = QPlainTextEdit()
        self.extra_fields_edit.setPlaceholderText(
            "Weitere Felder (eine Zeile pro Feld, z. B.:\nisbn = 978-3-...\nnote = Archivexemplar)"
        )
        self.extra_fields_edit.setMaximumHeight(72)
        self.extra_fields_edit.textChanged.connect(self._on_field_edited)
        form.addRow("Weitere Felder:", self.extra_fields_edit)

        scroll.setWidget(form_host)
        right_lay.addWidget(scroll, stretch=1)

        lbl_prev = QLabel("BibTeX-Vorschau:")
        lbl_prev.setObjectName("bibPreviewLabel")
        right_lay.addWidget(lbl_prev)

        self.preview_box = QPlainTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setMaximumHeight(115)
        right_lay.addWidget(self.preview_box)

        # Speichern & Zitat einfügen
        cite_row = QHBoxLayout()
        cite_row.addWidget(QLabel("Fundstelle:"))
        self.page_edit = QLineEdit()
        self.page_edit.setPlaceholderText("optional, z. B. S. 200")
        self.page_edit.setFixedWidth(165)
        cite_row.addWidget(self.page_edit)

        self.btn_insert_cite = QPushButton("Zitat [@key] einfügen")
        self.btn_insert_cite.clicked.connect(self._insert_citation)
        cite_row.addWidget(self.btn_insert_cite)

        cite_row.addStretch()

        self.btn_copy = QPushButton("BibTeX kopieren")
        self.btn_copy.clicked.connect(self._copy_bibtex)
        cite_row.addWidget(self.btn_copy)

        self.btn_save = QPushButton("Änderungen speichern")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save_current)
        cite_row.addWidget(self.btn_save)
        right_lay.addLayout(cite_row)

        splitter.addWidget(right_widget)
        splitter.setSizes([410, 610])
        root.addWidget(splitter, stretch=1)

        # Status + Schließen
        foot_row = QHBoxLayout()
        self.lbl_status = QLabel("Bereit.")
        self.lbl_status.setObjectName("bibStatusLabel")
        foot_row.addWidget(self.lbl_status, stretch=1)

        btn_reload = QPushButton("Neu laden")
        btn_reload.clicked.connect(lambda: self._reload_file(keep_key=self.key_edit.text().strip()))
        foot_row.addWidget(btn_reload)

        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self._close_checked)
        foot_row.addWidget(btn_close)
        root.addLayout(foot_row)

    def _apply_styles(self) -> None:
        t = self._theme
        self.setStyleSheet(f"""
            QDialog, QWidget, QScrollArea {{
                background-color: {t.toolbar_bg};
                color: {t.toolbar_fg};
            }}
            QLabel {{
                color: {t.toolbar_fg};
                background-color: transparent;
            }}
            QLabel#bibMutedLabel {{
                color: {t.comment_fg};
                font-size: 11px;
            }}
            QLabel#bibFormHead {{
                font-weight: bold;
                font-size: 13px;
                color: {t.heading_fg};
            }}
            QLabel#bibPreviewLabel {{
                font-weight: bold;
                color: {t.toolbar_fg};
            }}
            QLabel#bibStatusLabel {{
                color: {t.comment_fg};
                font-size: 12px;
            }}
            QLineEdit, QComboBox, QPlainTextEdit, QTableWidget {{
                background-color: {getattr(t, "input_bg", t.paper_bg)};
                color: {getattr(t, "input_fg", t.text_fg)};
                border: 1px solid {t.toolbar_border};
                border-radius: 4px;
                padding: 4px 6px;
                selection-background-color: {t.button_checked};
                selection-color: {t.toolbar_fg};
            }}
            QComboBox QAbstractItemView {{
                background-color: {getattr(t, "input_bg", t.paper_bg)};
                color: {getattr(t, "input_fg", t.text_fg)};
                selection-background-color: {t.button_checked};
                selection-color: {t.toolbar_fg};
            }}
            QPlainTextEdit {{
                font-family: "Consolas", "Cascadia Mono", monospace;
                font-size: 11px;
                background-color: {getattr(t, "input_bg", t.code_bg)};
                color: {getattr(t, "input_fg", t.code_fg)};
            }}
            QTableWidget {{
                gridline-color: {t.toolbar_border};
            }}
            QTableWidget::item:selected {{
                background-color: {t.selection_bg};
                color: {t.text_fg};
            }}
            QHeaderView::section {{
                background-color: {t.toolbar_bg};
                color: {t.toolbar_fg};
                border: 1px solid {t.toolbar_border};
                padding: 4px 6px;
                font-weight: bold;
            }}
            QPushButton {{
                background-color: {getattr(t, "button_bg", t.paper_bg)};
                color: {t.toolbar_fg};
                border: 1px solid {t.toolbar_border};
                border-radius: 4px;
                padding: 5px 11px;
            }}
            QPushButton:hover {{ background-color: {t.button_hover}; }}
            QPushButton:checked {{ background-color: {t.button_checked}; }}
            QPushButton:disabled {{ color: {t.comment_fg}; }}
        """)

    def _reload_file(self, keep_key: str = "") -> None:
        if self.bib_path is None:
            self._records = []
            self.lbl_status.setText("Bitte zuerst ein Buchprojekt öffnen.")
        else:
            self._records = load_bib_records(self.bib_path)
        self._dirty = False
        self._is_new_mode = False
        self._apply_filter(select_key=keep_key)

    def _apply_filter(self, _text: str = "", select_key: str = "") -> None:
        q = self.search_edit.text().strip().lower()
        self._filtered = []
        for rec in self._records:
            haystack = " ".join(
                [
                    rec.entry_type,
                    rec.key,
                    rec.fields.get("author", ""),
                    rec.fields.get("editor", ""),
                    rec.fields.get("title", ""),
                    rec.fields.get("shorttitle", ""),
                    rec.fields.get("year", ""),
                    rec.fields.get("publisher", ""),
                    rec.fields.get("url", ""),
                ]
            ).lower()
            if not q or q in haystack:
                self._filtered.append(rec)

        self.table.blockSignals(True)
        self.table.setRowCount(len(self._filtered))
        target_row = -1
        for r, rec in enumerate(self._filtered):
            tlabel = TYPE_LABELS.get(rec.entry_type, rec.entry_type)
            author = rec.fields.get("author") or rec.fields.get("editor") or ""
            title = rec.fields.get("title", "")
            summary = f"{author}: {title}" if (author and title) else (title or author)
            year = rec.fields.get("year", "") or rec.fields.get("date", "")[:4]

            self.table.setItem(r, 0, QTableWidgetItem(tlabel))
            self.table.setItem(r, 1, QTableWidgetItem(f"@{rec.key}"))
            self.table.setItem(r, 2, QTableWidgetItem(year))
            self.table.setItem(r, 3, QTableWidgetItem(summary))

            if select_key and rec.key.lower() == select_key.lower():
                target_row = r
        self.table.blockSignals(False)

        self.lbl_count.setText(f"{len(self._filtered)} / {len(self._records)} Einträge")

        if self._filtered:
            row_to_select = target_row if target_row >= 0 else 0
            self.table.selectRow(row_to_select)
            self._load_record_into_form(self._filtered[row_to_select])
        else:
            self._active_record = None
            if not self._is_new_mode:
                self._clear_form()

    def _confirm_discard_if_dirty(self) -> bool:
        if not self._dirty:
            return True
        ans = QMessageBox.question(
            self,
            "Ungespeicherte Änderungen",
            "Es gibt ungespeicherte Änderungen am aktuellen Eintrag. Verwerfen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return ans == QMessageBox.StandardButton.Yes

    def _on_row_changed(self, current_row: int, _c: int, prev_row: int, _pc: int) -> None:
        if current_row < 0 or current_row >= len(self._filtered):
            return
        if self._dirty and prev_row != current_row:
            if not self._confirm_discard_if_dirty():
                self.table.blockSignals(True)
                if 0 <= prev_row < self.table.rowCount():
                    self.table.selectRow(prev_row)
                self.table.blockSignals(False)
                return
        self._is_new_mode = False
        self._load_record_into_form(self._filtered[current_row])

    def _ensure_type_in_combo(self, entry_type: str) -> None:
        idx = self.type_combo.findData(entry_type)
        if idx < 0:
            self.type_combo.addItem(f"@{entry_type}", userData=entry_type)
            idx = self.type_combo.findData(entry_type)
        self.type_combo.setCurrentIndex(max(0, idx))

    def _clear_form(self) -> None:
        self._loading_form = True
        self._ensure_type_in_combo("book")
        self.key_edit.clear()
        self.year_edit.clear()
        for ed in self.field_edits.values():
            ed.clear()
        self.extra_fields_edit.clear()
        self.preview_box.clear()
        self._loading_form = False
        self._dirty = False

    def _load_record_into_form(self, rec: BibRecord) -> None:
        self._loading_form = True
        self._active_record = rec
        self._ensure_type_in_combo(rec.entry_type)
        self.key_edit.setText(rec.key)
        self.year_edit.setText(rec.fields.get("year", ""))

        # Aliasse wie journaltitle/location mitnehmen
        mapped = dict(rec.fields)
        if not mapped.get("journal") and mapped.get("journaltitle"):
            mapped["journal"] = mapped.pop("journaltitle")
        if not mapped.get("address") and mapped.get("location"):
            mapped["address"] = mapped.pop("location")

        for fname, ed in self.field_edits.items():
            ed.setText(mapped.get(fname, ""))

        extra_lines = [
            f"{k} = {v}"
            for k, v in mapped.items()
            if k not in _STANDARD_FIELDS and v.strip()
        ]
        self.extra_fields_edit.setPlainText("\n".join(extra_lines))

        self.lbl_form_head.setText(f"✎ Bearbeiten: @{rec.key}")
        self.lbl_form_head.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {self._theme.heading_fg};")
        self._loading_form = False
        self._dirty = False
        self._refresh_preview()

    def _start_new_record(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        self._active_record = None
        self._is_new_mode = True
        self._clear_form()
        self._loading_form = True
        self.urldate_edit.setText(date.today().isoformat())
        self._loading_form = False
        self.lbl_form_head.setText("✦ Neuer BibTeX-Eintrag (rechts ausfüllen & speichern)")
        self.lbl_form_head.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {self._theme.insert_fg};")
        self.key_edit.setFocus()
        self._refresh_preview()

    def _clear_url_fields(self) -> None:
        if not self.url_edit.text().strip() and not self.urldate_edit.text().strip():
            return
        self.url_edit.clear()
        self.urldate_edit.clear()
        self.lbl_status.setText("URL & Abrufdatum geleert – noch auf ‚Änderungen speichern‘ klicken.")

    def _collect_fields(self) -> dict[str, str]:
        fields: dict[str, str] = {}
        for fname, ed in self.field_edits.items():
            val = ed.text().strip()
            if val:
                fields[fname] = val
        year = self.year_edit.text().strip()
        if year:
            fields["year"] = year

        for raw_line in self.extra_fields_edit.toPlainText().splitlines():
            line = raw_line.strip()
            if not line or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k_clean = re.sub(r"[^a-zA-Z0-9_-]", "", k.strip()).lower()
            v_clean = v.strip()
            if k_clean and v_clean and k_clean not in fields:
                fields[k_clean] = v_clean
        return fields

    def _build_current_bibtex(self) -> str:
        entry_type = str(self.type_combo.currentData() or "book")
        key = self.key_edit.text().strip() or "unbenannt"
        return format_bib_record(entry_type, key, self._collect_fields())

    def _on_field_edited(self) -> None:
        if self._loading_form:
            return
        self._dirty = True
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        self.preview_box.setPlainText(self._build_current_bibtex())

    def _save_current(self) -> bool:
        if self.bib_path is None:
            QMessageBox.information(self, "BibTeX-Editor", "Bitte öffne zuerst ein Buchprojekt.")
            return False

        key = self.key_edit.text().strip()
        title = self.field_edits["title"].text().strip()
        if not key or not title:
            QMessageBox.warning(self, "BibTeX-Editor", "Bitte mindestens Citation-Key und Titel angeben.")
            return False
        if any(ch.isspace() or ch in ",{}" for ch in key):
            QMessageBox.warning(
                self,
                "Ungültiger Citation-Key",
                "Der Citation-Key darf keine Leerzeichen, Kommas oder geschweiften Klammern enthalten.",
            )
            return False

        # Dublettenprüfung (eigenen bisherigen Key ausschließen)
        old_key = self._active_record.key if (self._active_record and not self._is_new_mode) else ""
        for rec in self._records:
            if rec.key.lower() == key.lower() and rec.key.lower() != old_key.lower():
                QMessageBox.warning(
                    self,
                    "Citation-Key existiert bereits",
                    f"Der Key '{key}' existiert bereits in literatur.bib.",
                )
                return False

        new_block = self._build_current_bibtex()
        self.bib_path.parent.mkdir(parents=True, exist_ok=True)
        _backup_bib(self.bib_path)

        try:
            if self._active_record is not None and not self._is_new_mode and self.bib_path.exists():
                content = self.bib_path.read_text(encoding="utf-8", errors="replace")
                start, end = self._active_record.start, self._active_record.end
                updated = content[:start] + new_block + content[end:]
                self.bib_path.write_text(updated, encoding="utf-8")
            else:
                prefix = "\n" if (self.bib_path.exists() and self.bib_path.stat().st_size > 0) else ""
                with self.bib_path.open("a", encoding="utf-8") as fh:
                    fh.write(f"{prefix}\n{new_block}\n")
        except OSError as exc:
            QMessageBox.critical(self, "Fehler beim Speichern", str(exc))
            return False

        self._dirty = False
        self._is_new_mode = False
        self._reload_file(keep_key=key)
        self.lbl_status.setText(f"✓ Gespeichert: @{key} (Backup: literatur.bib.bak)")
        return True

    def _delete_current_record(self) -> None:
        if self.bib_path is None or self._active_record is None or self._is_new_mode:
            return
        rec = self._active_record
        ans = QMessageBox.question(
            self,
            "Eintrag löschen",
            f"Den Eintrag ‚@{rec.key}‘ dauerhaft aus literatur.bib entfernen?\n(Backup wird in literatur.bib.bak gesichert.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        _backup_bib(self.bib_path)
        try:
            content = self.bib_path.read_text(encoding="utf-8", errors="replace")
            updated = content[: rec.start] + content[rec.end :]
            updated = re.sub(r"\n{3,}", "\n\n", updated).strip()
            self.bib_path.write_text((updated + "\n") if updated else "", encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Fehler beim Löschen", str(exc))
            return

        self._dirty = False
        self._reload_file()
        self.lbl_status.setText(f"✓ Gelöscht: @{rec.key}")

    def _copy_bibtex(self) -> None:
        cb = QApplication.clipboard()
        if cb:
            cb.setText(self.preview_box.toPlainText())
            self.lbl_status.setText("✓ BibTeX-Block in die Zwischenablage kopiert.")

    def _insert_citation(self) -> None:
        if self._dirty:
            if not self._save_current():
                return
        key = self.key_edit.text().strip()
        if not key:
            return
        page = self.page_edit.text().strip()
        snippet = f"[@{key}, {page}]" if page else f"[@{key}]"
        self.citationInserted.emit(snippet)
        self.accept()

    def _close_checked(self) -> None:
        if self._confirm_discard_if_dirty():
            self.reject()

    def closeEvent(self, event) -> None:
        if self._confirm_discard_if_dirty():
            event.accept()
        else:
            event.ignore()


def _open_bib_editor(ctx, select_key: str = "") -> None:
    dlg = BibEditorDialog(ctx.bib_path, parent=ctx.window, theme=getattr(ctx, "theme", None))
    if select_key:
        dlg._apply_filter(select_key=select_key)
    dlg.citationInserted.connect(ctx.insert_text)
    dlg.exec()


def _citation_hover_html(ctx, info: Any) -> str | None:
    key = info.get("key", "").strip() if isinstance(info, dict) else str(info or "").strip().lstrip("@")
    if not key:
        return None
    bib_path = getattr(ctx, "bib_path", None)
    if not bib_path or not Path(bib_path).is_file():
        return f"<b>@{key}</b><br><i>Keine literatur.bib im Projekt gefunden.</i>"
    try:
        records = load_bib_records(Path(bib_path))
    except Exception:
        return None
    for rec in records:
        if rec.key == key:
            author = rec.fields.get("author") or rec.fields.get("editor") or ""
            year = rec.fields.get("year") or ""
            title = rec.fields.get("title") or rec.fields.get("shorttitle") or ""
            parts = [f"<b>@{rec.key}</b> <span style='opacity:0.75'>({rec.entry_type})</span>"]
            meta = " ".join(p for p in (author, f"({year})" if year else "") if p)
            if meta:
                parts.append(meta)
            if title:
                parts.append(f"<i>{title}</i>")
            return "<br>".join(parts)
    return f"<b>@{key}</b><br><i>Eintrag nicht in literatur.bib gefunden.</i>"


def register(ctx) -> None:
    ctx.add_command(
        title="BibTeX-Editor (literatur.bib bearbeiten)…",
        callback=lambda: _open_bib_editor(ctx),
        shortcut="Ctrl+Shift+B",
        keywords="bibtex bib editor literatur quelle bearbeiten kurztitel shorttitle url",
        menu_label="BibTeX-Editor…",
    )
    ctx.register_hover_provider("citation", lambda info: _citation_hover_html(ctx, info))
    ctx.register_element_handler(
        "citation",
        lambda info: (
            _open_bib_editor(ctx, select_key=info.get("key", "") if isinstance(info, dict) else ""),
            True,
        )[1],
    )