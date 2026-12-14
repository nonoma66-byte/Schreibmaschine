# Tasks 008: Schreibtisch-Atmosphäre, Texturen & Chaos-Deko-Plugin

* **Spec:** `docs/specs/008-schreibtisch-atmosphaere-deko/spec.md`
* **Plan:** `docs/specs/008-schreibtisch-atmosphaere-deko/plan.md`

---

## Etappe 1 — Textur-Generator, Theme-Profil & Plugin-Hooks (`generate_textures.py`, `core/themes.py`, `core/settings.py`, `core/plugins.py`)
- [x] **T1.1** `generate_textures.py` (Stdlib + PySide6) erstellen und ausführen, um 8 mathematisch nahtlose 256×256-Graustufen-Kacheln unter `assets/textures/paper/` (`paper_buetten.png`, `paper_pergament.png`, `paper_akte.png`, `paper_techgrid.png`) und `assets/textures/desk/` (`desk_filz.png`, `desk_holz.png`, `desk_schiefer.png`, `desk_carbon.png`) zu erzeugen.
- [x] **T1.2** `core/themes.py` erweitern:
  * Neue Felder `desk_image`, `page_break_style`, `strike_effect`, `chassis_shake`, `desk_deco_tl`, `desk_deco_tr`, `desk_deco_bl`, `desk_deco_br` mit sicheren Defaults.
  * Typbewusstes `_theme_from_dict()` (`str` + `bool` + Enum-Validierung) für volle Rückwärtskompatibilität.
  * `resolve_theme_asset()` um Benutzer-Unterordner (`themes/textures/paper`, `themes/textures/desk`, `themes/deco`) ergänzen.
  * Passende Standardwerte für alle Builtin-Themes setzen (`buero` komplett schlicht).
- [x] **T1.3** `core/settings.py`: `AppSettings.atmosphere_effects: bool = True` ergänzen (`to_dict()` & defensives `load()`).
- [x] **T1.4** `core/plugins.py`: `ctx.register_desk_renderer(draw_fn)` und `ctx.register_paper_renderer(draw_fn)` samt `PluginManager`-Registries und automatischem Abräumen in `clear_loaded()` ergänzen.
- [x] **Test 1:** Unit-Tests in `tests/test_spec008_atmosphere_deco.py` für Textur-Generator (existierende 256×256-PNGs), Legacy-JSON-Theme-Fallback, Bool-Parsing (`chassis_shake`), `atmosphere_effects`-Roundtrip und Plugin-Hook-Cleanup.

## Etappe 2 — Editor-Atmosphäre, Normseiten-Trenner, Mechanik-Feinschliff & Ruhe-Schalter (`ui/editor.py`, `ui/view_panel.py`, `ui/main_window.py`)
- [x] **T2.1** `ui/editor.py` (`TypewriterEditor`):
  * `atmosphere_effects` + `set_atmosphere_effects(enabled)`.
  * Vollbild-Schreibtischbild (`desk_image`) mit Cover-Skalierungs-Cache (`_desk_image_scaled`) und stillem Fallback bei fehlender Datei.
  * `register_desk_renderer` / `register_paper_renderer` / `clear_plugin_canvas_renderers` sauber in `paintEvent()` einhängen (Desk-Renderer unter Blattschatten, Paper-Renderer geclippt auf `paper_rect` unter Text; bei `atmosphere_effects=False` stumm).
  * `_draw_page_breaks()` um die 4 Stile `simple`, `classic`, `tech` und `dossier` erweitern.
- [x] **T2.2** `ui/editor.py` (`FixedTypewriterOverlay`):
  * Einschlag-Mikroeffekte (`strike_effect`: `brass_sparks`, `ribbon_shadow`, `laser_glow`) beim Anschlag (`impact > 0`, respektiert `atmosphere_effects`).
  * Optionalen 1-px-`chassis_shake` (~40 ms bei `Enter`, ausschließlich auf das Chassis-Pixmap, inaktiv bei ausgeblendetem Chassis / Fokus / `atmosphere_effects=False` — Papier und Text bleiben zu 100 % unbewegt).
- [x] **T2.3** `ui/view_panel.py` & `ui/main_window.py`:
  * Neue Checkbox `chk_atmosphere` (*„Atmosphäre-Effekte“*) im Reiter *Ansicht*, synchronisiert mit `act_atmosphere` im Menü *Ansicht* und Eintrag in der Befehlspalette (`Strg+P`), persistent über `settings.atmosphere_effects`.
- [x] **Test 2:** Headless-Qt-Tests für `desk_image`-Fallback, Desk-/Paper-Renderer-Reihenfolge & Abschaltung durch `atmosphere_effects=False`, alle 4 `page_break_style`-Stile, `strike_effect` und 1-px-`chassis_shake` (inaktiv ohne Chassis).

## Etappe 3 — Deko- & Chaos-Plugin (`plugins/schreibtisch_deko.py`) & Abschlussprüfung
- [x] **T3.1** `plugins/schreibtisch_deko.py` anlegen (`category: "Optik & UI"`, `modes: ["publication"]`):
  * Gecachte Schreibtisch-Ebene (`register_desk_renderer`): Kreatives Chaos Stufe 0–3 mit deterministischem Seed (`random.Random(seed)`), prozedurale Requisiten (Haftnotizen, Karteikarten/Unterlagen, Kaffeeränder, Büroklammern, Korrekturstift-Striche), eigene PNG-Requisiten aus `assets/deco/` & `%APPDATA%\...\themes\deco\`, 4-Ecken-Deko (`desk_deco_*`), Schreibtischlampen-Lichtkegel (`QRadialGradient`), dezente Sci-Fi-Scanlines (2–3 % Alpha), automatisches Ausblenden bei Rand < 60 px.
  * Papier-Ebene (`register_paper_renderer`): Papier-Vignette, 2-/4-fach Akten-Lochung (optional mitscrollend), Korrekturrand, gecachtes Mikrodots-Punktraster, Blattstapel-Kante und dezenter Stempel/Wasserzeichen (4–8 % Alpha).
  * Schlichtes *Büro*-Theme standardmäßig ruhigstellen (optional im Dialog überschreibbar).
- [x] **T3.2** Nicht-modalen, theme-fähigen Konfigurations-Dialog (*Plugins → Optik & UI → Schreibtisch- & Papier-Deko…*) mit Live-Vorschau, Chaos-Grad 0–3, Button *„Neu mischen“*, Persistenz über `ctx.load_config()`/`ctx.save_config()` und sauberem `ctx.on_unload()`-Aufräumen umsetzen.
- [x] **Test 3:** Headless-Qt-Tests für `schreibtisch_deko.py` (deterministischer Seed, „Neu mischen“, schmales Fenster < 60 px, Büro-Theme-Schutz, alle Papier- & Schreibtisch-Optionen, sauberes `on_unload` ohne Fenster-Leichen) sowie vollständige Testsuite (`uv run pytest`).
