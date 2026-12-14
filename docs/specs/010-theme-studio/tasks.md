# Tasks 010: Theme-Studio (Grafischer Theme-Editor + Lineal-Kapsel-Feinschliff)

* **Spec:** `docs/specs/010-theme-studio/spec.md`
* **Plan:** `docs/specs/010-theme-studio/plan.md`

---

## Etappe 1 — Lineal-Kapsel-Fassung & Theme-Helfer (`ui/ruler_widgets.py`, `ui/editor.py`, `core/themes.py`, `core/plugins.py`)
- [x] **T1.1** `ui/ruler_widgets.py` & `ui/editor.py`: Stilspezifische End-Kapsel-Fassung hinter den 3 + 3 runden Lineal-Endknöpfen zeichnen (`acryl`, `wood_brass`, `brass`, `hud`, `steel`) und in `sync_ruler_caps_geometry()` bündig ans Lineal-Ende anschließen (inkl. sauberem Clamping bei schmalem Fenster).
- [x] **T1.2** `core/themes.py`: Rein mathematische Hilfsfunktionen ergänzen:
  * `wcag_contrast_ratio(hex_a, hex_b) -> float`,
  * `unique_user_theme_key(base_name, existing_keys) -> str` (kollisionsfrei & dateisicher),
  * `copy_asset_to_user_themes(src_path, subdir) -> str` (kopiert eigene Bilder/Sounds portabel ins Benutzer-Theme-Verzeichnis),
  * `parse_theme_json_text(key, raw_text) -> Theme` (validiert JSON und füllt fehlende Felder mit sicheren Defaults).
- [x] **T1.3** `core/plugins.py`: `_DEFAULT_CATEGORIES` aktualisieren (`theme_editor`, `schreibtisch_deko` aufnehmen, `chassis_picker` entfernen).
- [x] **Test 1:** Unit-Tests in `tests/test_spec010_theme_studio.py` für `wcag_contrast_ratio`, `unique_user_theme_key`, `copy_asset_to_user_themes`, `parse_theme_json_text` (inkl. kaputtem/unvollständigem JSON) und das Rendern der Lineal-Endkapseln in allen 5 Stilen.

## Etappe 2 — Theme-Studio Kopfzeile, Live-Vorschau sowie Reiter 1 & 2 (`plugins/theme_editor.py`)
- [x] **T2.1** `plugins/theme_editor.py` anlegen (`PLUGIN_META`: *Optik & UI*, `modes: ["publication"]`) mit nicht-modalem, theme-fähigem `ThemeStudioDialog`, `_loading`-Flag, `on_theme_changed`-Sync und sauberem `ctx.on_unload()`.
- [x] **T2.2** Kopfzeile & Theme-Verwaltung umsetzen:
  * Dropdown aller Themes (eingebaute klar markiert & schreibgeschützt),
  * *Als eigenes Theme kopieren…*, *Speichern*, *Umbenennen*, *Löschen* (mit Sicherheitsabfrage & Rückfall auf *Büro*, wenn das aktive Theme gelöscht wird), *Verwerfen/Zurücksetzen*, *Importieren / Exportieren (.json)*,
  * *Als Projekt-Theme setzen* (nur aktiv bei offenem Buchprojekt; schreibt direkt in `projekt.yaml` via `project.save_config()`),
  * Echte Live-Vorschau im Editor + vollständiges Wiederherstellen beim Verwerfen oder Schließen ohne Speichern.
- [x] **T2.3** **Reiter 1 — Farben & Kontrast** umsetzen: gruppierte Farbfelder (Papier & Schreibtisch, Djot-Syntax, Lektorat & Rechtschreibung, Oberfläche & Panels) mit nativem `QColorDialog`, Hex-Anzeige und Live-WCAG-Kontrast-Ampel (Text, Rechtschreibung, Lektorat).
- [x] **T2.4** **Reiter 2 — Papier & Schreibtisch** umsetzen: Dropdowns für `paper_texture`, `desk_texture`, `desk_image`, `page_break_style`, 4-Ecken-Deko (`desk_deco_tl/tr/bl/br`) sowie *Eigenes Bild hinzufügen…* (portables Kopieren).

## Etappe 3 — Reiter 3 & 4 + Ablösung `chassis_picker.py` (`plugins/theme_editor.py`, `plugins/chassis_picker.py`)
- [x] **T3.1** **Reiter 3 — Mechanik & Lineal** umsetzen:
  * `ruler_style`, `ruler_tint`, `ribbon_accent`,
  * `typebar_style` (eingebaute + alle dynamisch von Plugins registrierten Renderer wie z. B. `daisy_wheel`), `typebar_color`, `typebar_image`,
  * `chassis_image` mit skalierter Live-Vorschau & *Eigenes Chassis hinzufügen…*,
  * `strike_effect`, `chassis_shake`, `splash_image`.
- [x] **T3.2** **Reiter 4 — Schrift & Sound** umsetzen:
  * Optionale Theme-Standardschriftart (`font_family` inkl. *Globale Editor-Schrift beibehalten*),
  * Auswahl für `sound_key` und `sound_bell` aus `assets/sounds/` und Benutzerordner jeweils mit direktem Probehören-Button (`▶`, unabhängig vom globalen Stummschalter).
- [x] **T3.3** `plugins/chassis_picker.py` entfernen (Funktion vollständig in Reiter 3 integriert).

## Etappe 4 — Headless-Qt-Tests & Gesamt-Abnahme (`tests/test_spec010_theme_studio.py`)
- [x] **T4.1** Headless-Qt-Tests in `tests/test_spec010_theme_studio.py` für alle 7 Akzeptanzkriterien & Edge Cases:
  * Schutz eingebauter Themes & „Als eigenes Theme kopieren…“,
  * Live-Vorschau & rückstandsloses Verwerfen,
  * WCAG-Kontrast-Ampel (Weiß auf Weiß = Rot, Dunkel auf Hell = Grün),
  * Portables Asset-Kopieren (bleibt nach Löschen der Quelle erhalten),
  * Sound-Probehören-Logik (inkl. Hinweis bei fehlender Datei),
  * Projekt-Theme-Zuweisung (`projekt.yaml`),
  * Löschen des aktiven Themes → Fallback auf *Büro*, Namenskollisionen, ungültiges Import-JSON,
  * Plugin-Hygiene (`ctx.on_unload()` schließt offenes Studio ohne Fenster-Leichen).
- [x] **T4.2** Vollständige Testsuite (`uv run pytest`) ohne Regressionen ausführen.
