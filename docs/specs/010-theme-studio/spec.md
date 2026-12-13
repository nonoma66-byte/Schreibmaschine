# Spec 010: Theme-Studio (Grafischer Theme-Editor als Plugin)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.1.0
* **Basis-Stand:** v5.0.1.0 + Specs 007 & 008 (Plugin-API v2.1, Theme-System, Texturen, Lineal- & Mechanik-Optionen)
* **Verfassungs-Bezug:** Artikel 1 (offene `.json`-Themes), Artikel 3 (schlanker Nuitka-Kern, nur PySide6/Stdlib), Artikel 4 (`%APPDATA%\SchreibmaschinePY\themes\` + `portable.flag`), Artikel 5 (Entkopplung & `_loading`-Flag), Artikel 6 (Plugin-Hygiene & `on_unload`), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Mit den fünf Genre-Themes, neuen Lineal-Stilen (`ruler_style`), Texturen, Vollbild-Schreibtischen (`desk_image`), Chassis-Grafiken, Einschlag-Effekten und Sounds bietet SchreibmaschinePY eine enorme gestalterische Bandbreite — bisher müssen eigene Themes jedoch von Hand als `.json`-Datei bearbeitet werden.

Das **Theme-Studio (`plugins/theme_editor.py`)** macht sämtliche optischen und akustischen Theme-Stellschrauben direkt in einem nicht-modalen Live-Dialog bearbeitbar, schützt vor unleserlichen Farbkombinationen durch einen eingebauten Kontrast-Check und hält den Kern durch die Umsetzung als reines Plugin schlank.

---

## 2. User Stories

* **US-1 (Sicher auf Basis eines bestehenden Themes starten):** Als Autor möchte ich eines der fünf eingebauten Themes mit einem Klick als eigenes Theme kopieren können, um es nach meinem Geschmack anzupassen, ohne die Original-Themes zu beschädigen.
* **US-2 (Sofortige Live-Vorschau):** Als Autor möchte ich beim Anklicken einer Farbe, Textur, Lineal-Optik oder Chassis-Grafik die Veränderung unmittelbar im dahinterliegenden Editor sehen, bevor ich speichere.
* **US-3 (Eingebauter Kontrast-Check):** Als Autor möchte ich gewarnt werden, wenn meine gewählte Text-, Rechtschreib- oder Lektoratsfarbe auf der Papierfarbe zu wenig Kontrast hat, damit mein Manuskript jederzeit augenschonend lesbar bleibt.
* **US-4 (Eigene Bilder & Sounds einbinden):** Als Autor möchte ich eigene Textur-, Schreibtisch-, Chassis- oder Splash-Bilder bequem per Dateidialog auswählen können und Theme-Sounds direkt im Dialog probehören.
* **US-5 (Projekt-Zuweisung & Teilen):** Als Autor möchte ich mein neues Theme mit einem Klick dem aktuellen Buchprojekt zuweisen (`projekt.yaml`) sowie eigene `.json`-Themes exportieren und importieren können.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Plugin-Integration & Workflow
* **Plugin-Datei & Metadaten:** `plugins/theme_editor.py`, Kategorie *Optik & UI*, `modes: ["publication"]`. Erreichbar über *Plugins → Optik & UI → Theme-Studio…* sowie die Befehlspalette (`Strg+P`).
* **Nicht-modaler Dialog:** Das Fenster lässt sich neben dem Editor platzieren (`QDialog.show()`), reagiert selbst auf `on_theme_changed` und schließt sich beim Entladen/Neuladen sauber über `ctx.on_unload(...)` (Verfassung Artikel 6).
* **Theme-Verwaltung (Kopfzeile des Studios):**
  * Auswahl-Dropdown aller verfügbaren Themes (eingebaute + eigene Benutzer-Themes).
  * **Schreibschutz für eingebaute Themes:** Eingebaute Themes können betrachtet und live getestet werden; Änderungen werden über **„Als eigenes Theme kopieren…“** als neue `.json`-Datei in `%APPDATA%\SchreibmaschinePY\themes\` (bzw. Portable-Ordner) gesichert.
  * Für eigene Benutzer-Themes: **Speichern**, **Umbenennen**, **Löschen** (mit Sicherheitsabfrage), **Änderungen verwerfen (Zurücksetzen)** sowie **Exportieren / Importieren** als `.json`.
  * **Ein-Klick-Projektzuweisung:** Button **„Als Projekt-Theme setzen“** (nur aktiv, wenn ein Buchprojekt geöffnet ist), der das aktuell ausgewählte Theme direkt in die `projekt.yaml` einträgt.

### 3.2 Die vier Reiter des Theme-Studios

#### Reiter 1 — Farben & Kontrast
* Übersichtlich gruppierte Farbfelder mit nativem Farbauswahl-Dialog und Hex-Anzeige:
  * *Papier & Schreibtisch:* Papierfarbe, Fließtext, Schreibtisch, Auswahlfarbe, Cursor/Akzent.
  * *Djot-Syntax:* Überschriften, Fett/Kursiv, Links/Zitate, Code, gedimmte Syntaxzeichen.
  * *Lektorat & Rechtschreibung:* Rechtschreib-Wellenlinie, `{+Einfügen+}`, `{-Streichen-}`, `{% Notiz %}`.
  * *Oberfläche & Panels:* Fenster-/Panel-Hintergrund, Panel-Text, Rahmen/Trenner.
* **Live-Kontrast-Check:** Berechnet das Kontrastverhältnis (WCAG-Formel, rein mathematisch ohne Fremdpakete) zwischen Papierfarbe und:
  1. Fließtext (Ziel ≥ 4,5:1),
  2. Rechtschreib-Wellenlinie (Ziel ≥ 3,0:1),
  3. Lektorats-Markierungen (`{+…+}` / `{-…-}`, Ziel ≥ 3,0:1).
* Zeigt pro Paar eine kleine, unaufdringliche Ampel (Grün = gut lesbar, Gelb = knapp, Rot = zu schwach) mit Hinweis-Tooltip — blockiert das Speichern jedoch nicht gewaltsam.

#### Reiter 2 — Papier & Schreibtisch
* Dropdowns für **Papier-Textur** (`paper_texture`) und **Schreibtisch-Textur** (`desk_texture`), automatisch gefüllt aus `assets/textures/` und `%APPDATA%\SchreibmaschinePY\themes\textures\` (inkl. Option *„Keine“*).
* Auswahl für **Vollbild-Schreibtischbild** (`desk_image`) sowie **Normseiten-Trenner-Stil** (`page_break_style`).
* Button **„Eigenes Bild hinzufügen…“**, der eine gewählte PNG-/JPG-Datei sauber in den Benutzer-Asset-Ordner kopiert und im Theme relativ referenziert.

#### Reiter 3 — Mechanik & Lineal
* Auswahl für **Lineal-Stil** (`ruler_style`: `acryl`, `wood_brass`, `brass`, `hud`, `steel`).
* Auswahl für **Typenhebel-Stil** (`typebar_style`: `classic`, `brass`, `laser`, `image` sowie alle dynamisch von Plugins registrierten Renderer wie z. B. `daisy_wheel`) plus Effekt-/Farbband-Farbe.
* **Chassis-Auswahl** (`chassis_image`) mit kleiner Vorschau aus `assets/chassis/` und Benutzerordner (übernimmt perspektivisch die Funktionalität von `chassis_picker.py` direkt an zentraler Stelle).
* Schalter/Auswahl für **Einschlag-Effekt** (`strike_effect`), **1-px-Chassis-Shake** (`chassis_shake`) sowie optionales **Splash-Startbild** (`splash_image`).

#### Reiter 4 — Schrift & Sound
* Optionale **Theme-Standardschriftart** (mit Option *„Globale Editor-Schrift beibehalten“*).
* Auswahl für **Tippsound** (`sound_key`) und **Wagenrücklauf-Klingel** (`sound_bell`) aus `assets/sounds/` und Benutzerordner — jeweils mit einem direkten **Probehören-Button (`▶`)**.

---

## 4. Akzeptanzkriterien

1. **Schutz der Originale:** Eingebaute Themes lassen sich nicht überschreiben; „Als eigenes Theme kopieren…“ legt eine gültige `.json`-Datei im Benutzer-/Portable-Verzeichnis an, die sofort im Theme-Menü der Hauptanwendung erscheint.
2. **Echte Live-Vorschau & sauberes Verwerfen:** Jede Änderung im Dialog ist sofort im Editor sichtbar; ein Klick auf „Verwerfen“ oder Schließen ohne Speichern stellt das vorherige Theme rückstandslos wieder her.
3. **Kontrast-Ampel präzise:** Bei weißem Text auf weißem Papier schlägt die Kontrast-Ampel sofort rot an; bei dunklem Text auf hellem Papier zeigt sie grün.
4. **Eigene Assets portabel:** Über „Eigenes Bild hinzufügen…“ eingebundene Texturen oder Schreibtischbilder werden ins Benutzerverzeichnis kopiert und bleiben auch dann erhalten, wenn die ursprüngliche Datei auf dem Desktop gelöscht wird.
5. **Sound-Probehören funktioniert:** Ein Klick auf `▶` spielt den gewählten Tipp- oder Klingelsound sofort ab, auch wenn der globale Tippsound gerade stummgeschaltet ist (bzw. mit klarem Hinweis, falls keine Datei gewählt ist).
6. **Projekt-Theme-Zuweisung:** „Als Projekt-Theme setzen“ schreibt den Theme-Namen korrekt in `projekt.yaml`, sodass das Projekt beim nächsten Öffnen automatisch mit diesem Theme startet.
7. **Plugin-Hygiene:** Beim Deaktivieren oder Neuladen von `theme_editor.py` schließt sich ein offenes Theme-Studio-Fenster sauber ohne Fehlermeldung oder Fenster-Leiche.

---

## 5. Edge Cases & Schutzregeln

* **Ungültige oder unvollständige Import-JSON:** Beim Importieren einer beschädigten oder unvollständigen `.json`-Datei erscheint eine verständliche Fehlermeldung; fehlende Felder werden mit sicheren Defaults ergänzt (Verfassung Artikel 5).
* **Namenskollisionen:** Beim Duplizieren oder Umbenennen werden ungültige Dateizeichen bereinigt und bestehende Benutzer-Themes nicht still überschrieben.
* **Löschen des aktuell aktiven Themes:** Wird das gerade aktive Benutzer-Theme gelöscht, schaltet die Anwendung sauber auf das Standard-Theme (*Büro*) zurück.
* **Signal-Schleifen:** Beim Wechsel des ausgewählten Themes im Dropdown verhindert ein `_loading`-Flag unnötige Live-Updates und Mehrfach-Auslösungen.
* **Rückwärtskompatibilität:** Neue oder fehlende Theme-Felder (z. B. wenn Spec 007/008 noch nicht vollständig aktiv wären) werden defensiv behandelt, sodass das Plugin niemals abstürzt.

---

## 6. Nicht-Ziele (Out of Scope)

* **Integrierter Bild- oder Sound-Editor:** Das Studio wählt und verwaltet Assets, bearbeitet aber keine Pixel oder Wellenformen (für Sound-Generierung bleibt `generate_theme_sounds.py` bzw. ein späteres `sound_picker.py` zuständig).
* **Konfiguration der Schreibtisch-Chaos-Deko:** Die interaktiven Requisiten, Lochung und Mikrodots bleiben im eigenen Dialog von `plugins/schreibtisch_deko.py` (Spec 008), um das Theme-Studio übersichtlich zu halten.
