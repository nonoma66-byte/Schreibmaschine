from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.exporter import list_available_csl_files, list_available_typst_templates
from core.settings import DEFAULT_EXPORT_DEFAULTS, normalize_export_defaults
from core.themes import BUILTIN_THEMES, Theme
from core.typography import PROFILES

_EXPORT_FORMAT_CHOICES: tuple[tuple[str, str], ...] = (
    ("pdf_book", "PDF — Buchdruck (Typst)"),
    ("pdf_letter", "PDF — Brief DIN 5008"),
    ("epub", "eBook — ePub 3"),
    ("html", "HTML — Einzelseite"),
    ("html_site", "HTML — Projekt"),
    ("odt", "LibreOffice / ODT"),
    ("latex", "LaTeX (.tex)"),
    ("icml", "InDesign (ICML)"),
    ("markdown", "Markdown (.md)"),
)

_PAPER_CHOICES: tuple[tuple[str, str], ...] = (
    ("a5", "DIN A5 (148 × 210 mm)"),
    ("jahrbuch", "Jahrbuch (170 × 240 mm)"),
    ("taschenbuch", "Taschenbuch (135 × 215 mm)"),
    ("a4", "DIN A4 (210 × 297 mm)"),
)

_NOTES_MODE_CHOICES: tuple[tuple[str, str], ...] = (
    ("footnotes", "Fußnoten (Seitenende)"),
    ("end_before_refs", "Endnoten (vor Lit.)"),
    ("end_after_refs", "Endnoten (nach Lit.)"),
    ("chapter", "Endnoten (Kapitelende)"),
)


class ProjectSettingsPanel(QWidget):
    """Linker Tab für alle projektbezogenen Einstellungen (Sprache, Typografie, Theme, Export-Defaults, CSL, Normseite)."""

    projectLanguageChanged = Signal(str)
    typographyChanged = Signal(str)
    autosaveIntervalChanged = Signal(int)
    snapshotLimitChanged = Signal(int)
    normseiteChanged = Signal(dict)
    cslChanged = Signal(str)
    projectThemeChanged = Signal(str)
    projectExportDefaultsChanged = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_yaml: Path | None = None
        self._project_root: Path | None = None
        self._available_themes: dict[str, Theme] = dict(BUILTIN_THEMES)
        self._last_global_export_defaults: dict[str, Any] = dict(DEFAULT_EXPORT_DEFAULTS)
        self._loading = False
        self._build_ui()
        self.apply_theme(BUILTIN_THEMES["papier"])

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(10)

        self.header_lbl = QLabel("Projekt-Einstellungen")
        self.header_lbl.setObjectName("psHeader")
        layout.addWidget(self.header_lbl)

        self.hint_lbl = QLabel("Gelten für das geöffnete Projekt (projekt.yaml).")
        self.hint_lbl.setWordWrap(True)
        self.hint_lbl.setObjectName("psHint")
        layout.addWidget(self.hint_lbl)

        form = QFormLayout()
        form.setSpacing(8)

        # Projektsprache (Standard: Deutsch)
        self.lang_combo = QComboBox()
        self.lang_combo.setEditable(True)
        for code in ("de", "en", "fr", "la", "grc"):
            self.lang_combo.addItem(code)
        self.lang_combo.setCurrentText("de")
        self.lang_combo.currentTextChanged.connect(self._on_changed)
        form.addRow("Sprache:", self.lang_combo)

        # Typografie-Profil
        self.typo_combo = QComboBox()
        for key, profile in PROFILES.items():
            self.typo_combo.addItem(profile.name, userData=key)
        self.typo_combo.currentIndexChanged.connect(self._on_changed)
        form.addRow("Typografie:", self.typo_combo)

        # Autosave-Intervall
        self.spin_autosave = QSpinBox()
        self.spin_autosave.setRange(0, 600)
        self.spin_autosave.setSingleStep(10)
        self.spin_autosave.setSuffix(" s")
        self.spin_autosave.setSpecialValueText("Aus")
        self.spin_autosave.setValue(30)
        self.spin_autosave.valueChanged.connect(self._on_changed)
        form.addRow("Autosave:", self.spin_autosave)

        # Snapshot-Anzahl
        self.spin_snapshots = QSpinBox()
        self.spin_snapshots.setRange(2, 10)
        self.spin_snapshots.setValue(3)
        self.spin_snapshots.valueChanged.connect(self._on_changed)
        form.addRow("Snapshots:", self.spin_snapshots)

        # Zitierstil (CSL) für dieses Projekt
        self.csl_combo = QComboBox()
        self.csl_combo.setToolTip("Standard-Zitierstil (.csl) aus assets/csl/ oder dem Projektordner")
        self._populate_csl_combo(None)
        self.csl_combo.currentIndexChanged.connect(self._on_changed)
        form.addRow("Zitierstil:", self.csl_combo)

        # Projekt-Theme (B5)
        self.theme_combo = QComboBox()
        self.theme_combo.setToolTip("Optionales Theme für dieses Projekt (leer = globales Standard-Theme)")
        self._populate_theme_combo()
        self.theme_combo.currentIndexChanged.connect(self._on_changed)
        form.addRow("Projekt-Theme:", self.theme_combo)

        layout.addLayout(form)

        # Export-Vorgaben (Projekt) — D2
        export_header = QLabel("Export-Vorgaben (Projekt)")
        export_header.setObjectName("psSection")
        layout.addWidget(export_header)

        self.chk_custom_export = QCheckBox("Eigene Export-Vorgaben für dieses Projekt")
        self.chk_custom_export.toggled.connect(self._toggle_custom_export_fields)
        self.chk_custom_export.toggled.connect(self._on_changed)
        layout.addWidget(self.chk_custom_export)

        exp_form = QFormLayout()
        exp_form.setSpacing(6)

        self.exp_format_combo = QComboBox()
        for key, label in _EXPORT_FORMAT_CHOICES:
            self.exp_format_combo.addItem(label, userData=key)
        self.exp_format_combo.currentIndexChanged.connect(self._on_changed)
        exp_form.addRow("Format:", self.exp_format_combo)

        self.exp_template_combo = QComboBox()
        self._populate_template_combo()
        self.exp_template_combo.currentIndexChanged.connect(self._on_changed)
        exp_form.addRow("Vorlage:", self.exp_template_combo)

        self.exp_paper_combo = QComboBox()
        for key, label in _PAPER_CHOICES:
            self.exp_paper_combo.addItem(label, userData=key)
        self.exp_paper_combo.currentIndexChanged.connect(self._on_changed)
        exp_form.addRow("Papier:", self.exp_paper_combo)

        self.exp_columns_spin = QSpinBox()
        self.exp_columns_spin.setRange(1, 2)
        self.exp_columns_spin.setValue(1)
        self.exp_columns_spin.valueChanged.connect(self._on_changed)
        exp_form.addRow("Spalten:", self.exp_columns_spin)

        self.exp_font_size_spin = QDoubleSpinBox()
        self.exp_font_size_spin.setRange(8.0, 16.0)
        self.exp_font_size_spin.setSingleStep(0.5)
        self.exp_font_size_spin.setSuffix(" pt")
        self.exp_font_size_spin.setValue(10.5)
        self.exp_font_size_spin.valueChanged.connect(self._on_changed)
        exp_form.addRow("Schrift:", self.exp_font_size_spin)

        margins_row = QHBoxLayout()
        margins_row.setSpacing(4)
        self.exp_margin_in_spin = QDoubleSpinBox()
        self.exp_margin_in_spin.setRange(8.0, 45.0)
        self.exp_margin_in_spin.setSuffix(" mm")
        self.exp_margin_in_spin.setValue(20.0)
        self.exp_margin_in_spin.valueChanged.connect(self._on_changed)
        self.exp_margin_out_spin = QDoubleSpinBox()
        self.exp_margin_out_spin.setRange(8.0, 45.0)
        self.exp_margin_out_spin.setSuffix(" mm")
        self.exp_margin_out_spin.setValue(16.0)
        self.exp_margin_out_spin.valueChanged.connect(self._on_changed)
        margins_row.addWidget(self.exp_margin_in_spin)
        margins_row.addWidget(self.exp_margin_out_spin)
        exp_form.addRow("Rand I/A:", margins_row)

        self.exp_notes_combo = QComboBox()
        for key, label in _NOTES_MODE_CHOICES:
            self.exp_notes_combo.addItem(label, userData=key)
        self.exp_notes_combo.currentIndexChanged.connect(self._on_changed)
        exp_form.addRow("Anmerk.:", self.exp_notes_combo)

        self.exp_frontmatter_chk = QCheckBox("Mit Vorspann / Titelei")
        self.exp_frontmatter_chk.toggled.connect(self._on_changed)
        exp_form.addRow("", self.exp_frontmatter_chk)

        self.exp_toc_chk = QCheckBox("Inhaltsverzeichnis")
        self.exp_toc_chk.toggled.connect(self._toggle_custom_export_fields)
        self.exp_toc_chk.toggled.connect(self._on_changed)
        exp_form.addRow("", self.exp_toc_chk)

        self.exp_toc_depth_combo = QComboBox()
        for lvl in range(1, 7):
            self.exp_toc_depth_combo.addItem(f"bis Ebene {lvl}", userData=lvl)
        self.exp_toc_depth_combo.setCurrentIndex(1)
        self.exp_toc_depth_combo.currentIndexChanged.connect(self._on_changed)
        exp_form.addRow("TOC-Tiefe:", self.exp_toc_depth_combo)

        self.exp_output_dir_edit = QLineEdit()
        self.exp_output_dir_edit.setPlaceholderText("Standard (Projekt/export)")
        self.exp_output_dir_edit.editingFinished.connect(self._on_changed)
        exp_form.addRow("Zielordner:", self.exp_output_dir_edit)

        layout.addLayout(exp_form)

        # Normseite / Brief-Profil
        page_header = QLabel("Normseite & Papiermaß")
        page_header.setObjectName("psSection")
        layout.addWidget(page_header)

        self.chk_custom_page = QCheckBox("Eigene Werte für dieses Projekt")
        self.chk_custom_page.toggled.connect(self._toggle_custom_page_fields)
        self.chk_custom_page.toggled.connect(self._on_changed)
        layout.addWidget(self.chk_custom_page)

        page_form = QFormLayout()
        page_form.setSpacing(8)

        self.page_mode_combo = QComboBox()
        self.page_mode_combo.addItem("Normseite (Buch/Text)", userData="normseite")
        self.page_mode_combo.addItem("Brief (DIN 5008)", userData="brief")
        self.page_mode_combo.currentIndexChanged.connect(self._on_changed)
        page_form.addRow("Modus:", self.page_mode_combo)

        self.spin_chars = QSpinBox()
        self.spin_chars.setRange(400, 5000)
        self.spin_chars.setSingleStep(50)
        self.spin_chars.setValue(1800)
        self.spin_chars.valueChanged.connect(self._on_changed)
        page_form.addRow("Zeichen/Seite:", self.spin_chars)

        self.spin_letter_first = QSpinBox()
        self.spin_letter_first.setRange(300, 4000)
        self.spin_letter_first.setSingleStep(50)
        self.spin_letter_first.setValue(1200)
        self.spin_letter_first.valueChanged.connect(self._on_changed)
        page_form.addRow("Brief Seite 1:", self.spin_letter_first)

        layout.addLayout(page_form)
        layout.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll)

        self._toggle_custom_page_fields(False)
        self._toggle_custom_export_fields(False)

    def _populate_theme_combo(self):
        current_key = str(self.theme_combo.currentData() or "")
        self.theme_combo.blockSignals(True)
        self.theme_combo.clear()
        self.theme_combo.addItem("— Globales Standard-Theme —", userData="")
        for key, theme in self._available_themes.items():
            self.theme_combo.addItem(theme.name, userData=key)
        idx = self.theme_combo.findData(current_key)
        if idx < 0 and current_key:
            self.theme_combo.addItem(f"{current_key} (nicht gefunden)", userData=current_key)
            idx = self.theme_combo.count() - 1
        self.theme_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.theme_combo.blockSignals(False)

    def set_available_themes(self, themes: dict[str, Theme]):
        """Aktualisiert die wählbaren Projekt-Themes (inkl. Benutzer- und Plugin-Themes)."""
        self._available_themes = dict(themes)
        self._populate_theme_combo()

    def _populate_template_combo(self):
        current_tpl = str(self.exp_template_combo.currentData() or "")
        self.exp_template_combo.blockSignals(True)
        self.exp_template_combo.clear()
        self.exp_template_combo.addItem("— Global / Automatisch —", userData="")
        for tpl in list_available_typst_templates():
            self.exp_template_combo.addItem(tpl.name, userData=tpl.name)
        idx = self.exp_template_combo.findData(current_tpl)
        if idx < 0 and current_tpl:
            self.exp_template_combo.addItem(current_tpl, userData=current_tpl)
            idx = self.exp_template_combo.count() - 1
        self.exp_template_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.exp_template_combo.blockSignals(False)

    def _populate_csl_combo(self, project_root: Path | None):
        self.csl_combo.blockSignals(True)
        self.csl_combo.clear()
        self.csl_combo.addItem("— Automatisch (Standard) —", userData="")
        self.csl_combo.addItem("Pandoc-Standard (ohne CSL)", userData="__none__")
        for label, path in list_available_csl_files(project_root):
            self.csl_combo.addItem(label, userData=path.name)
        self.csl_combo.blockSignals(False)

    def _toggle_custom_page_fields(self, custom: bool):
        self.spin_chars.setEnabled(custom)
        self.spin_letter_first.setEnabled(custom)

    def _toggle_custom_export_fields(self, *_args):
        has_project = self._project_yaml is not None
        custom = has_project and self.chk_custom_export.isChecked()
        for w in (
            self.exp_format_combo,
            self.exp_template_combo,
            self.exp_paper_combo,
            self.exp_columns_spin,
            self.exp_font_size_spin,
            self.exp_margin_in_spin,
            self.exp_margin_out_spin,
            self.exp_notes_combo,
            self.exp_frontmatter_chk,
            self.exp_toc_chk,
            self.exp_output_dir_edit,
        ):
            w.setEnabled(custom)
        self.exp_toc_depth_combo.setEnabled(custom and self.exp_toc_chk.isChecked())

    def set_available_languages(self, tags: list[str]):
        current = self.lang_combo.currentText().strip() or "de"
        self._loading = True
        self.lang_combo.clear()
        for tag in sorted(set(["de", "en", "fr", "la"] + list(tags))):
            self.lang_combo.addItem(tag)
        self.lang_combo.setCurrentText(current)
        self._loading = False

    def load_from_project(self, project_root: Path | None, global_defaults: dict[str, Any]):
        """Lädt Einstellungen aus projekt.yaml (oder greift auf globale Defaults zurück)."""
        self._loading = True
        try:
            self._project_root = project_root
            self._project_yaml = (project_root / "projekt.yaml") if project_root else None
            self._populate_csl_combo(project_root)
            self._populate_template_combo()

            raw: dict[str, Any] = {}
            data: dict[str, Any] = {}
            if self._project_yaml and self._project_yaml.exists():
                try:
                    parsed = yaml.safe_load(self._project_yaml.read_text(encoding="utf-8")) or {}
                    if isinstance(parsed, dict):
                        raw = parsed
                        if isinstance(parsed.get("settings"), dict):
                            data = parsed["settings"]
                except (OSError, yaml.YAMLError):
                    raw = {}
                    data = {}

            default_lang = str(global_defaults.get("default_project_language", "de"))
            self.lang_combo.setCurrentText(str(data.get("language", default_lang)))

            typo_key = str(data.get("typography", "deutsch"))
            idx = self.typo_combo.findData(typo_key)
            self.typo_combo.setCurrentIndex(idx if idx >= 0 else 0)

            self.spin_autosave.setValue(int(data.get("autosave_seconds", 30)))
            self.spin_snapshots.setValue(int(data.get("max_snapshots", 3)))

            # Projekt-Theme (B5)
            has_project = self._project_yaml is not None
            proj_theme = str(raw.get("theme") or "").strip() if has_project else ""
            self._populate_theme_combo()
            t_idx = self.theme_combo.findData(proj_theme)
            if t_idx < 0 and proj_theme:
                self.theme_combo.addItem(f"{proj_theme} (nicht gefunden)", userData=proj_theme)
                t_idx = self.theme_combo.count() - 1
            self.theme_combo.setCurrentIndex(t_idx if t_idx >= 0 else 0)
            self.theme_combo.setEnabled(has_project)

            # Projekt-Export-Defaults (D2)
            global_exp = normalize_export_defaults(
                global_defaults.get("export_defaults") if isinstance(global_defaults, dict) else None,
                partial=False,
            )
            self._last_global_export_defaults = dict(global_exp)
            proj_exp = normalize_export_defaults(
                raw.get("export_defaults") if isinstance(raw.get("export_defaults"), dict) else None,
                partial=True,
            ) if has_project else {}

            # CSL: Projekt-Export-Default oder bestehendes settings.csl_style
            csl_val = str(proj_exp.get("csl_style") or data.get("csl_style") or "").strip()
            csl_idx = self.csl_combo.findData(csl_val)
            if csl_idx < 0 and csl_val:
                self.csl_combo.addItem(Path(csl_val).stem, userData=csl_val)
                csl_idx = self.csl_combo.count() - 1
            self.csl_combo.setCurrentIndex(csl_idx if csl_idx >= 0 else 0)

            has_custom_export = has_project and any(k != "csl_style" for k in proj_exp)
            self.chk_custom_export.setEnabled(has_project)
            self.chk_custom_export.setChecked(has_custom_export)

            eff_exp = dict(global_exp)
            eff_exp.update(proj_exp)

            f_idx = self.exp_format_combo.findData(eff_exp["format_key"])
            self.exp_format_combo.setCurrentIndex(f_idx if f_idx >= 0 else 0)

            tpl_val = str(eff_exp.get("template_name") or "")
            tpl_idx = self.exp_template_combo.findData(tpl_val)
            if tpl_idx < 0 and tpl_val:
                self.exp_template_combo.addItem(tpl_val, userData=tpl_val)
                tpl_idx = self.exp_template_combo.count() - 1
            self.exp_template_combo.setCurrentIndex(tpl_idx if tpl_idx >= 0 else 0)

            p_idx = self.exp_paper_combo.findData(eff_exp["paper"])
            self.exp_paper_combo.setCurrentIndex(p_idx if p_idx >= 0 else 0)
            self.exp_columns_spin.setValue(int(eff_exp["columns"]))
            self.exp_font_size_spin.setValue(float(eff_exp["font_size"]))
            self.exp_margin_in_spin.setValue(float(eff_exp["margin_inside"]))
            self.exp_margin_out_spin.setValue(float(eff_exp["margin_outside"]))

            n_idx = self.exp_notes_combo.findData(eff_exp["notes_mode"])
            self.exp_notes_combo.setCurrentIndex(n_idx if n_idx >= 0 else 0)
            self.exp_frontmatter_chk.setChecked(bool(eff_exp.get("include_frontmatter", False)))
            self.exp_toc_chk.setChecked(bool(eff_exp["include_toc"]))
            td_idx = self.exp_toc_depth_combo.findData(int(eff_exp["toc_depth"]))
            self.exp_toc_depth_combo.setCurrentIndex(td_idx if td_idx >= 0 else 1)
            self.exp_output_dir_edit.setText(str(eff_exp.get("output_dir") or ""))
            self._toggle_custom_export_fields()

            mode = str(data.get("page_mode", "normseite"))
            m_idx = self.page_mode_combo.findData(mode)
            self.page_mode_combo.setCurrentIndex(m_idx if m_idx >= 0 else 0)

            use_custom = bool(data.get("custom_normseite", False))
            self.chk_custom_page.setChecked(use_custom)
            self._toggle_custom_page_fields(use_custom)

            g_norm = global_defaults.get("normseite", {})
            self.spin_chars.setValue(int(data.get("chars_per_page", g_norm.get("chars_per_page", 1800))))
            self.spin_letter_first.setValue(
                int(data.get("letter_first_page_chars", g_norm.get("letter_first_page_chars", 1200)))
            )

            self.hint_lbl.setText(
                f"Gespeichert in: {self._project_yaml.name}"
                if self._project_yaml
                else "Kein Projekt geöffnet (Einstellungen gelten für die aktuelle Sitzung)."
            )
        finally:
            self._loading = False

    def current_export_defaults(self) -> dict[str, Any]:
        """Liefert die projektspezifischen Export-Überschreibungen (leer, wenn global geerbt wird)."""
        if self._project_yaml is None:
            return {}
        out: dict[str, Any] = {}
        if self.chk_custom_export.isChecked():
            out.update(
                {
                    "format_key": str(self.exp_format_combo.currentData() or "pdf_book"),
                    "template_name": str(self.exp_template_combo.currentData() or ""),
                    "paper": str(self.exp_paper_combo.currentData() or "a5"),
                    "columns": self.exp_columns_spin.value(),
                    "font_size": self.exp_font_size_spin.value(),
                    "margin_inside": self.exp_margin_in_spin.value(),
                    "margin_outside": self.exp_margin_out_spin.value(),
                    "notes_mode": str(self.exp_notes_combo.currentData() or "footnotes"),
                    "include_frontmatter": self.exp_frontmatter_chk.isChecked(),
                    "include_toc": self.exp_toc_chk.isChecked(),
                    "toc_depth": int(self.exp_toc_depth_combo.currentData() or 2),
                    "output_dir": self.exp_output_dir_edit.text().strip(),
                }
            )
        csl_val = str(self.csl_combo.currentData() or "").strip()
        if csl_val:
            out["csl_style"] = csl_val
        return normalize_export_defaults(out, partial=True)

    def current_values(self) -> dict[str, Any]:
        return {
            "language": self.lang_combo.currentText().strip().lower() or "de",
            "typography": str(self.typo_combo.currentData() or "deutsch"),
            "autosave_seconds": self.spin_autosave.value(),
            "max_snapshots": self.spin_snapshots.value(),
            "csl_style": str(self.csl_combo.currentData() or ""),
            "page_mode": str(self.page_mode_combo.currentData() or "normseite"),
            "custom_normseite": self.chk_custom_page.isChecked(),
            "chars_per_page": self.spin_chars.value(),
            "letter_first_page_chars": self.spin_letter_first.value(),
            "theme": str(self.theme_combo.currentData() or "") if self._project_yaml else "",
            "export_defaults": self.current_export_defaults(),
        }

    def _on_changed(self, *_args):
        if self._loading:
            return
        vals = self.current_values()
        self._save_to_project_yaml(vals)
        self.projectLanguageChanged.emit(vals["language"])
        self.typographyChanged.emit(vals["typography"])
        self.autosaveIntervalChanged.emit(vals["autosave_seconds"])
        self.snapshotLimitChanged.emit(vals["max_snapshots"])
        self.cslChanged.emit(vals["csl_style"])
        self.normseiteChanged.emit(vals)
        self.projectThemeChanged.emit(vals["theme"])
        self.projectExportDefaultsChanged.emit(vals["export_defaults"])

    def _save_to_project_yaml(self, vals: dict[str, Any]):
        if not self._project_yaml or not self._project_yaml.exists():
            return
        try:
            raw = yaml.safe_load(self._project_yaml.read_text(encoding="utf-8")) or {}
            if not isinstance(raw, dict):
                return
            settings_block = {
                k: vals[k]
                for k in (
                    "language",
                    "typography",
                    "autosave_seconds",
                    "max_snapshots",
                    "csl_style",
                    "page_mode",
                    "custom_normseite",
                    "chars_per_page",
                    "letter_first_page_chars",
                )
            }
            raw["settings"] = settings_block
            raw["theme"] = str(vals.get("theme") or "").strip()
            raw["export_defaults"] = normalize_export_defaults(
                vals.get("export_defaults"), partial=True
            )
            self._project_yaml.write_text(
                yaml.safe_dump(raw, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
        except (OSError, yaml.YAMLError):
            pass

    def apply_theme(self, theme: Theme):
        self.setStyleSheet(f"""
            ProjectSettingsPanel, QScrollArea, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLabel#psHeader {{
                font-size: 13px;
                font-weight: bold;
                color: {theme.toolbar_fg};
            }}
            QLabel#psSection {{
                font-size: 11px;
                font-weight: bold;
                color: {theme.comment_fg};
                margin-top: 6px;
            }}
            QLabel#psHint {{
                font-size: 11px;
                color: {theme.comment_fg};
            }}
            QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
        """)
