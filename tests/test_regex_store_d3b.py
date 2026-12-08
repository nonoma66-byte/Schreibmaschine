from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPlainTextEdit

import core.settings as settings_mod
from core.plugins import AppContext
from core.regex_store import (
    REGEX_STORE_FILENAME,
    RegexPatternStore,
    default_regex_store_path,
    translate_dollar_replacement,
)
from ui.search_dialog import SearchReplaceDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_regex_store_history_limit_dedup_and_clear(tmp_path: Path) -> None:
    store_file = tmp_path / "regex_patterns.json"
    store = RegexPatternStore(store_file, max_history=20)

    for i in range(25):
        store.add_history(f"muster_{i}", f"ersatz_{i}", regex=(i % 2 == 0), case_sensitive=False)

    assert len(store.list_history()) == 20
    assert store.list_history()[0].find == "muster_24"
    assert store.list_history()[-1].find == "muster_5"

    # Dublette wandert wieder an Platz 1 ohne Verdopplung
    store.add_history("muster_10", "ersatz_10", regex=True, case_sensitive=False)
    assert len(store.list_history()) == 20
    assert store.list_history()[0].find == "muster_10"

    # Nach Neustart erhalten
    reloaded = RegexPatternStore(store_file)
    assert len(reloaded.list_history()) == 20
    assert reloaded.list_history()[0].find == "muster_10"

    reloaded.clear_history()
    assert RegexPatternStore(store_file).list_history() == []


def test_regex_store_favorites_crud_and_corrupt_file_recovery(tmp_path: Path) -> None:
    store_file = tmp_path / "regex_patterns.json"
    store_file.write_text("{kaputtes json", encoding="utf-8")

    # Beschädigte JSON-Datei stürzt nicht ab
    store = RegexPatternStore(store_file)
    assert store.list_favorites() == []
    assert store.list_history() == []

    # Anlegen
    fav = store.upsert_favorite(
        name="ISO-Datum",
        description="Wandelt TT.MM.JJJJ in JJJJ-MM-TT um",
        find=r"(\d{2})\.(\d{2})\.(\d{4})",
        replace="$3-$2-$1",
        regex=True,
        case_sensitive=False,
    )
    assert fav.name == "ISO-Datum"
    assert translate_dollar_replacement("$3-$2-$1 ($$)") == r"\g<3>-\g<2>-\g<1> ($)"

    # Aktualisieren (case-insensitive Name)
    store.upsert_favorite(
        name="iso-datum",
        description="Aktualisierte Beschreibung",
        find=r"(\d{2})\.(\d{2})\.(\d{4})",
        replace="$3-$2-$1",
        regex=True,
        case_sensitive=True,
    )
    reloaded = RegexPatternStore(store_file)
    assert len(reloaded.list_favorites()) == 1
    got = reloaded.get_favorite("ISO-DATUM")
    assert got is not None
    assert got.description == "Aktualisierte Beschreibung"
    assert got.case_sensitive is True

    # Löschen
    assert reloaded.delete_favorite("ISO-Datum") is True
    assert reloaded.delete_favorite("gibt_es_nicht") is False
    assert RegexPatternStore(store_file).list_favorites() == []


def test_regex_store_respects_portable_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_app_dir = tmp_path / "PortableApp"
    fake_app_dir.mkdir()
    fake_appdata = tmp_path / "AppData"

    monkeypatch.setattr(settings_mod, "get_app_base_dir", lambda: fake_app_dir)
    monkeypatch.setenv("APPDATA", str(fake_appdata))

    # Ohne portable.flag -> %APPDATA%\SchreibmaschinePY\regex_patterns.json
    normal_path = default_regex_store_path()
    assert normal_path == fake_appdata / "SchreibmaschinePY" / REGEX_STORE_FILENAME

    # Mit portable.flag -> Programmordner\regex_patterns.json
    (fake_app_dir / "portable.flag").write_text("", encoding="utf-8")
    portable_path = default_regex_store_path()
    assert portable_path == fake_app_dir / REGEX_STORE_FILENAME


def test_app_context_exposes_shared_regex_store(tmp_path: Path) -> None:
    store = RegexPatternStore(tmp_path / "regex_patterns.json")
    store.upsert_favorite("Doppelte Leerzeichen", r"(?<=\S) {2,}(?=\S)", " ", regex=True)

    fake_window = SimpleNamespace(regex_store=store)
    fake_manager = SimpleNamespace(window=fake_window)
    ctx = AppContext(fake_manager, "mikrotypografie", category="Lektorat")

    assert ctx.regex_store is store
    favs = ctx.regex_store.list_favorites()
    assert len(favs) == 1
    assert favs[0].name == "Doppelte Leerzeichen"


def test_search_dialog_favorite_restart_and_dollar_group_replace(qapp, tmp_path: Path) -> None:
    store_file = tmp_path / "regex_patterns.json"

    # 1. Sitzung: Favorit mit $1/$2/$3-Gruppen speichern
    store1 = RegexPatternStore(store_file)
    store1.upsert_favorite(
        name="Datum ISO",
        description="TT.MM.JJJJ nach JJJJ-MM-TT",
        find=r"(\d{2})\.(\d{2})\.(\d{4})",
        replace="$3-$2-$1",
        regex=True,
        case_sensitive=False,
    )

    # 2. Sitzung (Neustart-Simulation): frischer Store + neuer Suchdialog
    store2 = RegexPatternStore(store_file)
    editor = QPlainTextEdit()
    editor.setPlainText("Termin am 08.12.2026 und Nachtrag am 01.05.2025.")

    dlg = SearchReplaceDialog(
        editor=editor,
        get_project_fn=lambda: None,
        save_current_fn=lambda: None,
        regex_store=store2,
    )
    try:
        assert dlg.apply_favorite_by_name("Datum ISO") is True
        assert dlg.local_find.text() == r"(\d{2})\.(\d{2})\.(\d{4})"
        assert dlg.local_replace.text() == "$3-$2-$1"
        assert dlg.local_regex.isChecked() is True
        assert "TT.MM.JJJJ nach JJJJ-MM-TT" in dlg.fav_desc_lbl.text()

        # Auf Testtext anwenden
        dlg.replace_all_local()
        assert editor.toPlainText() == "Termin am 2026-12-08 und Nachtrag am 2025-05-01."

        # Suche wurde automatisch im Verlauf gespeichert
        hist = RegexPatternStore(store_file).list_history()
        assert len(hist) == 1
        assert hist[0].find == r"(\d{2})\.(\d{2})\.(\d{4})"
        assert hist[0].replace == "$3-$2-$1"
        assert hist[0].regex is True

        # Favorit löschen über UI-Handler
        dlg._delete_selected_favorite()
        assert RegexPatternStore(store_file).list_favorites() == []
    finally:
        dlg.close()
        editor.close()
        qapp.processEvents()
