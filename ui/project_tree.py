from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.document import DjotDocument
from core.project import BookProject
from core.themes import BUILTIN_THEMES, Theme

ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_SECTION = Qt.ItemDataRole.UserRole + 1  # "chapters" oder "notes"


class _ReorderTreeWidget(QTreeWidget):
    """QTreeWidget mit sauberem Drag-and-Drop innerhalb von Manuskript / Notizen."""

    orderChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def dropEvent(self, event: QDropEvent):
        dragged = self.currentItem()
        if dragged is None or dragged.parent() is None:
            event.ignore()
            return

        source_parent = dragged.parent()
        target_item = self.itemAt(event.position().toPoint())

        if target_item is not None:
            target_parent = target_item if target_item.parent() is None else target_item.parent()
            if target_parent is not source_parent:
                event.ignore()
                return

        super().dropEvent(event)
        self.orderChanged.emit()


class ProjectTreePanel(QWidget):
    """Versteckbare Projekt-Seitenleiste mit Kapitelbaum, Tag-Filter und YAML-Metadaten (inkl. Brief)."""

    fileSelected = Signal(Path)
    metadataChanged = Signal(str, str, list)  # titel, status, tags
    letterMetadataChanged = Signal(dict)      # empfaenger_*, betreff, datum, aktenzeichen
    sourcesRequested = Signal()               # Klick auf den Quellen-Button

    def __init__(self, parent=None):
        super().__init__(parent)
        self.project: BookProject | None = None
        self._active_path: Path | None = None
        self._loading_meta = False

        self.setMinimumWidth(230)
        self.setMaximumWidth(360)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._build_ui()
        self.apply_theme(BUILTIN_THEMES["papier"])

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 10)
        layout.setSpacing(8)

        # Projekttitel + Gesamtwortzahl
        self.title_label = QLabel("Kein Projekt geöffnet")
        self.title_label.setObjectName("projectTitle")
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        self.total_words_label = QLabel("")
        self.total_words_label.setObjectName("projectSubtitle")
        layout.addWidget(self.total_words_label)

        # Tag-Filter
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        filter_row.addWidget(QLabel("Tag:"))
        self.tag_filter = QComboBox()
        self.tag_filter.addItem("Alle anzeigen", userData="")
        self.tag_filter.currentIndexChanged.connect(self.refresh_tree)
        filter_row.addWidget(self.tag_filter, stretch=1)
        layout.addLayout(filter_row)

        # Kapitel- und Notizbaum
        self.tree = _ReorderTreeWidget()
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.orderChanged.connect(self._on_order_changed)
        layout.addWidget(self.tree, stretch=1)

        # Buttons: + Kapitel / + Notiz / Quellen
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        self.btn_add_chapter = QPushButton("+ Kapitel")
        self.btn_add_chapter.clicked.connect(lambda: self._add_file(is_note=False))
        self.btn_add_note = QPushButton("+ Notiz")
        self.btn_add_note.clicked.connect(lambda: self._add_file(is_note=True))
        self.btn_sources = QPushButton("📚 Quellen")
        self.btn_sources.setToolTip("Quellensammlung & Literaturverzeichnis (.bib) öffnen")
        self.btn_sources.clicked.connect(self.sourcesRequested.emit)

        btn_row.addWidget(self.btn_add_chapter)
        btn_row.addWidget(self.btn_add_note)
        btn_row.addWidget(self.btn_sources)
        layout.addLayout(btn_row)

        # Trennlinie + kompakter YAML-Metadaten-Editor für die aktive Datei
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("divider")
        layout.addWidget(line)

        meta_header = QLabel("Dokument-Metadaten (YAML)")
        meta_header.setObjectName("metaHeader")
        layout.addWidget(meta_header)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(5)

        self.meta_title = QLineEdit()
        self.meta_title.setPlaceholderText("Kapiteltitel")
        self.meta_title.editingFinished.connect(self._emit_metadata)

        self.meta_status = QComboBox()
        self.meta_status.setEditable(True)
        self.meta_status.addItems(["entwurf", "überarbeitung", "lektorat", "fertig"])
        self.meta_status.currentTextChanged.connect(self._emit_metadata)

        self.meta_tags = QLineEdit()
        self.meta_tags.setPlaceholderText("z. B. spannung, brief")
        self.meta_tags.editingFinished.connect(self._emit_metadata)

        form.addRow("Titel:", self.meta_title)
        form.addRow("Status:", self.meta_status)
        form.addRow("Tags:", self.meta_tags)
        layout.addLayout(form)

        # Einklappbarer Abschnitt für Brief-Metadaten
        self.btn_toggle_letter = QPushButton("▸ Brief-Metadaten")
        self.btn_toggle_letter.setObjectName("letterToggleBtn")
        self.btn_toggle_letter.setCheckable(True)
        self.btn_toggle_letter.setChecked(False)
        self.btn_toggle_letter.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_letter.toggled.connect(self._on_toggle_letter_meta)
        layout.addWidget(self.btn_toggle_letter)

        self.letter_meta_scroll = QScrollArea()
        self.letter_meta_scroll.setObjectName("letterMetaScroll")
        self.letter_meta_scroll.setWidgetResizable(True)
        self.letter_meta_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.letter_meta_scroll.setMaximumHeight(215)
        self.letter_meta_scroll.setVisible(False)
        self.letter_meta_scroll.viewport().setObjectName("letterMetaViewport")
        self.letter_meta_scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        letter_container = QWidget()
        letter_container.setObjectName("letterContainer")
        letter_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        letter_form = QFormLayout(letter_container)
        letter_form.setContentsMargins(2, 4, 2, 2)
        letter_form.setSpacing(4)

        self.meta_rec_name = QLineEdit()
        self.meta_rec_name.setPlaceholderText("Firma / Name")
        self.meta_rec_street = QLineEdit()
        self.meta_rec_street.setPlaceholderText("Straße Hausnummer")
        self.meta_rec_city = QLineEdit()
        self.meta_rec_city.setPlaceholderText("PLZ Stadt")
        self.meta_rec_country = QLineEdit()
        self.meta_rec_country.setPlaceholderText("optional (Ausland)")
        self.meta_subject = QLineEdit()
        self.meta_subject.setPlaceholderText("Betreffzeile")
        self.meta_date = QLineEdit()
        self.meta_date.setPlaceholderText("TT.MM.JJJJ")
        self.meta_ref = QLineEdit()
        self.meta_ref.setPlaceholderText("optional")

        for field in (
            self.meta_rec_name,
            self.meta_rec_street,
            self.meta_rec_city,
            self.meta_rec_country,
            self.meta_subject,
            self.meta_date,
            self.meta_ref,
        ):
            field.editingFinished.connect(self._emit_letter_metadata)

        letter_form.addRow("Empfänger:", self.meta_rec_name)
        letter_form.addRow("Straße:", self.meta_rec_street)
        letter_form.addRow("PLZ / Ort:", self.meta_rec_city)
        letter_form.addRow("Land:", self.meta_rec_country)
        letter_form.addRow("Betreff:", self.meta_subject)
        letter_form.addRow("Datum:", self.meta_date)
        letter_form.addRow("Zeichen:", self.meta_ref)

        self.letter_meta_scroll.setWidget(letter_container)
        layout.addWidget(self.letter_meta_scroll)

        self._set_controls_enabled(False)

    def _on_toggle_letter_meta(self, checked: bool):
        self.letter_meta_scroll.setVisible(checked)
        self.btn_toggle_letter.setText("▾ Brief-Metadaten" if checked else "▸ Brief-Metadaten")

    def apply_theme(self, theme: Theme):
        self.setStyleSheet(f"""
            ProjectTreePanel {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border-right: 1px solid {theme.toolbar_border};
            }}
            QLabel {{
                color: {theme.toolbar_fg};
            }}
            QLabel#projectTitle {{
                color: {theme.toolbar_fg};
                font-size: 14px;
                font-weight: bold;
            }}
            QLabel#projectSubtitle {{
                color: {theme.comment_fg};
                font-size: 11px;
            }}
            QLabel#metaHeader {{
                color: {theme.comment_fg};
                font-size: 11px;
                font-weight: bold;
            }}
            QFrame#divider {{
                color: {theme.toolbar_border};
                background-color: {theme.toolbar_border};
                max-height: 1px;
            }}
            QTreeWidget {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px;
                font-size: 12px;
            }}
            QTreeWidget::item {{
                padding: 4px 2px;
            }}
            QTreeWidget::item:selected {{
                background-color: {theme.button_checked};
                color: {theme.toolbar_fg};
                border-radius: 3px;
            }}
            QPushButton {{
                background-color: {theme.button_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }}
            QPushButton:hover {{ background-color: {theme.button_hover}; }}
            QPushButton:checked {{ background-color: {theme.button_checked}; }}
            QPushButton#letterToggleBtn {{
                text-align: left;
                font-size: 11.5px;
                font-weight: bold;
                padding: 4px 6px;
            }}
            QLineEdit, QComboBox {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 3px;
                padding: 2px 6px;
                font-size: 12px;
            }}
            QLineEdit:disabled, QComboBox:disabled {{
                background-color: {theme.desk_bg};
                color: {theme.comment_fg};
            }}
            QScrollArea#letterMetaScroll,
            QWidget#letterMetaViewport,
            QWidget#letterContainer {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border: none;
            }}
        """)

    def _set_controls_enabled(self, enabled: bool):
        self.tag_filter.setEnabled(enabled)
        self.btn_add_chapter.setEnabled(enabled)
        self.btn_add_note.setEnabled(enabled)
        self.btn_sources.setEnabled(enabled)

    def set_project(self, project: BookProject | None):
        self.project = project
        self._set_controls_enabled(project is not None)
        if project is None:
            self.title_label.setText("Kein Projekt geöffnet")
            self.total_words_label.setText("")
            self.tree.clear()
            return

        self.title_label.setText(project.title)
        self.refresh_tag_filter()
        self.refresh_tree()

    def refresh_tag_filter(self):
        if not self.project:
            return
        current = self.tag_filter.currentData() or ""
        self.tag_filter.blockSignals(True)
        self.tag_filter.clear()
        self.tag_filter.addItem("Alle anzeigen", userData="")
        for tag in self.project.get_all_tags():
            self.tag_filter.addItem(f"#{tag}", userData=tag)
        idx = self.tag_filter.findData(current)
        self.tag_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.tag_filter.blockSignals(False)

    def refresh_tree(self):
        self.tree.clear()
        if not self.project:
            return

        active_tag = self.tag_filter.currentData() or ""
        total_words = 0

        manuscript_root = QTreeWidgetItem(["Manuskript"])
        manuscript_root.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDropEnabled)
        manuscript_root.setData(0, ROLE_SECTION, "chapters")
        self.tree.addTopLevelItem(manuscript_root)

        for name in self.project.chapters:
            path = self.project.manuscript_dir / name
            if not path.exists():
                continue
            doc = DjotDocument.load(path)
            total_words += doc.word_count
            if active_tag and active_tag not in doc.tags:
                continue
            item = self._make_file_item(doc, "chapters")
            manuscript_root.addChild(item)
            if self._active_path and path == self._active_path:
                self.tree.setCurrentItem(item)

        notes_root = QTreeWidgetItem(["Notizen"])
        notes_root.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDropEnabled)
        notes_root.setData(0, ROLE_SECTION, "notes")
        self.tree.addTopLevelItem(notes_root)

        for name in self.project.notes:
            path = self.project.notes_dir / name
            if not path.exists():
                continue
            doc = DjotDocument.load(path)
            if active_tag and active_tag not in doc.tags:
                continue
            item = self._make_file_item(doc, "notes")
            notes_root.addChild(item)
            if self._active_path and path == self._active_path:
                self.tree.setCurrentItem(item)

        self.tree.expandAll()
        self.total_words_label.setText(f"Manuskript gesamt: {total_words:,} Wörter".replace(",", "."))

    def _make_file_item(self, doc: DjotDocument, section: str) -> QTreeWidgetItem:
        label = f"{doc.title} ({doc.word_count})"
        item = QTreeWidgetItem([label])
        item.setData(0, ROLE_PATH, doc.path)
        item.setData(0, ROLE_SECTION, section)
        item.setFlags(
            Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
            | Qt.ItemFlag.ItemIsDragEnabled
        )
        tag_hint = f" | Tags: {', '.join(doc.tags)}" if doc.tags else ""
        item.setToolTip(0, f"{doc.path.name} — Status: {doc.status}{tag_hint}")
        return item

    def show_document_metadata(self, doc: DjotDocument | None):
        """Zeigt die YAML-Metadaten (inkl. Brief-Feldern) der aktuell geöffneten Datei an."""
        self._loading_meta = True
        try:
            self._active_path = doc.path if doc else None
            has_doc = doc is not None
            for widget in (
                self.meta_title,
                self.meta_status,
                self.meta_tags,
                self.meta_rec_name,
                self.meta_rec_street,
                self.meta_rec_city,
                self.meta_rec_country,
                self.meta_subject,
                self.meta_date,
                self.meta_ref,
            ):
                widget.setEnabled(has_doc)

            if not doc:
                self.meta_title.clear()
                self.meta_tags.clear()
                for field in (
                    self.meta_rec_name,
                    self.meta_rec_street,
                    self.meta_rec_city,
                    self.meta_rec_country,
                    self.meta_subject,
                    self.meta_date,
                    self.meta_ref,
                ):
                    field.clear()
                return

            self.meta_title.setText(doc.title)
            self.meta_status.setCurrentText(doc.status)
            self.meta_tags.setText(", ".join(doc.tags))

            meta = doc.metadata or {}
            self.meta_rec_name.setText(str(meta.get("empfaenger_name", meta.get("empfaenger", ""))))
            self.meta_rec_street.setText(str(meta.get("empfaenger_strasse", "")))
            self.meta_rec_city.setText(str(meta.get("empfaenger_stadt", "")))
            self.meta_rec_country.setText(str(meta.get("empfaenger_land", "")))
            self.meta_subject.setText(str(meta.get("betreff", "")))
            self.meta_date.setText(str(meta.get("datum", "")))
            self.meta_ref.setText(str(meta.get("aktenzeichen", "")))
        finally:
            self._loading_meta = False

    def _emit_metadata(self):
        if self._loading_meta or self._active_path is None:
            return
        title = self.meta_title.text().strip()
        status = self.meta_status.currentText().strip() or "entwurf"
        tags = [t.strip() for t in self.meta_tags.text().split(",") if t.strip()]
        self.metadataChanged.emit(title, status, tags)

    def _emit_letter_metadata(self):
        if self._loading_meta or self._active_path is None:
            return
        payload = {
            "empfaenger_name": self.meta_rec_name.text().strip(),
            "empfaenger_strasse": self.meta_rec_street.text().strip(),
            "empfaenger_stadt": self.meta_rec_city.text().strip(),
            "empfaenger_land": self.meta_rec_country.text().strip(),
            "betreff": self.meta_subject.text().strip(),
            "datum": self.meta_date.text().strip(),
            "aktenzeichen": self.meta_ref.text().strip(),
        }
        self.letterMetadataChanged.emit(payload)

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int):
        path = item.data(0, ROLE_PATH)
        if isinstance(path, Path):
            self._active_path = path
            self.fileSelected.emit(path)

    def _on_order_changed(self):
        if not self.project or self.tag_filter.currentData():
            self.refresh_tree()
            return

        new_chapters: list[str] = []
        new_notes: list[str] = []

        for i in range(self.tree.topLevelItemCount()):
            root = self.tree.topLevelItem(i)
            section = root.data(0, ROLE_SECTION)
            for j in range(root.childCount()):
                child = root.child(j)
                p = child.data(0, ROLE_PATH)
                if isinstance(p, Path):
                    if section == "chapters":
                        new_chapters.append(p.name)
                    elif section == "notes":
                        new_notes.append(p.name)

        self.project.chapters = new_chapters
        self.project.notes = new_notes
        self.project.save_config()

    def _add_file(self, is_note: bool):
        if not self.project:
            return
        kind = "Notiz" if is_note else "Kapitel"
        title, ok = QInputDialog.getText(self, f"Neues {kind}", f"Titel für das neue {kind}:")
        if not ok or not title.strip():
            return

        safe_slug = "".join(
            c.lower() if c.isalnum() else "_" for c in title.strip()
        ).strip("_") or ("notiz" if is_note else "kapitel")

        prefix = "" if is_note else f"{len(self.project.chapters) + 1:02d}_"
        path = self.project.add_file(f"{prefix}{safe_slug}.dj", is_note=is_note, title=title.strip())
        self._active_path = path
        self.refresh_tag_filter()
        self.refresh_tree()
        self.fileSelected.emit(path)
