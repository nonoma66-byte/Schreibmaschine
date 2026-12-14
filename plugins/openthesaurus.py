from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
)

from core.plugins import get_app_base_dir, get_user_data_dir

PLUGIN_META = {
    "name": "OpenThesaurus (Synonyme)",
    "version": "1.1",
    "description": "Offline-Synonymwörterbuch über assets/dicts/openthesaurus.txt mit Kontextmenü und schwebendem Synonym-Fenster.",
}

_PAREN_RE = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_STRIP_PUNCT = ".,;:!?„“‚‘»«()[]{}\"'*_`~^-–— "


def _clean_term(raw: str) -> str:
    """Entfernt Zusätze wie (ugs.) oder [fachspr.] für sauberes Einfügen."""
    cleaned = _PAREN_RE.sub("", raw).strip()
    return re.sub(r"\s{2,}", " ", cleaned)


def _match_case(original: str, replacement: str) -> str:
    """Passt die Groß-/Kleinschreibung des Synonyms an das Ausgangswort an."""
    if not original or not replacement:
        return replacement
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper() and replacement[0].islower():
        return replacement[0].upper() + replacement[1:]
    return replacement


class LocalThesaurus:
    """Lädt openthesaurus.txt einmalig (Lazy Loading) und indexiert alle Synsets."""

    def __init__(self) -> None:
        self._loaded: bool = False
        self._source_path: Path | None = None
        # Speichert pro Gruppe Paare aus (clean_term, display_term)
        self._index: dict[str, list[list[tuple[str, str]]]] = {}

    def find_dict_path(self) -> Path | None:
        candidates = [
            get_app_base_dir() / "assets" / "dicts" / "openthesaurus.txt",
            get_user_data_dir() / "dicts" / "openthesaurus.txt",
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None

    def ensure_loaded(self) -> bool:
        if self._loaded:
            return bool(self._index)

        self._loaded = True
        path = self.find_dict_path()
        if path is None:
            return False

        self._source_path = path
        index: dict[str, list[list[tuple[str, str]]]] = {}

        try:
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue

                    raw_parts = [p.strip() for p in line.split(";") if p.strip()]
                    if len(raw_parts) < 2:
                        continue

                    synset: list[tuple[str, str]] = []
                    seen_in_group: set[str] = set()
                    for part in raw_parts:
                        clean = _clean_term(part)
                        if not clean:
                            continue
                        key = clean.casefold()
                        if key not in seen_in_group:
                            seen_in_group.add(key)
                            synset.append((clean, part))

                    if len(synset) < 2:
                        continue

                    for clean, _display in synset:
                        index.setdefault(clean.casefold(), []).append(synset)
        except OSError:
            return False

        self._index = index
        return bool(self._index)

    def lookup(
        self,
        word: str,
        max_groups: int | None = 4,
        max_per_group: int | None = 8,
    ) -> tuple[list[list[tuple[str, str]]], int]:
        """Liefert (Bedeutungsgruppen, Gesamtanzahl der Gruppen) ohne das gesuchte Wort selbst."""
        if not word or not self.ensure_loaded():
            return [], 0

        key = word.casefold()
        raw_groups = self._index.get(key)
        if not raw_groups:
            return [], 0

        all_filtered: list[list[tuple[str, str]]] = []
        for group in raw_groups:
            filtered = [(c, d) for c, d in group if c.casefold() != key]
            if filtered:
                all_filtered.append(filtered)

        total_groups = len(all_filtered)
        limited = all_filtered[:max_groups] if max_groups is not None else all_filtered
        if max_per_group is not None:
            limited = [g[:max_per_group] for g in limited]
        return limited, total_groups


_THESAURUS = LocalThesaurus()


def _extract_word_and_cursor(editor) -> tuple[str, QTextCursor | None]:
    """Ermittelt das markierte Wort oder das Wort unter dem Cursor samt passendem QTextCursor."""
    cursor = editor.textCursor()
    if cursor.hasSelection():
        raw = cursor.selectedText().replace("\u2029", " ").strip()
        word = raw.strip(_STRIP_PUNCT)
        return word, cursor if word else None

    word_cursor = editor.textCursor()
    word_cursor.select(QTextCursor.SelectionType.WordUnderCursor)
    word = word_cursor.selectedText().strip(_STRIP_PUNCT)

    if not word and word_cursor.positionInBlock() > 0:
        word_cursor = editor.textCursor()
        word_cursor.movePosition(QTextCursor.MoveOperation.Left)
        word_cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        word = word_cursor.selectedText().strip(_STRIP_PUNCT)

    return word, (word_cursor if word else None)


def _replace_with_synonym(
    editor,
    target_cursor: QTextCursor,
    original_word: str,
    synonym: str,
) -> tuple[QTextCursor, str]:
    """Ersetzt den Bereich von target_cursor und liefert den neuen Cursor-Bereich + eingesetztes Wort."""
    replacement = _match_case(original_word, synonym)
    cur = QTextCursor(target_cursor)
    start_pos = cur.selectionStart()

    cur.beginEditBlock()
    cur.insertText(replacement)
    cur.endEditBlock()
    editor.setTextCursor(cur)
    editor.setFocus()

    new_anchor = QTextCursor(editor.document())
    new_anchor.setPosition(start_pos)
    new_anchor.setPosition(start_pos + len(replacement), QTextCursor.MoveMode.KeepAnchor)
    return new_anchor, replacement


def _populate_synonym_menu(
    menu: QMenu,
    editor,
    word: str,
    target_cursor: QTextCursor,
    groups: list[list[tuple[str, str]]],
) -> None:
    for idx, group in enumerate(groups):
        if idx > 0:
            menu.addSeparator()
        for clean, _display in group:
            act = QAction(clean, menu)
            act.triggered.connect(
                lambda _checked=False, s=clean: _replace_with_synonym(editor, target_cursor, word, s)
            )
            menu.addAction(act)


class ThesaurusDialog(QDialog):
    """Schwebendes, nicht-modales Synonym-Fenster mit Suche, Verlauf und Cursor-Folgen."""

    def __init__(self, ctx) -> None:
        super().__init__(ctx.window)
        self.ctx = ctx
        self._history: list[str] = []
        self._current_query: str = ""
        self._anchor_word: str = ""
        self._anchor_cursor: QTextCursor | None = None
        self._suppress_follow: bool = False

        self.setWindowTitle("OpenThesaurus — Synonyme")
        self.resize(410, 500)

        self._follow_timer = QTimer(self)
        self._follow_timer.setSingleShot(True)
        self._follow_timer.setInterval(350)
        self._follow_timer.timeout.connect(self._sync_from_cursor_if_changed)

        self._build_ui()
        self._load_config()

        # Sanft an den Editor hängen (reagiert nur, wenn Dialog sichtbar & Häkchen aktiv)
        self.ctx.editor.cursorPositionChanged.connect(self._on_editor_cursor_changed)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Suchzeile
        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        self.btn_back = QPushButton("←")
        self.btn_back.setToolTip("Zurück zum vorherigen Begriff")
        self.btn_back.setFixedWidth(32)
        self.btn_back.setEnabled(False)
        self.btn_back.clicked.connect(self._go_back)
        top_row.addWidget(self.btn_back)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Wort eingeben oder im Text anklicken…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.returnPressed.connect(self._on_manual_search)
        top_row.addWidget(self.search_edit, stretch=1)

        self.btn_search = QPushButton("Suchen")
        self.btn_search.clicked.connect(self._on_manual_search)
        top_row.addWidget(self.btn_search)

        self.btn_cursor = QPushButton("Am Cursor")
        self.btn_cursor.setToolTip("Wort unter dem Editor-Cursor übernehmen")
        self.btn_cursor.clicked.connect(self.load_from_cursor)
        top_row.addWidget(self.btn_cursor)

        layout.addLayout(top_row)

        # Status- / Trefferzeile
        info_row = QHBoxLayout()
        self.info_label = QLabel("Bereit — Doppelklick ersetzt im Editor.")
        self.info_label.setStyleSheet("font-size: 11px; color: #5C5850;")
        self.btn_download_ot = QPushButton("OpenThesaurus herunterladen…")
        self.btn_download_ot.clicked.connect(self._download_openthesaurus)
        self.btn_download_ot.setVisible(False)
        info_row.addWidget(self.info_label, stretch=1)
        info_row.addWidget(self.btn_download_ot)
        layout.addLayout(info_row)

        # Trefferliste (nach Bedeutungsgruppen gegliedert)
        self.list_widget = QListWidget()
        self.list_widget.itemSelectionChanged.connect(self._update_action_buttons)
        self.list_widget.itemActivated.connect(self._apply_selected_synonym)
        layout.addWidget(self.list_widget, stretch=1)

        # Aktionszeile
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self.btn_replace = QPushButton("Ersetzen / Einfügen")
        self.btn_replace.setEnabled(False)
        self.btn_replace.clicked.connect(self._apply_selected_synonym)
        btn_row.addWidget(self.btn_replace)

        self.btn_chain = QPushButton("Weiter nachschlagen →")
        self.btn_chain.setToolTip("Synonyme für den ausgewählten Treffer anzeigen")
        self.btn_chain.setEnabled(False)
        self.btn_chain.clicked.connect(self._lookup_selected_synonym)
        btn_row.addWidget(self.btn_chain)

        layout.addLayout(btn_row)

        # Fußzeile: Cursor folgen + Lizenzhinweis
        footer_row = QHBoxLayout()
        self.chk_follow = QCheckBox("Cursor folgen")
        self.chk_follow.setToolTip("Schlägt beim Klicken auf ein Wort im Editor automatisch dessen Synonyme nach.")
        self.chk_follow.toggled.connect(self._on_follow_toggled)
        footer_row.addWidget(self.chk_follow)

        footer_row.addStretch()

        lbl_credit = QLabel("Daten: OpenThesaurus (LGPL)")
        lbl_credit.setStyleSheet("font-size: 10px; color: #7A756B;")
        footer_row.addWidget(lbl_credit)

        layout.addLayout(footer_row)

    def _load_config(self) -> None:
        cfg = self.ctx.load_config() or {}
        follow = bool(cfg.get("follow_cursor", False))
        self.chk_follow.blockSignals(True)
        self.chk_follow.setChecked(follow)
        self.chk_follow.blockSignals(False)

    def _save_config(self) -> None:
        cfg = self.ctx.load_config() or {}
        cfg["follow_cursor"] = self.chk_follow.isChecked()
        self.ctx.save_config(cfg)

    def _on_follow_toggled(self, checked: bool) -> None:
        self._save_config()
        if checked:
            self.load_from_cursor()

    def _on_editor_cursor_changed(self) -> None:
        if self._suppress_follow or not self.isVisible() or not self.chk_follow.isChecked():
            return
        self._follow_timer.start()

    def _sync_from_cursor_if_changed(self) -> None:
        if self._suppress_follow or not self.isVisible() or not self.chk_follow.isChecked():
            return
        word, target_cursor = _extract_word_and_cursor(self.ctx.editor)
        if not word or target_cursor is None:
            return
        if word.casefold() == self._current_query.casefold():
            self._anchor_word = word
            self._anchor_cursor = QTextCursor(target_cursor)
            return
        self.open_for_word(word, target_cursor, record_history=False)

    def load_from_cursor(self) -> None:
        word, target_cursor = _extract_word_and_cursor(self.ctx.editor)
        if not word or target_cursor is None:
            self.info_label.setText("Kein Wort am Cursor — gib oben einfach einen Begriff ein.")
            self.search_edit.setFocus()
            return
        self.open_for_word(word, target_cursor, record_history=False)

    def open_for_word(
        self,
        word: str,
        target_cursor: QTextCursor | None = None,
        record_history: bool = False,
    ) -> None:
        cleaned = word.strip(_STRIP_PUNCT)
        if target_cursor is not None:
            self._anchor_word = cleaned
            self._anchor_cursor = QTextCursor(target_cursor)
        self._lookup_word(cleaned, record_history=record_history)

    def _on_manual_search(self) -> None:
        query = self.search_edit.text().strip(_STRIP_PUNCT)
        if not query:
            return
        # Freie Suche löst die Bindung an ein altes Cursor-Wort, falls es nicht übereinstimmt
        if query.casefold() != self._anchor_word.casefold():
            self._anchor_word = ""
            self._anchor_cursor = None
        self._lookup_word(query, record_history=True)

    def _lookup_selected_synonym(self) -> None:
        syn = self._selected_clean_synonym()
        if not syn:
            return
        # Anker bleibt bewusst auf dem ursprünglichen Editor-Wort, damit man nach dem
        # Weiterhangeln trotzdem das Ausgangswort im Text ersetzen kann!
        self._lookup_word(syn, record_history=True)

    def _go_back(self) -> None:
        if not self._history:
            return
        prev = self._history.pop()
        self.btn_back.setEnabled(bool(self._history))
        self._lookup_word(prev, record_history=False)

    def _lookup_word(self, word: str, record_history: bool) -> None:
        if record_history and self._current_query and self._current_query.casefold() != word.casefold():
            self._history.append(self._current_query)
            self.btn_back.setEnabled(True)

        self._current_query = word
        self.search_edit.setText(word)
        self.list_widget.clear()
        self._update_action_buttons()

        if not _THESAURUS.ensure_loaded():
            self.info_label.setText("openthesaurus.txt nicht gefunden — bitte herunterladen oder in dicts/ ablegen.")
            self.btn_download_ot.setVisible(True)
            return
        self.btn_download_ot.setVisible(False)

        groups, total_groups = _THESAURUS.lookup(word, max_groups=None, max_per_group=None)
        if not groups:
            self.info_label.setText(f"Keine Synonyme für „{word}“ gefunden.")
            return

        total_terms = sum(len(g) for g in groups)
        grp_lbl = "Bedeutungsgruppe" if total_groups == 1 else "Bedeutungsgruppen"
        self.info_label.setText(
            f"„{word}“ — {total_groups} {grp_lbl}, {total_terms} Synonyme (Doppelklick ersetzt)"
        )

        header_font = QFont()
        header_font.setBold(True)

        for idx, group in enumerate(groups, start=1):
            header = QListWidgetItem(f"Bedeutung {idx}")
            header.setFont(header_font)
            header.setFlags(Qt.ItemFlag.ItemIsEnabled)
            header.setBackground(QColor(225, 220, 208, 120))
            header.setForeground(QColor("#5C5850"))
            self.list_widget.addItem(header)

            for clean, display in group:
                item = QListWidgetItem(f"  {display}")
                item.setData(Qt.ItemDataRole.UserRole, clean)
                self.list_widget.addItem(item)

    def _download_openthesaurus(self) -> None:
        from ui.resource_downloader_dialog import ResourceDownloaderDialog

        win = getattr(self.ctx, "window", None)
        settings = getattr(win, "settings", None)
        theme = getattr(self.ctx, "theme", None)
        dlg = ResourceDownloaderDialog(
            settings,
            initial_category="openthesaurus",
            theme=theme,
            parent=self,
        )
        dlg.exec()
        if dlg.downloaded_files:
            _THESAURUS._loaded = False
            _THESAURUS._entries.clear()
            if _THESAURUS.ensure_loaded():
                self.btn_download_ot.setVisible(False)
                if self._current_query:
                    self._lookup_word(self._current_query, record_history=False)
                else:
                    self.info_label.setText("✓ OpenThesaurus geladen — gib ein Wort ein oder klicke „Am Cursor“.")

    def _selected_clean_synonym(self) -> str:
        item = self.list_widget.currentItem()
        if item is None:
            return ""
        data = item.data(Qt.ItemDataRole.UserRole)
        return str(data) if data else ""

    def _update_action_buttons(self) -> None:
        has_syn = bool(self._selected_clean_synonym())
        self.btn_replace.setEnabled(has_syn)
        self.btn_chain.setEnabled(has_syn)
        if self._anchor_cursor is not None and self._anchor_word:
            self.btn_replace.setText(f"„{self._anchor_word}“ ersetzen")
        else:
            self.btn_replace.setText("Am Cursor einfügen")

    def _apply_selected_synonym(self, *_args) -> None:
        syn = self._selected_clean_synonym()
        if not syn:
            return

        editor = self.ctx.editor
        self._suppress_follow = True
        try:
            # 1. Prüfen, ob unser gemerkter Anker im Editor noch auf das Ursprungswort zeigt
            if self._anchor_cursor is not None and self._anchor_word:
                current_text = self._anchor_cursor.selectedText().strip(_STRIP_PUNCT)
                if current_text.casefold() == self._anchor_word.casefold():
                    self._anchor_cursor, new_word = _replace_with_synonym(
                        editor, self._anchor_cursor, self._anchor_word, syn
                    )
                    self._anchor_word = new_word
                    self._update_action_buttons()
                    self.ctx.show_status(f"OpenThesaurus: Ersetzt durch „{new_word}“.")
                    return

            # 2. Falls frei gesucht: Prüfen, ob am aktuellen Cursor etwas markiert ist
            cur = editor.textCursor()
            if cur.hasSelection():
                orig = cur.selectedText().replace("\u2029", " ").strip(_STRIP_PUNCT)
                self._anchor_cursor, new_word = _replace_with_synonym(editor, cur, orig, syn)
                self._anchor_word = new_word
                self._update_action_buttons()
                self.ctx.show_status(f"OpenThesaurus: Ersetzt durch „{new_word}“.")
                return

            # 3. Sonst sauber an der aktuellen Cursor-Position einfügen
            cur.beginEditBlock()
            start_pos = cur.position()
            cur.insertText(syn)
            cur.endEditBlock()
            editor.setTextCursor(cur)
            editor.setFocus()

            new_anchor = QTextCursor(editor.document())
            new_anchor.setPosition(start_pos)
            new_anchor.setPosition(start_pos + len(syn), QTextCursor.MoveMode.KeepAnchor)
            self._anchor_cursor = new_anchor
            self._anchor_word = syn
            self._update_action_buttons()
            self.ctx.show_status(f"OpenThesaurus: „{syn}“ eingefügt.")
        finally:
            QTimer.singleShot(50, self._release_follow_guard)

    def _release_follow_guard(self) -> None:
        self._suppress_follow = False

    def closeEvent(self, event) -> None:
        self._follow_timer.stop()
        self._save_config()
        super().closeEvent(event)


def register(ctx) -> None:
    """Einstiegspunkt des OpenThesaurus-Plugins."""
    dialog_ref: list[ThesaurusDialog | None] = [None]

    def open_thesaurus_window(
        word: str | None = None,
        target_cursor: QTextCursor | None = None,
    ) -> None:
        dlg = dialog_ref[0]
        if dlg is None:
            dlg = ThesaurusDialog(ctx)
            dialog_ref[0] = dlg

        if word:
            dlg.open_for_word(word, target_cursor, record_history=False)
        else:
            dlg.load_from_cursor()

        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def on_context_menu(menu: QMenu, editor) -> None:
        word, target_cursor = _extract_word_and_cursor(editor)
        if not word or target_cursor is None:
            return

        if not _THESAURUS.ensure_loaded():
            info = QAction("OpenThesaurus: openthesaurus.txt fehlt in assets/dicts/", menu)
            info.setEnabled(False)
            menu.addAction(info)
            return

        groups, total_groups = _THESAURUS.lookup(word, max_groups=4, max_per_group=8)
        if not groups:
            sub = menu.addMenu(f"Synonyme für „{word}“")
            empty = QAction("Keine direkten Treffer", sub)
            empty.setEnabled(False)
            sub.addAction(empty)
            sub.addSeparator()
            act_win = QAction("Synonym-Fenster öffnen…", sub)
            act_win.triggered.connect(
                lambda _checked=False, w=word, c=QTextCursor(target_cursor): open_thesaurus_window(w, c)
            )
            sub.addAction(act_win)
            return

        sub = menu.addMenu(f"Synonyme für „{word}“")
        _populate_synonym_menu(sub, editor, word, target_cursor, groups)
        sub.addSeparator()
        more_label = (
            f"Alle Synonyme im Fenster… ({total_groups} Gruppen)"
            if total_groups > len(groups)
            else "Im Synonym-Fenster öffnen…"
        )
        act_all = QAction(more_label, sub)
        act_all.triggered.connect(
            lambda _checked=False, w=word, c=QTextCursor(target_cursor): open_thesaurus_window(w, c)
        )
        sub.addAction(act_all)

    def show_synonyms_popup() -> None:
        def _exec_popup() -> None:
            editor = ctx.editor
            editor.setFocus()
            word, target_cursor = _extract_word_and_cursor(editor)
            if not word or target_cursor is None:
                ctx.show_status("OpenThesaurus: Kein Wort am Cursor — öffne Synonym-Fenster.")
                open_thesaurus_window()
                return

            if not _THESAURUS.ensure_loaded():
                ctx.show_status("OpenThesaurus: assets/dicts/openthesaurus.txt nicht gefunden.", 5000)
                return

            groups, total_groups = _THESAURUS.lookup(word, max_groups=4, max_per_group=8)
            popup = QMenu(editor)
            header = QAction(f"Synonyme für „{word}“", popup)
            header.setEnabled(False)
            popup.addAction(header)
            popup.addSeparator()

            if groups:
                _populate_synonym_menu(popup, editor, word, target_cursor, groups)
                popup.addSeparator()
                more_label = (
                    f"Alle Synonyme im Fenster… ({total_groups} Gruppen)"
                    if total_groups > len(groups)
                    else "Im Synonym-Fenster öffnen…"
                )
            else:
                empty = QAction("Keine direkten Treffer", popup)
                empty.setEnabled(False)
                popup.addAction(empty)
                popup.addSeparator()
                more_label = "Im Synonym-Fenster suchen…"

            act_all = QAction(more_label, popup)
            act_all.triggered.connect(
                lambda _checked=False, w=word, c=QTextCursor(target_cursor): open_thesaurus_window(w, c)
            )
            popup.addAction(act_all)

            rect = editor.cursorRect()
            popup.exec(editor.viewport().mapToGlobal(rect.bottomLeft()))

        QTimer.singleShot(0, _exec_popup)

    def on_unload() -> None:
        dlg = dialog_ref[0]
        if dlg is not None:
            dlg.close()
            dlg.deleteLater()
            dialog_ref[0] = None

    ctx.on_unload(on_unload)
    ctx.add_context_menu_hook(on_context_menu)
    ctx.add_command(
        title="Synonyme am Cursor (Schnellmenü)",
        callback=show_synonyms_popup,
        shortcut="Ctrl+Alt+Y",
        keywords="synonym thesaurus openthesaurus wort ersetzen schnellmenü",
        menu_label="OpenThesaurus: Schnellmenü am Cursor",
    )
    ctx.add_command(
        title="OpenThesaurus: Synonym-Fenster öffnen…",
        callback=lambda: open_thesaurus_window(),
        shortcut="Ctrl+Shift+Y",
        keywords="synonym thesaurus openthesaurus fenster suchen",
        menu_label="OpenThesaurus: Synonym-Fenster…",
    )