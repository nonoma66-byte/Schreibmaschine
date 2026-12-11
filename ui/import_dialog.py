from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from core.exporter import ExportError, Exporter
from core.project import BookProject
from core.settings import AppSettings, get_default_documents_dir


class ImportDialog(QDialog):
    """Importiert .docx, .odt, .html oder .md via Pandoc sauber als Djot."""

    def __init__(
        self,
        settings: AppSettings,
        project: BookProject | None = None,
        parent=None,
        plugin_manager=None,
    ):
        super().__init__(parent)
        self.settings = settings
        self.exporter = Exporter(settings, plugin_manager=plugin_manager)
        self.project = project

        self.result_djot: str = ""
        self.result_media: dict[str, bytes] = {}
        self.result_mode: str = "insert"  # "chapter" | "note" | "insert" | "new_file"
        self.result_title: str = ""
        self.result_source: Path | None = None

        self.setWindowTitle("Dokument importieren (Pandoc → Djot)")
        self.resize(640, 520)
        self._build_ui()
        #self._apply_styles()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Quelldatei wählen
        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("Quelldatei:"))
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Word (.docx), LibreOffice (.odt), HTML (.html) oder Markdown (.md)")
        self.path_edit.setReadOnly(True)
        btn_browse = QPushButton("Datei wählen…")
        btn_browse.clicked.connect(self._browse_source)
        src_row.addWidget(self.path_edit, stretch=1)
        src_row.addWidget(btn_browse)
        root.addLayout(src_row)

        # Titel für YAML-Kopf / Kapitelname
        form = QFormLayout()
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Wird automatisch aus dem Dateinamen vorbelegt")
        form.addRow("Titel:", self.title_edit)
        root.addLayout(form)

        # Ziel-Auswahl
        root.addWidget(QLabel("Wohin soll der importierte Djot-Text?"))
        self.rb_chapter = QRadioButton("Als neues Kapitel im aktuellen Buchprojekt anlegen")
        self.rb_note = QRadioButton("Als neue Notiz im aktuellen Buchprojekt anlegen")
        self.rb_insert = QRadioButton("An der aktuellen Cursorposition im Editor einfügen")
        self.rb_new_file = QRadioButton("Als neue .dj-Einzeldatei speichern und öffnen")

        has_project = self.project is not None
        self.rb_chapter.setEnabled(has_project)
        self.rb_note.setEnabled(has_project)
        if has_project:
            self.rb_chapter.setChecked(True)
        else:
            self.rb_insert.setChecked(True)

        for rb in (self.rb_chapter, self.rb_note, self.rb_insert, self.rb_new_file):
            root.addWidget(rb)

        # Hinweiszeile für extrahierte Bilder
        self.media_info_lbl = QLabel("")
        self.media_info_lbl.setStyleSheet("color: #5C5850; font-size: 11px;")
        self.media_info_lbl.setVisible(False)
        root.addWidget(self.media_info_lbl)

        # Vorschau des bereinigten Djot-Textes
        root.addWidget(QLabel("Vorschau (bereinigtes Djot):"))
        self.preview = QPlainTextEdit()
        self.preview.setPlaceholderText("Nach der Dateiauswahl erscheint hier der konvertierte Djot-Text…")
        root.addWidget(self.preview, stretch=1)

        # Buttons unten
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        self.btn_import = QPushButton("Übernehmen")
        self.btn_import.setDefault(True)
        self.btn_import.setEnabled(False)
        self.btn_import.clicked.connect(self._on_accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self.btn_import)
        root.addLayout(btn_row)

    def _browse_source(self):
        current = self.path_edit.text().strip()
        if current and Path(current).parent.is_dir():
            start_dir = str(Path(current).parent)
        else:
            start_dir = str(get_default_documents_dir())
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Dokument für Import wählen",
            start_dir,
            "Unterstützte Dokumente (*.docx *.odt *.html *.htm *.md *.markdown *.txt);;Alle Dateien (*)",
        )
        if not path_str:
            return

        src = Path(path_str)
        self.path_edit.setText(str(src))
        if not self.title_edit.text().strip():
            self.title_edit.setText(src.stem.replace("_", " ").strip())

        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            import_res = self.exporter.import_file_with_media(src)
        except ExportError as exc:
            self.unsetCursor()
            QMessageBox.critical(self, "Import fehlgeschlagen", str(exc))
            return
        self.unsetCursor()

        self.result_source = src
        self.result_media = dict(import_res.media_files)
        if self.result_media:
            cnt = len(self.result_media)
            noun = "eingebettetes Bild" if cnt == 1 else "eingebettete Bilder"
            self.media_info_lbl.setText(
                f"Hinweis: {cnt} {noun} erkannt — wird beim Übernehmen automatisch in bilder/ gespeichert."
            )
            self.media_info_lbl.setVisible(True)
        else:
            self.media_info_lbl.setVisible(False)
        self.preview.setPlainText(import_res.djot_text)
        self.btn_import.setEnabled(True)

    def _on_accept(self):
        djot_text = self.preview.toPlainText()
        if not djot_text.strip():
            QMessageBox.warning(self, "Import", "Der importierte Text ist leer.")
            return

        self.result_djot = djot_text
        self.result_title = self.title_edit.text().strip() or (
            self.result_source.stem if self.result_source else "Import"
        )

        if self.rb_chapter.isChecked():
            self.result_mode = "chapter"
        elif self.rb_note.isChecked():
            self.result_mode = "note"
        elif self.rb_new_file.isChecked():
            self.result_mode = "new_file"
        else:
            self.result_mode = "insert"

        self.accept()

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog { background-color: #EFECE2; color: #2B2A27; }
            QLineEdit, QPlainTextEdit {
                background-color: #F7F4EC;
                color: #2B2A27;
                border: 1px solid #D2C8B2;
                border-radius: 4px;
                padding: 5px 7px;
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