# Tasks 012: Zentraler Ressourcen-Downloader (mit SHA-256-Prüfung)

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **Zugehöriger Plan:** [`plan.md`](plan.md)

---

## Etappe 1 — Gepinnter Ressourcen-Katalog, `core/downloader.py`, `settings.py`, `exporter.py`, `spellchecker.py`
- [x] Aktuelle offizielle Commit-SHAs & exakte SHA-256-Prüfsummen für `LibreOffice/dictionaries` (`de_DE`, `en_GB`, `fr_FR`) und `citation-style-language/styles` (`deutsche-sprache`, `rgk-dai`, `apa`, `chicago`) ermitteln (ECI-ZIP-Hashes liegen bereits verifiziert vor).
- [x] `core/downloader.py` implementieren:
  - [x] `ResourceSpec` & Standard-Katalog (`RESOURCE_CATALOG`, `DEFAULT_RESOURCE_URLS`, `DEFAULT_RESOURCE_SHA256`).
  - [x] `verify_sha256`, Inhaltsvalidatoren (`dic`/`aff`, `openthesaurus.txt`, `.csl` XML, `.icc` CMYK), Zip-Slip-sicheres Entpacken und atomares Schreiben.
  - [x] `download_resource(...)` (Stream mit Fortschritts- & Abbruch-Callback, hartem SHA-256-Abbruch bei Mismatch, optionaler Benutzer-URL/Hash-Auflösung) sowie `download_custom_csl(...)`.
- [x] `core/settings.py`: `resource_urls` und `resource_sha256` persistent in `AppSettings` aufnehmen.
- [x] `core/exporter.py`: `get_user_data_dir() / "csl"` in `list_available_csl_files` & `resolve_csl_path` ergänzen.
- [x] `core/spellchecker.py`: `reload_dictionaries()` ergänzen.

## Etappe 2 — Zentraler Ressourcen-Dialog & UI-Integrationen
- [x] `ui/resource_downloader_dialog.py`: Theme-konformer 4-Reiter-Dialog (`DownloadWorker` QThread, Live-Status, SHA-256-Anzeige, editierbare URL & optionaler SHA-256, „Standard wiederherstellen“, „Ordner öffnen“, eigene `.csl`-URL-Zeile).
- [x] `ui/main_window.py`: **Extras → Zusatz-Ressourcen herunterladen…** & `Strg+P` + sofortiges SpellChecker-Reload.
- [x] `ui/settings_dialog.py`: Button **„Wörterbücher herunterladen…“** im Wörterbuch-Tab + Dropdown-Refresh.
- [x] `ui/export_dialog.py`: Button **„+ Stil laden…“** neben dem CSL-Dropdown + sofortige Vorauswahl.
- [x] `plugins/openthesaurus.py`: Direkt-Download-Button im Dialog/Hinweis bei fehlender `openthesaurus.txt` + automatisches Nachladen.
- [x] `plugins/druckvorstufe.py`: `ECI_DOWNLOAD_URL` korrigieren + Button **„ECI-Profile direkt laden…“** + ICC-Dropdown-Refresh.

## Etappe 3 — Automatisierte Tests (offline via lokalem HTTP-Testserver)
- [x] `tests/test_spec012_downloader.py`:
  - [x] SHA-256-Match (Erfolg) & SHA-256-Mismatch (harter Abbruch, keine Zieldatei geschrieben).
  - [x] Inhaltsvalidierung (HTML-Fehlerseite statt `.csl`/`.dic` abgelehnt; gültiges XML/ICC/ZIP akzeptiert).
  - [x] Zip-Slip-Schutz bei manipuliertem ZIP (`../../evil.icc` / `../../evil.txt`).
  - [x] `AppSettings`-Roundtrip für `resource_urls` & `resource_sha256`.
  - [x] `core/exporter.py`: Benutzer-`csl/` wird in `list_available_csl_files` & `resolve_csl_path` vor `assets/csl/` gefunden.
  - [x] `SpellChecker.reload_dictionaries()` erkennt frisch ins Benutzer-`dicts/` gelegte Wörterbücher sofort.
  - [x] Headless-Qt-UI-Test für `ResourceDownloaderDialog`, `SettingsDialog` und `ExportDialog`.
- [x] Bestehende Export-, Settings- und Druckvorstufen-Tests prüfen (keine Regressionen).
