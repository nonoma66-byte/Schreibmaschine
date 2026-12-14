# Plan 007: Interaktives Theme-Lineal (Stile, Randwarner, End-Knöpfe & Auswahl-Schieber)

* **Spec:** `docs/specs/007-interaktives-theme-lineal/spec.md`
* **Tasks:** `docs/specs/007-interaktives-theme-lineal/tasks.md`
* **Verfassungs-Check:** Artikel 1 (natives Djot, kein Text-Müll), Artikel 3 (nur Python-Stdlib + PySide6), Artikel 4 (`settings.json` via `get_user_data_dir()` / `portable.flag`), Artikel 5 (Entkopplung: Kern kennt keine Plugins), Artikel 6 (Plugin-Hygiene & sauberes Live-Reload), Artikel 9 (SDD)

---

## 1. Architektur-Überblick

Um `ui/editor.py` schlank zu halten und gleichzeitig volle Maus-Transparenz für das 60-FPS-Mechanik-Overlay zu garantieren, werden Lineal-Zeichner, Auswahl-Schieber, Aktions-Katalog und die klickbaren End-Kapseln in einem neuen UI-Modul `ui/ruler_widgets.py` gekapselt:

```text
core/themes.py
  └── Theme.ruler_style: str = "acryl"  (acryl | wood_brass | brass | hud | steel)

core/settings.py
  └── AppSettings.ruler_slots: {"left": [3 IDs], "right": [3 IDs]}

core/plugins.py (API v2.1+, rein additiv)
  └── ctx.register_ruler_action(action_id, label, callback, title, tooltip, is_active, category)
        └── PluginManager → TypewriterEditor.register_ruler_action() / clear_plugin_ruler_actions()

ui/ruler_widgets.py  (neu)
  ├── RulerAction (Dataclass) & DEFAULT_RULER_SLOTS
  ├── draw_themed_ruler(...)       (5 prozedurale QPainter-Stile + Randwarner Spalte 72–80)
  ├── draw_selection_sliders(...)  (2 thematische Tab-Reiter + Akzent-Leuchtstreifen + Mehrzeilen-Indikator)
  └── RulerEndCapWidget (2 kleine Kind-Widgets links/rechts am Editor)
        • nimmt Klicks, Hover, Tooltips & Rechtsklick-Konfigurationsmenü entgegen
        • überstehend auf dem Schreibtisch, automatisches Clamping bei schmalem Fenster/Zoom
        • zeigt Aktiv-Zustand am Cursor; blendet leere/deaktivierte Plugin-Slots sauber aus

ui/editor.py
  ├── FixedTypewriterOverlay:
  │     • bleibt 100 % WA_TransparentForMouseEvents
  │     • zeichnet Lineal bei show_ruler auch wenn typewriter_mode=False (am unteren Editor-Rand)
  │     • Typenwerk & Chassis weiterhin nur bei typewriter_mode=True
  └── TypewriterEditor:
        • hält RulerAction-Registry (Kern + Plugins) & beide RulerEndCapWidgets
        • cycle_heading_level() (# → ## → ### → aus)
        • synchronisiert End-Kapseln bei Resize, Scroll, Zoom, F6, F9, F10, F11, Theme-Wechsel, Auswahl

plugins/feinsatz.py + assets/templates/feinsatz.typ
  ├── Neue Inline-Klasse […]{.unterstrichen} (Typst #underline[…], HTML/ePub text-decoration: underline)
  └── Registriert feinsatz.sperren, feinsatz.kapitaelchen, feinsatz.versalien, feinsatz.unterstrichen
      über ctx.register_ruler_action(...)
```

---

## 2. Zentrale Design-Entscheidungen

### 2.1 Maus-Transparenz & Klick-Sicherheit (Edge Case §5)
`FixedTypewriterOverlay` behält `WA_TransparentForMouseEvents = True`. Die **3 linken und 3 rechten runden End-Knöpfe** sitzen in zwei eigenständigen, eng zugeschnittenen `RulerEndCapWidget`-Kindern des `TypewriterEditor`. Dadurch:
* fängt das große Overlay niemals Klicks oder Textmarkierungen ab;
* Klicks ober-/unterhalb des Lineals und auf dem Schreibtisch gehen immer direkt an den Editor;
* die End-Kapseln selbst bieten native Hover-Effekte, Tooltips und Rechtsklick-Kontextmenüs (auch wenn alle 3 Slots einer Seite geleert wurden, bleibt ein dezenter 14-px-Rechtsklick-Anker am Lineal-Ende erreichbar, um Slots wieder zu belegen).

### 2.2 Positionierung & Clamping (Walze an/aus, Seitenleisten, Zoom, HiDPI)
* **Vertikale Position (`ruler_y_top()`):**
  * `typewriter_mode == True` (`F9` an): `float(editor.fixed_line_y)` (feste Schreiblinie).
  * `typewriter_mode == False` (`F9` aus): `float(editor.viewport().height()) - ruler_h - 14.0` (sauber am unteren Rand angedockt; `_update_document_margins()` berücksichtigt bei `show_ruler` ausreichend `bottom_margin`, damit die letzte Zeile nicht verdeckt wird).
* **Horizontale Position der End-Kapseln:**
  * Idealposition außerhalb des Blatts: links `paper_left - cap_w - 12`, rechts `paper_left + paper_w + 12`.
  * **Clamping:** Ist der Schreibtischrand zu schmal (`< cap_w + 18`), rutschen die Kapseln nahtlos nach innen auf `x = 8` bzw. `x = viewport_w - cap_w - 8`, ohne jemals abgeschnitten zu werden.
  * Alle Koordinaten werden dynamisch aus `viewport().width()`, `paper_horizontal_bounds()` und `fontMetrics()` berechnet (HiDPI- & Zoom-sicher).

### 2.3 Fünf prozedurale Lineal-Stile (`ruler_style`) & Builtin-Zuordnung
Alle Stile werden rein über `QPainter` gezeichnet (scharf bei 125 % / 150 % Skalierung und jedem Zoom):
* `acryl` (*Büro*, *Papier*): Klares, sachliches Acryl, feine graue Skala, klassische Typengabel, Randwarner neutral/aus.
* `wood_brass` (*Historiker*, *Sepia*): Warmes Archiv-Holz mit subtiler Maserung, Messing-Oberkante, Emaille-Endknöpfe, bernsteinfarbener Randwarner (Spalte 72–80).
* `brass` (*Steampunk*): Gebürstetes Messing mit winzigen Nieten an den Enden, gravierte dunkle 10er-Skala, Messing-Drücker, warm-goldener Randwarner.
* `hud` (*Sci-Fi*): Dunkel-transluzentes Cyan-HUD mit feinen Zielmarkierungen bei Spalte 80, runde HUD-Nodes, feines rotes HUD-Randwarnsignal.
* `steel` (*Krimi*, *Nacht*): Dunkler Werkzeugstahl mit klaren weißen Teilstrichen, rotem Zeiger, dunklen Stahlknöpfen und karmesinrotem Randwarner-Balken.

### 2.4 Auswahl-Schieber (Tab-Reiter) auf der Skala
* Sobald `editor.textCursor().hasSelection()` wahr ist:
  * **Einzeilige Auswahl:** Exakte Kanten aus `editor.cursorRect(start_cur).left()` und `editor.cursorRect(end_cur).left()`, geklemmt auf `[text_left, text_right]`. Zwei thematische Reiter sitzen direkt an den Kanten, dazwischen leuchtet die Strecke auf dem Lineal dezent in der Theme-Akzentfarbe.
  * **Mehrzeilige Auswahl:** Reiter spannen über `[text_left, text_right]` mit einem dezenten Mehrzeilen-Indikator (feine Dreifach-Markierung) in der Mitte.
  * **Synchronisation:** `editor.selectionChanged` triggert sofort `overlay.update()`.

### 2.5 Aktions-Katalog, Aktiv-Erkennung & Plugin-Entkopplung
* **Kern-Katalog (13 Aktionen, registriert in `MainWindow` / `TypewriterEditor`):**
  1. `bold` (`B` — Fett `*…*`),
  2. `italic` (`I` — Kursiv `_…_`),
  3. `superscript` (`x²` — Hochgestellt `^…^`),
  4. `subscript` (`x₂` — Tiefgestellt `~…~`),
  5. `inline_code` (`<>` — Inline-Code `` `…` ``),
  6. `highlight` (`=` — Textmarker `{=…=}`),
  7. `heading_cycle` (`H` — Überschrift `#` → `##` → `###` → aus),
  8. `blockquote` (`»` — Zitat `>`),
  9. `scene_break` (`—` — Szenentrenner `---`),
  10. `footnote` (`¹` — Fußnote `[^n]`),
  11. `editorial_note` (`%` — Lektorats-Notiz `{% … %}`),
  12. `glyph_picker` (`Ω` — Glyphen-Picker),
  13. `table` (`⊞` — Tabelle einfügen/bearbeiten).
* **Standard-Belegung:**
  * Links: `["bold", "italic", "heading_cycle"]`
  * Rechts: `["feinsatz.sperren", "feinsatz.kapitaelchen", "footnote"]`
* **Aktiv-Zustand:** Leichtgewichtige Prüfung über `DocumentAnalyzer.find_enclosing()` (falls aktiv) bzw. zeilenbasierte Regex-/Präfix-Prüfung (Überschrift `#`, Zitat `>`, Span `[…]{.<klasse>}`).
* **Fehlendes Plugin:** Ist ein Slot mit `feinsatz.sperren` belegt und `feinsatz.py` deaktiviert, existiert die ID nicht in der Registry → der Slot bleibt gespeichert (wird nicht überschrieben!), wird aber still ausgeblendet und erscheint automatisch wieder, sobald das Plugin erneut geladen wird.

### 2.6 Neue Feinsatz-Klasse `[…]{.unterstrichen}`
* **Lua-Filter (`plugins/feinsatz.py`):** `["unterstrichen"] = "unterstrichen"` in `INLINE_MAP`.
* **Typst (`assets/templates/feinsatz.typ` & `_FALLBACK_FEINSATZ_TYP`):** `#let unterstrichen(body) = underline(body)` — nutzt natives Typst `#underline[…]`.
* **HTML/ePub (`_build_feinsatz_css()`):** `.unterstrichen { text-decoration: underline; text-underline-offset: 0.14em; }`.
* **Kein Konflikt mit `{+Einfügen+}`:** Verwendet ausschließlich Span-Syntax `[…]{.unterstrichen}` und berührt weder Pandoc-`ins`- noch Djot-Lektorats-Syntax.

---

## 3. Betroffene Dateien & Änderungen

| Datei | Änderung |
| :--- | :--- |
| **`core/themes.py`** | Neues Feld `ruler_style: str = "acryl"` in `Theme` + passende Werte für alle `BUILTIN_THEMES` |
| **`core/settings.py`** | Neues Feld `ruler_slots: dict[str, list[str]]` in `AppSettings` (`DEFAULT_RULER_SLOTS`, `to_dict()`, defensives `load()`) |
| **`core/plugins.py`** | `AppContext.register_ruler_action(...)`, `PluginManager.register_ruler_action(...)`, automatisches Aufräumen beim Entladen/Neuladen |
| **`ui/ruler_widgets.py`** *(neu)* | `RulerAction`, `RulerEndCapWidget`, prozedurale `QPainter`-Renderer für alle 5 `ruler_style`-Stile, Randwarner (72–80) & Auswahl-Schieber |
| **`ui/editor.py`** | `FixedTypewriterOverlay` (Lineal auch bei `F9` aus am unteren Rand, Delegation an `ui/ruler_widgets.py`), `TypewriterEditor` (Action-Registry, End-Kapsel-Lifecycle, `cycle_heading_level()`, `selectionChanged`-Sync, Aktiv-Status-Update) |
| **`ui/main_window.py`** | Registrierung der 13 Kern-Lineal-Aktionen (inkl. Glyphen-Picker & Tabelle), Laden/Speichern von `settings.ruler_slots`, Kapsel-Sync nach Plugin-Reload & Panel-Toggle (`F10`/`F11`) |
| **`plugins/feinsatz.py`** + **`assets/templates/feinsatz.typ`** | Neue Inline-Klasse `.unterstrichen` (Lua, Typst, HTML/ePub-CSS, Panel-Button) + Registrierung der 4 Feinsatz-Lineal-Aktionen via `ctx.register_ruler_action(...)` |
| **`tests/test_spec007_theme_ruler.py`** *(neu)* | Unit- & Headless-Qt-Tests (`QT_QPA_PLATFORM=offscreen`) für alle 8 Akzeptanzkriterien & Edge Cases |

---

## 4. Nuitka-, Portable- & Kompatibilitäts-Prüfpunkte

* **Abhängigkeiten:** 100 % PySide6 + Python-Stdlib — keine neuen Pakete, keine `build.ps1`-Änderung nötig.
* **Persistenz:** `ruler_slots` liegt in `settings.json` über `AppSettings` (Nuitka- & `portable.flag`-sicher).
* **Rückwärtskompatibilität:** Alte Benutzer-`.json`-Themes ohne `ruler_style` laden fehlerfrei mit `"acryl"`; alte `settings.json` ohne `ruler_slots` startet mit der Werk-Belegung.
* **Plugin-API v2.1:** `register_ruler_action` ist rein additiv; bestehende Plugins und Geschwisterprojekte bleiben zu 100 % kompatibel.
