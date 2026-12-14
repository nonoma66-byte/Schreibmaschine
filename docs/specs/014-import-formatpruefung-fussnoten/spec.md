# Spec 014: Import-Formatprüfung & Fußnoten-Bereinigung (mit BibTeX-Überführung)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.2.0
* **Basis-Stand:** v5.1.0.0 (`core/text_layout_utils.py`, `ctx.add_bib_entry`, `ctx.set_highlights`, `plugins/mikrotypografie.py`, `plugins/komma_lektorat.py`)
* **Verfassungs-Bezug:** Artikel 1 (sauberes Plaintext-Djot & `literatur.bib`), Artikel 2 (100 % offline, rein regelbasiert ohne KI-Zwang), Artikel 3 (nur Python-Stdlib + PySide6), Artikel 5 (reines Plugin, keine Kern-Kopplung), Artikel 6 (längentreue Maskierung geschützter Djot-Bereiche, keine stillen Eingriffe, `on_unload` schließt Fenster & löscht Highlights), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Wer fertige Texte aus Word (`.docx`), LibreOffice (`.odt`), älteren Manuskripten oder PDFs/OCR nach SchreibmaschinePY importiert, kämpft fast immer mit denselben zwei Altlasten:
1. **Format- und Import-Altlasten:** Doppelte Leerzeichen, Tabulatoren im Fließtext, 3+ Leerzeilen, harte Zeilenumbrüche mit Trennstrichen (`Schreib-\nmaschine`), überflüssige Pandoc-Backslash-Escapes, Leerzeichen vor Satzzeichen (` ,` / ` .`), kaputte Überschriften-Hierarchien oder verwaiste Fußnoten-Referenzen.
2. **Durcheinandergeratene oder Literatur-Fußnoten:** Nach Umstellungen stimmen Fußnoten-Nummern (`[^1]`, `[^7]`, `[^fn3]`) nicht mehr — und wissenschaftliche oder historische Manuskripte bringen oft Dutzende Literaturangaben als einfache Text-Fußnoten mit, die eigentlich sauber in `literatur.bib` und als `[@key, S. 42]`-Zitate gehören.

Das neue Lektorats-Plugin **`plugins/format_pruefung.py`** bündelt beide Aufgaben übersichtlich in einem nicht-modalen Zwei-Reiter-Werkzeug: **nichts wird still verändert**, jeder Befund wird klar angezeigt, im Editor markiert und gezielt (in einem einzigen Undo-Schritt) übernommen.

---

## 2. User Stories

* **US-1 (Import-Altlasten in Sekunden aufspüren):** Als Autor möchte ich ein frisch importiertes `.docx`/`.odt`-Kapitel mit einem Klick auf typische Formatierungs-Altlasten prüfen und sichere Korrekturen (Doppel-Leerzeichen, Leerzeilen-Wüsten, Trennstrich-Umbrüche, Leerzeichen vor Satzzeichen) gesammelt oder einzeln übernehmen können.
* **US-2 (Struktur- & Fußnoten-Integrität prüfen):** Als Autor möchte ich sofort gewarnt werden, wenn eine Überschriftenebene übersprungen wurde (`#` → `###`) oder wenn eine Fußnote im Text keine Definition hat (oder umgekehrt).
* **US-3 (Fußnoten lückenlos neu nummerieren):** Als Autor möchte ich nach dem Verschieben oder Löschen von Textstellen alle Fußnoten des Kapitels mit einem Klick sauber auf `[^1], [^2], [^3], …` neu durchnummerieren können.
* **US-4 (Literatur-Fußnoten nach BibTeX überführen):** Als Sachbuch- oder Geschichtsautor möchte ich Literatur-Fußnoten (z. B. `[^4]: Vgl. Hans Müller: Geschichte der Buchkunst, München 2024, S. 42–45.`) halbautomatisch zerlegen lassen, kurz prüfen/anpassen und per Klick sowohl in `literatur.bib` speichern als auch im Text durch `[vgl. @mueller2024, S. 42–45]` ersetzen können.
* **US-5 (Volle Kontrolle & ein Undo-Schritt):** Jede Ersetzung oder Umnummerierung muss über ein einziges `Strg+Z` rückgängig machbar sein und darf YAML-Frontmatter, Codeblöcke, Tabellen, Attribute `{...}` und Lektoratsnotizen `{% ... %}` niemals anfassen.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Plugin-Integration & Hygiene
* **Plugin-Datei:** `plugins/format_pruefung.py`, Kategorie **Lektorat**.
* **Einstiegspunkte:**
  * Menü *Plugins → Lektorat → Import-Formatprüfung & Fußnoten…*,
  * Befehlspalette (`Strg+P`),
  * Schnell-Button im rechten **Lektorat**-Panel (`ctx.add_panel_button("notes", ...)`).
* **Nicht-modaler Dialog (`QDialog.show()`):** Theme-konform (`button_bg`/`input_bg`/`input_fg`), reagiert live auf `on_theme_changed`, markiert gewählte Befunde im Editor (`ctx.set_highlights(...)`) und räumt bei Schließen oder `ctx.on_unload(...)` Fenster und Highlights vollständig ab (Artikel 6).

### 3.2 Reiter 1 — Import-Formatprüfung
* **Längentreuer Schutz (Artikel 6):** YAML-Frontmatter, Codeblöcke (`` ``` `` / `~~~`), Inline-Code, Raw-Typst, Markdown-/Djot-Tabellen, `{...}`-Attribute und `{% ... %}`-Notizen werden vor jeder Prüfung längentreu maskiert und niemals verändert.
* **Prüfregeln (einzeln per Checkbox aktivierbar):**
  1. **Mehrfache Leerzeichen & Tabs im Fließtext** (`a  b` / `a\tb` → `a b`),
  2. **Überflüssige Leerzeilen** (3 oder mehr aufeinanderfolgende Leerzeilen → 1 Leerzeile),
  3. **Leerzeichen vor Satzzeichen** (` ,`, ` .`, ` ;`, ` :`, ` !`, ` ?` → ohne vorangestelltes Leerzeichen),
  4. **Harte Trennstrich-Umbrüche im Absatz** (z. B. `Schreib-\nmaschine` → `Schreibmaschine` unter Wiederverwendung der Bindestrich-Schutzlogik aus `core/text_layout_utils.py`, die echte Bindestriche wie *Nord-Ost* schützt),
  5. **Import-Escape-Reste & leere Marker** (z. B. `\*`, `\_`, `\[`, `\]`, hängende `\` am Zeilenende, leere `**` / `__`),
  6. **Überschriften-Hierarchie (`⚠` reiner Hinweis):** Meldet Ebenensprünge (z. B. `#` direkt auf `###`),
  7. **Fußnoten-Konsistenz (`⚠` reiner Hinweis):** Meldet Referenzen `[^x]` ohne zugehörige Definition `[^x]: …` sowie verwaiste Definitionen ohne Referenz im Text.
* **Bedienung:**
  * Übersichtliche Trefferliste (Zeile, Kategorie, Fundstelle → Vorschlag),
  * Klick auf einen Treffer springt im Editor an die Stelle und hebt sie farbig hervor,
  * Buttons: **„Prüfen“**, **„Ausgewählten anwenden“**, **„Alle sicheren Korrekturen anwenden“** (atomar in einem einzigen Undo-Schritt; reine `⚠`-Hinweise werden dabei niemals automatisch umgeschrieben).

### 3.3 Reiter 2 — Fußnoten-Bereinigung & BibTeX-Überführung
* **Fußnoten-Scanner:**
  * Findet alle Djot-Fußnotenverweise (`[^label]`) und mehrzeilige Definitionen (`[^label]: ...` inkl. eingerückter Folgezeilen) im aktuellen Dokument.
  * Zeigt eine Tabelle/Liste aller Fußnoten mit Label, Verweis-Zeile, Definitionstext-Vorschau und Typ-Badge:
    * **📚 Literatur-Kandidat** (Heuristik: enthält typische Literaturmerkmale wie Jahreszahl `1700–2099`, Seitenangabe `S.`/`pp.`, `Bd.`/`Jg.`/`Hrsg.`/`Verlag`/`vgl.`/`siehe`/`Autor: Titel`),
    * **📝 Inhalts-Fußnote** (normale Anmerkung).
* **Funktion 1 — Lückenlos neu nummerieren (`1, 2, 3, …`):**
  * Ordnet alle im Dokument in Lesereihenfolge vorkommenden Fußnoten-Labels sauber auf `1, 2, 3, …` um (sowohl alle Verweise im Fließtext als auch alle Definitionen; mehrfach referenzierte Fußnoten behalten konsistent dieselbe neue Nummer).
  * Arbeitet atomar in einem einzigen Undo-Schritt und zeigt vorher eine kurze Vorschau (z. B. *„7 Fußnoten werden neu nummeriert ([^fn12] → [^1], …)“*).
* **Funktion 2 — Ausgewählte Fußnote nach BibTeX überführen:**
  * **Offline-Heuristik-Parser (ohne KI):** Extrahiert aus einer gewählten Literatur-Fußnote Vorschläge für:
    * Präfix (`vgl. `, `siehe `, `s. `),
    * Autor/Herausgeber (`author`),
    * Titel (`title`),
    * Erscheinungsjahr (`year`),
    * Ort/Verlag (`address` / `publisher`),
    * Seitenangabe / Locator (`S. 42–45`),
    * BibTeX-Typ (`book`, `article`, `incollection`, `misc`) und kollisionsfreien `Citation-Key` (z. B. `mueller2024`).
  * **Prüf- & Editiermaske im Dialog:** Der Autor kann alle vorgeschlagenen Felder direkt vor der Übernahme korrigieren und wählen:
    * *Ersetzungsmodus:* **Fußnote komplett durch Zitat ersetzen** (`[^3]` → `[vgl. @mueller2024, S. 42–45]` und Definition entfernen) **oder** **Nur in `literatur.bib` speichern & Fußnote belassen** (für gemischte Text-/Literatur-Fußnoten).
  * **Sicheres Schreiben:** Nutzt `ctx.add_bib_entry(...)` (dublettensicher; existiert der Key bereits in `literatur.bib`, meldet der Dialog dies klar und bietet an, den bestehenden Key direkt fürs Zitat zu verwenden). Fehlt noch ein Buchprojekt / `literatur.bib`, erscheint ein verständlicher Hinweis statt eines Fehlers.

---

## 4. Akzeptanzkriterien

1. **Schutz geschützter Bereiche:** Mehrfach-Leerzeichen oder ` ,` in YAML-Frontmatter, Codeblöcken, Tabellen oder `{% Notizen %}` werden weder gemeldet noch verändert.
2. **Sichere Formatkorrekturen in einem Undo-Schritt:** „Alle sicheren Korrekturen anwenden“ bereinigt Doppel-Leerzeichen, 3+ Leerzeilen, Trennstrich-Umbrüche und Satzzeichen-Leerzeichen zuverlässig; ein einzelnes `Strg+Z` stellt den Originaltext exakt wieder her.
3. **Hinweise bleiben Hinweise:** Überschriften-Sprünge und verwaiste Fußnoten werden gemeldet und angesprungen, aber bei „Alle anwenden“ niemals still geändert.
4. **Kollisionsfreie Fußnoten-Neunummerierung:** Ein Dokument mit `[^fn9]`, `[^2]`, `[^fn9]` (mehrfach zitiert) und `[^4]` wird verlustfrei zu `[^1]`, `[^2]`, `[^1]` und `[^3]` samt passender Definitionen umnummeriert (1 Undo-Schritt).
5. **BibTeX-Überführung End-to-End:** Eine deutsche Literatur-Fußnote wie `[^5]: Vgl. Hans Müller: Geschichte der Buchkunst, München 2024, S. 42–45.` wird sinnvoll in Autor (`Hans Müller`), Titel (`Geschichte der Buchkunst`), Jahr (`2024`), Ort (`München`), Präfix (`Vgl.`) und Locator (`S. 42–45`) zerlegt, sauber in `literatur.bib` geschrieben und im Text durch `[Vgl. @mueller2024, S. 42–45]` ersetzt (samt Entfernen der alten Fußnotendefinition).
6. **Plugin-Hygiene:** Beim Deaktivieren/Neuladen von `format_pruefung.py` schließen sich offene Dialoge sauber und alle Editor-Markierungen verschwinden.

---

## 5. Edge Cases & Schutzregeln

* **Umbruch innerhalb mehrzeiliger Fußnotendefinitionen:** Folgezeilen einer Fußnote (eingerückt mit 2+ Leerzeichen oder Tab) werden beim Entfernen oder Umnummerieren vollständig mit erfasst, ohne nachfolgende normale Absätze zu beschädigen.
* **Echte Bindestriche:** Bei der Trennstrich-Prüfung bleiben zusammengesetzte Wörter (`Nord-\nOst`, `Buch-\nund Satzwerkstatt`) geschützt.
* **Umlaute in BibTeX-Keys:** Bei der Key-Generierung werden deutsche Umlaute sauber nach ASCII normalisiert (`Müller` → `mueller2024`, `Böhm` → `boehm2019`, `Weiß` → `weiss2021`).
* **Dokument ohne `literatur.bib`:** Der BibTeX-Übernehmen-Button meldet klar, dass zuerst ein Buchprojekt (oder ein gespeichertes Dokument mit `literatur.bib`) geöffnet sein muss, während Formatprüfung und Fußnoten-Neunummerierung auch für ungespeicherte Einzeldateien voll funktionieren.

---

## 6. Nicht-Ziele (Out of Scope)

* **KI-gestütztes Zitat-Parsing:** Die Literatur-Erkennung arbeitet bewusst rein regelbasiert/offline (80/20-Lösung); bei exotischen Zitierformen kann der Nutzer die Felder direkt im Dialog anpassen.
* **Automatisches Umschreiben beim Import ohne Rückfrage:** Die Prüfung erfolgt bewusst kontrolliert auf Knopfdruck im Lektorat (Artikel 6).
