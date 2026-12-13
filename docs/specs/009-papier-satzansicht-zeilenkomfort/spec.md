# Spec 009: Papier-Satzansicht & Zeilenkomfort (Live-Ausrichtung, Blocksatz & Strg+J)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.1.0
* **Basis-Stand:** v5.0.1.0 (`QTextEdit`-Papier-Editor, `feinsatz.py`, `djot_core`)
* **Verfassungs-Bezug:** Artikel 1 (Plaintext-First, kein Text-Müll in `.dj`), Artikel 3 (nur PySide6/Stdlib), Artikel 4 (`settings.json` via `get_user_data_dir()` / `portable.flag`), Artikel 5 (UI-Stabilität & `_loading`-Flag), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Im Editor wird der gesamte Fließtext bislang strikt linksbündig dargestellt — selbst dann, wenn ein Absatz per `::: zentriert` oder `::: rechts` explizit anders ausgerichtet ist. Außerdem fehlt Autoren beim Schreiben in Proportionalschriften eine optionale Blocksatz-Ansicht, mit der sich bereits beim Tippen erkennen lässt, wo lange Zusammensetzungen große Wortlücken reißen und ein gezieltes weiches Trennzeichen (`\u00AD` / `&shy;`) sinnvoll ist. Schließlich fehlt mit `Strg+J` ein schneller Klassiker, um hart umgebrochene Zeilen (z. B. nach dem Kopieren aus PDFs, E-Mails oder alten Manuskripten) sauber zu einem Absatz zusammenzuziehen.

Dieses Feature verbessert die optische Satz-Vorschau direkt auf dem Papierblatt und den täglichen Zeilenkomfort — ohne die `.dj`-Plaintext-Datei zu verschmutzen und ohne den Undo-Verlauf zu stören.

---

## 2. User Stories

* **US-1 (Live-Ausrichtung auf dem Papier):** Als Autor möchte ich, dass Absätze innerhalb von `::: zentriert` und `::: rechts` direkt auf dem Papierblatt zentriert bzw. rechtsbündig erscheinen, damit ich die Wirkung meines Layouts schon beim Schreiben sehe.
* **US-2 (Optionale Blocksatz-Vorschau mit Live-`\u00AD`):** Als Autor möchte ich im Reiter *Ansicht* eine optionale Blocksatz-Darstellung einschalten können, bei der meine manuell gesetzten weichen Trennzeichen (`\u00AD`) sofort live am Zeilenende umbrechen und mir zeigen, wo es im Satz hakt.
* **US-3 (Zeilen zusammenfassen per `Strg+J`):** Als Autor möchte ich mit `Strg+J` markierte Zeilen (oder ohne Markierung die nächste Zeile) in einem Schritt zu einem sauberen Absatz zusammenziehen können — inklusive optionaler Wiederherstellung getrennter Wörter am Zeilenende (`Wort-\ntrennung` → `Worttrennung`) und vollem `Strg+Z`-Rückgängigmachen.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Live-Ausrichtung (`::: zentriert` / `::: rechts`)
* Ein leichter, entprellter Durchlauf erkennt Djot-Container-Blöcke der Klassen `zentriert` und `rechts` (`::: zentriert` … `:::` sowie `::: rechts` … `:::`).
* Die enthaltenen Textabsätze werden rein optisch über das Absatzformat des Editors (`AlignCenter` bzw. `AlignRight`) ausgerichtet; die Begrenzungszeilen (`::: …`) bleiben ruhig lesbar.
* **Kein Eingriff in Datei & Verlauf:** Die optische Ausrichtung verändert niemals den Plaintext-Inhalt, setzt kein „Geändert“-Sternchen (`documentModified`) und erzeugt keine Einträge im Undo-/Redo-Verlauf (`Strg+Z` / `Strg+Y`).
* Verschwindet ein `::: zentriert`- oder `::: rechts`-Block (oder wird geschlossen), springt die Ausrichtung sofort wieder auf den regulären Absatzstandard (linksbündig oder aktiver Blocksatz) zurück.

### 3.2 Optionale Blocksatz-Vorschau (`AlignJustify`) & Live-`\u00AD`
* **Schalter im Reiter *Ansicht*:** Neue Checkbox **„Blocksatz-Vorschau“** (dauerhaft in `settings.json`, Standard: `false`).
* **Darstellung:** Ist die Option aktiv, werden reguläre Fließtext-Absätze im Blocksatz (`AlignJustify`) dargestellt. Ausgenommen bleiben automatisch:
  * YAML-Frontmatter (`---` … `---`),
  * Codeblöcke (`` ``` `` … `` ``` ``),
  * Überschriften (`#` …),
  * Tabellenzeilen (`| … |`),
  * sowie explizit über `::: zentriert` oder `::: rechts` ausgerichtete Blöcke.
* **Live-Wirkung weicher Trennzeichen (`\u00AD`):** Manuell eingefügte weiche Trennzeichen brechen im Blocksatz-Modus sofort live am Zeilenende um und zeigen das Trennzeichen an der Umbruchstelle. Es werden **niemals** automatisch unsichtbare `\u00AD`-Zeichen in die `.dj`-Datei eingefügt.

### 3.3 Zeilen zusammenfassen (`Strg+J`)
* **Tastenkürzel & Befehl:** Globaler Editor-Befehl **„Zeilen zusammenfassen“** auf `Strg+J` (ebenfalls über Befehlspalette `Strg+P` und Menü *Bearbeiten* erreichbar).
* **Mit Textauswahl:**
  * Fasst alle markierten, nicht-leeren Zeilen innerhalb eines Absatzes durch ein einzelnes Leerzeichen zu einer durchgehenden Zeile zusammen.
  * **Absatzgrenzen respektieren:** Leerzeilen innerhalb einer großen Markierung bleiben als echte Absatzgrenzen erhalten (es werden also jeweils die zusammenhängenden Zeilenblöcke geglättet, statt das halbe Kapitel in einen einzigen Riesenabsatz zu pressen).
  * **Intelligentes Ent-Trennen:** Endet eine Zeile auf einen einzelnen Trennstrich direkt nach einem Buchstaben und beginnt die Folgezeile mit einem Kleinbuchstaben (z. B. `Schreib-\nmaschine` → `Schreibmaschine`), wird der Trennstrich beim Zusammenziehen sauber entfernt; echte Bindestrich-Wörter vor Großbuchstaben oder nach Leerzeichen (z. B. `Buch-\nund Satzwerkstatt`, `Nord-\nOst`) bleiben erhalten.
* **Ohne Textauswahl:** Zieht die unmittelbar nächste Zeile (sofern sie keine Leerzeile ist) an die aktuelle Zeile heran und wendet dieselbe Leerzeichen-/Trennstrich-Logik an.
* **Einzelner Undo-Schritt:** Die gesamte Operation wird als ein atomarer Bearbeitungsblock ausgeführt, sodass ein einziges `Strg+Z` den exakten Ausgangszustand wiederherstellt.

---

## 4. Akzeptanzkriterien

1. **Live-Ausrichtung ohne Nebenwirkungen:** Ein `::: zentriert`- oder `::: rechts`-Block richtet sich nach dem Tippen verzögerungsfrei optisch aus; beim Öffnen einer gespeicherten Datei mit solchen Blöcken bleibt das Dokument unverändert (`isModified == False`), und `Strg+Z` macht ausschließlich echte Textänderungen rückgängig.
2. **Blocksatz schont Strukturblöcke:** Bei aktivierter „Blocksatz-Vorschau“ erscheinen Fließtext-Absätze im Blocksatz, während YAML-Kopf, Codeblöcke, Überschriften, Tabellen und `::: zentriert`/`::: rechts`-Blöcke sauber ihre eigene Ausrichtung behalten.
3. **Live-`\u00AD` sichtbar:** Das Einfügen eines weichen Trennzeichens (`\u00AD`) in ein überlanges Wort am Zeilenumbruch teilt das Wort im Blocksatz-Modus sofort an dieser Stelle.
4. **`Strg+J` arbeitet präzise:** Markierte hart umgebrochene Zeilen werden unter Erhalt von Leerzeilen zusammengezogen; `Wort-\ntrennung` wird zu `Worttrennung`; ein einmaliges `Strg+Z` stellt alles vollständig wieder her.
5. **Persistenz:** Die Einstellung „Blocksatz-Vorschau“ bleibt nach einem Neustart erhalten (inkl. Nuitka- und Portable-Modus).
6. **Stabile Performance:** In langen Kapiteln (> 10.000 Wörter) verursachen Ausrichtungs-Durchlauf und Blocksatz kein spürbares Ruckeln beim Tippen oder Scrollen.

---

## 5. Edge Cases & Schutzregeln

* **Unvollständige Blöcke beim Tippen:** Fehlt bei einem frisch begonnenen `::: zentriert` noch das schließende `:::`, darf nicht das gesamte restliche Dokument unkontrolliert flackern (nur bis zum nächsten schließenden `:::` bzw. defensiv begrenzt, bis der Block geschlossen ist).
* **YAML-Kopf & Codeblöcke bei `Strg+J`:** `Strg+J` innerhalb des YAML-Frontmatters oder eines Codeblocks darf keine Schlüssel-Wert-Paare versehentlich zerstören (oder führt die Aktion dort nur auf explizite Einzelzeilen-Auswahl aus).
* **Zusammenspiel mit Fokus-Modus (`F8`) & Walzen-Modus (`F9`):** Nach Ausrichtungs- oder Blocksatz-Wechsel bleibt die aktive Zeile im Walzen-Modus sauber an der Schreiblinie ausgerichtet.
* **Wechsel Monospace ↔ Proportionalschrift:** Beim Umschalten der Schriftart aktualisiert sich der Blocksatz-Umbruch sofort ohne Darstellungsfehler.
* **Signal-Schleifen:** Das Laden der Checkbox „Blocksatz-Vorschau“ in die UI nutzt das `_loading`-Flag (Verfassung Artikel 5).

---

## 6. Nicht-Ziele (Out of Scope)

* **Automatische deutsche Silbentrennung im Editor:** Es werden weder Wörterbuch-Trennalgorithmen im Editor ausgeführt noch automatisch `\u00AD`-Zeichen in `.dj`-Dateien geschrieben (vollständige automatische Silbentrennung bleibt Aufgabe von Typst/Pandoc beim Export).
* **Vollständiger WYSIWYG-Modus für Publikationen:** Djot-Syntax bleibt im Publikations-Editor weiterhin klar sichtbar.
