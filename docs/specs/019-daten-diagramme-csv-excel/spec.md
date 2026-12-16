# Spec 019: Daten-Diagramme (CSV/TSV, Excel/Calc & Zwischenablage) in der Diagramm-Werkstatt

* **Status:** Abgeschlossen (v5.4.0)
* **Ziel-Release:** v5.4.0
* **Basis-Stand:** v5.3.0.0 (`plugins/diagramme.py` v1.0, `core/mermaid_svg.py`, Plugin-API v2.1)
* **Verfassungs-Bezug:** Artikel 1 (Plaintext-First & natives Djot), Artikel 2 (100 % offline), Artikel 3 (schlanker Nuitka-Kern ohne Fremdpakete wie `matplotlib`/`pandas`/`openpyxl`), Artikel 4 (Pfad- & Nuitka-Disziplin), Artikel 5 & 6 (Plugin-Hygiene, Lektoratsschutz & `on_unload`), Artikel 7 (Typst- & Export-Robustheit), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Mit Spec 018 verfügt SchreibmaschinePY bereits über eine 100 % offline arbeitende Diagramm- & Mermaid-Werkstatt (`plugins/diagramme.py`, `Strg+Alt+D`) für Struktur-, Ablauf- und Stammbaum-Grafiken. Für Sachbücher, Jahrbücher, Chroniken, Artikel und Berichte fehlt jedoch noch die Möglichkeit, klassische **Zahlendiagramme** (Säulen, Balken, Linien, Kreis/Donut, XY-Streuung) sowie **historische Zeitspannen / Zeitbalken** direkt aus vorhandenen Tabellendaten (Zwischenablage aus Excel/Calc, `.csv`, `.tsv`, `.xlsx`, `.ods`) im passenden Buchsatz-Stil zu erzeugen.

Statt ein separates weiteres Plugin anzulegen, wird die bestehende Diagramm-Werkstatt um einen **zweiten Reiter („Daten-Diagramm“)** erweitert. Autoren behalten damit genau eine zentrale Anlaufstelle (`Strg+Alt+D`) für alle Grafiken — mit einheitlichen Buchsatz-Stilen, gemeinsamen Abbildungs-Einstellungen (Breite, Ausrichtung, Rahmen, Unterschrift, Quelle), Live-SVG-Vorschau, Kapsel-Folding und Nuitka-sicherem Offline-Rendering.

---

## 2. User Stories

* **US-1 (Zwischenablage & Datei-Import):** Als Autor möchte ich markierte Zellen direkt aus Excel, LibreOffice Calc oder einer Webseite über die Zwischenablage einfügen — oder eine `.csv`-, `.tsv`-, `.xlsx`- bzw. `.ods`-Datei laden —, ohne die Daten manuell abtippen oder externe Python-Pakete installieren zu müssen.
* **US-2 (Schnelles Nachbearbeiten & Transponieren):** Als Autor möchte ich einzelne Werte im Dialog direkt korrigieren, Zeilen/Spalten hinzufügen oder entfernen und eine „quer“ kopierte Tabelle per Klick auf **„Transponieren“** (Zeilen ↔ Spalten) umdrehen können.
* **US-3 (Alltags-Diagramme & Zeitspannen):** Als Autor möchte ich neben Säulen-, Balken-, Linien-, Kreis-/Donut- und Streudiagrammen auch horizontale **Zeitspannen / Zeitbalken** (z. B. Lebensspannen, Bauzeiten, Regierungszeiten inkl. v. Chr.) erstellen können.
* **US-4 (Schwarzweiß-Druck & Lesehilfen):** Als Buch- und Jahrbuchautor möchte ich im Stil *Druck / Klassisch* echte **Schwarzweiß-Schraffuren** nutzen, damit Serien im SW-Druck klar unterscheidbar bleiben — und bei Bedarf **Min-/Max-Werte**, Datenbeschriftungen sowie eine optionale Mittelwert- oder Referenzlinie einblenden können.
* **US-5 (Lesbares Manuskript, Buchsatz-Integration & Round-Trip):** Als Autor möchte ich das Diagramm als lesbaren, lektoratssicheren `::: chart`-Block im `.dj`-Text ablegen (oder als fertige SVG nach `bilder/` exportieren), beim Export in PDF/Typst, HTML, ePub und Word/ODT automatisch als reguläre Abbildung (`Abb. X`) gerendert bekommen und den Block per Doppelklick wieder im Dialog nachbearbeiten können.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Integration in die Diagramm-Werkstatt (`plugins/diagramme.py`)
* Der bestehende Dialog (`Strg+Alt+D`) erhält eine **Zwei-Reiter-Struktur**:
  1. **Struktur & Ablauf (Mermaid)** — unveränderte bestehende Funktionalität.
  2. **Daten-Diagramm (CSV / Excel)** — neuer Arbeitsbereich im gleichen Split-Layout (links Daten & Diagramm-Optionen, rechts sofortige Live-SVG-Vorschau).
* **Gemeinsame Abbildungs-Einstellungen** (unterhalb der Reiter, synchron für beide Diagrammarten):
  * **Buchsatz-Stil** (*Druck / Klassisch*, *Dezent Farbig*, *Technik / Blueprint*),
  * **Breite** (`100%`, `90%`, `85%`, `75%`, `60%`, `12cm`, `10cm`, `8cm` oder frei),
  * **Ausrichtung** (*Zentriert*, *Linksbündig*, *Rechtsbündig*),
  * **Feiner Rahmen** (optional, 0,4 pt),
  * **Abbildungsunterschrift** (für die Buchsatz-Nummerierung `Abb. X`) und **Quellenzeile**.
* **Saubere Trennung von Titel & Quelle im Buchsatz:**
  * Der optionale **SVG-Titel** steht als Kopfzeile *im* Diagramm (unabhängig von der Djot-Bildunterschrift `Abb. X` darunter).
  * Eine angegebene **Quelle** wird beim Export in die Djot-Abbildung (`quelle="..."`) übernommen, sodass Typst sie einheitlich unter der Abbildungsunterschrift setzt — ohne doppelte Quellenzeile. Optional kann per Schalter *„Quelle im SVG einbetten“* (nützlich beim Einzel-Export nach `bilder/*.svg`) die Quellenzeile stattdessen direkt in die Grafik gerendert werden.
* Beim Doppelklick / Strg+Klick auf einen bestehenden Block im Editor öffnet sich der Dialog automatisch auf dem passenden Reiter (`::: diagramm` / ```` ```mermaid ```` → Reiter 1; `::: chart` → Reiter 2) mit allen geladenen Daten und Einstellungen.
* Gemeinsame Aktionen: **Einfügen / Aktualisieren** und **Als SVG in `bilder/` speichern…**.

### 3.2 Datenimport & Aufbereitung (100 % Python-Standardbibliothek)
* **Zwischenablage (`Aus Zwischenablage`):** Erkennt automatisch Tab-getrennte Daten (TSV aus Excel/Calc) sowie Semikolon- oder Komma-getrennte Texte.
* **Datei-Import (`Datei laden…`):**
  * `.csv` / `.tsv`: Automatische Trennzeichen- und Kodierungserkennung (`UTF-8-SIG`, `UTF-8`, `CP1252` als Fallback).
  * `.xlsx` (Excel) & `.ods` (LibreOffice Calc): Direktes Auslesen aus dem ZIP-Archiv ohne Entpacken auf Platte und ohne Drittanbieter-Bibliotheken; bei mehreren Tabellenblättern Auswahl des gewünschten Blatts (Standard: erstes Blatt).
* **Zahlen-Normalisierung (spaltenweise konsistent):**
  * Erkennt deutsche (`1.234,56`) und englische (`1,234.56`) Schreibweisen, bereinigt führende/nachgestellte Leerzeichen, geschützte Leerzeichen sowie optionale Einheiten wie `%`, `€`, `$` (und schlägt eine erkannte Einheit bei leerem Einheitsfeld vor).
  * Bei mehrdeutigen Einzelwerten (z. B. `1,234`) entscheidet der Spaltenkontext (Komma vs. Punkt in den übrigen Zellen der Spalte; im deutschsprachigen Standardfall zugunsten des Dezimalkommas).
  * Leere Zellen oder Textmarker (`-`, `–`, `k. A.`, `n/a`) werden fehlertolerant als fehlender Wert behandelt.
* **Bearbeitbares Datenraster:** Kompakte Tabelle im Dialog mit Aktionen für *+ Zeile*, *− Zeile*, *+ Spalte*, *− Spalte*, **Transponieren** (Zeilen ↔ Spalten) sowie einem **Vorlagen-Dropdown** mit fertigen Beispiel-Datensätzen (Säulenvergleich, Zeitreihe, Kreisanteile, XY-Streuung, historische Lebensspannen).
* **Schutzlimits:** Sehr große Tabellen (> 500 Zeilen oder > 30 Spalten) werden defensiv gekappt und mit einem klaren Hinweis im Statusbereich gemeldet, damit Vorschau und Export flüssig bleiben.

### 3.3 Unterstützte Diagrammtypen

| Typ-Schlüssel | Anzeige-Name | Datenformat (Spalten) | Besonderheiten |
| :--- | :--- | :--- | :--- |
| `saeulen` | Säulen (vertikal) | `Kategorie; Serie 1 [; Serie 2 …]` | Wahlweise **gruppiert** oder **gestapelt** |
| `balken` | Balken (horizontal) | `Kategorie; Serie 1 [; Serie 2 …]` | Ideal für lange Beschriftungen; gruppiert oder gestapelt; Höhe wächst dynamisch mit Zeilenanzahl |
| `linie` | Linie / Fläche | `X-Wert/Jahr; Serie 1 [; Serie 2 …]` | Optional dezente Flächenfüllung unter der Linie |
| `kreis` | Kreis / Donut | `Kategorie; Wert` | Umschaltbar zwischen Vollkreis und Donut; Prozent- und/oder Absolutwerte |
| `streu` | Streudiagramm (XY) | `X; Y [; Beschriftung]` | Numerische X- und Y-Achse |
| `zeitspanne` | Zeitspannen / Zeitbalken | `Name; Start; Ende [; Gruppe]` | Horizontale Zeitbalken auf gemeinsamer Zeitskala (inkl. negativer Jahreszahlen wie `-44` → `44 v. Chr.`); optionale Gruppierung nach Farbe/Schraffur |

### 3.4 SVG-Renderer (`core/chart_svg.py`), Buchsatz-Stile & Lesehilfen
* **Reines, portables SVG:** Vollständig offline in der Python-Standardbibliothek gerendert; **kein `<foreignObject>`**, ausschließlich native SVG-Elemente (`<rect>`, `<path>`, `<line>`, `<circle>`, `<text>`, `<defs><pattern>`), damit Typst (`usvg`), Qt (`QSvgRenderer`), HTML/ePub und Word/ODT konsistente Ergebnisse liefern.
* **3 Buchsatz-Stile (synchron zu `core/mermaid_svg.py`):**
  * **Druck / Klassisch (`print`):** Hochkontrastiges Schwarzweiß-/Graustufen-Schema mit mindestens 6 echten **SVG-Schraffurmustern** (`<pattern>` mit `patternUnits="userSpaceOnUse"` und eindeutigen, kollisionssicheren IDs) für klare Unterscheidbarkeit im SW-Buchdruck (Schraffuren per Checkbox umschaltbar, im Stil `print` standardmäßig aktiv).
  * **Dezent Farbig (`pastel`):** Gedämpfte, verlagstaugliche Farbpalette, harmonisch zu `core/mermaid_svg.py`.
  * **Technik / Blueprint (`tech`):** Klare Linienführung, kühle Akzentfarben, feines Hilfsgitter.
* **Zuschaltbare Lesehilfen & Beschriftungen:**
  * **Min-/Max-Werte hervorheben:** Markiert Minimum und Maximum (global bzw. pro Serie) optisch mit Akzent-Marker und expliziter Beschriftung (`Min: …` / `Max: …`).
  * **Alle Werte anzeigen:** Datenbeschriftungen direkt an Säulen, Balken, Punkten oder Kreissegmenten.
  * **Mittelwert- / Referenzlinie:** Optional gestrichelte Durchschnittslinie oder frei gesetzter Referenzwert mit dezenter Beschriftung.
  * **Titel & Achsen-Einheit:** Optionale Felder für Diagrammtitel und Y-/X-Achsen-Einheit (z. B. `Tsd.`, `%`, `mm`).
  * **Automatische Achsenteilung:** „Schöne“ Rundungsschritte (`1 / 2 / 5 × 10ⁿ`), betonte Nulllinie bei negativen Werten und dynamische Randberechnung, sodass lange Beschriftungen nicht abgeschnitten werden.

### 3.5 Native Djot-Syntax, Export & Editor-Komfort
* **Natives, lektoratssicheres Djot im Manuskript:**
  Block-Attribute stehen gemäß Djot-Spezifikation (und `jotdown`-Parser) **vor** dem `::: chart`-Block; die CSV-Daten liegen im ```` ```csv ````-Codeblock, damit Lektorats-Plugins (`mikrotypografie.py`, `fuellwoerter.py`, `komma_lektorat.py`, `format_pruefung.py`) sowie Djot-Inline-Formatierungen (`_`, `*`) die Rohdaten niemals antasten:

  ````djot
  {typ=saeulen stil=print .zentriert width="90%" schraffur=ja minmax=ja titel="Besucherzahlen" einheit="Tsd."}
  ::: chart
  ```csv
  Jahr;Frühjahr;Herbst
  2024;12,4;15,8
  2025;14,1;18,2
  2026;16,5;21,0
  ```

  Besucherzahlen der Stadtbibliothek 2024–2026
  Quelle: Stadtarchiv
  :::
  ````
* **Fehlertoleranter Parser:** Akzeptiert beim Einlesen zusätzlich auch handgeschriebene Blöcke ohne ```` ```csv ````-Fence sowie die Kurzform `::: chart {...}` und deutsche Stil-Aliase (`druck`, `farbig`, `technik`).
* **Export-Pipeline:** Der Export-Preprocessor (`priority=30`) rendert `::: chart`-Blöcke deterministisch (Content-Hash) als SVG in den temporären Diagramm-Cache und ersetzt den Block durch eine reguläre Djot-Abbildung `![Unterschrift](...svg){...}` — identisch zu `::: diagramm`, sodass Typst-Abbildungsnummerierung, Rahmen, Quellenzeile, HTML/ePub und DOCX/ODT automatisch funktionieren.
* **Editor-Integration (API v2.1):**
  * Einklappbare Kapseln für `::: chart` (z. B. `◔ Säulen · Besucherzahlen · 3 Zeilen × 2 Serien`).
  * Hover-Vorschau mit Diagrammtyp, Abmessungen und Bearbeitungshinweis.
  * Doppelklick / Strg+Klick öffnet den Dialog direkt auf Reiter 2 mit allen Daten und Optionen.

---

## 4. Akzeptanzkriterien

1. Markierte Zellen aus Excel oder LibreOffice Calc lassen sich per Klick auf *Aus Zwischenablage* direkt ins Datenraster übernehmen, transponieren und sofort als SVG-Vorschau anzeigen.
2. `.csv` (UTF-8 / UTF-8-SIG / CP1252), `.tsv`, `.xlsx` (inkl. mehrerer Blätter, Shared Strings und leerer Zwischenzellen) und `.ods` (inkl. wiederholter Spalten/Zeilen) werden ohne Fremdpakete sauber eingelesen.
3. Alle 6 Diagrammtypen (`saeulen`, `balken`, `linie`, `kreis`, `streu`, `zeitspanne`) erzeugen valides SVG ohne `<foreignObject>`, das sowohl im Qt-Dialog (`QSvgRenderer`) als auch im Typst-PDF-Export identisch dargestellt wird.
4. Im Stil `print` mit aktiver Schraffur sind mindestens 6 Serien über `<pattern>`-Schraffuren klar unterscheidbar (in Grafik und Legende).
5. Ein eingefügter `::: chart`-Block wird im Editor automatisch als Kapsel gefaltet, zeigt einen Hover-Tooltip, öffnet sich per Doppelklick verlustfrei auf Reiter 2 und wird von Lektorats-Plugins (`mikrotypografie.py` etc.) nicht verfälscht.
6. Bei ungültigen, leeren oder beschädigten Dateien/Tabellen stürzt weder Dialog noch Export ab; es erscheint eine ruhige, verständliche Meldung.
7. Deaktivieren oder Neuladen des Plugins räumt geöffnete Dialoge und Registrierungen sauber ab (`ctx.on_unload`).

---

## 5. Randfälle & bekannte Grenzen

* **Leere oder rein textliche Datenspalten:** Keine Division durch Null; klare Statusmeldung statt Absturz.
* **Negative Werte & Nullwerte:** Bei Säulen, Balken und Linien wird die Nulllinie sichtbar gezogen; im Kreis-/Donut-Diagramm werden negative Werte ignoriert und mit einem Hinweis gemeldet.
* **Sonderzeichen & Umlaute:** Alle Beschriftungen, Titel, Einheiten und Quellen werden XML-sicher maskiert (`&`, `<`, `>`, Anführungszeichen).
* **Excel-Datumsseriennummern:** `.xlsx`-Dateien speichern Daten intern oft als Ganzzahlen (z. B. `45658`) mit Nummernformat-Styles. Der schlanke Standardbibliothek-Reader liest primär Zellwerte und Text; für Datumsbeschriftungen empfiehlt sich Text- oder Jahreszahl-Format (bekannte Grenze, bei erkannten Standard-Datums-Style-IDs optional als Hinweis dokumentierbar).
* **Beschädigte ZIP-/XML-Dateien:** Kaputte `.xlsx`/`.ods`-Archive werden ohne Entpacken auf die Festplatte abgefangen (`BadZipFile`, `KeyError`, `ParseError`).
