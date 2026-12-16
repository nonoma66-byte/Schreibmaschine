# Tasks 019: Daten-Diagramme (CSV/TSV, Excel/Calc & Zwischenablage)

## Etappe 1 — Daten-Layer (`core/chart_data.py`)
- [x] `core/chart_data.py` anlegen: `ChartTable`-Datenmodell, Schutzlimits (`MAX_ROWS = 500`, `MAX_COLS = 30`), spaltenkonsistentes `parse_number()` / `detect_column_decimal_mode()` (DE/EN-Zahlen, `%`, Währungen, fehlende Werte) und `transpose_table()`.
- [x] `parse_delimited_text()` (Zwischenablage TSV/CSV mit Trennzeichen-Erkennung) und `load_csv_file()` (UTF-8-SIG / UTF-8 / CP1252) sowie `serialize_chart_csv()` umsetzen.
- [x] `.xlsx`-Reader (`zipfile` + `xml.etree.ElementTree`, Blattauflösung über `xl/_rels/workbook.xml.rels`, `sharedStrings.xml` inkl. Rich-Text `<r><t>`, `inlineStr`, Zellkoordinaten & Blattliste) implementieren.
- [x] `.ods`-Reader (`content.xml`, `number-columns-repeated` & `number-rows-repeated` mit Sicherheitslimit, Blattliste) implementieren.
- [x] Fehlertolerante Fehler- und Warnmeldungen (defekte ZIP/XML-Dateien, gekappte Tabellen, leere Blätter) absichern.

## Etappe 2 — Offline-SVG-Renderer (`core/chart_svg.py`)
- [x] `core/chart_svg.py` anlegen: `ChartOptions`, 3 Buchsatz-Stile (`print`, `pastel`, `tech` inkl. deutscher Aliase) und 6 kollisionssichere `userSpaceOnUse`-SW-Schraffurmuster (`<defs><pattern id="ch_<hash>_...">`).
- [x] Achsen- und Layout-Engine (`nice_ticks`, dynamische Ränder, betonte Nulllinie, Titel, Achsen-Einheit, Legende, optionale SVG-Quellenzeile) sowie `inspect_chart()` umsetzen.
- [x] Renderer für `saeulen` (gruppiert & gestapelt), `balken` (horizontal, gruppiert & gestapelt, dynamische Höhe) und `linie` (inkl. optionaler Fläche) bauen.
- [x] Renderer für `kreis` (Kreis & Donut inkl. Hinweis bei negativen Werten) und `streu` (XY-Streudiagramm mit optionaler Punktbeschriftung) bauen.
- [x] Renderer für `zeitspanne` (horizontale Zeitbalken mit Start/Ende, negativen Jahreszahlen wie `44 v. Chr.` & optionaler Gruppierung) bauen.
- [x] Zuschaltbare Lesehilfen einbauen: **Min-/Max-Hervorhebung**, Datenbeschriftungen (`show_values`) und optionale Mittelwert-/Referenzlinie.

## Etappe 3 — Integration in `plugins/diagramme.py`
- [x] Dialog (`Strg+Alt+D`) auf `QTabWidget` mit 2 Reitern umbauen (*Struktur & Ablauf (Mermaid)* und *Daten-Diagramm (CSV / Excel)*) und gemeinsame Abbildungs-Leiste (Stil, Breite, Ausrichtung, Rahmen, Unterschrift, Quelle, SVG-Export) unterhalb der Reiter bündeln.
- [x] Reiter 2 im Split-View aufbauen: Import-Buttons (*Aus Zwischenablage*, *Datei laden…* inkl. Blatt-Auswahl bei `.xlsx`/`.ods`), *Transponieren*, *+/− Zeile & Spalte*, Vorlagen-Dropdown, editierbares `QTableWidget`, Diagramm-Optionen und Live-Vorschau über das bestehende `_SvgPreviewWidget`.
- [x] Natives Djot-Format `{...}\n::: chart` mit ```` ```csv ... ``` ```` (plus fehlertolerantem Fallback für `::: chart {...}` ohne Code-Fence) für verlustfreien Round-Trip implementieren; analogen Djot-Syntax-Fix (`{...}\n::: diagramm`) für Reiter 1 mitziehen.
- [x] Export-Preprocessor (inkl. Fast-Path um `"chart"` erweitern) sowie alle drei API-v2.1-Hooks (`register_capsule_provider("chart", ...)`, `register_element_handler("div:chart", ...)`, `register_hover_provider("div:chart", ...)`) und Command-Keywords/`PLUGIN_META` aktualisieren.

## Etappe 4 — Tests, Nuitka & Abschluss
- [x] `tests/test_spec019_chart_svg.py` anlegen: Tests für Zwischenablage, `.csv`, `.tsv`, `.xlsx`, `.ods`, DE/EN-Zahlen, Transponieren, alle 6 Diagrammtypen, SW-Schraffuren, Min/Max, Referenzlinie, Verbot von `<foreignObject>`, QtSvg-Render-Smoke, `jotdown`-Div-Erkennung und Export-Preprocessor.
- [x] `build.ps1` um `--include-module=core.chart_data` und `--include-module=core.chart_svg` ergänzen.
- [x] Manueller Praxis-Test in SchreibmaschinePY: Excel/Calc-Zwischenablage einfügen, Transponieren, Doppelklick-Round-Trip, SW-Druck-PDF via Typst exportieren, Plugin deaktivieren/neu laden (`on_unload`-Check).
