from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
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
from core.regex_store import (
    RegexFavorite,
    RegexHistoryEntry,
    RegexPatternStore,
    translate_dollar_replacement,
)


def _translate_regex_replacement(replacement: str) -> str:
    """Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \\1."""
    return translate_dollar_replacement(replacement)


class _FavoriteSaveDialog(QDialog):
    """Kleiner Dialog zum Speichern/Bearbeiten eines benannten Regex-Favoriten."""

    def __init__(
        self,
        *,
        find: str,
        replace: str,
        regex: bool,
        case_sensitive: bool,
        name: str = "",
        description: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Suchmuster als Favorit speichern")
        self.resize(420, 175)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("z. B. Doppelte Leerzeichen")
        self.desc_edit = QLineEdit(description)
        self.desc_edit.setPlaceholderText("Optionale Beschreibung")

        flags = []
        if regex:
            flags.append("Regex")
        if case_sensitive:
            flags.append("Groß/Klein")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        preview = QLabel(f"„{find}“  →  „{replace}“{flag_str}")
        preview.setWordWrap(True)
        preview.setStyleSheet("font-size: 11px; opacity: 0.8;")

        form.addRow("Name:", self.name_edit)
        form.addRow("Beschreibung:", self.desc_edit)
        form.addRow("Muster:", preview)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.name_edit.setFocus()

    def _validate_and_accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Favorit speichern", "Bitte gib einen Namen für den Favoriten an.")
            self.name_edit.setFocus()
            return
        self.accept()

    def result_values(self) -> tuple[str, str]:
        return self.name_edit.text().strip(), self.desc_edit.text().strip()


class SearchReplaceDialog(QDialog):
    """Nicht-blockierender Dialog für lokales und projektweites Suchen & Ersetzen (inkl. Regex, Verlauf & Favoriten)."""

    jumpRequested = Signal(Path, int, int)  # (dateipfad, start_offset, laenge)
    projectReplaced = Signal()

    def __init__(
        self,
        editor,
        get_project_fn,
        save_current_fn,
        parent=None,
        regex_store: RegexPatternStore | None = None,
    ):
        super().__init__(parent)
        self.editor = editor
        self._get_project = get_project_fn
        self._save_current = save_current_fn
        self.regex_store: RegexPatternStore = regex_store if regex_store is not None else RegexPatternStore()
        self._loading_preset = False

        self.setWindowTitle("Suchen & Ersetzen")
        self.resize(580, 460)
        self._build_ui()
        self._refresh_favorites_combo()
        self._refresh_history_combo()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        layout.addWidget(self._build_pattern_bar())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_local_tab(), "Aktuelle Datei")
        self.tabs.addTab(self._build_project_tab(), "Ganzes Projekt")
        layout.addWidget(self.tabs, stretch=1)

    def _build_pattern_bar(self) -> QWidget:
        bar = QWidget()
        vbox = QVBoxLayout(bar)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(4)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)

        # Favoriten-Leiste
        fav_row = QHBoxLayout()
        fav_row.setSpacing(4)
        self.fav_combo = QComboBox()
        self.fav_combo.currentIndexChanged.connect(self._on_favorite_selected)
        self.btn_fav_save = QPushButton("Speichern…")
        self.btn_fav_save.setToolTip("Aktuelles Such-/Ersetzungsmuster dauerhaft als Favorit speichern")
        self.btn_fav_save.clicked.connect(self._save_current_favorite)
        self.btn_fav_del = QPushButton("✕")
        self.btn_fav_del.setFixedWidth(28)
        self.btn_fav_del.setToolTip("Ausgewählten Favoriten löschen")
        self.btn_fav_del.setEnabled(False)
        self.btn_fav_del.clicked.connect(self._delete_selected_favorite)
        fav_row.addWidget(self.fav_combo, stretch=1)
        fav_row.addWidget(self.btn_fav_save)
        fav_row.addWidget(self.btn_fav_del)
        form.addRow("Favorit:", fav_row)

        # Verlauf-Leiste (max. 20)
        hist_row = QHBoxLayout()
        hist_row.setSpacing(4)
        self.history_combo = QComboBox()
        self.history_combo.currentIndexChanged.connect(self._on_history_selected)
        self.btn_hist_clear = QPushButton("Leeren")
        self.btn_hist_clear.setToolTip("Suchverlauf leeren")
        self.btn_hist_clear.clicked.connect(self._clear_history)
        hist_row.addWidget(self.history_combo, stretch=1)
        hist_row.addWidget(self.btn_hist_clear)
        form.addRow("Verlauf:", hist_row)

        vbox.addLayout(form)

        self.fav_desc_lbl = QLabel("")
        self.fav_desc_lbl.setWordWrap(True)
        self.fav_desc_lbl.setStyleSheet("font-size: 11px; color: #6B665C;")
        self.fav_desc_lbl.hide()
        vbox.addWidget(self.fav_desc_lbl)

        return bar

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
        self.regex_store.load()
        self._refresh_favorites_combo()
        self._refresh_history_combo()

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
    # Verlauf & Favoriten (RegexPatternStore)
    # ------------------------------------------------------------------
    def _active_fields(self) -> tuple[QLineEdit, QLineEdit, QCheckBox, QCheckBox]:
        if self.tabs.currentIndex() == 1:
            return self.proj_find, self.proj_replace, self.proj_regex, self.proj_case
        return self.local_find, self.local_replace, self.local_regex, self.local_case

    def _apply_pattern_to_active_tab(
        self,
        find: str,
        replace: str,
        *,
        regex: bool,
        case_sensitive: bool,
    ) -> None:
        find_ed, rep_ed, chk_regex, chk_case = self._active_fields()
        find_ed.setText(find)
        rep_ed.setText(replace)
        chk_regex.setChecked(bool(regex))
        chk_case.setChecked(bool(case_sensitive))

    def _refresh_favorites_combo(self, select_name: str = "") -> None:
        self._loading_preset = True
        try:
            current = select_name or str(self.fav_combo.currentData() or "")
            self.fav_combo.blockSignals(True)
            self.fav_combo.clear()
            self.fav_combo.addItem("— Favorit wählen —", userData="")
            for fav in self.regex_store.list_favorites():
                tag = "[Regex] " if fav.regex else ""
                label = f"{tag}{fav.name}"
                self.fav_combo.addItem(label, userData=fav.name)
                idx = self.fav_combo.count() - 1
                tip_parts = [f"Suchen: {fav.find}", f"Ersetzen: {fav.replace}"]
                if fav.description:
                    tip_parts.insert(0, fav.description)
                self.fav_combo.setItemData(idx, "\n".join(tip_parts), Qt.ItemDataRole.ToolTipRole)
            if current:
                idx = self.fav_combo.findData(current)
                if idx >= 0:
                    self.fav_combo.setCurrentIndex(idx)
            self.fav_combo.blockSignals(False)
            self._update_favorite_meta_ui()
        finally:
            self._loading_preset = False

    def _update_favorite_meta_ui(self) -> None:
        name = str(self.fav_combo.currentData() or "")
        fav = self.regex_store.get_favorite(name) if name else None
        self.btn_fav_del.setEnabled(fav is not None)
        if fav and fav.description:
            self.fav_desc_lbl.setText(f"Hinweis: {fav.description}")
            self.fav_desc_lbl.show()
        else:
            self.fav_desc_lbl.hide()

    def _on_favorite_selected(self) -> None:
        if self._loading_preset:
            return
        name = str(self.fav_combo.currentData() or "")
        self._update_favorite_meta_ui()
        if not name:
            return
        fav = self.regex_store.get_favorite(name)
        if fav is None:
            return
        self._apply_pattern_to_active_tab(
            fav.find,
            fav.replace,
            regex=fav.regex,
            case_sensitive=fav.case_sensitive,
        )

    def apply_favorite_by_name(self, name: str) -> bool:
        """Wählt einen gespeicherten Favoriten per Namen aus und übernimmt ihn in den aktiven Tab."""
        idx = self.fav_combo.findData(name)
        if idx < 0:
            fav = self.regex_store.get_favorite(name)
            if fav is None:
                return False
            self._refresh_favorites_combo(select_name=fav.name)
            idx = self.fav_combo.findData(fav.name)
            if idx < 0:
                return False
        self.fav_combo.setCurrentIndex(idx)
        self._on_favorite_selected()
        return True

    def _save_current_favorite(self) -> None:
        find_ed, rep_ed, chk_regex, chk_case = self._active_fields()
        find_text = find_ed.text()
        if not find_text:
            QMessageBox.information(
                self,
                "Favorit speichern",
                "Bitte gib zuerst ein Suchmuster ein, bevor du einen Favoriten speicherst.",
            )
            find_ed.setFocus()
            return

        current_name = str(self.fav_combo.currentData() or "")
        existing = self.regex_store.get_favorite(current_name) if current_name else None
        dlg = _FavoriteSaveDialog(
            find=find_text,
            replace=rep_ed.text(),
            regex=chk_regex.isChecked(),
            case_sensitive=chk_case.isChecked(),
            name=existing.name if existing else "",
            description=existing.description if existing else "",
            parent=self,
        )
        if not dlg.exec():
            return
        fav_name, fav_desc = dlg.result_values()
        saved = self.regex_store.upsert_favorite(
            name=fav_name,
            find=find_text,
            replace=rep_ed.text(),
            description=fav_desc,
            regex=chk_regex.isChecked(),
            case_sensitive=chk_case.isChecked(),
        )
        self._refresh_favorites_combo(select_name=saved.name)

    def _delete_selected_favorite(self) -> None:
        name = str(self.fav_combo.currentData() or "")
        if not name:
            return
        if self.regex_store.delete_favorite(name):
            self._refresh_favorites_combo()

    def _refresh_history_combo(self) -> None:
        self._loading_preset = True
        try:
            self.history_combo.blockSignals(True)
            self.history_combo.clear()
            self.history_combo.addItem("— Letzte Suchen (max. 20) —", userData=None)
            entries = self.regex_store.list_history()
            for entry in entries:
                prefix = "[Regex] " if entry.regex else ""
                summary = f"{prefix}{entry.find}"
                if entry.replace:
                    summary += f"  →  {entry.replace}"
                if len(summary) > 72:
                    summary = summary[:69] + "…"
                self.history_combo.addItem(summary, userData=entry)
            self.history_combo.setCurrentIndex(0)
            self.history_combo.blockSignals(False)
            self.btn_hist_clear.setEnabled(bool(entries))
        finally:
            self._loading_preset = False

    def _on_history_selected(self) -> None:
        if self._loading_preset:
            return
        entry = self.history_combo.currentData()
        if not isinstance(entry, RegexHistoryEntry):
            return
        self._apply_pattern_to_active_tab(
            entry.find,
            entry.replace,
            regex=entry.regex,
            case_sensitive=entry.case_sensitive,
        )

    def _clear_history(self) -> None:
        self.regex_store.clear_history()
        self._refresh_history_combo()

    def _record_history(
        self,
        find: str,
        replace: str,
        *,
        regex: bool,
        case_sensitive: bool,
    ) -> None:
        if not find:
            return
        self.regex_store.add_history(
            find=find,
            replace=replace,
            regex=regex,
            case_sensitive=case_sensitive,
        )
        self._refresh_history_combo()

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

        self._record_history(
            query,
            self.local_replace.text(),
            regex=self.local_regex.isChecked(),
            case_sensitive=self.local_case.isChecked(),
        )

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

        self._record_history(
            query,
            self.local_replace.text(),
            regex=use_regex,
            case_sensitive=self.local_case.isChecked(),
        )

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

        self._record_history(
            query,
            self.local_replace.text(),
            regex=use_regex,
            case_sensitive=self.local_case.isChecked(),
        )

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

        self._record_history(
            query,
            self.proj_replace.text(),
            regex=self.proj_regex.isChecked(),
            case_sensitive=self.proj_case.isChecked(),
        )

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
        self._record_history(
            query,
            replacement,
            regex=use_regex,
            case_sensitive=self.proj_case.isChecked(),
        )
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