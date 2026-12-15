# Tasks 018 — Diagramm- & Mermaid-Werkstatt (`plugins/diagramme.py`)

- [x] **T1:** `core/mermaid_svg.py` erstellen: reiner Python→SVG-Renderer (ohne `<foreignObject>`) für `flowchart`/`graph` (`TD`, `TB`, `LR`, `RL` inkl. Subgraphs, Knotenformen, Kantenlabels und TaxoLang-Stammbäume) mit 3 Buchsatz-Presets (`print`, `pastel`, `tech`).
- [x] **T2:** `core/mermaid_svg.py` um `sequenceDiagram` sowie einfache `mindmap`/`timeline` erweitern und per Unit-Tests + `typst compile` (SVG-Einbettung in PDF) verifizieren.
- [x] **T3:** `plugins/diagramme.py` Export-Preprocessor (`priority=30`) für ```` ```mermaid ```` und `::: diagramm {...}` inkl. deterministischem Temp-SVG-Cache, optionalem Sidecar-Aufruf (`mmdc` mit `htmlLabels: false`) und HTML/ePub-Kompatibilität umsetzen.
- [x] **T4:** `DiagramEditorDialog` mit Split-Ansicht (Mermaid-Editor + Vorlagen + `QSvgWidget`-Live-Vorschau), Layout-Optionen, „Als SVG in bilder/ speichern…“ und Round-Trip-Vorbefüllung (`_loading`-Flag) implementieren.
- [x] **T5:** Plugin-Registrierung (`add_command`, Kontextmenü, `register_capsule_provider`, `register_element_handler`, `register_hover_provider`, `on_unload`) verdrahten.
- [x] **T6:** End-to-End-Prüfung mit realem TaxoLang-Stammbaum (`flowchart TD`), Sequenzdiagramm, Mindmap, Typst-PDF-Kompilierung (visuelle PNG-Prüfung) und Dialog-Tests im Offscreen-Modus.
