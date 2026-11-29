from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.document import DjotDocument
from core.exporter import TEMPLATES_DIR, ExportError, Exporter, ExportOptions
from core.project import BookProject
from core.settings import AppSettings


FORMAT_SPECS: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("pdf_book", "PDF — Buchdruck (Typst)", ".pdf", ("pandoc", "typst")),
    ("pdf_letter", "PDF — Geschäftsbrief DIN 5008 (Typst)", ".pdf", ("pandoc", "typst")),
    ("epub", "eBook — ePub 3 (Pandoc)", ".epub", ("pandoc",)),
    ("html", "HTML — Einzelseite (Pandoc)", ".html", ("pandoc",)),
    ("html_site", "HTML — Projekt / Mini-CMS mit Navigation", "", ("pandoc",)),
    ("odt", "LibreOffice / Word — ODT (Pandoc)", ".odt", ("pandoc",)),
    ("latex", "LaTeX-Quelltext — .tex (Pandoc)", ".tex", ("pandoc",)),
    ("icml", "Adobe InDesign — ICML (Pandoc)", ".icml", ("pandoc",)),
    ("markdown", "Markdown — .md (Pandoc)", ".md", ("pandoc",)),
]

TABLE_PRESETS: dict[str, dict[str, str]] = {
    "booktabs": {
        "label": "Buchdruck (Booktabs)",
        "border": "booktabs",
        "zebra": "none",
        "header_bg": "#EAE6DC",
        "density": "normal",
        "caption_pos": "top",
    },
    "modern_zebra": {
        "label": "Modern Zebra (Zeilen)",
        "border": "horizontal",
        "zebra": "rows",
        "header_bg": "#EAE6DC",
        "density": "normal",
        "caption_pos": "top",
    },
    "office_grid": {
        "label": "Büro / Rechnung (Gitter)",
        "border": "grid",
        "zebra": "rows",
        "header_bg": "#E6EBF2",
        "density": "compact",
        "caption_pos": "top",
    },
    "plain": {
        "label": "Schlicht (Rahmenlos)",
        "border": "none",
        "zebra": "none",
        "header_bg": "none",
        "density": "normal",
        "caption_pos": "top",
    },
}

SENDER_PROFILES_PATH = TEMPLATES_DIR.parent / "sender_profiles.json"
FOOTER_PROFILES_PATH = TEMPLATES_DIR.parent / "footer_profiles.json"
CSL_DIR = TEMPLATES_DIR.parent / "csl"


class ExportDialog(QDialog):
    """Export-Dialog für PDF (Buch & DIN-5008-Brief), ePub, HTML, ODT, LaTeX & ICML."""

    def __init__(
        self,
        settings: AppSettings,
        current_text: str,
        current_doc: DjotDocument | None = None,
        project: BookProject | None = None,
        project_lang: str = "de",
        parent=None,
        plugin_manager=None,
    ):
        super().__init__(parent)
        self.settings = settings
        self.exporter = Exporter(settings, plugin_manager=plugin_manager)
        self.current_text = current_text
        self.current_doc = current_doc
        self.project = project
        self.project_lang = project_lang or "de"
        self.tools_ok = settings.available_tools()
        self._table_header_color = "#EAE6DC"

        self.setWindowTitle("Exportieren (Pandoc & Typst)")
        self.resize(700, 740)
        self._build_ui()
        #self._apply_styles()
        self._prefill_defaults()
        self._apply_table_preset("booktabs")
        self._on_format_changed()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # --- Quelle ---
        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("Quelle:"))
        self.rb_current = QRadioButton("Aktuelles Dokument")
        self.rb_project = QRadioButton("Gesamtes Buchprojekt (alle Kapitel)")
        self.rb_current.setChecked(True)
        if self.project is None or not self.project.chapters:
            self.rb_project.setEnabled(False)
            self.rb_project.setToolTip("Kein Buchprojekt geöffnet.")
        src_row.addWidget(self.rb_current)
        src_row.addWidget(self.rb_project)
        src_row.addStretch()
        root.addLayout(src_row)

        # --- Zielformat ---
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Format:"))
        self.format_combo = QComboBox()
        for key, label, _ext, req_tools in FORMAT_SPECS:
            missing = [t for t in req_tools if not self.tools_ok.get(t, False)]
            display = f"{label}  [fehlt: {', '.join(missing)}]" if missing else label
            self.format_combo.addItem(display, userData=key)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        fmt_row.addWidget(self.format_combo, stretch=1)
        root.addLayout(fmt_row)

        self.tool_warning_lbl = QLabel("")
        self.tool_warning_lbl.setWordWrap(True)
        self.tool_warning_lbl.setStyleSheet("color: #B71C1C; font-weight: bold;")
        self.tool_warning_lbl.hide()
        root.addWidget(self.tool_warning_lbl)

        # --- Format-spezifische Optionen ---
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_book_page())    # Index 0: pdf_book
        self.stack.addWidget(self._build_letter_page())  # Index 1: pdf_letter
        self.stack.addWidget(self._build_pandoc_page())  # Index 2: epub/html/odt/latex/icml/md
        root.addWidget(self.stack, stretch=1)

        # --- Tabellen-Stil (für Typst-PDFs: Buch & Brief) ---
        self.table_style_group = self._build_table_style_group()
        root.addWidget(self.table_style_group)

        # --- Zitierstil (CSL) & Literaturverzeichnis ---
        cite_row = QHBoxLayout()
        cite_row.addWidget(QLabel("Zitierstil (CSL):"))
        self.csl_combo = QComboBox()
        self._populate_csl_styles()
        cite_row.addWidget(self.csl_combo, stretch=1)

        self.chk_bibliography = QCheckBox("Literaturverzeichnis am Ende anfügen")
        self.chk_bibliography.setChecked(True)
        cite_row.addWidget(self.chk_bibliography)
        root.addLayout(cite_row)

        # --- Zielpfad ---
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("Ziel:"))
        self.output_edit = QLineEdit()
        self.btn_browse_out = QPushButton("Durchsuchen…")
        self.btn_browse_out.clicked.connect(self._browse_output)
        out_row.addWidget(self.output_edit, stretch=1)
        out_row.addWidget(self.btn_browse_out)
        root.addLayout(out_row)

        # --- Untere Leiste ---
        bottom = QHBoxLayout()
        self.chk_open_after = QCheckBox("Nach dem Export direkt öffnen")
        self.chk_open_after.setChecked(True)
        bottom.addWidget(self.chk_open_after)
        bottom.addStretch()

        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        self.btn_export = QPushButton("Exportieren")
        self.btn_export.setDefault(True)
        self.btn_export.clicked.connect(self._run_export)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(self.btn_export)
        root.addLayout(bottom)

    # ------------------------------------------------------------------
    # Tabellen-Stil-Box (PDF / Typst)
    # ------------------------------------------------------------------
    def _build_table_style_group(self) -> QGroupBox:
        box = QGroupBox("Tabellen-Stil (PDF / Typst)")
        vbox = QVBoxLayout(box)
        vbox.setContentsMargins(10, 8, 10, 8)
        vbox.setSpacing(6)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Preset:"))
        self.table_preset_combo = QComboBox()
        for key, spec in TABLE_PRESETS.items():
            self.table_preset_combo.addItem(spec["label"], userData=key)
        self.table_preset_combo.currentIndexChanged.connect(
            lambda: self._apply_table_preset(str(self.table_preset_combo.currentData() or "booktabs"))
        )
        row1.addWidget(self.table_preset_combo, stretch=1)

        row1.addWidget(QLabel("Rahmen:"))
        self.table_border_combo = QComboBox()
        self.table_border_combo.addItem("Buchdruck", userData="booktabs")
        self.table_border_combo.addItem("Horizontal", userData="horizontal")
        self.table_border_combo.addItem("Volles Gitter", userData="grid")
        self.table_border_combo.addItem("Rahmenlos", userData="none")
        row1.addWidget(self.table_border_combo)

        row1.addWidget(QLabel("Zebra:"))
        self.table_zebra_combo = QComboBox()
        self.table_zebra_combo.addItem("Aus", userData="none")
        self.table_zebra_combo.addItem("Zeilen", userData="rows")
        self.table_zebra_combo.addItem("Spalten", userData="cols")
        row1.addWidget(self.table_zebra_combo)
        vbox.addLayout(row1)

        row2 = QHBoxLayout()
        self.chk_table_header_bg = QCheckBox("Kopf schattieren:")
        self.chk_table_header_bg.setChecked(True)
        self.chk_table_header_bg.toggled.connect(self._update_header_color_btn)
        row2.addWidget(self.chk_table_header_bg)

        self.btn_table_header_color = QPushButton("#EAE6DC")
        self.btn_table_header_color.setFixedWidth(84)
        self.btn_table_header_color.clicked.connect(self._pick_table_header_color)
        row2.addWidget(self.btn_table_header_color)

        row2.addSpacing(8)
        row2.addWidget(QLabel("Dichte:"))
        self.table_density_combo = QComboBox()
        self.table_density_combo.addItem("Kompakt", userData="compact")
        self.table_density_combo.addItem("Normal", userData="normal")
        self.table_density_combo.addItem("Luftig", userData="airy")
        row2.addWidget(self.table_density_combo)

        row2.addSpacing(8)
        row2.addWidget(QLabel("Beschriftung:"))
        self.table_caption_combo = QComboBox()
        self.table_caption_combo.addItem("Oben", userData="top")
        self.table_caption_combo.addItem("Unten", userData="bottom")
        row2.addWidget(self.table_caption_combo)
        row2.addStretch()
        vbox.addLayout(row2)

        return box

    def _apply_table_preset(self, preset_key: str):
        spec = TABLE_PRESETS.get(preset_key)
        if not spec:
            return
        idx_b = self.table_border_combo.findData(spec["border"])
        if idx_b >= 0:
            self.table_border_combo.setCurrentIndex(idx_b)
        idx_z = self.table_zebra_combo.findData(spec["zebra"])
        if idx_z >= 0:
            self.table_zebra_combo.setCurrentIndex(idx_z)
        idx_d = self.table_density_combo.findData(spec["density"])
        if idx_d >= 0:
            self.table_density_combo.setCurrentIndex(idx_d)
        idx_c = self.table_caption_combo.findData(spec["caption_pos"])
        if idx_c >= 0:
            self.table_caption_combo.setCurrentIndex(idx_c)

        bg = spec["header_bg"]
        if bg == "none":
            self.chk_table_header_bg.setChecked(False)
        else:
            self._table_header_color = bg
            self.chk_table_header_bg.setChecked(True)
        self._update_header_color_btn()

    def _pick_table_header_color(self):
        col = QColorDialog.getColor(QColor(self._table_header_color), self, "Farbe für Tabellenkopf wählen")
        if col.isValid():
            self._table_header_color = col.name().upper()
            self.chk_table_header_bg.setChecked(True)
            self._update_header_color_btn()

    def _update_header_color_btn(self):
        enabled = self.chk_table_header_bg.isChecked()
        self.btn_table_header_color.setEnabled(enabled)
        self.btn_table_header_color.setText(self._table_header_color if enabled else "Aus")
        if enabled:
            self.btn_table_header_color.setStyleSheet(
                f"background-color: {self._table_header_color}; color: #2B2A27; border: 1px solid #9E9583; border-radius: 4px; padding: 3px 6px;"
            )
        else:
            self.btn_table_header_color.setStyleSheet("")

    # ------------------------------------------------------------------
    # Seite 0: Buchdruck (Typst)
    # ------------------------------------------------------------------
    def _build_book_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(6, 8, 6, 6)
        form.setSpacing(8)

        self.book_title = QLineEdit()
        self.book_subtitle = QLineEdit()
        self.book_subtitle.setPlaceholderText("optional")
        self.book_author = QLineEdit()
        self.book_imprint = QLineEdit()
        self.book_imprint.setPlaceholderText(r"optional, z. B. Dessau 2026 oder Dessau\2026")

        form.addRow("Buchtitel:", self.book_title)
        form.addRow("Untertitel:", self.book_subtitle)
        form.addRow("Autor:", self.book_author)
        form.addRow("Ort / Jahr:", self.book_imprint)

        self.book_paper = QComboBox()
        self.book_paper.addItem("DIN A5 (148 × 210 mm)", userData="a5")
        self.book_paper.addItem("Taschenbuch (135 × 215 mm)", userData="taschenbuch")
        self.book_paper.addItem("DIN A4 (210 × 297 mm)", userData="a4")
        form.addRow("Seitengröße:", self.book_paper)

        row_cols = QHBoxLayout()
        self.book_columns = QSpinBox()
        self.book_columns.setRange(1, 2)
        self.book_columns.setValue(1)
        self.book_font_size = QDoubleSpinBox()
        self.book_font_size.setRange(8.0, 16.0)
        self.book_font_size.setSingleStep(0.5)
        self.book_font_size.setSuffix(" pt")
        self.book_font_size.setValue(10.5)
        row_cols.addWidget(self.book_columns)
        row_cols.addWidget(QLabel("  Schriftgröße:"))
        row_cols.addWidget(self.book_font_size)
        row_cols.addStretch()
        form.addRow("Spalten:", row_cols)

        row_margins = QHBoxLayout()
        self.book_margin_in = QDoubleSpinBox()
        self.book_margin_in.setRange(8.0, 45.0)
        self.book_margin_in.setSuffix(" mm")
        self.book_margin_in.setValue(20.0)
        self.book_margin_out = QDoubleSpinBox()
        self.book_margin_out.setRange(8.0, 45.0)
        self.book_margin_out.setSuffix(" mm")
        self.book_margin_out.setValue(16.0)
        row_margins.addWidget(QLabel("Innen:"))
        row_margins.addWidget(self.book_margin_in)
        row_margins.addWidget(QLabel("  Außen:"))
        row_margins.addWidget(self.book_margin_out)
        row_margins.addStretch()
        form.addRow("Seitenränder:", row_margins)

        self.book_template = QComboBox()
        self._populate_typst_templates(self.book_template, default_name="buch_druck.typ")
        form.addRow("Typst-Vorlage:", self.book_template)

        toc_row = QHBoxLayout()
        self.book_toc = QCheckBox("Inhaltsverzeichnis am Anfang einfügen")
        self.book_toc_depth = QComboBox()
        for lvl in range(1, 7):
            self.book_toc_depth.addItem(f"bis Ebene {lvl}", userData=lvl)
        self.book_toc_depth.setCurrentIndex(1)  # Standard: Ebene 2
        self.book_toc_depth.setEnabled(False)
        self.book_toc.toggled.connect(self.book_toc_depth.setEnabled)

        toc_row.addWidget(self.book_toc)
        toc_row.addWidget(self.book_toc_depth)
        toc_row.addStretch()
        form.addRow("", toc_row)
        notes_row = QHBoxLayout()
        self.book_notes_mode = QComboBox()
        self.book_notes_mode.addItem("Fußnoten (unten auf der Seite)", userData="footnotes")
        self.book_notes_mode.addItem("Endnoten (vor Literaturverzeichnis)", userData="end_before_refs")
        self.book_notes_mode.addItem("Endnoten (nach Literaturverzeichnis)", userData="end_after_refs")
        self.book_notes_mode.addItem("Endnoten (jeweils am Kapitelende)", userData="chapter")

        self.book_notes_links = QCheckBox("Klickbare Sprungmarken")
        self.book_notes_links.setChecked(True)
        self.book_notes_links.setEnabled(False)

        self.book_endnotes_title = QLineEdit()
        self.book_endnotes_title.setPlaceholderText("Standard: Anmerkungen (z. B. Endnoten, Quellen & Anmerkungen)")
        self.book_endnotes_title.setEnabled(False)

        def _toggle_endnote_fields():
            is_endnotes = str(self.book_notes_mode.currentData() or "footnotes") != "footnotes"
            self.book_notes_links.setEnabled(is_endnotes)
            self.book_endnotes_title.setEnabled(is_endnotes)

        self.book_notes_mode.currentIndexChanged.connect(_toggle_endnote_fields)

        notes_row.addWidget(self.book_notes_mode, stretch=1)
        notes_row.addWidget(self.book_notes_links)
        form.addRow("Anmerkungen:", notes_row)
        form.addRow("Endnoten-Titel:", self.book_endnotes_title)

        return page

    # ------------------------------------------------------------------
    # Seite 1: Geschäftsbrief DIN 5008 (Typst)
    # ------------------------------------------------------------------
    def _build_letter_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(6, 6, 10, 6)
        form.setSpacing(6)

        # Absender-Profile
        prof_row = QHBoxLayout()
        self.sender_profile_combo = QComboBox()
        self.sender_profile_combo.currentIndexChanged.connect(self._on_sender_profile_selected)
        btn_save_prof = QPushButton("Speichern…")
        btn_save_prof.clicked.connect(self._save_sender_profile)
        btn_del_prof = QPushButton("✕")
        btn_del_prof.setFixedWidth(28)
        btn_del_prof.clicked.connect(self._delete_sender_profile)
        prof_row.addWidget(self.sender_profile_combo, stretch=1)
        prof_row.addWidget(btn_save_prof)
        prof_row.addWidget(btn_del_prof)
        form.addRow("Absender-Profil:", prof_row)

        # Briefvorlage
        self.letter_template = QComboBox()
        self._populate_typst_templates(self.letter_template, default_name="brief_geschaeftlich.typ", prefix="brief")
        form.addRow("Briefvorlage:", self.letter_template)

        # Absender
        self.letter_sender_name = QLineEdit()
        self.letter_sender_addr = QLineEdit()
        self.letter_sender_addr.setPlaceholderText("Straße Hausnummer")
        sender_city_row = QHBoxLayout()
        self.letter_sender_city = QLineEdit()
        self.letter_sender_city.setPlaceholderText("PLZ Stadt")
        self.letter_sender_country = QLineEdit()
        self.letter_sender_country.setPlaceholderText("Land (optional)")
        self.letter_sender_country.setFixedWidth(135)
        sender_city_row.addWidget(self.letter_sender_city, stretch=1)
        sender_city_row.addWidget(self.letter_sender_country)

        self.letter_sender_contact = QLineEdit()
        self.letter_sender_contact.setPlaceholderText("z. B. Tel. 0340 123456 · mail@beispiel.de")

        form.addRow("Absender:", self.letter_sender_name)
        form.addRow("Straße:", self.letter_sender_addr)
        form.addRow("PLZ / Stadt:", sender_city_row)
        form.addRow("Kontakt:", self.letter_sender_contact)

        # Empfänger
        self.letter_rec_name = QLineEdit()
        self.letter_rec_name.setPlaceholderText("Firma / Name Empfänger")
        self.letter_rec_street = QLineEdit()
        self.letter_rec_street.setPlaceholderText("Straße Hausnummer")
        rec_city_row = QHBoxLayout()
        self.letter_rec_city = QLineEdit()
        self.letter_rec_city.setPlaceholderText("PLZ Stadt")
        self.letter_rec_country = QLineEdit()
        self.letter_rec_country.setPlaceholderText("Land (optional)")
        self.letter_rec_country.setFixedWidth(135)
        rec_city_row.addWidget(self.letter_rec_city, stretch=1)
        rec_city_row.addWidget(self.letter_rec_country)

        form.addRow("Empfänger:", self.letter_rec_name)
        form.addRow("Empf. Straße:", self.letter_rec_street)
        form.addRow("Empf. PLZ/Ort:", rec_city_row)

        # Betreff, Datum, Geschäftszeichen
        self.letter_subject = QLineEdit()
        row_meta = QHBoxLayout()
        self.letter_date = QLineEdit(date.today().strftime("%d.%m.%Y"))
        self.letter_date.setFixedWidth(100)
        self.letter_ref = QLineEdit()
        self.letter_ref.setPlaceholderText("optional")
        row_meta.addWidget(self.letter_date)
        row_meta.addWidget(QLabel("  Geschäftszeichen:"))
        row_meta.addWidget(self.letter_ref, stretch=1)

        form.addRow("Betreff:", self.letter_subject)
        form.addRow("Datum:", row_meta)

        # Fußzeilen-Profile (1–3 Spalten)
        fprof_row = QHBoxLayout()
        self.footer_profile_combo = QComboBox()
        self.footer_profile_combo.currentIndexChanged.connect(self._on_footer_profile_selected)
        self.footer_cols_spin = QSpinBox()
        self.footer_cols_spin.setRange(1, 3)
        self.footer_cols_spin.setValue(1)
        self.footer_cols_spin.setSuffix(" Sp.")
        self.footer_cols_spin.valueChanged.connect(self._update_footer_columns_ui)
        btn_save_fprof = QPushButton("Speichern…")
        btn_save_fprof.clicked.connect(self._save_footer_profile)
        btn_del_fprof = QPushButton("✕")
        btn_del_fprof.setFixedWidth(28)
        btn_del_fprof.clicked.connect(self._delete_footer_profile)
        fprof_row.addWidget(self.footer_profile_combo, stretch=1)
        fprof_row.addWidget(self.footer_cols_spin)
        fprof_row.addWidget(btn_save_fprof)
        fprof_row.addWidget(btn_del_fprof)
        form.addRow("Fußzeilen-Profil:", fprof_row)

        footer_cols_row = QHBoxLayout()
        self.footer_col1 = QPlainTextEdit()
        self.footer_col1.setFixedHeight(52)
        self.footer_col1.setPlaceholderText("Spalte 1 (z. B. Anschrift / Geschäftsstelle)")
        self.footer_col2 = QPlainTextEdit()
        self.footer_col2.setFixedHeight(52)
        self.footer_col2.setPlaceholderText("Spalte 2 (z. B. Bankverbindung / IBAN)")
        self.footer_col3 = QPlainTextEdit()
        self.footer_col3.setFixedHeight(52)
        self.footer_col3.setPlaceholderText("Spalte 3 (z. B. Steuernr. / Register)")
        footer_cols_row.addWidget(self.footer_col1)
        footer_cols_row.addWidget(self.footer_col2)
        footer_cols_row.addWidget(self.footer_col3)
        form.addRow("Fußzeile:", footer_cols_row)

        # Logo & Falzmarken
        logo_row = QHBoxLayout()
        self.letter_logo = QLineEdit()
        self.letter_logo.setPlaceholderText("Optionales Logo (.png / .jpg / .svg)")
        btn_logo = QPushButton("Logo…")
        btn_logo.clicked.connect(self._browse_logo)
        logo_row.addWidget(self.letter_logo, stretch=1)
        logo_row.addWidget(btn_logo)
        form.addRow("Briefkopf-Logo:", logo_row)

        self.letter_fold_marks = QCheckBox("Falz- und Lochmarken (DIN 5008 Form B) drucken")
        self.letter_fold_marks.setChecked(True)
        form.addRow("", self.letter_fold_marks)

        self.chk_save_letter_yaml = QCheckBox("Empfänger, Betreff, Datum & Zeichen in Datei-Metadaten (YAML) sichern")
        self.chk_save_letter_yaml.setChecked(True)
        form.addRow("", self.chk_save_letter_yaml)

        self._load_sender_profiles()
        self._load_footer_profiles()
        self._update_footer_columns_ui()

        scroll.setWidget(page)
        return scroll

    # ------------------------------------------------------------------
    # Seite 2: Pandoc-Formate
    # ------------------------------------------------------------------
    def _build_pandoc_page(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(6, 8, 6, 6)
        form.setSpacing(9)

        self.pandoc_title = QLineEdit()
        self.pandoc_subtitle = QLineEdit()
        self.pandoc_subtitle.setPlaceholderText("optional")
        self.pandoc_author = QLineEdit()
        form.addRow("Titel:", self.pandoc_title)
        form.addRow("Untertitel:", self.pandoc_subtitle)
        form.addRow("Autor:", self.pandoc_author)

        ptoc_row = QHBoxLayout()
        self.pandoc_toc = QCheckBox("Inhaltsverzeichnis erzeugen")
        self.pandoc_toc_depth = QComboBox()
        for lvl in range(1, 7):
            self.pandoc_toc_depth.addItem(f"bis Ebene {lvl}", userData=lvl)
        self.pandoc_toc_depth.setCurrentIndex(1)  # Standard: Ebene 2
        self.pandoc_toc_depth.setEnabled(False)
        self.pandoc_toc.toggled.connect(self.pandoc_toc_depth.setEnabled)

        ptoc_row.addWidget(self.pandoc_toc)
        ptoc_row.addWidget(self.pandoc_toc_depth)
        ptoc_row.addStretch()
        form.addRow("", ptoc_row)

        cover_row = QHBoxLayout()
        self.pandoc_cover = QLineEdit()
        self.pandoc_cover.setPlaceholderText("Optionales Cover-Bild für ePub (.jpg / .png)")
        btn_cover = QPushButton("Cover…")
        btn_cover.clicked.connect(self._browse_cover)
        cover_row.addWidget(self.pandoc_cover, stretch=1)
        cover_row.addWidget(btn_cover)
        form.addRow("ePub-Cover:", cover_row)

        css_row = QHBoxLayout()
        self.pandoc_css = QLineEdit()
        default_css = TEMPLATES_DIR / "ebook.css"
        if default_css.exists():
            self.pandoc_css.setText(str(default_css))
        btn_css = QPushButton("CSS…")
        btn_css.clicked.connect(self._browse_css)
        css_row.addWidget(self.pandoc_css, stretch=1)
        css_row.addWidget(btn_css)
        form.addRow("Stylesheet (CSS):", css_row)

        return page

    # ------------------------------------------------------------------
    # Vorlagen & Profile (Absender + Fußzeile)
    # ------------------------------------------------------------------
    def _populate_typst_templates(self, combo: QComboBox, default_name: str, prefix: str = ""):
        combo.clear()
        if TEMPLATES_DIR.exists():
            files = [f for f in sorted(TEMPLATES_DIR.glob("*.typ")) if f.name.lower() != "table_style.typ"]
            filtered = [f for f in files if not prefix or f.name.lower().startswith(prefix)]
            for typ_file in (filtered or files):
                combo.addItem(typ_file.name, userData=str(typ_file))
        idx = combo.findText(default_name)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _populate_csl_styles(self):
        self.csl_combo.clear()
        self.csl_combo.addItem("— Pandoc-Standard (ohne CSL) —", userData="")

        seen: set[str] = set()
        # 1. Projekt-eigene CSL-Dateien (höchste Priorität)
        if self.project is not None:
            proj_root = getattr(self.project, "root_dir", self.project.root)
            for csl_file in sorted(proj_root.glob("*.csl")):
                seen.add(csl_file.name.lower())
                self.csl_combo.addItem(f"{csl_file.stem} (Projekt)", userData=str(csl_file))

        # 2. Globale CSL-Dateien in assets/csl/ (und Fallback assets/templates/)
        for folder in (CSL_DIR, TEMPLATES_DIR):
            if folder.exists():
                for csl_file in sorted(folder.glob("*.csl")):
                    if csl_file.name.lower() not in seen:
                        seen.add(csl_file.name.lower())
                        self.csl_combo.addItem(csl_file.stem, userData=str(csl_file))

        # stadtarchiv.csl automatisch vorauswählen, falls vorhanden
        for i in range(self.csl_combo.count()):
            if "stadtarchiv" in self.csl_combo.itemText(i).lower():
                self.csl_combo.setCurrentIndex(i)
                break

    @staticmethod
    def _read_json_profiles(path: Path) -> dict[str, dict]:
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                pass
        return {}

    @staticmethod
    def _write_json_profiles(path: Path, profiles: dict[str, dict]):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(profiles, indent=2, ensure_ascii=False), encoding="utf-8")

    def _load_sender_profiles(self, select_name: str = ""):
        profiles = self._read_json_profiles(SENDER_PROFILES_PATH)
        self.sender_profile_combo.blockSignals(True)
        self.sender_profile_combo.clear()
        self.sender_profile_combo.addItem("— Absender-Profil wählen —", userData="")
        for name in sorted(profiles.keys()):
            self.sender_profile_combo.addItem(name, userData=name)
        if select_name:
            idx = self.sender_profile_combo.findData(select_name)
            if idx >= 0:
                self.sender_profile_combo.setCurrentIndex(idx)
        self.sender_profile_combo.blockSignals(False)

    def _on_sender_profile_selected(self):
        name = str(self.sender_profile_combo.currentData() or "")
        if not name:
            return
        prof = self._read_json_profiles(SENDER_PROFILES_PATH).get(name)
        if not isinstance(prof, dict):
            return
        self.letter_sender_name.setText(str(prof.get("sender_name", "")))
        self.letter_sender_addr.setText(str(prof.get("sender_address", "")))
        self.letter_sender_city.setText(str(prof.get("sender_city", "")))
        self.letter_sender_country.setText(str(prof.get("sender_country", "")))
        self.letter_sender_contact.setText(str(prof.get("sender_contact", "")))
        self.letter_logo.setText(str(prof.get("logo_path", "")))
        tpl = str(prof.get("template", ""))
        if tpl:
            idx = self.letter_template.findText(tpl)
            if idx >= 0:
                self.letter_template.setCurrentIndex(idx)

    def _save_sender_profile(self):
        current = str(self.sender_profile_combo.currentData() or self.letter_sender_name.text().strip())
        name, ok = QInputDialog.getText(
            self, "Absender-Profil speichern", "Profilname (z. B. Privat, Büro):", text=current
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        profiles = self._read_json_profiles(SENDER_PROFILES_PATH)
        profiles[name] = {
            "sender_name": self.letter_sender_name.text().strip(),
            "sender_address": self.letter_sender_addr.text().strip(),
            "sender_city": self.letter_sender_city.text().strip(),
            "sender_country": self.letter_sender_country.text().strip(),
            "sender_contact": self.letter_sender_contact.text().strip(),
            "logo_path": self.letter_logo.text().strip(),
            "template": self.letter_template.currentText().strip(),
        }
        self._write_json_profiles(SENDER_PROFILES_PATH, profiles)
        self._load_sender_profiles(select_name=name)

    def _delete_sender_profile(self):
        name = str(self.sender_profile_combo.currentData() or "")
        if not name:
            return
        profiles = self._read_json_profiles(SENDER_PROFILES_PATH)
        if name in profiles:
            del profiles[name]
            self._write_json_profiles(SENDER_PROFILES_PATH, profiles)
            self._load_sender_profiles()

    def _update_footer_columns_ui(self):
        cols = self.footer_cols_spin.value()
        self.footer_col2.setVisible(cols >= 2)
        self.footer_col3.setVisible(cols >= 3)

    def _load_footer_profiles(self, select_name: str = ""):
        profiles = self._read_json_profiles(FOOTER_PROFILES_PATH)
        self.footer_profile_combo.blockSignals(True)
        self.footer_profile_combo.clear()
        self.footer_profile_combo.addItem("— Fußzeilen-Profil wählen —", userData="")
        for name in sorted(profiles.keys()):
            self.footer_profile_combo.addItem(name, userData=name)
        if select_name:
            idx = self.footer_profile_combo.findData(select_name)
            if idx >= 0:
                self.footer_profile_combo.setCurrentIndex(idx)
        self.footer_profile_combo.blockSignals(False)

    def _on_footer_profile_selected(self):
        name = str(self.footer_profile_combo.currentData() or "")
        if not name:
            return
        prof = self._read_json_profiles(FOOTER_PROFILES_PATH).get(name)
        if not isinstance(prof, dict):
            return
        self.footer_cols_spin.setValue(max(1, min(3, int(prof.get("cols", 1)))))
        self.footer_col1.setPlainText(str(prof.get("col1", "")))
        self.footer_col2.setPlainText(str(prof.get("col2", "")))
        self.footer_col3.setPlainText(str(prof.get("col3", "")))
        self._update_footer_columns_ui()

    def _save_footer_profile(self):
        current = str(self.footer_profile_combo.currentData() or "Standard-Fußzeile")
        name, ok = QInputDialog.getText(
            self, "Fußzeilen-Profil speichern", "Profilname (z. B. Büro 3-spaltig):", text=current
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        profiles = self._read_json_profiles(FOOTER_PROFILES_PATH)
        profiles[name] = {
            "cols": self.footer_cols_spin.value(),
            "col1": self.footer_col1.toPlainText().strip(),
            "col2": self.footer_col2.toPlainText().strip(),
            "col3": self.footer_col3.toPlainText().strip(),
        }
        self._write_json_profiles(FOOTER_PROFILES_PATH, profiles)
        self._load_footer_profiles(select_name=name)

    def _delete_footer_profile(self):
        name = str(self.footer_profile_combo.currentData() or "")
        if not name:
            return
        profiles = self._read_json_profiles(FOOTER_PROFILES_PATH)
        if name in profiles:
            del profiles[name]
            self._write_json_profiles(FOOTER_PROFILES_PATH, profiles)
            self._load_footer_profiles()

    # ------------------------------------------------------------------
    # Vorbelegung & Zurückspeichern der YAML-Metadaten
    # ------------------------------------------------------------------
    def _prefill_defaults(self):
        title = ""
        subtitle = ""
        author = ""
        imprint = ""
        if self.project:
            title = self.project.title
            author = getattr(self.project, "author", "")
            proj_root = getattr(self.project, "root_dir", self.project.root)
            cover = proj_root / "cover.jpg"
            if cover.exists():
                self.pandoc_cover.setText(str(cover))
        if self.current_doc:
            meta = self.current_doc.metadata or {}
            title = str(meta.get("titel") or meta.get("title") or title or self.current_doc.path.stem)
            subtitle = str(meta.get("untertitel") or meta.get("subtitle") or "")
            author = str(meta.get("autor") or meta.get("author") or author)
            imprint = str(meta.get("ort_jahr") or meta.get("imprint") or "")

            if meta.get("absender"):
                self.letter_sender_name.setText(str(meta["absender"]))
            elif author:
                self.letter_sender_name.setText(author)
            if meta.get("anschrift"):
                self.letter_sender_addr.setText(str(meta["anschrift"]))
            if meta.get("absender_stadt"):
                self.letter_sender_city.setText(str(meta["absender_stadt"]))
            if meta.get("absender_land"):
                self.letter_sender_country.setText(str(meta["absender_land"]))
            if meta.get("kontakt"):
                self.letter_sender_contact.setText(str(meta["kontakt"]))

            self.letter_rec_name.setText(str(meta.get("empfaenger_name", meta.get("empfaenger", ""))))
            self.letter_rec_street.setText(str(meta.get("empfaenger_strasse", "")))
            self.letter_rec_city.setText(str(meta.get("empfaenger_stadt", "")))
            self.letter_rec_country.setText(str(meta.get("empfaenger_land", "")))
            self.letter_subject.setText(str(meta.get("betreff", title)))
            if meta.get("datum"):
                self.letter_date.setText(str(meta["datum"]))
            self.letter_ref.setText(str(meta.get("aktenzeichen", "")))

        self.book_title.setText(title)
        self.book_subtitle.setText(subtitle)
        self.book_author.setText(author)
        self.book_imprint.setText(imprint)
        self.pandoc_title.setText(title)
        self.pandoc_subtitle.setText(subtitle)
        self.pandoc_author.setText(author)

    def _save_letter_metadata_to_doc(self):
        if self.current_doc is None or not self.chk_save_letter_yaml.isChecked():
            return
        fields = {
            "empfaenger_name": self.letter_rec_name.text().strip(),
            "empfaenger_strasse": self.letter_rec_street.text().strip(),
            "empfaenger_stadt": self.letter_rec_city.text().strip(),
            "empfaenger_land": self.letter_rec_country.text().strip(),
            "betreff": self.letter_subject.text().strip(),
            "datum": self.letter_date.text().strip(),
            "aktenzeichen": self.letter_ref.text().strip(),
        }
        for key, val in fields.items():
            if val:
                self.current_doc.metadata[key] = val
            else:
                self.current_doc.metadata.pop(key, None)
        self.current_doc.body = self.current_text
        self.current_doc.save()

    # ------------------------------------------------------------------
    # Formatwechsel & Dateidialoge
    # ------------------------------------------------------------------
    def _current_format_spec(self) -> tuple[str, str, str, tuple[str, ...]]:
        key = str(self.format_combo.currentData() or "pdf_book")
        for spec in FORMAT_SPECS:
            if spec[0] == key:
                return spec
        return FORMAT_SPECS[0]

    def _default_output_path(self, fmt_key: str, ext: str) -> Path:
        if self.project:
            proj_root = getattr(self.project, "root_dir", self.project.root)
            base_dir = proj_root / "export"
            stem = self.project.title.replace(" ", "_") or "buch"
        elif self.current_doc:
            base_dir = self.current_doc.path.parent
            stem = self.current_doc.path.stem
        else:
            base_dir = Path.cwd() / "export"
            stem = "dokument"

        if fmt_key == "html_site":
            return base_dir / f"{stem}_web"
        if fmt_key == "pdf_letter":
            return base_dir / f"{stem}_brief.pdf"
        return base_dir / f"{stem}{ext}"

    def _on_format_changed(self):
        fmt_key, _label, ext, req_tools = self._current_format_spec()

        if fmt_key == "pdf_book":
            self.stack.setCurrentIndex(0)
        elif fmt_key == "pdf_letter":
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(2)

        self.table_style_group.setVisible(fmt_key in ("pdf_book", "pdf_letter"))

        missing = [t for t in req_tools if not self.tools_ok.get(t, False)]
        if missing:
            self.tool_warning_lbl.setText(
                f"Für dieses Format fehlt noch: {', '.join(missing)}. "
                "Bitte Pfad unter Programmeinstellungen (Strg+,) prüfen."
            )
            self.tool_warning_lbl.show()
            self.btn_export.setEnabled(False)
        else:
            self.tool_warning_lbl.hide()
            self.btn_export.setEnabled(True)

        self.output_edit.setText(str(self._default_output_path(fmt_key, ext)))

    def _browse_output(self):
        fmt_key, _label, ext, _req = self._current_format_spec()
        current = self.output_edit.text().strip()
        if fmt_key == "html_site":
            folder = QFileDialog.getExistingDirectory(self, "Zielordner für HTML-Projekt wählen", current)
            if folder:
                self.output_edit.setText(folder)
        else:
            path, _ = QFileDialog.getSaveFileName(self, "Zieldatei wählen", current, f"*{ext};;Alle Dateien (*)")
            if path:
                self.output_edit.setText(path)

    def _browse_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Briefkopf-Logo wählen", "", "Bilder (*.png *.jpg *.jpeg *.svg);;Alle Dateien (*)"
        )
        if path:
            self.letter_logo.setText(path)

    def _browse_cover(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "ePub-Cover wählen", "", "Bilder (*.jpg *.jpeg *.png);;Alle Dateien (*)"
        )
        if path:
            self.pandoc_cover.setText(path)

    def _browse_css(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "CSS-Stylesheet wählen", str(TEMPLATES_DIR), "CSS (*.css);;Alle Dateien (*)"
        )
        if path:
            self.pandoc_css.setText(path)

    # ------------------------------------------------------------------
    # Export ausführen
    # ------------------------------------------------------------------
    def _run_export(self):
        fmt_key, _label, _ext, _req = self._current_format_spec()
        out_str = self.output_edit.text().strip()
        if not out_str:
            QMessageBox.warning(self, "Export", "Bitte gib einen Zielpfad an.")
            return

        if fmt_key == "pdf_letter":
            self._save_letter_metadata_to_doc()

        chapters: list[tuple[str, str]] | None = None
        if self.rb_project.isChecked() and self.project is not None:
            chapters = self.exporter.collect_project_chapters(self.project)
            djot_text = self.exporter.merge_chapters_djot(chapters)
        else:
            djot_text = self.current_text

        if fmt_key == "pdf_letter":
            tpl_str = str(self.letter_template.currentData() or "").strip()
        elif fmt_key == "pdf_book":
            tpl_str = str(self.book_template.currentData() or "").strip()
        else:
            tpl_str = ""

        logo_str = self.letter_logo.text().strip()
        cover_str = self.pandoc_cover.text().strip()
        css_str = self.pandoc_css.text().strip()

        rec_lines = [
            self.letter_rec_name.text().strip(),
            self.letter_rec_street.text().strip(),
            self.letter_rec_city.text().strip(),
            self.letter_rec_country.text().strip().upper(),
        ]
        rec_combined = "\n".join(line for line in rec_lines if line)

        # Projekt- / Dokumentordner für Medien (bilder/) und literatur.bib ermitteln
        res_dir = None
        if self.project is not None:
            res_dir = getattr(self.project, "root_dir", self.project.root)
        elif self.current_doc is not None and self.current_doc.path:
            res_dir = self.current_doc.path.parent

        bib_path = None
        if self.project is not None:
            proj_root = getattr(self.project, "root_dir", self.project.root)
            cand = proj_root / "literatur.bib"
            if cand.exists():
                bib_path = cand
        if bib_path is None and self.current_doc is not None:
            cand = self.current_doc.path.parent / "literatur.bib"
            if cand.exists():
                bib_path = cand

        typst_extra = {
            "sender_city": self.letter_sender_city.text().strip(),
            "sender_country": self.letter_sender_country.text().strip(),
            "recipient_name": self.letter_rec_name.text().strip(),
            "recipient_street": self.letter_rec_street.text().strip(),
            "recipient_city": self.letter_rec_city.text().strip(),
            "recipient_country": self.letter_rec_country.text().strip(),
            "footer_cols": str(self.footer_cols_spin.value()),
            "footer_1": self.footer_col1.toPlainText().strip(),
            "footer_2": self.footer_col2.toPlainText().strip(),
            "footer_3": self.footer_col3.toPlainText().strip(),
            # Tabellen-Styling (table_style.typ)
            "table_border": str(self.table_border_combo.currentData() or "booktabs"),
            "table_zebra": str(self.table_zebra_combo.currentData() or "none"),
            "table_header_bg": self._table_header_color if self.chk_table_header_bg.isChecked() else "none",
            "table_zebra_bg": "#F5F3EE",
            "table_density": str(self.table_density_combo.currentData() or "normal"),
            "table_caption_pos": str(self.table_caption_combo.currentData() or "top"),
            "notes_mode": str(self.book_notes_mode.currentData() or "footnotes"),
            "endnotes_links": "true" if self.book_notes_links.isChecked() else "false",
            "endnotes_title": self.book_endnotes_title.text().strip(),
            
        }

        toc_depth = int(
            (self.book_toc_depth if fmt_key == "pdf_book" else self.pandoc_toc_depth).currentData() or 2
        )

        options = ExportOptions(
            format_key=fmt_key,
            output_path=Path(out_str),
            title=(self.book_title.text() if fmt_key == "pdf_book" else self.pandoc_title.text()).strip(),
            subtitle=(self.book_subtitle.text() if fmt_key == "pdf_book" else self.pandoc_subtitle.text()).strip(),
            author=(self.book_author.text() if fmt_key == "pdf_book" else self.pandoc_author.text()).strip(),
            imprint=self.book_imprint.text().strip() if fmt_key == "pdf_book" else "",
            lang=self.project_lang,
            paper=str(self.book_paper.currentData() or "a5"),
            columns=self.book_columns.value(),
            font_size=self.book_font_size.value(),
            margin_inside=self.book_margin_in.value(),
            margin_outside=self.book_margin_out.value(),
            include_toc=self.book_toc.isChecked() if fmt_key == "pdf_book" else self.pandoc_toc.isChecked(),
            toc_depth=toc_depth,
            template_path=Path(tpl_str) if tpl_str else None,
            sender_name=self.letter_sender_name.text().strip(),
            sender_address=self.letter_sender_addr.text().strip(),
            sender_contact=self.letter_sender_contact.text().strip(),
            recipient=rec_combined,
            subject=self.letter_subject.text().strip(),
            letter_date=self.letter_date.text().strip(),
            reference=self.letter_ref.text().strip(),
            footer_text=self.footer_col1.toPlainText().strip(),
            logo_path=Path(logo_str) if logo_str else None,
            fold_marks=self.letter_fold_marks.isChecked(),
            cover_path=Path(cover_str) if cover_str else None,
            css_path=Path(css_str) if css_str else None,
            resource_dir=res_dir,
            typst_extra_inputs=typst_extra,
            bibliography_path=bib_path,
            csl_path=Path(csl_str) if (csl_str := str(self.csl_combo.currentData() or "").strip()) else None,
            include_bibliography=self.chk_bibliography.isChecked(),
        )

        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            result_path = self.exporter.export_djot(djot_text, options, chapters=chapters)
        except ExportError as exc:
            self.unsetCursor()
            QMessageBox.critical(self, "Export fehlgeschlagen", str(exc))
            return
        self.unsetCursor()

        if self.chk_open_after.isChecked():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(result_path.resolve())))

        QMessageBox.information(self, "Export erfolgreich", f"Datei wurde erstellt:\n{result_path}")
        self.accept()

    def _apply_styles(self):
        self.setStyleSheet("""
            QDialog { background-color: #EFECE2; color: #2B2A27; }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #CFC7B4;
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 6px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: #4A463E;
            }
            QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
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
                padding: 5px 12px;
            }
            QPushButton:hover { background-color: #D8CEB8; }
        """)