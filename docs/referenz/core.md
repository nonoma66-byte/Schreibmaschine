# Code-Referenz: Kernlogik (`core/`)

> **Version:** `v5.5.0.0` | **Module:** 30 | [← Zurück zum Index](../CODE_REFERENZ.md)

UI-entkoppelte Kernmodule für Projekte, Dokumente, Export/Import, Tabellen, Typografie und Plugins.

## Inhaltsverzeichnis

- [`core/__init__.py`](#core-init-py) (0 Z.)
- [`core/chart_data.py`](#corechart-datapy) (898 Z.) — Daten-Layer für Daten-Diagramme (`core/chart_data.py`, 100 % Python-Standardbibliothek).
- [`core/chart_svg.py`](#corechart-svgpy) (1867 Z.) — Offline-SVG-Renderer für Daten-Diagramme (`core/chart_svg.py`, 100 % Python-Standardbibliothek).
- [`core/completer.py`](#corecompleterpy) (87 Z.)
- [`core/djot_engine.py`](#coredjot-enginepy) (190 Z.) — Zentrale Python-Brücke zum nativen Rust/PyO3-Djot-Parser (`djot_core` auf Basis von `jotdown`).
- [`core/djot_parser.py`](#coredjot-parserpy) (213 Z.)
- [`core/document.py`](#coredocumentpy) (100 Z.)
- [`core/document_analyzer.py`](#coredocument-analyzerpy) (324 Z.) — Zentrale Editor-Analyse-Schicht (`DocumentAnalyzer`) für SchreibmaschinePY.
- [`core/downloader.py`](#coredownloaderpy) (728 Z.) — Zentraler, lizenzsauberer Ressourcen-Downloader für SchreibmaschinePY (Spec 012 / Issue #1).
- [`core/exporter.py`](#coreexporterpy) (1582 Z.)
- [`core/i18n.py`](#corei18npy) (93 Z.)
- [`core/import_pipeline.py`](#coreimport-pipelinepy) (1319 Z.) — Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) für TaxoLang (.taxo) & Cooklang (.cook).
- [`core/lexicon.py`](#corelexiconpy) (261 Z.)
- [`core/mermaid_svg.py`](#coremermaid-svgpy) (1360 Z.) — Offline-Mermaid-zu-SVG-Renderer (`core/mermaid_svg.py`, reine Python-Standardbibliothek).
- [`core/pagination.py`](#corepaginationpy) (83 Z.)
- [`core/plugins.py`](#corepluginspy) (1143 Z.)
- [`core/project.py`](#coreprojectpy) (506 Z.)
- [`core/regex_store.py`](#coreregex-storepy) (292 Z.) — Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).
- [`core/settings.py`](#coresettingspy) (618 Z.)
- [`core/sound.py`](#coresoundpy) (356 Z.)
- [`core/spellchecker.py`](#corespellcheckerpy) (208 Z.)
- [`core/tables.py`](#coretablespy) (1966 Z.) — Reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Schicht für Tabellen
- [`core/taxolang_engine.py`](#coretaxolang-enginepy) (585 Z.) — TaxoLang-Engine (`core/taxolang_engine.py`) für TaxoLang v0.2.0.
- [`core/text_layout_utils.py`](#coretext-layout-utilspy) (298 Z.)
- [`core/themes.py`](#corethemespy) (782 Z.)
- [`core/timeline.py`](#coretimelinepy) (236 Z.)
- [`core/typography.py`](#coretypographypy) (96 Z.)
- [`core/typst_bridge.py`](#coretypst-bridgepy) (173 Z.) — Typst-zu-HTML-Brücke (`core/typst_bridge.py`) für Pandoc-Exporte (DOCX, ODT, ePub, HTML, ICML).
- [`core/typst_params.py`](#coretypst-paramspy) (377 Z.) — Deklarativer Typst-Rückkanal-Parser (// @param ...).
- [`core/typst_runner.py`](#coretypst-runnerpy) (116 Z.)

---

## `core/__init__.py`

---

## `core/chart_data.py`

Daten-Layer für Daten-Diagramme (`core/chart_data.py`, 100 % Python-Standardbibliothek).

Unterstützt verlustfreies und fehlertolerantes Einlesen aus:
- Zwischenablage (TSV aus Excel/LibreOffice Calc, CSV mit `;` oder `,`),
- `.csv` / `.tsv` (UTF-8-SIG, UTF-8, CP1252),
- `.xlsx` (Excel OpenXML direkt via `zipfile` + `xml.etree.ElementTree`, inkl. `workbook.xml.rels`,
  `sharedStrings.xml` mit Rich-Text, `inlineStr` und Zellkoordinaten),
- `.ods` (OpenDocument Spreadsheet via `content.xml`, inkl. Spalten- und Zeilenwiederholungen).

Importiert bewusst weder `PySide6` noch `plugins/*` (Verfassung Artikel 3 & 5).

### Klassen

#### `class ChartTable` *(dataclass)* *(Z. 56)*

Normalisierte Datentabelle für Diagramme.

- **Felder:** `headers: list[str]`, `rows: list[list[str]]`, `warnings: list[str]`, `detected_unit: str`
- **`col_count(self) -> int`**
- **`row_count(self) -> int`**
- **`is_empty(self) -> bool`**
- **`column_values(self, col_index: int) -> list[str]`**

### Funktionen

- **`_extract_unit_token(raw: str) -> tuple[str, str]`** *(Z. 85)*
  > Trennt optionales Einheits-/Währungszeichen von einem numerischen Zellwert.
- **`parse_number(raw: object, *, prefer_decimal: str = ',') -> float | None`** *(Z. 111)*
  > Parst deutsche und englische Zahlenformate fehlertolerant in `float | None`.
  >
  > * `prefer_decimal=","` (Standard): behandelt mehrdeutige Werte wie `1,234` als `1.234`
  >   und `1.234` als Tausenderzahl `1234.0`.
  > * `prefer_decimal="."`: behandelt `1,234` als Tausenderzahl `1234.0` und `1.234` als `1.234`.
  > * Leere Zellen, Bindestriche oder Marker (`k. A.`, `n/a`) liefern `None`.
- **`detect_column_decimal_mode(values: list[str]) -> str`** *(Z. 224)*
  > Ermittelt spaltenweise das wahrscheinlichste Dezimalzeichen (`,` oder `.`).
- **`parse_column_numbers(values: list[str]) -> list[float | None]`** *(Z. 263)*
  > Parst alle Zellen einer Spalte mit einheitlich erkannter Dezimal-Konvention.
- **`detect_unit_from_values(values: list[str]) -> str`** *(Z. 269)*
  > Erkennt eine konsistente Einheit (z. B. `%`, `€`, `$`) in einer Werte-Liste.
- **`transpose_table(table: ChartTable) -> ChartTable`** *(Z. 357)*
  > Vertauscht Zeilen und Spalten (inkl. Kopfzeile) sauber.
- **`serialize_chart_csv(table: ChartTable, *, delimiter: str = ';') -> str`** *(Z. 376)*
  > Serialisiert eine `ChartTable` ins lesbare, `;`-getrennte Plaintext-CSV.
- **`_detect_delimiter(sample_lines: list[str]) -> str`** *(Z. 392)*
  > Erkennt Trennzeichen mit Priorität `\t` → `;` → `,` inkl. `csv.Sniffer`.
- **`parse_delimited_text(text: str, *, delimiter: str | None = None) -> ChartTable`** *(Z. 443)*
  > Liest TSV-/CSV-Text (z. B. aus Zwischenablage oder `::: chart`-Block) ein.
- **`load_csv_file(path: Path | str) -> ChartTable`** *(Z. 470)*
  > Lädt eine `.csv`- oder `.tsv`-Datei mit automatischer Kodierungserkennung.
- **`_xlsx_sheet_entries(zf: zipfile.ZipFile) -> list[tuple[str, str]]`** *(Z. 522)*
  > Ermittelt `(Blattname, Archivpfad)` über `xl/workbook.xml` + `xl/_rels/workbook.xml.rels`.
- **`_xlsx_detect_date_style_indices(zf: zipfile.ZipFile) -> set[int]`** *(Z. 583)*
  > Ermittelt Style-Indizes (`s="..."`), die in `xl/styles.xml` als Datumsformat markiert sind.
- **`list_sheets(path: Path | str) -> list[str]`** *(Z. 859)*
  > Liefert die Liste der Tabellenblattnamen für `.xlsx` oder `.ods` (sonst `[]`).
- **`load_spreadsheet_file(path: Path | str, sheet_index: int = 0) -> ChartTable`** *(Z. 886)*
  > Einheitlicher Datei-Loader für `.csv`, `.tsv`, `.xlsx` und `.ods`.

---

## `core/chart_svg.py`

Offline-SVG-Renderer für Daten-Diagramme (`core/chart_svg.py`, 100 % Python-Standardbibliothek).

Erzeugt reines SVG 1.1 ohne `<foreignObject>` — dadurch 100 % kompatibel mit:
- Typst (`usvg`-Renderer im PDF-Export),
- QtSvg (`PySide6.QtSvg.QSvgRenderer` für die Live-Vorschau im Dialog),
- HTML5 / ePub / DOCX / ODT.

Unterstützte Diagrammtypen:
- `saeulen` (vertikale Säulen, gruppiert & gestapelt)
- `balken` (horizontale Balken, gruppiert & gestapelt)
- `linie` (Linien- & optional Flächendiagramm)
- `kreis` (Kreis- & Donut-Diagramm)
- `streu` (numerisches XY-Streudiagramm)
- `zeitspanne` (horizontale Zeitbalken inkl. negativer Jahreszahlen & Gruppierung)

Importiert bewusst weder `PySide6` noch `plugins/*` (Verfassung Artikel 3 & 5).

### Klassen

#### `class ChartOptions` *(dataclass)* *(Z. 170)*

Einstellungen für den Offline-SVG-Chart-Renderer.

- **Felder:** `chart_type: str`, `style: str`, `stacked: bool`, `donut: bool`, `area: bool`, `hatch: bool`, `patterns: list[str]`, `show_values: bool`, `show_minmax: bool`, `show_mean: bool`, `ref_line: float | None`, `title: str`, `unit: str`, `source: str`, `width: int`, `height: int`
- **`normalized_style(self) -> str`**
- **`normalized_type(self) -> str`**

### Funktionen

- **`normalize_pattern(key: str) -> str | None`** *(Z. 107)*
- **`normalize_style(style: str) -> str`** *(Z. 165)*
- **`nice_ticks(vmin: float, vmax: float, count: int = 5) -> list[float]`** *(Z. 265)*
  > Berechnet „schöne“ Achsenteilungen mit Schrittweiten `1 / 2 / 5 × 10ⁿ`.
- **`_build_hatch_defs(prefix: str) -> tuple[str, dict[str, str]]`** *(Z. 311)*
  > Erzeugt nahtlos periodische, QtSvg- & Typst-sichere SW-Muster (`patternUnits="userSpaceOnUse"`).
  >
  > Jede Kachel erfüllt mathematisch `f(x+W, y) = f(x, y)` und `f(x, y+H) = f(x, y)` ohne Versatz.
- **`_resolve_hatch_fills(options: ChartOptions, fill_map: dict[str, str]) -> list[str]`** *(Z. 365)*
  > Löst `options.patterns` (oder die Standard-Vorauswahl) in SVG-`fill`-Werte auf.
- **`render_pattern_swatch_svg(pattern_key: str, *, width: int = 36, height: int = 16) -> str`** *(Z. 377)*
  > Erzeugt eine kleine SVG-Vorschaukachel für ein SW-Muster (z. B. für Dialog-Icons).
- **`_draw_point_marker(cx: float, cy: float, idx: int, fill: str, stroke: str, *, radius: float = 4.0, style_key: str = 'print') -> str`** *(Z. 411)*
  > Zeichnet im Druck-Stil unterscheidbare Punktformen (Kreis, Quadrat, Raute, Dreieck).
- **`_build_legend_svg(labels: list[str], x_start: float, y_top: float, max_width: float, pal: dict[str, Any], *, use_hatch: bool, hatch_ids: list[str], as_lines: bool = False, style_key: str = 'print') -> tuple[str, float]`** *(Z. 440)*
  > Rendert eine mehrzeilige horizontale Legende und liefert `(svg_fragment, verbrauchte_hoehe)`.
- **`_draw_header_and_footer(width: int, height: int, options: ChartOptions, pal: dict[str, Any], *, left_pad: float) -> tuple[list[str], float, float]`** *(Z. 518)*
  > Zeichnet optionalen Titel oben und optionale Quellenzeile unten.
- **`_draw_minmax_badge(x: float, y: float, label: str, color: str, pal: dict[str, Any], *, anchor: str = 'middle', above: bool = True) -> str`** *(Z. 549)*
  > Zeichnet ein kompaktes, gut lesbares Min-/Max-Schildchen mit weißem Hintergrund.
- **`_extract_category_series(table: ChartTable) -> tuple[list[str], list[str], list[list[float | None]]]`** *(Z. 587)*
  > Liest `(kategorien, seriennamen, werte_pro_serie)` aus einer Standardtabelle.
- **`list_pattern_slots(table: ChartTable, options: ChartOptions) -> list[str]`** *(Z. 603)*
  > Liefert die sprechenden Namen aller Muster-Slots (Serien, Balken, Slices oder Gruppen).
- **`inspect_chart(table: ChartTable, options: ChartOptions) -> tuple[str, str]`** *(Z. 641)*
  > Liefert `(Typ-Titel, Kurzbeschreibung)` für Kapseln, Hover-Tooltips und Dialog-Status.
- **`render_chart_to_svg(table: ChartTable, options: ChartOptions | None = None) -> tuple[str | None, list[str]]`** *(Z. 1835)*
  > Rendert eine `ChartTable` mit `ChartOptions` offline als reines SVG 1.1 (ohne `<foreignObject>`).

---

## `core/completer.py`

### Klassen

#### `class GhostwriterCompleter` *(Z. 10)*

Projektbezogene Wortvervollständigung („Ghostwriter“):
Speist sich aus Projektwörterbuch (woerterbuch.txt) sowie längeren Wörtern
aus dem aktuellen Manuskript und liefert den fehlenden Wortrest als Geistertext.

- **`__init__(self, min_prefix: int = 3, min_doc_word_len: int = 6)`**
- **`set_priority_words(self, words: set[str] | list[str]) -> None`**
  > Setzt bevorzugte Begriffe (Eigennamen, Orte, Fachbegriffe aus woerterbuch.txt).
- **`update_from_text(self, text: str) -> None`**
  > Aktualisiert den lebenden Wort-Index aus dem aktuellen Dokument.
- **`add_project_files(self, paths: list[Path]) -> None`**
  > Erweitert die bevorzugten Wörter um längere Begriffe aus anderen Projektdateien.
- **`suggest_suffix(self, prefix: str) -> str | None`**
  > Gibt den noch fehlenden Rest des besten passenden Wortes zurück
  > (oder None, wenn kein sinnvoller Vorschlag existiert).

---

## `core/djot_engine.py`

Zentrale Python-Brücke zum nativen Rust/PyO3-Djot-Parser (`djot_core` auf Basis von `jotdown`).

Stellt einen 100 % sicheren Graceful Fallback bereit: Fehlt die kompilierte
Erweiterung `djot_core`, liefert `is_native_available()` False und
`parse_spans(...)` eine leere Liste, sodass Editor und Highlighter ohne
Absturz im klassischen Modus weiterlaufen.

### Klassen

#### `class DjotSpanLike(Protocol)` *(Z. 23)*

Struktur-Protokoll für einen geparsten Djot-Span (nativ oder Mock).

- **`kind(self) -> str`**
- **`start(self) -> int`**
- **`end(self) -> int`**
- **`content_start(self) -> int`**
- **`content_end(self) -> int`**
- **`attrs(self) -> dict[str, str]`**

### Funktionen

- **`is_native_available() -> bool`** *(Z. 45)*
  > Gibt True zurück, wenn das kompilierte Rust-Modul `djot_core` geladen ist.
- **`parse_spans(text: str, *, utf16: bool = False) -> list[Any]`** *(Z. 50)*
  > Parst Djot-Text über `djot_core` und liefert deterministisch sortierte Spans.
  >
  > * `utf16=False` (Standard): Unicode-Zeichen-Indizes (exakt für `text[s.start:s.end]`).
  > * `utf16=True`: UTF-16-Code-Unit-Indizes (exakt für Qt `QTextCursor.position()`).
  > * Fehlt `djot_core` oder ist `text` leer, wird eine leere Liste zurückgegeben.
- **`span_classes(span: Any) -> tuple[str, ...]`** *(Z. 62)*
  > Liefert alle CSS-Klassen eines Spans als Tupel (ohne führenden Punkt).
- **`span_has_class(span: Any, class_name: str) -> bool`** *(Z. 70)*
  > Prüft, ob der Span die angegebene Klasse besitzt (mit oder ohne führenden Punkt).
- **`slice_span(text: str, span: Any) -> str`** *(Z. 78)*
  > Extrahiert den vollständigen Djot-Quelltext eines Spans (nur für `utf16=False`).
- **`slice_span_content(text: str, span: Any) -> str`** *(Z. 83)*
  > Extrahiert den inneren Inhalt eines Spans ohne äußere Marker (nur für `utf16=False`).
- **`_fallback_render_html(text: str) -> str`** *(Z. 118)*
  > Leichtgewichtiger Pure-Python-Fallback für Djot -> HTML, falls djot_core.render_html fehlt.
- **`render_html(text: str) -> str`** *(Z. 181)*
  > Rendert Djot-Text zu HTML (bevorzugt nativ via `djot_core`/`jotdown`, sonst Python-Fallback).

---

## `core/djot_parser.py`

### Klassen

#### `class Heading` *(dataclass)* *(Z. 10)*

- **Felder:** `level: int`, `text: str`, `line: int`, `offset: int`

#### `class EditorialNote` *(dataclass)* *(Z. 18)*

- **Felder:** `text: str`, `line: int`, `start: int`, `end: int`

#### `class EditorialItem` *(dataclass)* *(Z. 26)*

- **Felder:** `kind: str`, `text: str`, `line: int`, `start: int`, `end: int`

#### `class FootnoteRef` *(dataclass)* *(Z. 35)*

- **Felder:** `label: str`, `line: int`, `start: int`, `end: int`, `is_definition: bool`

### Funktionen

- **`_protected_ranges(text: str) -> list[tuple[int, int]]`** *(Z. 63)*
  > Liefert Code-, Raw- und Frontmatter-Bereiche über `djot_core` (leer bei Fallback).
- **`extract_headings(text: str) -> list[Heading]`** *(Z. 81)*
  > Liest alle Djot-Überschriften (# bis ######) inkl. Zeile und Position aus.
  >
  > Nutzt `djot_core`, wenn verfügbar (ignoriert dabei `#`-Kommentare in Codeblöcken
  > und YAML-Frontmatter), und fällt sonst auf Regex zurück.
- **`extract_notes(text: str) -> list[EditorialNote]`** *(Z. 125)*
  > Liest alle Lektorats-Kommentare ({% ... %}) aus (ohne Treffer in Code-/Raw-Blöcken).
- **`extract_editorial_items(text: str) -> list[EditorialItem]`** *(Z. 145)*
  > Liest alle Lektorats-Markierungen ({% %}, {= =}, {+ +}, {- -}) chronologisch aus.
- **`extract_footnotes(text: str) -> list[FootnoteRef]`** *(Z. 169)*
  > Liest alle Fußnoten-Verweise ([^1]) und Definitionen ([^1]:) aus.

---

## `core/document.py`

### Klassen

#### `class DjotDocument` *(dataclass)* *(Z. 11)*

Repräsentiert eine einzelne .dj-Datei (YAML-Metadaten + reiner Djot-Text).

- **Felder:** `path: Path`, `body: str`, `metadata: dict[str, Any]`
- **`title(self) -> str`**
- **`status(self) -> str`**
- **`tags(self) -> list[str]`**
- **`tags(self, values: list[str])`**
- **`word_count(self) -> int`**
- **`load(cls, path: Path) -> DjotDocument`**
  > Lädt eine .dj-Datei und trennt einen optionalen YAML-Kopf ab.
- **`save(self) -> None`**
  > Speichert Metadaten (falls vorhanden) und Djot-Text sauber getrennt.

### Funktionen

- **`split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]`** *(Z. 61)*
  > Trennt einen YAML-Kopf (--- ... ---) am Dateianfang vom eigentlichen Djot-Text.
- **`join_frontmatter(metadata: dict[str, Any], body: str) -> str`** *(Z. 89)*
  > Fügt YAML-Metadaten und Djot-Text wieder zu einer Datei zusammen.

---

## `core/document_analyzer.py`

Zentrale Editor-Analyse-Schicht (`DocumentAnalyzer`) für SchreibmaschinePY.

Koppelt sich als `QObject` an einen `QTextEdit` (z. B. `TypewriterEditor`),
entprellt Textänderungen (120 ms) und stellt exakte `jotdown`-Spans (mit
Qt-kompatiblen UTF-16-Offsets) für Lineal-Buttons, Smart-Toggles,
Syntax-Highlighter, Kapseln sowie Plugin-Hover-/Klick-Handler bereit.

### Klassen

#### `class DocumentAnalyzer(QObject)` *(Z. 93)*

Entprellter Djot-Span-Analyzer für `QTextEdit` / `TypewriterEditor`.

- **`__init__(self, editor = None, *, debounce_ms: int = 120, parent: QObject | None = None)`**
- **`attach(self, editor) -> None`**
  > Verbindet den Analyzer mit einem `QTextEdit` (oder trennt den vorigen).
- **`detach(self) -> None`**
  > Trennt alle Signalverbindungen vom aktuellen Editor.
- **`editor(self)`**
- **`is_native(self) -> bool`**
- **`is_dirty(self) -> bool`**
- **`spans(self) -> list[Any]`**
- **`reparse_now(self) -> list[Any]`**
  > Parst den aktuellen Editor-Text sofort synchron und sendet Signale.
- **`analyze_text(self, text: str) -> list[Any]`**
  > Parst einen beliebigen Text (UTF-16-Offsets für Qt) und aktualisiert den Cache.
- **`spans_at(self, pos: int, *, include_document: bool = False) -> list[Any]`**
  > Liefert alle aktiven Spans an `pos`, sortiert außen → innen.
- **`find_enclosing(self, pos: int, kind: str, *, css_class: str | None = None, raw_format: str | None = None) -> Any | None`**
  > Findet den innersten umschließenden Span an `pos` nach Typ und optionalen Filtern.
  >
  > * `kind="heading"` akzeptiert `heading_1` bis `heading_6`.
  > * `css_class` prüft Leerzeichen-getrennte Klassen (mit oder ohne führenden Punkt).
  > * `raw_format` prüft `attrs["format"]` (Groß-/Kleinschreibung ignoriert).
- **`spans_in_range(self, start: int, end: int, *, include_document: bool = False) -> list[Any]`**
  > Liefert alle Spans, die sich mit `[start, end]` überschneiden (für Highlighter & Kapseln).

### Funktionen

- **`_utf16_end_char_is_newline(text: str, utf16_end: int, *, char_ends_with_nl_cache: dict[int, bool] | None = None) -> bool`** *(Z. 51)*
  > Prüft für ein UTF-16-Endoffset, ob das unmittelbar vorangehende Zeichen '\n' ist.
  >
  > Da '\n' ein 1-Unit-BMP-Zeichen ist, lässt sich das effizient über eine
  > vorberechnete Menge der UTF-16-Positionen direkt nach '\n' prüfen.
- **`_build_newline_end_positions(text: str) -> set[int]`** *(Z. 72)*
  > Sammelt alle UTF-16-Offsets unmittelbar nach einem '\n'-Zeichen in O(N).

---

## `core/downloader.py`

Zentraler, lizenzsauberer Ressourcen-Downloader für SchreibmaschinePY (Spec 012 / Issue #1).

- Reine Python-Standardbibliothek (urllib, hashlib, zipfile, xml, tempfile) — keine Fremdpakete.
- Lädt optionale, fremdlizenzierte Ressourcen auf ausdrücklichen Nutzerklick nach
  %APPDATA%\SchreibmaschinePY\ (bzw. relativ im Portable-Modus):
    * Hunspell-Wörterbücher (dicts/)
    * OpenThesaurus (dicts/openthesaurus.txt)
    * CSL-Zitierstile (csl/)
    * ECI-CMYK-Farbprofile für die Druckvorstufe (icc/)
- SHA-256-Integritätsprüfung für gepinnte Standard-Quellen (und optional für eigene Intranet-URLs),
  Inhaltsvalidierung gegen HTML-Fehlerseiten, Zip-Slip-Schutz und atomares Schreiben.

### Klassen

#### `class DownloadError(RuntimeError)` *(Z. 40)*

Benutzerverständlicher Fehler bei Download, SHA-256-Prüfung oder Validierung.


#### `class DownloadCancelled(DownloadError)` *(Z. 44)*

Wird ausgelöst, wenn der Nutzer einen laufenden Download abbricht.


#### `class ResourceFilePart` *(dataclass)* *(Z. 49)*

- **Felder:** `url_key: str`, `target_filename: str`, `default_url: str`, `default_sha256: str`, `kind: str`

#### `class ResourceSpec` *(dataclass)* *(Z. 58)*

- **Felder:** `id: str`, `category: str`, `title: str`, `description: str`, `target_subdir: str`, `parts: tuple[ResourceFilePart, ...]`, `check_files: tuple[str, ...]`, `license_hint: str`

#### `class DownloadResult` *(dataclass)* *(Z. 70)*

- **Felder:** `ok: bool`, `installed_files: list[Path]`, `sha256_map: dict[str, str]`, `sha256_verified: bool`, `message: str`

### Funktionen

- **`get_resource_by_id(resource_id: str) -> ResourceSpec | None`** *(Z. 335)*
- **`get_resource_target_dir(subdir: str, user_data_dir: Path | None = None) -> Path`** *(Z. 342)*
- **`is_resource_installed(spec: ResourceSpec, user_data_dir: Path | None = None) -> bool`** *(Z. 349)*
  > Prüft, ob die Ressource im Benutzerverzeichnis (oder im lokalen assets/-Ordner) vorhanden ist.
- **`normalize_sha256(value: str) -> str`** *(Z. 364)*
- **`verify_sha256_bytes(data: bytes, expected_sha256: str) -> tuple[bool, str]`** *(Z. 375)*
- **`resolve_part_url_and_sha256(part: ResourceFilePart, custom_urls: dict[str, str] | None = None, custom_hashes: dict[str, str] | None = None) -> tuple[str, str]`** *(Z. 383)*
  > Liefert (effektive_url, effektive_expected_sha256).
  > - Bei unveränderter Standard-URL bleibt die gepinnte Standard-SHA-256 zwingend aktiv.
  > - Bei geänderter Benutzer-URL (z. B. Intranet-Spiegel) gilt ein optionaler Benutzer-Hash;
  >   ist keiner eingetragen, wird der alte Standard-Hash nicht fälschlich erzwungen.
- **`validate_resource_bytes(kind: str, data: bytes, filename: str = '') -> None`** *(Z. 412)*
  > Prüft heruntergeladene Bytes gegen offensichtliche Fehlerseiten oder beschädigte Strukturen.
- **`download_url_bytes(url: str, *, expected_sha256: str = '', timeout: int = DEFAULT_TIMEOUT, progress_cb: Callable[[int, int], None] | None = None, cancel_check: Callable[[], bool] | None = None) -> tuple[bytes, str, bool]`** *(Z. 475)*
  > Lädt eine HTTP(S)-URL im Stream, prüft Abbruch & optionale SHA-256-Prüfsumme.
  > Liefert (bytes, actual_sha256_hex, sha256_was_verified).
- **`download_resource(spec: ResourceSpec, *, user_data_dir: Path | None = None, custom_urls: dict[str, str] | None = None, custom_hashes: dict[str, str] | None = None, timeout: int = DEFAULT_TIMEOUT, progress_cb: Callable[[int, int, str], None] | None = None, cancel_check: Callable[[], bool] | None = None) -> DownloadResult`** *(Z. 614)*
  > Lädt alle Teile einer ResourceSpec herunter, prüft SHA-256 & Inhalt, entpackt sicher
  > und schreibt atomar ins Zielverzeichnis (%APPDATA%\SchreibmaschinePY\<subdir>).
- **`download_custom_csl(url: str, *, filename: str = '', expected_sha256: str = '', user_data_dir: Path | None = None, timeout: int = DEFAULT_TIMEOUT, progress_cb: Callable[[int, int, str], None] | None = None, cancel_check: Callable[[], bool] | None = None) -> DownloadResult`** *(Z. 679)*
  > Lädt eine beliebige .csl-Direkt-URL ins Benutzer-CSL-Verzeichnis (inkl. XML- & optionalem SHA-256-Check).

---

## `core/exporter.py`

### Klassen

#### `class ExportOptions` *(dataclass)* *(Z. 161)*

Konfiguration für einen einzelnen Export-Lauf.

- **Felder:** `format_key: str`, `output_path: Path`, `title: str`, `subtitle: str`, `author: str`, `imprint: str`, `lang: str`, `paper: str`, `columns: int`, `font_size: float`, `margin_inside: float`, `margin_outside: float`, `include_frontmatter: bool | None`, `include_toc: bool`, `toc_depth: int`, `template_path: Path | None`, `sender_name: str`, `sender_address: str`, `sender_contact: str`, `recipient: str`, `subject: str`, `letter_date: str`, `reference: str`, `footer_text: str`, `logo_path: Path | None`, `fold_marks: bool`, `cover_path: Path | None`, `css_path: Path | None`, `resource_dir: Path | None`, `extra_meta: dict[str, str]`, `typst_extra_inputs: dict[str, str]`, `extra_typst_files: list[Path]`, `typst_imports: list[str]`, `extra_css: list[str]`, `extra_lua_filters: list[Path]`, `bibliography_path: Path | None`, `csl_path: Path | None`, `auto_csl: bool`, `citeproc: bool`, `include_bibliography: bool`

#### `class TypstErrorLocation` *(dataclass)* *(Z. 212)*

Strukturierte Ortsangabe für einen Typst-Kompilierungsfehler.

- **Felder:** `source_file: str`, `typst_line: int`, `typst_col: int`, `message: str`, `is_template_error: bool`, `typst_snippet: str`, `djot_line: int | None`, `matched_text: str`, `chapter_index: int | None`, `chapter_title: str`, `chapter_path: Path | None`

#### `class ExportError(RuntimeError)` *(Z. 228)*

Wird geworfen, wenn Pandoc oder Typst einen Fehler meldet.

- **`__init__(self, message: str, *, location: TypstErrorLocation | None = None)`**

#### `class ImportMediaResult` *(dataclass)* *(Z. 668)*

Ergebnis eines Dokument-Imports inkl. extrahierter Medien (noch nicht auf Platte geschrieben).

- **Felder:** `djot_text: str`, `media_files: dict[str, bytes]`

#### `class Exporter` *(Z. 840)*

Zentrale Export- und Import-Engine für Pandoc & Typst.

- **`__init__(self, settings: AppSettings, plugin_manager = None)`**
- **`pandoc_exe(self) -> str`**
- **`typst_exe(self) -> str`**
- **`_resolve_resource_dir(opt: ExportOptions) -> Path | None`**
  > Ermittelt das Basisverzeichnis für relative Medienpfade (z. B. bilder/).
- **`_append_citation_args(self, cmd: list[str], opt: ExportOptions, tmp_dir: Path | None = None) -> None`**
  > Aktiviert Bildunterschriften/Ausrichtung, Plugin-Lua-Filter sowie [@key]-Zitate (--citeproc).
- **`collect_project_chapters(project: BookProject) -> list[tuple[str, str]]`**
  > Liest alle Kapitel eines Projekts als [(Titel, Djot-Text), ...] ein.
- **`collect_project_chapter_paths(project: BookProject) -> list[Path]`**
  > Liefert die aufgelösten Dateipfade der Projektkapitel in derselben Reihenfolge wie collect_project_chapters.
- **`merge_chapters_djot(chapters: list[tuple[str, str]]) -> str`**
- **`export_djot(self, djot_text: str, options: ExportOptions, chapters: list[tuple[str, str]] | None = None, chapter_paths: list[Path | None] | None = None) -> Path`**
- **`import_file_with_media(self, source_path: Path) -> ImportMediaResult`**
  > Importiert .docx, .odt, .html oder .md via Pandoc nach Djot und sammelt eingebettete Bilder sauber ein.
  >
  > Alle Bildpfade im zurückgegebenen Djot zeigen portabel auf 'bilder/<dateiname>'.
  > Die zugehörigen Bilddaten liegen als Bytes in ImportMediaResult.media_files und werden
  > erst bei tatsächlicher Übernahme ins Zielverzeichnis geschrieben.
- **`import_file_to_djot(self, source_path: Path, target_media_dir: Path | None = None) -> str`**
  > Importiert .docx, .odt, .html oder .md über Pandoc sauber nach Djot (ohne Style-Ballast).
- **`html_to_djot(self, html_snippet: str) -> str`**
  > Wandelt HTML aus der Zwischenablage sauber in Djot um (entfernt CSS-, Div- & Span-Ballast).

### Funktionen

- **`resolve_lua_filter(filename: str) -> Path`** *(Z. 32)*
  > Löst einen Pandoc-Lua-Filter Nuitka-sicher aus assets/lua/ auf.
- **`is_helper_typst_file(filename: str) -> bool`** *(Z. 67)*
  > Prüft, ob eine .typ-Datei ein internes Hilfsmodul statt einer Hauptvorlage ist.
- **`get_user_typst_templates_dir() -> Path`** *(Z. 75)*
  > Liefert das Benutzer-/Portable-Verzeichnis für eigene Typst-Vorlagen.
- **`list_available_typst_templates(prefix: str = '') -> list[Path]`** *(Z. 82)*
  > Listet alle nutzbaren Typst-Hauptvorlagen aus Benutzer-templates/ und assets/templates/ (ohne Hilfsmodule).
- **`list_available_csl_files(project_root: Path | None = None) -> list[tuple[str, Path]]`** *(Z. 102)*
  > Listet verfügbare .csl-Dateien auf (Projektordner vor Benutzer-csl vor assets/csl vor assets/templates).
- **`resolve_csl_path(csl_ref: str, project_root: Path | None = None) -> Path | None`** *(Z. 135)*
  > Löst einen CSL-Dateinamen oder Pfad (z. B. aus projekt.yaml) zu einer echten Datei auf.
- **`parse_typst_error_location(stderr: str) -> tuple[str, int, int, str] | None`** *(Z. 264)*
  > Extrahiert (Dateiname, Zeile, Spalte, Kurztext) aus einer Typst-Fehlermeldung.
- **`_extract_probe_tokens(typst_line_text: str) -> list[str]`** *(Z. 280)*
  > Gewinnt saubere Such-Tokens (Wörter/Pfade/Zitate) aus einer Typst-Codezeile.
- **`locate_typst_error_in_djot(content_typ_text: str, typst_line: int, djot_source: str, *, summary_msg: str = '', chapters: list[tuple[str, str]] | None = None, chapter_paths: list[Path | None] | None = None) -> tuple[int | None, str, int | None, str, Path | None]`** *(Z. 386)*
  > Ordnet eine Zeilennummer in content.typ der wahrscheinlichsten Stelle im .dj-Manuskript zu.
  >
  > Liefert (djot_line_1based, matched_text, chapter_index, chapter_title, chapter_path).
- **`_run_cmd(cmd: list[str], cwd: Path | None = None, input_text: str | None = None) -> str`** *(Z. 463)*
  > Führt ein externes CLI-Werkzeug sauber (unter Windows ohne Konsolenfenster) aus.
- **`_localize_typst_remote_images(content_typ: Path, tmp_dir: Path) -> None`** *(Z. 520)*
  > Lädt http(s)-Bilder in content.typ lokal in tmp_dir herunter (Typst blockt Netzwerkzugriff).
- **`_localize_typst_local_images(content_typ: Path, tmp_dir: Path, res_dir: Path | None) -> None`** *(Z. 574)*
  > Kopiert lokale Bilder außerhalb von tmp_dir (z. B. absolute Pfade oder ../...) in den Typst-Root.
  >
  > Verhindert Typst-Fehler vom Typ 'access denied: cannot read outside of root',
  > ohne das eigentliche .dj-Manuskript zu verändern.
- **`save_imported_media(djot_text: str, media_files: dict[str, bytes], target_base_dir: Path) -> tuple[str, int]`** *(Z. 675)*
  > Speichert importierte Medien kollisionsfrei nach <target_base_dir>/bilder/ und aktualisiert Pfade im Djot.
  >
  > Liefert (aktualisierter_djot_text, anzahl_gespeicherter_oder_wiederverwendeter_bilder).
- **`_prepend_typst_imports(content_typ: Path, imports: list[str], tmp_dir: Path) -> None`** *(Z. 720)*
  > Schreibt angeforderte Typst-Modul-Imports (#import "<modul>.typ": *) an den Kopf von content.typ.
- **`_register_icml_custom_styles(icml_path: Path) -> None`** *(Z. 754)*
  > Trägt eigene Div-Absatzformate (ParagraphStyle/...) sauber in <RootParagraphStyleGroup> der ICML ein.
- **`_normalize_djot_dim_attrs(text: str) -> str`** *(Z. 791)*
  > Normalisiert Bild-Maßangaben in Djot-Attributblöcken ({...}) für Pandoc & Typst.
  >
  > * Wandelt deutsche Dezimalkommas in Punkte um (z. B. ``5,5cm`` -> ``5.5cm``).
  > * Setzt Werte mit Punkt oder Prozent in Anführungszeichen (``width="5.5cm"``,
  >   ``width="80%"``), da Djot in unquotierten Attributwerten nur ``[A-Za-z0-9_:-]``
  >   erlaubt (sonst wird z. B. ``width=5.5cm`` als ``width="5"`` + Klasse ``.5cm`` gelesen).
  > * Lässt Codeblöcke, Inline-Code und ``{% ... %}``-Kommentare unangetastet.
- **`_prefix_chapter_footnotes(body: str, prefix: str) -> str`** *(Z. 832)*
  > Macht Fußnoten-Labels ([^1], [^1]:) pro Kapitel eindeutig, damit sie beim Projekt-Export nicht kollidieren.

---

## `core/i18n.py`

### Klassen

#### `class I18nManager` *(Z. 11)*

Schlanke JSON-Übersetzungsverwaltung mit automatischem Fallback auf Deutsch.

- **`__init__(self, i18n_dir: Path | None = None, language: str = 'de')`**
- **`reload(self) -> None`**
- **`available_languages(self) -> list[tuple[str, str]]`**
  > Gibt [(code, anzeigename), ...] zurück.
- **`set_language(self, language: str) -> None`**
- **`tr(self, key: str, **kwargs) -> str`**

### Funktionen

- **`init_i18n(language: str = 'de') -> I18nManager`** *(Z. 78)*
- **`set_language(language: str) -> None`** *(Z. 84)*
- **`available_languages() -> list[tuple[str, str]]`** *(Z. 88)*
- **`tr(key: str, **kwargs) -> str`** *(Z. 92)*

---

## `core/import_pipeline.py`

Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) für TaxoLang (.taxo) & Cooklang (.cook).

Architektur (Spec 005, Phase 4):
1. Extraktion: Externe MIT-Binaries (`taxolang.exe` / `taxo.exe`, `cook2json.exe`)
   werden per `subprocess.run(..., creationflags=CREATE_NO_WINDOW)` aufgerufen und
   liefern strukturiertes JSON auf `stdout`.
2. Aufbereitung (Python):
   - TaxoLang: Aufbereitung von `meta`, `sections`, `aliases`, `attributes`, `relations`.
   - Cooklang: Portionsskalierung, Einheiten-Vereinheitlichung sowie optionaler Abgleich
     gegen einen Warenkunde-JSON-Index (inkl. normalisiertem Alias-/Synonym-Matching).
3. Rendering (Jinja2):
   - Rendert das aufbereitete JSON über Templates aus `assets/import_templates/<format>/`
     mit Vorrang für Benutzer-Vorlagen aus `get_user_data_dir() / "import_templates/<format>/"`.

### Klassen

#### `class ImportPipelineError(RuntimeError)` *(Z. 95)*

Fehler bei der JSON-Extraktion, Aufbereitung oder dem Template-Rendering.


#### `class TemplateEntry` *(dataclass)* *(Z. 100)*

- **Felder:** `name: str`, `path: Path`, `is_user_override: bool`

#### `class WarenkundeIndex` *(Z. 1089)*

Schneller Synonym-/Alias-Index aus TaxoLang-Warenkunde-JSON-Daten.

- **`__init__(self, entries: list[dict[str, Any]] | None = None)`**
- **`add_entry(self, entry: dict[str, Any]) -> None`**
- **`from_json_file(cls, json_path: Path) -> 'WarenkundeIndex'`**
- **`from_taxolang_source(cls, source_path: Path, *, profile_spec: str | Path | None = None, binary_path: Path | None = None, force_cli: bool = False) -> 'WarenkundeIndex'`**
  > Lädt den Warenkunde-Index aus einer JSON-Datei oder direkt aus einem TaxoLang-Ordner.
- **`match(self, ingredient_name: str) -> dict[str, Any] | None`**

### Funktionen

- **`get_user_bin_dir() -> Path`** *(Z. 106)*
- **`get_user_import_templates_dir() -> Path`** *(Z. 110)*
- **`resolve_import_binary(tool_key: str) -> Path | None`** *(Z. 117)*
  > Sucht das passende MIT-CLI-Binary für `'taxolang'` oder `'cooklang'`.
- **`extract_taxolang_json(taxo_path: Path, *, profile_path: Path | None = None, profile_spec: str | Path | None = None, binary_path: Path | None = None, force_cli: bool = False) -> dict[str, Any]`** *(Z. 184)*
  > Parst eine `.taxo`-, `.taxo.list`- oder `.taxo.inv`-Datei (PyO3 bevorzugt, CLI-Fallback).
- **`extract_taxolang_collection(folder_path: Path, *, profile_spec: str | Path | None = None, binary_path: Path | None = None, force_cli: bool = False) -> dict[str, Any]`** *(Z. 205)*
  > Parst einen kompletten TaxoLang-Sammlungsordner rekursiv (`{"profile": ..., "documents": [...]}`).
- **`extract_taxolang_tree(folder_path: Path, *, profile_spec: str | Path | None = None, binary_path: Path | None = None, force_cli: bool = False) -> dict[str, Any]`** *(Z. 224)*
  > Erzeugt den redundanzfreien Stammbaum-Graph (`roots`, `nodes`, `cycles`) eines Ordners.
- **`extract_taxolang_mermaid(folder_path: Path, *, profile_spec: str | Path | None = None, binary_path: Path | None = None, force_cli: bool = False) -> str`** *(Z. 243)*
  > Rendert den Stammbaum eines Ordners als Mermaid-Flussdiagramm (`flowchart TD`).
- **`check_taxolang_directory(folder_path: Path, *, profile_spec: str | Path | None = None, binary_path: Path | None = None, force_cli: bool = False) -> dict[str, Any]`** *(Z. 262)*
  > Validiert einen TaxoLang-Sammlungsordner inkl. `.taxo.list` und `.taxo.inv`.
- **`extract_cooklang_json(cook_path: Path, *, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 281)*
  > Parst eine `.cook`-Datei über `cook2json.exe` und liefert das JSON-Dict.
- **`is_taxolang_list_data(data: Any) -> bool`** *(Z. 434)*
  > Prüft, ob ein TaxoLang-JSON ein Nebenformat (`.taxo.list` oder `.taxo.inv`) ist.
- **`prepare_taxolang_list_context(data: dict[str, Any], *, source_name: str = '') -> dict[str, Any]`** *(Z. 439)*
  > Bereitet ein `.taxo.list`- oder `.taxo.inv`-JSON für Djot-Jinja2-Templates auf.
- **`prepare_taxolang_context(data: dict[str, Any], *, source_name: str = '') -> dict[str, Any]`** *(Z. 589)*
  > Bereitet rohes TaxoLang-JSON komfortabel für Djot-Jinja2-Templates auf.
- **`render_tree_djot_list(tree_graph: dict[str, Any] | None, *, doc_titles: dict[str, str] | None = None) -> list[str]`** *(Z. 668)*
  > Wandelt einen TaxoLang-Graph (`roots`, `nodes`, `cycles`) in eine verschachtelte Djot-Liste um.
- **`prepare_taxolang_collection_context(collection_data: dict[str, Any], *, source_name: str = '', tree_graph: dict[str, Any] | None = None, mermaid: str = '', sort_mode: str = 'alpha', tree_overview: str = 'none', check_report: dict[str, Any] | None = None) -> dict[str, Any]`** *(Z. 719)*
  > Bereitet ein TaxoLang-Sammlungs-JSON (`taxo parse <ordner>`) für Sammlungs-Vorlagen auf.
- **`suggest_taxolang_template(source_path: Path, *, data: dict[str, Any] | None = None, profile_spec: str | Path | None = None, available_templates: list[str] | None = None) -> str`** *(Z. 807)*
  > Empfiehlt eine passende Jinja2-Importvorlage anhand von Quelle, JSON-Typ und Profil.
- **`normalize_unit(unit: str | None) -> str`** *(Z. 911)*
  > Vereinheitlicht gängige Koch-Einheiten (z. B. `tbsp` → `EL`, `gramm` → `g`).
- **`parse_quantity(value: Any) -> float | None`** *(Z. 919)*
  > Parst Zahlen, Dezimal-Strings (`1,5` / `1.5`) und Brüche (`1/2`, `1 1/2`) zu float.
- **`format_quantity(value: float | None, *, decimal_comma: bool = True) -> str`** *(Z. 941)*
  > Formatiert skalierte Mengen sauber ohne Floating-Point-Artefakte.
- **`extract_base_servings(metadata: dict[str, Any]) -> float | None`** *(Z. 952)*
  > Liest die Ausgangs-Portionenzahl aus Cooklang-Metadaten (`servings` / `portionen`).
- **`scale_cooklang_recipe(data: dict[str, Any], *, target_servings: float | None = None, scale_factor: float | None = None, normalize_units: bool = True, source_name: str = '') -> dict[str, Any]`** *(Z. 993)*
  > Skaliert ein Cooklang-JSON-Rezept auf Wunschportionen und vereinheitlicht Einheiten.
- **`normalize_term(term: str) -> str`** *(Z. 1072)*
  > Normalisiert einen Zutatennamen für fehlertolerantes Alias-/Synonym-Matching.
- **`enrich_cooklang_with_warenkunde(recipe: dict[str, Any], index: WarenkundeIndex | None) -> dict[str, Any]`** *(Z. 1212)*
  > Gleicht alle Zutaten gegen den Warenkunde-Index ab und hängt Treffer an.
- **`list_import_templates(fmt: str, *, builtin_dir: Path | None = None, user_dir: Path | None = None) -> list[TemplateEntry]`** *(Z. 1244)*
  > Listet alle Jinja2-Templates für `'taxolang'` oder `'cooklang'` (User-Overrides gewinnen).
- **`escape_djot_inline(value: Any) -> str`** *(Z. 1269)*
  > Escapet Djot-Steuerzeichen (z. B. '*' bei Rote-Liste-Status '*') in rohen Datenwerten.
- **`escape_djot_table_cell(value: Any) -> str`** *(Z. 1275)*
  > Escapet Djot-Steuerzeichen inkl. Pipe (`|`) und Zeilenumbrüche für Djot-Tabellenzellen.
- **`render_import_template(fmt: str, template_name: str, context: dict[str, Any], *, builtin_dir: Path | None = None, user_dir: Path | None = None) -> str`** *(Z. 1282)*
  > Rendert den aufbereiteten JSON-Kontext per Jinja2 zu sauberem Djot.

---

## `core/lexicon.py`

### Klassen

#### `class LexiconEntry` *(dataclass)* *(Z. 26)*

Ein einzelner Eintrag im Projektlexikon (Figur, Ort, Epoche, Fachbegriff, …).

- **Felder:** `term: str`, `category: str`, `aliases: list[str]`, `description: str`, `notes: str`, `in_glossary: bool`
- **`matches(self, query: str, category_filter: str = '') -> bool`**
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: dict[str, Any]) -> LexiconEntry | None`**

#### `class ProjectLexicon` *(Z. 85)*

Lädt und speichert lexikon.yaml (inkl. eigener Projekt-Kategorien) und generiert Djot-Glossare.

- **`__init__(self, path: Path | None = None, entries: list[LexiconEntry] | None = None, categories: list[str] | None = None)`**
- **`_sync_entry_categories(self) -> None`**
  > Stellt sicher, dass jede in Einträgen genutzte Kategorie in self.categories vorkommt.
- **`load(cls, path: Path) -> ProjectLexicon`**
- **`save(self) -> None`**
- **`set_categories(self, categories: list[str]) -> None`**
- **`ensure_category(self, category: str) -> str`**
- **`upsert(self, entry: LexiconEntry, old_term: str | None = None) -> None`**
- **`remove(self, term: str) -> None`**
- **`all_terms(self) -> list[str]`**
  > Liefert alle Begriffe, Namen, Einzelwörter und Aliase für Ghostwriter & Rechtschreibung.
- **`render_glossary_djot(self, heading: str = 'Glossar', category_filter: str = '', group_by_category: bool = False) -> str`**
  > Erzeugt eine Djot-Definitionsliste (wahlweise A–Z oder nach Kategorien gruppiert).

---

## `core/mermaid_svg.py`

Offline-Mermaid-zu-SVG-Renderer (`core/mermaid_svg.py`, reine Python-Standardbibliothek).

Erzeugt reines SVG 1.1 ohne `<foreignObject>` — dadurch 100 % kompatibel mit:
- Typst (`usvg`-SVG-Renderer im PDF-Export),
- QtSvg (`QSvgWidget` für die Live-Vorschau im Dialog),
- HTML5 / ePub / DOCX / ODT.

Unterstützte Mermaid-Diagrammtypen (100 % offline, ohne Node.js/Browser):
- `flowchart` / `graph` (`TD`, `TB`, `BT`, `LR`, `RL`) inkl. Subgraphs, Knotenformen,
  Kantenlabels und TaxoLang-Stammbäumen
- `sequenceDiagram` (Akteure, Lebenslinien, Nachrichtenpfeile, Notizen)
- `mindmap` (eingerückte Baumstruktur)
- `timeline` (Abschnitte, Zeitpunkte & Ereignisse)

### Klassen

#### `class _FlowNode` *(dataclass)* *(Z. 232)*

- **Felder:** `node_id: str`, `label: str`, `shape: str`, `subgraph: str`, `order: int`, `x: float`, `y: float`, `w: float`, `h: float`

#### `class _FlowEdge` *(dataclass)* *(Z. 245)*

- **Felder:** `src: str`, `dst: str`, `label: str`, `style: str`, `arrow: bool`, `bidir: bool`

#### `class _Subgraph` *(dataclass)* *(Z. 255)*

- **Felder:** `sg_id: str`, `title: str`, `nodes: list[str]`

#### `class _SeqParticipant` *(dataclass)* *(Z. 839)*

- **Felder:** `pid: str`, `label: str`, `is_actor: bool`

#### `class _SeqEvent` *(dataclass)* *(Z. 846)*

- **Felder:** `kind: str`, `src: str`, `dst: str`, `text: str`, `dashed: bool`, `open_arrow: bool`, `note_pos: str`

#### `class _MindNode` *(dataclass)* *(Z. 1060)*

- **Felder:** `label: str`, `depth: int`, `children: list[_MindNode]`, `x: float`, `y: float`, `w: float`, `h: float`

### Funktionen

- **`detect_diagram_type(source: str) -> str`** *(Z. 190)*
- **`inspect_mermaid(source: str) -> tuple[str, int, str]`** *(Z. 207)*
  > Liefert (Typ-Bezeichnung, Elementanzahl, Kurzbeschreibung) für Kapseln & Tooltips.
- **`render_mermaid_to_svg(source: str, *, theme_preset: str = 'print') -> tuple[str | None, str | None]`** *(Z. 1332)*
  > Rendert Mermaid-Quelltext 100 % offline in reines SVG 1.1 (ohne <foreignObject>).
  >
  > Returns:
  >     ``(svg_xml, warning)`` — bei nicht eingebautem Diagrammtyp wird ``(None, hinweis)``
  >     zurückgegeben, damit das Plugin optional auf einen Sidecar (z. B. ``mmdc``)
  >     ausweichen oder einen sauberen Fallback anzeigen kann.

---

## `core/pagination.py`

### Klassen

#### `class PageProfile` *(dataclass)* *(Z. 7)*

Konfiguration für Normseiten- oder DIN-5008-Brief-Berechnung.

- **Felder:** `mode: str`, `chars_per_page: int`, `letter_first_page_chars: int`, `letter_follow_page_chars: int`
- **`first_limit(self) -> int`**
- **`follow_limit(self) -> int`**

#### `class PaginationStats` *(dataclass)* *(Z. 27)*

Ergebnis der Live-Seitenberechnung für Editor und Statusleiste.

- **Felder:** `total_chars: int`, `total_pages: int`, `current_page: int`, `exact_pages: float`, `break_offsets: list[tuple[int, int]]`, `mode: str`

### Funktionen

- **`compute_pagination(text: str, cursor_pos: int, profile: PageProfile) -> PaginationStats`** *(Z. 38)*
  > Berechnet Seitenumbrüche, aktuelle Seite und exakte Normseiten-Zahl.

---

## `core/plugins.py`

### Klassen

#### `class _BackgroundWorker(QThread)` *(Z. 63)*

Zentraler Hintergrund-Thread für Plugin-Aufgaben (Netzwerk, CLI-Tools, KI).

- **`__init__(self, fn: Callable[[], Any], parent = None) -> None`**
- **`run(self) -> None`**

#### `class PluginCommand` *(dataclass)* *(Z. 82)*

- **Felder:** `plugin_id: str`, `title: str`, `callback: Callable[[], Any]`, `shortcut: str`, `keywords: str`, `menu_label: str | None`, `category: str`

#### `class PluginInfo` *(dataclass)* *(Z. 93)*

- **Felder:** `plugin_id: str`, `name: str`, `version: str`, `description: str`, `category: str`, `admin_only: bool`, `modes: list[str]`, `path: Path | None`, `error: str | None`, `enabled: bool`, `hidden_reason: str`

#### `class AppContext` *(Z. 107)*

Offizielle Schnittstelle (API v2.1), die jedes Plugin in register(ctx) erhält.

- **`__init__(self, manager: PluginManager, plugin_id: str, category: str = 'Sonstiges')`**
- **`window(self)`**
- **`editor(self)`**
- **`analyzer(self)`**
  > Liefert den DocumentAnalyzer des Editors (oder None).
- **`project(self)`**
- **`current_doc(self)`**
- **`theme(self)`**
  > Liefert das aktuell aktive Theme-Objekt.
- **`is_admin(self) -> bool`**
  > True zuhause (unverwaltet) oder im Büro mit --admin; False im gesperrten Büro-Normalbetrieb.
- **`app_mode(self) -> str`**
  > Aktiver Anwendungsmodus: 'publication' oder 'office'.
- **`data_dir(self) -> Path`**
  > Beschreibbarer Datenordner für größere Plugin-Daten (z. B. Modelle, Caches).
- **`bib_path(self) -> Path | None`**
- **`lexicon(self)`**
- **`timeline(self)`**
  > Liefert die ProjectTimeline (zeitschiene.yaml) des aktuellen Projekts, falls offen.
- **`regex_store(self)`**
  > Liefert den gemeinsamen Regex-Verlauf & Favoriten-Speicher (regex_patterns.json).
- **`add_command(self, title: str, callback: Callable[[], Any], shortcut: str = '', keywords: str = '', menu_label: str | None = None, category: str | None = None) -> None`**
  > Registriert einen Befehl für Plugins-Menü, Befehlspalette (Strg+P) und optional Shortcut.
- **`get_all_commands(self) -> list[dict[str, str]]`**
  > Liefert alle Kern- und Plugin-Befehle inkl. Shortcuts (z. B. für Shortcut-Spickzettel).
- **`add_context_menu_hook(self, hook_fn: Callable[[Any, Any], None]) -> None`**
  > Hängt eine Funktion hook_fn(menu, editor) ins Rechtsklick-Menü des Editors ein.
- **`on(self, event_name: str, callback: Callable[..., Any]) -> None`**
  > Abonniert App-Events: on_project_opened, on_document_opened, on_document_saved,
  > on_text_changed_debounced, on_export_options, on_after_export, on_theme_changed.
- **`emit(self, event_name: str, *args: Any, **kwargs: Any) -> None`**
  > Sendet ein Event über den Plugin-Event-Bus (auch für eigene Plugin-Events).
- **`register_service(self, name: str, service: Any) -> None`**
  > Registriert einen benannten Service für andere Plugins (z. B. 'warenkunde').
- **`get_service(self, name: str, default: Any = None) -> Any`**
  > Liefert einen von einem anderen Plugin registrierten Service oder default.
- **`on_unload(self, callback: Callable[[], Any]) -> None`**
  > Registriert eine Aufräumfunktion (wird beim Deaktivieren/Neuladen und Beenden aufgerufen).
- **`register_theme(self, theme) -> None`**
  > Registriert ein zusätzliches Theme-Objekt und aktualisiert die Theme-Auswahl.
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None`**
  > Registriert eine eigene 60-FPS-Zeichenroutine für theme.typebar_style (z. B. 'daisywheel').
- **`register_desk_renderer(self, draw_fn: Callable[..., Any]) -> None`**
  > Registriert einen Zeichen-Hook auf dem Schreibtisch unter Papierblatt & Schatten (Spec 008).
- **`register_paper_renderer(self, draw_fn: Callable[..., Any]) -> None`**
  > Registriert einen Zeichen-Hook auf dem Papierblatt unter dem Text (Spec 008).
- **`register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None`**
  > Registriert einen Bearbeitungs-Handler für Djot-Elemente ('image', 'citation', 'footnote', ...).
- **`register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None`**
  > Registriert einen Hover-Tooltip-Provider (liefert HTML/Text) für ein Djot-Element (z. B. 'citation', 'div:rezept').
- **`register_capsule_provider(self, div_class: str, *, label_fn: Callable[[str, Any], tuple[str, str]] | None = None, icon: str = '◆') -> None`**
  > Registriert eine ::: <div_class>-Klasse für automatisches Kapsel-Folding im Editor (z. B. 'einblendung', 'rezept').
- **`register_ruler_action(self, action_id: str, label: str, callback: Callable[[], Any], *, title: str = '', tooltip: str = '', is_active: Callable[[], bool] | None = None, category: str | None = None) -> None`**
  > Registriert eine frei belegbare Aktion für die runden End-Knöpfe am Zeilenlineal (Spec 007).
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None`**
  > Wandelt Plugin-Blöcke (z. B. ::: rezept) vor Pandoc in Djot oder Raw-Typst um.
- **`register_export_dialog_hook(self, hook_id: str, factory: Callable[[Any], dict[str, Any] | None], formats: tuple[str, ...] | list[str] | None = None) -> None`**
  > Klinkt eine kompakte optionale Nachbearbeitungs-Zeile in den Schnellstart-Tab des Export-Dialogs ein.
  > `factory(dialog)` liefert ein Dict mit `widget` sowie optionalen Callbacks:
  > `on_format_changed(fmt_key)`, `apply_to_options(options)`,
  > `post_export(result_path, fmt_key, options) -> tuple[Path | None, str] | None`.
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None`**
  > Bereinigt oder transformiert Djot-Text direkt nach Import oder bereinigtem Einfügen.
- **`register_metadata_schema(self, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
  > Registriert ein Zusatz-Metadaten-Schema für den YAML-Kopf im linken Projektpanel.
- **`add_bib_entry(self, entry_type: str, key: str, fields: dict[str, str], bib_path: Path | None = None) -> tuple[bool, str]`**
  > Schreibt einen BibTeX-Eintrag dublettensicher in literatur.bib.
- **`register_view_mode(self, mode_id: str, label: str, widget, shortcut: str = '', on_activate: Callable[[], Any] | None = None) -> None`**
  > Registriert eine alternative Hauptansicht im mittleren QStackedWidget (z. B. Papier-Vorschau).
- **`switch_view_mode(self, mode_id: str = 'editor') -> None`**
  > Wechselt die mittlere Hauptansicht (z. B. zurück auf 'editor' oder auf ein Plugin-View).
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
  > Fügt einen eigenen Tab links ('left') oder rechts ('right') ein (wird beim Neuladen abgeräumt).
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str = '')`**
  > Hängt einen Button an ein Seitenpanel ('notes', 'tools', 'view', 'project') und räumt ihn sauber ab.
- **`add_status_widget(self, widget) -> None`**
  > Fügt ein dauerhaftes Widget in die Statusleiste ein (wird beim Neuladen abgeräumt).
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> _BackgroundWorker`**
  > Führt fn() in einem sicheren QThread aus und liefert das Ergebnis an den UI-Thread zurück.
- **`render_typst(self, template: str | Path, output_pdf: str | Path, *, inputs: dict[str, Any] | None = None, data: dict[str, Any] | None = None, root_dir: str | Path | None = None, font_paths: list[Path] | None = None, cwd: str | Path | None = None)`**
  > Kompiliert eine Typst-Vorlage (optional mit JSON-Daten) über den konfigurierten Typst-Pfad.
- **`get_text(self) -> str`**
- **`get_selection(self) -> str`**
- **`insert_text(self, text: str) -> None`**
- **`replace_selection(self, text: str) -> None`**
- **`set_highlights(self, ranges: list[tuple[int, int]], color: str = '#F3E5AB') -> None`**
  > Hebt Textbereiche [(start, length), ...] farbig im Editor hervor.
- **`clear_highlights(self) -> None`**
- **`add_completer_words(self, words: list[str] | set[str]) -> None`**
  > Fügt dem Ghostwriter-Completer zusätzliche Vorschlagswörter hinzu.
- **`show_status(self, message: str, timeout_ms: int = 3500) -> None`**
- **`load_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]`**
  > Lädt globale Plugin-Einstellungen aus <user_data_dir>/plugin_configs/.
- **`save_config(self, data: dict[str, Any]) -> None`**
  > Speichert globale Plugin-Einstellungen als JSON im Benutzerordner.
- **`load_project_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]`**
  > Lädt projektbezogene Plugin-Daten unter plugins.<plugin_id> aus projekt.yaml.
- **`save_project_config(self, data: dict[str, Any]) -> bool`**
  > Speichert projektbezogene Plugin-Daten unter plugins.<plugin_id> in projekt.yaml.

#### `class PluginManager` *(Z. 618)*

Lädt .py- und .pyc-Plugins (API v2.1), verwaltet Kategorien, Pinning, Hooks & Rechte.

- **`__init__(self, window, is_admin: bool = True, app_mode: str = 'publication')`**
- **`run_unload_hooks(self) -> None`**
  > Führt alle registrierten on_unload-Callbacks sicher aus.
- **`clear_loaded(self) -> None`**
  > Entfernt alle geladenen Plugin-Befehle, Shortcuts, Events, Views, Tabs, Buttons & Hooks.
- **`register_command(self, cmd: PluginCommand) -> None`**
- **`register_event(self, event_name: str, callback: Callable[..., Any]) -> None`**
- **`register_unload_hook(self, callback: Callable[[], Any]) -> None`**
- **`register_theme(self, theme) -> None`**
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None`**
- **`register_desk_renderer(self, draw_fn: Callable[..., Any]) -> None`**
- **`register_paper_renderer(self, draw_fn: Callable[..., Any]) -> None`**
- **`register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None`**
- **`register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None`**
- **`register_capsule_provider(self, div_class: str, *, label_fn: Callable[[str, Any], tuple[str, str]] | None = None, icon: str = '◆') -> None`**
- **`register_ruler_action(self, *, plugin_id: str, action_id: str, label: str, callback: Callable[[], Any], title: str = '', tooltip: str = '', is_active: Callable[[], bool] | None = None, category: str = 'Plugins') -> None`**
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None`**
- **`register_export_dialog_hook(self, hook_id: str, factory: Callable[[Any], dict[str, Any] | None], formats: tuple[str, ...] | list[str] | None = None, plugin_id: str = '') -> None`**
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None`**
- **`run_export_preprocessors(self, djot_text: str, options: Any) -> str`**
  > Führt alle registrierten Export-Preprocessoren nach Priorität aus.
- **`run_import_postprocessors(self, djot_text: str, source_kind: str = 'import') -> str`**
  > Führt alle registrierten Import-Postprocessoren nach Priorität aus.
- **`register_metadata_schema(self, plugin_id: str, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
- **`register_view_mode(self, plugin_id: str, mode_id: str, label: str, widget, shortcut: str = '', on_activate: Callable[[], Any] | None = None, category: str = 'Werkzeuge') -> None`**
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str = '') -> QPushButton | None`**
- **`add_status_widget(self, widget) -> None`**
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> _BackgroundWorker`**
- **`emit(self, event_name: str, *args, **kwargs) -> None`**
- **`register_service(self, name: str, service: Any) -> None`**
- **`get_service(self, name: str, default: Any = None) -> Any`**
- **`load_all(self, disabled_ids: set[str] | list[str] | None = None) -> None`**
  > Scannt alle Plugin-Ordner und lädt alle nicht deaktivierten .py- und .pyc-Plugins.
- **`populate_menu(self, menu, on_manage: Callable[[], Any] | None = None, pinned_ids: list[str] | None = None) -> None`**
  > Füllt das Top-Level-Menü 'Plugins' mit Schnellzugriff (Pinning) und Kategorie-Untermenüs.

### Funktionen

- **`get_plugin_dirs() -> list[Path]`** *(Z. 48)*
  > Liefert alle Plugin-Suchordner (Programmordner + Benutzerordner inkl. Portable-Modus).

---

## `core/project.py`

### Klassen

#### `class ProjectArchiveError(RuntimeError)` *(Z. 38)*

Wird geworfen, wenn ein Projekt-ZIP nicht sicher exportiert oder importiert werden kann.


#### `class BookProject` *(dataclass)* *(Z. 87)*

Verwaltet einen Buchprojekt-Ordner inkl. projekt.yaml, .djpr-Manifest, Reihenfolge und Snapshots.

- **Felder:** `root: Path`, `title: str`, `author: str`, `typography_profile: str`, `autosave_seconds: int`, `max_snapshots: int`, `theme: str`, `export_defaults: dict[str, Any]`, `chapters: list[str]`, `notes: list[str]`
- **`root_dir(self) -> Path`**
- **`config_path(self) -> Path`**
- **`djpr_path(self) -> Path`**
  > Liefert die vorhandene .djpr-Datei oder den Standardpfad für das Projektmanifest.
- **`manuscript_dir(self) -> Path`**
- **`notes_dir(self) -> Path`**
- **`snapshots_dir(self) -> Path`**
- **`write_djpr_manifest(self, filename: str | None = None) -> Path`**
  > Schreibt das menschenlesbare .djpr-Projektmanifest im Projekt-Hauptordner.
- **`create(cls, root: Path, title: str, author: str = '') -> BookProject`**
  > Legt ein neues, sauberes Buchprojekt mit erstem Kapitel, Notizdatei und .djpr-Manifest an.
- **`load(cls, root: Path | str) -> BookProject`**
  > Öffnet ein bestehendes Buchprojekt (Ordner oder .djpr-Datei) und gleicht Dateien ab.
- **`save_config(self) -> None`**
  > Speichert die projekt.yaml und erhält dabei bestehende Zusatzblöcke (z. B. settings, plugins).
- **`sync_files(self) -> None`**
  > Entfernt gelöschte Dateien aus der Liste und nimmt neue .dj-Dateien automatisch auf.
- **`add_file(self, filename: str, is_note: bool = False, title: str | None = None) -> Path`**
  > Legt eine neue Kapitel- oder Notizdatei an und trägt sie in projekt.yaml ein.
- **`get_all_document_paths(self) -> list[Path]`**
- **`get_all_tags(self) -> list[str]`**
  > Sammelt alle im Projekt verwendeten Tags alphabetisch.
- **`create_snapshot(self, file_path: Path, milestone_label: str | None = None) -> Path | None`**
  > Erstellt eine Sicherungskopie im .snapshots/-Ordner.
  > - Ohne milestone_label: rotierender automatischer Puffer (max_snapshots Stück pro Datei).
  > - Mit milestone_label: dauerhafter Meilenstein (wird nicht automatisch gelöscht).

### Funktionen

- **`_slugify_project_name(name: str, fallback: str = 'projekt') -> str`** *(Z. 42)*
  > Erzeugt einen dateisystemsicheren Dateinamen (ohne Endung) aus dem Projekttitel.
- **`resolve_project_root(path: Path | str) -> tuple[Path, Path]`** *(Z. 54)*
  > Löst einen Projektordner, eine .djpr-Manifestdatei oder eine projekt.yaml
  > zu `(project_root, config_path)` auf.
- **`resolve_export_defaults(settings: AppSettings | None, project: BookProject | None = None) -> dict[str, Any]`** *(Z. 344)*
  > Führt die zweistufigen Export-Defaults zusammen:
  > Grundwerte < Globale Defaults (settings.json) < Projekt-Defaults (projekt.yaml).
  > Gibt immer ein vollständiges, validiertes Dictionary zurück.
- **`_is_zip_excluded(rel_path: Path) -> bool`** *(Z. 362)*
  > Prüft, ob ein relativer Projektpfad beim ZIP-Export ausgelassen werden soll.
- **`export_project_zip(project: BookProject, zip_path: Path | str) -> Path`** *(Z. 375)*
  > Packt alle relevanten Projektdateien portabel in ein .zip-Archiv.
  > Schließt .snapshots/, Caches und temporäre Dateien zuverlässig aus.
- **`_validate_zip_member(info: zipfile.ZipInfo, dest_root: Path) -> Path | None`** *(Z. 411)*
  > Validiert einen ZIP-Eintrag streng gegen Zip-Slip, absolute Pfade und Symlinks.
- **`import_project_zip(zip_path: Path | str, target_dir: Path | str, *, allow_overwrite: bool = False) -> Path`** *(Z. 435)*
  > Entpackt ein exportiertes Projekt-ZIP sicher in `target_dir` (mit Zip-Slip- und Konfliktprüfung)
  > und liefert den aufgelösten Projekt-Hauptordner zurück.

---

## `core/regex_store.py`

Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).

Schlankes Standardbibliothek-Modul für persistente Such-/Ersetzungsmuster
(inkl. $1/$2-Gruppen), direkt wiederverwendbar in SchreibmaschinePY,
Kochmaschine, TaxoLang-Editor und Screenmaschine.

Standard-Ablage:
    get_user_data_dir() / "regex_patterns.json" (automatisch Portable-sicher)

### Klassen

#### `class RegexHistoryEntry` *(dataclass)* *(Z. 55)*

Ein automatisch gemerkter Such-/Ersetzungs-Eintrag im Verlauf.

- **Felder:** `find: str`, `replace: str`, `regex: bool`, `case_sensitive: bool`
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexHistoryEntry | None`**

#### `class RegexFavorite` *(dataclass)* *(Z. 87)*

Ein benannter, dauerhaft gespeicherter Such-/Ersetzungs-Favorit.

- **Felder:** `name: str`, `find: str`, `replace: str`, `description: str`, `regex: bool`, `case_sensitive: bool`
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexFavorite | None`**

#### `class RegexPatternStore` *(Z. 125)*

Verwaltet Suchverlauf (max. 20) und benannte Regex-Favoriten als JSON.

- **`__init__(self, path: Path | str | None = None, *, max_history: int = DEFAULT_MAX_HISTORY) -> None`**
- **`load(self) -> RegexPatternStore`**
  > Lädt Verlauf und Favoriten fehlertolerant von der Platte.
- **`save(self) -> Path`**
  > Schreibt den aktuellen Stand als menschenlesbares UTF-8-JSON.
- **`list_history(self) -> list[RegexHistoryEntry]`**
- **`add_history(self, find: str, replace: str = '', *, regex: bool = False, case_sensitive: bool = False) -> RegexHistoryEntry | None`**
  > Merkt ein Muster ganz oben im Verlauf (dublettenfrei, max. `max_history`).
- **`clear_history(self) -> None`**
- **`list_favorites(self) -> list[RegexFavorite]`**
- **`get_favorite(self, name: str) -> RegexFavorite | None`**
- **`upsert_favorite(self, name: str, find: str, replace: str = '', *, description: str = '', regex: bool = True, case_sensitive: bool = False) -> RegexFavorite`**
  > Legt einen benannten Favoriten an oder aktualisiert einen bestehenden (Name case-insensitive).
- **`delete_favorite(self, name: str) -> bool`**
  > Löscht einen benannten Favoriten und gibt True zurück, falls er existierte.

### Funktionen

- **`translate_dollar_replacement(replacement: str) -> str`** *(Z. 28)*
  > Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \1.
- **`default_regex_store_path() -> Path`** *(Z. 40)*
  > Liefert den Portable-sicheren Standardpfad für regex_patterns.json.

---

## `core/settings.py`

### Klassen

#### `class AppSettings` *(dataclass)* *(Z. 372)*

Globale Programmeinstellungen (gespeichert in settings.json).

- **Felder:** `ui_language: str`, `default_project_language: str`, `theme: str`, `theme_user_selected: bool`, `show_menubar: bool`, `justify_preview: bool`, `atmosphere_effects: bool`, `ambience_enabled: bool`, `ambience_volume: float`, `ruler_slots: dict[str, list[str]]`, `tool_paths: dict[str, str]`, `language_dicts: dict[str, str]`, `normseite: dict[str, int]`, `export_defaults: dict[str, Any]`, `recent_glyphs: list[str]`, `recent_files: list[str]`, `recent_projects: list[str]`, `disabled_plugins: list[str]`, `pinned_plugins: list[str]`, `resource_urls: dict[str, str]`, `resource_sha256: dict[str, str]`
- **`add_recent_file(self, path: Path | str, limit: int = 5) -> None`**
  > Merkt eine zuletzt geöffnete Datei (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_file(self, path: Path | str) -> None`**
- **`clear_recent_files(self) -> None`**
- **`add_recent_project(self, path: Path | str, limit: int = 5) -> None`**
  > Merkt einen zuletzt geöffneten Projektordner (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_project(self, path: Path | str) -> None`**
- **`clear_recent_projects(self) -> None`**
- **`auto_detect_missing_tools(self, verify_existing: bool = True) -> bool`**
  > Füllt leere oder defekte Programmpfade automatisch mit funktionierenden Binaries.
  > Bei verify_existing=False (Programmstart) werden bestehende Dateipfade ohne Subprozess akzeptiert.
- **`available_tools(self) -> dict[str, bool]`**
  > Liefert den Verfügbarkeitsstatus aller Export-/Import-Werkzeuge.
- **`to_dict(self) -> dict[str, Any]`**
- **`load(cls, path: Path | None = None, *, today: date | None = None) -> AppSettings`**
- **`save(self, path: Path | None = None) -> None`**

### Funktionen

- **`get_seasonal_default_theme(today: date | None = None) -> str`** *(Z. 37)*
  > Liefert das automatische Standard-Theme für Neuinstallationen ohne eigene Wahl:
  >   - 1. Dezember bis einschließlich 6. Januar: 'christmas'
  >   - 7. Januar bis 30. November: 'steampunk'
- **`normalize_ruler_slots(raw: dict[str, Any] | None) -> dict[str, list[str]]`** *(Z. 49)*
  > Normalisiert die 3+3 Lineal-Endknopf-Slots defensiv auf je genau 3 String-Einträge.
- **`normalize_export_defaults(raw: dict[str, Any] | None, *, partial: bool = False) -> dict[str, Any]`** *(Z. 83)*
  > Normalisiert und validiert ein Export-Defaults-Dictionary defensiv gegen fehlende
  > oder ungültige Werte.
  > - partial=False: liefert immer alle Schlüssel mit sicheren Fallbacks (für settings.json).
  > - partial=True: liefert nur explizit gesetzte, gültige Überschreibungen (für projekt.yaml).
- **`get_app_base_dir() -> Path`** *(Z. 166)*
  > Liefert das Programmverzeichnis – sowohl im Dev-Modus als auch unter Nuitka (--standalone).
- **`get_user_data_dir() -> Path`** *(Z. 173)*
  > Liefert den beschreibbaren Benutzer-Datenordner (%APPDATA%\<APP_NAME>).
  > Liegt eine Datei 'portable.flag' im Programmordner, wird portabel dort gespeichert.
- **`get_default_documents_dir() -> Path`** *(Z. 188)*
  > Liefert den echten Dokumente-Ordner des Benutzers (auch bei verschobenen
  > Windows-Bibliotheken wie D:\Users\...\Dokumente oder OneDrive).
  > Fällt defensiv auf ~/Documents bzw. das Home-Verzeichnis zurück.
- **`_is_working_executable(exe_path: str) -> bool`** *(Z. 242)*
  > Prüft einmalig (gecacht), ob eine ausführbare Datei wirklich startet (--version -> Exit 0).
- **`_iter_tool_candidates(tool_key: str) -> list[str]`** *(Z. 265)*
  > Sammelt alle möglichen Fundorte (kompletter PATH + typische Windows-Installationsordner).
- **`detect_tool_path(tool_key: str) -> str`** *(Z. 310)*
  > Sucht externe Programme (Pandoc, Typst, LaTeX) und überspringt defekte Shims.
- **`is_tool_available(path_str: str) -> bool`** *(Z. 318)*
  > Prüft, ob ein konfigurierter Programmpfad existiert und tatsächlich ausführbar ist.
- **`get_dict_dirs() -> list[Path]`** *(Z. 332)*
  > Liefert alle Suchordner für Hunspell-Wörterbücher (.dic/.aff):
  > zuerst das Benutzerverzeichnis (%APPDATA%\SchreibmaschinePY\dicts),
  > danach assets/dicts im Programmverzeichnis (Nuitka- & Portable-sicher).
- **`list_installed_dicts(dicts_dir: Path | None = None) -> list[str]`** *(Z. 349)*
  > Listet alle vorhandenen Hunspell-Wörterbücher (.dic + .aff) aus Benutzer- und App-Ordner auf.
- **`_norm_path_key(path_str: str) -> str`** *(Z. 362)*
  > Normalisiert einen Pfad für dublettenfreie Vergleiche (unter Windows case-insensitive).

---

## `core/sound.py`

### Klassen

#### `class TypewriterSound` *(Z. 67)*

Spielt Tippgeräusche (mit optionalem Rust-Variations-Pool), Klingel und Theme-Ambience ab.

- **`__init__(self, parent = None, enabled: bool = False)`**
- **`_ensure_key_variations(self, key_path: Path) -> list[Path]`**
  > Generiert (oder liest aus dem Cache) 6 deterministische Tipp-Variationen via `audio_core`.
- **`set_sounds(self, key_path: Path | None = None, bell_path: Path | None = None, *, ambience_preset: str | None = None)`**
  > Schaltet Tipp-, Klingel- und optional Ambience-Sound live um (None = Standard-WAV).
- **`play_key(self)`**
- **`play_return(self)`**
- **`play_bell(self)`**
- **`ambience_enabled(self) -> bool`**
- **`ambience_volume(self) -> float`**
- **`ambience_preset(self) -> str`**
- **`is_ambience_active(self) -> bool`**
  > True, wenn Ambience aktuell tatsächlich hörbar laufen darf.
- **`set_ambience_preset(self, preset: str | None) -> None`**
- **`set_ambience_enabled(self, enabled: bool) -> None`**
- **`set_ambience_volume(self, volume: float) -> None`**
- **`set_atmosphere_allowed(self, allowed: bool) -> None`**
  > Koppelt Ambience an den globalen Ruhe-Schalter 'Atmosphäre-Effekte'.
- **`set_office_mode(self, is_office: bool) -> None`**
  > Deaktiviert Ambience im Büro-Modus (`BriefmaschinePY`) vollständig.
- **`stop(self)`**
  > Stoppt laufende Sound-Effekte und Ambience-Loop sauber (z. B. beim Beenden der App).
- **`_ensure_default_sounds(self)`**
  > Erzeugt beim ersten Start einfache Standard-WAVs, falls keine eigenen vorhanden sind.

### Funktionen

- **`has_audio_core_synth() -> bool`** *(Z. 45)*
  > Prüft, ob das optionale Rust-Modul `audio_core` mit Feature `synth` verfügbar ist.
- **`get_sound_cache_dir() -> Path`** *(Z. 55)*
  > Liefert den beschreibbaren Sound-Cache-Ordner (Benutzer- bzw. Portable-Verzeichnis, Artikel 4).

---

## `core/spellchecker.py`

### Klassen

#### `class SpellChecker` *(Z. 16)*

Kapselt spylls (Hunspell), Sprach-Tags ({lang=...}) und das Projektwörterbuch.

- **`__init__(self, dicts_dir: Path | None = None, default_lang: str = 'de_DE')`**
- **`reload_dictionaries(self, dicts_dir: Path | None = None) -> None`**
  > Scannt die Wörterbuch-Ordner neu und leert den Cache (z. B. nach Ressourcen-Download).
- **`_scan_available_dicts(self) -> None`**
  > Merkt sich alle vorhandenen .dic/.aff-Paare (Lazy Loading beim ersten Zugriff).
- **`available_languages(self) -> list[str]`**
- **`has_dictionaries(self) -> bool`**
- **`set_project_dictionary(self, path: Path | None) -> None`**
  > Lädt die projektbezogene woerterbuch.txt (ein Wort pro Zeile).
- **`add_to_project_dictionary(self, word: str) -> bool`**
  > Fügt ein Wort (z. B. Eigenname/Ort) dauerhaft zu woerterbuch.txt hinzu.
- **`is_correct(self, word: str, lang: str | None = None) -> bool`**
  > Prüft ein einzelnes Wort gegen Projektwörterbuch und Hunspell (mit Cache).
- **`suggest(self, word: str, lang: str | None = None, max_results: int = 6) -> list[str]`**
  > Liefert bis zu max_results Korrekturvorschläge für ein unbekanntes Wort.
- **`set_language_map(self, mapping: dict[str, str]) -> None`**
  > Speichert die Zuweisung aus den Programmeinstellungen (z. B. la -> __ignore__).

---

## `core/tables.py`

Reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Schicht für Tabellen
in SchreibmaschinePY (ohne Qt-Abhängigkeiten).

Unterstützt:
- Einfache Djot-Tabellen (Pipe-Syntax + '^ Beschriftung')
- Erweiterte Typst-Tabellen (colspan, rowspan, mehrzeilige table.header,
  Spaltenbreiten, Zell-Umbrüche, optionale Pro-Tabelle-Stilüberschreibungen)
- Import aus HTML-Zwischenablage (Word, Writer, Excel, Calc, Browser)
- Direkt-Import aus .docx und .odt (reine Python-Standardbibliothek)

### Klassen

#### `class TableStyleOptions` *(dataclass)* *(Z. 49)*

Optionale Pro-Tabelle-Überschreibungen für table_style.typ.

Leere Strings / None bedeuten: Dokument-Standard aus Export-Dialog übernehmen.

- **Felder:** `border: str`, `zebra: str`, `header_bg: str`, `zebra_bg: str`, `density: str`, `stroke_width: str`, `caption_pos: str`, `full_width: bool | None`
- **`has_overrides(self) -> bool`**
- **`to_typst_args(self) -> list[str]`**
  > Liefert bereinigte Typst-Schlüsselwortargumente für #with-table-style(...).

#### `class DjotTableData` *(dataclass)* *(Z. 104)*

Repräsentiert eine Djot- oder erweiterte Typst-Tabelle (inkl. verbundener Zellen & Mehrzeilenkopf).

- **Felder:** `rows: list[list[str]]`, `alignments: list[str]`, `col_widths: list[str]`, `header_rows: int`, `has_footer: bool`, `caption: str`, `spans: list[tuple[int, int, int, int]]`, `force_typst: bool`, `style: TableStyleOptions`
- **`has_header(self) -> bool`**

#### `class _HtmlTableParser(HTMLParser)` *(Z. 1289)*

- **`__init__(self)`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]])`**
- **`handle_endtag(self, tag: str)`**
- **`handle_data(self, data: str)`**

### Funktionen

- **`normalize_spans(spans: list[tuple[int, int, int, int]], row_count: int, col_count: int) -> list[tuple[int, int, int, int]]`** *(Z. 128)*
  > Bereinigt Spans auf gültige, nicht-überlappende Bereiche innerhalb des Rasters.
- **`sanitize_spans_for_header(spans: list[tuple[int, int, int, int]], header_rows: int) -> list[tuple[int, int, int, int]]`** *(Z. 149)*
  > Stellt sicher, dass kein Span in table.header über die Kopfzeilen-Grenze hinausragt.
  >
  > Typst bricht mit Fehler ab, wenn eine Zelle innerhalb von table.header(...) einen
  > rowspan hat, der in die Datenzeilen hineinragt. Solche Spans werden sicher auf
  > header_rows gekürzt (bzw. bei rs=1, cs=1 entfernt).
- **`span_crosses_header_boundary(spans: list[tuple[int, int, int, int]], header_rows: int) -> bool`** *(Z. 169)*
  > Prüft, ob mindestens ein Span die Grenze zwischen Kopf- und Datenzeilen kreuzt.
- **`infer_safe_header_rows(header_rows: int, spans: list[tuple[int, int, int, int]], row_count: int, max_header: int = 4) -> int`** *(Z. 178)*
  > Berechnet eine konsistente Kopfzeilen-Anzahl ohne Grenzüberschreitungen durch Spans.
- **`is_valid_typst_width(raw: str) -> bool`** *(Z. 204)*
  > Prüft, ob eine Spaltenbreiten-Angabe gültiges Typst-Format besitzt.
- **`needs_typst_table(data: DjotTableData) -> bool`** *(Z. 225)*
  > Prüft, ob die Tabelle erweiterte Typst-Funktionen benötigt.
- **`_split_djot_row(line: str) -> list[str]`** *(Z. 247)*
  > Zerlegt eine Djot-Tabellenzeile sauber an unescapten '|'-Zeichen.
- **`_escape_cell(text: str) -> str`** *(Z. 278)*
  > Maskiert '|' und entfernt Zeilenumbrüche innerhalb einer Djot-Zelle.
- **`parse_djot_table(block_text: str) -> DjotTableData | None`** *(Z. 306)*
  > Parst einen klassischen Djot-Tabellenblock (inkl. optionaler '^ Beschriftung').
- **`_render_simple_djot_table(data: DjotTableData) -> str`** *(Z. 370)*
  > Erzeugt eine spaltenbündige Djot-Tabelle.
- **`_escape_typst_line(line: str) -> str`** *(Z. 438)*
  > Escaped problematische Typst-Sonderzeichen defensiv, erhält aber echtes *fett* und _kursiv_.
  >
  > Schützt insbesondere:
  > - #, $, @, <, >, [, ], `
  > - // und /* (Typst-Kommentare, z. B. in URLs https://... oder Aktenzeichen)
  > - ungepaarte * oder _ (z. B. Geburtsstern *1892, 5 * 3, datei_name_1)
  > - Zeilenanfangs-Syntax (- , + , = )
- **`_format_typst_content(text: str, force_bold: bool = False) -> str`** *(Z. 515)*
  > Wandelt Zelltext inkl. '\'-Umbruch sauber in Typst-Markup [...] um.
- **`_unformat_typst_content(inner: str) -> str`** *(Z. 533)*
  > Wandelt Typst-Zellinhalt wieder lesbar für das Editor-Raster um.
- **`render_typst_table(data: DjotTableData) -> str`** *(Z. 565)*
  > Erzeugt einen sauberen ```=typst-Block mit table.header, colspan & rowspan.
- **`render_djot_table(data: DjotTableData) -> str`** *(Z. 678)*
  > Rendert einfache Tabellen als Djot, komplexe Tabellen als Typst-Block.
- **`_format_html_cell_text(text: str, force_bold: bool = False) -> str`** *(Z. 694)*
  > Wandelt Zelltext (*fett*, _kursiv_, '\'-Umbrüche) sicher in HTML-Inline-Markup um.
- **`render_html_table(data: DjotTableData) -> str`** *(Z. 716)*
  > Rendert eine DjotTableData als semantische HTML-Tabelle (inkl. colspan, rowspan, thead, tfoot).
- **`convert_typst_tables_for_fallback(djot_text: str) -> str`** *(Z. 810)*
  > Wandelt ```=typst-Tabellenblöcke für Nicht-Typst-Exporte in HTML-Fallback-Blöcke um.
  >
  > Nicht-Tabellen-Typst-Blöcke (z. B. #beitrag, #bildreihe, #umfluss) bleiben unverändert.
- **`_parse_with_table_style(body: str) -> TableStyleOptions`** *(Z. 989)*
  > Extrahiert optionale Pro-Tabelle-Stiloptionen aus #with-table-style(...)[...].
- **`parse_typst_table(block_text: str) -> DjotTableData | None`** *(Z. 1029)*
  > Parst einen ```=typst-Tabellenblock (inkl. #with-table-style, #figure, table.header, colspan, rowspan).
- **`find_djot_table_at_cursor(full_text: str, cursor_pos: int) -> tuple[int, int, DjotTableData] | None`** *(Z. 1201)*
  > Sucht eine Djot- oder ```=typst-Tabelle am Cursor und liefert (start, end, DjotTableData).
- **`parse_html_table(html_text: str) -> DjotTableData | None`** *(Z. 1500)*
  > Extrahiert die erste HTML-Tabelle aus der Zwischenablage inkl. colspan/rowspan.
- **`parse_delimited_table(raw_text: str, caption: str = '') -> DjotTableData | None`** *(Z. 1582)*
  > Parst Tab- oder Semikolon-getrennten Klartext (inkl. CSV-Anführungszeichen).
- **`extract_docx_tables(path: Path) -> list[DjotTableData]`** *(Z. 1692)*
  > Extrahiert alle Tabellen aus einer .docx-Datei inkl. gridSpan, vMerge und tblHeader.
- **`extract_odt_tables(path: Path) -> list[DjotTableData]`** *(Z. 1855)*
  > Extrahiert alle Tabellen aus einer .odt-Datei inkl. verbundener Zellen & Kopfzeilen.

---

## `core/taxolang_engine.py`

TaxoLang-Engine (`core/taxolang_engine.py`) für TaxoLang v0.2.0.

Kapselt das optionale native Rust/PyO3-Modul `taxolang` (bevorzugt, kein
Subprozess-Overhead) mit vollständigem, transparentem Fallback auf das
MIT-CLI-Binary `taxolang.exe` / `taxo.exe` (Verfassung Artikel 3).

Alle Funktionen liefern unabhängig vom Backend identische Python-Datenstrukturen
(`dict`, `list`, `str`) und werfen bei Problemen `TaxoLangError`.

### Klassen

#### `class TaxoLangError(RuntimeError)` *(Z. 60)*

Fehler bei TaxoLang-Parsing, Stammbaum-Erzeugung, Profil-Auflösung oder Check.


#### `class TaxoBackendInfo` *(dataclass)* *(Z. 65)*

- **Felder:** `mode: str`, `version: str`, `detail: str`, `binary_path: Path | None`, `is_v02_capable: bool`

### Funktionen

- **`is_native_available() -> bool`** *(Z. 73)*
  > Gibt `True` zurück, wenn das native PyO3-Modul `taxolang` geladen ist.
- **`resolve_taxolang_binary() -> Path | None`** *(Z. 90)*
  > Sucht das MIT-CLI-Binary `taxolang.exe` / `taxo.exe` Nuitka-sicher.
- **`get_backend_info(*, force_cli: bool = False, binary_path: Path | None = None) -> TaxoBackendInfo`** *(Z. 137)*
  > Ermittelt das aktive TaxoLang-Backend (natives PyO3-Modul bevorzugt, sonst CLI).
- **`builtin_profiles(*, force_cli: bool = False, binary_path: Path | None = None) -> list[dict[str, str]]`** *(Z. 260)*
  > Liefert alle eingebetteten TaxoLang-Standardprofile (`key`, `description`).
- **`get_builtin_profile(name: str, *, force_cli: bool = False, binary_path: Path | None = None) -> str`** *(Z. 300)*
  > Liefert den TOML-Quelltext eines eingebetteten Standardprofils (`biologie`, `warenkunde`, …).
- **`resolve_profile_spec(profile_spec: str | Path | None, *, force_cli: bool = False, binary_path: Path | None = None) -> Iterator[Path | None]`** *(Z. 326)*
  > Löst eine Profilangabe in einen konkreten `.profile.toml`-Pfad (oder `None` für Auto-Kaskade) auf.
  >
  > Unterstützt:
  > - `None` / `""` / `"auto"` → `None` (TaxoLang-5-Stufen-Kaskade)
  > - `"builtin:<name>"` → schreibt das eingebettete Profil temporär als `.profile.toml` aus
  > - Pfad (`Path` oder Dateipfad-String) → prüft Existenz und liefert aufgelösten Pfad
- **`parse_file(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 372)*
  > Parst eine einzelne `.taxo`-, `.taxo.list`- oder `.taxo.inv`-Datei.
- **`parse_directory(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 408)*
  > Parst einen Sammlungsordner rekursiv und liefert `{"profile": ..., "documents": [...]}`.
- **`build_tree(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 441)*
  > Liefert den redundanzfreien Stammbaum-Graph (`roots`, `nodes`, `cycles`) eines Ordners.
- **`render_tree_mermaid(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> str`** *(Z. 474)*
  > Rendert den Stammbaum eines Ordners als Mermaid-Flussdiagramm (`flowchart TD`).
- **`check_directory(path: Path, *, profile_spec: str | Path | None = None, force_cli: bool = False, binary_path: Path | None = None) -> dict[str, Any]`** *(Z. 555)*
  > Validiert einen Sammlungsordner inkl. `.taxo.list` und `.taxo.inv`.

---

## `core/text_layout_utils.py`

### Funktionen

- **`_find_yaml_end(lines: list[str]) -> int`** *(Z. 20)*
  > Gibt den schließenden Zeilenindex des YAML-Frontmatters zurück, oder -1.
- **`_find_code_block_lines(lines: list[str], start_idx: int) -> set[int]`** *(Z. 30)*
  > Ermittelt alle Zeilenindizes, die zu Fenced Codeblöcken (``` oder ~~~) gehören.
- **`_extract_container_alignment(spec: str) -> str | None`** *(Z. 65)*
  > Extrahiert die Ausrichtungs-Klasse aus einem Djot-Container-Kopf:
  > 'zentriert' -> 'center', 'rechts' -> 'right', 'links' -> 'left', sonst None.
  > Unterstützt sowohl `::: zentriert` als auch `::: {.zentriert}` oder Mischformen.
- **`_pair_closed_containers(lines: list[str], start_idx: int, code_lines: set[int]) -> tuple[dict[int, tuple[int, str | None]], set[int]]`** *(Z. 90)*
  > Paart alle sauber geschlossenen Djot-Container (`::: klasse` ... `:::`).
  > Ungeschlossene Container (z. B. während des Tippens) werden bewusst ignoriert,
  > damit der restliche Dokumenttext nicht unkontrolliert flackert.
  >
  > Rückgabe:
  >   - closed_openers: {open_idx: (close_idx, align_kind)}
  >   - all_fence_lines: Menge aller Container-Begrenzungszeilen (Öffner + Schließer)
- **`compute_block_alignments(lines: list[str], *, justify_preview: bool = False) -> list[str]`** *(Z. 141)*
  > Berechnet pro Zeile die gewünschte optische Ausrichtung für den Editor:
  >   - "default": erbt QTextDocument.defaultTextOption() (AlignJustify bzw. AlignLeft)
  >   - "left":    explizit linksbündig (z. B. YAML, Code, Überschriften, Tabellen im Blocksatz)
  >   - "center":  explizit zentriert (`::: zentriert`)
  >   - "right":   explizit rechtsbündig (`::: rechts`)
- **`is_in_protected_block(lines: list[str], line_idx: int) -> bool`** *(Z. 227)*
  > Prüft, ob `line_idx` im YAML-Frontmatter oder in einem Fenced Codeblock liegt.
  > Wird genutzt, damit `Strg+J` ohne Auswahl keine YAML- oder Code-Zeilen zerstört.
- **`join_two_lines_smart(line_a: str, line_b: str) -> str`** *(Z. 242)*
  > Verbindet zwei Zeilen intelligent zu einer durchgehenden Zeile:
  >   - 'Schreib-' + 'maschine'      -> 'Schreibmaschine' (Worttrennung aufheben)
  >   - 'Nord-' + 'Ost'              -> 'Nord-Ost'        (echter Bindestrich)
  >   - 'Buch-' + 'und Satzwerkstatt'-> 'Buch- und Satzwerkstatt' (Ergänzungsbindestrich)
  >   - 'Hallo' + 'Welt'             -> 'Hallo Welt'
- **`join_lines_smart(text: str) -> str`** *(Z. 271)*
  > Fasst mehrzeilige markierte Textblöcke absatzweise zusammen.
  > Leerzeilen bleiben als echte Absatzgrenzen erhalten.

---

## `core/themes.py`

### Klassen

#### `class Theme` *(dataclass)* *(Z. 84)*

- **Felder:** `key: str`, `name: str`, `desk_bg: str`, `paper_bg: str`, `paper_border: str`, `text_fg: str`, `dim_fg: str`, `marker_fg: str`, `heading_fg: str`, `footnote_fg: str`, `comment_fg: str`, `highlight_bg: str`, `sup_sub_fg: str`, `container_fg: str`, `code_fg: str`, `code_bg: str`, `selection_bg: str`, `toolbar_bg: str`, `toolbar_border: str`, `toolbar_fg: str`, `button_hover: str`, `button_checked: str`, `insert_fg: str`, `delete_fg: str`, `spellcheck_fg: str`, `nbsp_bg: str`, `thinspace_bg: str`, `ruler_style: str`, `ruler_tint: str`, `ribbon_accent: str`, `typebar_style: str`, `typebar_color: str`, `page_break_style: str`, `strike_effect: str`, `chassis_shake: bool`, `font_family: str`, `chassis_image: str`, `typebar_image: str`, `paper_texture: str`, `desk_texture: str`, `desk_image: str`, `desk_deco_tl: str`, `desk_deco_tr: str`, `desk_deco_bl: str`, `desk_deco_br: str`, `splash_image: str`, `sound_key: str`, `sound_bell: str`, `sound_ambience: str`
- **`button_bg(self) -> str`**
  > Kontrastsichere Button-Fläche passend zu toolbar_bg/toolbar_fg (auch bei hellem Papier auf dunklem UI).
- **`input_bg(self) -> str`**
  > Kontrastsichere Feld-/Listenfläche in Seitenleisten & Dialogen (passend zu toolbar_bg).
- **`input_fg(self) -> str`**
  > Textfarbe für Feld-/Listenflächen in Seitenleisten & Dialogen (passend zu input_bg).

### Funktionen

- **`get_app_root() -> Path`** *(Z. 12)*
  > Nuitka- (--standalone) und dev-sicherer Projekt-/Programmordner.
- **`get_builtin_themes_dir() -> Path`** *(Z. 19)*
- **`get_user_themes_dir() -> Path`** *(Z. 23)*
  > Schreibbares Benutzerverzeichnis für eigene Themes (%APPDATA%\<APP_NAME>\themes bzw. portable).
- **`resolve_theme_asset(ref: str, subdirs: tuple[str, ...] = ('',)) -> Path | None`** *(Z. 39)*
  > Löst einen Dateinamen oder relativen Pfad aus einem Theme Nuitka-sicher auf.
  > Suchreihenfolge: absoluter Pfad -> Benutzer-Themes -> Projekt/assets/<subdir> -> Projektordner.
- **`_theme_from_dict(key: str, data: dict) -> Theme`** *(Z. 565)*
  > Erstellt ein Theme mit sicheren Fallbacks für fehlende oder leere Standardfelder.
- **`load_all_themes(themes_dir: Path | None = None) -> dict[str, Theme]`** *(Z. 613)*
  > Lädt Themes in der Reihenfolge:
  > 1. Eingebaute Themes
  > 2. Mitgelieferte .json-Themes aus assets/themes/
  > 3. Benutzer-Themes aus %APPDATA%\SchreibmaschinePY\themes\ (dürfen überschreiben)
- **`sanitize_theme_key(name: str) -> str`** *(Z. 637)*
  > Erzeugt aus einem Theme-Namen einen sicheren Dateinamen (ohne .json).
- **`save_user_theme(theme: Theme) -> Path`** *(Z. 643)*
  > Speichert ein Theme als .json im schreibbaren Benutzer-Theme-Ordner.
- **`is_user_theme(key: str) -> bool`** *(Z. 655)*
- **`delete_user_theme(key: str) -> bool`** *(Z. 659)*
  > Löscht eine Benutzer-Theme-Datei (eingebaute Themes bleiben erhalten).
- **`is_builtin_theme(key: str) -> bool`** *(Z. 668)*
- **`unique_user_theme_key(base_name: str, existing_keys: set[str] | list[str] | None = None) -> str`** *(Z. 672)*
  > Erzeugt einen kollisionsfreien, dateisicheren Theme-Schlüssel (ohne Builtins/Dateien zu überschreiben).
- **`wcag_contrast_ratio(hex_a: str, hex_b: str) -> float`** *(Z. 712)*
  > Berechnet das Kontrastverhältnis nach WCAG 2.1 (1.0 bis 21.0, rein mathematisch).
- **`copy_asset_to_user_themes(src_path: Path | str, subdir: str = 'assets', *, user_themes_dir: Path | None = None) -> str`** *(Z. 725)*
  > Kopiert ein Benutzer-Asset (Textur, Schreibtischbild, Chassis, Splash, Sound) portabel
  > in den Benutzer-Theme-Ordner (%APPDATA%\SchreibmaschinePY\themes\<subdir>)
  > und gibt den relativen Dateinamen zurück.
- **`parse_theme_json_text(key: str, raw_text: str) -> Theme`** *(Z. 771)*
  > Parst und validiert eine Theme-JSON-Zeichenkette defensiv (fehlende Felder -> sichere Defaults).

---

## `core/timeline.py`

### Klassen

#### `class TimelineEvent` *(dataclass)* *(Z. 25)*

Ein einzelnes Ereignis auf der Projekt-Zeitschiene.

- **Felder:** `event_id: str`, `date_label: str`, `sort_key: str`, `title: str`, `track: str`, `location: str`, `characters: list[str]`, `chapter: str`, `source_key: str`, `notes: str`
- **`effective_sort_key(self) -> tuple[str, str]`**
- **`matches(self, query: str = '', track_filter: str = '') -> bool`**
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: dict[str, Any]) -> TimelineEvent | None`**

#### `class ProjectTimeline` *(Z. 110)*

Lädt und speichert zeitschiene.yaml und generiert Djot-Zeittafeln.

- **`__init__(self, path: Path | None = None, events: list[TimelineEvent] | None = None, tracks: list[str] | None = None)`**
- **`load(cls, path: Path) -> ProjectTimeline`**
- **`save(self) -> None`**
- **`ensure_track(self, track: str) -> str`**
- **`upsert(self, event: TimelineEvent) -> None`**
- **`remove(self, event_id: str) -> None`**
- **`render_djot_table(self, heading: str = 'Zeittafel', track_filter: str = '') -> str`**
  > Erzeugt eine saubere Djot-Tabelle für den Anhang oder das Manuskript.

---

## `core/typography.py`

### Klassen

#### `class TypographyProfile` *(dataclass)* *(Z. 5)*

- **Felder:** `key: str`, `name: str`, `double_open: str`, `double_close: str`, `single_open: str`, `single_close: str`, `en_dash: bool`, `ellipsis: bool`, `enabled: bool`

#### `class TypographyEngine` *(Z. 67)*

Prüft beim Tippen, ob ein Zeichen typografisch ersetzt werden soll.

- **`__init__(self, profile: TypographyProfile | None = None)`**
- **`process(self, typed_char: str, text_before: str) -> tuple[int, str] | None`**
  > Gibt (anzahl_zu_loeschender_zeichen, ersatztext) zurück
  > oder None, wenn das Zeichen normal getippt werden soll.

---

## `core/typst_bridge.py`

Typst-zu-HTML-Brücke (`core/typst_bridge.py`) für Pandoc-Exporte (DOCX, ODT, ePub, HTML, ICML).

Lokalisiert alle ```` ```=typst ````-Raw-Blöcke über `djot_core.parse_spans()`
(mit Regex-Fallback, falls `djot_core` nicht geladen ist), ersetzt sie von
hinten nach vorne (`reverse=True`) via `typst compile --features html --format html - -`
in ```` ```=html ````-Blöcke (markiert mit `<!-- sm-typst-html -->`), sodass:
- HTML & ePub sauberes HTML5 erhalten,
- DOCX, ODT, ICML, LaTeX & Markdown über `assets/lua/djot_figures.lua` echte
  native, weiterbearbeitbare Tabellen/Blöcke erhalten,
- Fußnoten (`[^1]`) und BibTeX/CSL-Zitate (`[@key]`) im restlichen Djot-Text
  vollständig intakt bleiben.

Bei fehlendem `typst` oder einem Compile-Fehler greift defensiv der bestehende
Offline-Fallback aus `core/tables.py` (`convert_typst_tables_for_fallback`).

### Klassen

#### `class TypstBridgeError(RuntimeError)` *(Z. 45)*

Wird geworfen, wenn ein einzelner Typst-Block nicht nach HTML kompiliert werden konnte.


### Funktionen

- **`extract_html_body(full_html: str) -> str`** *(Z. 49)*
  > Extrahiert den inneren `<body>`-Inhalt aus der Typst-HTML-Ausgabe.
- **`compile_typst_snippet_to_html(snippet: str, *, typst_exe: str | None = None, root_dir: Path | None = None, timeout: int = 15) -> str`** *(Z. 55)*
  > Kompiliert einen einzelnen Typst-Quellblock per `typst compile --features html --format html - -` zu HTML.
- **`_find_typst_raw_blocks(djot_text: str) -> list[tuple[int, int, str]]`** *(Z. 100)*
  > Findet alle `(start, end, inner_typst)`-Blöcke mit Python-Zeichen-Offsets.
- **`preprocess_typst_blocks_to_html(djot_text: str, *, typst_exe: str | None = None, root_dir: Path | None = None, use_table_fallback: bool = True) -> str`** *(Z. 121)*
  > Ersetzt ```` ```=typst ````-Blöcke rückwärts durch ```` ```=html ```` für Pandoc-Exporte.
  >
  > * Verwendet `djot_core.parse_spans()` und ersetzt von hinten nach vorne (`reverse=True`),
  >   sodass alle Offsets stabil bleiben und Zitate/Fußnoten im Text unberührt bleiben.
  > * Scheitert die Typst-Kompilierung (oder fehlt `typst`), bleibt der Block unberührt und
  >   kann anschließend durch `convert_typst_tables_for_fallback()` aufgefangen werden.

---

## `core/typst_params.py`

Deklarativer Typst-Rückkanal-Parser (// @param ...).

Reines Standardbibliothek-Modul ohne GUI- oder App-Abhängigkeiten — direkt
wiederverwendbar in SchreibmaschinePY, Kochmaschine, TaxoLang-Editor und Screenmaschine.

Unterstützte Header-Syntax in .typ-Vorlagen:
    // @param <key> | <type[(args)]> | <label> [| default=<val>] [| meta=<meta_key>] [| group=<name>] [| hint=<text>]

Unterstützte Typen:
    - str
    - bool
    - int  oder int(min..max)
    - float oder float(min..max)
    - choice(a,b,c)

### Klassen

#### `class TypstParam` *(dataclass)* *(Z. 40)*

Ein aus einer .typ-Vorlage deklarativ gelesener sys.inputs-Parameter.

- **Felder:** `key: str`, `param_type: str`, `label: str`, `default: str`, `choices: tuple[str, ...]`, `min_value: float | None`, `max_value: float | None`, `meta: str`, `group: str`, `hint: str`
- **`default_as_bool(self) -> bool`**
- **`default_as_int(self, fallback: int = 0) -> int`**
- **`default_as_float(self, fallback: float = 0.0) -> float`**
- **`resolve_initial_value(self, metadata: Mapping[str, Any] | None = None) -> str`**
  > Bestimmt den Startwert für die UI: prüft zuerst eine optionale Metadaten-Zuordnung
  > (auch kommagetrennte Fallback-Schlüssel wie 'titel,title') und fällt auf `default` zurück.
- **`format_typst_input(self, value: Any) -> str`**
  > Konvertiert einen UI-/Python-Wert in das erwartete Typst-sys.inputs-Stringformat.

### Funktionen

- **`parse_typst_params_from_text(text: str, *, source: str = '<string>') -> list[TypstParam]`** *(Z. 243)*
  > Parst alle gültigen `// @param ...`-Deklarationen aus einem Typst-Quelltext.
  > Fehlerhafte Zeilen werden protokolliert und sicher übersprungen.
- **`parse_typst_params(template_path: Path | str) -> list[TypstParam]`** *(Z. 324)*
  > Liest und parst alle `// @param`-Deklarationen einer `.typ`-Vorlagendatei fehlertolerant.
- **`group_typst_params(params: Iterable[TypstParam], default_group: str = 'Allgemein') -> list[tuple[str, list[TypstParam]]]`** *(Z. 337)*
  > Gruppiert Parameter stabil in ihrer Deklarationsreihenfolge nach `group`.

---

## `core/typst_runner.py`

### Klassen

#### `class TypstError(RuntimeError)` *(Z. 15)*

Wird geworfen, wenn Typst nicht gefunden wird oder die Kompilierung fehlschlägt.


#### `class TypstResult` *(dataclass)* *(Z. 20)*

- **Felder:** `output_pdf: Path`, `warnings: str`

### Funktionen

- **`render_typst(template: Path, output_pdf: Path, *, inputs: dict[str, Any] | None = None, data: dict[str, Any] | None = None, typst_bin: str | Path | None = None, root_dir: Path | None = None, font_paths: list[Path] | None = None, cwd: Path | None = None) -> TypstResult`** *(Z. 25)*
  > Kompiliert eine Typst-Vorlage in ein PDF.
  >
  > Unterstützt sowohl klassische Key-Value-Inputs (`inputs`) als auch
  > strukturierte JSON-Daten (`data`), die Typst über `json(sys.inputs.data)`
  > einlesen kann – sicher innerhalb von `--root`.
