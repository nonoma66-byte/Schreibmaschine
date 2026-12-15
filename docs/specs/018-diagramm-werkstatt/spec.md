# Spec 018 — Diagramm- & Mermaid-Werkstatt (`plugins/diagramme.py`)

## 1. Ziel & Motivation
In Sachbüchern, Dokumentationen, Handbüchern und bei TaxoLang-Importen fallen regelmäßig **Flussdiagramme, Organigramme, Stammbäume und Ablaufdiagramme** an. SchreibmaschinePY erzeugt über `core/taxolang_engine.py` und den Fach-Import-Dialog (`ui/fach_import_dialog.py`) sogar bereits fertige Mermaid-Stammbäume (`flowchart TD`), die beim Export bislang jedoch nur als einfacher Codeblock ausgegeben werden.

Mit der **Diagramm-Werkstatt** werden Mermaid-Diagramme im Manuskript (```` ```mermaid ```` sowie `::: diagramm`) vollautomatisch als gestochen scharfe **Vektorgrafiken (SVG)** gerendert — **100 % offline ab Werk**, kompatibel mit **Typst-PDF, HTML, ePub und Word/ODT**, und komfortabel bearbeitbar in einem visuellen Dialog mit Live-SVG-Vorschau.

## 2. Syntax im Manuskript (Plaintext-First)
Das Plugin unterstützt zwei saubere, standardnahe Djot-Schreibweisen:
1. **Standard-Mermaid-Codeblock** (z. B. direkt aus TaxoLang-Importen oder externen Tools):
   ````djot
   ```mermaid
   flowchart TD
     A[Start] --> B{Prüfung}
     B -->|Ja| C[Export]
     B -->|Nein| D[Korrektur]
   ```
   ````
2. **Erweiterter Diagramm-Block mit Abbildungs-Metadaten** (für Bildunterschrift, Breite, Ausrichtung, Rahmen, Quelle):
   ````djot
   ::: diagramm {width="85%" .zentriert rahmen=false}
   ```mermaid
   flowchart LR
     Manuskript[Djot-Manuskript] --> Pandoc --> Typst --> PDF[Druck-PDF]
   ```

   Export-Pipeline von SchreibmaschinePY
   Quelle: Eigene Darstellung
   :::
   ````
   * *Plaintext-Garantie (Art. 1):* Auch ohne Plugin bleibt das Manuskript jederzeit lesbares, gültiges Djot/Mermaid.

## 3. Rendering-Strategie (100 % Offline-First + Sidecar-Erweiterung)
1. **Eingebauter 100%-Offline-Renderer (Python → SVG, null externe Abhängigkeiten):**
   Deckt die im Buchsatz wichtigsten Mermaid-Typen sofort, schnell und ohne Zusatzprogramme ab:
   * **`flowchart TD` / `TB` / `LR` / `RL` / `graph TD/LR`** *(inkl. TaxoLang-Stammbäume!)*:
     * Knotenformen: Rechteck `[...]`, abgerundet `(...)`, Stadion `([...])`, Raute `{...}`, Kreis `((...))`.
     * Kanten: Pfeil `-->`, gestrichelt `-.->`, dick `==>`, ungerichtet `---`, Kantenbeschriftungen `-->|Text|` und `-- Text -->`.
     * Gruppen (`subgraph Titel ... end`) sowie geschichtetes hierarchisches Auto-Layout (Ebenen-Zuweisung + einfache Kreuzungsminimierung + saubere orthogonale/Bezier-Pfeile).
   * **`sequenceDiagram`:**
     * Akteure (`participant`, `actor`), Nachrichtenpfeile (`->>`, `-->>`, `->`, `-->`), Aktivitäts-/Lebenslinien, Notizen (`Note over ...`).
   * **`mindmap` / einfache `timeline`:**
     * Eingerückte Baum-/Zeitstrahl-Darstellung im ruhigen Buchsatz-Stil.
   * **Buchsatz-Design-Stile (wählbar):**
     * *Druck / Klassisch* (ruhiges Schwarz/Grau, CMYK-freundlich, Serifen-/Sans-Schrift, perfekt für Buch- & Jahrbuchdruck),
     * *Dezent Farbig* (sanfte Pastelltöne passend zu SchreibmaschinePY-Themes),
     * *Technik / Blueprint* (klare Kontraste für Fachdokumentation).
2. **Optionaler Sidecar-Renderer (Art. 3, Opt-in in Plugin-Einstellungen):**
   * Erkennt automatisch (oder über konfigurierbaren Pfad) optional installierte lokale CLI-Werkzeuge wie **`mmdc` (Mermaid-CLI)**, **`d2`** oder **Graphviz `dot`** für erweiterte Diagrammtypen (Gantt, ER-Diagramm, State, Class, Pie).
   * Bei fehlendem Sidecar greift stets defensiv der eingebaute Offline-Renderer (bzw. bei unbekanntem Diagrammtyp ein sauberer, fehlertoleranter Hinweis ohne Export-Abbruch).

## 4. Funktionsumfang & User Stories
1. **Diagramm-Dialog (`DiagramEditorDialog`):**
   * Split-Ansicht: links Mermaid-Quelltext + Vorlagen-Auswahl (*Flussdiagramm*, *Entscheidungsbaum*, *Sequenzdiagramm*, *Organigramm/Stammbaum*, *Zeitleiste*) + Schnell-Einfüge-Buttons für Knoten/Pfeile; rechts **echte Live-SVG-Vorschau** (`QSvgWidget`, sofortige Aktualisierung ohne Wartezeit).
   * Einstellungen für **Stil** (*Druck/Klassisch*, *Dezent Farbig*, *Technik*), **Breite** (`100%`, `85%`, `70%`, `12cm`, …), **Ausrichtung**, **Rahmen**, **Bildunterschrift** und **Quellenzeile**.
   * Export-Button im Dialog: *„Als SVG in bilder/ speichern“* (falls man ein Diagramm auch separat weiterverwenden möchte).
2. **Export in alle Formate:**
   * Der Export-Preprocessor (`priority=30`) rendert jedes Diagramm deterministisch (Content-Hash) in eine `.svg`-Datei im temporären Export-Verzeichnis (bzw. Ressourcenordner) und ersetzt den Block durch eine reguläre Djot-Abbildung `![Unterschrift](_sm_diag_<hash>.svg){...}` (mit `width="..."`, `.zentriert`, `.ohne-rahmen`, `quelle="..."`).
   * Dadurch greifen automatisch **alle bestehenden SchreibmaschinePY-Mechanismen**: Typst-Abbildungsnummerierung (`Abb. 1`), Rahmen-Styling (`image_style.typ`), HTML/ePub-Einbettung und DOCX/ODT-Export!
3. **Editor-Integration (API v2.1):**
   * `::: diagramm`- und ```` ```mermaid ````-Blöcke lassen sich als aufgeräumte Kapseln darstellen (`❖ Diagramm: Flowchart (6 Knoten)`).
   * Doppelklick / Strg+Klick öffnet den Block vorbefüllt im Diagramm-Dialog.
   * Hover-Vorschau zeigt Knotenanzahl, Typ und Bearbeitungshinweis.

## 5. Akzeptanzkriterien
* TaxoLang-generierte `flowchart TD`-Blöcke werden ohne manuelle Nachbearbeitung beim PDF- und HTML-Export als lesbare, überlappungsfreie Vektorgrafik gerendert.
* Der eingebaute Offline-Renderer funktioniert ohne Internet, ohne Node.js und ohne Zusatzprogramme.
* Umlaute, Sonderzeichen (`&`, `<`, `>`, Anführungszeichen) und mehrzeilige Knotenlabels (`<br/>` / `\n`) werden XML-sicher in SVG ausgegeben.
* Fehlerhafte Mermaid-Syntax bringt weder Dialog noch PDF-Export zum Absturz (ruhige Fehlermeldung + Fallback).

## 6. Randfälle & Verfassungsprüfung
* **Art. 1 (Plaintext-First):** Reines Mermaid in Djot, keine binären Daten im Manuskript.
* **Art. 2 (100 % Offline):** Eingebauter Python→SVG-Renderer läuft komplett lokal ohne Netz; optionale Sidecars ebenfalls lokal.
* **Art. 3 (Schlanker Nuitka-Kern):** Nur Python-Standardbibliothek + `PySide6.QtSvg` (bereits im Build). Kein Chromium, kein Node.js, kein `graphviz`-Python-Zwang.
* **Art. 4 (Pfad-Disziplin):** Temporäre Render-SVGs landen nie im Programmordner, sondern im Temp-Ordner bzw. Projekt-Export-Temp.
* **Art. 5 & 6 (Entkopplung & Hygiene):** Reine Nutzung der Plugin-API v2.1; `ctx.on_unload(...)` räumt temporäre Dateien und Fenster sauber ab.
