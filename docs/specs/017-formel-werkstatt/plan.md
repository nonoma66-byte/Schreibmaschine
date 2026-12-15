# Plan 017 — Formel-Werkstatt (`plugins/formel_werkstatt.py`)

## 1. Architekturüberblick
Die Formel-Werkstatt wird als vollständig entkoppeltes Plugin nach **Plugin-API v2.1** umgesetzt (`core/` und `ui/` erhalten keine harten Importe auf das Plugin).

### Betroffene / Neue Dateien
1. **`plugins/formel_werkstatt.py`** *(neu)*:
   * `PLUGIN_META`: Kategorie `"Werkzeuge"` (oder `"Quellen & Medien"`), Version `"1.0"`.
   * **Export-Preprocessor (`priority=40`):**
     * Wandelt `::: formel { ... }` vor Pandoc um:
       * **Typst-PDF (`pdf_book`, `pdf_letter`):**
         * `syntax=typst`: direkter ```` ```=typst ````-Block mit `#sm_formel(label: ..., beschreibung: ...)[ $ ... $ ]`.
         * `syntax=latex` (Standard): wandelt über Pandoc (oder als Djot-Display-Math mit Typst-Wrapper) in eine nummerierte Typst-Gleichung `#math.equation(block: true, numbering: "(1)")[...]` + optional `<eq-...>` Label.
       * **HTML / ePub / DOCX / ODT:** sauberer Djot-Display-Math-Block (`` $$`…`$$ ``) inkl. optionaler Beschreibung und CSS-Styling.
     * Lässt Standard-Inline- (`` $`…` ``) und Display-Math (`` $$`…` ``) unverändert (werden nativ von Pandoc verarbeitet).
   * **Live-Vorschau-Engine (100 % offline):**
     * Nutzt `ctx.run_background(...)` mit Entprellung (`QTimer`, 350 ms) und Generation-Counter (veraltete Ergebnisse werden verworfen).
     * Kompiliert ein minimales Typst-Snippet (`#set page(width: auto, height: auto, margin: 6pt); #set text(size: 13pt); $ ... $`) über `ctx.render_typst(...)` in eine temporäre `.svg`-Datei und zeigt sie in `QSvgWidget` an.
     * Für LaTeX-Eingaben: konvertiert via lokalem `pandoc -f djot -t typst` (mit kleinem In-Memory-Cache nach Eingabestring), Fallback auf leichtgewichtigen Python-LaTeX→Typst-Übersetzer, falls Pandoc fehlt aber Typst vorhanden ist.
   * **Dialog (`FormulaEditorDialog`):**
     * Reiter-Palette für Bausteine (*Basis*, *Analysis & Matrix*, *Griechisch & Symbole*, *Physik & Chemie*, *Eigene Vorlagen*).
     * Code-Eingabefeld (`QPlainTextEdit`, Monospace) mit Cursor-Einfügung (`\frac{¦}{}` springt direkt ins erste Feld).
     * Live-Vorschau-Kasten (`QSvgWidget`) + ruhige Fehler-/Hinweiszeile.
     * Modus-Umschalter (*Inline*, *Abgesetzt*, *Nummerierte Gleichung*), optionales Querverweis-Label (`eq-...`), optionale Legende/Beschreibung, Syntax-Auswahl (*LaTeX / Djot* vs. *Typst*).
     * `_loading`-Flag beim Vorbefüllen bestehender Formeln (Art. 5).
   * **Editor-Integration (API v2.1):**
     * `ctx.add_command(...)` (`Ctrl+Alt+F`), `ctx.add_context_menu_hook(...)`.
     * `ctx.register_capsule_provider("formel", ...)` für `::: formel`-Blöcke.
     * `ctx.register_element_handler("div:formel", ...)` für Doppelklick-Bearbeitung.
     * `ctx.register_hover_provider("div:formel", ...)` für kompakte Vorschau.
     * `ctx.on("on_export_options", ...)` zum automatischen Einbinden von `formel_style.typ` (Typst) bzw. CSS (HTML/ePub).
     * `ctx.on_unload(...)` für sauberes Aufräumen (Timer, offene Dialoge, temporäre SVG-Dateien).
2. **`assets/templates/formel_style.typ`** *(neu)*:
   * Kleines, eigenständiges Typst-Hilfsmodul (~35 Zeilen):
     * `#let sm_formel(body, nummeriert: true, beschriftung: none, label_name: none)`
     * Einheitliche Gleichungsnummerierung `(1)` rechtsbündig, optionale Legende/Erläuterung darunter, kompatibel mit allen Vorlagen (`buch_druck.typ`, `buch_jahrbuch.typ`, `buch_artikel_a4.typ`, `brief_*.typ`).

## 2. Nuitka- & Ökosystem-Prüfpunkte
* **Keine neuen Abhängigkeiten:** `PySide6.QtSvg` ist bereits explizit in `build.ps1` (`--include-module=PySide6.QtSvg`) eingebunden.
* **Asset-Pfad:** `assets/templates/formel_style.typ` wird über `options.typst_imports` vom bestehenden Exporter automatisch mitkopiert (kein `__file__`-Pfad-Hack).
* **Temporärdateien:** Vorschau-SVGs liegen im `tempfile.TemporaryDirectory`, das in `closeEvent` und `ctx.on_unload` sauber gelöscht wird.
* **Plugin-API v2.1:** Keine Änderungen an `core/plugins.py` erforderlich.

## 3. Risiken & Gegenmaßnahmen
* **Pandoc-Latenz bei Live-Vorschau (LaTeX → Typst):** Jeder Tastendruck würde sonst zwei Subprozesse auslösen. *Lösung:* 350-ms-Debounce + LRU-Cache + Hintergrund-Thread (`ctx.run_background`) + Verwerfen veralteter Jobs per Sequenznummer.
* **LaTeX-Chemie (`\ce{...}`):** Pandoc kennt `\ce` nicht immer nativ ohne mhchem. *Lösung:* Im Baustein-Menü saubere Standard-LaTeX-Chemie (`\mathrm{H_2O}`, `\rightleftharpoons`, `^{14}_{6}\mathrm{C}`) verwenden — das funktioniert in Pandoc, Typst, MathML und Word 100 % zuverlässig!
