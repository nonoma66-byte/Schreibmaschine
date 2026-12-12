# Plan 005: Technische Architektur — Native Djot-Engine, Hybrid-UI, Typst-Brücke & Import-Pipeline

* **Spec:** `docs/specs/005-jotdown-integration-hybrid/spec.md`
* **Verwandte Spec:** `docs/specs/004-oekosystem-baukasten/spec.md` (AP 1 `hover_providers` & `element_handlers` wird direkt auf `DocumentAnalyzer` aufgebaut — keine doppelte Regex-Erkennung)
* **Ausgangsbasis:** SchreibmaschinePY v4.5.2.0 (`Python 3.14`, `uv 0.13`, `rustc 1.100`, `typst 0.15.1`, `PySide6`)

---

## 0. Verfassungs- & Bestands-Check (`.specify/memory/constitution.md`)

| Artikel | Bewertung & Maßnahme |
| :--- | :--- |
| **Art. 1 (Plaintext-First)** | 100 % erfüllt: `.dj`-Dateien bleiben unverändert reines Djot. Kapseln, Dimming und Hover-Vorschauen sind reine View-Layer. Externe Formate (`.taxo`, `.cook`) werden über Templates in sauberes Djot importiert. |
| **Art. 2 (100 % Offline)** | 100 % erfüllt: `djot_core`, Typst-Rendering, `taxolang.exe` und `cook2json.exe` arbeiten vollständig lokal ohne Netzwerk. |
| **Art. 3 (Schlanker Nuitka-Kern)** | **Anpassung in `constitution.md` erforderlich:** `djot_core` (lokale MIT-Rust/PyO3-Extension mit Graceful Fallback) ab Phase 1 und `Jinja2` (leichtgewichtiges pure-Python-Paket, MIT) ab Phase 4 ausdrücklich in Artikel 3 aufnehmen. Keine schweren ML-/KI-Pakete. |
| **Art. 4 (Pfade & Nuitka)** | `assets/` wird in `build.ps1` bereits komplett via `--include-data-dir=assets=assets` eingebunden (`assets/lua`, `assets/bin`, `assets/import_templates` sind damit abgedeckt). Alle Asset-Zugriffe laufen Nuitka-sicher über zentrale Pfad-Helfer. Nutzer-Template-Overrides liegen zwingend in `get_user_data_dir() / "import_templates"` (inkl. `portable.flag`-Support). |
| **Art. 5 (Schichttrennung)** | `core/` und `ui/` importieren niemals aus `plugins/`. Der `DocumentAnalyzer` lebt in `core/` (bzw. wird über `AppContext` exponiert), sodass sowohl Kern-Buttons (`ToolsPanel`) als auch Plugins (`plugins/feinsatz.py`, `plugins/bilder.py`, `plugins/bib_editor.py`) dieselben Spans, Hover- und Klick-Hooks nutzen können. |
| **Art. 6 (Plugin-Hygiene)** | Alle Export-Preprocessoren behalten klare `priority`-Werte; `AppContext` API v2.1 bleibt vollständig rückwärtskompatibel (Geschwisterprojekte Kochmaschine & TaxoLang). |
| **Art. 7 (Typst-Robustheit)** | Typst-HTML-Export (`--features html --format html`) und SVG-Vorschau fangen fehlendes `typst` und Compile-Fehler defensiv ab (Fallback auf `core/tables.py` bzw. Platzhalter). |

### Wichtige Bestands-Erkenntnis: `TypewriterEditor` bleibt `QTextEdit`
`ui/editor.py` (`TypewriterEditor`) erbt aktuell von **`QTextEdit`** (nicht `QPlainTextEdit`), weil variable Schriftgrößen (Überschriften H1–H6, hochgestellte Fußnoten, ruhige Marker in `ui/highlighter.py`), 80-Zeichen-Papier-Ränder, Normseiten-Trenner und Typenhebel-Overlay darauf aufbauen.
* **`DocumentAnalyzer`** koppelt sich generisch an `QTextEdit` (`document()`, `toPlainText()`, `textChanged`, `cursorPositionChanged`).
* **Kapsel-Folding (Phase 3)** arbeitet direkt auf `QTextBlock.setVisible(False)` im `QTextDocument` inkl. sauberer Layout-Invalidierung (`markContentsDirty` / `documentLayout().requestUpdate()`) — kein riskanter Komplett-Umbau von `TypewriterEditor` auf `QPlainTextEdit`.

---

## 1. Gesamtbild & Zusammenspiel der Schichten

```text
  .dj Text (QTextDocument)
         │
         ▼
  ┌──────────────────────────────┐
  │ djot_core (Rust / PyO3)      │  ← jotdown Parser + Byte→Char-Offset-Map
  │ Fallback: djot_core = None   │
  └──────────────┬───────────────┘
                 │ list[DjotSpan]
                 ▼
  ┌──────────────────────────────┐
  │ core/document_analyzer.py    │  ← Debounce (120 ms), _dirty-Flag,
  │ (DocumentAnalyzer, QObject)  │    spans_at(pos), find_enclosing(...)
  └──────┬──────────┬─────────┬──┘
         │          │         │
         ▼          ▼         ▼
   Highlighter   ToolsPanel   Kapseln + Spec 004 AP 1
   & Concealing  & Plugins    (Folding, SVG/Thumb-Hover,
   (Phase 2)     Smart-Toggle  element_handlers / Doppelklick)
                 (Phase 1)     (Phase 3)
```

---

## 2. Phase 1 — Fundament (`djot_core`, `DocumentAnalyzer`, Smart-Toggles)

### 2.1 Projekt-Umstellung auf `pyproject.toml` & Rust-Crate `djot_core/`
* **Neue Dateien:**
  * `pyproject.toml` im Projektstamm (löst `requirements.txt` als führende `uv`-Quelle ab; `requirements.txt` bleibt vorerst als Hinweis/Spiegel konsistent):
    * Abhängigkeiten: `PySide6>=6.8.0`, `PyYAML>=6.0.2`, `spylls>=0.1.7`, `djot-core`
    * `[tool.uv.sources]`: `djot-core = { path = "djot_core" }`
    * Optionale Dev-Gruppe (`pytest`, `ruff`, `nuitka`)
  * `djot_core/Cargo.toml`:
    * `crate-type = ["cdylib"]`
    * Abhängigkeiten: `jotdown` (aktuelles stabiles Release), `pyo3` mit Feature `extension-module` und `abi3-py310` (kompatibel mit Python 3.14 und künftigen 3.x-Versionen)
  * `djot_core/pyproject.toml`: `build-backend = "maturin"`
  * `djot_core/src/lib.rs`:
    * PyO3-Klasse `DjotSpan` (`#[pyclass(frozen, get_all)]`):
      * `kind: String` (`strong`, `emphasis`, `superscript`, `subscript`, `verbatim`, `heading_1`..`heading_6`, `blockquote`, `div`, `code_block`, `raw_block`, `image`, `link`, `footnote_ref`, `footnote_def`, `table`, `span`, `insert`, `delete`, `mark`, `thematic_break`, `list_item`, `definition_list`, …)
      * `start: usize`, `end: usize` — **exakte Unicode-Zeichen-Indizes** (via einmalig pro `parse_spans`-Aufruf berechneter Byte-to-Char-Lookup-Tabelle, `O(N)` — keine O(N²)-Scans bei großen Manuskripten)
      * `content_start: usize`, `content_end: usize` — **optionale innere Inhaltsgrenzen** (für präzises Syntax-Concealing in Phase 2 und sauberes Entpacken bei Smart-Toggles, ohne erneutes Regex-Raten)
      * `attrs: HashMap<String, String>` — u. a. `class` (leerzeichengetrennt), `id`, `format` (bei `raw_block`/`raw_inline`), `lang` (bei `code_block`), `url`, `alt`, `label` (bei Fußnoten) sowie beliebige `{key=val}`-Attribute
    * Funktion `parse_spans(text: &str) -> Vec<DjotSpan>`:
      * Nutzt `jotdown::Parser::new(text).into_offset_iter()`
      * Behandelt YAML-Frontmatter am Dokumentanfang sauber (optional überspringen bzw. als eigener `frontmatter`-Span mit korrekten Gesamt-Offsets, damit `jotdown` den `---`-Kopf nicht als `thematic_break`/Absatz fehlinterpretiert!)
      * **Wichtig für UTF-16 / Qt-Positionen:** Qt-`QTextCursor`-Positionen zählen BMP-Zeichen als 1 und Nicht-BMP-Zeichen (z. B. Emojis `U+10000+`) als 2 UTF-16-Code-Units! Die Byte-to-Offset-Tabelle in Rust sollte daher direkt **UTF-16-Code-Unit-Offsets** (oder optional `offset_mode="utf16"` / Standard UTF-16 für Qt + Helper) berücksichtigen, damit auch Dokumente mit Emojis/Sonderzeichen niemals verrutschen. *(Im Plan als expliziter Testfall mit Umlauten, `„…“` UND Emoji abgesichert!)*
* **Python-Wrapper & Graceful Fallback (`core/djot_engine.py`):**
  * Zentrale Import-Brücke (`try: import djot_core except ImportError: djot_core = None`)
  * Einheitliche Python-Typdefinition (`DjotSpanProtocol` / `is_native_available() -> bool`)
  * `parse_spans(text: str) -> list` gibt bei fehlendem `djot_core` deterministisch `[]` zurück (Editor arbeitet im klassischen Modus weiter).

### 2.2 Früher Nuitka-Smoke-Check
* `build.ps1` um `--include-module=djot_core` erweitern (sobald `djot_core` gebaut ist).
* Früher Testlauf (`.\build.ps1 -SkipInstaller -SkipZip`), um sicherzustellen, dass Nuitka das PyO3-`.pyd`-Modul sauber in `build_nuitka\main.dist\` verpackt und beim Start importieren kann.

### 2.3 `DocumentAnalyzer` (`core/document_analyzer.py`)
* `QObject`, gekoppelt an `QTextEdit` (per `attach(editor)` oder Konstruktor):
  * Debounce-Timer (`QTimer`, `SingleShot`, `120 ms`) auf `editor.textChanged`
  * `_dirty: bool` — verhindert veraltete `context_changed`-Emissionen zwischen Tipp-Ereignis und Reparse
  * Signale:
    * `spans_updated = Signal(list)`
    * `context_changed = Signal(list)`
  * Öffentliche API:
    * `reparse_now() -> list` (synchroner Sofort-Parse, z. B. direkt vor einem Smart-Toggle)
    * `spans_at(pos: int) -> list` (alle Spans mit `start <= pos <= end`, sortiert **außen → innen**, also aufsteigend nach `start`, absteigend nach Länge)
    * `find_enclosing(pos: int, kind: str, *, css_class: str | None = None, raw_format: str | None = None)` (innerster passender Span)
    * `spans_in_range(start: int, end: int) -> list` (effizient via `bisect` für den Highlighter & Kapseln)
* **Plugin-API v2.1 Erweiterung (rückwärtskompatibel):**
  * `AppContext` in `core/plugins.py` erhält eine optionale Property `analyzer` (liefert `DocumentAnalyzer | None`) sowie das Event `"on_cursor_context_changed"` (Payload: `spans: list`). Bestehende Plugins bleiben unberührt.

### 2.4 Live-Kontext & Smart-Toggles (ToolsPanel, Editor & Feinsatz-Plugin)
* **`ui/tools_panel.py`:**
  * Format-Buttons (`btn_bold`, `btn_italic`, `btn_sup`, `btn_sub`, `btn_inline_code`, `btn_h1..h3`, `btn_quote`, `btn_div`) erhalten `setCheckable(True)` und eine klare Methode `update_active_context(spans: list)` (mit `_updating_context`-Guard gegen Signal-Schleifen nach Artikel 5!).
  * Theme-Styling für `QPushButton:checked` (ruhiger, deutlicher Aktiv-Rahmen/Akzent).
* **`ui/editor.py`:**
  * `smart_toggle_inline(kind, prefix, suffix)`: Prüft via `analyzer.reparse_now()` + `find_enclosing(pos, kind)`, ob der Cursor/die Auswahl bereits im jeweiligen Inline-Span liegt → entfernt sauber Start-/End-Marker statt `**Text**` zu verschachteln; sonst klassisches Umschließen.
  * `smart_toggle_div(class_name)`: Prüft via `find_enclosing(pos, "div", css_class=class_name)`, ob bereits ein passender `::: klasse`-Container existiert → entfernt umschließende `:::`-Zeilen sauber (inkl. leerer Randzeilen), statt doppelt zu verschachteln.
  * `set_heading_level(level)` und `toggle_blockquote()` nutzen ebenfalls den exakten Span-Kontext (mit Fallback auf Bestandslogik, wenn `djot_core is None`).
* **`plugins/feinsatz.py`:**
  * Bindet seine Ausrichtungs-Buttons (`zentriert`, `rechts`, `links`, `vers`, `kein-einzug`) und Inline-Klassen (`.sperren`, `.versalien`, `.kapitaelchen`, `.eng`) optional an `ctx.analyzer` + `"on_cursor_context_changed"` an → Smart-Toggle + Live-Status auch für `::: zentriert` / `::: rechts`.

---

## 3. Phase 2 — Optik (`DjotHighlighter` auf Spans) & Lua-Filter-Auslagerung

### 3.1 `ui/highlighter.py` auf `DocumentAnalyzer`-Spans umstellen
* **Hybrid-Strategie mit Fallback:**
  * Ist `djot_core` verfügbar, bezieht `DjotHighlighter` die vorberechneten Spans aus dem `DocumentAnalyzer` (`spans_in_range(block_start, block_end)`).
  * Fehlt `djot_core`, bleibt die bestehende Regex-Pipeline als 100%-Fallback aktiv.
* **Präzises Syntax-Concealing (`quiet_mode`):**
  * Auf inaktiven Zeilen werden exakte Marker-Bereiche (`start..content_start` und `content_end..end`, z. B. `*`, `_`, `:::`, `{.klasse}`, ` ```=typst`) abgedimmt/verkleinert; auf der aktiven Cursor-Zeile (bzw. dem aktiven Block) erscheinen sie in voller Deckkraft.
  * Bestehende Spezial-Features bleiben vollständig erhalten: Rechtschreibprüfung (`spylls`) unter Überspringung von `verbatim`/`code_block`/`raw_block`/`footnote_ref`, Feinsatz-Klassen (`.sperren`, `.versalien`, `.kapitaelchen`, `.eng`), geschützte Leerzeichen, hochgestellte Fußnoten & Zitate.
* **Nebennutzen für `core/djot_parser.py`:**
  * `extract_headings`, `extract_footnotes` etc. können optional `djot_core` nutzen (mit Regex-Fallback), sodass auch Überschriften innerhalb von Codeblöcken nicht mehr fälschlich in der Gliederung auftauchen.

### 3.2 Auslagerung der 5 Lua-Filter nach `assets/lua/`
* Auslagerung aus `core/exporter.py` in eigenständige Dateien:
  1. `assets/lua/djot_citations.lua`
  2. `assets/lua/djot_figures.lua`
  3. `assets/lua/djot_endnotes_pos.lua`
  4. `assets/lua/djot_icml_divs.lua`
  5. `assets/lua/clean_import.lua`
* **Asset-Auflösung:** Zentrale Konstante `LUA_DIR = BASE_DIR / "assets" / "lua"` in `core/exporter.py` (Nuitka-kompatibel wie `TEMPLATES_DIR`). Kein Schreiben in Temp-Dateien mehr.
* **Parameterübergabe:** Falls dynamische Parameter nötig sind, Übergabe sauber per Pandoc-Metadaten (`-M sm_key=value`) und Auslesen in Lua via `meta.sm_key`.
* **Verifikation:** Bestehende Export-/Import-Tests (`tests/test_import_media.py`, `tests/test_tables.py` + neue Filter-Unit-Tests) gegen echte `.lua`-Dateien prüfen.

---

## 4. Phase 3 — Kapseln (Folding), Spec-004-Hooks & Typst-Brücke

### 4.1 Block-Folding & Kapsel-UI im `TypewriterEditor` (`QTextEdit`)
* **Kapsel-fähige Spans** (konfigurierbar, abschaltbar):
  * Mehrzeilige `raw_block` (`format == "typst"`, insbesondere Tabellen)
  * `image` / Reihenbilder (`div` mit Bildreihe)
* **Mechanik im `QTextEdit`:**
  * Ein neuer Manager `ui/capsule_manager.py` (entkoppelt von `editor.py`, damit `editor.py` nicht weiter aufbläht) verwaltet eingeklappte Spans:
    * Erste Zeile des Blocks bleibt sichtbar und wird im `paintEvent` als ruhige, Theme-konforme Kapsel gezeichnet (z. B. `[⊞ Tabelle: „Titel“ (4×6)]` oder `[🖼 Bild: „Alt-Text“ — bild.jpg]`).
    * Folgezeilen werden via `block.setVisible(False)` ausgeblendet; danach `doc.markContentsDirty(...)` / Layout-Refresh.
    * Cursor betritt eine Kapsel beim Navigieren (Pfeiltasten) sauber: Überspringen unsichtbarer Folgezeilen.
    * **Atomares Löschen:** Backspace/Entf an/auf einer eingeklappten Kapsel löscht den gesamten Span in einem einzigen `beginEditBlock()` / `endEditBlock()`-Undo-Schritt (sofort mit `Strg+Z` rückgängig machbar!).
    * Aufklappen zum Rohtext-Bearbeiten bleibt jederzeit per Klick/Shortcut möglich (z. B. Toggle-Icon oder `Strg+Umschalt+K`), sodass kein Power-User ausgesperrt wird.

### 4.2 Verzahnung mit Spec 004 AP 1 (`hover_providers` & `element_handlers`)
* Statt doppelter Regex-Erkennung nutzt `ui/editor.py` direkt `DocumentAnalyzer.spans_at(pos)` für:
  * **Hover (mit kurzem Debounce ~250 ms):**
    * Ruft alle registrierten `PluginManager.hover_providers` für den erkannten `element_type` auf (`"raw_block"`, `"table"`, `"image"`, `"footnote"`, `"citation"`, erweiterbar für `"ingredient"`, `"taxon"`).
    * **Eingebaute Standard-Vorschauen:**
      * Typst-Tabellen-Kapsel: Asynchrones Rendern via `typst compile --format svg - -` (gecacht per SHA-256-Hash im Speicher/Cache-Ordner, gerendert über `QSvgRenderer` in kleinem Preview-Popup).
      * Bilder: Thumbnail-Popup (lokaler relativer Pfad).
      * Fußnote (`[^id]`): Fußnotentext.
      * Zitat (`[@key]`): BibTeX-Kurzinfo.
  * **Interaktion (Doppelklick auf Kapsel / `Strg+Klick` / bestehende Shortcuts wie `Strg+Umschalt+T`):**
    * Ruft registrierte `PluginManager.element_handlers` auf (`plugins/bilder.py`, `TableEditorDialog`, `plugins/bib_editor.py`).
* **Nuitka-Check für SVG:** `build.ps1` um `PySide6.QtSvg` / Qt-SVG-Plugin (`--include-qt-plugins=sensible,multimedia,iconengines` bzw. expliziten SVG-Smoke-Test) prüfen.

### 4.3 Typst-zu-HTML-Pre-Processor für Pandoc-Exporte (`core/typst_bridge.py`)
* Neue schlanke Komponente `core/typst_bridge.py`:
  * Nutzt `djot_core.parse_spans()` (Fallback: bestehende Regex-Suche aus `core/tables.py`), um alle `raw_block`-Spans mit `format == "typst"` zu finden.
  * Ersetzt von **hinten nach vorne** (`sorted(..., key=lambda s: s.start, reverse=True)`), damit Offsets stabil bleiben.
  * Wandelt jeden Typst-Block per `typst compile --features html --format html - -` (inkl. `CREATE_NO_WINDOW` unter Windows, ggf. Einbindung von `table_style.typ` / Projekt-Root als `--root`) in HTML um, extrahiert den `<body>`-Inhalt und verpackt ihn als ```` ```=html ````-Block im Djot-Text.
  * **Defensiver Fallback:** Wenn `typst` fehlt oder ein einzelner Block fehlschlägt, greift automatisch der bestehende `convert_typst_tables_for_fallback()` aus `core/tables.py` (kein Abbruch des Exports!).
  * **DOCX-Export:** In `core/exporter.py` prüfen/ergänzen, ob `docx` neben `odt`, `epub`, `html`, `icml` vollständig angebunden ist.

---

## 5. Phase 4 — Einheitliche JSON-Import-Pipeline (`TaxoLang` & `Cooklang`)

### 5.1 Externe Binaries (`assets/bin/`) & Runner (`core/import_pipeline.py`)
* Verzeichnis `assets/bin/` für optionale, MIT-lizenzierte CLI-Binaries:
  * `taxolang.exe` (aus Geschwisterprojekt `../TaxoLang`, Ausgabe strukturiertes JSON auf `stdout`)
  * `cook2json.exe` (schlanker Rust-Wrapper um `cooklang-rs` + `serde_json`)
* Plattform- und Nuitka-sicherer Binary-Resolver (sucht in `assets/bin/`, im Benutzerverzeichnis `get_user_data_dir() / "bin"` und optional im `PATH`).
* Unter Windows stets `subprocess.run(..., creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True, text=True, encoding="utf-8", timeout=...)`.
* **Graceful Degradation:** Fehlt ein Binary, zeigt der Import-Dialog einen klaren Hinweis statt eines Absturzes.

### 5.2 Aufbereitung & Warenkunde-Verknüpfung (Python)
* **Cooklang-Aufbereitung:**
  * Portionsskalierung (z. B. `4 → 6 Portionen`, saubere Bruch-/Dezimalrundung)
  * Einheiten-Normalisierung (z. B. `EL`, `TL`, `g`, `ml`)
  * Optionaler Abgleich jeder Zutat gegen einen aus TaxoLang erzeugten Warenkunde-JSON-Index (case-insensitives & normalisiertes Alias-/Synonym-Matching, z. B. *Sahne / Schlagsahne / Obers / Schlagobers*) → Treffer hängen Zusatzfelder (`warenkunde`: Beschreibung, Kategorie, Hinweise) an die Zutat an.
* **TaxoLang-Aufbereitung:**
  * Übergabe der `.taxo`-Datei inkl. gewähltem TOML-Profil an `taxolang.exe`.

### 5.3 Jinja2-Template-Engine & Import-Dialog
* **Templates:** `assets/import_templates/taxolang/` (z. B. `botanik.dj.j2`, `warenkunde.dj.j2`) und `assets/import_templates/cooklang/` (z. B. `kochbuch.dj.j2`).
* **User-Overrides:** `ChoiceLoader` sucht zuerst in `get_user_data_dir() / "import_templates"`, danach in `assets/import_templates/`.
* **UI (`ui/fach_import_dialog.py` oder Erweiterung von `ui/import_dialog.py`):**
  * Format- und Dateiauswahl (`.taxo`, `.cook`), Profil-/Template-Auswahl, Cooklang-Optionen (Portionen, Einheiten, Warenkunde-Index), Live-Djot-Vorschau, Einfügen an Cursor-Position oder als neues Dokument.
* **Nuitka-Check:** `--include-package=jinja2` in `build.ps1` ergänzen.

---

## 6. Betroffene Dateien (Überblick)

| Phase | Neue Dateien | Geänderte Dateien |
| :--- | :--- | :--- |
| **Phase 1** | `pyproject.toml`, `djot_core/` (`Cargo.toml`, `pyproject.toml`, `src/lib.rs`), `core/djot_engine.py`, `core/document_analyzer.py`, `tests/test_djot_core.py`, `tests/test_document_analyzer.py` | `.specify/memory/constitution.md`, `build.ps1`, `core/plugins.py`, `ui/editor.py`, `ui/tools_panel.py`, `ui/main_window.py`, `plugins/feinsatz.py` |
| **Phase 2** | `assets/lua/djot_citations.lua`, `djot_figures.lua`, `djot_endnotes_pos.lua`, `djot_icml_divs.lua`, `clean_import.lua`, `tests/test_lua_filters.py` | `ui/highlighter.py`, `core/exporter.py`, optional `core/djot_parser.py` |
| **Phase 3** | `ui/capsule_manager.py`, `core/typst_bridge.py`, `tests/test_capsules.py`, `tests/test_typst_bridge.py` | `ui/editor.py`, `ui/main_window.py`, `core/exporter.py`, `plugins/bilder.py`, `plugins/bib_editor.py`, `build.ps1` |
| **Phase 4** | `core/import_pipeline.py`, `ui/fach_import_dialog.py`, `assets/import_templates/...`, `tests/test_import_pipeline.py` | `pyproject.toml`, `build.ps1`, `ui/main_window.py`, `.specify/memory/constitution.md` |

---

## 7. Risiken & Gegenmaßnahmen

1. **PyO3 / UTF-16-Offsets in Qt:** Umlaute (`äöüß`), typografische Zeichen (`„…“`, `—`) und Emojis (`😀`) haben unterschiedliche Byte-, Char- und UTF-16-Längen.
   * *Maßnahme:* Dedizierte Offset-Testmatrix in `tests/test_djot_core.py` (ASCII, Umlaute, `„…“`, Emojis, CRLF vs. LF) und strikte Ausrichtung an Qt-`QTextCursor`-Positionen.
2. **YAML-Frontmatter vs. `jotdown`:** `jotdown` kennt kein YAML-Frontmatter und würde `---` als Trennlinie/Überschrift parsen.
   * *Maßnahme:* Frontmatter-Block am Textanfang vor dem `jotdown`-Lauf sauber abgrenzen und mit Offset-Verschiebung als eigenen `frontmatter`-Span zurückgeben.
3. **`QTextBlock.setVisible(False)` in `QTextEdit`:** Qt-`QTextEdit` aktualisiert Scrollbars und Layout nach Sichtbarkeitsänderungen manchmal träge.
   * *Maßnahme:* Isolierter UI-Prototyp in Etappe 3.1 inkl. Cursor-Navigation, Scrollbar-Test und Undo/Redo-Tests, bevor Kapseln standardmäßig aktiviert werden.
4. **Typst `--features html` Stabilität:** Typst-HTML-Export ist in 0.15.1 noch als experimentelles Feature markiert (`--features html`).
   * *Maßnahme:* Kapselung in `core/typst_bridge.py` mit automatischem Fallback auf `core/tables.py`, sodass kein Export jemals scheitert.
5. **Nuitka + Rust `.pyd`:** PyO3-Erweiterungen müssen im Standalone-Ordner ohne fehlende MSVC-Runtime-DLLs laden.
   * *Maßnahme:* Früher Nuitka-Smoke-Test direkt am Ende von Phase 1 statt erst am Projektende.
