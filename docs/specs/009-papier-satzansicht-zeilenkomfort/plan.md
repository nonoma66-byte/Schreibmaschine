# Plan 009: Papier-Satzansicht & Zeilenkomfort (Live-Ausrichtung, Blocksatz & Strg+J)

* **Spec:** `docs/specs/009-papier-satzansicht-zeilenkomfort/spec.md`
* **Tasks:** `docs/specs/009-papier-satzansicht-zeilenkomfort/tasks.md`
* **Verfassungs-Check:** Artikel 1 (kein Text-Müll in `.dj`), Artikel 3 (nur Python-Stdlib + PySide6), Artikel 4 (`settings.json` über `get_user_data_dir()` / `portable.flag`), Artikel 5 (`_loading`-/`blockSignals`-Schutz, sichere Defaults), Artikel 9 (SDD)

---

## 1. Architektur-Überblick

Die reine Textanalyse (Ausrichtungs-Klassifikation pro Zeile & intelligentes `Strg+J`-Zusammenziehen) wird in einem kleinen, Qt-freien Modul `core/text_layout_utils.py` gekapselt. Dadurch bleibt die Logik schnell, deterministisch und 100 % headless testbar. `ui/editor.py` übernimmt ausschließlich die entprellte Anwendung der optischen Blockformate auf `QTextDocument` sowie den atomaren `Strg+J`-Edit-Block.

```text
Djot-Text im TypewriterEditor
  │
  ├──► core/text_layout_utils.py  (reines Python, keine Qt-Abhängigkeit)
  │      ├── compute_block_alignments(lines, justify_preview)
  │      │     • erkennt YAML-Frontmatter, Codeblöcke (``` / ~~~), Überschriften (#…),
  │      │       Tabellenzeilen (|…|), ::: zentriert / ::: rechts (nur geschlossene Blöcke!)
  │      ├── join_lines_smart(text) & join_two_lines_smart(a, b)
  │      │     • respektiert Leerzeilen als Absatzgrenzen
  │      │     • ent-trennt Wort-\ntrennung → Worttrennung
  │      │     • bewahrt Nord-\nOst und Ergänzungsbindestriche (Buch-\nund …)
  │      └── is_in_protected_block(lines, line_idx)  (YAML / Codeblock-Schutz)
  │
  ├──► ui/editor.py  (TypewriterEditor)
  │      ├── _layout_align_timer (80 ms Debounce auf textChanged)
  │      ├── _apply_visual_alignments()
  │      │     • doc.defaultTextOption() → AlignJustify | AlignLeft
  │      │     • Diff-Update nur auf Blöcken mit abweichender Ausrichtung
  │      │     • Zero-Undo-Pollution (Fast-Path bei leerem Stack + undo()/redo()-Filter)
  │      ├── undo() / redo() überschrieben: überspringt reine Format-Schritte ohne Text-Delta
  │      └── join_lines() (atomarer beginEditBlock/endEditBlock für 1× Strg+Z)
  │
  └──► core/settings.py + ui/view_panel.py + ui/main_window.py
         ├── AppSettings.justify_preview: bool = False (settings.json)
         ├── ViewPanel.btn_justify (Reiter Ansicht) + Menü Ansicht (synchronisiert)
         └── Menü Bearbeiten + Shortcut Strg+J + Befehlspalette (Strg+P)
```

---

## 2. Zentrale Design-Entscheidungen (Qt-Eigenheiten)

### 2.1 Keine Verschmutzung von `isModified` & Undo-/Redo-Verlauf
In PySide6 setzt `QTextCursor.mergeBlockFormat()` standardmäßig `document.isModified() = True` und legt einen Undo-Eintrag an; `doc.setUndoRedoEnabled(False)` löscht hingegen einen bestehenden Undo-Stack. Unsere Kombination umgeht beide Fallen sauber:
1. **`defaultTextOption()` als Basis:** Normale Fließtext-Absätze erhalten *keine* eigene `BlockAlignment`-Property (bzw. geben sie per `clearProperty(QTextBlockFormat.Property.BlockAlignment)` frei) und erben damit `doc.defaultTextOption().alignment()` (`AlignJustify` vs. `AlignLeft`). Beim Umschalten von „Blocksatz-Vorschau“ müssen daher nur Strukturblöcke (Überschriften, YAML, Code, Tabellen) angefasst werden — ideal für Kapitel > 10.000 Wörter.
2. **Diff-Update:** Nur Blöcke, deren aktuelle `BlockAlignment`-Property tatsächlich vom Soll abweicht, werden geändert.
3. **Leerer Undo-Stack (z. B. direkt nach Datei-Öffnen):** Ist `not doc.isUndoAvailable() and not doc.isRedoAvailable()`, schaltet `_apply_visual_alignments()` kurz `doc.setUndoRedoEnabled(False)` → Änderungen → `doc.setUndoRedoEnabled(True)` → `doc.setModified(was_modified)`. Ergebnis: **0 Undo-Einträge, `isModified == False`**.
4. **Aktiver Undo-Stack (während des Tippens):** Änderungen laufen gebündelt in einem `beginEditBlock()`…`endEditBlock()` mit `blockSignals(True)` und `doc.setModified(was_modified)`. Zusätzlich überschreibt `TypewriterEditor` die Methoden `undo()` und `redo()` (sowie `StandardKey.Undo`/`Redo` im `keyPressEvent`): Ändert ein `super().undo()`/`super().redo()` den reinen Rohtext (`doc.toRawText()`) nicht, wird der reine Format-Schritt automatisch übersprungen, bis die nächste echte Textänderung rückgängig gemacht wurde; anschließend aktualisiert der Debounce-Pass die optische Ausrichtung.

### 2.2 Schutz gegen Flackern bei offenen `::: zentriert` / `::: rechts`-Blöcken
`compute_block_alignments()` führt vor dem Ausrichten eine leichte Vorab-Paarung der Zaun-Öffner (`:::` mit mind. 3 Doppelpunkten und Klasse `zentriert` / `rechts` bzw. `{.zentriert}` / `{.rechts}`) mit dem passenden schließenden `:::` durch:
* Solange ein frisch begonnener `::: zentriert`-Block noch kein passendes schließendes `:::` besitzt, bleibt der Text darunter unberührt (kein Flackern des restlichen Kapitels).
* Die Begrenzungszeilen `::: …` und `:::` selbst bleiben stets linksbündig (`"left"` bzw. `"default"`), damit sie ruhig lesbar bleiben.
* Verschachtelte Container-Zäune werden per Stack sauber zugeordnet.

### 2.3 Live-`\u00AD` (weiches Trennzeichen) im Blocksatz
Vorab in PySide6 verifiziert: `QTextEdit` / `QTextDocument` bricht manuell gesetzte `\u00AD`-Zeichen im Blocksatz (`AlignJustify`) nativ am Zeilenende mit Trennstrich um — ohne automatische Einfügungen oder Änderungen an der `.dj`-Datei.

### 2.4 Intelligentes `Strg+J` (`join_lines_smart`)
* **Absatzgrenzen:** Markierte Zeilen werden an Leerzeilen (`line.strip() == ""`) in Absätze aufgeteilt; Leerzeilen bleiben als Absatzgrenzen erhalten.
* **Trennstrich-Logik am Zeilenende:**
  * Endet Zeile A auf `<Buchstabe>-` (einzelner Bindestrich, nicht `--` oder ` -`):
    * Beginnt getrimmte Zeile B mit einem deutschen Ergänzungsbindestrich-Folgewort (`und`, `oder`, `bzw.`, `sowie`, `wie`, `bis` gefolgt von Leerzeichen/Satzzeichen/Zeilenende, z. B. `Buch-\nund Satzwerkstatt`) → Bindestrich erhalten + Leerzeichen (`Buch- und Satzwerkstatt`).
    * Beginnt getrimmte Zeile B mit einem Kleinbuchstaben (`[a-zäöüß]`) → Trennstrich entfernen, nahtlos verbinden (`Schreib-\nmaschine` → `Schreibmaschine`).
    * Beginnt getrimmte Zeile B mit einem Großbuchstaben (`Nord-\nOst`) → Bindestrich erhalten, nahtlos verbinden (`Nord-Ost`).
  * Alle anderen Zeilenpaare → mit genau einem Leerzeichen verbinden (führende/nachfolgende Leerzeichen an der Fuge bereinigen).
* **Schutz in YAML-Frontmatter & Codeblöcken:** Ohne Textauswahl prüft `join_lines()` per `is_in_protected_block()`, ob Cursor oder Folgezeile im YAML-Kopf oder Codeblock liegen, und führt die Aktion dort nicht blind aus (kurze Statusmeldung); mit expliziter Auswahl darf der Nutzer bewusst zusammenziehen.

---

## 3. Betroffene Dateien & Änderungen

| Datei | Änderung |
| :--- | :--- |
| **`core/text_layout_utils.py`** *(neu)* | `compute_block_alignments()`, `is_in_protected_block()`, `join_two_lines_smart()`, `join_lines_smart()` |
| **`core/settings.py`** | Neues Feld `justify_preview: bool = False` in `AppSettings` (`to_dict()` & `load()`) |
| **`ui/editor.py`** | `justify_preview`, `set_justify_preview()`, `_layout_align_timer`, `_apply_visual_alignments()`, überschriebene `undo()`/`redo()` (inkl. `StandardKey.Undo`/`Redo`), Aufruf in `setPlainText()` und nach Font-/Zoom-Wechsel, `join_lines()` |
| **`ui/view_panel.py`** | Neuer checkable Button `btn_justify` („Blocksatz“, Tooltip zu Blocksatz-Vorschau & `\u00AD`) im Abschnitt *Ansicht & Mechanik* |
| **`ui/main_window.py`** | Synchronisierte `act_justify` im Menü *Ansicht* + `_set_justify_preview(..., persist=True)` mit `blockSignals`-Schutz, Laden beim Start aus `self.settings.justify_preview`, Aktion *Zeilen zusammenfassen (Strg+J)* im Menü *Bearbeiten*, `QShortcut("Ctrl+J")`, Einträge in der Befehlspalette (`Strg+P`) |
| **`tests/test_spec009_layout_and_join.py`** *(neu)* | Vollständige Unit- & Headless-Qt-Tests (`QT_QPA_PLATFORM=offscreen`) inkl. Performance-Check (> 10.000 Wörter) |

---

## 4. Nuitka-, Portable- & Kompatibilitäts-Prüfpunkte

* **Abhängigkeiten:** Ausschließlich Python-Stdlib (`re`) und PySide6 — keine neuen Pip-Pakete, keine Änderung an `build.ps1` nötig.
* **Persistenz:** `justify_preview` liegt in `settings.json` über `AppSettings` → automatisch Nuitka- und `portable.flag`-sicher (Artikel 4).
* **Rückwärtskompatibilität:** Bestehende `settings.json` ohne `justify_preview` fällt sicher auf `False` zurück.
* **Plugin-API v2.1:** Keine Änderungen an `core/plugins.py`; bestehende Hooks (`feinsatz.py`, Fokus-Modus `F8`, Walzen-Modus `F9`, Kapseln) bleiben vollständig unberührt.

---

## 5. Risiken & Gegenmaßnahmen

* **Wechselwirkung mit `_apply_line_spacing()` und `Fokus-Modus` (`F8`):** `_apply_visual_alignments()` verwendet `mergeBlockFormat` (bzw. kopiert das bestehende `QTextBlockFormat` vor `clearProperty`), sodass der 138 %-Zeilenabstand niemals überschrieben wird.
* **Scrollsprung im Walzen-Modus (`F9`):** Nach dem Anwenden neuer Ausrichtungen richtet `QTimer.singleShot(0, self._align_cursor_to_platen)` die aktuelle Schreibzeile bei Bedarf wieder ruhig auf die Schreiblinie aus.
* **Lange Kapitel (> 10.000 Wörter):** Entprellung (80 ms) + `defaultTextOption()` + Diff-Update halten den Pass im einstelligen Millisekundenbereich; dies wird explizit im Test überprüft.
