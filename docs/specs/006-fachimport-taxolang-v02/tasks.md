# Tasks 006: Ausbau Fach-Import für TaxoLang v0.2.0

* **Spec:** `docs/specs/006-fachimport-taxolang-v02/spec.md`
* **Plan:** `docs/specs/006-fachimport-taxolang-v02/plan.md`

---

## Etappe 1 — Fundament: Verfassung, v0.2.0-Binary & PyO3-Anbindung (`core/taxolang_engine.py`)
- [x] **T1.1** `.specify/memory/constitution.md` (Artikel 3) um das lokale MIT-Parser-Modul `taxolang` (Rust/PyO3, mit Graceful Fallback) ergänzen.
- [x] **T1.2** Release-Binary von TaxoLang v0.2.0 bauen (`cargo build --release` in `../TaxoLang`) und nach `assets/bin/taxolang.exe` übernehmen.
- [x] **T1.3** `pyproject.toml` um optionales Extra `taxolang` (`[tool.uv.sources]` → `../TaxoLang/bindings/python`) ergänzen, per `uv sync --extra taxolang` installieren und Import verifizieren.
- [x] **T1.4** `build.ps1` um automatische Prüfung & `--include-package=taxolang` (falls installiert) ergänzen.
- [x] **T1.5** `core/taxolang_engine.py` implementieren: einheitliche Schnittstelle (`get_backend_info`, `parse_file`, `parse_directory`, `build_tree`, `render_tree_mermaid`, `check_directory`, `builtin_profiles`, `resolve_profile_spec`) mit PyO3-Vorrang und vollständigem CLI-Fallback (inkl. `taxo check`-Parser und Fehlermeldung bei altem v0.1.0-Binary).
- [x] **Test 1:** Paritäts-Tests in `tests/test_import_pipeline.py` prüfen, dass PyO3-Modul und CLI-Fallback (`force_cli=True`) für Datei, Ordner, Liste/Inventar, Tree, Mermaid und Check deckungsgleiche Ergebnisse liefern.

## Etappe 2 — Pipeline-Fixes, Nebenformate, Sammlungen & Warenkunde-Ordner (`core/import_pipeline.py`)
- [x] **T2.1** Bestehende Aufbereitung in `prepare_taxolang_context()` korrigieren/erweitern:
  * `relation_type` bei `&`-Beziehungen auslesen,
  * `unit` bei `#`-Attributen anhängen & im Dict bereitstellen,
  * `rendered_blocks` (`paragraph` vs. `note`) ergänzen,
  * aufgelöste `media`-Liste inkl. geerbter Bildmetadaten & `credit_line` exponieren.
- [x] **T2.2** Nebenformate `.taxo.list` und `.taxo.inv` implementieren (`is_taxolang_list_data`, `prepare_taxolang_list_context` mit Checkboxen, IDs, Stückzahlen, Notizen, Summen).
- [x] **T2.3** Sammlungs-Aufbereitung implementieren (`prepare_taxolang_collection_context`): alphabetische & hierarchische Baum-Sortierung (duplikatfrei bei `parents:`, zyklensicher), verschachtelte Djot-Gliederungsliste (`render_tree_djot_list`) und Mermaid-Durchreichung.
- [x] **T2.4** `WarenkundeIndex` erweitern: `"documents"`-Schlüssel in `from_json_file()` erkennen sowie `from_taxolang_source()` für direkte TaxoLang-Ordner und JSON-Dateien ergänzen.
- [x] **T2.5** `suggest_taxolang_template()` für automatische Vorlagen-Vorauswahl implementieren und Djot-Tabellen-Filter (`djot_cell`) für sicheres Escaping in Tabellen bereitstellen.
- [x] **Test 2:** Unit- & End-to-End-Tests für `relation_type`, `unit`, `note`, `media`, `.taxo.list`, `.taxo.inv`, Ordner-Sortierung (inkl. `Garam_Masala.taxo`-Mehrfach-Eltern & künstlichem Zyklus) und `WarenkundeIndex` (JSON-`"documents"` + direkter Ordner).

## Etappe 3 — Jinja2-Vorlagen (`assets/import_templates/taxolang/`)
- [x] **T3.1** `botanik.dj.j2` und `warenkunde.dj.j2` aktualisieren: `note`-Blöcke als Djot-Zitat (`> …`) ausgeben und optionalen kompakten Abschnitt *Abbildungen & Bildnachweise* nur bei vorhandenen `media`-Einträgen rendern.
- [x] **T3.2** Neue Vorlage `liste.dj.j2` für `.taxo.list` anlegen (Aufgaben-Checkboxen, Stückzahlen, eingerückte Notizen, Abschnittsnotizen).
- [x] **T3.3** Neue Vorlage `inventar.dj.j2` für `.taxo.inv` anlegen (Djot-Tabelle pro Abschnitt mit ID, Menge, Eintrag, Status/Hinweise).
- [x] **T3.4** Neue Vorlage `sammlung.dj.j2` für Ordner-Imports anlegen (optionale Djot-Stammbaum-Liste oder Mermaid-Diagramm + gegliederte Einzeleinträge).
- [x] **Test 3:** Rendering- & `djot_core`-Span-Tests für alle 5 TaxoLang-Vorlagen (inkl. Verifizierung ohne Bilder = kein leerer Medien-Abschnitt, mit Bildern = sauberer Nachweis).

## Etappe 4 — UI-Ausbau (`ui/fach_import_dialog.py`) & Abschlussprüfung
- [x] **T4.1** `ui/fach_import_dialog.py` erweitern:
  * Backend-Statusanzeige (Natives Modul vs. CLI-Binary inkl. Version),
  * Datei- & Ordner-Auswahl für TaxoLang (`*.taxo`, `*.taxo.list`, `*.taxo.inv` sowie Ordner),
  * Profil-Dropdown (*Automatisch*, eingebaute Profile, *Eigene `.profile.toml`…*),
  * Sammlungs-Optionen (Sortierung, Stammbaum-Übersicht *Keine / Djot-Liste / Mermaid*, nicht-blockierender Sammlungs-Check mit Detail-Anzeige),
  * Warenkunde-Ordner-Button im Cooklang-Bereich,
  * Automatische Template-Vorauswahl ohne Überschreiben manueller Wahl.
- [x] **Test 4:** Headless-Qt-Tests (`QT_QPA_PLATFORM=offscreen`) in `tests/test_import_pipeline.py` für Einzeldatei, `.taxo.list`, `.taxo.inv`, Ordner-Import (alphabetisch/hierarchisch + Check-Hinweis) und Cooklang mit Warenkunde-Ordner.
- [x] **T4.2** Vollständige Testsuite (`uv run pytest`) ausführen und prüfen, dass keine Regressionen entstanden sind.
