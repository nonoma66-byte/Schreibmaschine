# Plan 019: Daten-Diagramme (CSV/TSV, Excel/Calc & Zwischenablage)

* **Spec:** `docs/specs/019-daten-diagramme-csv-excel/spec.md`
* **Ziel-Release:** v5.4.0
* **Architektur-Prinzip:** 100 % Python-Standardbibliothek (`csv`, `io`, `math`, `re`, `hashlib`, `zipfile`, `xml.etree.ElementTree`, `html`), null Fremdpakete, strikt ohne `<foreignObject>` im SVG, Nuitka-sichere Vorschau über das bestehende `_SvgPreviewWidget` (`PySide6.QtSvg.QSvgRenderer` ohne `QtSvgWidgets`).

---

## 1. Modul- & Datei-Übersicht

| Datei | Aktion | Aufgabe |
| :--- | :--- | :--- |
| `core/chart_data.py` | **Neu** | Einlesen & Normalisieren von Zwischenablage (TSV/CSV), `.csv`, `.tsv`, `.xlsx` (ZIP+XML inkl. `workbook.xml.rels`) und `.ods` (ZIP+XML inkl. Spalten-/Zeilenwiederholung); spaltenkonsistentes DE/EN-Zahlenparsing; Transponieren; CSV-Serialisierung; Schutzlimits & Warnhinweise |
| `core/chart_svg.py` | **Neu** | Reiner Offline-SVG-Renderer für alle 6 Diagrammtypen (`saeulen`, `balken`, `linie`, `kreis`, `streu`, `zeitspanne`), 3 Buchsatz-Stile (`print`, `pastel`, `tech`), 6 kollisionssichere SW-Schraffur-`<pattern>`, automatische Achsen-Ticks (`nice_ticks`), Min/Max-Hervorhebung, Datenwerte, Mittelwert-/Referenzlinie, Titel, Einheit & optionale SVG-Quellenzeile |
| `plugins/diagramme.py` | **Erweitern** | Dialog (`Strg+Alt+D`) auf `QTabWidget` mit 2 Reitern umbauen (*Struktur & Ablauf (Mermaid)* \| *Daten-Diagramm (CSV / Excel)*) + gemeinsame Abbildungs-Leiste darunter; Reiter 2 als Split-View mit `QTableWidget` + bestehendem `_SvgPreviewWidget`; `::: chart`-Parser/Serialisierer (natives Djot `{...}\n::: chart` + ```` ```csv ```` sowie Fallback); analoger Djot-Syntax-Fix für `::: diagramm`; Export-Preprocessor, Kapsel-Provider, Element-Handler & Hover-Provider für `chart` |
| `build.ps1` | **Erweitern** | `--include-module=core.chart_data` und `--include-module=core.chart_svg` im Nuitka-Build absichern (neben dem bereits vorhandenen `--include-module=core.mermaid_svg`) |
| `tests/test_spec019_chart_svg.py` | **Neu** | Unit-Tests für Daten-Layer (Zwischenablage, `.csv`, `.tsv`, `.xlsx`, `.ods`, DE/EN-Zahlen, Transponieren, Limits), SVG-Renderer (alle 6 Typen, SW-Schraffuren, Min/Max, Referenzlinie, kein `<foreignObject>`, QtSvg-Render-Smoke) sowie Plugin-Round-Trip, `jotdown`-Div-Erkennung und Export-Preprocessor |

---

## 2. Technische Details pro Baustein

### 2.1 Daten-Layer (`core/chart_data.py`)
* **Datenmodell:**
  * `@dataclass class ChartTable`: `headers: list[str]`, `rows: list[list[str]]`, `warnings: list[str] = field(default_factory=list)`, `detected_unit: str = ""`.
  * Schutzlimits als Konstanten: `MAX_ROWS = 500`, `MAX_COLS = 30`.
* **Import-Funktionen:**
  * `parse_delimited_text(text: str) -> ChartTable`: Nutzt `csv.Sniffer` mit defensiver Fallback-Priorität `\t` → `;` → `,`; entfernt vollständig leere Randzeilen/-spalten; ergänzt fehlende Zellen auf einheitliche Spaltenzahl.
  * `load_csv_file(path: Path) -> ChartTable`: Probiert nacheinander `utf-8-sig`, `utf-8`, `cp1252` (mit sauberer Fehlermeldung bei Lesefehler).
  * `list_sheets(path: Path) -> list[str]` & `load_spreadsheet_file(path: Path, sheet_index: int = 0) -> ChartTable`:
    * **`.xlsx`:**
      * Liest `xl/workbook.xml` und löst jedes `<sheet r:id="..."/>` exakt über `xl/_rels/workbook.xml.rels` auf den tatsächlichen Worksheet-Pfad auf (statt starr `sheet{i+1}.xml` anzunehmen).
      * Liest `xl/sharedStrings.xml` (falls vorhanden) inklusive mehrteiliger Rich-Text-Einträge (`<si><r><t>...</t></r></si>`).
      * Unterstützt Zelltypen `t="s"` (Shared String), `t="inlineStr"` (`<is><t>`), `t="str"` / `t="b"` sowie numerische `<v>`-Werte.
      * Löst Zellkoordinaten (`A1`, `C4`) sauber in 0-basierte Spaltenindizes auf (mit Laufzähler-Fallback, falls `r`-Attribut fehlt), sodass leere Zwischenzellen nicht verrutschen.
    * **`.ods`:**
      * Liest `content.xml` (`table:table` → `table:table-row` → `table:table-cell`).
      * Beachtet sowohl `table:number-columns-repeated` als auch `table:number-rows-repeated` — mit hartem Cap gegen leere Millionen-Endblöcke aus LibreOffice Calc.
      * Liest numerische Werte aus `office:value` / `office:currency` bzw. Text aus allen `<text:p>`-Kindern.
* **Zahlen-Normalisierung:**
  * `parse_number(raw: str, *, prefer_decimal: str = ",") -> float | None`:
    * Bereinigt normale & geschützte Leerzeichen (`\u00A0`, `\u202F`), `%`, `€`, `$`, `£`, `CHF`.
    * Behandelt leere Zellen und Textmarker (`-`, `–`, `—`, `k. A.`, `k.A.`, `n/a`, `N/A`, `NaN`) als `None`.
    * Eindeutige Fälle (`1.234,56` → DE, `1,234.56` → EN) direkt auflösen; bei mehrdeutigen Einzeltrennern (`1,234` vs. `1.234`) greift `prefer_decimal`.
  * `detect_column_decimal_mode(values: list[str]) -> str`: Prüft eine komplette Spalte auf Konsistenz (z. B. Vorkommen von `.` mit 1–2 Nachkommastellen oder `,` mit exakt 3er-Gruppen) und liefert `","` (Standard für DE) oder `"."`.
  * `detect_unit_from_values(values: list[str]) -> str`: Erkennt konsistente Einheiten-Suffixe (`%`, `€`, `$`).
* **Hilfsfunktionen:**
  * `transpose_table(table: ChartTable) -> ChartTable`: Dreht Header + Zeilen sauber um.
  * `serialize_chart_csv(table: ChartTable) -> str`: Serialisiert ins `;`-getrennte Plaintext-Format (mit CSV-Quoting bei `;` oder `"` im Zellwert) für den ```` ```csv ````-Block.

### 2.2 SVG-Renderer (`core/chart_svg.py`)
* **Konfiguration (`@dataclass class ChartOptions`):**
  * `chart_type: str = "saeulen"` (`"saeulen" | "balken" | "linie" | "kreis" | "streu" | "zeitspanne"`)
  * `style: str = "print"` (`"print" | "pastel" | "tech"`, mit Alias-Normalisierung `"druck"→"print"`, `"farbig"→"pastel"`, `"technik"→"tech"`)
  * `stacked: bool = False`, `donut: bool = False`, `area: bool = False`
  * `hatch: bool = True` (SW-Schraffuren im Stil `print` aktiv)
  * `show_values: bool = False`, `show_minmax: bool = False`, `show_mean: bool = False`, `ref_line: float | None = None`
  * `title: str = ""`, `unit: str = ""`, `source: str = ""` (SVG-Quellenzeile nur befüllen, wenn gewünscht)
  * `width: int = 720`, `height: int = 420` (bei `balken` und `zeitspanne` dynamisch nach Zeilenanzahl erweiterbar)
* **Buchsatz-Paletten (harmonisch zu `core/mermaid_svg.py`):**
  * `print`: Weißer Hintergrund (`#FFFFFF`), tiefes Anthrazit/Grau-Abstufungen + 6 SW-Schraffuren.
  * `pastel`: Warmes Papier (`#FAF8F3`), gedämpfte Verlagstöne (Schieferblau, Salbei, Terrakotta, Ocker, Pflaume, Graubraun).
  * `tech`: Helles Blueprint-Grau (`#F4F7FA`), kühle Stahl-/Blau-/Teal-Akzente mit feinem Raster.
* **SW-Schraffuren (`<defs><pattern>`):**
  * 6 eindeutige Muster (`diag`, `rdiag`, `cross`, `dots`, `horiz`, `solid-dark`) mit explizitem `width`, `height`, `patternUnits="userSpaceOnUse"`, sauberer Kontur (`stroke="#1A1A1A"`) und eindeutigem Hash-Präfix (`id="ch_<hash>_<name>"`), damit mehrere SVGs in einer HTML-Seite niemals ID-Kollisionen erzeugen.
  * Identische Referenzierung in Datenflächen und Legenden-Kästchen.
* **Achsen- & Layout-Engine:**
  * `nice_ticks(vmin: float, vmax: float, count: int = 5) -> list[float]` mit `1 / 2 / 5 × 10ⁿ`.
  * Textbreiten-Schätzung analog `core/mermaid_svg.py` für dynamische Ränder (Y-Labels, lange Kategorienamen, Titel, Legende, optionale Quellenzeile).
  * Betonte Nulllinie bei negativen Werten.
* **Diagrammtypen & Lesehilfen:**
  * `saeulen` & `balken` (gruppiert & gestapelt), `linie` (inkl. optionaler Fläche mit `fill-opacity`), `kreis` (Vollkreis & Donut mit Prozent-/Absolutlabel), `streu` (numerisches XY mit optionaler Punktbeschriftung aus Spalte 3), `zeitspanne` (`Name; Start; Ende [; Gruppe]`, inkl. negativer Jahreszahlen wie `-44` → `44 v. Chr.` und automatischer Gruppenzuordnung).
  * **Min-/Max-Hervorhebung:** Markiert Minimum und Maximum mit Akzent-Ring/-Rahmen und kompakter Beschriftung (`Min: …` / `Max: …`), ohne bestehende Labels zu überdecken.
  * **Mittelwert- / Referenzlinie:** Gestrichelte Linie über die Plotfläche mit dezenter Wertangabe am rechten Rand.
* **Öffentliche API:**
  * `render_chart_to_svg(table: ChartTable, options: ChartOptions) -> tuple[str | None, list[str]]`
  * `inspect_chart(table: ChartTable, options: ChartOptions) -> tuple[str, str]` (für Kapsel-Label, Hover & Dialog-Statuszeile).

### 2.3 Plugin-Integration (`plugins/diagramme.py`)
* **Dialog-Umbau (`DiagramEditorDialog`):**
  * `QTabWidget` mit Reiter 1 (*Struktur & Ablauf (Mermaid)*) und Reiter 2 (*Daten-Diagramm (CSV / Excel)*).
  * **Gemeinsamer Footer unterhalb der Reiter:** Stil (`print`/`pastel`/`tech`), Breite (`width`), Ausrichtung (`.zentriert`/`.links`/`.rechts`), Rahmen (`rahmen`), Abbildungsunterschrift (`caption`), Quelle (`quelle`) + Checkbox *„Quelle in SVG einbetten“* (nur für Reiter 2 bzw. SVG-Einzelexport), Button *„Als SVG in bilder/ speichern…“* und *Einfügen / Abbrechen*.
  * **Reiter 2 (Split-View):**
    * **Links:** Toolbar (*Aus Zwischenablage*, *Datei laden…* inkl. Blatt-Auswahl bei `.xlsx`/`.ods`, *Transponieren*, *+ Zeile*, *− Zeile*, *+ Spalte*, *− Spalte*, Vorlagen-Dropdown), editierbares `QTableWidget`, darunter Diagramm-Optionen (Typ, kontextabhängige Checkboxen *Gestapelt* / *Donut* / *Fläche*, *SW-Schraffuren*, *Werte*, *Min/Max*, *Mittelwert*, Referenzwert-Feld, Titel & Achsen-Einheit).
    * **Rechts:** Bestehendes `_SvgPreviewWidget` in `QScrollArea` mit 150-ms-Debounce und Status-/Warnzeile.
  * Strikte Nutzung eines `_loading`-Flags beim Vorbefüllen, um Signal-Schleifen zu verhindern (Artikel 5).
* **Djot-Syntax, Round-Trip & Kompatibilität:**
  * **Schreibformat (natives Djot, `jotdown`- & Lektorat-konform):**
    `{typ=... stil=... .zentriert width="90%" ...}` auf der Zeile direkt vor `::: chart`, CSV-Daten in ```` ```csv ... ``` ````, gefolgt von optionaler Abbildungsunterschrift und `Quelle: ...`, geschlossen mit `:::`.
  * **Analoger Fix für `::: diagramm`:** `build_djot()` schreibt künftig ebenfalls `{.zentriert width="90%" ...}\n::: diagramm`, während der Parser weiterhin *beide* Formen (`{...}\n::: diagramm` und `::: diagramm {...}`) liest — dadurch funktionieren Kapsel-Folding, Hover und Doppelklick auch bei `::: diagramm` zu 100 % zuverlässig!
  * **Export-Preprocessor (`priority=30`):**
    * Fast-Path-Check um `"chart"` erweitern (`if "diagramm" not in djot_text and "mermaid" not in djot_text and "chart" not in djot_text:`).
    * `::: chart`-Blöcke vor Pandoc parsen, über `render_chart_to_svg(...)` in den temporären Cache (`_write_temp_svg` mit vollständigem Options-+Daten-Hash) schreiben und über das bestehende `_build_djot_img_from_svg(...)` in eine reguläre Djot-Abbildung wandeln.
* **API-v2.1-Registrierungen in `register(ctx)`:**
  * `ctx.register_capsule_provider("chart", label_fn=_describe_chart_capsule, icon="◔")`
  * `ctx.register_element_handler("div:chart", _edit_diagramm_element)` (öffnet Dialog direkt auf Reiter 2)
  * `ctx.register_hover_provider("div:chart", _hover_chart_html)`
  * Command-Titel, Keywords (`csv excel chart balken saeulen linie kreis donut streu zeitspanne`), Panel-Button-Tooltip und Kontextmenü aktualisieren.
  * `PLUGIN_META["version"]` auf `"2.0"` und Beschreibung aktualisieren.

---

## 3. Nuitka- & Verfassungs-Prüfpunkte

* **Nuitka (`build.ps1`):**
  * `--include-module=core.chart_data` und `--include-module=core.chart_svg` direkt neben `--include-module=core.mermaid_svg` eintragen.
  * Kein Import von `PySide6.QtSvgWidgets` — ausschließlich `PySide6.QtSvg.QSvgRenderer` über `_SvgPreviewWidget`.
* **Zip-Slip & defekte Office-Dateien:**
  * Beim Öffnen von `.xlsx`/`.ods` gezielt nur die benötigten XML-Pfade via `zf.read(...)` im Speicher lesen (niemals auf Platte entpacken); `zipfile.BadZipFile`, `KeyError`, `ET.ParseError` und `OSError` abfangen.
* **QtSvg & Typst (`usvg`) mit `<pattern>`:**
  * Alle `<pattern>`-Definitionen tragen explizit `width`, `height` und `patternUnits="userSpaceOnUse"` sowie eindeutige Hash-IDs.
* **Lektoratsschutz (Artikel 6):**
  * Durch den ```` ```csv ... ``` ````-Block im `::: chart`-Div sind die Tabellendaten automatisch für alle bestehenden Lektorats-Plugins (`mikrotypografie.py`, `fuellwoerter.py`, `komma_lektorat.py`, `format_pruefung.py`) maskiert.
* **Schichttrennung (Artikel 5):**
  * `core/chart_data.py` und `core/chart_svg.py` importieren weder `PySide6` noch `plugins/*` — sie sind 100 % eigenständige, headless testbare Kernmodule.
