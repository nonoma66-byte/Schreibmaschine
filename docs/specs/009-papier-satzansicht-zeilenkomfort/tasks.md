# Tasks 009: Papier-Satzansicht & Zeilenkomfort (Live-Ausrichtung, Blocksatz & Strg+J)

* **Spec:** `docs/specs/009-papier-satzansicht-zeilenkomfort/spec.md`
* **Plan:** `docs/specs/009-papier-satzansicht-zeilenkomfort/plan.md`

---

## Etappe 1 — Reine Textlogik (`core/text_layout_utils.py`)
- [x] **T1.1** Neues Modul `core/text_layout_utils.py` anlegen mit `compute_block_alignments(lines, justify_preview)`:
  * Erkennt YAML-Frontmatter, Fenced Codeblöcke (`` ``` `` / `~~~`), Überschriften (`#`–`######`), Tabellenzeilen (`|…|`) sowie geschlossene Container `::: zentriert` und `::: rechts` (inkl. `{.zentriert}` / `{.rechts}` und verschachtelten Zäunen).
  * Unvollständige (noch ungeschlossene) Ausrichtungs-Container richten den Folge-Text defensiv nicht aus.
  * Begrenzungszeilen (`::: …`) bleiben ruhig linksbündig (`"left"` / `"default"`).
- [x] **T1.2** `is_in_protected_block(lines, line_idx)` implementieren (erkennt Zeilen im YAML-Frontmatter oder in Codeblöcken).
- [x] **T1.3** `join_two_lines_smart(line_a, line_b)` und `join_lines_smart(text)` implementieren:
  * Absatzgrenzen über Leerzeilen erhalten,
  * Trennstrich-Entfernung bei `Wort-\ntrennung` → `Worttrennung`,
  * Erhalt echter Bindestriche bei `Nord-\nOst` → `Nord-Ost` sowie Ergänzungsbindestrichen (`Buch-\nund Satzwerkstatt` → `Buch- und Satzwerkstatt`).
- [x] **Test 1:** Unit-Tests in `tests/test_spec009_layout_and_join.py` für alle Ausrichtungsregeln, ungeschlossene Container, geschützte Blöcke und alle `Strg+J`-Trennstrich-Fälle.

## Etappe 2 — Editor-Integration (`ui/editor.py`)
- [x] **T2.1** `TypewriterEditor` um `justify_preview`, `set_justify_preview(enabled)`, entprellten `_layout_align_timer` (80 ms) und `_apply_visual_alignments()` erweitern:
  * Nutzt `doc.defaultTextOption()` (`AlignJustify` vs. `AlignLeft`) + Diff-Update nur für abweichende Blöcke ohne Verlust des 138 %-Zeilenabstands.
  * Fast-Path bei leerem Undo-Stack (`setUndoRedoEnabled(False)` → Update → `True`) und Erhalt von `doc.isModified()`.
  * Nach Layout-Wechsel im Walzen-Modus (`F9`) Ausrichtung per `_align_cursor_to_platen` nachführen; bei `setPlainText()`, Schriftartwechsel und Zoom sauber aktualisieren.
- [x] **T2.2** `undo()` und `redo()` (inkl. `StandardKey.Undo` / `StandardKey.Redo` im `keyPressEvent`) so absichern, dass reine Alignment-Format-Schritte ohne Rohtextänderung beim `Strg+Z` / `Strg+Y` unsichtbar übersprungen werden.
- [x] **T2.3** `join_lines()` in `TypewriterEditor` implementieren:
  * Funktioniert mit Auswahl (absatzweise über die betroffenen Zeilen) und ohne Auswahl (zieht nächste nicht-leere Zeile heran).
  * Schützt YAML-Kopf und Codeblöcke bei Aufruf ohne Auswahl.
  * Läuft als ein atomarer `beginEditBlock()`…`endEditBlock()`-Schritt (1× `Strg+Z` stellt alles wieder her).
- [x] **Test 2:** Headless-Qt-Tests (`QT_QPA_PLATFORM=offscreen`) in `tests/test_spec009_layout_and_join.py` für Live-Ausrichtung (`::: zentriert` / `::: rechts`), `isModified == False`, sauberes `Strg+Z`/`Strg+Y`, Blocksatz-Ausnahmen, Live-`\u00AD`-Umbruch, `join_lines()` + `Strg+Z` sowie Performance-Test (> 10.000 Wörter).

## Etappe 3 — Persistenz & UI-Verdrahtung (`core/settings.py`, `ui/view_panel.py`, `ui/main_window.py`)
- [x] **T3.1** `core/settings.py`: `AppSettings.justify_preview: bool = False` ergänzen (`to_dict()` & defensives `load()`).
- [x] **T3.2** `ui/view_panel.py`: Checkable Button `btn_justify` („Blocksatz“, mit Tooltip) im Abschnitt *Ansicht & Mechanik* ergänzen.
- [x] **T3.3** `ui/main_window.py`:
  * `act_justify` im Menü *Ansicht* und `view_panel.btn_justify` über `_set_justify_preview(enabled, persist=True)` signal-schleifenfrei synchronisieren und beim Programmstart aus `self.settings.justify_preview` laden.
  * Menü *Bearbeiten* um *Zeilen zusammenfassen (Strg+J)* ergänzen, globalen Shortcut `Ctrl+J` registrieren und *Zeilen zusammenfassen* + *Blocksatz-Vorschau umschalten* in die Befehlspalette (`Strg+P`) aufnehmen.
- [x] **Test 3:** Persistenz-Test (`AppSettings` Roundtrip & Default-Fallback) sowie vollständige Testsuite (`uv run pytest`) ohne Regressionen ausführen.
