# Plan 010: Theme-Studio (Grafischer Theme-Editor + Lineal-Kapsel-Feinschliff)

* **Spec:** `docs/specs/010-theme-studio/spec.md`
* **Tasks:** `docs/specs/010-theme-studio/tasks.md`
* **Verfassungs-Check:** Artikel 1 (offene `.json`-Themes), Artikel 3 (nur Python-Stdlib + PySide6, keine Fremdpakete), Artikel 4 (`%APPDATA%\SchreibmaschinePY\themes\` + `portable.flag`), Artikel 5 (Entkopplung & `_loading`-Flag), Artikel 6 (Plugin-Hygiene & `on_unload`), Artikel 9 (SDD)

---

## 1. Architektur-Überblick

Das Theme-Studio entsteht als eigenständiges, nicht-modales Plugin `plugins/theme_editor.py` (`category: "Optik & UI"`, `modes: ["publication"]`) und löst das bisherige Einzel-Plugin `plugins/chassis_picker.py` ab, damit alle optischen und akustischen Stellschrauben an genau einer zentralen Stelle liegen. Gleichzeitig rundet ein gezielter Feinschliff an `ui/ruler_widgets.py` die Optik der 3 + 3 Lineal-Endknöpfe ab: Sie erhalten eine stilspezifische Fassung/Halterung, die bündig ans Zeilenlineal anschließt, statt frei in der Luft zu schweben.

```text
ui/ruler_widgets.py + ui/editor.py  (Optischer Feinschliff)
  └── RulerEndCapWidget: stilspezifische Fassung (Acryl-Schiene, Holz-Messing-Endstück,
      Messing-Kapsel, abgeschrägtes HUD-Modul, Stahl-Endgehäuse) direkt am Lineal-Ende

core/themes.py  (schlanke, headless testbare Helfer)
  ├── wcag_contrast_ratio(hex_a, hex_b) -> float   (reine Mathematik, 0 Fremdpakete)
  ├── unique_user_theme_key(base_name) -> str      (kollisionsfrei, sanitize_theme_key)
  ├── copy_asset_to_user_themes(src, subdir) -> str (portabel in %APPDATA%/themes/<subdir>/)
  └── parse_theme_json_text(key, raw_text) -> Theme (validiert & ergänzt sichere Defaults)

plugins/theme_editor.py  (neu; löst plugins/chassis_picker.py ab)
  ├── Kopfzeile:
  │     • Theme-Auswahl (eingebaute schreibgeschützt + eigene Benutzer-Themes)
  │     • Als eigenes Theme kopieren… | Speichern | Umbenennen | Löschen | Verwerfen
  │     • Importieren / Exportieren (.json) | Als Projekt-Theme setzen (projekt.yaml)
  ├── Reiter 1 — Farben & Kontrast:
  │     • Gruppierte Farbfelder (Papier/Schreibtisch, Djot-Syntax, Lektorat, Oberfläche)
  │     • Live-WCAG-Ampel (Text ≥ 4,5:1 | Rechtschreibung ≥ 3,0:1 | Lektorat ≥ 3,0:1)
  ├── Reiter 2 — Papier & Schreibtisch:
  │     • paper_texture, desk_texture, desk_image, page_break_style, desk_deco_tl/tr/bl/br
  │     • Button „Eigenes Bild hinzufügen…“ (kopiert portabel ins Benutzerverzeichnis)
  ├── Reiter 3 — Mechanik & Lineal (übernimmt chassis_picker.py):
  │     • ruler_style, ruler_tint, ribbon_accent
  │     • typebar_style (inkl. dynamischer Plugin-Renderer wie daisy_wheel), typebar_color, typebar_image
  │     • chassis_image mit Live-Vorschau + „Eigenes Chassis hinzufügen…“
  │     • strike_effect, chassis_shake, splash_image
  └── Reiter 4 — Schrift & Sound:
        • font_family (inkl. „Globale Editor-Schrift beibehalten“)
        • sound_key & sound_bell + direkter Probehören-Button (▶, auch bei stummem Tippsound)
```

---

## 2. Zentrale Design-Entscheidungen

### 2.1 Lineal-Endkapsel-Fassung (Kein „Schweben“ mehr)
* `RulerEndCapWidget.paintEvent()` zeichnet vor den runden Knöpfen eine schlanke, zum jeweiligen `ruler_style` passende Halterung/Fassung samt weichem Schatten und kleiner Verbindungslasche zur Linealkante:
  * `acryl`: abgerundete transluzente Acryl-Fassung mit feinem Rand & oberem Lichtreflex,
  * `wood_brass`: abgerundetes Archiv-Holz-Endstück mit polierter Messing-Einfassung,
  * `brass`: gebürstete Messing-Kapsel mit feiner Gravurkante,
  * `hud`: abgeschrägtes dunkles Cyan-HUD-Gehäuse mit leuchtender Kontur,
  * `steel`: dunkles Werkzeugstahl-Gehäuse mit metallischer Fase.
* In `TypewriterEditor.sync_ruler_caps_geometry()` schließen die End-Kapseln eng an das Lineal-Ende (`bar_left - lw + 2` bzw. `bar_left + bar_w - 2`, geklemmt auf den sichtbaren Viewport) an — dadurch wirken die 3 + 3 Knöpfe wie fest ins Lineal eingelassene Tasten.

### 2.2 Live-Vorschau, Schreibschutz & sauberes Verwerfen
* Beim Öffnen merkt sich das Theme-Studio eine tiefe Kopie des zuvor aktiven Themes (`_baseline_theme`, `_baseline_key`) sowie der aktuell gewählten Theme-Daten (`_original_draft`).
* Jede Bearbeitung im Dialog arbeitet auf einer veränderlichen Kopie (`_working_theme`) und wendet sie sofort per `window.apply_theme(_working_theme)` live im Editor an (ohne `settings.json` oder `.json`-Dateien anzufassen).
* **Schreibschutz eingebauter Themes:** Ist `key in BUILTIN_THEMES` und keine Benutzer-Datei vorhanden (bzw. Original-Theme), ist *Speichern* / *Umbenennen* / *Löschen* gesperrt; ein deutlicher Hinweis und der Button **„Als eigenes Theme kopieren…“** legen eine neue kollisionsfreie `.json`-Datei unter `%APPDATA%\SchreibmaschinePY\themes\` (bzw. Portable-Ordner) an, wechseln darauf und aktualisieren das Hauptfenster-Dropdown via `window.refresh_themes()`.
* **Verwerfen / Schließen ohne Speichern:** Stellt rückstandslos das gespeicherte Theme bzw. das beim Öffnen aktive Theme wieder her (`window.apply_theme(...)`), sodass keine ungespeicherten Vorschau-Reste hängen bleiben.
* **Löschen des aktuell aktiven Themes:** Schaltet sauber auf `BUILTIN_THEMES["buero"]` zurück, speichert `settings.theme = "buero"` und aktualisiert alle Dropdowns.

### 2.3 Rein mathematische WCAG-Kontrast-Ampel
In `core/themes.py`:
* Relative Luminanz nach WCAG 2.1 (`sRGB` → linearisiert → `0.2126 R + 0.7152 G + 0.0722 B`).
* Kontrastverhältnis `(L_hell + 0.05) / (L_dunkel + 0.05)` (Bereich `1.0` bis `21.0`).
* Ampel-Schwellen (mit präzisem Verhältnis-Tooltip, blockiert Speichern nicht):
  * **Fließtext auf Papier:** Grün ≥ `4.5`, Gelb ≥ `3.0`, Rot `< 3.0`.
  * **Rechtschreib-Wellenlinie auf Papier:** Grün ≥ `3.0`, Gelb ≥ `2.2`, Rot `< 2.2`.
  * **Lektorat (`{+…+}` & `{-…-}` auf Papier, schlechteres Paar maßgeblich):** Grün ≥ `3.0`, Gelb ≥ `2.2`, Rot `< 2.2`.

### 2.4 Portables Asset-Management & Sound-Probehören
* **„Eigenes Bild hinzufügen…“** (Texturen, `desk_image`, `chassis_image`, `splash_image`, Eckendeko) kopiert die ausgewählte Datei über `copy_asset_to_user_themes(src, subdir)` konfliktfrei in `%APPDATA%\SchreibmaschinePY\themes\<subdir>\` (bzw. Portable-Ordner) und speichert ausschließlich den relativen Dateinamen im Theme — bleibt also auch nach Löschen der Quelldatei auf dem Desktop intakt!
* **Sound-Probehören (`▶`):** Nutzt einen eigenen `QSoundEffect` im Dialog (völlig unabhängig von `editor.sound.enabled`), löst die gewählte WAV-Datei über `resolve_theme_asset(..., subdirs=("", "sounds"))` (bzw. Standard `key.wav`/`bell.wav`) auf und spielt sie sofort ab — bei fehlender Datei erscheint ein klarer Statushinweis.

### 2.5 Ablösung von `plugins/chassis_picker.py`
* `plugins/chassis_picker.py` wird gelöscht und aus `_DEFAULT_CATEGORIES` in `core/plugins.py` durch `"theme_editor": "Optik & UI"` und `"schreibtisch_deko": "Optik & UI"` ersetzt.
* Reiter 3 des Theme-Studios enthält eine vollwertige Chassis-Auswahl (inkl. „Standard `typenwerk`“, „Kein Foto-Chassis (`none`)“, aller Bilder aus `assets/chassis/` & Benutzerordner, skalierter Live-Vorschau und *„Eigenes Chassis hinzufügen…“*).

---

## 3. Betroffene Dateien & Änderungen

| Datei | Änderung |
| :--- | :--- |
| **`ui/ruler_widgets.py`** & **`ui/editor.py`** | Stilspezifische Fassung/Halterung hinter den 3+3 runden Lineal-Endknöpfen + bündiges Andocken ans Lineal-Ende |
| **`core/themes.py`** | `wcag_contrast_ratio()`, `unique_user_theme_key()`, `copy_asset_to_user_themes()`, `parse_theme_json_text()` |
| **`core/plugins.py`** | `_DEFAULT_CATEGORIES` aktualisieren (`theme_editor`, `schreibtisch_deko`; `chassis_picker` entfernen) |
| **`plugins/theme_editor.py`** *(neu)* | Vollständiges 4-Reiter-Theme-Studio (Live-Vorschau, WCAG-Ampel, Asset-Kopieren, Chassis-Vorschau, dynamische `typebar_style`-Liste inkl. Plugin-Renderer, Sound-Probehören `▶`, Projekt-Theme-Button, JSON-Import/Export, `on_unload`) |
| **`plugins/chassis_picker.py`** *(entfernt)* | Abgelöst durch Reiter 3 im Theme-Studio |
| **`tests/test_spec010_theme_studio.py`** *(neu)* | Unit- & Headless-Qt-Tests (`QT_QPA_PLATFORM=offscreen`) für alle 7 Akzeptanzkriterien, alle Edge Cases & Lineal-Kapsel-Fassung |

---

## 4. Nuitka-, Portable- & Kompatibilitäts-Prüfpunkte

* **Abhängigkeiten:** Ausschließlich Python-Stdlib + PySide6 (`QtWidgets`, `QtGui`, `QtMultimedia.QSoundEffect`).
* **Pfade & Portable:** Alle Benutzer-Themes & kopierten Assets landen zwingend unter `get_user_themes_dir()` → `%APPDATA%\SchreibmaschinePY\themes\` bzw. neben `portable.flag` (Artikel 4).
* **Keine stillen Änderungen im Kern:** Keine Breaking Changes an `AppContext` (Plugin-API v2.1 bleibt 100 % stabil).
