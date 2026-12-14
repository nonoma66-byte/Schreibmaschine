# Tasks 011: Druckvorstufe & PDF/X-Export (Ghostscript-Plugin)

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **Zugehöriger Plan:** [`plan.md`](plan.md)

---

## Etappe 1 — Plugin-API-v2.1-Hook & Export-Dialog-Anbindung (Kern, entkoppelt)
- [x] `core/plugins.py`: `register_export_dialog_hook(hook_id, factory, formats=None)` auf `AppContext` & `PluginManager` ergänzen (inkl. sauberem Reset in `clear_loaded()`).
- [x] `ui/export_dialog.py`: Generische Plugin-Zeilen im *Schnellstart*-Tab einbinden (`_build_quick_tab`, formatabhängige Sichtbarkeit in `_on_format_changed`, Aufruf von `apply_to_options` vor und `post_export` nach `export_djot` mit defensiver Fehlerbehandlung).
- [x] `assets/templates/buch_druck.typ`, `buch_jahrbuch.typ`, `buch_artikel_a4.typ`: Optionale, 100 % rückwärtskompatible `sys.inputs`-Unterstützung für `bleed_mm` (`default: "0"`) und `cmyk_black` (`default: "false"`).
- [x] `.gitignore` & `build.ps1`: Schutzregeln gegen versehentliches Einchecken/Bündeln von `.icc`/`.icm`-Dateien ergänzen.

## Etappe 2 — Druckvorstufen-Engine, ICC-Verwaltung & Ghostscript-Runner
- [x] `plugins/druckvorstufe.py` (Kernlogik):
  - [x] Ghostscript-Erkennung (`find_ghostscript`, `get_ghostscript_version`) für `PATH`, Standard-Windows-Ordner und Benutzerpfad.
  - [x] ICC-Profil-Manager (`get_icc_dir`, `discover_icc_profiles`, ICC-Header-Prüfung auf `CMYK` + `desc`-Name, `import_icc_or_zip` mit Zip-Slip-Schutz, OutputConditionIdentifier-Zuordnung, GS-Fallback-Erkennung).
  - [x] Seitenboxen-Abfrage (`query_pdf_page_boxes`) und Geometrie-Berechnung (`compute_pdfx_boxes`) für beide Beschnitt-Modi (0–10 mm) + optionale Schnittmarken.
  - [x] PostScript-Generatoren (`build_pdfx_def_ps`, `build_boxes_and_marks_ps`) für alle 4 Modi (`pdfx3_2002`, `pdfx3_2003`, `pdfx1a_2001`, `pdfx4`) inkl. XMP-Metadaten, OutputIntent und 100 %-K-Schwarz-Schutz.
  - [x] `convert_pdf_to_pdfx(...)` mit ASCII-Arbeitsverzeichnis, `--permit-file-read`, sicherer Ziel-Kopie und `inspect_pdf_preflight(...)`.

## Etappe 3 — Benutzeroberfläche, Export-Haken & Zusatzprogramme
- [x] `plugins/druckvorstufe.py` (UI & Integration):
  - [x] Nicht-modaler Dialog `PrepressDialog` (4 übersichtliche Bereiche: Ein-/Ausgabe, Druck-Standard & CMYK-Profil mit Presets, Seitenrahmen & Beschnitt, Einrichtungs-Status inkl. ECI-/Ghostscript-Download-Links & Preflight-Kurzbericht).
  - [x] Asynchrone Konvertierung im Hintergrund-Thread (`QThread`) mit Fortschrittsanzeige, Abbrechen und vollständigem Ghostscript-Fehlerprotokoll bei Problemen.
  - [x] Export-Dialog-Hook-Zeile (*„Für Druckerei aufbereiten (PDF/X)“* + aktives Preset/Status + `Einstellungen…`-Button) sowie persistente Plugin-Konfiguration (`load_config`/`save_config`).
  - [x] Theme-Unterstützung (`apply_theme` inkl. `button_bg`/`input_bg`/`input_fg`) und sauberes Aufräumen über `ctx.on_unload`.
- [x] `Zusatzprogramme_installieren.cmd`: Optionalen Schritt `[4/4] Ghostscript` (per `winget`, Standard überspringbar) ergänzen.

## Etappe 4 — Automatisierte Tests & Verifikation
- [x] `tests/test_spec011_druckvorstufe.py`:
  - [x] Unit-Tests für ICC-Parser, Zip-Slip-Schutz, Box-Geometrie (0 mm & 3 mm, beide Modi), PS-Generierung aller 4 Standards und Export-Dialog-Hook (inkl. Degradierung & `on_unload`).
  - [x] Echte End-to-End-Integrationstests mit lokalem `typst` + `gswin64c`: DIN-A5-Export (inkl. `bleed_mm=3`, `cmyk_black=true`, Umlaut-Zielpfad) in alle 4 PDF/X-Modi mit Prüfung von PDF-Header, `GTS_PDFXVersion`, `OutputIntent`, `TrimBox` und `BleedBox`.
- [x] Bestehende Testsuite prüfen (`pytest`) — keine Regressionen im Export-Dialog oder in den Typst-Vorlagen.
