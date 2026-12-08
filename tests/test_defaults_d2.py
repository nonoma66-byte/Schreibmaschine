from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import yaml

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.document import DjotDocument
from core.project import BookProject, resolve_export_defaults
from core.settings import DEFAULT_EXPORT_DEFAULTS, AppSettings, normalize_export_defaults
from core.themes import BUILTIN_THEMES, load_all_themes
from ui.export_dialog import ExportDialog
from ui.project_settings_panel import ProjectSettingsPanel
from ui.settings_dialog import SettingsDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_app_settings_export_defaults_fallback_and_roundtrip(tmp_path: Path) -> None:
    # Legacy settings.json ohne export_defaults
    legacy_path = tmp_path / "settings.json"
    legacy_path.write_text(json.dumps({"theme": "buero"}), encoding="utf-8")

    loaded = AppSettings.load(legacy_path)
    assert loaded.theme == "buero"
    assert loaded.export_defaults == DEFAULT_EXPORT_DEFAULTS

    # Ungültige Werte werden defensiv bereinigt
    loaded.export_defaults = normalize_export_defaults(
        {
            "format_key": "ungueltig",
            "paper": "a4",
            "columns": 99,
            "font_size": 3.0,
            "margin_inside": 100.0,
            "toc_depth": 0,
            "include_toc": True,
            "notes_mode": "end_after_refs",
        },
        partial=False,
    )
    loaded.save(legacy_path)

    reloaded = AppSettings.load(legacy_path)
    assert reloaded.export_defaults["format_key"] == "pdf_book"
    assert reloaded.export_defaults["paper"] == "a4"
    assert reloaded.export_defaults["columns"] == 2
    assert reloaded.export_defaults["font_size"] == 8.0
    assert reloaded.export_defaults["margin_inside"] == 45.0
    assert reloaded.export_defaults["toc_depth"] == 1
    assert reloaded.export_defaults["include_toc"] is True
    assert reloaded.export_defaults["notes_mode"] == "end_after_refs"


def test_book_project_theme_export_defaults_and_yaml_preservation(tmp_path: Path) -> None:
    proj_dir = tmp_path / "HistorischesBuch"
    proj = BookProject.create(proj_dir, title="Chronik", author="Sven")

    # Simulierte Zusatzblöcke (settings + plugins) in projekt.yaml
    raw = yaml.safe_load(proj.config_path.read_text(encoding="utf-8"))
    raw["settings"] = {"language": "de", "csl_style": "stadtarchiv.csl"}
    raw["plugins"] = {"beispiel_plugin": {"aktiv": True}}
    proj.config_path.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")

    proj.theme = "historiker"
    proj.export_defaults = {"paper": "a5", "notes_mode": "chapter"}
    proj.save_config()

    # Zusatzblöcke bleiben erhalten!
    saved_raw = yaml.safe_load(proj.config_path.read_text(encoding="utf-8"))
    assert saved_raw["settings"]["language"] == "de"
    assert saved_raw["plugins"]["beispiel_plugin"]["aktiv"] is True
    assert saved_raw["theme"] == "historiker"
    assert saved_raw["export_defaults"] == {"paper": "a5", "notes_mode": "chapter"}

    reloaded = BookProject.load(proj_dir)
    assert reloaded.theme == "historiker"
    assert reloaded.export_defaults["paper"] == "a5"
    assert reloaded.export_defaults["notes_mode"] == "chapter"
    # Legacy settings.csl_style wird als Fallback übernommen
    assert reloaded.export_defaults["csl_style"] == "stadtarchiv.csl"


def test_resolve_export_defaults_precedence(tmp_path: Path) -> None:
    settings = AppSettings(theme="buero")
    settings.export_defaults = normalize_export_defaults(
        {
            "paper": "a4",
            "columns": 2,
            "font_size": 11.5,
            "notes_mode": "end_before_refs",
            "include_toc": True,
            "toc_depth": 3,
        },
        partial=False,
    )

    # Einzeldatei (project=None) nutzt globale Defaults
    single = resolve_export_defaults(settings, None)
    assert single["paper"] == "a4"
    assert single["columns"] == 2
    assert single["font_size"] == 11.5
    assert single["notes_mode"] == "end_before_refs"
    assert single["include_toc"] is True
    assert single["toc_depth"] == 3

    # Projekt überschreibt nur gesetzte Schlüssel (paper=a5, include_toc=False)
    proj = BookProject.create(tmp_path / "Roman", title="Roman")
    proj.export_defaults = {"paper": "a5", "include_toc": False}
    merged = resolve_export_defaults(settings, proj)
    assert merged["paper"] == "a5"
    assert merged["include_toc"] is False
    # Nicht überschriebene Felder erben weiter von settings
    assert merged["columns"] == 2
    assert merged["font_size"] == 11.5
    assert merged["notes_mode"] == "end_before_refs"
    assert merged["toc_depth"] == 3


def test_settings_dialog_saves_export_defaults(qapp, tmp_path: Path, monkeypatch) -> None:
    settings_file = tmp_path / "settings.json"
    settings = AppSettings(theme="buero")
    monkeypatch.setattr(settings, "save", lambda: AppSettings.save(settings, settings_file))

    dlg = SettingsDialog(settings)
    assert dlg._loading is False

    idx_a4 = dlg.exp_paper_combo.findData("a4")
    assert idx_a4 >= 0
    dlg.exp_paper_combo.setCurrentIndex(idx_a4)
    dlg.exp_columns_spin.setValue(2)
    dlg.exp_toc_chk.setChecked(True)
    dlg._on_save()

    reloaded = AppSettings.load(settings_file)
    assert reloaded.export_defaults["paper"] == "a4"
    assert reloaded.export_defaults["columns"] == 2
    assert reloaded.export_defaults["include_toc"] is True


def test_project_settings_panel_loading_guard_and_persistence(qapp, tmp_path: Path) -> None:
    proj = BookProject.create(tmp_path / "TestProjekt", title="Testprojekt")
    proj.theme = "historiker"
    proj.export_defaults = {"paper": "a5"}
    proj.save_config()

    panel = ProjectSettingsPanel()
    panel.set_available_themes(load_all_themes())

    emitted_themes: list[str] = []
    emitted_exports: list[dict] = []
    panel.projectThemeChanged.connect(emitted_themes.append)
    panel.projectExportDefaultsChanged.connect(emitted_exports.append)

    global_cfg = AppSettings(theme="buero")
    global_cfg.export_defaults["paper"] = "a4"

    # Laden darf keine Signale feuern (_loading-Flag!)
    panel.load_from_project(proj.root, global_cfg.to_dict())
    assert emitted_themes == []
    assert emitted_exports == []
    assert panel.theme_combo.currentData() == "historiker"
    assert panel.chk_custom_export.isChecked() is True
    assert panel.exp_paper_combo.currentData() == "a5"

    # Manuelle Änderung speichert sauber in projekt.yaml und feuert Signale
    idx_jb = panel.exp_paper_combo.findData("jahrbuch")
    assert idx_jb >= 0
    panel.exp_paper_combo.setCurrentIndex(idx_jb)
    assert len(emitted_exports) == 1
    assert emitted_exports[-1]["paper"] == "jahrbuch"

    reloaded = BookProject.load(proj.root)
    assert reloaded.theme == "historiker"
    assert reloaded.export_defaults["paper"] == "jahrbuch"


def test_export_dialog_prefills_global_vs_project_without_mutating_defaults(qapp, tmp_path: Path) -> None:
    settings = AppSettings(theme="buero")
    settings.export_defaults["paper"] = "a4"
    settings.export_defaults["columns"] = 2

    single_doc = DjotDocument(path=tmp_path / "brief.dj", metadata={"titel": "Notiz"}, body="# Notiz\n")
    single_doc.save()

    # 1. Einzeldatei -> globales Default A4 + 2 Spalten
    dlg_single = ExportDialog(settings=settings, current_text=single_doc.body, current_doc=single_doc, project=None)
    assert dlg_single.book_paper.currentData() == "a4"
    assert dlg_single.book_columns.value() == 2

    # 2. Projekt mit A5 + eigener Zielordner -> überschreibt A4, erbt Spalten=2
    proj = BookProject.create(tmp_path / "BuchA5", title="Buch A5")
    proj.export_defaults = {
        "paper": "a5",
        "notes_mode": "chapter",
        "include_toc": True,
        "toc_depth": 4,
        "output_dir": "ausgabe",
    }
    proj.save_config()

    dlg_proj = ExportDialog(settings=settings, current_text="# Kap 1\n", current_doc=None, project=proj)
    assert dlg_proj.book_paper.currentData() == "a5"
    assert dlg_proj.book_columns.value() == 2
    assert dlg_proj.book_notes_mode.currentData() == "chapter"
    assert dlg_proj.book_toc.isChecked() is True
    assert dlg_proj.book_toc_depth.currentData() == 4
    assert Path(dlg_proj.output_edit.text()).parent == (proj.root / "ausgabe")

    # 3. Spontane Änderung im Dialog darf gespeicherte Defaults niemals überschreiben
    idx_tb = dlg_proj.book_paper.findData("taschenbuch")
    assert idx_tb >= 0
    dlg_proj.book_paper.setCurrentIndex(idx_tb)
    assert settings.export_defaults["paper"] == "a4"
    assert proj.export_defaults["paper"] == "a5"


def test_main_window_project_theme_switch_and_restore(qapp, tmp_path: Path, monkeypatch) -> None:
    import ui.main_window as mw_mod

    settings_file = tmp_path / "settings.json"
    cfg = AppSettings(theme="buero")
    cfg.export_defaults["paper"] = "a4"
    cfg.save(settings_file)

    monkeypatch.setattr("core.settings.DEFAULT_SETTINGS_PATH", settings_file)
    monkeypatch.setattr(AppSettings, "load", classmethod(lambda cls, path=None: AppSettings(
        theme="buero",
        export_defaults={**DEFAULT_EXPORT_DEFAULTS, "paper": "a4"},
    )))
    monkeypatch.setattr(AppSettings, "save", lambda self, path=None: None)

    # Sicherstellen, dass das Theme "historiker" existiert (eingebaut oder in assets/themes)
    all_themes = load_all_themes()
    target_proj_theme = "historiker" if "historiker" in all_themes else "nacht"
    assert target_proj_theme != "buero"

    proj = BookProject.create(tmp_path / "HistorikerProjekt", title="Archivband")
    proj.theme = target_proj_theme
    proj.export_defaults = {"paper": "a5"}
    proj.save_config()

    ext_file = tmp_path / "einzeldatei.dj"
    DjotDocument(path=ext_file, metadata={"titel": "Einzeldatei"}, body="Hallo Welt.\n").save()

    win = mw_mod.MainWindow()
    try:
        assert win.theme.key == "buero"
        assert win.settings.theme == "buero"

        # Projekt öffnen -> Projekt-Theme aktiv, globales Theme bleibt unverändert
        win.open_project(proj.root)
        assert win.theme.key == target_proj_theme
        assert win.settings.theme == "buero"

        # Externe Einzeldatei öffnen -> globales Theme greift wieder
        win.load_document(ext_file)
        assert win.theme.key == "buero"

        # Kapitel im Projekt öffnen -> Projekt-Theme greift wieder
        chap = proj.manuscript_dir / proj.chapters[0]
        win.load_document(chap)
        assert win.theme.key == target_proj_theme

        # Projekt schließen -> sofort zurück zum globalen Theme "buero"
        win.close_project()
        assert win.theme.key == "buero"
        assert win.settings.theme == "buero"
    finally:
        win.close()
