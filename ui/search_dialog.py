from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.document import DjotDocument
from core.project import BookProject

# Übersetzt $0, $1, $2 ... (und $$ -> $) in Pythons \g<...>-Syntax
_DOLLAR_GROUP_RE = re.compile(r"\$(\$|\d+)")


def _translate_regex_replacement(replacement: str) -> str:
    """Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \\1."""
    def _repl(match: re.Match) -> str:
        token = match.group(1)
        if token == "$":
            return "$"
        return rf"\g<{token}>"

    return _DOLLAR_GROUP_RE.sub(_repl, replacement)


class SearchReplaceDialog(QDialog):
    """Nicht-blockierender Dialog für lokales und projektweites Suchen & Ersetzen (inkl. Regex)."""

    jumpRequested = Signal(Path, int, int)  # (dateipfad, start_offset, laenge)
    projectReplaced = Signal()

    def __init__(self, editor, get_project_fn, save_current_fn, parent=None):
        super().__init__(parent)
        self.editor = editor
        self._get_project = get_project_fn
        self._save_current = save_current_fn

        self.setWindowTitle("Suchen & Ersetzen")
        self.resize(540, 400)
        self._build_ui()
        #self._apply_styles()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_local_tab(), "Aktuelle Datei")
        self.tabs.addTab(self._build_project_tab(), "Ganzes Projekt")
        layout.addWidget(self.tabs)

    def _build_local_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        form = QFormLayout()
        self.local_find = QLineEdit()
        self.local_find.setPlaceholderText("Suchbegriff oder Regex (z. B. ([a-z])irgendwas(\\d))…")
        self.local_find.returnPressed.connect(self.find_next_local)

        self.local_replace = QLineEdit()
        self.local_replace.setPlaceholderText("Ersetzen durch (bei Regex z. B. $1 neu $2)…")

        form.addRow("Suchen:", self.local_find)
        form.addRow("Ersetzen:", self.local_replace)
        layout.addLayout(form)

        chk_row = QHBoxLayout()
        self.local_case = QCheckBox("Groß-/Kleinschreibung beachten")
        self.local_regex = QCheckBox("Regex ($1, $2)")
        self.local_regex.setToolTip(
            "Reguläre Ausdrücke aktivieren: [a-z], \\d, \\s, (...) und Ersetzen mit $1, $2"
        )
        chk_row.addWidget(self.local_case)
        chk_row.addWidget(self.local_regex)
        chk_row.addStretch()
        layout.addLayout(chk_row)

        btn_row = QHBoxLayout()
        btn_next = QPushButton("Weitersuchen")
        btn_next.clicked.connect(self.find_next_local)
        btn_rep = QPushButton("Ersetzen")
        btn_rep.clicked.connect(self.replace_one_local)
        btn_all = QPushButton("Alle ersetzen")
        btn_all.clicked.connect(self.replace_all_local)

        btn_row.addWidget(btn_next)
        btn_row.addWidget(btn_rep)
        btn_row.addWidget(btn_all)
        layout.addLayout(btn_row)

        self.local_status = QLabel("")
        layout.addWidget(self.local_status)
        layout.addStretch()
        return tab

    def _build_project_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        form = QFormLayout()
        self.proj_find = QLineEdit()
        self.proj_find.setPlaceholderText("Im gesamten Projekt suchen (Text oder Regex)…")
        self.proj_find.returnPressed.connect(self.search_project)

        self.proj_replace = QLineEdit()
        self.proj_replace.setPlaceholderText("Projektweit ersetzen durch (bei Regex z. B. $1 neu $2)…")

        form.addRow("Suchen:", self.proj_find)
        form.addRow("Ersetzen:", self.proj_replace)
        layout.addLayout(form)

        opt_row = QHBoxLayout()
        self.proj_case = QCheckBox("Groß-/Kleinschreibung")
        self.proj_regex = QCheckBox("Regex ($1, $2)")
        btn_search = QPushButton("Projekt durchsuchen")
        btn_search.clicked.connect(self.search_project)
        btn_rep_all = QPushButton("Überall ersetzen")
        btn_rep_all.clicked.connect(self.replace_all_project)

        opt_row.addWidget(self.proj_case)
        opt_row.addWidget(self.proj_regex)
        opt_row.addStretch()
        opt_row.addWidget(btn_search)
        opt_row.addWidget(btn_rep_all)
        layout.addLayout(opt_row)

        self.proj_results = QListWidget()
        self.proj_results.itemClicked.connect(self._on_result_clicked)
        layout.addWidget(self.proj_results, stretch=1)

        self.proj_status = QLabel("")
        layout.addWidget(self.proj_status)
        return tab

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog { background-color: #EFECE2; color: #2B2A27; }
            QLineEdit, QListWidget {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #D2C8B2;
                border-radius: 4px;
                padding: 4px 6px;
            }
            QPushButton {
                background-color: #E5DFD0;
                color: #2B2A27;
                border: 1px solid #CFC7B4;
                border-radius: 4px;
                padding: 5px 10px;
            }
            QPushButton:hover { background-color: #D8CEB8; }
            QLabel { color: #5C5850; font-size: 12px; }
        """)

    def open_tab(self, project_mode: bool = False, prefill: str = ""):
        self.tabs.setCurrentIndex(1 if project_mode else 0)
        target = self.proj_find if project_mode else self.local_find
        if prefill:
            target.setText(prefill)
        target.selectAll()
        target.setFocus()
        self.show()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------------
    # Hilfsfunktionen für Muster & Ersetzung (Text & Regex)
    # ------------------------------------------------------------------
    @staticmethod
    def _compile_pattern(
        query: str,
        case_sensitive: bool,
        use_regex: bool,
        status_label: QLabel,
    ) -> re.Pattern | None:
        flags = re.MULTILINE | (0 if case_sensitive else re.IGNORECASE)
        raw = query if use_regex else re.escape(query)
        try:
            return re.compile(raw, flags)
        except re.error as exc:
            status_label.setText(f"Regex-Fehler: {exc}")
            return None

    @staticmethod
    def _build_replacer(replacement: str, use_regex: bool):
        if not use_regex:
            return lambda _m: replacement
        py_rep = _translate_regex_replacement(replacement)
        return py_rep

    # ------------------------------------------------------------------
    # Lokale Suche & Ersetzen
    # ------------------------------------------------------------------
    def find_next_local(self) -> bool:
        query = self.local_find.text()
        if not query:
            return False

        pattern = self._compile_pattern(
            query,
            self.local_case.isChecked(),
            self.local_regex.isChecked(),
            self.local_status,
        )
        if pattern is None:
            return False

        text = self.editor.toPlainText()
        cursor = self.editor.textCursor()
        start_pos = cursor.selectionEnd()

        match = pattern.search(text, start_pos)
        wrapped = False
        if match is None and start_pos > 0:
            match = pattern.search(text, 0)
            wrapped = match is not None

        if match is None:
            self.local_status.setText(f"Keine Treffer für „{query}“.")
            return False

        cursor.setPosition(match.start())
        cursor.setPosition(match.end(), QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()
        self.local_status.setText("Vom Dokumentanfang fortgesetzt." if wrapped else "")
        return True

    def replace_one_local(self):
        query = self.local_find.text()
        if not query:
            return

        use_regex = self.local_regex.isChecked()
        pattern = self._compile_pattern(
            query,
            self.local_case.isChecked(),
            use_regex,
            self.local_status,
        )
        if pattern is None:
            return

        cursor = self.editor.textCursor()
        selected = cursor.selectedText().replace("\u2029", "\n")

        if selected:
            m = pattern.fullmatch(selected)
            if m is not None:
                try:
                    repl_str = (
                        m.expand(_translate_regex_replacement(self.local_replace.text()))
                        if use_regex
                        else self.local_replace.text()
                    )
                except re.error as exc:
                    self.local_status.setText(f"Fehler im Ersetzungstext: {exc}")
                    return

                cursor.beginEditBlock()
                cursor.insertText(repl_str)
                cursor.endEditBlock()
                self.local_status.setText("Ersetzt.")

        self.find_next_local()

    def replace_all_local(self):
        query = self.local_find.text()
        if not query:
            return

        use_regex = self.local_regex.isChecked()
        pattern = self._compile_pattern(
            query,
            self.local_case.isChecked(),
            use_regex,
            self.local_status,
        )
        if pattern is None:
            return

        text = self.editor.toPlainText()
        repl = self._build_replacer(self.local_replace.text(), use_regex)
        try:
            new_text, count = pattern.subn(repl, text)
        except re.error as exc:
            self.local_status.setText(f"Fehler im Ersetzungstext: {exc}")
            return

        if count > 0:
            cursor = self.editor.textCursor()
            cursor.beginEditBlock()
            cursor.select(QTextCursor.SelectionType.Document)
            cursor.insertText(new_text)
            cursor.endEditBlock()
            self.local_status.setText(f"{count} Stelle(n) ersetzt.")
        else:
            self.local_status.setText(f"Keine Treffer für „{query}“.")

    # ------------------------------------------------------------------
    # Projektweite Suche & Ersetzen
    # ------------------------------------------------------------------
    def search_project(self):
        self.proj_results.clear()
        project: BookProject | None = self._get_project()
        if not project:
            self.proj_status.setText("Bitte öffne zuerst ein Buchprojekt.")
            return

        query = self.proj_find.text()
        if not query:
            return

        pattern = self._compile_pattern(
            query,
            self.proj_case.isChecked(),
            self.proj_regex.isChecked(),
            self.proj_status,
        )
        if pattern is None:
            return

        self._save_current()
        total_hits = 0

        for path in project.get_all_document_paths():
            if not path.exists():
                continue
            doc = DjotDocument.load(path)
            for match in pattern.finditer(doc.body):
                total_hits += 1
                line_num = doc.body.count("\n", 0, match.start()) + 1
                line_start = doc.body.rfind("\n", 0, match.start()) + 1
                line_end = doc.body.find("\n", match.end())
                snippet = doc.body[
                    line_start : (len(doc.body) if line_end == -1 else line_end)
                ].strip()
                if len(snippet) > 85:
                    snippet = snippet[:82] + "…"

                item = QListWidgetItem(f"{doc.title} (Z. {line_num}):  {snippet}")
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    (path, match.start(), len(match.group(0))),
                )
                self.proj_results.addItem(item)

        self.proj_status.setText(f"{total_hits} Treffer im gesamten Projekt.")

    def _on_result_clicked(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            path, start, length = data
            self.jumpRequested.emit(path, start, length)

    def replace_all_project(self):
        project: BookProject | None = self._get_project()
        if not project:
            self.proj_status.setText("Bitte öffne zuerst ein Buchprojekt.")
            return

        query = self.proj_find.text()
        replacement = self.proj_replace.text()
        if not query:
            return

        use_regex = self.proj_regex.isChecked()
        pattern = self._compile_pattern(
            query,
            self.proj_case.isChecked(),
            use_regex,
            self.proj_status,
        )
        if pattern is None:
            return

        mode_hint = " (Regex-Modus)" if use_regex else ""
        reply = QMessageBox.question(
            self,
            "Projektweit ersetzen",
            f"Alle Vorkommen von „{query}“{mode_hint} im gesamten Projekt durch „{replacement}“ ersetzen?\n"
            "(Vor jeder Änderung wird automatisch ein Snapshot in .snapshots/ angelegt.)",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._save_current()
        repl = self._build_replacer(replacement, use_regex)
        total_replaced = 0
        files_changed = 0

        for path in project.get_all_document_paths():
            if not path.exists():
                continue
            doc = DjotDocument.load(path)
            try:
                new_body, count = pattern.subn(repl, doc.body)
            except re.error as exc:
                self.proj_status.setText(f"Fehler im Ersetzungstext: {exc}")
                return

            if count > 0:
                project.create_snapshot(path)
                doc.body = new_body
                doc.save()
                total_replaced += count
                files_changed += 1

        self.proj_status.setText(
            f"{total_replaced} Stelle(n) in {files_changed} Datei(en) ersetzt."
        )
        self.projectReplaced.emit()
        self.search_project()