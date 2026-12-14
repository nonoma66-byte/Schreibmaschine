# Tasks 014: Import-Formatprüfung & Fußnoten-Bereinigung

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **Zugehöriger Plan:** [`plan.md`](plan.md)

---

## Etappe 1 — Prüf-Engine, Fußnoten-Werkzeuge & UI (`plugins/format_pruefung.py`)
- [x] Längentreue Maskierung `_mask_protected(text)` für YAML, Codeblöcke, Inline-Code, Tabellen, `{...}`-Attribute und `{% ... %}`-Notizen.
- [x] Formatprüf-Engine `scan_format_issues(...)` für alle 5 sicheren Regeln (`multi_space`, `blank_lines`, `space_before_punct`, `hyphen_break`, `import_escapes`) und 2 reine Hinweise (`heading_jump`, `footnote_orphan`).
- [x] Fußnoten-Scanner (`scan_footnotes`), lückenlose Neunummerierung (`renumber_footnotes_text`), Literatur-Heuristik (`classify_footnote_as_literature`), BibTeX-Feld-Parser (`parse_literature_footnote` inkl. ASCII-Key-Normalisierung & Kollisionsschutz) und Zitat-Ersetzung (`replace_footnote_with_citation`).
- [x] Nicht-modaler 2-Reiter-Dialog `FormatCheckDialog` (Theme-konform, 1-Undo-Schritt via `beginEditBlock`/`endEditBlock`, Editor-Highlighting, `ctx.add_bib_entry`-Anbindung, Lektorat-Panel-Button & `on_unload`-Hygiene).

## Etappe 2 — Automatisierte Tests & Verifikation
- [x] `tests/test_spec014_format_pruefung.py` schreiben und ausführen (Maskierung, Regeln, Bindestriche, Neunummerierung, BibTeX-Parser, 1-Undo-Schritt, `literatur.bib`-Roundtrip, `on_unload`).
