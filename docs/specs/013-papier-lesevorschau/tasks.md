# Tasks 013: Umschaltbare Papier-Lesevorschau

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **Zugehöriger Plan:** [`plan.md`](plan.md)

---

## Etappe 1 — Natives `render_html` in `djot_core` & Python-Fallback in `core/djot_engine.py`
- [x] `djot_core/src/lib.rs`: `render_html(text: &str) -> String` via `jotdown::html::render_to_string` ergänzen und Modul neu kompilieren (`uv sync --reinstall-package djot-core`).
- [x] `core/djot_engine.py`: `render_html(text: str) -> str` mit vollständigem Graceful Fallback `_fallback_render_html(text)` implementieren.

## Etappe 2 — Plugin `plugins/papier_vorschau.py`
- [x] YAML-Titelkopf-Extraktion, Lektorats-Modi (*Reinfassung* vs. *Änderungen sichtbar*), BibTeX-Kurzbeleg-Auflösung und `=typst`-Tabellen-Brücke implementieren.
- [x] `QTextBrowser`-kompatibles Theme-CSS (Papierblatt, Überschriften, Tabellen, Ausrichtungen `zentriert`/`rechts`, Feinsatz-Klassen, Fußnoten, Bilder mit `baseUrl`).
- [x] `PaperPreviewWidget` mit schlanker Kopfleiste (Zurück `F5`, Buch-Serif/Schreibmaschine, Blocksatz, Lektorat-Umschalter, Zoom, Wortzahl/Lesezeit), `Esc`- & Doppelklick-Rücksprung, externen Links im Browser und Live-Update bei Kapitelwechsel.
- [x] Registrierung über `ctx.register_view_mode("papier_vorschau", ..., shortcut="F5")` + Ansicht-Panel-Button + `on_theme_changed` + `on_unload`.

## Etappe 3 — Automatisierte Tests & Verifikation
- [x] `tests/test_spec013_papier_vorschau.py`:
  - [x] `djot_core.render_html` + Python-Fallback-Test (simuliert ohne natives Modul).
  - [x] Lektorat-Modi (*Reinfassung* vs. *Änderungen sichtbar*), YAML-Kopf, Ausrichtungen, Feinsatz, BibTeX-Kurzbelege & `=typst`-Tabellen.
  - [x] Performance-Test mit 10.000 Wörtern (< 150 ms).
  - [x] Headless-Qt-Test für `register_view_mode`, Toggle Editor ↔ Vorschau, Theme-Wechsel und `on_unload`-Hygiene.
- [x] Bestehende `djot_core`- & Editor-Tests prüfen (`pytest`).
