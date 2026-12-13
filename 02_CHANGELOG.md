# Changelog

## v5.0.1.0 (2026-12-13)
- **Fach-Import für TaxoLang v0.2.0 (Spec 006):** Neues Hybrid-Backend (`core/taxolang_engine.py`) mit bevorzugtem nativem **Rust/PyO3-Modul `taxolang`** (`uv sync --extra taxolang`, automatisch im Nuitka-Build gebündelt) und vollständigem Graceful Fallback auf das aktualisierte CLI-Binary `taxolang.exe` (v0.2.0).
- **Sammlungs-Import, Stammbaum & Qualitätsprüfung:** Der Fach-Import-Dialog (`ui/fach_import_dialog.py`) unterstützt nun neben Einzeldateien komplette **TaxoLang-Sammlungsordner** (alphabetische oder zyklensichere, duplikatfreie hierarchische Sortierung über `parent:`/`parents:`, optionale verschachtelte Djot-Gliederungsliste oder ```` ```mermaid ````-Übersicht über `sammlung.dj.j2` sowie nicht-blockierende Sammlungsprüfung `taxo check` mit Detail-Ansicht).
- **Nebenformate `.taxo.list` & `.taxo.inv` + Profil-Komfort:** Automatische Erkennung und Aufbereitung von Listen- und Inventardateien (Checkboxen `[x]`/`[ ]`, Inventar-IDs, Stückzahlen, eingerückte Notizen) über die neuen Vorlagen `liste.dj.j2` und `inventar.dj.j2`, eingebettete Standardprofile direkt im Profil-Dropdown und automatische Vorlagen-Empfehlung.
- **Verlustfreie Aufbereitung & Warenkunde-Ordner:** Korrektur der Aufbereitung von `&`-Beziehungstypen (`relation_type`), `#`-Einheiten (`unit`), strukturierten `> `-Notizblöcken sowie aufgelösten Medien (optionaler kompakter Abschnitt *Abbildungen & Bildnachweise* in `botanik.dj.j2`/`warenkunde.dj.j2`); `WarenkundeIndex` versteht nun auch TaxoLang-Sammlungs-JSONs (`"documents"`) und akzeptiert im Cooklang-Import direkt einen **TaxoLang-Warenkunde-Ordner** ohne manuellen JSON-Zwischenschritt.
- **Plugin-API v2.1 Erweiterung (Kapseln & `div:<klasse>`):** Plugins können eigene faltbare Block-Kapseln über `register_capsule_provider` registrieren sowie gezielt `div:<klasse>`-Element-Handler und Hover-Provider einklinken (`core/plugins.py`, `ui/capsule_manager.py`, `ui/editor.py`, `ui/hover_preview.py`).

## v5.0.0.0 (2026-12-12)
- **Native Djot-Parser-Engine (`djot_core`, Rust/PyO3 + `jotdown`):** Lokale, MIT-lizenzierte Rust-Erweiterung (`djot_core/`, eingebunden über `pyproject.toml`/`uv` und Nuitka) mit O(N)-Unicode- & Qt-UTF-16-Offsets, YAML-Frontmatter-Erkennung und 100 % sicherem Graceful Fallback (`core/djot_engine.py`).
- **Hybrid-WYSIWYG & Live-Kontext (`core/document_analyzer.py`, `ui/editor.py`, `ui/tools_panel.py`, `plugins/feinsatz.py`):** Entprellter `DocumentAnalyzer` (120 ms, `contentsChange`-Schutz), live mitlaufende Format-Buttons, benutzerfreundliche, fehlerverzeihende Smart-Toggles (Entpacken statt Doppelverschachtelung, exklusiver Ausrichtungswechsel `links`/`zentriert`/`rechts`, Erhalt markierten Textes bei Strukturblöcken) sowie AST-gestütztes Syntax-Highlighting mit präzisem Syntax-Concealing & Block-Diff-Rehighlighting (`ui/highlighter.py`, `core/djot_parser.py`).
- **Block-Kapseln & Interaktives Papier (`ui/capsule_manager.py`, `ui/hover_preview.py`):** Theme-konformes Folding für mehrzeilige `=typst`-Blöcke, `::: bildreihe` und Einzelbilder (Aufklappen via `[▸ Quelltext]` / `Strg+Umschalt+K`, überspringende Pfeiltasten-Navigation, atomares Löschen in einem Undo-Schritt), asynchrone gecachte Typst-SVG-Hover-Vorschauen (`QSvgRenderer`), Bild-Thumbnails, Fußnoten-/BibTeX-Tooltips sowie scharfgeschaltete Plugin-API-v2.1-Hooks (`hover_providers` & `element_handlers` für Tabellen, Bilder, BibTeX).
- **Typst-HTML-Brücke, DOCX-Export & ausgelagerte Lua-Filter (`core/typst_bridge.py`, `assets/lua/`):** Alle 5 Pandoc-Lua-Filter sauber nach `assets/lua/` ausgelagert; neuer `typst compile --features html --format html`-Pre-Processor übersetzt `=typst`-Blöcke rückwärts für weiterbearbeitbare Word- (`.docx`), ODT-, ePub-, HTML- und ICML-Exporte (mit Offline-Fallback über `core/tables.py`); neues Exportziel **DOCX (Microsoft Word)**.
- **Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`, `ui/fach_import_dialog.py`, `tools/cook2json/`):** Fachdaten-Import für **TaxoLang (`.taxo`)** und **Cooklang (`.cook`)** über externe MIT-Binaries (`taxolang.exe`/`taxo.exe`, neues Rust-CLI `cook2json.exe`), Cooklang-Portionsskalierung, Einheiten-Normalisierung, Warenkunde-Synonym-/Alias-Abgleich und Jinja2-Templates in `assets/import_templates/` (mit Benutzer-Overrides in AppData und `| djot`-Escaping).
- **Ökosystem-Baukasten (Spec 004 komplett):** Zentrales `APP_NAME` (inkl. Portable-Support für `themes/`), eigenständiges wiederverwendbares `ui/typst_params_widget.py` sowie Theme-Anpassung für `plugins/bib_editor.py` und `ui/fach_import_dialog.py`.

## v4.5.2.0 (2026-12-11)
- **Shortcut-Overlay-Plugin (`shortcut_drawer.py`):** Durchsuchbare Tastenkürzel-Übersicht (`Shift+F1`) mit Live-Filter, Direkt-Ausführung per Klick und halbtransparentem Anpinnen links bis an den Blattrand (ohne das rechte Seitenpanel zu verschieben).
- **Echte SVG-Typenhebel (`typenhebel_stahl.svg`, `typenhebel_messing.svg`):** Federleichte (< 6 KB), detailreiche Vektor-Typenhebel aus gebürstetem Stahl (klassische & dunkle Themes) und genietetem Messing (`steampunk`) inkl. `SmoothPixmapTransform`, zentriertem Zeichen auf dem Typenkopf und `typebar_image="none"`-Option.
- **Echtes Typenrad (`daisy_wheel.py` v2.0):** Freigestellte, transparente Typenrad-Grafiken (`daisywheel_dark.png` für helle, `daisywheel_light.png` für dunkle Themes) mit weicher 60-FPS-Rotation, Hammer-Impuls und Vektor-Fallback.
- **Neue Theme-Splashscreens & Override-Fix (`ui/splash.py`, `core/themes.py`):** Neue kompakte 2×-HiDPI-Startbilder für *Büro* (`splash_buero.jpg`), *80er Büro* (`splash_buero80.jpg`) und *Sci-Fi* (`splash_scifi.jpg`), zentrierter Zuschnitt, Startbild-Erkennung für Plugin-Themes vor Plugin-Load sowie Vererbung neuer Builtin-Assets (`typebar_image`, `splash_image`) in älteren Benutzer-Theme-JSONs.

## v4.5.1.0 (2026-12-11)
- **Tabelleneditor & Styling (`core/tables.py`, `ui/table_dialog.py`, `table_style.typ`):** Multicolumn-/Rowspan-Tabellen (`=typst`-Roundtrip), Mehrzeilenköpfe, HTML-Zwischenablage- & `.docx`/`.odt`-Import, Zeilen/Spalten an Cursorposition einfügen, aufklappbare Pro-Tabelle-Stiloptionen (Rahmenart, Strichstärke, Zebra, Dichte, Farben, Breite), Booktabs-Fix unter `rowspan`-Kopfzellen sowie automatischer Export-Fallback für HTML, ePub, ODT, LaTeX, ICML und Markdown.
- **Bilder & Offline-Textumfluss (`bilder.py` v2.0, `image_style.typ`):** Vereinheitlichter 3-Reiter-Dialog (Einzelbild, Bildreihe 2–6, Textumfluss) mit Schnellzugriff im Schreiben-Panel, einheitlichem Bildrahmen über alle Vorlagen (Briefkopf-Logos rahmenlos, `.ohne-rahmen`/`rahmen=false`) und 100 % offline-sicherem reinem Typst-Umfluss ohne `@preview/wrap-it`.
- **Import-Medien & Typst-Fehler-Sprung:** `.docx`/`.odt`-Import extrahiert eingebettete Bilder automatisch kollisionsfrei nach `bilder/`; externe lokale Bildpfade werden beim Typst-Export automatisch in den Root lokalisiert; bei Typst-Fehlern bietet der Export-Dialog einen direkten Sprung an die Manuskriptzeile bzw. das betroffene Projektkapitel.
- **Jahrbuch, Lektorat & Feinsatz:** Neues 80/20-Lektorat-Plugin `komma_lektorat.py` (Komma- & Satzanfang-Hinweise), Jahrbuch-Blöcke `::: impressum` / `::: nach_autoren` & Mehrfach-`autor_sort`, kapitelweise eindeutige Fußnoten beim Projekt-Export sowie vollständiges `assets/templates/feinsatz.typ` (`leerzeile`, `halbe_leerzeile`, `vers`, `seitenumbruch`).
- **Dokumentations-Werkzeug (`tools/generate_docs.py`):** Deterministischer AST- & Typst-Generator für nach Bereichen getrennte Referenzen (`docs/referenz/`) inkl. optionaler README-Synchronisation (`--sync-readme`, `--check`).

## v4.5.0.0 (2026-12-08)
- **D1 — `.djpr`-Projektmanifest & `.zip`-Projekttransport:** Projekte lassen sich direkt per `.djpr`-Datei (inkl. Doppelklick/CLI & Installer-Verknüpfung) öffnen und portabel als `.zip` exportieren/importieren (ohne `.snapshots/` und Cache, mit Zip-Slip- und Konfliktschutz).
- **D2 & B5 — Zweistufige Export- & Theme-Vorgaben:** Globale Export-Standardwerte in `settings.json` (neuer Tab *Export-Standardwerte*), projektspezifische Überschreibungen und Projekt-Theme in `projekt.yaml` inkl. automatischem Theme-Wechsel beim Öffnen/Schließen von Projekten.
- **D3a — Typst-`@param`-Rückkanal:** Entkoppelter Parser `core/typst_params.py` (`str`, `int`, `float`, `bool`, `choice`, `meta`, `group`, `hint`), dynamischer Abschnitt *Vorlagen-Optionen* im Export-Dialog (Buch- & Brief-Vorlagen) und annotierte Referenzvorlage `assets/templates/buch_artikel_a4.typ`.
- **D3b — Gemeinsamer Regex-Verlauf & Favoriten-Speicher:** Persistentes `core/regex_store.py` (`regex_patterns.json`, Portable-sicher, Verlauf max. 20 + benannte Favoriten mit `$1`-Gruppen), Plugin-Zugriff über `ctx.regex_store` und neue Favoriten-/Verlaufs-Leiste im Suchdialog.
- **Kern & Robustheit:** Nuitka-sichere Pfade (`i18n`, Wörterbücher, rotierendes `error.log`), gemeinsamer `core/typst_runner.py`, Services & Event-Emit in der Plugin-API v2.1 sowie automatisierte Testsuite (`tests/`).

## v4.3.0.1 (2026-12-01 17:12)
- Minipatch

## v4.3.0.0 (2026-11-29 19:43)
- Version Upgrade/README überarbeitet

## v4.2.4.3 (2026-11-29 18:15)
- Plugin API 2.1 implementiert

## v4.2.4.2 (2026-11-29 16:59)
- Readme auf aktuelle Version gesetzt

## v4.2.4.1 (2026-11-29 16:44)
- Initiales Git

## v4.2.4 (2026-11-26 16:11)
- Plugins neu: daisy_Wheel-Plugin und Chassis-Picker-Plugin, Splash-Screen angepasst

## v4.1.3 (2026-11-26 13:57)
- Themes fertig implementiert, Settigs-Bug für Export behoben

## v4.1.1 (2026-11-26 12:08)
- Anpassungen für Nuitka (Icon-Implemetation)

## v4.1.0 (2026-11-25 14:56)
- Plugins erstellt, UI für Themes vorbereitet, Splashscreen mit Statusleiste eingefügt

## v4.0.0 (2026-11-25 11:18)
- Plugin API integriert

