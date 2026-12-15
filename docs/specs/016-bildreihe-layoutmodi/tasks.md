# Tasks 016 — Bildreihen-Layoutmodi (`::: bildreihe`)

- [x] **T1:** Spec, Plan und Tasks unter `docs/specs/016-bildreihe-layoutmodi/` anlegen.
- [x] **T2:** `#bildreihe` in `assets/templates/jahrbuch_bausteine.typ` um `modus` (`klassisch`, `proportional`, `einpassen`, `kacheln`), `ausrichtung`, `spalten` und `zeilenabstand` mit exakter `layout`/`measure`-Geometrie erweitern.
- [x] **T3:** Export-Preprocessor (`_parse_bildreihe`, `_convert_bildreihe_typst`, `_convert_bildreihe_fallback`, `_HTML_BILDLAYOUT_CSS`) in `plugins/bilder.py` erweitern.
- [x] **T4:** Bildreihen-Reiter in `ImageInsertDialog` (`plugins/bilder.py`) um Anpassung, vertikale Ausrichtung, Abstand, Spaltenzahl, Config-Persistenz und Round-Trip-Vorbefüllung für bestehende `::: bildreihe`-Blöcke erweitern.
- [x] **T5:** Typst-Export mit realen Hoch-/Querformat-Testbildern (`typst compile`) sowie Python-Tests für Parser, Typst-Erzeugung, HTML-Fallback und Dialog-Round-Trip ausführen.
