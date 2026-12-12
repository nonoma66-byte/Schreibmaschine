# SPEC.md – SchreibmaschinePY: Native Djot-Engine, Hybrid-UI, Typst-Brücke & Import-Pipeline

## 1. Zielsetzung & Architektur-Prinzipien
`SchreibmaschinePY` bleibt eine fokussierte, ablenkungsfreie **Djot-Schreib- und Satzmaschine**. Ziel dieses Ausbaus ist es, reguläre Ausdrücke und schwere Pandoc-Aufrufe im laufenden Editor-Betrieb durch einen nativen, blitzschnellen Djot-Parser (`jotdown`) zu ersetzen, eine ruhige „Hybrid-WYSIWYG“-Oberfläche zu schaffen und externe Fachsprachen (`TaxoLang`, `Cooklang`) sauber über eine vereinheitlichte Import-Pipeline anzubinden.

* **100 % Plain-Text-Kompatibilität:** Alle Dateien bleiben standardkonformes Djot (`.dj`). UI-Elemente (Kapseln, Randlinien) sind reine Darstellungs-Layer.
* **Klare Trennung:** Der Core verarbeitet ausschließlich Djot. Externe Formate (`.taxo`, `.cook`) werden nicht nativ im Editor bearbeitet, sondern über Templates in fertiges Djot importiert.
* **DAU-sichere Bedienung:** Atomare Blöcke, Smart-Toggles gegen verschachtelte Syntax-Fehler und saubere Fallbacks.

---

## 2. Core-Parser: `djot_core` (Rust / PyO3)

### 2.1 Aufbau & Schnittstelle
Ein lokales Rust-Unterpaket (`djot_core/`) kapselt den `jotdown`-Parser über `PyO3` und `maturin`.

* **Funktion:** `parse_spans(text: &str) -> Vec<DjotSpan>`
* **Datenstruktur `DjotSpan`:**
  * `kind: str` (`strong`, `emphasis`, `heading_1..6`, `blockquote`, `div`, `raw_block`, `image`, `table`, …)
  * `start: int`, `end: int` (**Zeichen-Indizes**, nicht UTF-8-Byte-Offsets! Umrechnung erfolgt direkt in Rust über eine Byte-to-Char-Map, um Umlaute und typografische Zeichen `„…“` exakt abzubilden.)
  * `attrs: dict[str, str]` (`class`, `id`, `format`, `url`, Key-Value-Paare)
* **Graceful Fallback:** Beim Import in Python wird `djot_core` per `try/except ImportError` abgesichert (`djot_core = None`). Fehlt das kompilierte Modul, läuft der Editor ohne Absturz im klassischen Modus weiter.

### 2.2 Build- & Deployment-Integration (`uv` & Nuitka)
* **Projektstruktur:**
  ```text
  SchreibmaschinePY/
  ├── pyproject.toml
  ├── djot_core/
  │   ├── Cargo.toml
  │   ├── pyproject.toml      # build-backend = "maturin"
  │   └── src/lib.rs
  └── assets/
      ├── bin/                # Externe MIT-Binaries (taxolang.exe, cook2json.exe)
      ├── lua/                # Ausgelagerte Pandoc-Lua-Filter
      └── import_templates/   # Jinja2-Templates (taxolang/, cooklang/)
  ```
* **`uv`-Anbindung:** Lokale Abhängigkeit in der Haupt-`pyproject.toml` via `[tool.uv.sources]` (`djot-core = { path = "djot_core" }`). Neubau bei Rust-Änderungen über `uv sync --reinstall-package djot-core`.
* **Nuitka-Flags:**
  * `--include-module=djot_core`
  * `--include-data-dir=assets/lua=assets/lua`
  * `--include-data-dir=assets/bin=assets/bin`
  * `--include-data-dir=assets/import_templates=assets/import_templates`

---

## 3. Editor-Engine: `DocumentAnalyzer` & Hybrid-UI (`QPlainTextEdit`)

### 3.1 `DocumentAnalyzer` (PySide6)
Zentrale `QObject`-Klasse, die an `QPlainTextEdit` gekoppelt ist:
* **Entprellung (Debounce):** `QTimer` (Single-Shot, 120 ms) auf `textChanged`. Verhindert veraltete Cursor-Signale während schnellen Tippens (`_dirty`-Flag).
* **Signale:**
  * `spans_updated(list)` – aktualisiert Syntax-Highlighter und Kapsel-Zustände.
  * `context_changed(list)` – liefert aktive Spans an der aktuellen Cursor-Position für das Lineal.
* **Hilfsmethoden:** `reparse_now()`, `spans_at(pos)` (sortiert außen → innen), `find_enclosing(pos, kind, css_class=..., raw_format=...)`.

### 3.2 Hybrid-WYSIWYG-Funktionen
1. **Lineal-Buttons & Smart-Toggles:**
   * Lineal-Buttons (`Fett`, `Kursiv`, `Zentriert`, `Rechts`, …) spiegeln den aktuellen Cursor-Kontext live wider.
   * Block-Toggles prüfen per `find_enclosing()`, ob bereits ein `::: {.center}`-Rahmen existiert, und entfernen ihn sauber statt doppelt zu verschachteln.
2. **Syntax-Concealing:**
   * Der `QSyntaxHighlighter` nutzt die exakten `jotdown`-Spans.
   * In inaktiven Zeilen werden reine Syntax-Marker (z. B. `*`, `_`, `:::`) optisch abgedimmt; in der aktiven Cursor-Zeile erscheinen sie in voller Deckkraft.
3. **Kapseln (Folding) für komplexe Blöcke:**
   * Mehrzeilige `raw_block` (`=typst` Tabellen), `image` und Reihenbilder werden im `QPlainTextEdit` auf eine umrandete, Theme-konforme Kapsel-Zeile eingeklappt (`setVisible(False)` für Folgezeilen).
   * **Interaktion:**
     * **Doppelklick / Shortcut (z. B. `Strg+Shift+T`):** Öffnet den bestehenden Dialog (Tabellen-, Bild- oder Reihenbild-Editor) mit dem exakten Quelltext des Spans.
     * **Hover:** Zeigt eine visuelle Vorschau (bei Typst-Tabellen als gecachtes SVG, bei Bildern als Thumbnail).
     * **Atomares Löschen & Navigation:** Pfeiltasten überspringen eingeklappte Zeilen; Backspace/Entf löscht die gesamte Kapsel atomar, um beschädigte Syntax-Reste zu verhindern.

---

## 4. Typst-Brücke & Export-Pipeline

### 4.1 Zielformat-Matrix
| Ziel / Zweck | Pipeline | Besonderheit |
| :--- | :--- | :--- |
| **Hover-Vorschau (Editor)** | Typst-Snippet → `typst compile --format svg` | Im `DocumentAnalyzer` gecacht, Darstellung via `QSvgRenderer`. |
| **Druck-PDF** | Djot → Typst → PDF | 100 % Satz- und Layouttreue (Druckerei-Ausgabe). |
| **DOCX / ODT / ePub / ICML** | Djot (Pre-Processor) → Pandoc | Fokus auf **Weiterbearbeitbarkeit**, nicht auf 1:1-Drucklayout. |

### 4.2 Python-Pre-Processor für Pandoc-Exporte
Um zu verhindern, dass Pandoc ```` ```=typst ````-Blöcke beim Export nach Word, ODT, ePub oder InDesign (ICML) verwirft, ohne BibTeX/CSL-Zitate zu verlieren:
1. `djot_core.parse_spans()` lokalisiert alle `raw_block`-Spans mit `format == "typst"`.
2. Ersetzung erfolgt **von hinten nach vorne** (`reverse=True`), damit Offsets stabil bleiben.
3. Jeder Block wird per `typst compile --format html - -` in HTML übersetzt und als ```` ```=html ````-Block in den Djot-Text eingesetzt.
4. Der resultierende Djot-Text wird wie gewohnt an Pandoc übergeben (native, editierbare Tabellen im Zielformat; Fußnoten und Zitate bleiben vollständig intakt).

---

## 5. Asset-Management: Auslagerung der Lua-Filter (`assets/lua/`)
* Alle 4–5 bestehenden Pandoc-Lua-Filter werden aus Python-Strings in eigenständige `.lua`-Dateien unter `assets/lua/` ausgelagert.
* **Vorteile:** Kein Temp-Datei-Umweg, sauberes Syntax-Highlighting, direkte Nutzbarkeit über die Kommandozeile.
* **Parameterübergabe:** Dynamische Werte aus Python werden nicht mehr per String-Interpolation eingesetzt, sondern sauber über Pandoc-Metadaten (`-M key=value`) übergeben und in Lua via `meta.key` ausgelesen.

---

## 6. JSON-Import-Pipeline (`TaxoLang` & `Cooklang`)

### 6.1 Externe Binaries (`assets/bin/`)
* `taxolang.exe` (eigenes Rust-Binary, MIT) und `cook2json.exe` (schlanker Rust-Wrapper auf Basis von `cooklang-rs` + `serde_json`, MIT) werden in `assets/bin/` mitausgeliefert.
* Aufruf erfolgt über `subprocess.run(..., creationflags=subprocess.CREATE_NO_WINDOW)` (unter Windows), um aufblitzende Konsolenfenster zu unterdrücken.

### 6.2 Einheitlicher Datenfluss & Templates (`assets/import_templates/`)
1. **Extraktion:** Das jeweilige Binary parst `.taxo` (inkl. TOML-Profil) oder `.cook` und liefert strukturiertes **JSON** auf `stdout`.
2. **Aufbereitung (Python):**
   * **Cooklang-Optionen:** Im Import-Dialog können Portionen skaliert und Einheiten vereinheitlicht werden.
   * **Optionale Warenkunde-Verknüpfung:** Cooklang-Zutaten können optional gegen einen aus TaxoLang erzeugten Warenkunde-JSON-Index abgeglichen werden (inkl. normalisiertem Alias-/Synonym-Matching, z. B. *Sahne / Schlagsahne / Obers / Schlagobers*). Treffer werden als Zusatzfelder an das Zutaten-Objekt angehängt.
3. **Rendering:** Eine zentrale Jinja2-Engine rendert das JSON über das gewählte Template aus `assets/import_templates/<format>/` (z. B. `botanik.dj.j2`, `warenkunde.dj.j2`, `kochbuch.dj.j2`) zu fertigem **Djot** (inkl. optionaler Fußnoten, Infokästen oder Querverweise) und fügt es direkt im Editor ein.
4. **User-Overrides:** Der Template-Loader prüft zusätzlich ein Benutzerverzeichnis (AppData), sodass eigene Vorlagen ohne Änderung am Installationsordner ergänzt werden können.

---

## 7. Umsetzungsphasen (Roadmap)
1. **Phase 1 – Fundament:** `djot_core` (Rust/PyO3) anlegen, in `uv` & Nuitka integrieren, `DocumentAnalyzer` implementieren und Lineal-Buttons + Smart-Toggles anbinden.
2. **Phase 2 – Optik & Aufräumen:** `QSyntaxHighlighter` auf `jotdown`-Spans umstellen, Syntax-Concealing aktivieren und die 4–5 Lua-Filter nach `assets/lua/` auslagern.
3. **Phase 3 – Kapseln & Typst-Brücke:** Block-Folding, Kapsel-Rendering, atomares Löschen, SVG-Hover-Vorschau und den Typst-zu-HTML-Pre-Processor für Pandoc-Exporte umsetzen.
4. **Phase 4 – Import-Pipeline:** `assets/bin/` (`taxolang.exe`, `cook2json.exe`), `assets/import_templates/`, Import-Dialog (inkl. Skalierung & Warenkunde-Abgleich) anbinden.
