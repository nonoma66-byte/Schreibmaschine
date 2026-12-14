from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.lexicon import CATEGORY_PRESETS, LexiconEntry, ProjectLexicon
from core.themes import BUILTIN_THEMES, Theme


_CATEGORY_ICON = {
    "Figur": "👤",
    "Personen": "👤",
    "Ort": "📍",
    "Orte": "📍",
    "Begriff": "📖",
    "Begriffe & Quellen": "📖",
    "Organisation": "🏛",
    "Völker & Fraktionen": "🏛",
    "Magische Items": "✨",
    "Sonstiges": "•",
}


class CategoryManagerDialog(QDialog):
    """Verwaltet die projektbezogenen Kategorien und deren Reihenfolge fürs Glossar."""

    def __init__(self, categories: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lexikon-Kategorien verwalten")
        self.resize(390, 400)
        self._build_ui(categories)

    def _build_ui(self, categories: list[str]):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        hint = QLabel("Die Reihenfolge bestimmt auch die Gliederung im gruppierten Glossar.")
        hint.setWordWrap(True)
        root.addWidget(hint)

        # Vorlagen-Schnellauswahl
        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Vorlage:"))
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("— Vorlage wählen —", userData="")
        for name in CATEGORY_PRESETS:
            self.preset_combo.addItem(name, userData=name)
        btn_apply_preset = QPushButton("Übernehmen")
        btn_apply_preset.clicked.connect(self._apply_preset)
        preset_row.addWidget(self.preset_combo, stretch=1)
        preset_row.addWidget(btn_apply_preset)
        root.addLayout(preset_row)

        # Liste + Hoch/Runter
        mid = QHBoxLayout()
        self.list_widget = QListWidget()
        for cat in categories:
            self.list_widget.addItem(cat)
        mid.addWidget(self.list_widget, stretch=1)

        order_col = QVBoxLayout()
        btn_up = QPushButton("▲")
        btn_up.setFixedWidth(32)
        btn_up.setToolTip("Nach oben")
        btn_up.clicked.connect(lambda: self._move_current(-1))

        btn_down = QPushButton("▼")
        btn_down.setFixedWidth(32)
        btn_down.setToolTip("Nach unten")
        btn_down.clicked.connect(lambda: self._move_current(1))

        btn_del = QPushButton("✕")
        btn_del.setFixedWidth(32)
        btn_del.setToolTip("Kategorie entfernen")
        btn_del.clicked.connect(self._remove_current)

        order_col.addWidget(btn_up)
        order_col.addWidget(btn_down)
        order_col.addSpacing(10)
        order_col.addWidget(btn_del)
        order_col.addStretch()
        mid.addLayout(order_col)
        root.addLayout(mid, stretch=1)

        # Neue Kategorie hinzufügen
        add_row = QHBoxLayout()
        self.new_cat_edit = QLineEdit()
        self.new_cat_edit.setPlaceholderText("z. B. Magische Items oder 1500–1600")
        self.new_cat_edit.returnPressed.connect(self._add_category)
        btn_add = QPushButton("+ Hinzufügen")
        btn_add.clicked.connect(self._add_category)
        add_row.addWidget(self.new_cat_edit, stretch=1)
        add_row.addWidget(btn_add)
        root.addLayout(add_row)

        # OK / Abbrechen
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Speichern")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        root.addLayout(btn_row)

    def _apply_preset(self):
        name = str(self.preset_combo.currentData() or "")
        preset = CATEGORY_PRESETS.get(name)
        if not preset:
            return
        self.list_widget.clear()
        for cat in preset:
            self.list_widget.addItem(cat)

    def _add_category(self):
        text = self.new_cat_edit.text().strip()
        if not text:
            return
        existing = [self.list_widget.item(i).text().casefold() for i in range(self.list_widget.count())]
        if text.casefold() not in existing:
            self.list_widget.addItem(text)
            self.list_widget.setCurrentRow(self.list_widget.count() - 1)
        self.new_cat_edit.clear()

    def _remove_current(self):
        row = self.list_widget.currentRow()
        if row >= 0 and self.list_widget.count() > 1:
            self.list_widget.takeItem(row)

    def _move_current(self, delta: int):
        row = self.list_widget.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.list_widget.count():
            return
        item = self.list_widget.takeItem(row)
        self.list_widget.insertItem(target, item)
        self.list_widget.setCurrentRow(target)

    def categories(self) -> list[str]:
        return [
            self.list_widget.item(i).text().strip()
            for i in range(self.list_widget.count())
            if self.list_widget.item(i).text().strip()
        ]


class LexiconPanel(QWidget):
    """Linker Tab 'Lexikon': Projektlexikon für Figuren, Orte, eigene Kategorien & Djot-Glossar."""

    lexiconChanged = Signal(list)           # list[str] aller Begriffe & Aliase (Ghostwriter / Rechtschreibung)
    insertTermRequested = Signal(str)       # Begriff direkt am Cursor einfügen
    glossaryInsertRequested = Signal(str)   # Fertiges Djot-Glossar am Cursor einfügen
    glossaryChapterRequested = Signal(str)  # Fertiges Djot-Glossar als glossar.dj im Projekt anlegen

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lexicon = ProjectLexicon()
        self._editing_old_term: str | None = None
        self._loading_form = False
        
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._build_ui()
        self.apply_theme(BUILTIN_THEMES["papier"])
        self._refresh_category_combos()
        self._set_project_loaded(False)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        # --- Kopf & Status ---
        self.header_label = QLabel("Projektlexikon & Glossar")
        self.header_label.setObjectName("lexHeader")
        layout.addWidget(self.header_label)

        self.status_label = QLabel("Kein Projekt geöffnet")
        self.status_label.setObjectName("lexSub")
        layout.addWidget(self.status_label)

        # --- Suche & Kategorie-Filter ---
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Begriff, Alias oder Notiz suchen…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._render_list)
        layout.addWidget(self.search_edit)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(4)
        self.category_filter = QComboBox()
        self.category_filter.currentIndexChanged.connect(self._render_list)

        self.btn_manage_cats = QPushButton("⚙")
        self.btn_manage_cats.setFixedWidth(28)
        self.btn_manage_cats.setToolTip("Projekt-Kategorien verwalten & sortieren")
        self.btn_manage_cats.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_manage_cats.clicked.connect(self._open_category_manager)

        self.btn_new = QPushButton("+ Neu")
        self.btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new.clicked.connect(self._start_new_entry)

        filter_row.addWidget(self.category_filter, stretch=1)
        filter_row.addWidget(self.btn_manage_cats)
        filter_row.addWidget(self.btn_new)
        layout.addLayout(filter_row)

        # --- Eintragsliste ---
        self.list_widget = QListWidget()
        self.list_widget.setToolTip("Klick zum Bearbeiten · Doppelklick fügt den Begriff im Text ein")
        self.list_widget.currentItemChanged.connect(self._on_selection_changed)
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self.list_widget, stretch=2)

        # --- Trennlinie + Formular ---
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setObjectName("dividerLine")
        layout.addWidget(divider)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(4)

        self.edit_term = QLineEdit()
        self.edit_term.setPlaceholderText("z. B. Bjørn Lindholm")

        # Editierbare ComboBox: erlaubt direkte Eingabe neuer Kategorien
        self.edit_category = QComboBox()
        self.edit_category.setEditable(True)
        self.edit_category.setToolTip("Bestehende Kategorie wählen oder neue direkt eintippen")

        self.edit_aliases = QLineEdit()
        self.edit_aliases.setPlaceholderText("Aliase, kommagetrennt")

        form.addRow("Begriff:", self.edit_term)
        form.addRow("Kategorie:", self.edit_category)
        form.addRow("Aliase:", self.edit_aliases)
        layout.addLayout(form)

        lbl_desc = QLabel("Beschreibung (für Glossar):")
        lbl_desc.setObjectName("lexSub")
        layout.addWidget(lbl_desc)
        self.edit_desc = QPlainTextEdit()
        self.edit_desc.setFixedHeight(62)
        self.edit_desc.setPlaceholderText("Kurze Erklärung für das Buch-Glossar…")
        layout.addWidget(self.edit_desc)

        lbl_notes = QLabel("Interne Notizen (privat):")
        lbl_notes.setObjectName("lexSub")
        layout.addWidget(lbl_notes)
        self.edit_notes = QPlainTextEdit()
        self.edit_notes.setFixedHeight(50)
        self.edit_notes.setPlaceholderText("Charakterbogen, Spoiler, Quellenhinweise…")
        layout.addWidget(self.edit_notes)

        self.chk_in_glossary = QCheckBox("Ins Buch-Glossar aufnehmen")
        self.chk_in_glossary.setChecked(True)
        layout.addWidget(self.chk_in_glossary)

        # --- Aktions-Buttons ---
        btn_row = QHBoxLayout()
        btn_row.setSpacing(5)
        self.btn_save = QPushButton("Speichern")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.clicked.connect(self._save_current_entry)

        self.btn_insert_term = QPushButton("Einfügen")
        self.btn_insert_term.setToolTip("Begriff am Cursor in den Text einfügen")
        self.btn_insert_term.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_insert_term.clicked.connect(self._insert_selected_term)

        self.btn_delete = QPushButton("✕")
        self.btn_delete.setFixedWidth(28)
        self.btn_delete.setToolTip("Ausgewählten Eintrag löschen")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.clicked.connect(self._delete_current_entry)

        btn_row.addWidget(self.btn_save, stretch=1)
        btn_row.addWidget(self.btn_insert_term)
        btn_row.addWidget(self.btn_delete)
        layout.addLayout(btn_row)

        # --- Glossar-Export ---
        self.chk_group_glossary = QCheckBox("Glossar nach Kategorien gruppieren")
        self.chk_group_glossary.setChecked(True)
        layout.addWidget(self.chk_group_glossary)

        gloss_row = QHBoxLayout()
        gloss_row.setSpacing(5)
        self.btn_gloss_cursor = QPushButton("Glossar am Cursor")
        self.btn_gloss_cursor.setToolTip("Djot-Definitionsliste aller Glossar-Einträge am Cursor einfügen")
        self.btn_gloss_cursor.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gloss_cursor.clicked.connect(lambda: self._emit_glossary(as_chapter=False))

        self.btn_gloss_chapter = QPushButton("Als glossar.dj")
        self.btn_gloss_chapter.setToolTip("Glossar als eigene Kapiteldatei glossar.dj im Projekt speichern")
        self.btn_gloss_chapter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_gloss_chapter.clicked.connect(lambda: self._emit_glossary(as_chapter=True))

        gloss_row.addWidget(self.btn_gloss_cursor)
        gloss_row.addWidget(self.btn_gloss_chapter)
        layout.addLayout(gloss_row)

    # ------------------------------------------------------------------
    # Kategorien-Verwaltung
    # ------------------------------------------------------------------
    def _refresh_category_combos(self, keep_edit_text: str | None = None):
        current_filter = str(self.category_filter.currentData() or "")
        current_edit = keep_edit_text if keep_edit_text is not None else self.edit_category.currentText().strip()

        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("Alle Kategorien", userData="")
        for cat in self.lexicon.categories:
            icon = _CATEGORY_ICON.get(cat, "🏷")
            self.category_filter.addItem(f"{icon} {cat}", userData=cat)
        idx_f = self.category_filter.findData(current_filter)
        self.category_filter.setCurrentIndex(idx_f if idx_f >= 0 else 0)
        self.category_filter.blockSignals(False)

        self.edit_category.blockSignals(True)
        self.edit_category.clear()
        for cat in self.lexicon.categories:
            self.edit_category.addItem(cat)
        if current_edit:
            idx_e = self.edit_category.findText(current_edit)
            if idx_e >= 0:
                self.edit_category.setCurrentIndex(idx_e)
            else:
                self.edit_category.setEditText(current_edit)
        self.edit_category.blockSignals(False)

    def _open_category_manager(self):
        dlg = CategoryManagerDialog(self.lexicon.categories, parent=self)
        if dlg.exec():
            self.lexicon.set_categories(dlg.categories())
            self._refresh_category_combos()
            self._render_list()

    # ------------------------------------------------------------------
    # Projekt-Laden & Fokus
    # ------------------------------------------------------------------
    def load_project_lexicon(self, project_root: Path | None):
        if project_root is None:
            self.lexicon = ProjectLexicon()
            self._refresh_category_combos()
            self._set_project_loaded(False)
            self._clear_form()
            self._render_list()
            return

        self.lexicon = ProjectLexicon.load(project_root / "lexikon.yaml")
        self._refresh_category_combos()
        self._set_project_loaded(True)
        self._clear_form()
        self._render_list()
        self.lexiconChanged.emit(self.lexicon.all_terms())

    def focus_search(self):
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def _set_project_loaded(self, loaded: bool):
        for w in (
            self.search_edit,
            self.category_filter,
            self.btn_manage_cats,
            self.btn_new,
            self.list_widget,
            self.edit_term,
            self.edit_category,
            self.edit_aliases,
            self.edit_desc,
            self.edit_notes,
            self.chk_in_glossary,
            self.btn_save,
            self.btn_insert_term,
            self.btn_delete,
            self.chk_group_glossary,
            self.btn_gloss_cursor,
            self.btn_gloss_chapter,
        ):
            w.setEnabled(loaded)
        if not loaded:
            self.status_label.setText("Projekt öffnen, um lexikon.yaml zu nutzen")

    # ------------------------------------------------------------------
    # Liste & Formular
    # ------------------------------------------------------------------
    def _render_list(self):
        query = self.search_edit.text()
        cat_filter = str(self.category_filter.currentData() or "")

        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        visible = [e for e in self.lexicon.entries if e.matches(query, cat_filter)]
        for entry in visible:
            icon = _CATEGORY_ICON.get(entry.category, "🏷")
            gloss_mark = "" if entry.in_glossary else "  [intern]"
            item = QListWidgetItem(f"{icon} {entry.term}{gloss_mark}")
            item.setData(Qt.ItemDataRole.UserRole, entry)
            tip = f"[{entry.category}]"
            if entry.description:
                tip += f"\n{entry.description}"
            item.setToolTip(tip)
            self.list_widget.addItem(item)
        self.list_widget.blockSignals(False)

        if self.lexicon.path is not None:
            total = len(self.lexicon.entries)
            self.status_label.setText(f"{len(visible)} von {total} Einträgen")

    def _on_selection_changed(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None):
        if current is None:
            return
        entry = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(entry, LexiconEntry):
            return
        self._loading_form = True
        try:
            self._editing_old_term = entry.term
            self.edit_term.setText(entry.term)
            idx = self.edit_category.findText(entry.category)
            if idx >= 0:
                self.edit_category.setCurrentIndex(idx)
            else:
                self.edit_category.setEditText(entry.category)
            self.edit_aliases.setText(", ".join(entry.aliases))
            self.edit_desc.setPlainText(entry.description)
            self.edit_notes.setPlainText(entry.notes)
            self.chk_in_glossary.setChecked(entry.in_glossary)
        finally:
            self._loading_form = False

    def _on_item_double_clicked(self, item: QListWidgetItem):
        entry = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(entry, LexiconEntry):
            self.insertTermRequested.emit(entry.term)

    def _start_new_entry(self):
        self.list_widget.clearSelection()
        self._clear_form()
        self.edit_term.setFocus()

    def _clear_form(self):
        self._editing_old_term = None
        self.edit_term.clear()
        if self.edit_category.count() > 0:
            self.edit_category.setCurrentIndex(0)
        self.edit_aliases.clear()
        self.edit_desc.clear()
        self.edit_notes.clear()
        self.chk_in_glossary.setChecked(True)

    def _save_current_entry(self):
        term = self.edit_term.text().strip()
        if not term:
            QMessageBox.information(self, "Projektlexikon", "Bitte gib einen Begriff oder Namen ein.")
            self.edit_term.setFocus()
            return

        cat = self.edit_category.currentText().strip() or "Sonstiges"
        aliases = [a.strip() for a in self.edit_aliases.text().split(",") if a.strip()]
        entry = LexiconEntry(
            term=term,
            category=cat,
            aliases=aliases,
            description=self.edit_desc.toPlainText().strip(),
            notes=self.edit_notes.toPlainText().strip(),
            in_glossary=self.chk_in_glossary.isChecked(),
        )
        self.lexicon.upsert(entry, old_term=self._editing_old_term)
        self._editing_old_term = entry.term
        self._refresh_category_combos(keep_edit_text=entry.category)

        # Falls der aktive Filter den neuen Eintrag verstecken würde, Filter auf "Alle" setzen
        active_filter = str(self.category_filter.currentData() or "")
        if active_filter and active_filter != entry.category:
            self.category_filter.setCurrentIndex(0)
        if self.search_edit.text().strip() and not entry.matches(self.search_edit.text()):
            self.search_edit.clear()

        self._render_list()
        for i in range(self.list_widget.count()):
            it = self.list_widget.item(i)
            data = it.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, LexiconEntry) and data.term.casefold() == entry.term.casefold():
                self.list_widget.setCurrentRow(i)
                break

        self.status_label.setText(f"✓ „{entry.term}“ gespeichert ({len(self.lexicon.entries)} Einträge)")
        self.lexiconChanged.emit(self.lexicon.all_terms())

    def _delete_current_entry(self):
        term = self._editing_old_term or self.edit_term.text().strip()
        if not term:
            return
        ans = QMessageBox.question(
            self,
            "Eintrag löschen",
            f"Soll „{term}“ wirklich aus dem Projektlexikon entfernt werden?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.lexicon.remove(term)
        self._clear_form()
        self._render_list()
        self.lexiconChanged.emit(self.lexicon.all_terms())

    def _insert_selected_term(self):
        term = self.edit_term.text().strip()
        if term:
            self.insertTermRequested.emit(term)

    def _emit_glossary(self, as_chapter: bool):
        djot = self.lexicon.render_glossary_djot(
            heading="Glossar",
            group_by_category=self.chk_group_glossary.isChecked(),
        )
        if not djot:
            QMessageBox.information(
                self,
                "Glossar",
                "Es sind noch keine Einträge mit „Ins Buch-Glossar aufnehmen“ vorhanden.",
            )
            return
        if as_chapter:
            self.glossaryChapterRequested.emit(djot)
        else:
            self.glossaryInsertRequested.emit(djot)

    def apply_theme(self, theme: Theme):
        self.setStyleSheet(f"""
            LexiconPanel {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLabel#lexHeader {{
                color: {theme.toolbar_fg};
                font-size: 12.5px;
                font-weight: bold;
            }}
            QLabel#lexSub {{
                color: {theme.comment_fg};
                font-size: 11px;
            }}
            QFrame#dividerLine {{
                color: {theme.toolbar_border};
                background-color: {theme.toolbar_border};
                max-height: 1px;
            }}
            QLineEdit, QPlainTextEdit, QComboBox, QListWidget {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
                font-size: 11.5px;
            }}
            QListWidget::item {{
                padding: 4px 3px;
                border-bottom: 1px solid {theme.toolbar_border};
            }}
            QListWidget::item:selected {{
                background-color: {theme.button_checked};
                color: {theme.toolbar_fg};
            }}
            QPushButton {{
                background-color: {theme.button_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11.5px;
            }}
            QPushButton:hover {{ background-color: {theme.button_hover}; }}
        """)


if __name__ == "__main__":
    import sys
    import tempfile
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    panel = LexiconPanel()
    panel.resize(300, 700)
    with tempfile.TemporaryDirectory() as tmp:
        panel.load_project_lexicon(Path(tmp))
        panel.show()
        sys.exit(app.exec())