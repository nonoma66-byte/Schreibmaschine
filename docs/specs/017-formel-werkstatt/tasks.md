# Tasks 017 — Formel-Werkstatt (`plugins/formel_werkstatt.py`)

- [x] **T1:** `assets/templates/formel_style.typ` erstellen und mit `typst compile` (nummeriert, unnummeriert, mit Label & Querverweis, mit Beschreibung) verifizieren.
- [x] **T2:** Export-Preprocessor (`::: formel` → Typst / HTML-Fallback) und Parser-Round-Trip in `plugins/formel_werkstatt.py` umsetzen und mit Unit-Tests absichern.
- [x] **T3:** Offline-Live-Vorschau (Hintergrund-Worker mit Debounce, Cache, Typst→SVG in `QSvgWidget`, Graceful Fallback ohne Typst/Pandoc) implementieren.
- [x] **T4:** `FormulaEditorDialog` mit Baustein-Reitern (*Basis*, *Analysis & Matrix*, *Griechisch & Symbole*, *Physik & Chemie*, *Vorlagen*), Cursor-Sprung, Modus-Umschalter und Round-Trip-Vorbefüllung (`_loading`-Flag) umsetzen.
- [x] **T5:** Plugin-Registrierung (`add_command`, Kontextmenü, `register_capsule_provider`, `register_element_handler`, `register_hover_provider`, `on_export_options`, `on_unload`) verdrahten.
- [x] **T6:** End-to-End-Prüfung (Typst-PDF-Kompilierung, HTML-Fallback, Dialog-Test im Offscreen-Modus, Live-Reload-Prüfung).
