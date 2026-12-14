"""
Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang v0.2.0 & Cooklang (.cook).

Nutzt die einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) und die
TaxoLang-Engine (`core/taxolang_engine.py`, PyO3 bevorzugt mit CLI-Fallback) und
rendert Einzeldateien (`.taxo`, `.taxo.list`, `.taxo.inv`), ganze Sammlungsordner
sowie `.cook`-Rezepte über Jinja2-Templates aus `assets/import_templates/` direkt
zu sauberem Djot.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.import_pipeline import (
    ImportPipelineError,
    WarenkundeIndex,
    check_taxolang_directory,
    enrich_cooklang_with_warenkunde,
    extract_cooklang_json,
    extract_taxolang_collection,
    extract_taxolang_json,
    extract_taxolang_mermaid,
    extract_taxolang_tree,
    get_taxolang_backend_info,
    get_user_import_templates_dir,
    is_taxolang_list_data,
    list_import_templates,
    prepare_taxolang_collection_context,
    prepare_taxolang_context,
    prepare_taxolang_list_context,
    render_import_template,
    resolve_import_binary,
    scale_cooklang_recipe,
    suggest_taxolang_template,
    taxolang_builtin_profiles,
)
from core.taxolang_engine import TaxoLangError
from core.themes import BUILTIN_THEMES, Theme


class FachImportDialog(QDialog):
    """Import-Dialog für strukturierte Fachdaten (TaxoLang / Cooklang → Djot)."""

    def __init__(self, parent=None, *, initial_dir: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle("Fachdaten importieren (TaxoLang / Cooklang → Djot)")
        self.resize(780, 680)
        self._initial_dir = Path(initial_dir) if initial_dir else Path.home()
        self._loading = False
        self._user_picked_template = False
        self._last_json: dict[str, Any] | None = None
        self._last_check_report: dict[str, Any] | None = None
        self.result_djot: str = ""
        self.insert_mode: str = "cursor"  # "cursor" | "new_doc"

        self._build_ui()
        self._apply_theme(getattr(parent, "theme", None) or BUILTIN_THEMES["papier"])
        self._refresh_format_state()

    def _apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setStyleSheet(f"""
            QDialog, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
                color: {theme.heading_fg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }}
            QLineEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 6px;
            }}
            QPushButton {{
                background-color: {theme.button_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{ background-color: {theme.button_hover}; }}
        """)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # --- Quelle & Format ---
        src_box = QGroupBox("1. Quelle & Format")
        src_form = QFormLayout(src_box)

        self.format_combo = QComboBox()
        self.format_combo.addItem("TaxoLang (.taxo / .taxo.list / .taxo.inv / Ordner)", "taxolang")
        self.format_combo.addItem("Cooklang (.cook)", "cooklang")
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        src_form.addRow("Format:", self.format_combo)

        self.binary_status_lbl = QLabel()
        self.binary_status_lbl.setWordWrap(True)
        src_form.addRow("Parser-Backend:", self.binary_status_lbl)

        file_row = QHBoxLayout()
        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("Pfad zu .taxo / .taxo.list / .taxo.inv oder Sammlungsordner…")
        self.file_edit.textChanged.connect(self._on_source_text_changed)
        self.btn_file = QPushButton("Datei…")
        self.btn_file.clicked.connect(self._pick_source_file)
        self.btn_folder = QPushButton("Ordner…")
        self.btn_folder.setToolTip("Kompletten TaxoLang-Sammlungsordner rekursiv importieren")
        self.btn_folder.clicked.connect(self._pick_source_folder)
        file_row.addWidget(self.file_edit, stretch=1)
        file_row.addWidget(self.btn_file)
        file_row.addWidget(self.btn_folder)
        src_form.addRow("Quelle:", file_row)

        root.addWidget(src_box)

        # --- TaxoLang-Optionen ---
        self.taxo_box = QGroupBox("2. TaxoLang-Optionen")
        taxo_vbox = QVBoxLayout(self.taxo_box)
        taxo_form = QFormLayout()

        self.profile_combo = QComboBox()
        self.profile_combo.addItem("Automatisch (Profil-Kaskade)", "auto")
        for prof in taxolang_builtin_profiles():
            key = prof.get("key", "")
            desc = prof.get("description", key)
            short_desc = desc.split("(", 1)[0].strip() or key.capitalize()
            self.profile_combo.addItem(f"{short_desc} (eingebettet: {key})", f"builtin:{key}")
        self.profile_combo.addItem("Eigene .profile.toml-Datei…", "custom")
        self.profile_combo.currentIndexChanged.connect(self._on_profile_combo_changed)
        taxo_form.addRow("Fachprofil:", self.profile_combo)

        self.custom_profile_widget = QWidget()
        prof_row = QHBoxLayout(self.custom_profile_widget)
        prof_row.setContentsMargins(0, 0, 0, 0)
        self.profile_edit = QLineEdit()
        self.profile_edit.setPlaceholderText("Pfad zu eigener .profile.toml (z. B. biologie.profile.toml)")
        btn_prof = QPushButton("Profil wählen…")
        btn_prof.clicked.connect(self._pick_profile_file)
        prof_row.addWidget(self.profile_edit, stretch=1)
        prof_row.addWidget(btn_prof)
        self.custom_profile_widget.setVisible(False)
        taxo_form.addRow("", self.custom_profile_widget)
        taxo_vbox.addLayout(taxo_form)

        # Sammlungs-Optionen (nur sichtbar, wenn ein Ordner gewählt ist)
        self.collection_opts_widget = QWidget()
        coll_form = QFormLayout(self.collection_opts_widget)
        coll_form.setContentsMargins(0, 4, 0, 0)

        order_row = QHBoxLayout()
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Alphabetisch (nach Titel)", "alpha")
        self.sort_combo.addItem("Hierarchisch (Stammbaum)", "tree")
        self.overview_combo = QComboBox()
        self.overview_combo.addItem("Keine Übersicht", "none")
        self.overview_combo.addItem("Djot-Gliederungsliste", "djot")
        self.overview_combo.addItem("Mermaid-Diagramm", "mermaid")
        order_row.addWidget(self.sort_combo, stretch=1)
        order_row.addWidget(QLabel("Übersicht:"))
        order_row.addWidget(self.overview_combo, stretch=1)
        coll_form.addRow("Sortierung:", order_row)

        check_row = QHBoxLayout()
        self.chk_run_check = QCheckBox("Sammlung beim Vorschau-Erzeugen prüfen (nicht blockierend)")
        self.chk_run_check.setChecked(True)
        self.btn_check_details = QPushButton("Prüfdetails…")
        self.btn_check_details.setVisible(False)
        self.btn_check_details.clicked.connect(self._show_check_details)
        check_row.addWidget(self.chk_run_check, stretch=1)
        check_row.addWidget(self.btn_check_details)
        coll_form.addRow("Qualitätscheck:", check_row)

        self.check_status_lbl = QLabel()
        self.check_status_lbl.setWordWrap(True)
        self.check_status_lbl.setVisible(False)
        coll_form.addRow("", self.check_status_lbl)

        self.collection_opts_widget.setVisible(False)
        taxo_vbox.addWidget(self.collection_opts_widget)
        root.addWidget(self.taxo_box)

        # --- Cooklang-Optionen ---
        self.cook_box = QGroupBox("2. Cooklang-Optionen")
        cook_form = QFormLayout(self.cook_box)

        serv_row = QHBoxLayout()
        self.servings_spin = QDoubleSpinBox()
        self.servings_spin.setRange(0.0, 200.0)
        self.servings_spin.setDecimals(1)
        self.servings_spin.setSingleStep(1.0)
        self.servings_spin.setSpecialValueText("Original übernehmen")
        self.servings_spin.setValue(0.0)
        self.chk_norm_units = QCheckBox("Einheiten vereinheitlichen (tbsp → EL, gramm → g …)")
        self.chk_norm_units.setChecked(True)
        serv_row.addWidget(self.servings_spin)
        serv_row.addWidget(self.chk_norm_units, stretch=1)
        cook_form.addRow("Portionen:", serv_row)

        wk_row = QHBoxLayout()
        self.warenkunde_edit = QLineEdit()
        self.warenkunde_edit.setPlaceholderText("Optional: Warenkunde-JSON oder TaxoLang-Ordner…")
        btn_wk_json = QPushButton("JSON…")
        btn_wk_json.clicked.connect(self._pick_warenkunde_file)
        btn_wk_dir = QPushButton("Ordner…")
        btn_wk_dir.setToolTip("TaxoLang-Warenkunde-Ordner direkt für den Synonym-Abgleich verwenden")
        btn_wk_dir.clicked.connect(self._pick_warenkunde_folder)
        wk_row.addWidget(self.warenkunde_edit, stretch=1)
        wk_row.addWidget(btn_wk_json)
        wk_row.addWidget(btn_wk_dir)
        cook_form.addRow("Warenkunde-Quelle:", wk_row)
        root.addWidget(self.cook_box)

        # --- Template & Vorschau ---
        tpl_box = QGroupBox("3. Djot-Vorlage (Jinja2) & Vorschau")
        tpl_vbox = QVBoxLayout(tpl_box)

        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("Vorlage:"))
        self.template_combo = QComboBox()
        self.template_combo.activated.connect(self._on_template_user_activated)
        tpl_row.addWidget(self.template_combo, stretch=1)
        self.btn_render = QPushButton("Vorschau erzeugen")
        self.btn_render.clicked.connect(self.generate_preview)
        tpl_row.addWidget(self.btn_render)
        tpl_vbox.addLayout(tpl_row)

        user_tpl_hint = QLabel(
            f"Eigene Vorlagen können unter {get_user_import_templates_dir()} abgelegt werden."
        )
        user_tpl_hint.setStyleSheet("font-size: 10.5px; color: gray;")
        user_tpl_hint.setWordWrap(True)
        tpl_vbox.addWidget(user_tpl_hint)

        self.preview_edit = QPlainTextEdit()
        self.preview_edit.setPlaceholderText("Hier erscheint das gerenderte Djot (vor dem Einfügen editierbar)…")
        tpl_vbox.addWidget(self.preview_edit, stretch=1)

        root.addWidget(tpl_box, stretch=1)

        # --- Aktionsleiste ---
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_insert_cursor = QPushButton("Am Cursor einfügen")
        self.btn_insert_cursor.setDefault(True)
        self.btn_insert_cursor.clicked.connect(lambda: self._accept_with_mode("cursor"))
        self.btn_insert_new = QPushButton("Als neues Dokument")
        self.btn_insert_new.clicked.connect(lambda: self._accept_with_mode("new_doc"))
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)

        btn_row.addWidget(self.btn_insert_cursor)
        btn_row.addWidget(self.btn_insert_new)
        btn_row.addWidget(btn_cancel)
        root.addLayout(btn_row)

    @property
    def current_format(self) -> str:
        return str(self.format_combo.currentData() or "taxolang")

    def _effective_profile_spec(self) -> str | Path | None:
        choice = str(self.profile_combo.currentData() or "auto")
        manual_path = self.profile_edit.text().strip()
        if choice == "custom":
            return Path(manual_path) if manual_path else None
        if choice == "auto" and manual_path:
            # Rückwärtskompatibilität, falls Aufrufer/Tests profile_edit direkt setzen
            return Path(manual_path)
        if choice == "auto":
            return None
        return choice

    def _on_format_changed(self) -> None:
        if self._loading:
            return
        self._last_json = None
        self._last_check_report = None
        self._user_picked_template = False
        self._refresh_format_state()

    def _on_profile_combo_changed(self) -> None:
        if self._loading:
            return
        choice = str(self.profile_combo.currentData() or "auto")
        self.custom_profile_widget.setVisible(choice == "custom")
        if choice != "custom":
            self.profile_edit.clear()
        self._apply_template_suggestion_if_auto()

    def _on_template_user_activated(self) -> None:
        if not self._loading:
            self._user_picked_template = True

    def _on_source_text_changed(self) -> None:
        if self._loading:
            return
        self._last_json = None
        self._last_check_report = None
        self._update_check_banner(None)
        self._refresh_source_mode()
        self._apply_template_suggestion_if_auto()

    def _refresh_source_mode(self) -> None:
        if self.current_format != "taxolang":
            self.collection_opts_widget.setVisible(False)
            return
        src_text = self.file_edit.text().strip()
        is_dir = bool(src_text) and Path(src_text).is_dir()
        self.collection_opts_widget.setVisible(is_dir)

    def _select_template_by_name(self, name: str) -> None:
        if not name:
            return
        idx = self.template_combo.findData(name)
        if idx >= 0:
            prev_loading = self._loading
            self._loading = True
            try:
                self.template_combo.setCurrentIndex(idx)
            finally:
                self._loading = prev_loading

    def _apply_template_suggestion_if_auto(self, *, data: dict[str, Any] | None = None) -> None:
        if self._user_picked_template or self.current_format != "taxolang":
            return
        src_text = self.file_edit.text().strip()
        if not src_text:
            return
        available = [str(self.template_combo.itemData(i)) for i in range(self.template_combo.count())]
        suggested = suggest_taxolang_template(
            Path(src_text),
            data=data,
            profile_spec=self._effective_profile_spec(),
            available_templates=available,
        )
        self._select_template_by_name(suggested)

    def _refresh_format_state(self) -> None:
        self._loading = True
        try:
            fmt = self.current_format
            is_taxo = fmt == "taxolang"
            self.taxo_box.setVisible(is_taxo)
            self.cook_box.setVisible(not is_taxo)
            self.btn_folder.setVisible(is_taxo)
            self.file_edit.setPlaceholderText(
                "Pfad zu .taxo / .taxo.list / .taxo.inv oder Sammlungsordner…"
                if is_taxo
                else "Pfad zu einer .cook-Datei…"
            )

            if is_taxo:
                info = get_taxolang_backend_info()
                if info.mode == "native" or (info.mode == "cli" and info.is_v02_capable):
                    self.binary_status_lbl.setText(f"✓ {info.detail}")
                    self.binary_status_lbl.setStyleSheet("color: #2E7D32;")
                elif info.mode == "cli":
                    self.binary_status_lbl.setText(
                        f"⚠ {info.detail} – Für Ordner, Listen & Stammbaum wird TaxoLang ≥ v0.2.0 benötigt."
                    )
                    self.binary_status_lbl.setStyleSheet("color: #B26A00;")
                else:
                    self.binary_status_lbl.setText(f"⚠ {info.detail}")
                    self.binary_status_lbl.setStyleSheet("color: #B23B3B;")
            else:
                exe = resolve_import_binary(fmt)
                if exe is not None:
                    self.binary_status_lbl.setText(f"✓ Gefunden: {exe}")
                    self.binary_status_lbl.setStyleSheet("color: #2E7D32;")
                else:
                    self.binary_status_lbl.setText(
                        "⚠ Nicht gefunden (cook2json.exe in assets/bin/ oder Benutzerverzeichnis ablegen)."
                    )
                    self.binary_status_lbl.setStyleSheet("color: #B23B3B;")

            self.template_combo.clear()
            for entry in list_import_templates(fmt):
                label = f"{entry.name} (Benutzervorlage)" if entry.is_user_override else entry.name
                self.template_combo.addItem(label, entry.name)

            self._refresh_source_mode()
        finally:
            self._loading = False
        self._apply_template_suggestion_if_auto()

    def _pick_source_file(self) -> None:
        fmt = self.current_format
        flt = (
            "TaxoLang-Dateien (*.taxo *.taxo.list *.taxo.inv);;Listen & Inventare (*.taxo.list *.taxo.inv);;Alle Dateien (*.*)"
            if fmt == "taxolang"
            else "Cooklang-Rezepte (*.cook);;Alle Dateien (*.*)"
        )
        chosen, _ = QFileDialog.getOpenFileName(self, "Fachdatei auswählen", str(self._initial_dir), flt)
        if not chosen:
            return
        p = Path(chosen)
        self._initial_dir = p.parent
        self._user_picked_template = False
        lower_name = p.name.lower()
        if lower_name.endswith((".taxo", ".taxo.list", ".taxo.inv")) and self.current_format != "taxolang":
            self.format_combo.setCurrentIndex(0)
        elif p.suffix.lower() == ".cook" and self.current_format != "cooklang":
            self.format_combo.setCurrentIndex(1)
        self.file_edit.setText(str(p))

    def _pick_source_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "TaxoLang-Sammlungsordner auswählen",
            str(self._initial_dir),
        )
        if not chosen:
            return
        p = Path(chosen)
        self._initial_dir = p
        self._user_picked_template = False
        if self.current_format != "taxolang":
            self.format_combo.setCurrentIndex(0)
        self.file_edit.setText(str(p))

    def _pick_profile_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "TaxoLang-Profil auswählen",
            str(self._initial_dir),
            "TOML-Profile (*.toml);;Alle Dateien (*.*)",
        )
        if chosen:
            idx = self.profile_combo.findData("custom")
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)
            self.custom_profile_widget.setVisible(True)
            self.profile_edit.setText(chosen)
            self._apply_template_suggestion_if_auto()

    def _pick_warenkunde_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Warenkunde-JSON-Index auswählen",
            str(self._initial_dir),
            "JSON-Dateien (*.json);;Alle Dateien (*.*)",
        )
        if chosen:
            self.warenkunde_edit.setText(chosen)

    def _pick_warenkunde_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "TaxoLang-Warenkunde-Ordner auswählen",
            str(self._initial_dir),
        )
        if chosen:
            self.warenkunde_edit.setText(chosen)

    def _update_check_banner(self, report: dict[str, Any] | None) -> None:
        self._last_check_report = report
        if not isinstance(report, dict):
            self.check_status_lbl.setVisible(False)
            self.btn_check_details.setVisible(False)
            return

        diags = report.get("diagnostics") or []
        errors = sum(1 for d in diags if isinstance(d, dict) and d.get("severity") == "error")
        warnings = sum(1 for d in diags if isinstance(d, dict) and d.get("severity") == "warning")
        checked = int(report.get("checked_files") or 0)

        if errors == 0 and warnings == 0:
            self.check_status_lbl.setText(f"✓ Prüfung ohne Beanstandungen ({checked} Datei(en) geprüft).")
            self.check_status_lbl.setStyleSheet("color: #2E7D32; font-size: 11px;")
            self.btn_check_details.setVisible(False)
        else:
            self.check_status_lbl.setText(
                f"⚠ Sammlung geprüft ({checked} Datei(en)): {errors} Fehler, {warnings} Warnung(en) – Import bleibt möglich."
            )
            self.check_status_lbl.setStyleSheet("color: #B26A00; font-size: 11px;")
            self.btn_check_details.setVisible(True)
        self.check_status_lbl.setVisible(True)

    def _show_check_details(self) -> None:
        report = self._last_check_report
        if not isinstance(report, dict):
            return
        lines: list[str] = []
        for d in report.get("diagnostics") or []:
            if not isinstance(d, dict):
                continue
            sev = str(d.get("severity", "warning")).upper()
            p = str(d.get("path") or "").strip()
            msg = str(d.get("message") or "").strip()
            lines.append(f"[{sev}] {p}: {msg}" if p else f"[{sev}] {msg}")
        text = "\n".join(lines[:80])
        if len(lines) > 80:
            text += f"\n… (+{len(lines) - 80} weitere Meldungen)"
        QMessageBox.information(self, "TaxoLang-Sammlungsprüfung", text or "Keine Meldungen.")

    def generate_preview(self) -> bool:
        """Führt Extraktion, Aufbereitung und Jinja2-Rendering aus und füllt die Vorschau."""
        src_text = self.file_edit.text().strip()
        if not src_text:
            QMessageBox.information(
                self,
                "Quelle fehlt",
                "Bitte zuerst eine .taxo-/.taxo.list-/.taxo.inv-Datei, einen Sammlungsordner oder eine .cook-Datei auswählen.",
            )
            return False

        fmt = self.current_format
        src_path = Path(src_text)
        try:
            if fmt == "taxolang":
                prof_spec = self._effective_profile_spec()
                if src_path.is_dir():
                    raw_json = extract_taxolang_collection(src_path, profile_spec=prof_spec)
                    if not (raw_json.get("documents") or []):
                        raise ImportPipelineError(
                            f"Im Ordner '{src_path}' wurden keine passenden TaxoLang-Stammdateien gefunden."
                        )

                    sort_mode = str(self.sort_combo.currentData() or "alpha")
                    tree_overview = str(self.overview_combo.currentData() or "none")
                    tree_graph = (
                        extract_taxolang_tree(src_path, profile_spec=prof_spec)
                        if (sort_mode == "tree" or tree_overview == "djot")
                        else None
                    )
                    mermaid_src = (
                        extract_taxolang_mermaid(src_path, profile_spec=prof_spec)
                        if tree_overview == "mermaid"
                        else ""
                    )

                    check_report: dict[str, Any] | None = None
                    if self.chk_run_check.isChecked():
                        try:
                            check_report = check_taxolang_directory(src_path, profile_spec=prof_spec)
                        except (ImportPipelineError, TaxoLangError):
                            check_report = None
                    self._update_check_banner(check_report)

                    context = prepare_taxolang_collection_context(
                        raw_json,
                        source_name=src_path.name,
                        tree_graph=tree_graph,
                        mermaid=mermaid_src,
                        sort_mode=sort_mode,
                        tree_overview=tree_overview,
                        check_report=check_report,
                    )
                else:
                    self._update_check_banner(None)
                    raw_json = extract_taxolang_json(src_path, profile_spec=prof_spec)
                    self._apply_template_suggestion_if_auto(data=raw_json)
                    if is_taxolang_list_data(raw_json):
                        context = prepare_taxolang_list_context(raw_json, source_name=src_path.name)
                    else:
                        context = prepare_taxolang_context(raw_json, source_name=src_path.name)
            else:
                self._update_check_banner(None)
                raw_json = extract_cooklang_json(src_path)
                target_serv = self.servings_spin.value() if self.servings_spin.value() > 0 else None
                context = scale_cooklang_recipe(
                    raw_json,
                    target_servings=target_serv,
                    normalize_units=self.chk_norm_units.isChecked(),
                    source_name=src_path.name,
                )
                wk_str = self.warenkunde_edit.text().strip()
                if wk_str:
                    wk_idx = WarenkundeIndex.from_taxolang_source(Path(wk_str))
                    context = enrich_cooklang_with_warenkunde(context, wk_idx)

            tpl_name = str(self.template_combo.currentData() or "").strip()
            if not tpl_name:
                QMessageBox.warning(self, "Vorlage fehlt", "Keine Jinja2-Importvorlage für dieses Format gefunden.")
                return False

            rendered = render_import_template(fmt, tpl_name, context)
        except (ImportPipelineError, TaxoLangError) as exc:
            QMessageBox.warning(self, "Fach-Import fehlgeschlagen", str(exc))
            return False

        self._last_json = raw_json
        self.preview_edit.setPlainText(rendered)
        return True

    def _accept_with_mode(self, mode: str) -> None:
        if not self.preview_edit.toPlainText().strip() and not self.generate_preview():
            return
        self.result_djot = self.preview_edit.toPlainText().strip() + "\n"
        self.insert_mode = mode
        self.accept()
