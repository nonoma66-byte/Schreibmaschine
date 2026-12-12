# Tasks 005: Native Djot-Engine, Hybrid-UI, Typst-Brücke & Import-Pipeline

* **Spec:** `docs/specs/005-jotdown-integration-hybrid/spec.md`
* **Plan:** `docs/specs/005-jotdown-integration-hybrid/plan.md`

---

## Phase 1 — Fundament: `djot_core`, `DocumentAnalyzer` & Smart-Toggles

### Etappe 1.1 — Verfassung, `pyproject.toml` & Rust-Crate `djot_core/`
- [x] **T1.1.1** `.specify/memory/constitution.md` (Artikel 3) um `djot_core` (lokale MIT-Rust/PyO3-Extension mit Graceful Fallback) ergänzen.
- [x] **T1.1.2** `pyproject.toml` im Projektstamm anlegen (`PySide6`, `PyYAML`, `spylls`, lokales `[tool.uv.sources]` für `djot-core = { path = "djot_core" }`, Dev-Abhängigkeiten `pytest`, `ruff`).
- [x] **T1.1.3** Rust-Unterpaket `djot_core/` anlegen (`Cargo.toml` mit `jotdown` + `pyo3` `abi3-py310`, `pyproject.toml` mit `maturin`, `src/lib.rs`).
- [x] **T1.1.4** `DjotSpan` (`kind`, `start`, `end`, `content_start`, `content_end`, `attrs`) und `parse_spans(text: &str)` in `djot_core/src/lib.rs` implementieren inkl.:
  * Byte-zu-Offset-Mapping in `O(N)` (Umlaute `äöüß`, Typografie `„…“`, Emojis / Qt-UTF-16-Kompatibilität)
  * Sauberer YAML-Frontmatter-Abgrenzung am Dokumentanfang
  * Attribut-Extraktion (`class`, `id`, `format`, `lang`, `url`, `alt`, `label`, Key-Value-Paare)
- [x] **T1.1.5** Python-Wrapper `core/djot_engine.py` mit `try/except ImportError` (`djot_core = None`, `is_native_available()`, `parse_spans()`).
- [x] **Test 1.1:** `uv sync --reinstall-package djot-core` läuft sauber durch; `tests/test_djot_core.py` prüft Spans, Attribute, YAML-Frontmatter, Umlaute/Typografie/Emojis gegen Qt-`QTextCursor`-Positionen sowie den Fallback ohne `djot_core`.

### Etappe 1.2 — Früher Nuitka-Smoke-Check
- [x] **T1.2.1** `build.ps1` um `--include-package=djot_core` erweitern.
- [x] **Test 1.2:** Standalone-Build und isolierter Import-Check bestätigen, dass `djot_core` (`module.djot_core.obj` + `djot_core\djot_core.pyd`, ~432 KB) sauber in `build_nuitka\main.dist\` verpackt und ohne `.venv` fehlerfrei geladen wird.

### Etappe 1.3 — `DocumentAnalyzer` (`core/document_analyzer.py`)
- [x] **T1.3.1** `DocumentAnalyzer(QObject)` implementieren: Kopplung an `QTextEdit`, Single-Shot-Debounce (`120 ms`), `_dirty`-Flag, Signale `spans_updated(list)` & `context_changed(list)`.
- [x] **T1.3.2** Hilfsmethoden `reparse_now()`, `spans_at(pos)` (außen → innen), `find_enclosing(pos, kind, css_class=..., raw_format=...)` und `spans_in_range(start, end)` (`bisect`).
- [x] **T1.3.3** `DocumentAnalyzer` in `TypewriterEditor` (`ui/editor.py`) einhängen und über `AppContext` (`core/plugins.py`: Property `analyzer` + Event `"on_cursor_context_changed"`) für Plugins verfügbar machen (API v2.1 bleibt 100 % abwärtskompatibel).
- [x] **Test 1.3:** `tests/test_document_analyzer.py` testet Debounce, `_dirty`-Schutz, `spans_at`-Sortierung, `find_enclosing` (inkl. verschachtelter `::: div`-Blöcke und `=typst`-Raw-Blöcke).

### Etappe 1.4 — Live-Kontext & Smart-Toggles (ToolsPanel & Feinsatz)
- [x] **T1.4.1** Format-Buttons in `ui/tools_panel.py` (`Fett`, `Kursiv`, `Hoch`, `Tief`, `Code`, `H1–H3`, `Zitat`, `Div`) checkable machen, `update_active_context(spans)` mit `_updating_context`-Guard hinzufügen und Theme-Styling für `:checked` ergänzen.
- [x] **T1.4.2** Smart-Toggles in `ui/editor.py` (`smart_toggle_inline`, `smart_toggle_div`, `set_heading_level`, `toggle_blockquote`) implementieren — kein doppeltes Verschachteln mehr, sauberes Entfernen mit Fallback bei `djot_core is None`.
- [x] **T1.4.3** `ui/main_window.py` auf Smart-Toggles und `context_changed` verdrahten.
- [x] **T1.4.4** `plugins/feinsatz.py` optional an `ctx.analyzer` + `"on_cursor_context_changed"` anbinden (Live-Status & Smart-Toggle für `::: zentriert`, `::: rechts`, `::: links`, `.sperren` etc.).
- [x] **Test 1.4:** Automatisierte Qt-Tests für Hin- und Rück-Toggles (Fett, Kursiv, `::: zentriert`, H1–H3, Zitat) inkl. Undo/Redo + Fallback (`tests/test_smart_toggles.py`).

---

## Phase 2 — Optik (`DjotHighlighter` auf Spans) & Lua-Filter-Auslagerung

### Etappe 2.1 — `DjotHighlighter` auf `jotdown`-Spans & präzises Syntax-Concealing
- [x] **T2.1.1** `DjotHighlighter` (`ui/highlighter.py`) an `DocumentAnalyzer.spans_updated` koppeln (`spans_in_range` pro Block), mit nahtlosem Fallback auf bestehende Regex-Regeln bei `djot_core is None`.
- [x] **T2.1.2** Präzises Syntax-Concealing im `quiet_mode`: exakte Marker (`start..content_start`, `content_end..end`) in inaktiven Zeilen abdimmen; aktive Cursor-Zeile bzw. aktiver Block in voller Deckkraft.
- [x] **T2.1.3** Sicherstellen, dass Rechtschreibprüfung (`spylls`), Feinsatz-Klassen (`.sperren`, `.versalien`, `.kapitaelchen`, `.eng`), Fußnoten/Zitate und geschützte Leerzeichen vollständig erhalten bleiben.
- [x] **T2.1.4** Optional `core/djot_parser.py` (`extract_headings`, `extract_footnotes`) auf `djot_core` mit Regex-Fallback umstellen, damit Codeblöcke die Gliederung nicht mehr verfälschen.
- [x] **Test 2.1:** Highlighting- & Regressions-Tests (inkl. Performance-Check bei langem Manuskript > 55.000 Zeichen und aktivem `quiet_mode`, `tests/test_highlighter_and_parser.py`).

### Etappe 2.2 — Auslagerung der 5 Lua-Filter nach `assets/lua/`
- [x] **T2.2.1** Alle 5 Filter aus `core/exporter.py` in eigene Dateien auslagern:
  * `assets/lua/djot_citations.lua`
  * `assets/lua/djot_figures.lua`
  * `assets/lua/djot_endnotes_pos.lua`
  * `assets/lua/djot_icml_divs.lua`
  * `assets/lua/clean_import.lua`
- [x] **T2.2.2** `core/exporter.py` auf Nuitka-sicheres `LUA_DIR = _BASE_DIR / "assets" / "lua"` (`resolve_lua_filter`) umstellen (kein Schreiben mehr in Temp-Dateien); dynamische Werte per Pandoc-Metadaten (`doc.meta.lang`).
- [x] **Test 2.2:** `tests/test_lua_filters.py` + bestehende Import-/Export-Tests (`test_import_media.py`, `test_tables.py`) gegen die ausgelagerten `.lua`-Dateien und echtes Pandoc geprüft.

---

## Phase 3 — Kapseln (Folding), Spec-004-Hooks & Typst-Brücke

### Etappe 3.1 — Kapsel-Folding im `TypewriterEditor` (`ui/capsule_manager.py`)
- [x] **T3.1.1** `ui/capsule_manager.py` erstellen: Folding für mehrzeilige `raw_block` (`=typst` Tabellen) und `image`/Reihenbild-Blöcke via `QTextBlock.setVisible(False)` + Layout-Refresh (einstellbar / umschaltbar).
- [x] **T3.1.2** Theme-konformes Kapsel-Rendering auf der sichtbaren Kopfzeile (Tabellentitel/Dimensionen bzw. Bild-Alt-Text/Pfad) inkl. Aufklappen zum Rohtext-Bearbeiten.
- [x] **T3.1.3** Cursor-Navigation (Pfeiltasten überspringen ausgeblendete Zeilen) und **atomares Löschen** per Backspace/Entf in einem einzelnen Undo-Schritt (`beginEditBlock`/`endEditBlock`).
- [x] **Test 3.1:** `tests/test_capsules.py` prüft Ein-/Ausklappen, Navigation, atomares Löschen + `Strg+Z`-Wiederherstellung sowie Datei-Integrität (`.dj`-Text bleibt 100 % unverändert).

### Etappe 3.2 — Hover-Vorschau & Doppelklick / `Strg+Klick` (erfüllt zugleich Spec 004 AP 1)
- [x] **T3.2.1** `ui/editor.py` wertet `DocumentAnalyzer.spans_at(pos)` bei Maus-Hover (Debounce ~250 ms) und Doppelklick / `Strg+Klick` aus und ruft `PluginManager.hover_providers` & `PluginManager.element_handlers` auf.
- [x] **T3.2.2** Eingebaute Hover-Vorschauen (`ui/hover_preview.py`):
  * Typst-Tabellen-Kapsel → gecachtes SVG via `typst compile --format svg - -` + `QSvgRenderer` (asynchron, nicht-blockierend)
  * Bilder & Bildreihen → Thumbnail-Vorschau
  * Fußnoten (`[^id]`) & Zitate (`[@key]`) → Kurztext / BibTeX-Vorschau
- [x] **T3.2.3** Standard-Element-Handler anbinden: Tabelle → `TableEditorDialog` (Doppelklick & `Strg+Umschalt+T`), Bild/Bildreihe → `plugins/bilder.py`, Zitat → `plugins/bib_editor.py`, Fußnote → Sprung zur Definition.
- [x] **T3.2.4** `build.ps1` um `--include-module=PySide6.QtSvg` abgesichert.
- [x] **Test 3.2:** Hover-/Klick-Tests inkl. echtem Typst-SVG-Compile & `QSvgRenderer` (`tests/test_hover_and_handlers.py`).

### Etappe 3.3 — Typst-zu-HTML-Pre-Processor für Pandoc-Exporte (`core/typst_bridge.py`)
- [x] **T3.3.1** `core/typst_bridge.py` implementieren: findet `raw_block` (`format == "typst"`) über `djot_core.parse_spans()`, ersetzt rückwärts (`reverse=True`) via `typst compile --features html --format html - -` in ```` ```=html ````-Blöcke (inkl. `CREATE_NO_WINDOW`).
- [x] **T3.3.2** Defensiven Fallback auf `convert_typst_tables_for_fallback()` (`core/tables.py`) beibehalten, falls `typst` fehlt oder ein Block fehlschlägt.
- [x] **T3.3.3** In `core/exporter.py`, `assets/lua/djot_figures.lua` und `ui/export_dialog.py` für Nicht-PDF-Formate (`docx`, `odt`, `epub`, `html`, `icml`) eingebunden inkl. neuem `docx`-Exportziel.
- [x] **Test 3.3:** `tests/test_typst_bridge.py` prüft Rückwärts-Ersetzung, intakte Fußnoten/Zitate (`[@key]`), HTML-Wrapping, Fallback bei fehlendem/fehlerhaftem Typst sowie echten End-to-End-DOCX-/HTML-Export.

---

## Phase 4 — Einheitliche JSON-Import-Pipeline (`TaxoLang` & `Cooklang`)

### Etappe 4.1 — Binaries (`assets/bin/`) & Runner (`core/import_pipeline.py`)
- [x] **T4.1.1** `.specify/memory/constitution.md` (Artikel 3), `pyproject.toml` und `build.ps1` um `Jinja2` (`--include-package=jinja2`) erweitern.
- [x] **T4.1.2** `core/import_pipeline.py` anlegen: Nuitka-sicherer Binary-Resolver für `taxolang.exe` / `taxo.exe` und `cook2json.exe` (`assets/bin/` + `get_user_data_dir() / "bin"`), `subprocess.run(..., creationflags=CREATE_NO_WINDOW)` + JSON-Extraktion.
- [x] **T4.1.3** Cooklang-Aufbereitung: Portionsskalierung, Einheiten-Normalisierung und optionales Warenkunde-Alias-/Synonym-Matching gegen TaxoLang-JSON-Index.

### Etappe 4.2 — Jinja2-Templates (`assets/import_templates/`) & Import-Dialog
- [x] **T4.2.1** Basis-Templates anlegen: `assets/import_templates/taxolang/botanik.dj.j2`, `warenkunde.dj.j2` sowie `assets/import_templates/cooklang/kochbuch.dj.j2` + User-Override-Loader (`get_user_data_dir() / "import_templates"`).
- [x] **T4.2.2** Import-Dialog (`ui/fach_import_dialog.py`) mit Dateiauswahl (`.taxo`/`.cook`), Profil-/Template-Wahl, Cooklang-Optionen (Portionen, Warenkunde-Index), Live-Djot-Vorschau und Einfügen im Editor.
- [x] **T4.2.3** Menü- & Befehlspaletten-Eintrag in `ui/main_window.py` verdrahten.
- [x] **Test 4:** `tests/test_import_pipeline.py` (Mock-JSON-Ausgaben, Portionsskalierung, Synonym-Matching, Template-Rendering inkl. User-Override, Fehlerfall bei fehlendem Binary sowie echter End-to-End-Test gegen `taxo.exe`).

---

## Einordnung der übrigen Punkte aus Spec 004 (`004-oekosystem-baukasten`)
* **Spec 004 AP 1** (*`hover_providers` & `element_handlers`*): Wird direkt in **Etappe 3.2** auf Basis von `DocumentAnalyzer` mit erledigt (keine doppelte Regex-Arbeit).
* **Spec 004 AP 2** (*`ui/typst_params_widget.py`*) und **AP 3** (*zentrales `APP_NAME`*): Völlig unabhängig von Spec 005 — können jederzeit als kleine Zwischen-Etappe umgesetzt werden, sobald der Transfer nach `Kochmaschine` oder `TaxoLang` ansteht.
