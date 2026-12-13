# Spec 008: Schreibtisch-Atmosphäre, Texturen & Chaos-Deko-Plugin

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.1.0
* **Basis-Stand:** v5.0.1.0 (60-FPS-Grafik-Engine mit Pixmap-Caching, Plugin-API v2.1)
* **Verfassungs-Bezug:** Artikel 1 (kein Text-Müll in `.dj`), Artikel 3 (schlanker Nuitka-Kern, keine Fremdpakete, eine Codebasis für Publikation & Büro), Artikel 4 (`%APPDATA%` + `portable.flag`), Artikel 5 (Kern kennt keine Plugins), Artikel 6 (Plugin-Hygiene & `on_unload`), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Die 60-FPS-Engine des Editors bringt bereits Slots für Papier- und Schreibtisch-Texturen mit, die bisher leer sind. Gleichzeitig wünschen sich Autoren für lange Schreibsitzungen mehr haptische Atmosphäre auf dem Papier und rund um das Blatt — bis hin zu einem bewusst lebendigen, „unaufgeräumten“ Schreibtisch mit Requisiten, Lichtkegel, Akten-Lochung oder Punktraster —, während Puristen und der künftige Büro-Modus (*BriefmaschinePY*) eine völlig schlichte Arbeitsfläche benötigen.

Dieses Feature verfolgt daher einen **sauberen Hybrid-Ansatz**: Der Kern erhält lediglich zwei generische Zeichen-Hooks (`desk` und `paper`), ein reproduzierbares Textur-Generator-Skript, Support für Vollbild-Schreibtischbilder sowie dezenten Mechanik-Feinschliff. Die gesamte Schreibtisch- und Papier-Deko lebt dagegen als eigenständiges, jederzeit abschaltbares Plugin (`plugins/schreibtisch_deko.py`).

---

## 2. User Stories

* **US-1 (Nahtlose Texturen & Vollbild-Schreibtisch):** Als Autor möchte ich echte, nahtlose Papier- und Schreibtisch-Strukturen (Bütten, Pergament, Archiv-Filz, Holz, Carbon) sowie wahlweise ein komplettes Schreibtisch-Foto (`desk_image`) nutzen und eigene Bilder im Benutzerverzeichnis ergänzen können.
* **US-2 (Unaufgeräumter Schreibtisch & 4-Ecken-Deko):** Als Autor möchte ich im Plugin einen „Kreatives Chaos“-Grad (Stufe 0 bis 3) und 4-Ecken-Requisiten aktivieren können, sodass links und rechts neben meinem Blatt schräge Haftnotizen, Unterlagen, Kaffeetassen-Ringe, Büroklammern oder eigene PNG-Gegenstände liegen — ohne jemals den Text zu verdecken.
* **US-3 (Papier-Details & Lichtstimmung):** Als Autor möchte ich optional Akten-Lochung, Korrekturrand, Mikrodots (Punktraster), Papier-Vignette, Blattstapel-Kante, dezente Stempel/Wasserzeichen, Schreibtischlampen-Lichtkegel und Sci-Fi-Scanlines live ein- und ausschalten können.
* **US-4 (Mechanik-Feinschliff & Ruhe-Schalter):** Als Autor möchte ich passende Einschlag-Mikroeffekte, thematische Normseiten-Trenner und optional einen winzigen 1-px-Chassis-Rückstoß bei `Enter` erleben (bei 100 % ruhigem Text) — und alle Atmosphäre-Effekte über einen globalen Schalter im Reiter *Ansicht* sofort dämpfen können.
* **US-5 (Saubere Trennung für Puristen & Büro-Modus):** Als Nutzer des schlichten *Büro*-Themes oder des künftigen Büro-Modus möchte ich von Deko-Ballast völlig unberührt bleiben.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Schlanke Kern-Erweiterungen
* **Zwei neue Plugin-Renderer-Hooks (API v2.1+):**
  * `ctx.register_desk_renderer(draw_fn)`: Zeichnet auf dem Schreibtisch **unter** dem Papierblatt und seinem Schatten.
  * `ctx.register_paper_renderer(draw_fn)`: Zeichnet auf dem Papierblatt **unter** dem Text.
  * Beide Hooks räumen beim Entladen/Neuladen eines Plugins automatisch auf (Verfassung Artikel 6).
* **Nahtlose Texturen (`generate_textures.py`):**
  * Eigenständiges Skript (analog `generate_theme_sounds.py`, nur Python-Stdlib + PySide6), das mathematisch nahtlose Graustufen-Kacheln (256×256 px, 6–14 % Deckkraft) erzeugt — universell tauglich für helle und dunkle Themes.
  * Start-Set unter `assets/textures/paper/` (Bütten/Archiv, Pergament, raues Aktenpapier, feines Technik-Raster) und `assets/textures/desk/` (Archiv-Filz, dunkle Werkbank/Holz, Beton/Schiefer, Carbon-Korn).
  * Eigene PNGs unter `%APPDATA%\SchreibmaschinePY\themes\textures\` (bzw. Portable-Ordner) werden vorrangig aufgelöst.
* **Vollbild-Schreibtischbild (`desk_image`):** Neues optionales Theme-Feld, um neben gekachelten Texturen eine vollflächige Schreibtisch-Draufsicht (seitenverhältnistreuer Cover-Modus, gecacht) darzustellen.
* **Theme-spezifische Normseiten-Trenner (`page_break_style`):** Optische Seitentrennlinien (ohne Text-Müll in `.dj`) passen sich dem Theme an — z. B. schlicht (*Büro*), klassische Zierlinie (*Historiker*), technische Daten-Linie (*Sci-Fi*), Akten-Strich (*Krimi*).
* **Mechanik-Feinschliff:**
  * **Einschlag-Mikroeffekte (`strike_effect`):** Ergänzend zum Sci-Fi-Laser-Glühpunkt 2–3 kurz aufblitzende Messing-Fünkchen bei *Steampunk* und ein leichter Farbband-Schatten bei *Historiker* / *Krimi*.
  * **Optionaler 1-px-Chassis-Micro-Shake (`chassis_shake`):** Bei `Enter` (Wagenrücklauf) zuckt **ausschließlich** das untere Maschinen-Chassis für ca. 40 ms um 1 Pixel. Papierblatt und Text bleiben zu 100 % unbewegt.
* **Globaler Schalter „Atmosphäre-Effekte“:** Checkbox im Reiter *Ansicht* (`settings.json`, Standard: `true`), die Texturen, `desk_image`, Einschlag-Mikroeffekte, Micro-Shake sowie die registrierten Desk-/Paper-Renderer mit einem Klick ruhigstellt (Farbpalette, Schriftart und Lineal-Stil bleiben erhalten).

### 3.2 Deko- & Chaos-Plugin (`plugins/schreibtisch_deko.py`)
* **Metadaten:** Kategorie *Optik & UI*, `modes: ["publication"]` (im Büro-Modus automatisch inaktiv).
* **Schreibtisch-Ebene (via `register_desk_renderer`):**
  * **„Kreatives Chaos“-Layer (Stufe 0 = aufgeräumt bis Stufe 3 = voll belebt):** Streut deterministisch (über einen gespeicherten Zufalls-Seed, plus Button **„Neu mischen“**) thematische Requisiten mit weichem Schlagschatten links und rechts neben das Blatt:
    * *Prozedural (sofort ohne externe Bilder verfügbar):* Leicht schräge Haftnotizen/Post-its, halb unter dem Blatt hervorschauende Unterlagen & Karteikarten, dezente Kaffeetassen-Ringe, verstreute Büroklammern, Korrekturstift-Striche.
    * *Eigene PNG-Requisiten:* Freigestellte PNGs aus `assets/deco/` und `%APPDATA%\SchreibmaschinePY\themes\deco\` (z. B. Messing-Lupe, Brille, Kompass, Akte) werden automatisch mit einbezogen.
  * **4-Ecken-Schreibtisch-Deko (`desk_deco_tl`, `desk_deco_tr`, `desk_deco_bl`, `desk_deco_br`):** Optionale feste Eckmotive aus dem Theme oder Plugin; bei zu schmalem Rand links/rechts neben dem Blatt sanft ausgeblendet.
  * **Licht & Stimmung:** Weicher Schreibtischlampen-Lichtkegel (`QRadialGradient`) für dunkle/warme Themes sowie kaum sichtbare horizontale HUD-Scanlines (2–3 % Deckkraft) für *Sci-Fi*.
* **Papier-Ebene (via `register_paper_renderer`):**
  * **Papier-Vignette:** Hauchzarter, gealterter Randverlauf entlang der Blattkanten (z. B. für *Historiker* und *Steampunk*).
  * **Akten-Lochung & Korrekturrand:** Wahlweise 2-fach- oder 4-fach-Lochung links am Blatt (optional dezent mitscrollend) sowie eine feine rote/blaue Korrekturrand-Linie.
  * **Mikrodots / Punktraster:** Hauchzartes Bullet-Journal-Punktraster auf dem Papierblatt (Deckkraft sehr niedrig, sodass Text jederzeit dominiert).
  * **Blattstapel-Kante:** 1–2 minimal versetzte Unterblätter an der sichtbaren oberen Papierkante.
  * **Wasserzeichen / Stempel:** Hauchzarter Text- oder PNG-Stempel (4–8 % Deckkraft, z. B. *„VERTRAULICH“* oder Archiv-Siegel) auf dem Blatt.
* **Bedienung & Persistenz:** Ein nicht-modaler, theme-fähiger Konfigurations-Dialog (*Plugins → Optik & UI → Schreibtisch- & Papier-Deko…*) erlaubt das Live-Umschalten aller Optionen, des Chaos-Grads und das „Neu mischen“. Alle Einstellungen werden über `ctx.load_config()` / `ctx.save_config()` gespeichert.

---

## 4. Akzeptanzkriterien

1. **Saubere Plugin-Trennung:** Wird `schreibtisch_deko.py` im Plugin-Manager deaktiviert oder neu geladen, verschwinden sämtliche Deko-Elemente und der Dialog rückstandslos ohne Fenster-Leichen oder Fehler.
2. **Kein Text jemals verdeckt:** Auf jeder Chaos-Stufe (0–3) und bei jeder Fensterbreite liegt das Papierblatt samt Schatten immer über dem Schreibtisch-Chaos; Papier-Effekte (Mikrodots, Vignette, Lochung, Wasserzeichen) bleiben stets unterhalb niedriger Deckkraftgrenzen hinter dem Text.
3. **Deterministisches Chaos:** Beim Tippen, Scrollen oder Fenster-Wechsel springen die Requisiten nicht umher; erst ein Klick auf „Neu mischen“ ändert das Layout.
4. **Nahtlose Texturen & Nuitka-Sicherheit:** `generate_textures.py` läuft ohne zusätzliche Pip-Pakete durch; alle Kacheln und Benutzer-Assets funktionieren im Entwicklungs-, Nuitka-Standalone- und Portable-Build.
5. **Ruhiges Papier bei Micro-Shake:** Bei `Enter` mit aktiviertem `chassis_shake` bewegt sich ausschließlich das untere Chassis um 1 px; Papier und Text bleiben zu 100 % still.
6. **Stabile 60 FPS:** Alle prozeduralen Ebenen (Lichtkegel, Scanlines, Chaos-Schreibtisch, Texturen) werden zwischengespeichert und nur bei Größen-, Theme- oder Konfigurationswechsel neu gerendert.
7. **Schlichtes Büro-Theme & Ruhe-Schalter:** Im *Büro*-Theme sind alle dramatischen Effekte standardmäßig aus; das Abschalten von „Atmosphäre-Effekte“ im Reiter *Ansicht* beruhigt sofort alle Effekte.

---

## 5. Edge Cases & Schutzregeln

* **Fehlende Bild-Assets:** Verweist ein Theme oder das Plugin auf eine fehlende PNG-Datei (`paper_texture`, `desk_texture`, `desk_image`, `desk_deco_*`), erfolgt ein stiller, absturzsicherer Fallback auf die reine Grundfarbe bzw. prozedurale Elemente.
* **Schmales Fenster / aufgeklappte Seitenleisten:** Sinkt der sichtbare Schreibtisch-Rand neben dem Papier unter eine Mindestbreite (z. B. 60 px), werden Eckendeko und äußere Requisiten sauber ausgeblendet, statt abgeschnitten oder gequetscht zu wirken.
* **Ausgeblendetes Chassis / Fokus-Modus:** Ist das Chassis deaktiviert (`chassis_image="none"` oder Schreibmaschinen-Modus aus), wird kein `chassis_shake` ausgelöst.
* **Rückwärtskompatibilität:** Bestehende Benutzer-`.json`-Themes ohne die neuen Felder laden fehlerfrei mit neutralen Defaults.

---

## 6. Nicht-Ziele (Out of Scope)

* **Interaktive Drag-and-Drop-Positionierung einzelner Schreibtisch-Requisiten** (Stufe 0–3 + „Neu mischen“-Seed reicht für die erste Version; manuelles Verschieben bleibt optional für später).
* **Live-Projektnotizen auf den Haftnotizen** (schöner späterer Bonus für `schreibtisch_deko.py` v1.1).
* **Grafischer Theme-Editor** (siehe Spec 010) und **Sound-Auswahl-Plugin** (`sound_picker.py`).
