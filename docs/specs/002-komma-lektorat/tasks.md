# Tasks 002: Komma- & Satzanfang-Hinweise (Stufe 1 — 80/20 ohne KI)

## Etappe 1 — Stufe 1: Eigenständiges Lektorats-Plugin (`plugins/komma_lektorat.py`)
- [x] **T1.1** Längentreue Djot-Maskierung + Analyse-Engine (`analyze_text`) für Konjunktionen, Infinitivgruppen (`um/ohne/statt … zu`) und Satzanfang-Großschreibung inkl. Abkürzungs- und Bindungs-Schutz.
- [x] **T1.2** Nicht-modaler `KommaLektoratDialog` (Regel-Checkboxen, `⚠`-Trefferliste mit Kontext & Begründung, Sprung an Fundstelle, Einzel-Übernahme, Ignorieren, Editor-Highlights, `ctx.on_unload`-Hygiene).
- [x] **T1.3** Plugin-Registrierung (`PLUGIN_META`, `category="Lektorat"`, `ctx.add_command(...)`, `ctx.load_config()`/`save_config()`).
- [x] **Test 1:** Unit-Tests für positive Treffer, Falschmeldungs-Schutz (`z. B.`, `12. Mai`, `nur weil`, `um 18 Uhr`), Djot-Maskierung und Qt-Dialog-Übernahme (`tests/test_komma_lektorat.py`).

## Parkplatz — Stufe 2 (später)
- [ ] Optionales Ollama-Sidecar (`localhost:11434`) mit striktem Python-Diff-Filter (Issue #7 bleibt dafür offen).
