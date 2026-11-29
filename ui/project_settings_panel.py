from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.exporter import list_available_csl_files
from core.themes import BUILTIN_THEMES, Theme
from core.typography import PROFILES


class ProjectSettingsPanel(QWidget):
    """Linker Tab für alle projektbezogenen Einstellungen (Sprache, Typografie, Autosave, CSL, Normseite)."""

    projectLanguageChanged = Signal(str)
    typographyChanged = Signal(str)
    autosaveIntervalChanged = Signal(int)
    snapshotLimitChanged = Signal(int)
    normseiteChanged = Signal(dict)
    cslChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_yaml: Path | None = None
        self._project_root: Path | None = None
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

        layout.addLayout(form)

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
        self._project_root = project_root
        self._project_yaml = (project_root / "projekt.yaml") if project_root else None
        self._populate_csl_combo(project_root)

        data: dict[str, Any] = {}
        if self._project_yaml and self._project_yaml.exists():
            try:
                raw = yaml.safe_load(self._project_yaml.read_text(encoding="utf-8")) or {}
                if isinstance(raw, dict) and isinstance(raw.get("settings"), dict):
                    data = raw["settings"]
            except (OSError, yaml.YAMLError):
                data = {}

        default_lang = str(global_defaults.get("default_project_language", "de"))
        self.lang_combo.setCurrentText(str(data.get("language", default_lang)))

        typo_key = str(data.get("typography", "deutsch"))
        idx = self.typo_combo.findData(typo_key)
        self.typo_combo.setCurrentIndex(idx if idx >= 0 else 0)

        self.spin_autosave.setValue(int(data.get("autosave_seconds", 30)))
        self.spin_snapshots.setValue(int(data.get("max_snapshots", 3)))

        csl_val = str(data.get("csl_style", ""))
        csl_idx = self.csl_combo.findData(csl_val)
        if csl_idx < 0 and csl_val:
            # Falls eine benutzerdefinierte/externe CSL gespeichert war
            self.csl_combo.addItem(Path(csl_val).stem, userData=csl_val)
            csl_idx = self.csl_combo.count() - 1
        self.csl_combo.setCurrentIndex(csl_idx if csl_idx >= 0 else 0)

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
        self._loading = False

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

    def _save_to_project_yaml(self, vals: dict[str, Any]):
        if not self._project_yaml or not self._project_yaml.exists():
            return
        try:
            raw = yaml.safe_load(self._project_yaml.read_text(encoding="utf-8")) or {}
            if not isinstance(raw, dict):
                return
            raw["settings"] = vals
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
            QComboBox, QSpinBox {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
        """)
