# Plan 018 — Diagramm- & Mermaid-Werkstatt (`plugins/diagramme.py`)

## 1. Architekturüberblick
Die Diagramm-Werkstatt wird als modulares Plugin nach **Plugin-API v2.1** umgesetzt. Um Code-Übersichtlichkeit zu wahren, kann der reine Python→SVG-Renderer entweder in einem internen Hilfsmodul (oder sauber strukturierten Abschnitten in `plugins/diagramme.py`, da `build.ps1` alle `.py`-Dateien aus `plugins/` synchronisiert — Achtung: keine Unterordner in `plugins/`, damit `PluginManager` keine Hilfsdatei als eigenes Plugin lädt! Lösung: entweder alles sauber gegliedert in `plugins/diagramme.py` oder ein kleines reines Kern-Helfermodul `core/mermaid_svg.py` ohne Plugin-Abhängigkeit, das auch andere Plugins/Vorschauen wiederverwenden können).

> **Architektur-Entscheidung:** Ein schlankes, komplett unabhängiges Modul **`core/mermaid_svg.py`** (nur Python-Stdlib, keine UI-/Plugin-Imports) + **`plugins/diagramme.py`** (UI-Dialog, Export-Hook, Kapseln, Sidecar-Bridge) hält beides sauber getrennt, vermeidet doppelte Plugin-Einträge im Plugin-Manager und erlaubt sogar eine spätere Nutzung in der Papier-Lesevorschau (`papier_vorschau.py`)!

### Betroffene / Neue Dateien
1. **`core/mermaid_svg.py`** *(neu, reine Stdlib, ~400–550 Zeilen)*:
   * `render_mermaid_to_svg(source: str, *, theme_preset: str = "print") -> tuple[str, str | None]` (gibt `(svg_xml, warning)` zurück).
   * **Parser & Layout-Engines:**
     * **Flowchart-Engine (`flowchart`/`graph` `TD`/`TB`/`LR`/`RL`):**
       * Tokenisiert Knoten (`A[Text]`, `B(Text)`, `C{Frage}`, `D((Kreis))`, `E([Start])`), Kanten (`-->`, `-.->`, `==>`, `---`, mit Label `|...|` oder `-- ... -->`) und `subgraph ... end`.
       * Berechnet Ebenen per modifizierter topologischer Sortierung (zyklensicher!), ordnet Knoten je Ebene per Barycenter-Heuristik, berechnet Box-Breiten aus Textlänge/Zeilenumbrüchen (`<br/>` / `\n`) und zeichnet saubere SVG-Pfade inkl. Pfeilspitzen (`<marker>`) und Kantenlabels mit weißer Maskierung.
     * **Sequence-Engine (`sequenceDiagram`):**
       * Extrahiert Akteure, Lebenslinien, horizontale Nachrichtenpfeile (durchgezogen/gestrichelt) und `Note left/right/over`.
     * **Mindmap-/Timeline-Engine (`mindmap`, `timeline`):**
       * Einrückungsbasierter Baum bzw. horizontaler/vertikaler Zeitstrahl als SVG.
   * **Design-Presets (`print`, `pastel`, `tech`):**
     * Saubere Farbpaletten, `font-family` passend zum Buchsatz, gültiges `viewBox` + `width`/`height` in `pt`/`px` (Typst-SVG-kompatibel: **keine** `<foreignObject>`-Tags, da Typst SVG-`<foreignObject>` ignoriert — stattdessen reines `<text>` / `<tspan>`!).
2. **`plugins/diagramme.py`** *(neu)*:
   * `PLUGIN_META`: Kategorie `"Quellen & Medien"`, Version `"1.0"`.
   * **Optionaler Sidecar-Adapter:**
     * Prüft bei Konfiguration (oder für nicht eingebaute Diagrammtypen wie `gantt`, `erDiagram`, `classDiagram`, `stateDiagram`) auf lokales `mmdc` (oder konfiguriertes CLI-Tool) per `subprocess.run(..., timeout=15, creationflags=CREATE_NO_WINDOW)`.
   * **Export-Preprocessor (`priority=30`, läuft vor `bilder.py` & `exporter.py`):**
     * Erkennt sowohl `::: diagramm {...} ... :::` als auch alleinstehende ```` ```mermaid ... ``` ````-Blöcke (ignoriert verschachtelte/fremde Codeblöcke).
     * Rendert deterministisch nach SHA-1-Hash in ein temporäres SVG (abgelegt in `options.resource_dir` / Temp-Ordner; `core/exporter.py` lokalisiert lokale Bilder via `_localize_typst_local_images` automatisch in den Typst-Root!).
     * Ersetzt den Block durch sauberes Djot: `![Unterschrift](<svg_path>){.zentriert width="85%" ...}` (mit den neuen quotierten Djot-Attributen!).
     * Aufräumen der temporären Export-SVGs nach Export bzw. in `ctx.on_unload`.
   * **Visueller Dialog (`DiagramEditorDialog`):**
     * Links: Vorlagen-Dropdown, Schnell-Buttons (Knoten, Entscheidung, Pfeil, Subgraph), Monospace-Editor (`QPlainTextEdit`).
     * Rechts: `QSvgWidget` mit direkter Live-Vorschau (über `QByteArray(svg.encode("utf-8"))`, 150 ms Debounce — flüssig & sofort!).
     * Unten: Stil-Preset, Breite, Ausrichtung, Rahmen-Checkbox, Gesamtunterschrift, Quellenzeile, Button „Als SVG in bilder/ speichern…“.
     * `_loading`-Flag beim Vorbefüllen bestehender Blöcke (Art. 5).
   * **Editor-Integration (API v2.1):**
     * `ctx.add_command(...)` (`Ctrl+Alt+D`), Kontextmenü-Eintrag, Schreiben-Panel-Integration.
     * `ctx.register_capsule_provider("diagramm", ...)` + `ctx.register_element_handler("div:diagramm", ...)` + `ctx.register_hover_provider("div:diagramm", ...)`.
     * `ctx.on_unload(...)` für sauberes Abräumen.

## 2. Typst-SVG-Kompatibilität (kritischer Prüfpunkt!)
* **Kein `<foreignObject>` im SVG:** Typsts integrierter SVG-Renderer (`usvg`) unterstützt `<text>`/`<tspan>`, ignoriert aber HTML-in-SVG (`<foreignObject>`). Unser eingebauter Renderer erzeugt daher ausschließlich reines SVG 1.1 mit `<rect>`, `<polygon>`, `<circle>`, `<path>`, `<line>`, `<marker>` und `<text>`/`<tspan>` — das rendert in **Typst, QtSvg, Browser (HTML/ePub) und LibreOffice/Word** absolut identisch und gestochen scharf!
* **Hinweis bei `mmdc` (Sidecar):** `mmdc` erzeugt standardmäßig `<foreignObject>` für HTML-Labels, sofern man nicht `htmlLabels: false` in der Mermaid-Konfiguration mitgibt. Unser Sidecar-Aufruf setzt daher automatisch eine temporäre Config mit `{"flowchart": {"htmlLabels": false}}`, damit auch `mmdc`-SVGs in Typst-PDF fehlerfrei Text anzeigen!

## 3. Nuitka- & Verfassungs-Prüfpunkte
* **Keine neuen Drittanbieter-Pakete:** `core/mermaid_svg.py` nutzt nur Python-Standardbibliothek (`re`, `math`, `html`, `dataclasses`).
* **Temporäre Dateien:** Export-SVGs werden im temporären Benutzerverzeichnis (`tempfile.gettempdir()`) erzeugt und über `_localize_typst_local_images` von `core/exporter.py` sauber eingebunden — niemals Schreibzugriffe ins Installationsverzeichnis (Art. 4).
* **Rückwärtskompatibilität:** Bestehende Dokumente ohne Mermaid bleiben unberührt; deaktiviertes Plugin belässt ```` ```mermaid ```` als regulären Codeblock.
