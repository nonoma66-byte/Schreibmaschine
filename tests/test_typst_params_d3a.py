from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QLineEdit,
    QSpinBox,
)

import core.exporter as exporter_mod
from core.document import DjotDocument
from core.exporter import TEMPLATES_DIR, Exporter, ExportOptions
from core.settings import AppSettings
from core.typst_params import (
    group_typst_params,
    parse_typst_params,
    parse_typst_params_from_text,
)
from core.typst_runner import TypstResult
from ui.export_dialog import ExportDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_parse_all_five_types_and_fault_tolerance(caplog: pytest.LogCaptureFixture) -> None:
    src = """
    // @param title_override | str | Eigener Titel | default= | meta=titel,title | group=Kopf | hint=Hilfetext
    // @param start_page     | int(1..500) | Startseite | default=3 | group=Kopf
    // @param line_height    | float(0.8..2.5) | Zeilenabstand | default=1.25 | group=Typografie
    // @param justify        | bool | Blocksatz | default=true | group=Typografie
    // @param aspect_ratio   | choice(16:9,4:3,a4) | Seitenverhältnis | default=16:9 | group=Bühne
    // @param kaputt_kurz    | str
    // @param 123invalid     | str | Ungültiger Key
    // @param start_page     | int(1..10) | Duplikat wird übersprungen
    // @param bad_type       | matrix(2,2) | Unbekannter Typ
    // @param bad_range      | int(10..2) | Umgedrehter Bereich
    // @param empty_choice   | choice() | Leere Auswahl
    // @param ok_bad_opt     | str | Trotz kaputter Option ok | default=abc | foo=bar | kein_gleichheitszeichen
    """
    with caplog.at_level(logging.WARNING):
        params = parse_typst_params_from_text(src, source="test.typ")

    assert [p.key for p in params] == [
        "title_override",
        "start_page",
        "line_height",
        "justify",
        "aspect_ratio",
        "ok_bad_opt",
    ]
    assert params[0].resolve_initial_value({"titel": "Kapitel Eins"}) == "Kapitel Eins"
    assert params[0].resolve_initial_value({"title": "Fallback Title"}) == "Fallback Title"
    assert params[0].hint == "Hilfetext"

    assert params[1].default_as_int() == 3
    assert params[1].min_value == 1.0
    assert params[1].max_value == 500.0
    assert params[1].format_typst_input(999) == "500"

    assert params[2].default_as_float() == 1.25
    assert params[2].format_typst_input(1.5) == "1.5"

    assert params[3].default_as_bool() is True
    assert params[3].format_typst_input(False) == "false"

    assert params[4].choices == ("16:9", "4:3", "a4")
    assert params[4].default == "16:9"

    assert params[5].default == "abc"

    grouped = group_typst_params(params)
    assert [g for g, _ in grouped] == ["Kopf", "Typografie", "Bühne", "Allgemein"]
    assert any("übersprungen" in rec.message or "ignoriert" in rec.message for rec in caplog.records)


def test_parse_buch_artikel_a4_and_template_without_params(tmp_path: Path) -> None:
    artikel_tpl = TEMPLATES_DIR / "buch_artikel_a4.typ"
    params = parse_typst_params(artikel_tpl)
    types_present = {p.param_type for p in params}
    assert types_present == {"str", "int", "float", "bool", "choice"}

    by_key = {p.key: p for p in params}
    assert by_key["font_family"].choices == ("serif", "sans", "cmr")
    assert by_key["justify"].default_as_bool() is True
    assert by_key["header_text"].meta == "titel,title"
    assert by_key["start_page"].min_value == 1.0
    assert by_key["margin_top"].default_as_float() == 25.0

    # Vorlage ohne @param-Header liefert leere Liste
    druck_tpl = TEMPLATES_DIR / "buch_druck.typ"
    assert parse_typst_params(druck_tpl) == []
    assert parse_typst_params(tmp_path / "gibts_nicht.typ") == []


@pytest.mark.parametrize("fmt_key", ["pdf_book", "pdf_letter"])
def test_exporter_passes_typst_extra_inputs_and_respects_plugin_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fmt_key: str,
) -> None:
    captured_inputs: dict[str, str] = {}

    def fake_run_cmd(cmd, cwd=None):
        # Pandoc-Aufruf simulieren -> content.typ schreiben
        out_idx = cmd.index("-o") + 1
        Path(cmd[out_idx]).write_text("= Test\n\nHallo Welt.\n", encoding="utf-8")

    def fake_render_typst(template, output_pdf, inputs=None, **kwargs):
        captured_inputs.clear()
        captured_inputs.update(inputs or {})
        out = Path(output_pdf)
        out.write_bytes(b"%PDF-1.4\n%fake\n")
        return TypstResult(output_pdf=out)

    class FakePluginManager:
        def emit(self, event: str, *args, **kwargs):
            if event == "on_export_options":
                opt = args[0]
                # Plugin überschreibt gezielt einen dynamischen Parameter
                opt.typst_extra_inputs["plugin_flag"] = "aktiv"
                opt.typst_extra_inputs["font_family"] = "cmr"

        def run_export_preprocessors(self, text: str, options):
            return text

    monkeypatch.setattr(exporter_mod, "_run_cmd", fake_run_cmd)
    monkeypatch.setattr(exporter_mod, "render_typst", fake_render_typst)

    settings = AppSettings()
    exporter = Exporter(settings, plugin_manager=FakePluginManager())
    monkeypatch.setattr(exporter, "pandoc_exe", lambda: "pandoc")
    monkeypatch.setattr(exporter, "typst_exe", lambda: "typst")

    out_pdf = tmp_path / f"out_{fmt_key}.pdf"
    options = ExportOptions(
        format_key=fmt_key,
        output_path=out_pdf,
        typst_extra_inputs={
            "font_family": "sans",
            "header_text": "Mein Kopf",
            "justify": "false",
        },
    )
    res = exporter.export_djot("# Hallo\n", options)
    assert res == out_pdf
    assert captured_inputs["header_text"] == "Mein Kopf"
    assert captured_inputs["justify"] == "false"
    # Plugin-Hook (on_export_options) behält Vorrang
    assert captured_inputs["font_family"] == "cmr"
    assert captured_inputs["plugin_flag"] == "aktiv"


def test_export_dialog_dynamic_params_ui_for_artikel_and_plain_templates(qapp, tmp_path: Path) -> None:
    settings = AppSettings()
    doc = DjotDocument(
        path=tmp_path / "aufsatz.dj",
        metadata={"titel": "Quellenkritik 1848"},
        body="# Quellenkritik 1848\n\nEin kurzer Absatz.\n",
    )
    doc.save()

    dlg = ExportDialog(settings=settings, current_text=doc.body, current_doc=doc, project=None)

    # Standard-Vorlage buch_druck.typ hat keine @param-Header -> Box unsichtbar
    idx_druck = dlg.book_template.findText("buch_druck.typ")
    assert idx_druck >= 0
    dlg.book_template.setCurrentIndex(idx_druck)
    assert dlg.book_tpl_params_group.isHidden() is True
    assert dlg._collect_dynamic_typst_inputs("pdf_book") == {}

    # Wechsel zu buch_artikel_a4.typ -> Box sichtbar, alle 5 Widget-Typen vorhanden, meta=titel vorbelegt
    idx_art = dlg.book_template.findText("buch_artikel_a4.typ")
    assert idx_art >= 0
    dlg.book_template.setCurrentIndex(idx_art)
    assert dlg.book_tpl_params_group.isHidden() is False

    widgets = dlg._dynamic_param_widgets["pdf_book"]
    assert isinstance(widgets["header_text"][1], QLineEdit)
    assert isinstance(widgets["start_page"][1], QSpinBox)
    assert isinstance(widgets["margin_top"][1], QDoubleSpinBox)
    assert isinstance(widgets["justify"][1], QCheckBox)
    assert isinstance(widgets["font_family"][1], QComboBox)

    # meta=titel wurde automatisch aus Dokument-Metadaten vorbelegt
    assert widgets["header_text"][1].text() == "Quellenkritik 1848"

    # Werte ändern und Auslesen prüfen
    widgets["header_mode"][1].setCurrentIndex(widgets["header_mode"][1].findData("custom"))
    widgets["header_text"][1].setText("Sonderdruck 2026")
    widgets["justify"][1].setChecked(False)
    widgets["font_family"][1].setCurrentIndex(widgets["font_family"][1].findData("sans"))
    widgets["start_page"][1].setValue(7)
    widgets["margin_top"][1].setValue(22.5)

    collected = dlg._collect_dynamic_typst_inputs("pdf_book")
    assert collected["header_mode"] == "custom"
    assert collected["header_text"] == "Sonderdruck 2026"
    assert collected["justify"] == "false"
    assert collected["font_family"] == "sans"
    assert collected["start_page"] == "7"
    assert collected["margin_top"] == "22.5"

    # Zurück zu buch_druck.typ -> keine leere Sektion, keine Fehler
    dlg.book_template.setCurrentIndex(idx_druck)
    assert dlg.book_tpl_params_group.isHidden() is True
    assert dlg._collect_dynamic_typst_inputs("pdf_book") == {}
    dlg.close()
    qapp.processEvents()


def test_real_typst_compile_buch_artikel_a4_with_dynamic_params(tmp_path: Path) -> None:
    """Echter Ende-zu-Ende-Export mit buch_artikel_a4.typ (wird übersprungen, falls Pandoc/Typst fehlen)."""
    settings = AppSettings.load(tmp_path / "settings.json")
    tools = settings.available_tools()
    if not (tools.get("pandoc") and tools.get("typst")):
        pytest.skip("Pandoc oder Typst nicht im System verfügbar.")

    out_pdf = tmp_path / "artikel_test.pdf"
    options = ExportOptions(
        format_key="pdf_book",
        output_path=out_pdf,
        title="Artikel-Test",
        author="Sven",
        paper="a4",
        template_path=TEMPLATES_DIR / "buch_artikel_a4.typ",
        typst_extra_inputs={
            "font_family": "sans",
            "par_style": "indent",
            "justify": "false",
            "header_mode": "custom",
            "header_text": "Eigene Kopfzeile",
            "header_rule": "true",
            "start_page": "5",
            "margin_top": "22.5",
            "margin_bottom": "22.5",
        },
    )
    exporter = Exporter(settings)
    result = exporter.export_djot("# Erster Abschnitt\n\nEin Beispielabsatz.\n\n# Zweiter Abschnitt\n\nMehr Text.\n", options)
    assert result.is_file()
    assert result.stat().st_size > 1000
