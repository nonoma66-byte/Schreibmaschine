from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.timeline import TRACK_PRESETS, ProjectTimeline, TimelineEvent
from ui.bib_dialog import parse_bib_entries


class TimelineDialog(QDialog):
    """Arbeitsfenster für die Projekt-Zeitschiene (Liste + Spuren-Matrix + Kapitelsprung + BibTeX-Auswahl)."""

    chapterJumpRequested = Signal(str)     # Dateiname in manuskript/ (z. B. "01_kapitel_eins.dj")
    timelineInsertRequested = Signal(str)  # Djot-Zeittafel am Cursor einfügen

    def __init__(
        self,
        project_root: Path,
        chapters: list[str] | None = None,
        lexicon_terms: list[str] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.project_root = project_root
        self.chapters = list(chapters or [])
        self.lexicon_terms = list(lexicon_terms or [])
        self.timeline = ProjectTimeline.load(project_root / "zeitschiene.yaml")
        self._current_event_id: str | None = None

        self.setWindowTitle("Zeitschiene & Handlungsverlauf")
        self.resize(1260, 700)
        self.setMinimumWidth(1100)

        self._build_ui()
        #self._apply_styles()
        self._populate_bib_sources()
        self._refresh_tracks()
        self._render_views()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # --- Obere Filter- & Aktionsleiste ---
        top = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Nach Datum, Figur, Ort, Ereignis oder Quelle suchen…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._render_views)

        self.track_filter = QComboBox()
        self.track_filter.setMinimumWidth(155)
        self.track_filter.currentIndexChanged.connect(self._render_views)

        self.preset_combo = QComboBox()
        self.preset_combo.addItem("Spur-Vorlage…", userData="")
        for name in TRACK_PRESETS:
            self.preset_combo.addItem(name, userData=name)
        self.preset_combo.currentIndexChanged.connect(self._apply_track_preset)

        btn_new = QPushButton("+ Neues Ereignis")
        btn_new.clicked.connect(self._start_new_event)

        top.addWidget(self.search_edit, stretch=2)
        top.addWidget(QLabel("Spur:"))
        top.addWidget(self.track_filter)
        top.addWidget(self.preset_combo)
        top.addWidget(btn_new)
        root.addLayout(top)

        # --- Hauptbereich: Links Ansichten (Liste / Matrix), Rechts scrollbares Formular ---
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.view_tabs = QTabWidget()

        # Tab 1: Chronologische Liste
        self.list_table = QTableWidget(0, 5)
        self.list_table.setHorizontalHeaderLabels(["Datum", "Ereignis", "Spur", "Ort / Figuren", "Kapitel"])
        self.list_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.list_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.list_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.list_table.setAlternatingRowColors(True)
        self.list_table.itemSelectionChanged.connect(self._on_list_selection_changed)
        self.list_table.cellDoubleClicked.connect(self._on_list_double_clicked)
        self.view_tabs.addTab(self.list_table, "Chronologische Liste")

        # Tab 2: Spuren-Matrix (Swimlanes)
        self.matrix_table = QTableWidget(0, 1)
        self.matrix_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.matrix_table.setAlternatingRowColors(True)
        self.matrix_table.setWordWrap(True)
        self.matrix_table.cellClicked.connect(self._on_matrix_clicked)
        self.matrix_table.cellDoubleClicked.connect(self._on_matrix_double_clicked)
        self.view_tabs.addTab(self.matrix_table, "Spuren-Matrix (Synchronopse)")

        splitter.addWidget(self.view_tabs)

        # Rechts: Bearbeitungsformular in QScrollArea + feste Speicher-Leiste darunter
        right_panel = QWidget()
        right_panel.setMinimumWidth(420)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(6, 0, 0, 0)
        right_layout.setSpacing(6)

        self.lbl_form_head = QLabel("✦ Neues Ereignis anlegen")
        self.lbl_form_head.setStyleSheet(
            "font-weight: bold; font-size: 13px; color: #2E5A36; padding: 2px 0;"
        )
        right_layout.addWidget(self.lbl_form_head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        editor_box = QWidget()
        ef_layout = QVBoxLayout(editor_box)
        ef_layout.setContentsMargins(2, 2, 6, 2)
        ef_layout.setSpacing(6)

        form = QFormLayout()
        form.setSpacing(6)

        self.edit_date = QLineEdit()
        self.edit_date.setPlaceholderText("z. B. 22.10.1878 oder Tag 3, Abend")

        self.edit_sort = QLineEdit()
        self.edit_sort.setPlaceholderText("z. B. 1878-10-22 oder 0003.2")

        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("Was passiert? (Pflichtfeld)")

        self.edit_track = QComboBox()
        self.edit_track.setEditable(True)
        self.edit_track.setToolTip("Bestehende Spur wählen oder neue direkt eintippen")

        self.edit_location = QLineEdit()
        self.edit_location.setPlaceholderText("Ort (z. B. Spessart, Hafen)")

        self.edit_chars = QLineEdit()
        self.edit_chars.setPlaceholderText("Figuren / Personen, kommagetrennt")

        # Schnell-Auswahl aus Projektlexikon
        lex_row = QHBoxLayout()
        self.lex_combo = QComboBox()
        self.lex_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.lex_combo.setMinimumContentsLength(14)
        self.lex_combo.addItem("— Aus Lexikon übernehmen —", userData="")
        for term in sorted(set(self.lexicon_terms), key=str.casefold):
            self.lex_combo.addItem(term, userData=term)
        btn_add_char = QPushButton("+ Figur")
        btn_add_char.setToolTip("Gewählten Lexikon-Begriff zu Figuren hinzufügen")
        btn_add_char.clicked.connect(self._add_lex_as_char)
        btn_set_loc = QPushButton("Als Ort")
        btn_set_loc.setToolTip("Gewählten Lexikon-Begriff als Ort setzen")
        btn_set_loc.clicked.connect(self._set_lex_as_loc)
        lex_row.addWidget(self.lex_combo, stretch=1)
        lex_row.addWidget(btn_add_char)
        lex_row.addWidget(btn_set_loc)

        # Kapitel-Verknüpfung (für den Kapitelsprung)
        chap_row = QHBoxLayout()
        self.edit_chapter = QComboBox()
        self.edit_chapter.addItem("— Kein Kapitel verknüpft —", userData="")
        for ch in self.chapters:
            self.edit_chapter.addItem(ch, userData=ch)
        self.btn_jump_chapter = QPushButton("Öffnen ↗")
        self.btn_jump_chapter.setToolTip("Verknüpftes Kapitel direkt im Editor öffnen")
        self.btn_jump_chapter.clicked.connect(self._jump_to_selected_chapter)
        chap_row.addWidget(self.edit_chapter, stretch=1)
        chap_row.addWidget(self.btn_jump_chapter)

        # Quelle (.bib): Aufklappbares Auswahlfeld aus literatur.bib + freie Eingabe
        self.edit_source = QComboBox()
        self.edit_source.setEditable(True)
        self.edit_source.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.edit_source.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.edit_source.setMinimumContentsLength(18)
        self.edit_source.lineEdit().setPlaceholderText("Quelle aus literatur.bib wählen oder Key eintippen")

        form.addRow("Anzeigedatum:", self.edit_date)
        form.addRow("Sortierschlüssel:", self.edit_sort)
        form.addRow("Ereignis:", self.edit_title)
        form.addRow("Spur:", self.edit_track)
        form.addRow("Ort:", self.edit_location)
        form.addRow("Figuren:", self.edit_chars)
        form.addRow("Lexikon:", lex_row)
        form.addRow("Kapitel:", chap_row)
        form.addRow("Quelle (.bib):", self.edit_source)
        ef_layout.addLayout(form)

        ef_layout.addWidget(QLabel("Notizen / Details:"))
        self.edit_notes = QPlainTextEdit()
        self.edit_notes.setFixedHeight(85)
        self.edit_notes.setPlaceholderText("Hintergründe, Reisezeiten, offene Fragen…")
        ef_layout.addWidget(self.edit_notes)
        ef_layout.addStretch()

        scroll.setWidget(editor_box)
        right_layout.addWidget(scroll, stretch=1)

        # Immer sichtbare Aktionsleiste unter dem Scrollbereich
        act_row = QHBoxLayout()
        self.btn_save = QPushButton("Ereignis speichern")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save_event)
        self.btn_del = QPushButton("Löschen")
        self.btn_del.clicked.connect(self._delete_event)
        act_row.addWidget(self.btn_save, stretch=1)
        act_row.addWidget(self.btn_del)
        right_layout.addLayout(act_row)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([780, 440])
        root.addWidget(splitter, stretch=1)

        # --- Untere Leiste ---
        bottom = QHBoxLayout()
        self.lbl_count = QLabel("0 Ereignisse")
        btn_export = QPushButton("Als Djot-Zeittafel einfügen")
        btn_export.setToolTip("Fügt die gefilterte Zeittafel als Djot-Tabelle am Cursor ein")
        btn_export.clicked.connect(self._emit_djot_table)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)

        bottom.addWidget(self.lbl_count)
        bottom.addStretch()
        bottom.addWidget(btn_export)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    # ------------------------------------------------------------------
    # BibTeX-Quellen, Spuren & Ansichten aktualisieren
    # ------------------------------------------------------------------
    def _populate_bib_sources(self):
        self.edit_source.clear()
        bib_path = self.project_root / "literatur.bib"
        entries = parse_bib_entries(bib_path) if bib_path.exists() else []
        if entries:
            self.edit_source.addItem(f"— Quelle aus literatur.bib wählen ({len(entries)}) —", userData="")
        else:
            self.edit_source.addItem("— Keine literatur.bib im Projekt —", userData="")

        for entry in entries:
            key = entry.get("key", "").strip()
            if not key:
                continue
            author = entry.get("author", "").strip()
            year = entry.get("year", "").strip()
            title = entry.get("title", "").strip()
            meta = " ".join(p for p in (author, f"({year})" if year else "") if p)
            label = f"@{key}"
            if meta or title:
                short_title = (title[:38] + "…") if len(title) > 39 else title
                detail = ": ".join(p for p in (meta, short_title) if p)
                label = f"@{key} — {detail}"
            self.edit_source.addItem(label, userData=key)
        self.edit_source.setCurrentIndex(0)

    def _current_source_key(self) -> str:
        text = self.edit_source.currentText().strip()
        if not text or text.startswith("—"):
            return ""
        idx = self.edit_source.currentIndex()
        if idx >= 0 and self.edit_source.itemText(idx) == text:
            data = str(self.edit_source.itemData(idx) or "").strip()
            if data:
                return data
        first_part = text.split("—", 1)[0].strip().split()[0]
        return first_part.lstrip("@").strip()

    def _set_source_key(self, key: str):
        clean = key.strip().lstrip("@")
        if not clean:
            self.edit_source.setCurrentIndex(0)
            return
        idx = self.edit_source.findData(clean)
        if idx >= 0:
            self.edit_source.setCurrentIndex(idx)
        else:
            self.edit_source.setEditText(clean)

    def _refresh_tracks(self, keep_edit_track: str | None = None):
        cur_filter = str(self.track_filter.currentData() or "")
        cur_edit = keep_edit_track if keep_edit_track is not None else self.edit_track.currentText().strip()

        self.track_filter.blockSignals(True)
        self.track_filter.clear()
        self.track_filter.addItem("Alle Spuren", userData="")
        for tr in self.timeline.tracks:
            self.track_filter.addItem(tr, userData=tr)
        idx_f = self.track_filter.findData(cur_filter)
        self.track_filter.setCurrentIndex(idx_f if idx_f >= 0 else 0)
        self.track_filter.blockSignals(False)

        self.edit_track.blockSignals(True)
        self.edit_track.clear()
        for tr in self.timeline.tracks:
            self.edit_track.addItem(tr)
        if cur_edit:
            idx_e = self.edit_track.findText(cur_edit)
            if idx_e >= 0:
                self.edit_track.setCurrentIndex(idx_e)
            else:
                self.edit_track.setEditText(cur_edit)
        self.edit_track.blockSignals(False)

    def _apply_track_preset(self):
        name = str(self.preset_combo.currentData() or "")
        preset = TRACK_PRESETS.get(name)
        if not preset:
            return
        for tr in preset:
            self.timeline.ensure_track(tr)
        self.timeline.save()
        self._refresh_tracks()
        self._render_views()
        self.preset_combo.setCurrentIndex(0)

    def _filtered_events(self) -> list[TimelineEvent]:
        q = self.search_edit.text()
        tr_filter = str(self.track_filter.currentData() or "")
        return [e for e in self.timeline.events if e.matches(q, tr_filter)]

    def _render_views(self):
        events = self._filtered_events()
        self.lbl_count.setText(f"{len(events)} von {len(self.timeline.events)} Ereignissen")

        # 1. Chronologische Liste
        self.list_table.blockSignals(True)
        self.list_table.setRowCount(len(events))
        selected_row = -1
        for r, ev in enumerate(events):
            who_where = " · ".join(p for p in [ev.location, ", ".join(ev.characters)] if p)
            vals = [ev.date_label or ev.sort_key, ev.title, ev.track, who_where, ev.chapter]
            for c, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setData(Qt.ItemDataRole.UserRole, ev)
                self.list_table.setItem(r, c, item)
            if self._current_event_id and ev.event_id == self._current_event_id:
                selected_row = r
        if selected_row >= 0:
            self.list_table.selectRow(selected_row)
        self.list_table.blockSignals(False)

        # 2. Spuren-Matrix (Swimlanes)
        tracks = list(self.timeline.tracks)
        self.matrix_table.clear()
        self.matrix_table.setColumnCount(1 + len(tracks))
        self.matrix_table.setHorizontalHeaderLabels(["Datum"] + tracks)
        self.matrix_table.setRowCount(len(events))
        self.matrix_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.matrix_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)

        for r, ev in enumerate(events):
            d_item = QTableWidgetItem(ev.date_label or ev.sort_key)
            d_item.setData(Qt.ItemDataRole.UserRole, ev)
            self.matrix_table.setItem(r, 0, d_item)

            if ev.track in tracks:
                col = 1 + tracks.index(ev.track)
                cell_text = ev.title
                if ev.location:
                    cell_text += f"\n({ev.location})"
                e_item = QTableWidgetItem(cell_text)
                e_item.setData(Qt.ItemDataRole.UserRole, ev)
                self.matrix_table.setItem(r, col, e_item)
        self.matrix_table.resizeRowsToContents()

    # ------------------------------------------------------------------
    # Auswahl, Bearbeiten, Speichern & Kapitelsprung
    # ------------------------------------------------------------------
    def _load_event_into_form(self, ev: TimelineEvent):
        self._current_event_id = ev.event_id
        self.lbl_form_head.setText(f"✎ Bearbeiten: {ev.title[:32]}")
        self.lbl_form_head.setStyleSheet("font-weight: bold; font-size: 13px; color: #2B2A27; padding: 2px 0;")
        self.edit_date.setText(ev.date_label)
        self.edit_sort.setText(ev.sort_key)
        self.edit_title.setText(ev.title)
        idx_t = self.edit_track.findText(ev.track)
        if idx_t >= 0:
            self.edit_track.setCurrentIndex(idx_t)
        else:
            self.edit_track.setEditText(ev.track)
        self.edit_location.setText(ev.location)
        self.edit_chars.setText(", ".join(ev.characters))
        idx_c = self.edit_chapter.findData(ev.chapter)
        self.edit_chapter.setCurrentIndex(idx_c if idx_c >= 0 else 0)
        self._set_source_key(ev.source_key)
        self.edit_notes.setPlainText(ev.notes)

    def _start_new_event(self):
        self._current_event_id = None
        self.lbl_form_head.setText("✦ Neues Ereignis (rechts ausfüllen & speichern)")
        self.lbl_form_head.setStyleSheet("font-weight: bold; font-size: 13px; color: #2E5A36; padding: 2px 0;")
        self.list_table.clearSelection()
        self.edit_date.clear()
        self.edit_sort.clear()
        self.edit_title.clear()
        self.edit_location.clear()
        self.edit_chars.clear()
        self.edit_chapter.setCurrentIndex(0)
        self._set_source_key("")
        self.edit_notes.clear()
        self.edit_date.setFocus()

    def _on_list_selection_changed(self):
        row = self.list_table.currentRow()
        if row < 0:
            return
        item = self.list_table.item(row, 0)
        if item and isinstance(item.data(Qt.ItemDataRole.UserRole), TimelineEvent):
            self._load_event_into_form(item.data(Qt.ItemDataRole.UserRole))

    def _on_list_double_clicked(self, row: int, _col: int):
        item = self.list_table.item(row, 0)
        if item and isinstance(item.data(Qt.ItemDataRole.UserRole), TimelineEvent):
            ev: TimelineEvent = item.data(Qt.ItemDataRole.UserRole)
            if ev.chapter:
                self.chapterJumpRequested.emit(ev.chapter)

    def _on_matrix_clicked(self, row: int, col: int):
        item = self.matrix_table.item(row, col) or self.matrix_table.item(row, 0)
        if item and isinstance(item.data(Qt.ItemDataRole.UserRole), TimelineEvent):
            self._load_event_into_form(item.data(Qt.ItemDataRole.UserRole))

    def _on_matrix_double_clicked(self, row: int, col: int):
        item = self.matrix_table.item(row, col) or self.matrix_table.item(row, 0)
        if item and isinstance(item.data(Qt.ItemDataRole.UserRole), TimelineEvent):
            ev: TimelineEvent = item.data(Qt.ItemDataRole.UserRole)
            if ev.chapter:
                self.chapterJumpRequested.emit(ev.chapter)

    def _add_lex_as_char(self):
        term = str(self.lex_combo.currentData() or "").strip()
        if not term:
            return
        existing = [c.strip() for c in self.edit_chars.text().split(",") if c.strip()]
        if term not in existing:
            existing.append(term)
            self.edit_chars.setText(", ".join(existing))

    def _set_lex_as_loc(self):
        term = str(self.lex_combo.currentData() or "").strip()
        if term:
            self.edit_location.setText(term)

    def _jump_to_selected_chapter(self):
        chap = str(self.edit_chapter.currentData() or "").strip()
        if not chap:
            QMessageBox.information(self, "Kapitelsprung", "Für dieses Ereignis ist noch kein Kapitel verknüpft.")
            return
        self.chapterJumpRequested.emit(chap)

    def _save_event(self) -> bool:
        title = self.edit_title.text().strip()
        if not title:
            QMessageBox.information(self, "Zeitschiene", "Bitte gib mindestens eine Ereignis-Beschreibung ein.")
            self.edit_title.setFocus()
            return False

        date_lbl = self.edit_date.text().strip()
        sort_key = self.edit_sort.text().strip() or date_lbl
        chars = [c.strip() for c in self.edit_chars.text().split(",") if c.strip()]

        ev = TimelineEvent(
            date_label=date_lbl,
            sort_key=sort_key,
            title=title,
            track=self.edit_track.currentText().strip() or "Haupthandlung",
            location=self.edit_location.text().strip(),
            characters=chars,
            chapter=str(self.edit_chapter.currentData() or "").strip(),
            source_key=self._current_source_key(),
            notes=self.edit_notes.toPlainText().strip(),
        )
        if self._current_event_id:
            ev.event_id = self._current_event_id

        try:
            self.timeline.upsert(ev)
        except Exception as exc:
            QMessageBox.critical(self, "Speichern fehlgeschlagen", f"Ereignis konnte nicht gespeichert werden:\n{exc}")
            return False

        self._current_event_id = ev.event_id
        self._refresh_tracks(keep_edit_track=ev.track)

        active_track = str(self.track_filter.currentData() or "")
        if active_track and active_track != ev.track:
            self.track_filter.setCurrentIndex(0)
        if self.search_edit.text().strip() and not ev.matches(self.search_edit.text()):
            self.search_edit.clear()

        self._render_views()
        self.lbl_count.setText(f"✓ Gespeichert: „{ev.title}“ ({len(self.timeline.events)} Ereignisse)")
        return True

    def _delete_event(self):
        if not self._current_event_id:
            return
        self.timeline.remove(self._current_event_id)
        self._start_new_event()
        self._render_views()

    def _emit_djot_table(self):
        if self.edit_title.text().strip() and self._current_event_id is None:
            self._save_event()

        tr_filter = str(self.track_filter.currentData() or "")
        djot = self.timeline.render_djot_table(heading="Zeittafel", track_filter=tr_filter)
        if not djot:
            QMessageBox.information(self, "Zeittafel", "Es sind noch keine Ereignisse vorhanden.")
            return
        self.timelineInsertRequested.emit(djot)
        self.accept()

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog { background-color: #EFECE2; color: #2B2A27; }
            QScrollArea { background-color: transparent; }
            QLineEdit, QPlainTextEdit, QComboBox, QTableWidget {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #D2C8B2;
                border-radius: 4px;
                padding: 3px 6px;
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
        """)