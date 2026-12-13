# Spec 006: Ausbau Fach-Import für TaxoLang v0.2.0

**Status:** Umgesetzt & getestet  
**Bezug:** Fortführung von Spec 005 (Phase 4 — Einheitliche JSON-Import-Pipeline), Geschwisterprojekt `../TaxoLang` (v0.2.0)

---

## 1. Ziel & Motivation

Der bestehende Fach-Import (`core/import_pipeline.py` & `ui/fach_import_dialog.py`) basiert auf **TaxoLang v0.1.0** und unterstützt bislang nur einzelne `.taxo`-Dateien über ein externes CLI-Binary. Mit **TaxoLang v0.2.0** wurde der Funktionsumfang des Formats und Parsers deutlich erweitert:

* Rekursiver **Sammlungs-Export** für ganze Ordner (`taxo parse <ordner>`),
* Neue Nebenformate für **Listen** (`.taxo.list`) und **Inventare/Bestände** (`.taxo.inv`),
* Redundanzfreier **Stammbaum- und Beziehungsgraph** (`taxo tree` inkl. Mehrfach-Eltern `parents:`),
* Eingebettete **Standardprofile** (`biologie`, `warenkunde`, `screen`, `kosmos`) und Sammlungs-Prüfung (`taxo check`),
* Native **Python-Bindings** (`taxolang` via PyO3/maturin, `abi3`) ohne Subprozess-Overhead.

Zusätzlich wurden beim Abgleich mit dem aktuellen TaxoLang-Schema vier konkrete Lücken in der bestehenden Aufbereitung identifiziert (verschluckte Beziehungstypen, fehlende Attributeinheiten, ungenutzte `media`-Liste und nicht erkannte `"documents"`-Sammlungs-JSONs im Warenkunde-Abgleich).

**Ziel dieser Spec** ist es, den Fach-Import in SchreibmaschinePY sauber auf **TaxoLang v0.2.0** zu heben — unter strikter Wahrung aller Verfassungsprinzipien: **100 % Offline**, **sauberes natives Djot**, **schlanker Kern mit Graceful Fallback** und **klare Trennung** (SchreibmaschinePY importiert TaxoLang-Daten nach Djot und bleibt kein nativer `.taxo`-Editor).

---

## 2. Nicht-Ziele (bewusste Abgrenzung)

* **Kein nativer `.taxo`-Editor** in SchreibmaschinePY (keine Bearbeitung, kein `taxo new`, kein `taxo add-image`).
* **Kein automatisches Kopieren fremder Bilddateien** ins Schreibprojekt beim Import (keine stillen Dateisystem-Seiteneffekte; Bildverweise und Lizenznachweise werden ausschließlich als sauberer Djot-Text aufbereitet).
* **Keine Breaking Changes** an der Plugin-API v2.1, an bestehenden Benutzer-Vorlagen in `%APPDATA%\SchreibmaschinePY\import_templates\` oder am bestehenden Cooklang-Workflow.
* **Keine neuen Standard-Templates für `screen` oder `kosmos`** in dieser Ausbaustufe (deren Profil-Erkennung funktioniert jedoch automatisch über die Profilkaskade; eigene Benutzer-Vorlagen bleiben jederzeit möglich).

---

## 3. User Stories & Fachliche Anforderungen

### US-1 — Verlustfreie Aufbereitung bestehender `.taxo`-Dateien
> *Als Autorin eines Natur- oder Sachbuchs möchte ich, dass alle strukturierten Angaben aus meinen `.taxo`-Dateien (inkl. Einheiten, Beziehungstypen, Bestimmungshinweisen und Bildmetadaten) vollständig und typografisch sauber im erzeugten Djot landen.*

**Anforderungen:**
1. **Beziehungen (`&Typ{Ziel}`):** Der Beziehungstyp (`relation_type`, z. B. `Mykorrhiza`, `Verwechslung`, `Harmoniert`) wird vollständig erhalten und im Fließtext sowie in der strukturierten `relations`-Liste für Vorlagen bereitgestellt.
2. **Attribute mit Einheiten (`#Key{wert%einheit}`):** Einheiten (z. B. `20-40 m`, `60-80 %`) gehen nicht mehr verloren, sondern stehen sowohl formatiert im Fließtext als auch als eigenes Feld `unit` in `attributes` bereit.
3. **Notizen (`> Text`):** Notiz-Blöcke werden von normalen Absätzen unterschieden, sodass Vorlagen sie gezielt als Djot-Blockzitat (`> …`) oder Hinweis ausgeben können (bestehende Vorlagen, die nur `sec.paragraphs` nutzen, bleiben vollständig kompatibel).
4. **Aufgelöste Medien (`media`):** Vom Parser aufgelöste Bilder samt geerbter Bildmetadaten (`author`, `license`, `date`, `source`, `caption`, relativer/lokaler Pfad) werden im Vorlagen-Kontext unter `media` verfügbar gemacht.

---

### US-2 — Native Python-Anbindung mit automatischem CLI-Fallback
> *Als Nutzer möchte ich beim Wechseln von Vorlagen oder beim Import größerer Sammlungen eine verzögerungsfreie Vorschau erhalten — gleichzeitig soll der Fach-Import auch ohne installiertes Python-Wheel über das mitgelieferte CLI-Binary zuverlässig funktionieren.*

**Anforderungen:**
1. Die Import-Pipeline nutzt bevorzugt das native Python-Modul `taxolang` (v0.2.0), sofern es in der Laufzeitumgebung verfügbar ist.
2. Fehlt das Modul (Graceful Fallback, analog zu `djot_core`), fällt die Pipeline automatisch und transparent auf das CLI-Binary (`taxolang.exe` / `taxo.exe`, v0.2.0) zurück.
3. Im Fach-Import-Dialog zeigt die Statuszeile klar an, welches Backend aktiv ist (z. B. *„Natives Modul: taxolang 0.2.0“* oder *„CLI-Binary: … (taxo 0.2.0)“*).
4. Das gebündelte `assets/bin/taxolang.exe` wird auf **v0.2.0** aktualisiert.

---

### US-3 — Import ganzer Sammlungsordner (Kompendium / Glossar)
> *Als Buchautor möchte ich einen kompletten TaxoLang-Ordner (z. B. eine regionale Flora oder eine Gewürz-Sammlung) in einem Durchgang als gegliedertes Djot-Kapitel importieren können — wahlweise alphabetisch oder entlang der Taxonomie sortiert.*

**Anforderungen:**
1. Im Fach-Import-Dialog kann für TaxoLang neben einer **Einzeldatei** auch ein **Sammlungsordner** als Quelle gewählt werden.
2. Beim Ordner-Import stehen folgende Optionen bereit:
   * **Sortierung:** *Alphabetisch (nach Titel)* oder *Hierarchisch (nach `parent:`/`parents:`-Stammbaum)*. Bei Mehrfach-Eltern (`parents:`) wird jeder Eintrag genau einmal vollständig ausgegeben (keine Text-Duplikate).
   * **Optionale Übersicht:** Auf Wunsch wird der Sammlung eine kompakte Stammbaum-Übersicht vorangestellt (verschachtelte Djot-Liste; optional als Strukturvorschau).
3. Eine neue Standardvorlage `sammlung.dj.j2` rendert den gesamten Ordner sauber als zusammenhängendes Djot-Dokument mit konsistenter Überschriften-Hierarchie.
4. **Optionale Qualitätsprüfung (`check`):** Beim Ordner-Import prüft der Dialog auf Wunsch (oder unaufdringlich als Hinweiszeile) die Sammlung auf Warnungen/Fehler (z. B. tote `@`/`&`-Verweise, fehlende Bild-Metadaten, Zirkelbezüge, doppelte Inventar-IDs). Warnungen blockieren den Import **nicht**, sondern werden klar und aufklappbar angezeigt.

---

### US-4 — Import der Nebenformate `.taxo.list` und `.taxo.inv`
> *Als Botanikerin, Archivarin oder Sammler möchte ich Exkursionslisten (`.taxo.list`) und Bestands-/Inventarlisten (`.taxo.inv`) direkt in mein Manuskript übernehmen, inklusive Checkbox-Status, Inventar-IDs, Stückzahlen und eingerückten Posten-Notizen.*

**Anforderungen:**
1. Der Dateiauswahl-Dialog für TaxoLang akzeptiert `.taxo`, `.taxo.list` und `.taxo.inv`.
2. Die Pipeline erkennt Nebenformate automatisch an der Struktur (`kind: "list"` bzw. `"inventory"`) und bereitet Abschnitte (`items` mit `checked`, `id`, `quantity`, formatiertem Text, Sigils, eingerückten `notes` sowie freien Abschnitts-`notes`) sauber für Jinja2 auf.
3. Zwei neue Standardvorlagen werden mitgeliefert:
   * `liste.dj.j2`: Rendert `.taxo.list` als saubere Djot-Gliederung mit Aufzählungen/Aufgaben-Checkboxen (`- [x]` / `- [ ]`), optionalen Mengenangaben (`3×`) und eingerückten Notizen.
   * `inventar.dj.j2`: Rendert `.taxo.inv` als übersichtliche Djot-Tabelle (ID, Menge, Eintrag, Status/Hinweise) pro Abschnitt.
4. Beim Auswählen einer Datei oder eines Ordners schlägt der Dialog automatisch eine passende Vorlage vor (`.taxo.list` → `liste.dj.j2`, `.taxo.inv` → `inventar.dj.j2`, Ordner → `sammlung.dj.j2`, Einzeldatei je nach Profil/Inhalt), ohne eine manuelle Umwahl durch den Nutzer zu überschreiben.

---

### US-5 — Cooklang-Warenkunde-Abgleich direkt gegen TaxoLang-Ordner & Sammlungs-JSON
> *Als Kochbuchautor möchte ich beim Import eines `.cook`-Rezepts einfach meinen TaxoLang-Warenkunde-Ordner angeben können, ohne zuvor manuell auf der Kommandozeile ein JSON exportieren zu müssen.*

**Anforderungen:**
1. `WarenkundeIndex` erkennt künftig auch das offizielle TaxoLang-Sammlungs-JSON (`{"profile": …, "documents": […]}`) neben den bisherigen Strukturen (`entries`, `items`, JSON-Liste, Einzeldatei).
2. Im Cooklang-Bereich des Fach-Import-Dialogs kann für den Warenkunde-Abgleich wahlweise eine **JSON-Datei** *oder* direkt ein **TaxoLang-Ordner** ausgewählt werden.
3. Bei Angabe eines Ordners lädt die Pipeline alle enthaltenen `.taxo`-Stammdaten (via `taxolang`-Modul oder CLI-Fallback) direkt in den `WarenkundeIndex` — das bestehende normalisierte Synonym-/Alias-Matching bleibt unverändert nutzbar.

---

### US-6 — Vereinfachte Profilwahl im Dialog
> *Als Nutzer möchte ich für Standard-Fachgebiete nicht jedes Mal nach einer `.profile.toml`-Datei auf meiner Festplatte suchen müssen.*

**Anforderungen:**
1. Statt nur eines leeren Dateipfad-Felds bietet der TaxoLang-Bereich eine übersichtliche Profil-Auswahl:
   * **Automatisch (Profil-Kaskade)** *(Standard — nutzt `.profile.toml` im Ordner/Elternordner oder eingebettetes Standardprofil)*,
   * Eingebettete Standardprofile aus TaxoLang (`biologie`, `warenkunde`, `screen`, `kosmos`),
   * **Eigene `.profile.toml`-Datei…** (Dateiauswahl wie bisher).

---

## 4. Akzeptanzkriterien

1. **Verlustfreies Einzel-Rendering:** Ein Import von `Quercus_robur.taxo` rendert `#Wuchshöhe{20-40%m}` inklusive Einheit (`m`), `&Mykorrhiza{Boletus edulis}` inklusive Beziehungstyp (`Mykorrhiza`) und `> Bestimmungshinweis: …` als strukturierten Hinweis/Zitat; vorhandene `media`-Einträge sind im Kontext zugänglich.
2. **Backend-Transparenz & Fallback:** Alle TaxoLang-Import-Funktionen (Einzeldatei, Ordner, Liste, Inventar, Baum, Check) liefern sowohl über das Python-Modul `taxolang` als auch im CLI-Fallback (`taxolang.exe` v0.2.0) identische Ergebnisse.
3. **Sammlungs-Import:** Ein Ordner mit mehreren `.taxo`-Dateien (inkl. Mehrfach-Eltern wie `Garam_Masala.taxo`) wird ohne Duplikate nach Wahl alphabetisch oder hierarchisch nach Djot gerendert; optionales `check` meldet Probleme nicht-blockierend.
4. **Listen & Inventare:** Sowohl `.taxo.list` als auch `.taxo.inv` lassen sich im Dialog auswählen, in der Vorschau rendern und sauber in den Editor einfügen (Checkboxen, IDs, Mengen, Notizen, Inline-Sigils bleiben erhalten).
5. **Warenkunde-Brücke:** Ein Cooklang-Rezept lässt sich sowohl gegen eine exportierte TaxoLang-Sammlungs-JSON (`"documents"`) als auch direkt gegen einen TaxoLang-Ordner abgleichen und erzeugt die gewohnten Fußnoten + `::: warenkunde`-Box.
6. **Rückwärtskompatibilität:** Bestehende Templates (`botanik.dj.j2`, `warenkunde.dj.j2`, `kochbuch.dj.j2`), Benutzer-Overrides in AppData und alle bisherigen Tests in `tests/test_import_pipeline.py` bleiben 100 % grün.

---

## 5. Edge Cases & Fehlerbehandlung

* **Altes CLI-Binary (`taxo 0.1.0`) beim Nutzer im `%APPDATA%\SchreibmaschinePY\bin\`:** Wenn ein Nutzer dort eine alte Version liegen hat und ein v0.2.0-Feature (Ordner, `.taxo.list`, `tree`, `check`) auslöst, erscheint eine verständliche Fehlermeldung mit Hinweis auf TaxoLang ≥ v0.2.0 (kein unverständlicher JSON-Trace).
* **Leerer Ordner / keine `.taxo`-Dateien:** Klare Meldung im Dialog statt leerer Vorschau oder Absturz.
* **Zirkelbezüge in `parent:`/`parents:`:** Werden bei hierarchischer Sortierung sicher abgefangen (kein Endloslauf; betroffene Einträge werden sauber angehängt und im Check-Hinweis gemeldet).
* **Gemischter Ordner (`.taxo` + `.taxo.list` + `.taxo.inv`):** Der Ordner-Import verarbeitet wie von TaxoLang vorgegeben ausschließlich Stammdateien (`.taxo`); Listen und Inventare werden gezielt als Einzeldatei importiert und im Check mitgeprüft.
* **Djot-Sonderzeichen in Datenwerten:** Alle Rohdaten (z. B. Rote-Liste-Status `*`, eckige Klammern in Inventar-IDs, Unterstriche in Dateinamen) bleiben per `| djot`-Filter sauber escaped.
* **Fehlende/kaputte `.profile.toml`:** Verständliche Fehlermeldung ohne Absturz des Dialogs.

---

## 6. Getroffene Design-Entscheidungen

1. **Verpackung von `taxolang` (PyO3) im Nuitka-Release-Build → Option A:**
   * `taxolang` wird wie `djot_core` per PyO3/maturin eingebunden (`[project.optional-dependencies]` + `[tool.uv.sources]` auf `../TaxoLang/bindings/python`, mit vollständigem Graceful Fallback auf `assets/bin/taxolang.exe` v0.2.0) und im Nuitka-Build (`build.ps1`) per `--include-package=taxolang` gebündelt, sobald es in der Build-Umgebung installiert ist.
   * Verfassung Artikel 3 wird um `taxolang` (lokales MIT-Parser-Modul mit Graceful Fallback) ergänzt.
2. **Stammbaum-Übersicht beim Sammlungs-Import → Djot-Liste + optionaler Mermaid-Block:**
   * Im Dialog wählbar: *Keine Übersicht* / *Djot-Gliederungsliste* (Standard bei aktivierter Übersicht — 100 % kompatibel mit Typst/PDF, DOCX, ePub & HTML) / *Mermaid-Diagramm* (```` ```mermaid ```` aus `render_tree_mermaid` / `taxo tree --format mermaid`).
3. **Medien-Ausgabe in `botanik.dj.j2` & `warenkunde.dj.j2` → Kompakter Bildnachweis bei vorhandenen Bildern:**
   * Aufgelöste Bilder (`media`) stehen im Template-Kontext bereit; `botanik.dj.j2` und `warenkunde.dj.j2` rendern einen kompakten Abbildungs-/Bildnachweis-Abschnitt **nur dann**, wenn tatsächlich Bilder aufgelöst wurden (kein Leer-Abschnitt ohne Bilder).
