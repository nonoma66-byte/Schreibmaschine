# Spec 007: Interaktives Theme-Lineal (Stile, Randwarner, End-Knöpfe & Auswahl-Schieber)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.1.0
* **Basis-Stand:** v5.0.1.0 (60-FPS-Mechanik-Overlay, 5 Genre-Themes, Plugin-API v2.1)
* **Verfassungs-Bezug:** Artikel 1 (natives Djot, kein Text-Müll), Artikel 3 (nur PySide6/Stdlib), Artikel 4 (`settings.json` via `get_user_data_dir()` / `portable.flag`), Artikel 5 (Entkopplung & `_loading`-Flag), Artikel 6 (Plugin-Hygiene), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Das 80-Zeichen-Zeilenlineal ist beim Schreiben der zentrale Blickfang — bisher erscheint es jedoch in allen fünf Genre-Themes als identische sachliche Acryl-Schiene und verschwindet komplett, sobald der Schreibmaschinen-/Walzen-Modus (`F9`) ausgeschaltet ist. Gleichzeitig fehlen im Vollbild- oder Fokus-Modus (ohne ausgeklappte Seitenpaneele) schnelle, greifbare Klick-Tasten für die häufigsten Zeichen- und Autoren-Formatierungen.

Dieses Feature macht das Zeilenlineal sowohl zu einem atmosphärischen Herzstück jedes Themes als auch zu einem echten, dezenten Vollbild-Werkzeug: mit genrespezifischer Materialität, optischem Randwarner, unterem Andocken im freien Scroll-Modus, 3 + 3 frei belegbaren runden End-Knöpfen sowie zwei haptischen Auswahl-Schiebern auf der Skala.

---

## 2. User Stories

* **US-1 (Themenspezifisches Lineal):** Als Autor möchte ich, dass das 80-Zeichen-Lineal stilistisch zu meinem gewählten Genre-Theme passt (z. B. Archiv-Holz mit Messingkante beim Historiker, Cyan-HUD bei Sci-Fi), und bei jedem Zoom gestochen scharf bleibt.
* **US-2 (Optischer Randwarner):** Als Blindtipper möchte ich ab Zeichen 72 bis 80 am rechten Linealrand ein dezentes, zum Theme passendes optisches Signal sehen, kurz bevor die Wagenrücklauf-Klingel ertönt.
* **US-3 (Lineal auch ohne Walze):** Als Autor möchte ich das Lineal samt seiner Format-Knöpfe auch dann nutzen können, wenn der Walzen-Modus (`F9`) ausgeschaltet ist — sauber angedockt am unteren Rand, ohne Text zu verdecken, und weiterhin separat über `F6` ein-/ausblendbar.
* **US-4 (Frei belegbare runde End-Knöpfe):** Als Autor im Vollbildmodus möchte ich links und rechts am Lineal kleine runde, zum Theme passende Bedienelemente für meine wichtigsten Formatierungen (z. B. Fett, Kursiv, Überschrift, Gesperrt, Kapitälchen, Fußnote, Unterstrichen) haben und die Belegung per Rechtsklick selbst bestimmen können.
* **US-5 (Auswahl-Schieber auf dem Lineal):** Als Autor möchte ich beim Markieren eines Wortes oder Textbereichs zwei kleine Reiter auf der Lineal-Skala sehen, die an den Kanten meiner Markierung einrasten und den Bereich dazwischen dezent aufleuchten lassen.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Themenspezifisches Zeilenlineal (`ruler_style`) & Randwarner
* **Neues Theme-Feld `ruler_style`** (Standardwert: `"acryl"`, prozedural über `QPainter` gezeichnet):
  * `acryl` (*Büro / Standard*): Klares, sachliches Acryl wie bisher.
  * `wood_brass` (*Der Historiker*): Warmes Archiv-Holzlineal mit Messingkante und feiner Skala.
  * `brass` (*Fantasy / Steampunk*): Gebürstetes Messing mit winzigen Nieten und gravierter 10er-Skala.
  * `hud` (*Sci-Fi*): Halbtransparentes Cyan-HUD mit feinen Zielmarkierungen am 80er-Rand.
  * `steel` (*Krimi / Noir*): Dunkler Werkzeugstahl mit klaren weißen Teilstrichen und rotem Zeiger.
* **Optischer Randwarner (Zeichen 72–80):** Steht der Cursor in der aktuellen Zeile zwischen Spalte 72 und 80, leuchtet rechts am Lineal ein dezenter, thematisch passender Indikator auf (warmes Messing/Bernstein bei *Historiker*/*Steampunk*, feines rotes HUD-Signal bei *Sci-Fi*, karmesinroter Balken bei *Krimi*; bei *Büro* neutral/aus).

### 3.2 Unteres Andocken ohne Walzen-Modus (`F9` aus)
* Ist der Schreibmaschinen-/Walzen-Modus (`F9`) aktiv, bleibt das Lineal wie gewohnt an der festen Schreiblinie verankert.
* Ist `F9` **deaktiviert** und das Lineal (`F6`) eingeschaltet, dockt das Lineal samt seiner End-Knöpfe und Auswahl-Schieber sauber am **unteren Rand der Editor-Fläche** an, ohne die aktuelle Schreibzeile zu verdecken.
* Das Lineal bleibt in beiden Modi unabhängig über `F6` (und im Reiter *Ansicht*) ein- und ausblendbar.

### 3.3 Runde, frei belegbare End-Knöpfe (3 links + 3 rechts)
* **Gestaltung & Position:**
  * An beiden Enden des Lineals sitzen bis zu **3 runde Bedienelemente links** und **3 runde Bedienelemente rechts** im Stil des aktiven `ruler_style` (z. B. Emaille-Tasten beim *Historiker*, Messing-Drücker bei *Steampunk*, runde HUD-Nodes bei *Sci-Fi*, dunkle Stahlknöpfe bei *Krimi*).
  * Standardmäßig ragen die End-Kapseln **über die linke und rechte Papierkante hinaus** in den Schreibtischbereich, sodass die volle 80-Zeichen-Skala frei bleibt und kein Text verdeckt wird.
  * Nicht belegte Slots werden nicht gezeichnet (aufgeräumte, symmetrische Optik).
  * Das 60-FPS-Mechanik-Overlay bleibt vollständig maus-transparent; ausschließlich die runden End-Knöpfe nehmen Mausklicks und Tooltips entgegen.
* **Aktiv-Zustand:** Steht der Cursor innerhalb einer erkannten Formatierung (z. B. Fett, Kursiv, Überschrift), wird der zugehörige Knopf dezent hervorgehoben.
* **Standard-Belegung ab Werk:**
  * **Links:** Fett (`*…*`), Kursiv (`_…_`), Überschrift-Zyklus (`#` → `##` → `###` → aus).
  * **Rechts:** Gesperrt (`[…]{.sperren}`), Kapitälchen (`[…]{.kapitaelchen}`), Fußnote (`[^n]`).
* **Freie Belegung & Katalog:**
  * Ein **Rechtsklick auf einen beliebigen Knopf** (oder auf das Lineal-Ende) öffnet ein Kontextmenü (*„Slot belegen mit…“* / *„Slot leeren“* / *„Standard wiederherstellen“*).
  * Die persönliche Belegung wird dauerhaft in `settings.json` gespeichert.
  * **Verfügbarer Katalog:**
    * *Kern-Formatierung:* Fett, Kursiv, Hochgestellt, Tiefgestellt, Inline-Code, Textmarker (`{=…=}`), Überschrift-Zyklus, Zitat (`>`), Szenentrenner (`---`), Fußnote (`[^n]`), Lektorats-Notiz (`{% … %}`), Glyphen-Picker, Tabelle.
    * *Feinsatz-Erweiterungen (über `feinsatz.py`):* Gesperrt (`.sperren`), Kapitälchen (`.kapitaelchen`), Versalien (`.versalien`), **Unterstrichen (`[…]{.unterstrichen}`)** — neu als saubere Inline-Klasse für Fließtext (Typst `#underline[...]`, HTML/ePub `text-decoration: underline`), strikt getrennt vom Lektorats-`{+Einfügen+}`.
* **Plugin-Hook (`ctx.register_ruler_action`):** Plugins können eigene Aktionen (ID, Kurz-Label/Symbol, Tooltip, Callback, optionaler Aktiv-Prüfer) für den Lineal-Belegungskatalog registrieren. Beim Entladen eines Plugins werden sie sauber abgeräumt (Verfassung Artikel 6).

### 3.4 Auswahl-Schieber (Tab-Reiter) auf dem Lineal
* Sobald der Nutzer im Editor eine Textauswahl (mindestens 1 Zeichen) aufzieht, erscheinen auf der Lineal-Skala **zwei thematisch gestaltete Schieber/Reiter**, die exakt an der linken und rechten horizontalen Kante der Auswahl anliegen.
* Die Strecke auf dem Lineal zwischen beiden Schiebern leuchtet dezent in der Theme-Akzentfarbe auf.
* Bei einer **mehrzeiligen Auswahl** spannen die Schieber über die aktive Textbreite mit einem dezenten Mehrzeilen-Indikator.
* Sobald die Auswahl aufgehoben wird, blenden sich beide Schieber sofort wieder aus.

---

## 4. Akzeptanzkriterien

1. **Alle 5 Lineal-Stile sichtbar:** Beim Umschalten zwischen *Büro*, *Historiker*, *Steampunk*, *Sci-Fi* und *Krimi* ändert sich das Aussehen von Lineal, Randwarner, End-Knöpfen und Auswahl-Schiebern sofort und ohne Neustart.
2. **Randwarner präzise:** Der Indikator bleibt bis Spalte 71 inaktiv, leuchtet ab Spalte 72–80 deutlich aber dezent auf und erlischt nach Zeilenumbruch sofort.
3. **Beide Modi (`F9` an/aus):** Bei deaktivierter Walze (`F9` aus) und aktiviertem Lineal (`F6` an) sitzt das Lineal sauber am unteren Editor-Rand; alle Knöpfe und Schieber funktionieren identisch zum Walzen-Modus.
4. **Überstehende Knöpfe & Clamping:** Bei ausreichend breitem Fenster liegen die End-Kapseln außerhalb der Papierkante auf dem Schreibtisch; beim Verkleinern des Fensters oder starkem Zoom rutschen sie sauber nach innen, ohne jemals abgeschnitten zu werden.
5. **Freie Belegung persistent:** Ein per Rechtsklick umbelegter Slot (z. B. *Unterstrichen* oder *Lektorats-Notiz*) funktioniert sofort, übersteht einen Neustart (auch im Nuitka- und Portable-Modus) und lässt sich wieder auf Standard zurücksetzen.
6. **Unterstrichen sauber im Export:** `[Wort]{.unterstrichen}` wird über `feinsatz.py` in Typst-PDF, HTML und ePub korrekt unterstrichen dargestellt, ohne das Lektorats-`{+…+}` zu beeinflussen.
7. **Auswahl-Schieber synchron:** Beim Markieren per Maus oder Tastatur (`Umschalt+Pfeil`) bewegen sich die beiden Reiter verzögerungsfrei und exakt an die Kanten der Markierung; der Bereich dazwischen leuchtet dezent auf.
8. **Rückwärtskompatibilität:** Bestehende Benutzer-`.json`-Themes ohne `ruler_style` laden fehlerfrei mit `"acryl"`.

---

## 5. Edge Cases & Schutzregeln

* **Fehlendes Plugin für belegten Slot:** Ist ein Slot mit einer Plugin-Aktion (z. B. aus `feinsatz.py`) belegt und das Plugin wird deaktiviert, bleibt der Slot ohne Absturz deaktiviert/ausgeblendet und aktiviert sich automatisch wieder, sobald das Plugin zurückkehrt.
* **Mausklicks neben den Knöpfen:** Klicks und Textmarkierungen direkt ober- oder unterhalb des Lineals sowie auf dem Schreibtisch dürfen durch die End-Kapseln niemals abgefangen werden.
* **Hohe DPI & Zoom (`Strg + +` / `Strg + -`):** Lineal-Skala, Auswahl-Schieber und runde Knöpfe skalieren bei 125 % / 150 % Windows-Skalierung und Editor-Zoom ohne Versatz.
* **Fokus- & Vollbildmodus (`F8`, `F11`):** Das Lineal funktioniert nahtlos im Vollbild; das Ein-/Ausblenden der Seitenleisten (`F10`, `F11`) aktualisiert die Position der End-Kapseln sofort.
* **Büro-Modus (`--mode=office`):** Das klassische Schreibmaschinen-Lineal greift nicht in den separaten WYSIWYG-Büro-Editor ein.

---

## 6. Nicht-Ziele (Out of Scope)

* **Drag-and-Drop-Verschieben der Auswahl-Schieber mit der Maus** zum Ändern der Textmarkierung (die Schieber sind eine visuelle Rückmeldung, kein zweiter Auswahl-Mechanismus).
* **Schreibtisch-Texturen, Lichtkegel und Deko-Requisiten** (siehe Spec 008).
* **Grafischer Theme-Editor** (siehe Spec 010).
