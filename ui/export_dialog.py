from __future__ import annotations

import inspect
import json
import threading
from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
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
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.document import DjotDocument
from core.exporter import (
    CSL_DIR,
    TEMPLATES_DIR,
    ExportError,
    Exporter,
    ExportOptions,
    is_helper_typst_file,
    list_available_typst_templates,
    resolve_csl_path,
)
from core.project import BookProject, resolve_export_defaults
from core.settings import AppSettings, get_default_documents_dir
from core.typst_params import TypstParam
from ui.typst_params_widget import TypstParamsWidget

try:
    from core.settings import get_user_data_dir
    _USER_DATA_DIR = get_user_data_dir()
except Exception:
    _USER_DATA_DIR = TEMPLATES_DIR.parent

FORMAT_SPECS: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("pdf_book", "PDF — Buchdruck (Typst)", ".pdf", ("pandoc", "typst")),
    ("pdf_letter", "PDF — Geschäftsbrief DIN 5008 (Typst)", ".pdf", ("pandoc", "typst")),
    ("epub", "eBook — ePub 3 (Pandoc)", ".epub", ("pandoc",)),
    ("html", "HTML — Einzelseite (Pandoc)", ".html", ("pandoc",)),
    ("html_site", "HTML — Projekt / Mini-CMS mit Navigation", "", ("pandoc",)),
    ("docx", "Microsoft Word — DOCX (Pandoc)", ".docx", ("pandoc",)),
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

# Typst-Hilfsmodule, die nicht als eigenständige Hauptvorlage im Dropdown erscheinen sollen
_TYPST_HELPER_EXACT = {
    "table_style.typ",
    "feinsatz.typ",
    "jahrbuch_bausteine.typ",
    "val_bausteine.typ",
}
_TYPST_HELPER_SUFFIXES = ("_style.typ", "_bausteine.typ", "_helper.typ", "_lib.typ")

EXPORT_PROFILES_PATH = _USER_DATA_DIR / "export_profiles.json"
SENDER_PROFILES_PATH = TEMPLATES_DIR.parent / "sender_profiles.json"
FOOTER_PROFILES_PATH = TEMPLATES_DIR.parent / "footer_profiles.json"


def _is_helper_typst_file(filename: str) -> bool:
    return is_helper_typst_file(filename)


class ExportDialog(QDialog):
    """Aufgeräumter 3-Tab-Export-Dialog (Schnellstart, Inhalt & Layout, Typografie & Quellen)."""

    # (chapter_path | None, line_1based, matched_text)
    jumpToLocationRequested = Signal(object, int, str)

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
        self._syncing_sender = False
        self._loading = False
        self._last_auto_output_path = ""
        self._resolved_defaults: dict = {}
        self._dynamic_param_widgets: dict[str, dict[str, tuple[TypstParam, QWidget]]] = {
            "pdf_book": {},
            "pdf_letter": {},
        }
        self._dynamic_param_boxes: dict[str, QGroupBox] = {}
        self._dynamic_param_views: dict[str, TypstParamsWidget] = {}

        self.setWindowTitle("Exportieren (Pandoc & Typst)")
        self.resize(680, 560)
        self._build_ui()
        self._prefill_defaults()
        self._rebuild_dynamic_params("pdf_book")
        self._rebuild_dynamic_params("pdf_letter")
        self._apply_table_preset("booktabs")
        self._load_export_profiles()
        self._on_format_changed()

    # ------------------------------------------------------------------
    # Haupt-Layout mit 3 klaren Tabs
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_quick_tab(), "Schnellstart")
        self.tabs.addTab(self._build_layout_tab(), "Inhalt & Layout")
        self.tabs.addTab(self._build_typo_tab(), "Typografie & Quellen")
        root.addWidget(self.tabs, stretch=1)

        self.tool_warning_lbl = QLabel("")
        self.tool_warning_lbl.setWordWrap(True)
        self.tool_warning_lbl.setStyleSheet("color: #B71C1C; font-weight: bold;")
        self.tool_warning_lbl.hide()
        root.addWidget(self.tool_warning_lbl)

        # Feste Aktionsleiste unter den Tabs
        bottom = QHBoxLayout()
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
    # Tab 1: Schnellstart (nur das Nötigste!)
    # ------------------------------------------------------------------
    def _build_quick_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 14, 12, 12)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        # 1. Gespeicherte Export-Profile (Presets)
        preset_row = QHBoxLayout()
        self.export_profile_combo = QComboBox()
        self.export_profile_combo.currentIndexChanged.connect(self._on_export_profile_selected)
        btn_save_ep = QPushButton("Speichern…")
        btn_save_ep.setToolTip("Aktuelle Einstellungen aus allen Tabs als wiederverwendbares Profil sichern")
        btn_save_ep.clicked.connect(self._save_export_profile)
        btn_del_ep = QPushButton("✕")
        btn_del_ep.setFixedWidth(28)
        btn_del_ep.setToolTip("Ausgewähltes Export-Profil löschen")
        btn_del_ep.clicked.connect(self._delete_export_profile)
        preset_row.addWidget(self.export_profile_combo, stretch=1)
        preset_row.addWidget(btn_save_ep)
        preset_row.addWidget(btn_del_ep)
        form.addRow("Export-Profil:", preset_row)

        # 2. Quelle
        src_row = QHBoxLayout()
        self.rb_current = QRadioButton("Aktuelles Dokument")
        self.rb_project = QRadioButton("Gesamtes Buchprojekt (alle Kapitel)")
        self.rb_current.setChecked(True)
        if self.project is None or not self.project.chapters:
            self.rb_project.setEnabled(False)
            self.rb_project.setToolTip("Kein Buchprojekt geöffnet.")
        self.rb_current.toggled.connect(self._on_source_changed)
        self.rb_project.toggled.connect(self._on_source_changed)
        src_row.addWidget(self.rb_current)
        src_row.addWidget(self.rb_project)
        src_row.addStretch()
        form.addRow("Quelle:", src_row)

        # 3. Format
        self.format_combo = QComboBox()
        for key, label, _ext, req_tools in FORMAT_SPECS:
            missing = [t for t in req_tools if not self.tools_ok.get(t, False)]
            display = f"{label}  [fehlt: {', '.join(missing)}]" if missing else label
            self.format_combo.addItem(display, userData=key)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        form.addRow("Format:", self.format_combo)

        # 4. Typst-Vorlage (nur bei PDF sichtbar)
        self.book_template = QComboBox()
        self._populate_typst_templates(self.book_template, default_name="buch_druck.typ")
        self.book_template.currentIndexChanged.connect(self._on_book_template_changed)

        self.letter_template = QComboBox()
        self._populate_typst_templates(self.letter_template, default_name="brief_geschaeftlich.typ", prefix="brief")
        self.letter_template.currentIndexChanged.connect(self._on_letter_template_changed)

        self.tpl_label = QLabel("Vorlage:")
        self.tpl_stack = QStackedWidget()
        self.tpl_stack.setMaximumHeight(32)
        self.tpl_stack.addWidget(self.book_template)    # 0: Buch
        self.tpl_stack.addWidget(self.letter_template)  # 1: Brief
        form.addRow(self.tpl_label, self.tpl_stack)

        # 5. Kontextabhängiger Schnell-Schalter (Buch: Vorspann | Brief: Absender-Profil)
        self.quick_opt_label = QLabel("Vorspann:")
        self.quick_opt_stack = QStackedWidget()
        self.quick_opt_stack.setMaximumHeight(32)

        # Index 0: Buch-PDF -> Vorspann/Titelei-Schalter
        self.chk_frontmatter = QCheckBox("Mit Vorspann / Titelei (Titelblatt, Impressum)")
        self.chk_frontmatter.setChecked(False)
        self.chk_frontmatter.toggled.connect(self._refresh_summary)
        self.quick_opt_stack.addWidget(self.chk_frontmatter)

        # Index 1: Brief-PDF -> Absender-Profil-Schnellwahl
        self.quick_sender_combo = QComboBox()
        self.quick_sender_combo.currentIndexChanged.connect(self._on_quick_sender_changed)
        self.quick_opt_stack.addWidget(self.quick_sender_combo)

        form.addRow(self.quick_opt_label, self.quick_opt_stack)

        # 6. Zielpfad
        out_row = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.btn_browse_out = QPushButton("Durchsuchen…")
        self.btn_browse_out.clicked.connect(self._browse_output)
        out_row.addWidget(self.output_edit, stretch=1)
        out_row.addWidget(self.btn_browse_out)
        form.addRow("Ziel:", out_row)

        self.chk_open_after = QCheckBox("Nach dem Export direkt öffnen")
        self.chk_open_after.setChecked(True)
        form.addRow("", self.chk_open_after)

        # Generische Plugin-Export-Hooks (Plugin-API v2.1 — z. B. Druckvorstufe PDF/X)
        self._plugin_export_hooks: list[dict[str, Any]] = []
        pm = getattr(self.exporter, "plugin_manager", None)
        reg_hooks = getattr(pm, "export_dialog_hooks", None) if pm is not None else None
        if isinstance(reg_hooks, dict):
            for hid, meta in reg_hooks.items():
                factory = meta.get("factory")
                if not callable(factory):
                    continue
                try:
                    built = factory(self)
                except Exception:
                    continue
                if not isinstance(built, dict):
                    continue
                widget = built.get("widget")
                if not isinstance(widget, QWidget):
                    continue
                label_txt = str(built.get("label") or "").strip()
                lbl_widget = QLabel(label_txt) if label_txt else None
                if lbl_widget is not None:
                    form.addRow(lbl_widget, widget)
                else:
                    form.addRow("", widget)
                self._plugin_export_hooks.append(
                    {
                        "hook_id": hid,
                        "formats": tuple(meta.get("formats") or ()),
                        "label_widget": lbl_widget,
                        "widget": widget,
                        "is_active": built.get("is_active"),
                        "on_format_changed": built.get("on_format_changed"),
                        "apply_to_options": built.get("apply_to_options"),
                        "post_export": built.get("post_export"),
                    }
                )

        layout.addLayout(form)
        layout.addStretch()

        # Dezente Zusammenfassung der aktiven Detail-Einstellungen aus Tab 2 & 3
        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("color: #6B665C; font-size: 11px; padding: 6px 2px;")
        layout.addWidget(self.summary_label)

        return tab

    # ------------------------------------------------------------------
    # Tab 2: Inhalt & Layout (formatabhängig)
    # ------------------------------------------------------------------
    def _build_layout_tab(self) -> QWidget:
        tab = QWidget()
        vbox = QVBoxLayout(tab)
        vbox.setContentsMargins(8, 8, 8, 8)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_book_page())    # Index 0: pdf_book
        self.stack.addWidget(self._build_letter_page())  # Index 1: pdf_letter
        self.stack.addWidget(self._build_pandoc_page())  # Index 2: epub/html/odt/latex/icml/md
        vbox.addWidget(self.stack)

        return tab

    def _build_book_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(6, 8, 10, 6)
        vbox.setSpacing(10)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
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
        self.book_paper.addItem("Jahrbuch (170 × 240 mm)", userData="jahrbuch")
        self.book_paper.addItem("Taschenbuch (135 × 215 mm)", userData="taschenbuch")
        self.book_paper.addItem("DIN A4 (210 × 297 mm)", userData="a4")
        self.book_paper.currentIndexChanged.connect(self._refresh_summary)
        form.addRow("Seitengröße:", self.book_paper)

        row_cols = QHBoxLayout()
        self.book_columns = QSpinBox()
        self.book_columns.setRange(1, 2)
        self.book_columns.setValue(1)
        self.book_columns.valueChanged.connect(self._refresh_summary)
        self.book_font_size = QDoubleSpinBox()
        self.book_font_size.setRange(8.0, 16.0)
        self.book_font_size.setSingleStep(0.5)
        self.book_font_size.setSuffix(" pt")
        self.book_font_size.setValue(10.5)
        self.book_font_size.valueChanged.connect(self._refresh_summary)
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

        toc_row = QHBoxLayout()
        self.book_toc = QCheckBox("Inhaltsverzeichnis am Anfang einfügen")
        self.book_toc_depth = QComboBox()
        for lvl in range(1, 7):
            self.book_toc_depth.addItem(f"bis Ebene {lvl}", userData=lvl)
        self.book_toc_depth.setCurrentIndex(1)
        self.book_toc_depth.setEnabled(False)
        self.book_toc.toggled.connect(self.book_toc_depth.setEnabled)
        self.book_toc.toggled.connect(self._refresh_summary)

        toc_row.addWidget(self.book_toc)
        toc_row.addWidget(self.book_toc_depth)
        toc_row.addStretch()
        form.addRow("", toc_row)

        vbox.addLayout(form)
        self.book_tpl_params_group = self._create_dynamic_params_group("pdf_book")
        vbox.addWidget(self.book_tpl_params_group)
        vbox.addStretch()

        scroll.setWidget(page)
        return scroll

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

        self.letter_tpl_params_group = self._create_dynamic_params_group("pdf_letter")
        form.addRow(self.letter_tpl_params_group)

        self._load_sender_profiles()
        self._load_footer_profiles()
        self._update_footer_columns_ui()

        scroll.setWidget(page)
        return scroll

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
        self.pandoc_toc_depth.setCurrentIndex(1)
        self.pandoc_toc_depth.setEnabled(False)
        self.pandoc_toc.toggled.connect(self.pandoc_toc_depth.setEnabled)
        self.pandoc_toc.toggled.connect(self._refresh_summary)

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

        self.icml_hint_lbl = QLabel(
            "InDesign-Hinweis: Eigene Djot-DIVs (z. B. ::: kasten) werden beim ICML-Export "
            "automatisch als benannte Absatzformate (ParagraphStyle/kasten) angelegt und lassen "
            "sich in InDesign direkt durch bestehende Formate ersetzen."
        )
        self.icml_hint_lbl.setWordWrap(True)
        self.icml_hint_lbl.setStyleSheet("color: #5C5850; font-size: 11px; padding-top: 6px;")
        self.icml_hint_lbl.hide()
        form.addRow("", self.icml_hint_lbl)

        return page

    # ------------------------------------------------------------------
    # Tab 3: Typografie & Quellen (Anmerkungen, Tabellen, CSL)
    # ------------------------------------------------------------------
    def _build_typo_tab(self) -> QWidget:
        tab = QWidget()
        vbox = QVBoxLayout(tab)
        vbox.setContentsMargins(10, 12, 10, 10)
        vbox.setSpacing(12)

        # 1. Anmerkungen (Fußnoten vs. Endnoten)
        self.notes_group = QGroupBox("Anmerkungen (Buch-PDF / Typst)")
        notes_form = QFormLayout(self.notes_group)
        notes_form.setContentsMargins(10, 8, 10, 8)
        notes_form.setSpacing(6)

        notes_row = QHBoxLayout()
        self.book_notes_mode = QComboBox()
        self.book_notes_mode.addItem("Fußnoten (unten auf der Seite)", userData="footnotes")
        self.book_notes_mode.addItem("Endnoten (vor Literaturverzeichnis)", userData="end_before_refs")
        self.book_notes_mode.addItem("Endnoten (nach Literaturverzeichnis)", userData="end_after_refs")
        self.book_notes_mode.addItem("Endnoten (jeweils am Kapitelende)", userData="chapter")
        
        
        self.book_notes_links = QCheckBox("Klickbare Endnoten-Sprungmarken")
        self.book_notes_links.setChecked(True)
        self.book_notes_links.setVisible(False)

        self.book_endnotes_title_lbl = QLabel("Endnoten-Titel:")
        self.book_endnotes_title = QLineEdit()
        self.book_endnotes_title.setPlaceholderText("Standard: Anmerkungen (z. B. Endnoten, Quellen & Anmerkungen)")
        self.book_endnotes_title_lbl.setVisible(False)
        self.book_endnotes_title.setVisible(False)

        def _toggle_endnote_fields():
            is_endnotes = str(self.book_notes_mode.currentData() or "footnotes") != "footnotes"
            self.book_notes_links.setVisible(is_endnotes)
            self.book_endnotes_title_lbl.setVisible(is_endnotes)
            self.book_endnotes_title.setVisible(is_endnotes)
            self._refresh_summary()

        self.book_notes_mode.currentIndexChanged.connect(_toggle_endnote_fields)
        notes_row.addWidget(self.book_notes_mode, stretch=1)
        notes_row.addWidget(self.book_notes_links)
        notes_form.addRow("Position:", notes_row)
        notes_form.addRow(self.book_endnotes_title_lbl, self.book_endnotes_title)
        
        
        

        # self.book_notes_links = QCheckBox("Klickbare Sprungmarken")
        # self.book_notes_links.setChecked(True)
        # self.book_notes_links.setEnabled(False)

        # self.book_endnotes_title = QLineEdit()
        # self.book_endnotes_title.setPlaceholderText("Standard: Anmerkungen (z. B. Endnoten, Quellen & Anmerkungen)")
        # self.book_endnotes_title.setEnabled(False)

        # def _toggle_endnote_fields():
            # is_endnotes = str(self.book_notes_mode.currentData() or "footnotes") != "footnotes"
            # self.book_notes_links.setEnabled(is_endnotes)
            # self.book_endnotes_title.setEnabled(is_endnotes)
            # self._refresh_summary()

        # self.book_notes_mode.currentIndexChanged.connect(_toggle_endnote_fields)
        # notes_row.addWidget(self.book_notes_mode, stretch=1)
        # notes_row.addWidget(self.book_notes_links)
        # notes_form.addRow("Position:", notes_row)
        # notes_form.addRow("Endnoten-Titel:", self.book_endnotes_title)
        vbox.addWidget(self.notes_group)

        # 2. Tabellen-Stil (PDF / Typst)
        self.table_style_group = self._build_table_style_group()
        vbox.addWidget(self.table_style_group)

        # 3. Zitierstil (CSL) & Literaturverzeichnis
        cite_group = QGroupBox("Quellen & Literaturverzeichnis (BibTeX / CSL)")
        cite_form = QFormLayout(cite_group)
        cite_form.setContentsMargins(10, 8, 10, 8)
        cite_form.setSpacing(6)

        csl_row = QHBoxLayout()
        self.csl_combo = QComboBox()
        self._populate_csl_styles()
        self.csl_combo.currentIndexChanged.connect(self._refresh_summary)
        self.btn_download_csl = QPushButton("+ Stil laden…")
        self.btn_download_csl.setToolTip("Weitere CSL-Zitierstile (z. B. Deutsche Sprache, RGK/DAI, APA) herunterladen")
        self.btn_download_csl.clicked.connect(self._open_csl_downloader)
        csl_row.addWidget(self.csl_combo, stretch=1)
        csl_row.addWidget(self.btn_download_csl)
        cite_form.addRow("Zitierstil (CSL):", csl_row)

        self.chk_bibliography = QCheckBox("Literaturverzeichnis am Ende anfügen")
        self.chk_bibliography.setChecked(True)
        self.chk_bibliography.toggled.connect(self._refresh_summary)
        cite_form.addRow("", self.chk_bibliography)
        vbox.addWidget(cite_group)

        vbox.addStretch()
        return tab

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
        self._refresh_summary()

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
                f"background-color: {self._table_header_color}; color: #2B2A27; "
                "border: 1px solid #9E9583; border-radius: 4px; padding: 3px 6px;"
            )
        else:
            self.btn_table_header_color.setStyleSheet("")

    # ------------------------------------------------------------------
    # Export-Profile (Presets für alle Tabs)
    # ------------------------------------------------------------------
    def _load_export_profiles(self, select_name: str = ""):
        profiles = self._read_json_profiles(EXPORT_PROFILES_PATH)
        self.export_profile_combo.blockSignals(True)
        self.export_profile_combo.clear()
        self.export_profile_combo.addItem("— Gespeichertes Export-Profil wählen —", userData="")
        for name in sorted(profiles.keys()):
            self.export_profile_combo.addItem(name, userData=name)
        if select_name:
            idx = self.export_profile_combo.findData(select_name)
            if idx >= 0:
                self.export_profile_combo.setCurrentIndex(idx)
        self.export_profile_combo.blockSignals(False)

    def _collect_export_profile(self) -> dict:
        return {
            "format_key": str(self.format_combo.currentData() or "pdf_book"),
            "book_template": self.book_template.currentText().strip(),
            "letter_template": self.letter_template.currentText().strip(),
            "frontmatter": self.chk_frontmatter.isChecked(),
            "paper": str(self.book_paper.currentData() or "a5"),
            "columns": self.book_columns.value(),
            "font_size": self.book_font_size.value(),
            "margin_inside": self.book_margin_in.value(),
            "margin_outside": self.book_margin_out.value(),
            "book_toc": self.book_toc.isChecked(),
            "book_toc_depth": int(self.book_toc_depth.currentData() or 2),
            "pandoc_toc": self.pandoc_toc.isChecked(),
            "pandoc_toc_depth": int(self.pandoc_toc_depth.currentData() or 2),
            "notes_mode": str(self.book_notes_mode.currentData() or "footnotes"),
            "notes_links": self.book_notes_links.isChecked(),
            "endnotes_title": self.book_endnotes_title.text().strip(),
            "table_preset": str(self.table_preset_combo.currentData() or "booktabs"),
            "table_border": str(self.table_border_combo.currentData() or "booktabs"),
            "table_zebra": str(self.table_zebra_combo.currentData() or "none"),
            "table_header_bg": self._table_header_color if self.chk_table_header_bg.isChecked() else "none",
            "table_density": str(self.table_density_combo.currentData() or "normal"),
            "table_caption_pos": str(self.table_caption_combo.currentData() or "top"),
            "csl_label": self.csl_combo.currentText().strip(),
            "include_bibliography": self.chk_bibliography.isChecked(),
            "sender_profile": str(self.sender_profile_combo.currentData() or ""),
            "footer_profile": str(self.footer_profile_combo.currentData() or ""),
            "fold_marks": self.letter_fold_marks.isChecked(),
            "template_params": self._collect_dynamic_typst_inputs(
                str(self.format_combo.currentData() or "pdf_book")
            ),
        }

    def _on_export_profile_selected(self):
        name = str(self.export_profile_combo.currentData() or "")
        if not name:
            return
        prof = self._read_json_profiles(EXPORT_PROFILES_PATH).get(name)
        if not isinstance(prof, dict):
            return

        idx_fmt = self.format_combo.findData(prof.get("format_key", "pdf_book"))
        if idx_fmt >= 0:
            self.format_combo.setCurrentIndex(idx_fmt)

        if prof.get("book_template"):
            idx = self.book_template.findText(str(prof["book_template"]))
            if idx >= 0:
                self.book_template.setCurrentIndex(idx)
        if prof.get("letter_template"):
            idx = self.letter_template.findText(str(prof["letter_template"]))
            if idx >= 0:
                self.letter_template.setCurrentIndex(idx)

        self.chk_frontmatter.setChecked(bool(prof.get("frontmatter", False)))

        idx_p = self.book_paper.findData(prof.get("paper", "a5"))
        if idx_p >= 0:
            self.book_paper.setCurrentIndex(idx_p)
        if "columns" in prof:
            self.book_columns.setValue(int(prof["columns"]))
        if "font_size" in prof:
            self.book_font_size.setValue(float(prof["font_size"]))
        if "margin_inside" in prof:
            self.book_margin_in.setValue(float(prof["margin_inside"]))
        if "margin_outside" in prof:
            self.book_margin_out.setValue(float(prof["margin_outside"]))

        self.book_toc.setChecked(bool(prof.get("book_toc", False)))
        idx_bd = self.book_toc_depth.findData(int(prof.get("book_toc_depth", 2)))
        if idx_bd >= 0:
            self.book_toc_depth.setCurrentIndex(idx_bd)

        self.pandoc_toc.setChecked(bool(prof.get("pandoc_toc", False)))
        idx_pd = self.pandoc_toc_depth.findData(int(prof.get("pandoc_toc_depth", 2)))
        if idx_pd >= 0:
            self.pandoc_toc_depth.setCurrentIndex(idx_pd)

        idx_nm = self.book_notes_mode.findData(prof.get("notes_mode", "footnotes"))
        if idx_nm >= 0:
            self.book_notes_mode.setCurrentIndex(idx_nm)
        self.book_notes_links.setChecked(bool(prof.get("notes_links", True)))
        self.book_endnotes_title.setText(str(prof.get("endnotes_title", "")))

        idx_tp = self.table_preset_combo.findData(prof.get("table_preset", "booktabs"))
        if idx_tp >= 0:
            self.table_preset_combo.setCurrentIndex(idx_tp)
        for combo, key in (
            (self.table_border_combo, "table_border"),
            (self.table_zebra_combo, "table_zebra"),
            (self.table_density_combo, "table_density"),
            (self.table_caption_combo, "table_caption_pos"),
        ):
            idx = combo.findData(prof.get(key))
            if idx >= 0:
                combo.setCurrentIndex(idx)

        bg = str(prof.get("table_header_bg", "#EAE6DC"))
        if bg == "none":
            self.chk_table_header_bg.setChecked(False)
        else:
            self._table_header_color = bg
            self.chk_table_header_bg.setChecked(True)
        self._update_header_color_btn()

        if prof.get("csl_label"):
            idx_c = self.csl_combo.findText(str(prof["csl_label"]))
            if idx_c >= 0:
                self.csl_combo.setCurrentIndex(idx_c)
        self.chk_bibliography.setChecked(bool(prof.get("include_bibliography", True)))

        if prof.get("sender_profile"):
            idx_s = self.sender_profile_combo.findData(str(prof["sender_profile"]))
            if idx_s >= 0:
                self.sender_profile_combo.setCurrentIndex(idx_s)
        if prof.get("footer_profile"):
            idx_f = self.footer_profile_combo.findData(str(prof["footer_profile"]))
            if idx_f >= 0:
                self.footer_profile_combo.setCurrentIndex(idx_f)
        self.letter_fold_marks.setChecked(bool(prof.get("fold_marks", True)))

        tpl_params = prof.get("template_params")
        if isinstance(tpl_params, dict):
            fmt_key = str(self.format_combo.currentData() or "pdf_book")
            self._apply_dynamic_typst_inputs(fmt_key, tpl_params)

        self._refresh_summary()

    def _save_export_profile(self):
        current = str(self.export_profile_combo.currentData() or "")
        name, ok = QInputDialog.getText(
            self,
            "Export-Profil speichern",
            "Profilname (z. B. Jahrbuch-Probe, Jahrbuch komplett, Roman A5, InDesign):",
            text=current,
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        profiles = self._read_json_profiles(EXPORT_PROFILES_PATH)
        profiles[name] = self._collect_export_profile()
        self._write_json_profiles(EXPORT_PROFILES_PATH, profiles)
        self._load_export_profiles(select_name=name)

    def _delete_export_profile(self):
        name = str(self.export_profile_combo.currentData() or "")
        if not name:
            return
        profiles = self._read_json_profiles(EXPORT_PROFILES_PATH)
        if name in profiles:
            del profiles[name]
            self._write_json_profiles(EXPORT_PROFILES_PATH, profiles)
            self._load_export_profiles()

    # ------------------------------------------------------------------
    # Dynamische Typst-Vorlagen-Optionen (@param-Rückkanal, D3a / Spec 004 AP 2)
    # ------------------------------------------------------------------
    def _create_dynamic_params_group(self, scope: str) -> QGroupBox:
        box = QGroupBox("Vorlagen-Optionen")
        vbox = QVBoxLayout(box)
        vbox.setContentsMargins(10, 8, 10, 8)
        vbox.setSpacing(6)
        params_widget = TypstParamsWidget(box)
        params_widget.valuesChanged.connect(lambda _vals: self._refresh_summary())
        vbox.addWidget(params_widget)
        box.setVisible(False)
        self._dynamic_param_boxes[scope] = box
        self._dynamic_param_views[scope] = params_widget
        return box

    def _collect_template_metadata(self) -> dict[str, str]:
        meta: dict[str, str] = {}
        if self.project is not None:
            if self.project.title:
                meta["titel"] = self.project.title
                meta["title"] = self.project.title
            author = str(getattr(self.project, "author", "") or "").strip()
            if author:
                meta["autor"] = author
                meta["author"] = author
        if self.current_doc is not None and isinstance(self.current_doc.metadata, dict):
            for k, v in self.current_doc.metadata.items():
                if v is None:
                    continue
                val = str(v).strip()
                if val:
                    meta[str(k)] = val
                    meta[str(k).lower()] = val
        if hasattr(self, "book_title") and self.book_title.text().strip():
            meta.setdefault("titel", self.book_title.text().strip())
            meta.setdefault("title", self.book_title.text().strip())
        if hasattr(self, "book_author") and self.book_author.text().strip():
            meta.setdefault("autor", self.book_author.text().strip())
            meta.setdefault("author", self.book_author.text().strip())
        return meta

    def _rebuild_dynamic_params(self, scope: str) -> None:
        box = self._dynamic_param_boxes.get(scope)
        params_view = self._dynamic_param_views.get(scope)
        if box is None or params_view is None:
            return

        combo = self.book_template if scope == "pdf_book" else self.letter_template
        tpl_str = str(combo.currentData() or "").strip()
        if not tpl_str:
            params_view.clear()
            self._dynamic_param_widgets[scope] = {}
            box.setVisible(False)
            return

        meta = self._collect_template_metadata()
        params = params_view.load_template(tpl_str, metadata=meta)
        self._dynamic_param_widgets[scope] = params_view.param_widgets
        if not params:
            box.setVisible(False)
            return

        box.setTitle(f"Vorlagen-Optionen ({Path(tpl_str).name})")
        box.setVisible(True)

    def _collect_dynamic_typst_inputs(self, scope: str) -> dict[str, str]:
        params_view = self._dynamic_param_views.get(scope)
        return params_view.get_values() if params_view is not None else {}

    def _apply_dynamic_typst_inputs(self, scope: str, values: dict) -> None:
        params_view = self._dynamic_param_views.get(scope)
        if params_view is not None:
            params_view.set_values(values)

    # ------------------------------------------------------------------
    # Vorlagen & Profile (Absender + Fußzeile)
    # ------------------------------------------------------------------
    def _on_book_template_changed(self):
        """Belegt beim Auswählen einer Jahrbuch-Vorlage automatisch das Jahrbuch-Format (170 × 240 mm) vor."""
        if not self._loading:
            tpl_name = self.book_template.currentText().strip().lower()
            if "jahrbuch" in tpl_name or "mitteilungen" in tpl_name:
                idx = self.book_paper.findData("jahrbuch")
                if idx >= 0:
                    self.book_paper.setCurrentIndex(idx)
            self._rebuild_dynamic_params("pdf_book")
        self._refresh_summary()

    def _on_letter_template_changed(self):
        if not self._loading:
            self._rebuild_dynamic_params("pdf_letter")
        self._refresh_summary()

    def _populate_typst_templates(self, combo: QComboBox, default_name: str, prefix: str = ""):
        combo.clear()
        for typ_file in list_available_typst_templates(prefix=prefix):
            combo.addItem(typ_file.name, userData=str(typ_file))
        idx = combo.findText(default_name)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _populate_csl_styles(self, select_path: Path | None = None):
        from core.exporter import list_available_csl_files

        prev_data = str(self.csl_combo.currentData() or "") if select_path is None else str(select_path)
        self.csl_combo.clear()
        self.csl_combo.addItem("— Pandoc-Standard (ohne CSL) —", userData="")

        proj_root = None
        if self.project is not None:
            proj_root = getattr(self.project, "root_dir", self.project.root)

        for label, csl_file in list_available_csl_files(proj_root):
            self.csl_combo.addItem(label, userData=str(csl_file))

        if select_path is not None:
            idx = self.csl_combo.findData(str(select_path))
            if idx >= 0:
                self.csl_combo.setCurrentIndex(idx)
                return

        if prev_data:
            idx = self.csl_combo.findData(prev_data)
            if idx >= 0:
                self.csl_combo.setCurrentIndex(idx)
                return

        for i in range(self.csl_combo.count()):
            if "stadtarchiv" in self.csl_combo.itemText(i).lower():
                self.csl_combo.setCurrentIndex(i)
                break

    def _open_csl_downloader(self) -> None:
        from ui.resource_downloader_dialog import ResourceDownloaderDialog

        theme = getattr(self.parent(), "theme", None)
        dlg = ResourceDownloaderDialog(
            self.settings,
            initial_category="csl",
            theme=theme,
            parent=self,
        )
        dlg.exec()
        if dlg.downloaded_files:
            newest = dlg.downloaded_files[-1]
            self._populate_csl_styles(select_path=newest if newest.suffix.lower() == ".csl" else None)
            self._refresh_summary()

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
        for combo in (self.sender_profile_combo, self.quick_sender_combo):
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("— Absender-Profil wählen —", userData="")
            for name in sorted(profiles.keys()):
                combo.addItem(name, userData=name)
            if select_name:
                idx = combo.findData(select_name)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            combo.blockSignals(False)

    def _on_quick_sender_changed(self):
        if self._syncing_sender:
            return
        name = str(self.quick_sender_combo.currentData() or "")
        self._syncing_sender = True
        idx = self.sender_profile_combo.findData(name)
        if idx >= 0:
            self.sender_profile_combo.setCurrentIndex(idx)
        self._syncing_sender = False
        self._on_sender_profile_selected()

    def _on_sender_profile_selected(self):
        name = str(self.sender_profile_combo.currentData() or "")
        if not self._syncing_sender:
            self._syncing_sender = True
            idx_q = self.quick_sender_combo.findData(name)
            if idx_q >= 0:
                self.quick_sender_combo.setCurrentIndex(idx_q)
            self._syncing_sender = False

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
        self._refresh_summary()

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
        self._loading = True
        try:
            resolved = resolve_export_defaults(self.settings, self.project)
            self._resolved_defaults = dict(resolved)

            # 1. Zweistufige Export-Defaults anwenden (Projekt > Global > Basis)
            idx_fmt = self.format_combo.findData(resolved["format_key"])
            if idx_fmt >= 0:
                self.format_combo.setCurrentIndex(idx_fmt)

            tpl_name = str(resolved.get("template_name") or "").strip()
            if tpl_name:
                idx_bt = self.book_template.findText(tpl_name)
                if idx_bt >= 0:
                    self.book_template.setCurrentIndex(idx_bt)
                idx_lt = self.letter_template.findText(tpl_name)
                if idx_lt >= 0:
                    self.letter_template.setCurrentIndex(idx_lt)

            idx_paper = self.book_paper.findData(resolved["paper"])
            if idx_paper >= 0:
                self.book_paper.setCurrentIndex(idx_paper)

            self.book_columns.setValue(int(resolved["columns"]))
            self.book_font_size.setValue(float(resolved["font_size"]))
            self.book_margin_in.setValue(float(resolved["margin_inside"]))
            self.book_margin_out.setValue(float(resolved["margin_outside"]))
            self.chk_frontmatter.setChecked(bool(resolved.get("include_frontmatter", False)))

            inc_toc = bool(resolved["include_toc"])
            self.book_toc.setChecked(inc_toc)
            self.pandoc_toc.setChecked(inc_toc)
            toc_depth = int(resolved["toc_depth"])
            idx_bd = self.book_toc_depth.findData(toc_depth)
            if idx_bd >= 0:
                self.book_toc_depth.setCurrentIndex(idx_bd)
            idx_pd = self.pandoc_toc_depth.findData(toc_depth)
            if idx_pd >= 0:
                self.pandoc_toc_depth.setCurrentIndex(idx_pd)

            idx_nm = self.book_notes_mode.findData(resolved["notes_mode"])
            if idx_nm >= 0:
                self.book_notes_mode.setCurrentIndex(idx_nm)

            csl_ref = str(resolved.get("csl_style") or "").strip()
            if csl_ref == "__none__":
                self.csl_combo.setCurrentIndex(0)
            elif csl_ref:
                proj_root = (
                    getattr(self.project, "root_dir", self.project.root)
                    if self.project is not None
                    else None
                )
                ref_name = Path(csl_ref).name.lower()
                matched_idx = -1
                for i in range(self.csl_combo.count()):
                    item_data = str(self.csl_combo.itemData(i) or "").strip()
                    if item_data and (item_data == csl_ref or Path(item_data).name.lower() == ref_name):
                        matched_idx = i
                        break
                if matched_idx < 0:
                    resolved_csl = resolve_csl_path(csl_ref, proj_root)
                    if resolved_csl is not None:
                        self.csl_combo.addItem(resolved_csl.stem, userData=str(resolved_csl))
                        matched_idx = self.csl_combo.count() - 1
                if matched_idx >= 0:
                    self.csl_combo.setCurrentIndex(matched_idx)

            # 2. Dokument- & Projekt-Metadaten (Titel, Autor, Cover, Brief-Felder)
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
        finally:
            self._loading = False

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
    # Formatwechsel, Zusammenfassung & Dateidialoge
    # ------------------------------------------------------------------
    def _current_format_spec(self) -> tuple[str, str, str, tuple[str, ...]]:
        key = str(self.format_combo.currentData() or "pdf_book")
        for spec in FORMAT_SPECS:
            if spec[0] == key:
                return spec
        return FORMAT_SPECS[0]

    @staticmethod
    def _safe_export_stem(name: str, fallback: str = "dokument") -> str:
        """Erzeugt einen dateisystemsicheren Dateinamen-Stamm (ohne Endung)."""
        cleaned = "".join(
            c if (c.isalnum() or c in ("-", "_")) else ("_" if c.isspace() else "")
            for c in (name or "").strip()
        )
        while "__" in cleaned:
            cleaned = cleaned.replace("__", "_")
        cleaned = cleaned.strip("._- ")
        return cleaned or fallback

    def _default_output_path(self, fmt_key: str, ext: str) -> Path:
        if self.project:
            proj_root = getattr(self.project, "root_dir", self.project.root)
            base_dir = proj_root / "export"
            proj_stem = self._safe_export_stem(self.project.title, fallback="buch")
            if self.rb_current.isChecked() and self.current_doc is not None:
                meta = self.current_doc.metadata if isinstance(self.current_doc.metadata, dict) else {}
                raw_doc_title = str(
                    meta.get("titel") or meta.get("title") or self.current_doc.path.stem
                ).strip()
                doc_stem = self._safe_export_stem(raw_doc_title, fallback=self.current_doc.path.stem)
                if doc_stem and doc_stem.lower() != proj_stem.lower():
                    if doc_stem.lower().startswith(f"{proj_stem.lower()}_"):
                        stem = doc_stem
                    else:
                        stem = f"{proj_stem}_{doc_stem}"
                else:
                    stem = proj_stem
            else:
                stem = proj_stem
        elif self.current_doc:
            base_dir = self.current_doc.path.parent
            stem = self.current_doc.path.stem
        else:
            base_dir = get_default_documents_dir()
            stem = "dokument"

        custom_out = str(getattr(self, "_resolved_defaults", {}).get("output_dir") or "").strip()
        if custom_out:
            cand = Path(custom_out).expanduser()
            if not cand.is_absolute() and self.project is not None:
                proj_root = getattr(self.project, "root_dir", self.project.root)
                cand = proj_root / cand
            base_dir = cand

        if fmt_key == "html_site":
            return base_dir / f"{stem}_web"
        if fmt_key == "pdf_letter":
            return base_dir / f"{stem}_brief.pdf"
        return base_dir / f"{stem}{ext}"

    def _apply_default_output_path(self, fmt_key: str, ext: str):
        new_path = str(self._default_output_path(fmt_key, ext))
        self._last_auto_output_path = new_path
        self.output_edit.setText(new_path)

    def _on_source_changed(self, checked: bool = True):
        if not checked or self._loading:
            return
        current_text = self.output_edit.text().strip()
        if current_text and self._last_auto_output_path and current_text != self._last_auto_output_path:
            return
        fmt_key, _label, ext, _req = self._current_format_spec()
        self._apply_default_output_path(fmt_key, ext)

    def _refresh_summary(self):
        fmt_key = str(self.format_combo.currentData() or "pdf_book")
        parts: list[str] = []

        if fmt_key == "pdf_book":
            parts.append(self.book_paper.currentText())
            parts.append(f"{self.book_font_size.value():g} pt")
            parts.append("mit Vorspann" if self.chk_frontmatter.isChecked() else "ohne Vorspann")
            if self.book_toc.isChecked():
                parts.append("Inhaltsverz.")
            notes_lbl = "Fußnoten" if str(self.book_notes_mode.currentData()) == "footnotes" else "Endnoten"
            parts.append(notes_lbl)
            parts.append(f"Tabellen: {self.table_preset_combo.currentText()}")
        elif fmt_key == "pdf_letter":
            parts.append("DIN 5008")
            parts.append(f"Tabellen: {self.table_preset_combo.currentText()}")
        else:
            if self.pandoc_toc.isChecked():
                parts.append("Inhaltsverz.")
            if fmt_key == "icml":
                parts.append("DIVs -> InDesign-Absatzformate")

        csl_txt = self.csl_combo.currentText().strip()
        if csl_txt and not csl_txt.startswith("—"):
            parts.append(f"CSL: {csl_txt}")
        if self.chk_bibliography.isChecked():
            parts.append("Lit.-Verz.")
        dyn_count = len(self._dynamic_param_widgets.get(fmt_key, {}))
        if dyn_count:
            parts.append(f"{dyn_count} Vorlagen-Optionen")

        self.summary_label.setText("Aktiv in Tab 2 & 3:  " + "  ·  ".join(parts))

    def _on_format_changed(self):
        fmt_key, _label, ext, req_tools = self._current_format_spec()

        if fmt_key == "pdf_book":
            self.stack.setCurrentIndex(0)
            self.tpl_label.setVisible(True)
            self.tpl_stack.setVisible(True)
            self.tpl_stack.setCurrentIndex(0)
            self.quick_opt_label.setText("Vorspann:")
            self.quick_opt_label.setVisible(True)
            self.quick_opt_stack.setVisible(True)
            self.quick_opt_stack.setCurrentIndex(0)
        elif fmt_key == "pdf_letter":
            self.stack.setCurrentIndex(1)
            self.tpl_label.setVisible(True)
            self.tpl_stack.setVisible(True)
            self.tpl_stack.setCurrentIndex(1)
            self.quick_opt_label.setText("Absender-Profil:")
            self.quick_opt_label.setVisible(True)
            self.quick_opt_stack.setVisible(True)
            self.quick_opt_stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(2)
            self.tpl_label.setVisible(False)
            self.tpl_stack.setVisible(False)
            self.quick_opt_label.setVisible(False)
            self.quick_opt_stack.setVisible(False)

        self.notes_group.setVisible(fmt_key == "pdf_book")
        self.table_style_group.setVisible(fmt_key in ("pdf_book", "pdf_letter"))
        self.icml_hint_lbl.setVisible(fmt_key == "icml")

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

        self._apply_default_output_path(fmt_key, ext)

        # Formatabhängige Plugin-Export-Zeilen ein-/ausblenden
        for hook in getattr(self, "_plugin_export_hooks", []):
            fmts = hook.get("formats") or ()
            visible = (not fmts) or (fmt_key in fmts)
            hook["widget"].setVisible(visible)
            if hook.get("label_widget") is not None:
                hook["label_widget"].setVisible(visible)
            cb = hook.get("on_format_changed")
            if callable(cb):
                try:
                    cb(fmt_key)
                except Exception:
                    pass

        self._refresh_summary()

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

    def _default_media_dir(self) -> str:
        if self.project:
            proj_root = getattr(self.project, "root_dir", self.project.root)
            bilder = proj_root / "bilder"
            if bilder.is_dir():
                return str(bilder)
            if proj_root.is_dir():
                return str(proj_root)
        if self.current_doc and self.current_doc.path.parent.is_dir():
            return str(self.current_doc.path.parent)
        return str(get_default_documents_dir())

    def _browse_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Briefkopf-Logo wählen",
            self._default_media_dir(),
            "Bilder (*.png *.jpg *.jpeg *.svg);;Alle Dateien (*)",
        )
        if path:
            self.letter_logo.setText(path)

    def _browse_cover(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "ePub-Cover wählen",
            self._default_media_dir(),
            "Bilder (*.jpg *.jpeg *.png);;Alle Dateien (*)",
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
        chapter_paths: list[Path | None] | None = None
        if self.rb_project.isChecked() and self.project is not None:
            chapters = self.exporter.collect_project_chapters(self.project)
            chapter_paths = list(self.exporter.collect_project_chapter_paths(self.project))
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
        if fmt_key in ("pdf_book", "pdf_letter"):
            typst_extra.update(self._collect_dynamic_typst_inputs(fmt_key))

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
            include_frontmatter=self.chk_frontmatter.isChecked() if fmt_key == "pdf_book" else None,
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

        # Aktive Plugin-Export-Hooks vor dem Export Optionen ergänzen lassen
        active_hooks = [
            h for h in getattr(self, "_plugin_export_hooks", [])
            if (not (h.get("formats") or ())) or (fmt_key in (h.get("formats") or ()))
        ]
        for hook in active_hooks:
            apply_fn = hook.get("apply_to_options")
            if callable(apply_fn):
                try:
                    apply_fn(options)
                except Exception:
                    pass

        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            result_path = self.exporter.export_djot(
                djot_text,
                options,
                chapters=chapters,
                chapter_paths=chapter_paths,
            )
        except ExportError as exc:
            self.unsetCursor()
            self._handle_export_error(exc)
            return

        # Optionale Plugin-Nachbearbeitung (z. B. Druckvorstufe PDF/X / E-Book) im Hintergrund
        final_open_path = result_path
        extra_notes: list[str] = []
        post_warnings: list[str] = []
        post_hooks = [
            h for h in active_hooks
            if callable(h.get("post_export"))
            and (not callable(h.get("is_active")) or bool(h["is_active"]()))
        ]
        if post_hooks:
            self.unsetCursor()
            final_open_path, extra_notes, post_warnings = self._run_post_export_hooks(
                post_hooks, result_path, fmt_key, options
            )
        else:
            self.unsetCursor()

        if self.chk_open_after.isChecked():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(final_open_path.resolve())))

        msg_lines = [f"Datei wurde erstellt:\n{result_path}"]
        if extra_notes:
            msg_lines.append("\n\n".join(extra_notes))
        if post_warnings:
            msg_lines.append(
                "Hinweis zur Nachbearbeitung (die Standard-Ausgabe blieb erhalten):\n"
                + "\n".join(post_warnings)
            )
        QMessageBox.information(self, "Export erfolgreich", "\n\n".join(msg_lines))
        self.accept()

    def _run_post_export_hooks(
        self,
        post_hooks: list[dict[str, Any]],
        result_path: Path,
        fmt_key: str,
        options: ExportOptions,
    ) -> tuple[Path, list[str], list[str]]:
        """Führt Export-Nachbearbeitungen im Hintergrund mit Fortschrittsdialog und Abbrechen aus."""
        cancel_event = threading.Event()
        outcome: dict[str, Any] = {
            "final_path": result_path,
            "notes": [],
            "warnings": [],
        }

        class _PostExportWorker(QThread):
            progressChanged = Signal(int, int, str)
            finishedAll = Signal(object, list, list)

            def run(self) -> None:
                final_p = result_path
                notes: list[str] = []
                warnings_list: list[str] = []

                def _emit_prog(cur: int, tot: int, msg: str) -> None:
                    self.progressChanged.emit(int(cur), int(tot), str(msg or ""))

                for hook in post_hooks:
                    if cancel_event.is_set():
                        warnings_list.append("Nachbearbeitung abgebrochen.")
                        break
                    post_fn = hook.get("post_export")
                    if not callable(post_fn):
                        continue
                    try:
                        kwargs: dict[str, Any] = {}
                        try:
                            sig = inspect.signature(post_fn)
                            has_varkw = any(
                                p.kind == inspect.Parameter.VAR_KEYWORD
                                for p in sig.parameters.values()
                            )
                            if has_varkw or "on_progress" in sig.parameters:
                                kwargs["on_progress"] = _emit_prog
                            if has_varkw or "cancel_event" in sig.parameters:
                                kwargs["cancel_event"] = cancel_event
                        except (TypeError, ValueError):
                            pass

                        post_res = post_fn(result_path, fmt_key, options, **kwargs)
                        if isinstance(post_res, tuple) and len(post_res) >= 2:
                            new_path, note = post_res[0], post_res[1]
                            if isinstance(new_path, Path) and new_path.exists():
                                final_p = new_path
                            if note:
                                notes.append(str(note))
                        elif isinstance(post_res, Path) and post_res.exists():
                            final_p = post_res
                    except Exception as exc:
                        warnings_list.append(str(exc))

                self.finishedAll.emit(final_p, notes, warnings_list)

        prog = QProgressDialog("Nachbearbeitung läuft…", "Abbrechen", 0, 0, self)
        prog.setWindowTitle("Export-Nachbearbeitung")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(0)
        prog.setAutoClose(False)
        prog.setAutoReset(False)
        prog.setMinimumWidth(420)

        worker = _PostExportWorker(self)

        def _on_progress(cur: int, tot: int, msg: str) -> None:
            if tot > 0:
                prog.setMaximum(tot)
                prog.setValue(min(cur, tot))
            else:
                prog.setMaximum(0)
            if msg:
                prog.setLabelText(msg)

        def _on_cancel() -> None:
            cancel_event.set()
            prog.setLabelText("Breche Nachbearbeitung ab…")

        def _on_done(final_p: Path, notes: list[str], warnings_list: list[str]) -> None:
            outcome["final_path"] = final_p
            outcome["notes"] = notes
            outcome["warnings"] = warnings_list
            prog.accept()

        worker.progressChanged.connect(_on_progress)
        worker.finishedAll.connect(_on_done)
        prog.canceled.connect(_on_cancel)

        QTimer.singleShot(0, worker.start)
        prog.exec()

        if worker.isRunning():
            cancel_event.set()
            worker.wait(5000)

        return outcome["final_path"], outcome["notes"], outcome["warnings"]

    def _handle_export_error(self, exc: ExportError) -> None:
        """Zeigt Exportfehler verständlich an und bietet bei Typst-Fehlern einen Sprung ins Dokument."""
        loc = getattr(exc, "location", None)
        if loc is None:
            QMessageBox.critical(self, "Export fehlgeschlagen", str(exc))
            return

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle("Export fehlgeschlagen (Typst)")
        box.setDetailedText(str(exc))

        if loc.is_template_error:
            summary = loc.message or "Typst-Fehler in der Vorlage."
            snippet_line = f"\nCode: {loc.typst_snippet}" if loc.typst_snippet else ""
            box.setText(
                f"Fehler in der Typst-Vorlage „{loc.source_file}“ "
                f"(Zeile {loc.typst_line}, Spalte {loc.typst_col})"
            )
            box.setInformativeText(
                f"Meldung: {summary}{snippet_line}\n\n"
                "Die Ursache liegt in der Vorlage bzw. einer eingebundenen .typ-Hilfsdatei, "
                "nicht im Manuskripttext. Über „Details einblenden“ siehst du die vollständige Typst-Ausgabe."
            )
            box.addButton("Schließen", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            return

        if loc.djot_line is not None:
            where = (
                f"Kapitel „{loc.chapter_title}“, ca. Zeile {loc.djot_line}"
                if loc.chapter_title
                else f"ca. Zeile {loc.djot_line}"
            )
            preview = (loc.matched_text[:110] + "…") if len(loc.matched_text) > 110 else loc.matched_text
            preview_line = f"\nStelle: „{preview}“" if preview else ""
            summary = loc.message or "Typst-Kompilierung abgebrochen."
            box.setText(f"Typst-Fehler im Manuskript ({where})")
            box.setInformativeText(
                f"Meldung: {summary}{preview_line}\n"
                f"(Typst-Position: content.typ, Zeile {loc.typst_line}, Spalte {loc.typst_col})\n\n"
                "Über „Details einblenden“ siehst du die vollständige Typst-Fehlermeldung."
            )
            btn_jump = box.addButton("Zur Stelle im Dokument springen", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Schließen", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() == btn_jump:
                self.jumpToLocationRequested.emit(loc.chapter_path, loc.djot_line, loc.matched_text)
                self.reject()
            return

        QMessageBox.critical(self, "Export fehlgeschlagen", str(exc))
