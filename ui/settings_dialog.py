from __future__ import annotations

import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.exporter import list_available_csl_files, list_available_typst_templates
from core.i18n import available_languages, init_i18n, tr
from core.settings import (
    IGNORE_DICT_TOKEN,
    AppSettings,
    detect_tool_path,
    is_tool_available,
    list_installed_dicts,
    normalize_export_defaults,
)

_EXPORT_FORMAT_CHOICES: tuple[tuple[str, str], ...] = (
    ("pdf_book", "PDF — Buchdruck (Typst)"),
    ("pdf_letter", "PDF — Geschäftsbrief DIN 5008 (Typst)"),
    ("epub", "eBook — ePub 3 (Pandoc)"),
    ("html", "HTML — Einzelseite (Pandoc)"),
    ("html_site", "HTML — Projekt / Mini-CMS"),
    ("odt", "LibreOffice / Word — ODT (Pandoc)"),
    ("latex", "LaTeX-Quelltext — .tex (Pandoc)"),
    ("icml", "Adobe InDesign — ICML (Pandoc)"),
    ("markdown", "Markdown — .md (Pandoc)"),
)

_PAPER_CHOICES: tuple[tuple[str, str], ...] = (
    ("a5", "DIN A5 (148 × 210 mm)"),
    ("jahrbuch", "Jahrbuch (170 × 240 mm)"),
    ("taschenbuch", "Taschenbuch (135 × 215 mm)"),
    ("a4", "DIN A4 (210 × 297 mm)"),
)

_NOTES_MODE_CHOICES: tuple[tuple[str, str], ...] = (
    ("footnotes", "Fußnoten (unten auf der Seite)"),
    ("end_before_refs", "Endnoten (vor Literaturverzeichnis)"),
    ("end_after_refs", "Endnoten (nach Literaturverzeichnis)"),
    ("chapter", "Endnoten (jeweils am Kapitelende)"),
)


class SettingsDialog(QDialog):
    """Globale Programmeinstellungen (Sprache, Tool-Pfade, Wörterbücher, Normseite)."""

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.installed_dicts = list_installed_dicts()
        self._tool_edits: dict[str, QLineEdit] = {}
        self._tool_status: dict[str, QLabel] = {}
        self._loading = True

        self.setWindowTitle(tr("settings.title"))
        self.resize(660, 480)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general_tab(), tr("settings.tab.general"))
        self.tabs.addTab(self._build_tools_tab(), tr("settings.tab.tools"))
        self.tabs.addTab(self._build_dicts_tab(), tr("settings.tab.dicts"))
        self.tabs.addTab(self._build_page_tab(), tr("settings.tab.page"))
        self.tabs.addTab(self._build_export_tab(), tr("settings.tab.export"))
        root.addWidget(self.tabs, stretch=1)
        self._loading = False

        # Speichern / Abbrechen
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton(tr("common.cancel"))
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton(tr("common.save"))
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        root.addLayout(btn_row)

    # ------------------------------------------------------------------
    # Tab 1: Allgemein
    # ------------------------------------------------------------------
    def _build_general_tab(self) -> QWidget:
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(12)

        self.ui_lang_combo = QComboBox()
        for code, name in available_languages():
            self.ui_lang_combo.addItem(f"{name} ({code})", userData=code)
        idx = self.ui_lang_combo.findData(self.settings.ui_language)
        if idx >= 0:
            self.ui_lang_combo.setCurrentIndex(idx)
        layout.addRow(tr("settings.ui_language"), self.ui_lang_combo)

        hint = QLabel(tr("settings.ui_language_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6E6A62; font-size: 11px;")
        layout.addRow("", hint)

        self.proj_lang_combo = QComboBox()
        self.proj_lang_combo.setEditable(True)
        for tag in sorted(set(["de", "en", "fr", "la"] + list(self.settings.language_dicts.keys()))):
            self.proj_lang_combo.addItem(tag)
        self.proj_lang_combo.setCurrentText(self.settings.default_project_language)
        layout.addRow(tr("settings.default_project_lang"), self.proj_lang_combo)

        self.show_menubar_chk = QCheckBox(tr("settings.show_menubar"))
        self.show_menubar_chk.setChecked(self.settings.show_menubar)
        layout.addRow("", self.show_menubar_chk)

        return tab

    # ------------------------------------------------------------------
    # Tab 2: Externe Programme (Pandoc, Typst, LaTeX)
    # ------------------------------------------------------------------
    def _build_tools_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(12)

        intro = QLabel(tr("settings.tools_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        for key, label in (("pandoc", "Pandoc:"), ("typst", "Typst:"), ("latex", "LaTeX (Xe/Lua/PDF):")):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)

            edit = QLineEdit(self.settings.tool_paths.get(key, ""))
            edit.textChanged.connect(lambda _txt, k=key: self._update_tool_status(k))
            btn_browse = QPushButton(tr("settings.browse"))
            btn_browse.clicked.connect(lambda _chk=False, k=key: self._browse_tool(k))
            status = QLabel()
            status.setFixedWidth(115)

            row.addWidget(edit, stretch=1)
            row.addWidget(btn_browse)
            row.addWidget(status)

            self._tool_edits[key] = edit
            self._tool_status[key] = status
            self._update_tool_status(key)

            form.addRow(label, row_widget)

        layout.addLayout(form)

        detect_row = QHBoxLayout()
        btn_detect = QPushButton(tr("settings.autodetect"))
        btn_detect.clicked.connect(self._auto_detect_tools)
        detect_row.addWidget(btn_detect)
        detect_row.addStretch()
        layout.addLayout(detect_row)
        layout.addStretch()

        return tab

    def _browse_tool(self, key: str) -> None:
        current = self._tool_edits[key].text().strip()
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"{key.capitalize()} auswählen",
            current,
        )
        if path:
            self._tool_edits[key].setText(path)

    def _auto_detect_tools(self) -> None:
        for key, edit in self._tool_edits.items():
            detected = detect_tool_path(key)
            if detected:
                edit.setText(detected)
            self._update_tool_status(key)

    def _update_tool_status(self, key: str) -> None:
        ok = is_tool_available(self._tool_edits[key].text())
        lbl = self._tool_status[key]
        if ok:
            lbl.setText(tr("settings.status.ok"))
            lbl.setStyleSheet("color: #2E7D32; font-weight: bold;")
        else:
            lbl.setText(tr("settings.status.missing"))
            lbl.setStyleSheet("color: #B71C1C;")

    # ------------------------------------------------------------------
    # Tab 3: Wörterbuch-Zuordnung (de, en, fr, la ...)
    # ------------------------------------------------------------------
    def _build_dicts_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(10)

        intro = QLabel(tr("settings.dicts_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.dict_table = QTableWidget(0, 2)
        self.dict_table.setHorizontalHeaderLabels(
            [tr("settings.dicts.col_tag"), tr("settings.dicts.col_dict")]
        )
        self.dict_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.dict_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.dict_table.verticalHeader().setVisible(False)
        self.dict_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.dict_table, stretch=1)

        for tag, dict_name in self.settings.language_dicts.items():
            self._add_dict_row(tag, dict_name)

        btn_row = QHBoxLayout()
        btn_add = QPushButton(tr("settings.dicts.add"))
        btn_add.clicked.connect(lambda: self._add_dict_row("", IGNORE_DICT_TOKEN))
        btn_rem = QPushButton(tr("settings.dicts.remove"))
        btn_rem.clicked.connect(self._remove_selected_dict_row)
        self.btn_download_dicts = QPushButton("Wörterbücher herunterladen…")
        self.btn_download_dicts.clicked.connect(self._open_dict_downloader)
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_rem)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_download_dicts)
        layout.addLayout(btn_row)

        return tab

    def _open_dict_downloader(self) -> None:
        from ui.resource_downloader_dialog import ResourceDownloaderDialog

        theme = getattr(self.parent(), "theme", None)
        dlg = ResourceDownloaderDialog(
            self.settings,
            initial_category="dicts",
            theme=theme,
            parent=self,
        )
        dlg.exec()
        if dlg.downloaded_files:
            self.installed_dicts = list_installed_dicts()
            for row in range(self.dict_table.rowCount()):
                combo = self.dict_table.cellWidget(row, 1)
                if isinstance(combo, QComboBox):
                    cur_txt = combo.currentText()
                    cur_data = combo.currentData()
                    combo.clear()
                    combo.addItem(tr("settings.dicts.ignore"), userData=IGNORE_DICT_TOKEN)
                    for d in self.installed_dicts:
                        combo.addItem(d, userData=d)
                    if cur_data == IGNORE_DICT_TOKEN:
                        combo.setCurrentIndex(0)
                    else:
                        idx = combo.findData(cur_txt)
                        if idx >= 0:
                            combo.setCurrentIndex(idx)
                        else:
                            combo.setCurrentText(cur_txt)

    def _add_dict_row(self, tag: str, dict_name: str) -> None:
        row = self.dict_table.rowCount()
        self.dict_table.insertRow(row)

        tag_item = QTableWidgetItem(tag)
        tag_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dict_table.setItem(row, 0, tag_item)

        combo = QComboBox()
        combo.setEditable(True)
        combo.addItem(tr("settings.dicts.ignore"), userData=IGNORE_DICT_TOKEN)
        for d in self.installed_dicts:
            combo.addItem(d, userData=d)

        if dict_name == IGNORE_DICT_TOKEN:
            combo.setCurrentIndex(0)
        else:
            idx = combo.findData(dict_name)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            else:
                combo.setCurrentText(dict_name)

        self.dict_table.setCellWidget(row, 1, combo)

    def _remove_selected_dict_row(self) -> None:
        row = self.dict_table.currentRow()
        if row >= 0:
            self.dict_table.removeRow(row)

    # ------------------------------------------------------------------
    # Tab 4: Normseite & Brief
    # ------------------------------------------------------------------
    def _build_page_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(12)

        intro = QLabel(tr("settings.page_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        self.spin_normseite = QSpinBox()
        self.spin_normseite.setRange(400, 5000)
        self.spin_normseite.setSingleStep(50)
        self.spin_normseite.setValue(self.settings.normseite.get("chars_per_page", 1800))
        form.addRow(tr("settings.page.normseite"), self.spin_normseite)

        self.spin_letter_first = QSpinBox()
        self.spin_letter_first.setRange(300, 4000)
        self.spin_letter_first.setSingleStep(50)
        self.spin_letter_first.setValue(self.settings.normseite.get("letter_first_page_chars", 1200))
        form.addRow(tr("settings.page.letter_first"), self.spin_letter_first)

        self.spin_letter_follow = QSpinBox()
        self.spin_letter_follow.setRange(400, 5000)
        self.spin_letter_follow.setSingleStep(50)
        self.spin_letter_follow.setValue(self.settings.normseite.get("letter_follow_page_chars", 1800))
        form.addRow(tr("settings.page.letter_follow"), self.spin_letter_follow)

        layout.addLayout(form)
        layout.addStretch()
        return tab

    # ------------------------------------------------------------------
    # Tab 5: Export-Standardwerte (Einzeldateien & Fallback)
    # ------------------------------------------------------------------
    def _build_export_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(10)

        intro = QLabel(tr("settings.export_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        exp = normalize_export_defaults(getattr(self.settings, "export_defaults", None), partial=False)

        form = QFormLayout()
        form.setSpacing(8)

        self.exp_format_combo = QComboBox()
        for key, label in _EXPORT_FORMAT_CHOICES:
            self.exp_format_combo.addItem(label, userData=key)
        idx = self.exp_format_combo.findData(exp["format_key"])
        if idx >= 0:
            self.exp_format_combo.setCurrentIndex(idx)
        form.addRow("Standard-Format:", self.exp_format_combo)

        self.exp_template_combo = QComboBox()
        self.exp_template_combo.addItem("— Automatisch (je nach Format) —", userData="")
        for tpl in list_available_typst_templates():
            self.exp_template_combo.addItem(tpl.name, userData=tpl.name)
        tpl_val = str(exp.get("template_name") or "")
        tpl_idx = self.exp_template_combo.findData(tpl_val)
        if tpl_idx < 0 and tpl_val:
            self.exp_template_combo.addItem(tpl_val, userData=tpl_val)
            tpl_idx = self.exp_template_combo.count() - 1
        self.exp_template_combo.setCurrentIndex(tpl_idx if tpl_idx >= 0 else 0)
        form.addRow("Typst-Vorlage:", self.exp_template_combo)

        self.exp_paper_combo = QComboBox()
        for key, label in _PAPER_CHOICES:
            self.exp_paper_combo.addItem(label, userData=key)
        p_idx = self.exp_paper_combo.findData(exp["paper"])
        if p_idx >= 0:
            self.exp_paper_combo.setCurrentIndex(p_idx)
        form.addRow("Seitengröße:", self.exp_paper_combo)

        row_cols = QHBoxLayout()
        self.exp_columns_spin = QSpinBox()
        self.exp_columns_spin.setRange(1, 2)
        self.exp_columns_spin.setValue(int(exp["columns"]))
        self.exp_font_size_spin = QDoubleSpinBox()
        self.exp_font_size_spin.setRange(8.0, 16.0)
        self.exp_font_size_spin.setSingleStep(0.5)
        self.exp_font_size_spin.setSuffix(" pt")
        self.exp_font_size_spin.setValue(float(exp["font_size"]))
        row_cols.addWidget(self.exp_columns_spin)
        row_cols.addWidget(QLabel("  Schriftgröße:"))
        row_cols.addWidget(self.exp_font_size_spin)
        row_cols.addStretch()
        form.addRow("Spalten:", row_cols)

        row_margins = QHBoxLayout()
        self.exp_margin_in_spin = QDoubleSpinBox()
        self.exp_margin_in_spin.setRange(8.0, 45.0)
        self.exp_margin_in_spin.setSuffix(" mm")
        self.exp_margin_in_spin.setValue(float(exp["margin_inside"]))
        self.exp_margin_out_spin = QDoubleSpinBox()
        self.exp_margin_out_spin.setRange(8.0, 45.0)
        self.exp_margin_out_spin.setSuffix(" mm")
        self.exp_margin_out_spin.setValue(float(exp["margin_outside"]))
        row_margins.addWidget(QLabel("Innen:"))
        row_margins.addWidget(self.exp_margin_in_spin)
        row_margins.addWidget(QLabel("  Außen:"))
        row_margins.addWidget(self.exp_margin_out_spin)
        row_margins.addStretch()
        form.addRow("Seitenränder:", row_margins)

        self.exp_notes_combo = QComboBox()
        for key, label in _NOTES_MODE_CHOICES:
            self.exp_notes_combo.addItem(label, userData=key)
        n_idx = self.exp_notes_combo.findData(exp["notes_mode"])
        if n_idx >= 0:
            self.exp_notes_combo.setCurrentIndex(n_idx)
        form.addRow("Anmerkungen:", self.exp_notes_combo)

        self.exp_csl_combo = QComboBox()
        self.exp_csl_combo.addItem("— Automatisch (Standard) —", userData="")
        self.exp_csl_combo.addItem("Pandoc-Standard (ohne CSL)", userData="__none__")
        for label, csl_path in list_available_csl_files(None):
            self.exp_csl_combo.addItem(label, userData=csl_path.name)
        csl_val = str(exp.get("csl_style") or "")
        c_idx = self.exp_csl_combo.findData(csl_val)
        if c_idx < 0 and csl_val:
            self.exp_csl_combo.addItem(csl_val, userData=csl_val)
            c_idx = self.exp_csl_combo.count() - 1
        self.exp_csl_combo.setCurrentIndex(c_idx if c_idx >= 0 else 0)
        form.addRow("Zitierstil (CSL):", self.exp_csl_combo)

        self.exp_frontmatter_chk = QCheckBox("Mit Vorspann / Titelei (Titelblatt, Impressum)")
        self.exp_frontmatter_chk.setChecked(bool(exp.get("include_frontmatter", False)))
        form.addRow("", self.exp_frontmatter_chk)

        toc_row = QHBoxLayout()
        self.exp_toc_chk = QCheckBox("Inhaltsverzeichnis einfügen")
        self.exp_toc_chk.setChecked(bool(exp["include_toc"]))
        self.exp_toc_depth_combo = QComboBox()
        for lvl in range(1, 7):
            self.exp_toc_depth_combo.addItem(f"bis Ebene {lvl}", userData=lvl)
        td_idx = self.exp_toc_depth_combo.findData(int(exp["toc_depth"]))
        self.exp_toc_depth_combo.setCurrentIndex(td_idx if td_idx >= 0 else 1)
        self.exp_toc_depth_combo.setEnabled(self.exp_toc_chk.isChecked())
        self.exp_toc_chk.toggled.connect(self._on_exp_toc_toggled)
        toc_row.addWidget(self.exp_toc_chk)
        toc_row.addWidget(self.exp_toc_depth_combo)
        toc_row.addStretch()
        form.addRow("", toc_row)

        out_row = QHBoxLayout()
        self.exp_output_dir_edit = QLineEdit(str(exp.get("output_dir") or ""))
        self.exp_output_dir_edit.setPlaceholderText("Leer = automatisch (Dateiordner bzw. Projekt/export)")
        btn_out_dir = QPushButton(tr("settings.browse"))
        btn_out_dir.clicked.connect(self._browse_export_output_dir)
        out_row.addWidget(self.exp_output_dir_edit, stretch=1)
        out_row.addWidget(btn_out_dir)
        form.addRow("Standard-Zielordner:", out_row)

        layout.addLayout(form)
        layout.addStretch()
        scroll.setWidget(tab)
        return scroll

    def _on_exp_toc_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        self.exp_toc_depth_combo.setEnabled(checked)

    def _browse_export_output_dir(self) -> None:
        current = self.exp_output_dir_edit.text().strip()
        folder = QFileDialog.getExistingDirectory(self, "Standard-Exportordner wählen", current)
        if folder:
            self.exp_output_dir_edit.setText(folder)

    # ------------------------------------------------------------------
    # Übernehmen & Speichern
    # ------------------------------------------------------------------
    def _on_save(self) -> None:
        self.settings.ui_language = str(self.ui_lang_combo.currentData() or "de")
        self.settings.default_project_language = (
            self.proj_lang_combo.currentText().strip().lower() or "de"
        )
        self.settings.show_menubar = self.show_menubar_chk.isChecked()

        for key, edit in self._tool_edits.items():
            self.settings.tool_paths[key] = edit.text().strip()

        new_dicts: dict[str, str] = {}
        for row in range(self.dict_table.rowCount()):
            tag_item = self.dict_table.item(row, 0)
            tag = tag_item.text().strip().lower() if tag_item else ""
            if not tag:
                continue
            combo = self.dict_table.cellWidget(row, 1)
            if isinstance(combo, QComboBox):
                if combo.currentText() == tr("settings.dicts.ignore"):
                    value = IGNORE_DICT_TOKEN
                else:
                    value = combo.currentText().strip() or IGNORE_DICT_TOKEN
                new_dicts[tag] = value
        if new_dicts:
            self.settings.language_dicts = new_dicts

        self.settings.normseite = {
            "chars_per_page": self.spin_normseite.value(),
            "letter_first_page_chars": self.spin_letter_first.value(),
            "letter_follow_page_chars": self.spin_letter_follow.value(),
        }

        self.settings.export_defaults = normalize_export_defaults(
            {
                "format_key": str(self.exp_format_combo.currentData() or "pdf_book"),
                "template_name": str(self.exp_template_combo.currentData() or ""),
                "paper": str(self.exp_paper_combo.currentData() or "a5"),
                "columns": self.exp_columns_spin.value(),
                "font_size": self.exp_font_size_spin.value(),
                "margin_inside": self.exp_margin_in_spin.value(),
                "margin_outside": self.exp_margin_out_spin.value(),
                "notes_mode": str(self.exp_notes_combo.currentData() or "footnotes"),
                "csl_style": str(self.exp_csl_combo.currentData() or ""),
                "include_frontmatter": self.exp_frontmatter_chk.isChecked(),
                "include_toc": self.exp_toc_chk.isChecked(),
                "toc_depth": int(self.exp_toc_depth_combo.currentData() or 2),
                "output_dir": self.exp_output_dir_edit.text().strip(),
            },
            partial=False,
        )

        self.settings.save()
        self.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    cfg = AppSettings.load()
    init_i18n(cfg.ui_language)
    dlg = SettingsDialog(cfg)
    dlg.exec()