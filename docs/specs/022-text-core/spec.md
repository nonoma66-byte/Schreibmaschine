# Spec 022: Lokales Text-Analyse-Paket `text_core` („Buch-Turbo“)

* **Status:** Entwurf zur Abstimmung (4 Etappen, T0–T6)
* **Ziel-Release:** v5.5.0 / v5.6.0
* **Bezug:** GitHub-Issue *Lokales Text-Analyse-Paket (`text_core` / „Buch-Turbo“)*; knüpft an Spec 002 (`002-komma-lektorat`), Spec 020 (`020-offline-diktat-whisper`) und Spec 021 (`021-audio-core`) an
* **Ökosystem:** Wiederverwendbar in **SchreibmaschinePY** (`--mode=publication`) und **BriefmaschinePY** (`--mode=office`) über `ctx.get_service("text_core")`
* **Verfassungs-Bezug:** Artikel 1 (Plaintext-First, kein Text-Müll), Artikel 2 (100 % offline), Artikel 3 (schlanker Nuitka-Kern, ML/ONNX strikt als nachladbares Sidecar), Artikel 4 (`get_user_data_dir()` / Portable-Modus), Artikel 5 & 6 (Plugin-Hygiene, `on_unload`, längentreue Djot-Maskierung, keine stillen Stil-Eingriffe), Artikel 8 (MIT-/Apache-2.0-Lizenzdisziplin), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Autoren von Sachbüchern, Romanen, Chroniken und Behörden-/Geschäftskorrespondenz benötigen präzise, prüfbare Text-Signale — ohne Cloud-Zwang, ohne laufenden Ollama-Server und ohne generative KI, die heimlich Sätze umschreibt.

**`text_core`** stellt ein vollständig lokal auf der CPU laufendes, modular nachladbares Analyse-Paket als optionales Plugin (`plugins/text_core.py`) mit eigenem, entkoppeltem **Rust-ONNX-Sidecar** (`rust/text-core/`) bereit:

1. **Deterministische Signale statt Textgenerierung:** Alle Module liefern ausschließlich überprüfbare Positionen, Klassifikationen, Entitäten oder Ähnlichkeitswerte. Kein Modul formuliert still Sätze um.
2. **Modularer Baukasten nach Bedarf:** Jedes Analyse-Modul (T1–T6) kann im Einrichtungsdialog gezielt per Häkchen heruntergeladen, aktualisiert oder restlos wieder entfernt werden — inklusive Vorab-Speicherplatzprüfung und Belegungsanzeige (analog zum Offline-Diktat-Plugin).
3. **Null Ballast im Nuitka-Kern:** Ohne Installation des Sidecars und der Modelle entstehen keinerlei Abhängigkeiten, keine Download-Pflicht und keine Startzeit-Verlängerung. Leichte Analysen (wie T6 Spracherkennung und die lokale T5-Basis) funktionieren sogar ohne große ONNX-Gewichte.

---

## 2. Abgrenzung & Nicht-Ziele

* **Kein LLM-Server & keine Cloud-API:** Kein Ollama, kein OpenAI/Gemini-API-Zwang, keine Telemetrie.
* **Keine generative Texterzeugung:** Keine Umformulierungen, kein stilles Ersetzen ohne explizite Nutzer-Bestätigung (1-Klick-Übernahme oder Ignorieren).
* **Kein ONNX/NumPy im Nuitka-Kern:** `onnxruntime` (`ort`), `tokenizers` und ML-Gewichte werden niemals in `SchreibmaschinePY.exe` gebündelt (Artikel 3).
* **Kein Ersatz für bestehende Kern-Werkzeuge:** `text_core` ergänzt `spylls` (Rechtschreibung) und `plugins/komma_lektorat.py` (80/20-Regel-Lektorat), ohne deren eigenständige Offline-Funktion anzutasten.

---

## 3. User Stories

* **US-1 (Bewusste Einrichtung & Speicherhygiene — T0):** Als Nutzer möchte ich in einem übersichtlichen Einrichtungsdialog sehen, ob das `text_core`-Sidecar und welche Einzelmodule installiert sind, wie viel Speicherplatz frei und belegt ist, einzelne Modelle gezielt nachladen und nicht mehr benötigte Komponenten restlos per Klick entfernen.
* **US-2 (Fremdsprachige Zitate auszeichnen — T6):** Als Autor historischer oder wissenschaftlicher Texte möchte ich fremdsprachige Zitate (Englisch, Französisch, Latein, Italienisch, Spanisch) im Manuskript finden und per 1-Klick sauber in Djot mit `[Zitat]{lang=la}` bzw. `{lang=en}` klammern lassen.
* **US-3 (Stummer Komma-Lektor & Diktat-Glättung — T1):** Als Autor möchte ich fehlende Kommas und Satzzeichen-Ausreißer dezent im Editor markiert bekommen (mit 1-Klick-Übernahme oder Ignorieren) und beim Offline-Diktat lange Whisper-Rohtranskripte optional automatisch zeichensetzungsglätten lassen — garantiert ohne Wortänderungen.
* **US-4 (Verwechslungs-Radar — T4):** Als Autor möchte ich klassische deutsche Stolperpaare (*das/dass*, *seid/seit*, *wieder/wider*, *viel/fiel*, *den/denn* u. a.), die eine reine Wortlisten-Rechtschreibprüfung (`spylls`) übersieht, kontextbasiert prüfen und per Klick korrigieren können.
* **US-5 (Begriffs-, Orts- & Namen-Radar — T2):** Als Sachbuch- oder Romanautor möchte ich ein Kapitel nach Personen, Orten, Institutionen, Fachtermini oder frei konfigurierbaren Etiketten durchsuchen, gegen bestehende Einträge abgleichen und neue Treffer direkt in `lexikon.yaml`, `woerterbuch.txt` oder als Stichwort-Vorschlag übernehmen.
* **US-6 (Zeit- & Epochen-Finder — T3):** Als Autor möchte ich neben Jahreszahlen auch textliche und relative Zeitangaben (*„Mitte des 18. Jahrhunderts“*, *„im Frühjahr des folgenden Jahres“*) aufspüren und direkt als Entwurf in `zeitschiene.yaml` anlegen.
* **US-7 (ProjektGedächtnis & Doppelungs-Radar — T5):** Als Buchautor möchte ich beim Schreiben thematisch passende Absätze aus meinen Projekt-Notizen (inkl. verknüpftem `@key` aus `literatur.bib`) eingeblendet bekommen und vor versehentlich doppelt erzählten Anekdoten oder fast wortgleichen Passagen über Kapitelgrenzen hinweg gewarnt werden.
* **US-8 (BriefmaschinePY-Synergie — Block G):** Im Büro-/Post-Modus (`BriefmaschinePY`) kann ein eingehendes Dokument bzw. eine `.eml`-Mail über den `text_core`-Service nach Aktenzeichen, Fristen und Ansprechpartnern durchsucht werden.

---

## 4. Funktionale Anforderungen (Was?)

### 4.1 T0 — Grundgerüst, Sidecar- & Modell-Manager (`plugins/text_core.py` + `rust/text-core/`)
* **Speicherort (Artikel 4):** `ctx.data_dir` (`%APPDATA%\SchreibmaschinePY\plugin_data\text_core\` bzw. Portable-Ordner) mit klarer Trennung:
  * `bin/` — portables Rust-Sidecar (`text-core-sidecar.exe` inkl. ggf. `onnxruntime.dll`)
  * `models/<modell_id>/` — einzeln ladbare, atomar entpackte und einzeln löschbare Modellordner
  * `cache/` — projektbezogene Hash-Caches (z. B. T5-Absatzindex)
* **Download-, Platz- & Bereinigungs-Disziplin (analog `diktat_transkription.py`):**
  * Vor jedem Download/Entpacken: Prüfung auf ausreichenden freien Speicherplatz (`required * 2.2 + 50 MB` Puffer bei Archiven bzw. `required + 100 MB` bei Einzeldateien) mit verständlicher Fehlermeldung bei Platzmangel.
  * Fragmentfreies Update: Temporäre `.part`/`.tmp`-Dateien werden erst nach Abschluss atomar verschoben; beim Entfernen werden Modellordner bzw. `bin/` vollständig bereinigt.
  * Übersicht im Einrichtungsdialog: Status-Ampel für Sidecar + jedes Modul, Speicherbalken (`Belegt / Frei auf Laufwerk`), `📂 Ordner öffnen`, `⬇ Laden`, `🗑 Entfernen` pro Modul und für das Sidecar.
* **Service-Schnittstelle (`ctx.register_service("text_core", service)`):**
  * Einheitliche Python-Methoden mit Graceful Fallback (`None` / leere Ergebnisliste / klare Statusmeldung, wenn Modul nicht geladen):
    * `is_available(module_id: str | None = None) -> bool`
    * `detect_languages(text: str, ...) -> list[LanguageSpan]` (T6)
    * `check_punctuation(text: str, ...) -> list[TextSuggestion]` & `punctuate_transcript(text: str) -> str` (T1)
    * `check_confusables(text: str, ...) -> list[TextSuggestion]` (T4)
    * `extract_entities(text: str, labels: list[str], ...) -> list[EntityHit]` (T2)
    * `extract_time_expressions(text: str, ...) -> list[TimeHit]` (T3)
    * `find_related_notes(query_text: str, project_root: Path, ...) -> list[NoteEchoHit]` & `find_duplicates(project_root: Path, ...) -> list[DuplicateHit]` (T5)
* **Editor-Integration & Djot-Schutz (Artikel 6):**
  * Alle Hintergrund-Scans laufen nicht-blockierend über `ctx.run_background(...)`.
  * Vor jeder Analyse werden geschützte Djot-Bereiche (YAML-Frontmatter, Codeblöcke, Inline-Code, `{...}`-Attribute, `{% ... %}`-Notizen, Linkziele, URLs, Tabellen-/Container-Syntax) **längentreu maskiert**, sodass Character-Offsets exakt zum Editor passen und Djot-Syntax niemals beschädigt wird.
  * Dezente Markierungen über `ctx.set_highlights(...)`, 1-Klick-Übernahme/Ignorieren im Analyse-Dialog/Panel sowie optional im Editor-Kontextmenü (`ctx.add_context_menu_hook(...)`).
  * Sauberes Aufräumen bei `ctx.on_unload(...)`: laufendes Sidecar sauber beenden, Dialoge schließen, Highlights löschen.

### 4.2 T6 — Automatische `{lang=...}`-Erkennung (Etappe 1, 0–2 MB)
* Erkennt fremdsprachige Zitate/Sätze/Absätze in einem deutschsprachigen Grundtext (Start-Sprachen: `de`, `en`, `fr`, `la`, `it`, `es`).
* Berücksichtigt Mindestlänge (z. B. ab 3 Wörtern / 20 Zeichen), ignoriert bereits mit `{lang=...}` ausgezeichnete Spannen sowie Einzel-Eigennamen/Lehnwörter.
* Bietet pro Treffer: **Springen**, **Klammern** (`[Text]{lang=en}`), **Ignorieren**.
* Funktioniert sofort ohne großes ONNX-Modell (leichtgewichtiges Trigramm-/Profil-Verfahren in Rust-Sidecar + Python-Fallback).

### 4.3 T1 — Stummer Komma-Lektor & Diktat-Glättung (Etappe 2)
* Nutzt ein quantisiertes INT8-ONNX-Zeichensetzungsmodell (MIT-Lizenz, wählbar/dokumentiert mit realer Plattengröße) im Rust-Sidecar.
* **Strikter Diff-Filter (Artikel 6):** Aus der Modell-Ausgabe werden **ausschließlich** Satzzeichen-Vorschläge (Komma einfügen/entfernen, offensichtliche Satzzeichen-Ausreißer) extrahiert — niemals Wort-Änderungen oder Umformulierungen.
* **Synergie Diktat-Plugin:** `plugins/diktat_transkription.py` fragt optional `ctx.get_service("text_core")` ab; ist T1 installiert und im Diktat aktiviert, wird `punctuation_fn` in `postprocess_transcript_text()` vor dem Setzen von `{=UNKLAR: …=}`-Markern eingeklinkt.

### 4.4 T4 — Verwechslungs-Radar / Kontext-Rechtschreibung (Etappe 2, ~70 MB)
* Nutzt `distilbert-base-german-cased` (INT8 ONNX, Apache-2.0, ~68–70 MB) im Fill-Mask-Modus.
* Prüft gezielt vorkonfigurierte deutsche Stolperpaare im Satzkontext:
  * *das / dass*, *seid / seit*, *wieder / wider*, *viel / fiel*, *den / denn*, *wen / wenn*, *in / ihn*, *im / ihm*, *tod / tot*, *waise / weise / weiße*, *lehre / leere* (erweiterbar per Konfiguration).
* Schlägt eine Korrektur erst ab einem klaren Konfidenz-Vorsprung (konfigurierbarer Schwellenwert, z. B. Verhältnis/Margin) vor, um Fehlalarme gering zu halten.

### 4.5 T2 — Begriffs-, Orts- & Namen-Radar (Etappe 3, ~350 MB)
* Nutzt `gliner_multi-v2.1` (INT8 ONNX, Apache-2.0) für deutsches Zero-Shot-NER mit frei konfigurierbaren Etiketten:
  * Standard-Profil *Buch/Sachbuch*: `Person`, `Ort`, `Fachterminus`, `Institution`, `Historisches Ereignis`.
  * Standard-Profil *BriefmaschinePY / Büro*: `Aktenzeichen`, `Frist`, `Ansprechpartner`, `Organisation`, `Ort`.
* Gleicht Treffer automatisch gegen vorhandene Einträge in `lexikon.yaml` und `woerterbuch.txt` ab (bereits bekannte Begriffe werden markiert/ausblendbar).
* 1-Klick-Übernahme neuer Treffer in `lexikon.yaml` (`ProjectLexicon.upsert`), Benutzer-Wörterbuch (`woerterbuch.txt`) oder als Djot-Stichwort/Index-Vorschlag.

### 4.6 T3 — Zeit- & Epochen-Finder (Etappe 3, 0 MB extra)
* Kombiniert T2-Zeitentitäten (`Zeitraum`, `Datum`, `Epoche`) mit einem deterministischen deutschen Zeitausdrucks-Matcher (auch ohne T2-Download für klare Muster lauffähig!) für:
  * Exakte Daten & Jahreszahlen (*14. Juli 1789*, *1848/49*)
  * Epochen & Dekaden (*Mitte des 18. Jahrhunderts*, *Ende der 1920er Jahre*, *im Spätmittelalter*)
  * Relative Angaben (*im Frühjahr des folgenden Jahres*, *drei Wochen später*, *am Vorabend der Schlacht*)
* Vorschlagliste mit 1-Klick-Übernahme als neuer Entwurf in `zeitschiene.yaml` (`ProjectTimeline.upsert`).

### 4.7 T5 — ProjektGedächtnis & Doppelungs-Radar (Etappe 4)
* **Lokaler Hash-Index-Cache:** Zerlegt Projekt-`.dj`-Dateien und Projekt-Notizen (inkl. `{% ... %}`-Notizen oder Notiz-Ordner) in Absätze, extrahiert vorhandene `@key`-Zitate aus `literatur.bib` und berechnet Vektoren nur für geänderte Dateien neu (Cache unter `plugin_data/text_core/cache/`).
* **Zwei Ausbaustufen:**
  1. *Sofort-Basis (0 MB extra):* Lokale TF-IDF-/Wort-+Zeichen-n-Gramm-Ähnlichkeit (funktioniert sofort ohne Modell-Download, sehr stark bei Fast-Doppelungen und Fachbegriffen).
  2. *Semantik-Upgrade (optional nachladbar):* Multilinguale statische/ONNX-Embeddings (z. B. `Model2Vec` oder quantisiertes `MiniLM` INT8) für thematisch verwandte Passagen ohne identische Stichwörter.
* **Notiz-Echo:** Zeigt zum aktuellen Absatz beim Schreiben passende Notizen/Exzerpte samt verknüpftem `@key` (mit 1-Klick-Einfügen des Zitatschwerts `[@key]`).
* **Doppelungs-Radar:** Vergleicht alle Kapitel-Absätze im Projekt und meldet ungewollte Wiederholungen (Anekdoten, fast wortgleiche Argumente) mit Sprung-Links zu beiden Fundstellen.

---

## 5. Edge Cases & Fehlerbehandlung

* **Offline / kein Internet beim Download:** Klare Statusmeldung, kein Absturz, bereits geladene Module bleiben uneingeschränkt nutzbar.
* **Zu wenig Speicherplatz:** Download wird *vor* Start abgebrochen mit Angabe von benötigtem und freiem Platz.
* **Fehlendes oder abgestürztes Sidecar:** Automatischer Neustartversuch (max. 1×) mit sauberem Fallback auf reine Python-Funktionen (T6, T3-Regeln, T5-Basis) und klarem Hinweis im Dialog — der Editor bleibt zu 100 % bedienbar.
* **Große Manuskripte (> 100.000 Zeichen):** Absatzweises Chunking mit Fortschrittsanzeige und Abbrechen-Button; Sidecar-Prozess bleibt warm und wird nicht pro Absatz neu gestartet.
* **Textänderung während Hintergrund-Scan:** Treffer-Offsets werden über Dokument-Hash/Version geprüft; veraltete Ergebnisse verweigern stilles Ersetzen und fordern zum erneuten Scan auf.
* **Büro-Modus (`--mode=office`, gesperrtes `is_admin=False`):** Modell-Downloads/Löschen sind nur für Admins oder nach Freigabe aktiv; reine Analyse-Funktionen (z. B. T2 für eingehende E-Mails) funktionieren mit vorinstallierten Modellen normal.

---

## 6. Akzeptanzkriterien

1. `SchreibmaschinePY` startet ohne installiertes Sidecar und ohne Modelle mit 0 Fehlern und ohne zusätzliche Nuitka-Kern-Abhängigkeiten.
2. Alle Etappen (1–4) sind über automatisierte `pytest`-Tests (inkl. Mock-Sidecar und echten Unit-Tests für Maskierung, Diff-Filter, Speicherplatz-Checks, Download-/Lösch-Logik und Service-API) abgesichert.
3. Keine Analyse-Aktion verändert jemals YAML-Frontmatter, Codeblöcke, `{...}`-Attribute oder `{% ... %}`-Notizen.
4. `ctx.on_unload(...)` beendet das Sidecar rückstandslos (keine Zombie-Prozesse unter Windows), schließt alle Fenster und räumt alle Editor-Markierungen ab.
5. Alle verwendeten Rust-Crates und ONNX-Modelle sind lizenzseitig dokumentiert (MIT / Apache-2.0 / BSD-3-Clause).
