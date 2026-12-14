# Plan 008: Schreibtisch-Atmosphäre, Texturen & Chaos-Deko-Plugin

* **Spec:** `docs/specs/008-schreibtisch-atmosphaere-deko/spec.md`
* **Tasks:** `docs/specs/008-schreibtisch-atmosphaere-deko/tasks.md`
* **Verfassungs-Check:** Artikel 1 (kein Text-Müll in `.dj`), Artikel 3 (nur Python-Stdlib + PySide6, keine Fremdpakete), Artikel 4 (`%APPDATA%` + `portable.flag` + Nuitka-Asset-Pfade), Artikel 5 (Kern kennt keine Plugins, `_loading`/`blockSignals`-Schutz), Artikel 6 (Plugin-Hygiene & `on_unload`), Artikel 9 (SDD)

---

## 1. Architektur-Überblick (Hybrid-Ansatz)

Der Kern bleibt schlank und generisch — er weiß nichts von Kaffeerändern, Post-its oder Lochungen. Er stellt lediglich die neuen Theme-Felder, ein reproduzierbares Textur-Generator-Skript, den Ruhe-Schalter *„Atmosphäre-Effekte“*, Mechanik-Feinschliff sowie die beiden generischen Zeichen-Hooks `register_desk_renderer` und `register_paper_renderer` bereit. Die gesamte Schreibtisch- und Papier-Deko lebt isoliert im abschaltbaren Plugin `plugins/schreibtisch_deko.py`.

```text
generate_textures.py  (Stdlib + PySide6, erzeugt 8 nahtlose 256×256 Graustufen-Kacheln)
  └── assets/textures/paper/{buetten,pergament,akte,techgrid}.png
  └── assets/textures/desk/{filz,holz,schiefer,carbon}.png

core/themes.py
  ├── Neue Felder: desk_image, page_break_style, strike_effect, chassis_shake,
  │                desk_deco_tl, desk_deco_tr, desk_deco_bl, desk_deco_br
  ├── Typbewusstes _theme_from_dict() (str + bool) mit sicheren Defaults
  └── resolve_theme_asset() löst Benutzer-Assets (%APPDATA%\...\themes\textures|deco) vorrangig auf

core/settings.py + ui/view_panel.py + ui/main_window.py
  └── AppSettings.atmosphere_effects: bool = True + Checkbox „Atmosphäre-Effekte“ (Ansicht-Tab & -Menü)

core/plugins.py (API v2.1+, rein additiv)
  ├── ctx.register_desk_renderer(draw_fn)   (unter Papierblatt & Schatten)
  └── ctx.register_paper_renderer(draw_fn)  (auf Papierblatt, unter Text)
        └── automatisches Abräumen in PluginManager.clear_loaded()

ui/editor.py
  ├── TypewriterEditor.paintEvent():
  │     1. desk_image (Cover-Modus, gecacht) oder desk_texture (gekachelt)
  │     2. Desk-Renderer-Hooks (nur wenn atmosphere_effects=True)
  │     3. Blattschatten -> Papierfarbe -> paper_texture (mit Scroll-Versatz)
  │     4. Paper-Renderer-Hooks (geclippt auf paper_rect, nur wenn atmosphere_effects=True)
  │     5. Papierkanten -> thematische Normseiten-Trenner (page_break_style) -> Text
  └── FixedTypewriterOverlay:
        • Einschlag-Mikroeffekte (brass_sparks, ribbon_shadow, laser_glow)
        • Optionaler 1-px-Chassis-Micro-Shake (~40 ms bei Enter, NUR Chassis, Papier/Text 0 px)

plugins/schreibtisch_deko.py  (Optik & UI, modes=["publication"])
  ├── Schreibtisch-Ebene (gecachtes QPixmap für stabile 60 FPS):
  │     • Kreatives Chaos Stufe 0..3 (deterministischer Seed + „Neu mischen“)
  │     • Prozedurale Requisiten (Post-its, Karteikarten, Kaffeeränder, Büroklammern, Stiftstriche)
  │     • Eigene PNG-Requisiten aus assets/deco/ & Benutzerordner + 4-Ecken-Deko (ab >= 60 px Rand)
  │     • Schreibtischlampen-Lichtkegel (QRadialGradient) & dezente Sci-Fi-Scanlines (2–3 % Alpha)
  ├── Papier-Ebene (niedrige Deckkraft, hinter Text):
  │     • Papier-Vignette, 2-/4-fach Akten-Lochung (optional mitscrollend), Korrekturrand,
  │       Mikrodots-Punktraster, Blattstapel-Kante, Stempel/Wasserzeichen (4–8 % Alpha)
  └── Nicht-modaler, theme-fähiger Live-Dialog mit ctx.load_config()/save_config() & ctx.on_unload()
```

---

## 2. Zentrale Design-Entscheidungen

### 2.1 Nahtlose Graustufen-Texturen (`generate_textures.py`)
* Verwendet ausschließlich Python-Stdlib (`math`, `random`, `pathlib`) und `PySide6.QtGui.QImage` (kein Pillow, kein NumPy — Artikel 3!).
* Alle Kacheln (256×256 px, `Format_ARGB32`) arbeiten mit periodischem Torus-Rauschen (`x % 256, y % 256`) und niedriger Deckkraft (ca. 6–14 % Alpha, neutrale Hell-/Dunkel-Modulation), sodass jede Kachel sowohl auf hellen als auch auf dunklen Themes ohne sichtbare Kanten wirkt.
* Generiertes Start-Set:
  * **Papier (`assets/textures/paper/`):** `paper_buetten.png`, `paper_pergament.png`, `paper_akte.png`, `paper_techgrid.png`.
  * **Schreibtisch (`assets/textures/desk/`):** `desk_filz.png`, `desk_holz.png`, `desk_schiefer.png`, `desk_carbon.png`.
* `resolve_theme_asset()` prüft `%APPDATA%\SchreibmaschinePY\themes\textures\` (inkl. `paper/`, `desk/`) und `...\themes\deco\` immer **vor** `assets/` (Artikel 4, inkl. `portable.flag`).

### 2.2 Stabile 60 FPS durch konsequentes Caching
* **`desk_image`:** Einmalig geladen beim Theme-Wechsel (`_desk_image_source`), seitenverhältnistreu im Cover-Modus auf `(vw, vh)` skaliert und als `_desk_image_scaled` für `(vw, vh)` gecacht.
* **Deko-Plugin:** Der gesamte statische Schreibtisch-Layer (Lichtkegel, Scanlines, 4-Ecken-Deko, Chaos-Requisiten inkl. Schlagschatten) wird in ein `QPixmap` mit Schlüssel `(vw, vh, paper_left, paper_w, theme_key, config_sig)` gerendert und im `paintEvent` per einzelnem `drawPixmap` ausgegeben.
* **Papier-Mikrodots:** Werden als kleines gecachtes Kachel-`QBrush` mit `setBrushOrigin(paper_left, -scroll_y)` gerendert — kein Einzelpunkt-Loop pro Frame.

### 2.3 Schutz für Puristen, Büro-Modus & ruhigen Text
* **Büro-Theme (`buero`):** Alle neuen Theme-Effekte stehen ab Werk auf neutral/aus (`paper_texture=""`, `desk_texture=""`, `desk_image=""`, `page_break_style="simple"`, `strike_effect="none"`, `chassis_shake=False`). Das Deko-Plugin respektiert standardmäßig das schlichte *Büro*-Theme (`apply_in_buero: False`, bei Bedarf im Dialog explizit einschaltbar) und deklariert `modes: ["publication"]`.
* **Globaler Ruhe-Schalter *„Atmosphäre-Effekte“*:** Checkbox im Reiter *Ansicht* & Menü *Ansicht* (`AppSettings.atmosphere_effects = True`). Beim Deaktivieren werden sofort Texturen, `desk_image`, Einschlag-Mikroeffekte, `chassis_shake` sowie alle Desk-/Paper-Renderer übersprungen; Farbpalette, Schriftart und Lineal-Stil bleiben erhalten.
* **1-px-Chassis-Micro-Shake:** Bewegt ausschließlich die Y-Zeichenposition des Chassis-Pixmaps in `FixedTypewriterOverlay._draw_typebasket_or_image()` für 40 ms um +1 px — nur wenn `atmosphere_effects`, `theme.chassis_shake`, `typewriter_mode`, `show_typebars` und ein sichtbares Chassis aktiv sind. Papierblatt und Text stehen zu 100 % still.

### 2.4 Deterministisches Chaos & schmale Fenster
* Alle Chaos-Positionen, Winkel und Requisiten-Auswahlen nutzen eine lokale `random.Random(seed)`-Instanz (kein globaler RNG!). Beim Tippen, Scrollen oder Fenster-Wechsel bleibt jedes Objekt exakt an seinem Platz; erst ein Klick auf **„Neu mischen“** würfelt einen neuen Seed und speichert ihn in der Plugin-Config.
* Liegt links oder rechts neben dem Blatt weniger als **60 px** Schreibtischfläche frei (z. B. schmales Fenster oder geöffnete Seitenleisten), werden Eckendeko und Chaos-Requisiten auf dieser Seite sauber ausgeblendet.

---

## 3. Betroffene Dateien & Änderungen

| Datei | Änderung |
| :--- | :--- |
| **`generate_textures.py`** *(neu)* | Reproduzierbarer Generator für 8 nahtlose 256×256-PNG-Kacheln unter `assets/textures/{paper,desk}/` (Stdlib + PySide6) |
| **`assets/textures/paper/*.png` & `desk/*.png`** *(neu)* | 8 generierte Start-Texturen (+ leerer/dokumentierter Ordner `assets/deco/`) |
| **`core/themes.py`** | Neue Felder (`desk_image`, `page_break_style`, `strike_effect`, `chassis_shake`, `desk_deco_tl/tr/bl/br`), typbewusstes `_theme_from_dict()`, erweiterte Benutzerpfad-Suche in `resolve_theme_asset()`, abgestimmte Builtin-Theme-Defaults |
| **`core/settings.py`** | `AppSettings.atmosphere_effects: bool = True` (`to_dict()` & defensives `load()`) |
| **`core/plugins.py`** | `ctx.register_desk_renderer(draw_fn)` & `ctx.register_paper_renderer(draw_fn)` inkl. `PluginManager`-Registries und sauberem Abräumen in `clear_loaded()` |
| **`ui/editor.py`** | `atmosphere_effects`, `desk_image` (Cover-Caching), Desk-/Paper-Renderer-Hooks in `paintEvent`, 4 thematische `page_break_style`-Varianten, `strike_effect`-Mikroeffekte & 1-px-`chassis_shake` im Overlay |
| **`ui/view_panel.py`** & **`ui/main_window.py`** | Checkbox `chk_atmosphere` (*„Atmosphäre-Effekte“*) im Reiter *Ansicht*, synchronisiert mit `act_atmosphere` im Menü *Ansicht* & Befehlspalette (`Strg+P`) |
| **`plugins/schreibtisch_deko.py`** *(neu)* | Eigenständiges Deko- & Chaos-Plugin (Stufe 0–3, Seed + „Neu mischen“, 4-Ecken-Deko, PNG-Requisiten, Lichtkegel, Scanlines, Vignette, Akten-Lochung, Korrekturrand, Mikrodots, Blattstapel, Wasserzeichen/Stempel, nicht-modaler Live-Dialog, `on_unload`) |
| **`tests/test_spec008_atmosphere_deco.py`** *(neu)* | Unit- & Headless-Qt-Tests (`QT_QPA_PLATFORM=offscreen`) für alle 7 Akzeptanzkriterien & Edge Cases |

---

## 4. Nuitka-, Portable- & Kompatibilitäts-Prüfpunkte

* **Build (`build.ps1`):** `assets/` wird im Nuitka-Standalone-Build bereits mitkopiert — alle neuen PNGs unter `assets/textures/` landen automatisch im Paket. Prüfen, dass `assets/textures` im Build-Skript nicht ausgeschlossen ist.
* **Abhängigkeiten:** Keine neuen Pip-Pakete (nur Python-Stdlib + PySide6).
* **Rückwärtskompatibilität:** Bestehende Benutzer-`.json`-Themes ohne die neuen Felder laden fehlerfrei mit neutralen Defaults; fehlende PNG-Pfade fallen still und absturzsicher zurück.
* **Plugin-API v2.1:** `register_desk_renderer` und `register_paper_renderer` sind rein additiv — volle Kompatibilität mit bestehenden Plugins und Geschwisterprojekten.
