# Spec 016 — Bildreihen-Layoutmodi (`::: bildreihe`)

## 1. Ziel & Motivation
Bisher rendert `#bildreihe` in Typst alle Bilder einer Reihe in gleich breiten `1fr`-Spalten mit fester Höhe (`height: hoehe`). Sobald Hoch- und Querformate gemischt in einer Reihe stehen (oder 3–6 Querformate nebeneinander liegen), wird ein breites Querformat bei fester Höhe breiter als seine `1fr`-Spalte und überlappt Nachbarbilder bzw. den Satzspiegelrand.

Dieses Feature erweitert `::: bildreihe` um praxistaugliche Layoutmodi, vertikale Ausrichtung, Spaltenabstand und mehrzeiligen Raster-Umbruch — bei voller Abwärtskompatibilität für bestehende Manuskripte.

## 2. Fachliche Anforderungen
1. **Abwärtskompatibilität:** Bestehende `::: bildreihe`-Blöcke ohne `modus`-Attribut verhalten sich weiterhin exakt wie bisher (`klassisch`).
2. **Vier Layoutmodi (`modus=...`):**
   * **`proportional` (Standard für neu eingefügte Bildreihen im Dialog):** Typst misst das Seitenverhältnis aller Bilder einer Zeile und verteilt die Spaltenbreiten proportional. Alle Bilder der Zeile bleiben exakt gleich hoch (maximal `hoehe`, bei Überbreite automatisch sanft für die ganze Zeile reduziert), nichts wird beschnitten oder überlappt.
   * **`einpassen`:** Gleich breite Spalten; jedes Bild wird ohne Beschnitt in seine Spalte und Maximalhöhe eingepasst (Querformate skalieren proportional herunter). Der feine 0,4-pt-Rahmen liegt weiterhin eng am Bild an.
   * **`kacheln`:** Gleich breite Spalten mit einheitlicher Zielhöhe `hoehe`; Bilder füllen ihre Kachel zentriert beschnitten (`fit: "cover"`).
   * **`klassisch`:** Bisheriges Verhalten (feste Höhe `hoehe` in `1fr`-Spalten).
3. **Vertikale Ausrichtung (`ausrichtung=unten|mitte|oben`):**
   * Aktiv im Modus `einpassen`, Standard `unten` (gemeinsame Grundlinie direkt über den `(a)/(b)`-Untertiteln).
   * Alternativ `mitte` (vertikal zentriert) oder `oben` (oberkantenbündig). Alle Teil-Untertitel `(a), (b), ...` stehen in derselben Zeile stets auf einer gemeinsamen Höhe.
4. **Spaltenabstand (`abstand=...`):**
   * Beliebige Typst-Länge (`mm`, `cm`, `pt`), Standard `3.5mm`. Wird im Djot-Parser ausgewertet und im Dialog angeboten.
5. **Mehrzeiliges Raster (`spalten=N`):**
   * Optional feste Spaltenzahl pro Zeile (z. B. `spalten=2` für 2×2 bei 4 Bildern, `spalten=3` für 3×2 bei 5–6 Bildern) unter einer gemeinsamen Abbildungsunterschrift mit fortlaufender Beschriftung `(a)` bis `(f)` (bzw. darüber hinaus).
   * Unvollständige letzte Zeilen behalten die Spaltenbreite der oberen Zeilen und werden sauber zentriert.
6. **Bestehende Bildreihen im Dialog bearbeiten:**
   * Doppelklick / Strg+Klick auf eine bestehende `::: bildreihe`-Kapsel lädt Bilder, Teil-Untertitel, Gesamtunterschrift, Quelle und sämtliche Attribute wieder vollständig in den Dialog.
7. **HTML/ePub-Fallback:**
   * Die neuen Attribute (`modus`, `ausrichtung`, `spalten`, `abstand`) werden im HTML/ePub-Fallback sinnvoll per CSS-Klassen/Styles abgebildet.

## 3. Randfälle & Verfassungsprüfung
* **Plaintext-First (Art. 1):** Ausschließliche Steuerung über lesbare Djot-Attribute in `::: bildreihe {...}`.
* **Rahmen-Geometrie & `no-frame` (Art. 7):** Messungen in Typst berücksichtigen exakt den aktiven Außenrahmen (`frame-box` aus `image_style.typ`), egal ob `rahmen: true`, `rahmen: false`, global deaktiviert oder mit benutzerdefinierter Rahmenstärke.
* **Vorlagen-Unabhängigkeit (Art. 7):** Alle neuen Typst-Parameter besitzen sichere Standardwerte; ältere Aufrufe von `#bildreihe(...)` bleiben unverändert lauffähig.
* **Signal-Stabilität (Art. 5):** Beim Vorbefüllen des Dialogs werden Signal-Schleifen über ein `_loading`-Flag verhindert.
