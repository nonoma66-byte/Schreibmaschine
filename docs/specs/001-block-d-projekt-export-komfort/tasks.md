# Tasks 001: Block D (D1–D3) — Umsetzungs-Checkliste

Jede Etappe ist in sich abgeschlossen, direkt über `uv run python main.py` testbar und lässt sich einzeln committen.

---

## Etappe 1 — D1: `.djpr`-Projektmanifest & `.zip`-Projekttransport
- [x] **T1.1** `core/project.py`: `BookProject.load()` für `.djpr`-Dateien erweitern und `write_djpr_manifest()` beim Erstellen neuer Projekte ergänzen.
- [x] **T1.2** `core/project.py`: `export_project_zip()` (Ausschluss von `.snapshots/`, Cache, Temp-Dateien) und `import_project_zip()` inkl. Zip-Slip-Prüfung implementieren.
- [x] **T1.3** `main.py`: Kommandozeilen-/Doppelklick-Handling um `.djpr` erweitern.
- [x] **T1.4** `ui/main_window.py`: `.djpr` im Öffnen-Dialog unterstützen + Menüaktionen *Projekt als ZIP exportieren…* und *Projekt aus ZIP importieren…* anbinden.
- [x] **T1.5** *(Optional)* `installer.iss`: `.djpr`-Dateiverknüpfung analog zu `.dj` ergänzen.
- [x] **Test 1:** Neues Projekt anlegen → `.djpr` prüfen → per CLI starten → als `.zip` exportieren → prüfen, dass `.snapshots/` fehlt → in leeren Ordner importieren und öffnen (`tests/test_project_d1.py` + UI-Smoke-Test).

---

## Etappe 2 — D2 & B5: Zweistufige Export- & Theme-Vorgaben
- [x] **T2.1** `core/settings.py`: `export_defaults`-Block in `AppSettings` mit sicheren Fallbacks ergänzen.
- [x] **T2.2** `core/project.py`: `theme` und `export_defaults` in `BookProject` (`projekt.yaml`) sowie `resolve_export_defaults(settings, project)` ergänzen.
- [x] **T2.3** `ui/settings_dialog.py`: Abschnitt *Export-Standardwerte* (für Einzeldateien & Fallback) einbauen (`_loading`-Flag beachten).
- [x] **T2.4** `ui/project_settings_panel.py` & `ui/main_window.py`: Projekt-Theme und Projekt-Export-Defaults im Projekt-Einstellungen-Tab einbauen; automatisches Umschalten zwischen Projekt-Theme und globalem Theme beim Öffnen/Schließen verdrahten.
- [x] **T2.5** `ui/export_dialog.py`: `_prefill_defaults()` auf `resolve_export_defaults(...)` umstellen (spontane Änderungen im Dialog überschreiben gespeicherte Defaults nicht).
- [x] **Test 2:** Globales Theme `buero` + Default `A4` setzen; im Projekt Theme `historiker` + `A5` setzen → Projekt öffnen/schließen und Export-Dialog jeweils für Projekt und Einzeldatei prüfen (`tests/test_defaults_d2.py`).

---

## Etappe 3 — D3a: Typst-Rückkanal (`@param`-Header)
- [x] **T3.1** `core/typst_params.py` neu anlegen: Parser für `// @param ...` (`str`, `int`, `float`, `bool`, `choice`, `default`, `meta`, `group`, `hint`) inkl. Fehlertoleranz & kurzem Selbsttest (`__main__`).
- [x] **T3.2** `core/exporter.py`: Sicherstellen, dass `opt.typst_extra_inputs` in `_export_typst_pdf()` sowohl im Buch- als auch im Brief-Zweig an `--input` übergeben wird.
- [x] **T3.3** `assets/templates/buch_artikel_a4.typ`: `@param`-Header für die vorhandenen Artikel-Stellschrauben ergänzen.
- [x] **T3.4** `ui/export_dialog.py`: Dynamischen Abschnitt „Vorlagen-Optionen“ einbauen, der beim Vorlagenwechsel automatisch Widgets erzeugt, aus Dokument-/Projekt-Metadaten vorbelegt und die Werte an `typst_extra_inputs` übergibt.
- [x] **Test 3:** Export mit `buch_artikel_a4.typ` (geänderte Kopfzeile, Blocksatz aus, Schriftfamilie `sans`) sowie mit einer Vorlage *ohne* `@param`-Header (keine leere Sektion, kein Fehler) (`tests/test_typst_params_d3a.py`).

---

## Etappe 4 — D3b: Gemeinsamer Regex-Verlauf & Favoriten-Speicher
- [x] **T4.1** `core/regex_store.py` neu anlegen: JSON-Persistenz in `get_user_data_dir() / "regex_patterns.json"` (History max. 20 + benannte Favoriten CRUD).
- [x] **T4.2** `core/plugins.py`: `regex_store`-Zugriff an `AppContext` verfügbar machen (für `mikrotypografie.py` / künftige Lektorats-Plugins).
- [x] **T4.3** `ui/search_dialog.py`: Verlauf-Auswahl und Favoriten-Leiste (Speichern, Laden, Löschen inkl. Name & Beschreibung) einbauen.
- [x] **Test 4:** Favorit mit `$1`-Ersetzung anlegen → App neu starten → Favorit im Suchdialog laden und auf Testtext anwenden (inkl. `portable.flag`-Prüfung) (`tests/test_regex_store_d3b.py`).

---

## Abschluss-Check (Release v4.5.0)
- [x] `02_CHANGELOG.md` und `snap_config.ini` aktualisieren.
- [ ] Kurzer Nuitka-Testlauf (`.\build.ps1`) + Prüfung, dass alle Pfade im Portable- und `%APPDATA%`-Modus sauber funktionieren.
- [ ] GitHub-Issue #8 mit Link auf `docs/specs/001-block-d-projekt-export-komfort/` aktualisieren / schließen.
