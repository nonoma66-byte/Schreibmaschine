# Plan 014: Import-Formatprüfung & Fußnoten-Bereinigung (`plugins/format_pruefung.py`)

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **Ziel-Release:** v5.2.0
* **Architektur-Leitplanken:** Verfassung Artikel 1, 2, 3, 5, 6, 9 (`constitution.md`)

---

## 1. Architektur-Übersicht

Die gesamte Logik liegt entkoppelt in einem einzelnen Lektorats-Plugin `plugins/format_pruefung.py` (keine Kernänderungen erforderlich — nutzt bestehende Plugin-API-v2.1-Schnittstellen `ctx.add_command`, `ctx.add_panel_button`, `ctx.set_highlights`, `ctx.clear_highlights`, `ctx.add_bib_entry`, `ctx.on`, `ctx.on_unload` sowie `join_two_lines_smart` aus `core/text_layout_utils.py`):

```text
plugins/format_pruefung.py  (Kategorie: "Lektorat", API v2.1)
  ├── _mask_protected(text)               (längentreuer Schutz: YAML, Code, Tabellen, {...}, {% ... %})
  ├── scan_format_issues(text, rules)     (5 sichere Korrekturregeln + 2 reine Warnhinweise)
  ├── scan_footnotes(text)                (alle Verweise [^x] & mehrzeilige Definitionen [^x]: ...)
  ├── renumber_footnotes_text(text)       (kollisionsfreie Umnummerierung auf 1, 2, 3, …)
  ├── classify_footnote_as_literature()   (Offline-Heuristik für Literatur- vs. Inhalts-Fußnoten)
  ├── parse_literature_footnote()         (Offline-Extraktion Autor/Titel/Jahr/Ort/Verlag/Präfix/Locator + ASCII-Key)
  ├── replace_footnote_with_citation()    (ersetzt [^x] -> [vgl. @key, S. …] & entfernt Definition sauber)
  └── FormatCheckDialog(QDialog)          (2 Reiter, Theme-konform, 1 Undo-Schritt je Aktion, on_unload-Hygiene)
```

---

## 2. Betroffene Dateien
1. **`plugins/format_pruefung.py`** *(neu)*
2. **`tests/test_spec014_format_pruefung.py`** *(neu)*
   * Unit-Tests für Maskierung, alle 7 Formatprüf-Regeln, Bindestrich-Schutz, Fußnoten-Neunummerierung (inkl. Mehrfachverweisen & mehrzeiligen Definitionen), Literatur-Erkennung & BibTeX-Parser (inkl. Umlaut-Keys & Kollisionen) sowie Zitat-Ersetzung.
   * Headless-Qt-Tests für 1-Undo-Schritt-Garantie, `ctx.add_bib_entry`-Roundtrip in `literatur.bib`, Highlighting und sauberes `on_unload`.
