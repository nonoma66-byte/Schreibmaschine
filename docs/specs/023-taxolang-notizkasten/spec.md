# Spec 023: TaxoLang-Notizkasten, Profil-Zettel-Editor & Kapitel-Radar

* **Status:** Umgesetzt (Etappen 1–5 vollständig verifiziert)
* **Ziel-Release:** v5.6.0.0
* **Basis-Stand:** v5.5.0.0 (`text_core` / Spec 022, `core/taxolang_engine.py` für TaxoLang v0.2.0 PyO3 + CLI-Fallback)
* **Betroffene Bereiche:**
  * Wiederverwendbares Editor-Widget (`ui/taxo_card_editor.py`, unabhängig von SchreibmaschinePY-Interna)
  * Neues Plugin (`plugins/taxo_kasten.py`, Kategorie *„Quellen & Medien“*, Service `"taxo_kasten"`)
  * Optionale lose Anbindung an `plugins/text_core.py` (T2/T3/T5)
  * Verifikation `.zip`-Projekttransport (`core/project.py`)

---

## 1. Ziel & Motivation (Warum?)

Bisherige Projektnotizen liegen entweder als lose `.dj`-Textdateien (`notizen/`) oder als flache Listen (`lexikon.yaml`, `zeitschiene.yaml`) vor. Für tiefere Recherchen — etwa historische Personenbeziehungen, Orts-Hierarchien, Glossare, Zeitabschnitte oder Warenkunde-Einträge in Kochbüchern — fehlen vernetzte Karteikarten mit klaren Beziehungen und Rückverweisen ins Manuskript.

Mit **TaxoLang v0.2.0** existiert bereits ein eigenes, langzeitstabiles Plaintext-Format samt bereits angebundener Engine (`core/taxolang_engine.py`: natives PyO3-Modul `taxolang` mit transparentem CLI-Fallback). Diese Spec verankert TaxoLang als optionalen, **100 % portablen Projekt-Notizkasten (`taxo/`)** in SchreibmaschinePY — ohne bestehende Formate (Djot, BibTeX, `lexikon.yaml`, `zeitschiene.yaml`) zu verdrängen. Gleichzeitig entsteht mit dem profilgesteuerten **`TaxoCardEditor`** der wiederverwendbare Kernbaustein für *Kochmaschine* und den geplanten eigenständigen *TaxoLang-Editor*.

---

## 2. User Stories

* **US-1 (Portabler Zettelkasten):** Als Autor möchte ich in meinem Projektordner unter `taxo/` einzelne `.taxo`-Zettel (1 Zettel = 1 Datei) für Personen, Orte, Zeit, Glossar oder Quellen anlegen und über Elternelemente (`parent:` / `parents:`) hierarchisch ordnen können — vollständig portabel ohne externe Pfadabhängigkeiten.
* **US-2 (Ad-hoc-Formular-Editor):** Als Autor möchte ich einen `.taxo`-Zettel komfortabel über ein automatisch aus `.profile.toml` generiertes Formular (Pflichtfelder oben, optionale Felder einklappbar, `parent:`-Auswahl) bearbeiten und jederzeit per Klick in den puren Rohtext umschalten können.
* **US-3 (Kapitel- & Abschnitts-Radar):** Als Autor und Historiker möchte ich auf jedem Zettel sofort sehen, in welchen Kapiteln und Überschriften-Abschnitten diese Person, dieser Ort oder dieser Begriff vorkommt — und per Klick direkt an die entsprechende Stelle im Manuskript springen.
* **US-4 (Gemeinsame Auftritte):** Als Autor möchte ich zwei oder mehr Zettel auswählen können (z. B. *Fürst Franz* und *Louise*), um auf einen Blick alle Kapitel und Abschnitte zu sehen, in denen sie gemeinsam auftreten.
* **US-5 (Sammlungs-Kopie & Einfügen bei Bedarf):** Als Kochbuch- oder Sachbuchautor möchte ich einzelne Zettel aus einer externen TaxoLang-Sammlung (z. B. Warenkunde) als echte Kopie in meinen Projekt-`taxo/`-Ordner übernehmen und jeden Zettel bei Bedarf per Klick als formatierten Djot-Block an der Cursor-Position ins Manuskript einfügen können.
* **US-6 (Zusammenspiel mit lokaler KI):** Als Nutzer von `text_core` möchte ich erkannte Personen, Orte und Ereignisse (T2/T3) als Entwurf in den `taxo/`-Notizkasten übernehmen und meine `.taxo`-Zettel automatisch im ProjektGedächtnis (T5) mitfinden.
* **US-7 (Sanfte Migration):** Als Autor eines bestehenden Projekts möchte ich meine Einträge aus `lexikon.yaml` und `zeitschiene.yaml` per 1-Klick verlustfrei als `.taxo`-Zettel übernehmen können, ohne dass Originaldateien beschädigt werden.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Projektordner, IDs & Portabilität (`taxo/`)

* **Einzelzettel-Prinzip:** Jeder Eintrag im Projekt liegt als eigene `.taxo`-Datei im Unterordner `taxo/` des Projekts (Unterordner innerhalb von `taxo/` werden rekursiv unterstützt). Beziehungen und Bäume entstehen über `parent:` / `parents:` sowie Inline-Verweise (`@`, `&`).
* **Kanonische Zettel-IDs (konform zu TaxoLang v0.2.0 `build_tree`):**
  * Die kanonische Zettel-ID entspricht dem normalisierten Dateistamm (Kleinbuchstaben, Trenner auf `_`, z. B. `fuerst_franz.taxo` → `fuerst_franz`), optional überschreibbar über ein explizites Frontmatter-Feld `id:`.
  * Abgleiche für `parent:`, `@ID` und Manuskript-Anker `{% @Fuerst_Franz %}` arbeiten **case-insensitiv** und normalisieren `_`, `-` und Leerzeichen einheitlich (inkl. optionaler Umlaut-Toleranz `ä/ae`, `ö/oe`, `ü/ue`, `ß/ss` beim Anker-Abgleich).
  * Beim Umbenennen eines Zetteltitels bleibt der Dateiname (und damit die kanonische ID) standardmäßig stabil; eine explizite Aktion *„Dateiname/ID umbenennen“* bietet optional das Aktualisieren von `parent:`-Verweisen innerhalb von `taxo/`.
* **Profil-Steuerung (`taxo/.profile.toml`):**
  * Liest das Standard-TaxoLang-v0.2.0-Schema (`[profile]`, `[taxonomy]` mit `hierarchy_field`, `multi_parent_field`, `kind_field`, `allowed_kinds`, `[frontmatter]` mit `required` & `optional`, `[sigils.names]` & `[sigils.traits]`) über die Python-Standardbibliothek (`tomllib`).
  * Beim ersten Anlegen von `taxo/` wird eine Standard-Vorlage (`taxo/.profile.toml` für Buch-/Sachbuch-Notizkästen: *Person, Ort, Zeit, Glossar, Quelle*) erzeugt; bestehende Profile (z. B. `warenkunde`, `biologie`) können jederzeit gewählt oder direkt im Ordner abgelegt werden.
* **TaxoLang-v0.2.0-Syntax für Synonyme (`~`):**
  * Einzelwort-Synonyme: `~Spitzname` bzw. `~Vater_Franz`.
  * Mehrwort-Synonyme (z. B. aus Migration): `~Vater Franz{syn}` (mit TaxoLang-Qualifizierer `{...}`), sodass `taxolang` sie eindeutig als einzelnen `alias`-Knoten parst.
* **Strikte Portabilität:** Externe Dateien werden niemals nur verlinkt. Die Aktion *„Aus Sammlung ins Projekt kopieren“* kopiert die gewählte `.taxo`-Datei inkl. zugehöriger Medien-Suffixe (z. B. `<stamm>.portrait.jpg`, `<stamm>.*.png`, `<stamm>.*.webp`) direkt in den lokalen `taxo/`-Ordner und vermerkt optional die Herkunft im Feld `quelle:`.
* **Projekt-Transport:** Der bestehende `.zip`-Projekttransport (`core/project.py: export_project_zip` / `import_project_zip`) nimmt den `taxo/`-Ordner inklusive `.profile.toml` und Medien-Suffixen vollständig mit auf (per automatisiertem Test abgesichert).

### 3.2 Profilgesteuerter Zettel-Editor (`ui/taxo_card_editor.py` / `TaxoCardEditor`)

* **Entkoppeltes, wiederverwendbares Widget:**
  * Lebt als eigenständiges PySide6-Modul in `ui/taxo_card_editor.py`.
  * **Harte Modulgrenze:** Keine Importe aus `core.project`, `ui.main_window`, `ui.editor` oder `plugins/`. Nur PySide6 + Python-Stdlib (`tomllib`, `re`, `pathlib`, `dataclasses`) + `PyYAML` (bereits Kern-Abhängigkeit). Optional injizierbare Callbacks/Daten (z. B. `known_cards`, `profile_schema`, `on_save`).
  * Damit direkt wiederverwendbar in *Kochmaschine* und dem geplanten eigenständigen *TaxoLang-Editor*.
* **Dynamisches Kopf-Formular:**
  * Liest `required`, `optional`, `kind_field`/`allowed_kinds` sowie `hierarchy_field`/`multi_parent_field` aus `.profile.toml`.
  * **Pflichtfelder** stehen immer sichtbar oben (inkl. Dropdown für `allowed_kinds`, falls definiert).
  * **Optionale Felder** liegen in einem einklappbaren Bereich (*„▸ Weitere Felder“*), wobei bereits im Zettel belegte optionale Felder wahlweise sichtbar oder per Zähler angezeigt werden.
  * **`parent:` / `parents:`** bietet eine Autocomplete-/Auswahlliste aller vorhandenen Zettel im `taxo/`-Ordner (ID + Anzeigetitel).
  * **`+ Feld`** erlaubt das Ergänzen freier YAML-Zusatzfelder.
  * **Verlustfreie Round-Trip-Garantie:** Unbekannte oder verschachtelte YAML-Felder (z. B. `ids:`, `nutrition_per_100g:`) bleiben beim Speichern aus dem Formular-Modus unverändert erhalten.
* **Fließtext & Sigil-Hilfe:**
  * Unter dem Formular liegt ein ruhiges Textfeld für `== Abschnitte ==`, `>`-Zitate, `~`-Synonyme und Notizen.
  * Leichte Inline-Vervollständigung bzw. Einfügehilfe für `@` (Zettel-IDs), `~` (Synonym), `#` (Merkmal/Tag aus Profil `[sigils.traits]`) und `&` (Beziehung).
* **Formular / Rohtext-Umschalter:**
  * Ein Klick wechselt verlustfrei zwischen Formular-Ansicht und reinem `.taxo`-Klartext.
  * Gespeichert wird stets valides, UTF-8-kodiertes, menschenlesbares Plaintext-`.taxo` (YAML-Frontmatter + Fließtext).
  * Beim Laden verhindert ein `_loading`-Flag Signal-Schleifen und ungewollte Sofort-Speicherungen.

### 3.3 Kapitel- & Abschnitts-Radar (Backlinks & Überschneidungen)

* **Abschnitts-Scanner:**
  * Zerlegt alle Manuskript-`.dj`-Dateien des Projekts anhand ihrer Überschriften (`#`, `##`, `###`, …) in logische Abschnitte (Dateiname, Abschnitts-Titel, Zeilennummer, Byte-/Zeichen-Offset).
  * Erkennt Fundstellen für jeden `.taxo`-Zettel anhand von:
    1. Zettel-Titel (`title:` bzw. Dateistamm-Anzeigename, Wortgrenzen-bewusst, case-insensitiv),
    2. Synonymen (`~` aus dem geparsten TaxoLang-AST bzw. Fallback-Parser),
    3. Expliziten unsichtbaren Djot-Ankern im Manuskript: `{% @ID %}` oder `{% @ID1 @ID2 ... %}` (beim Export durch Pandoc/Djot unsichtbar).
  * Arbeitet inkrementell über Datei-`mtime_ns`/Größe und debounced im Hintergrund, sodass das Tippen im Haupteditor nie stockt.
* **Sprungfunktion:**
  * Ein Klick auf eine Fundstelle öffnet die jeweilige `.dj`-Datei im Haupteditor und positioniert den Cursor exakt auf der Überschrift bzw. der ersten Trefferzeile im Abschnitt.
* **Überschneidungs-Filter („Gemeinsame Auftritte“):**
  * Wählt der Nutzer im Notizkasten zwei oder mehr Zettel aus (Strg+Klick / Shift+Klick), zeigt der Radar-Bereich gezielt die Schnittmenge aller Kapitel und Abschnitte an, in denen **sämtliche** ausgewählten Zettel gemeinsam vorkommen — inkl. direktem Sprung in den Abschnitt.

### 3.4 Einfügen ins Manuskript, Sichten & Anbindung an `text_core`

* **Bei Bedarf ins Manuskript einfügen:**
  * Über *„Ins Manuskript einfügen“* lässt sich der gewählte Zettel wahlweise als:
    * kompakter **Steckbrief** (`::: infobox` / Definitionsliste),
    * kurzer **Glossareintrag**, oder
    * **unsichtbarer Radar-Anker** (`{% @ID %}`)
    als sauberer Djot-Text an der aktuellen Cursor-Position einfügen.
* **Ghostwriter- & Sichten-Anbindung:**
  * Titel und `~`-Synonyme aus `taxo/` werden über `ctx.add_completer_words(...)` automatisch für den Ghostwriter/Completer bereitgestellt.
  * Im Notizkasten stehen drei leichtgewichtige Sichten auf `taxo/` bereit: **Baum** (`parent:`-Hierarchie via `core/taxolang_engine.build_tree`), **Kategorie/Typ** und **Chronologie** (sortiert nach `sort_key:` / `datum:` / `zeitraum:`).
  * Optionaler **Glossar-Export** (`glossar.dj` aus markierten oder typisierten `taxo/`-Zetteln) analog zu `ProjectLexicon`.
* **Optionale Anbindung an `text_core` (falls installiert):**
  * Lose Kopplung über `ctx.get_service("taxo_kasten")` bzw. `ctx.get_service("text_core")` — keine direkten Plugin-zu-Plugin-Importe.
  * **T2/T3:** Im `text_core`-Trefferdialog erscheint — sofern ein Projekt mit `taxo/` offen ist oder `taxo_kasten` aktiv ist — eine zusätzliche Aktion *„Als .taxo-Zettel anlegen“* (neben `lexikon.yaml` / `zeitschiene.yaml`).
  * **T5 (ProjektGedächtnis):** Optionale Checkbox/Einstellung in `text_core` (Standard: aktiv, wenn `taxo/` existiert), um `taxo/**/*.taxo` als Notiz-Dokumente (`is_note=True`) in den inkrementellen T5-Index aufzunehmen.

### 3.5 Verlustfreie 1-Klick-Migration (`lexikon.yaml` / `zeitschiene.yaml`)

* **Aktion *„Aus Lexikon & Zeitschiene übernehmen“*:**
  * Liest bestehende `lexikon.yaml` (via `core.lexicon.ProjectLexicon`) und `zeitschiene.yaml` (via `core.timeline.ProjectTimeline`) ein.
  * Wandelt Lexikon-Einträge um: `term` → `title:`, `category` → `type:`, `in_glossary` → `in_glossary:`, `aliases` → `~Alias{syn}` (bei Mehrwort) bzw. `~Alias`, `description` + `notes` → Zetteltext (`== Beschreibung ==` / `== Notizen ==`).
  * Wandelt Zeitschienen-Einträge um: `title` → `title:`, `type: Zeit`, `datum: <date_label>`, `sort_key: <sort_key>`, `spur: <track>`, `ort: <location>`, `quelle: <source_key>`, `kapitel: <chapter>`, `characters` → `@ID`-Verweise, `notes` → Zetteltext.
  * **Konfliktschutz & Verlustfreiheit:** Bereits existierende `.taxo`-Dateien gleichen Namens werden nicht still überschrieben (Auswahl: überspringen / nummerieren); `lexikon.yaml` und `zeitschiene.yaml` bleiben vollständig unberührt.

---

## 4. Akzeptanzkriterien

1. Ein Projekt **ohne** `taxo/`-Ordner verhält sich exakt wie bisher; das Plugin legt `taxo/` erst an, wenn der Nutzer aktiv einen Zettel erstellt, importiert oder migriert.
2. Beim Anlegen/Bearbeiten eines Zettels baut `TaxoCardEditor` das Formular dynamisch aus `.profile.toml` auf; Änderungen im Formular und im Rohtext-Modus bleiben beim Umschalten und Speichern konsistent, und unbekannte/verschachtelte YAML-Felder gehen nicht verloren.
3. Ein Zettel mit Titel *„Fürst Franz“* und Synonym `~Vater Franz{syn}` listet alle `.dj`-Kapitel und Überschriften-Abschnitte auf, in denen Titel, Synonym oder der Anker `{% @Fuerst_Franz %}` vorkommt; ein Klick springt an die exakte Stelle im Editor.
4. Bei Mehrfachauswahl von *„Fürst Franz“* und *„Louise“* zeigt der Überschneidungs-Filter ausschließlich die Abschnitte an, in denen beide gemeinsam erscheinen.
5. Das Kopieren eines Zettels aus einem externen Ordner (z. B. Warenkunde) legt eine eigenständige Kopie (inkl. zugehöriger Bild-Suffixe) im lokalen `taxo/`-Ordner an; nach dem Entfernen des Quellordners bleibt der Zettel vollständig funktionsfähig. Der `.zip`-Projekttransport nimmt `taxo/` vollständig mit.
6. Fehlt das optionale PyO3-Modul `taxolang` **und** das CLI-Binary `taxo.exe` (oder fehlt `text_core`), startet SchreibmaschinePY fehlerfrei; der Notizkasten bleibt im Pure-Python-Fallback (YAML + Klartext) nutzbar und meldet den Status der TaxoLang-Engine verständlich.
7. Die 1-Klick-Migration überführt ein bestehendes Projekt mit `lexikon.yaml` und `zeitschiene.yaml` verlustfrei in einzelne `.taxo`-Zettel (inkl. Aliasen `~` und Bib-Quellen), ohne die Originaldateien zu verändern; Titel und Synonyme aus `taxo/` stehen anschließend dem Ghostwriter zur Verfügung.

---

## 5. Edge Cases & Schutzregeln

* **Nutzung der bestehenden Engine:** Sämtliche TaxoLang-Aufrufe laufen über `core/taxolang_engine.py` (PyO3 → CLI-Fallback → leichter Pure-Python-YAML-Fallback für Grundbetrieb). Keine neuen Pflicht-Abhängigkeiten im Nuitka-Kern (Verfassung Artikel 3).
* **Keine zerstörerischen Formular-Saves:** Unbekannte, manuelle oder verschachtelte YAML-Felder (inkl. Feldreihenfolge wo möglich) bleiben beim Speichern aus dem Formular unangetastet.
* **Performance bei großen Büchern:** Der Kapitel-/Abschnitts-Scanner nutzt `mtime_ns`/Größe-Caching und Debouncing; aktive Datei-Änderungen im Editor triggern erst nach Tipppause (≥ 600 ms) eine Aktualisierung der aktuellen Datei.
* **Signal-Schleifen:** `_loading`-Flag im `TaxoCardEditor` und im Panel verhindert rekursive Save-/Reload-Ketten.
* **Sichere Dateinamen & Pfade:** Sonderzeichen, Umlaute und Pfad-Trenner im Titel werden sicher in Dateinamen überführt; Kopien aus externen Ordnern prüfen gegen Pfad-Traversal und doppelte Dateinamen.
* **Sauberes Live-Reload:** Alle registrierten Panel-Tabs, Shortcuts, Event-Handler, Timer und Services werden über `ctx.on_unload(...)` vollständig abgemeldet.

---

## 6. Nicht-Ziele (Out of Scope)

* **Kein erzwungener Wegfall von `lexikon.yaml` / `zeitschiene.yaml`:** Bestehende Projekte bleiben zu 100 % abwärtskompatibel.
* **Kein Live-Sync mit externen Sammlungen:** Kopierte Zettel sind bewusst unabhängige Projektkopien.
* **Keine eigenständige TaxoLang-Desktop-App in dieser Spec:** Diese Spec liefert das entkoppelte `TaxoCardEditor`-Widget als Fundament.
* **Kein automatischer Gesamt-Export von `taxo/` ins Buch:** Das Einfügen erfolgt gezielt durch den Autor (*„bei Bedarf einfügen“*) oder optional über den expliziten Glossar-Export.
