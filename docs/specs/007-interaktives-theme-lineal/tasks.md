# Tasks 007: Interaktives Theme-Lineal (Stile, Randwarner, End-Knöpfe & Auswahl-Schieber)

* **Spec:** `docs/specs/007-interaktives-theme-lineal/spec.md`
* **Plan:** `docs/specs/007-interaktives-theme-lineal/plan.md`

---

## Etappe 1 — Theme-Profil, Persistenz & Plugin-Hook (`core/themes.py`, `core/settings.py`, `core/plugins.py`)
- [x] **T1.1** `core/themes.py`: Neues Feld `ruler_style: str = "acryl"` (sowie `VALID_RULER_STYLES`) im `Theme`-Dataclass ergänzen und für alle `BUILTIN_THEMES` passende Standardwerte setzen (`buero`/`papier` → `acryl`, `historiker`/`sepia` → `wood_brass`, `steampunk` → `brass`, `scifi` → `hud`, `krimi`/`nacht` → `steel`). Rückwärtskompatibilität für `.json`-Themes ohne `ruler_style` sicherstellen.
- [x] **T1.2** `core/settings.py`: `DEFAULT_RULER_SLOTS` und `AppSettings.ruler_slots` (`left` / `right`, je 3 Slot-IDs) mit defensivem `load()` und `to_dict()` ergänzen.
- [x] **T1.3** `core/plugins.py`: `AppContext.register_ruler_action(...)` und `PluginManager.register_ruler_action(...)` (inkl. sauberem Abräumen beim Plugin-Reload/Entladen) ergänzen.
- [x] **Test 1:** Unit-Tests in `tests/test_spec007_theme_ruler.py` für `ruler_style`-Defaults, Legacy-JSON-Theme-Fallback und `AppSettings.ruler_slots`-Roundtrip.

## Etappe 2 — Prozedurales Theme-Lineal, Randwarner, Auswahl-Schieber & End-Kapseln (`ui/ruler_widgets.py`)
- [x] **T2.1** Neues Modul `ui/ruler_widgets.py` anlegen mit `RulerAction`, `DEFAULT_RULER_SLOTS` und den 5 prozeduralen `QPainter`-Stilen (`acryl`, `wood_brass`, `brass`, `hud`, `steel`) inkl. Zeilenlineal-Skala und typografischer Zeigergabel.
- [x] **T2.2** Optischen Randwarner für Spalte 72–80 in `draw_themed_ruler(...)` implementieren (stilspezifische Signalfarbe ab Spalte 72, neutral/aus bei `acryl`, sofort inaktiv nach Zeilenumbruch).
- [x] **T2.3** `draw_selection_sliders(...)` implementieren: zwei thematisch gestaltete Reiter an den horizontalen Kanten einzeiliger Markierungen + dezenter Akzent-Leuchtstreifen dazwischen, Mehrzeilen-Indikator bei mehrzeiliger Auswahl, sofortiges Ausblenden ohne Auswahl.
- [x] **T2.4** `RulerEndCapWidget` (links & rechts, bis zu 3 runde thematische Knöpfe) implementieren:
  * Klick, Hover, Tooltip, Aktiv-Zustand-Highlighting,
  * Ausblenden leerer oder derzeit nicht registrierter Plugin-Slots,
  * Rechtsklick-Kontextmenü (*Slot belegen mit…* gruppiert nach Kategorie, *Slot leeren*, *Standard wiederherstellen*).
- [x] **Test 2:** Headless-Qt-Render- & Interaktionstests für alle 5 Stile, Randwarner-Grenze (Spalte 71 vs. 72–80), Auswahl-Schieber (einzeilig/mehrzeilig/leer) und `RulerEndCapWidget`-Klick/Rechtsklick/Clamping.

## Etappe 3 — Editor-, Overlay- & Hauptfenster-Integration (`ui/editor.py`, `ui/main_window.py`)
- [x] **T3.1** `FixedTypewriterOverlay` in `ui/editor.py` auf `draw_themed_ruler(...)` und `draw_selection_sliders(...)` umstellen; Lineal bei `show_ruler=True` auch bei deaktiviertem Walzen-Modus (`F9` aus) sauber am unteren Editor-Rand andocken (Typenwerk/Chassis bleiben an `typewriter_mode` gekoppelt).
- [x] **T3.2** `TypewriterEditor` erweitern:
  * `cycle_heading_level()` (`#` → `##` → `###` → aus),
  * Lineal-Aktions-Registry (`register_core_ruler_action`, `register_ruler_action`, `clear_plugin_ruler_actions`, `set_ruler_slots`),
  * Lifecycle & Positionierung/Clamping der beiden `RulerEndCapWidget`s bei Resize, Zoom, `F6`, `F9`, `F10`/`F11`, Theme-Wechsel, `selectionChanged` und `cursorPositionChanged`.
- [x] **T3.3** `ui/main_window.py`: Alle 13 Kern-Lineal-Aktionen registrieren, `settings.ruler_slots` beim Start laden und Umbelegungen persistent in `settings.json` speichern, sowie Kapseln nach Plugin-Reload und Panel-Umschalten (`F10`/`F11`) aktualisieren.
- [x] **Test 3:** Headless-Qt-Integrationstests für `F9` an/aus (unteres Andocken), überstehende Knöpfe & Clamping bei schmalem Fenster, Umbelegen & Zurücksetzen, fehlendes Plugin ohne Absturz und Aktiv-Zustand-Erkennung.

## Etappe 4 — Feinsatz-Erweiterung `.unterstrichen` & Abschlussprüfung (`plugins/feinsatz.py`, `assets/templates/feinsatz.typ`)
- [x] **T4.1** `plugins/feinsatz.py` und `assets/templates/feinsatz.typ` um `[…]{.unterstrichen}` erweitern (Typst `#underline[…]`, HTML/ePub `text-decoration: underline`, strikt getrennt von `{+Einfügen+}`, auch im Feinsatz-Panel).
- [x] **T4.2** `plugins/feinsatz.py` registriert `feinsatz.sperren`, `feinsatz.kapitaelchen`, `feinsatz.versalien` und `feinsatz.unterstrichen` (inkl. Aktiv-Prüfer) über `ctx.register_ruler_action(...)`.
- [x] **Test 4:** Export- & Plugin-Tests für `[Wort]{.unterstrichen}` (Lua-Filter/Typst & HTML/ePub-CSS, sauber getrennt von `{+…+}`), Live-Reload-Hygiene von `register_ruler_action` sowie vollständige Testsuite (`uv run pytest`).
