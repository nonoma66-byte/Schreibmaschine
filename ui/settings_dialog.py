from __future__ import annotations

import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.i18n import available_languages, init_i18n, tr
from core.settings import (
    IGNORE_DICT_TOKEN,
    AppSettings,
    detect_tool_path,
    is_tool_available,
    list_installed_dicts,
)


class SettingsDialog(QDialog):
    """Globale Programmeinstellungen (Sprache, Tool-Pfade, Wörterbücher, Normseite)."""

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.installed_dicts = list_installed_dicts()
        self._tool_edits: dict[str, QLineEdit] = {}
        self._tool_status: dict[str, QLabel] = {}

        self.setWindowTitle(tr("settings.title"))
        self.resize(620, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general_tab(), tr("settings.tab.general"))
        self.tabs.addTab(self._build_tools_tab(), tr("settings.tab.tools"))
        self.tabs.addTab(self._build_dicts_tab(), tr("settings.tab.dicts"))
        self.tabs.addTab(self._build_page_tab(), tr("settings.tab.page"))
        root.addWidget(self.tabs, stretch=1)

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
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_rem)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        return tab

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

        self.settings.save()
        self.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    cfg = AppSettings.load()
    init_i18n(cfg.ui_language)
    dlg = SettingsDialog(cfg)
    dlg.exec()