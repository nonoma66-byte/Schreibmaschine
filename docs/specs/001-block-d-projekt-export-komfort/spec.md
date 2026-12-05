# Spec 001: Block D (D1–D3) — Projektdatei `.djpr`, Export-Defaults & Typst-Rückkanal

* **Status:** Freigegeben zur Planung
* **GitHub-Issue:** #8 (`Block D (D1–D3): Projektdatei .djpr, Export-Defaults & Typst-Rückkanal`)
* **Ziel-Release:** v4.5.0
* **Basis-Stand:** v4.4.0.0 *(getrennte „Zuletzt geöffnet“-Listen für Projekte und Dateien sind bereits umgesetzt)*
* **Voraussetzung für:** Issue #4 (Block G — Büro- & Post-Modus / `BriefmaschinePY`)

---

## 1. Ziel & Motivation (Warum?)

Aktuell müssen Buchprojekte über ihren Ordner geöffnet werden, Export-Einstellungen (Papierformat, Fuß-/Endnoten, Zitierstil, Theme) werden nicht konsequent zwischen Projekt- und Einzeldatei-Ebene getrennt, und Typst-Vorlagen können ihre eigenen Stellschrauben noch nicht an den Export-Dialog melden. Zudem gehen wiederkehrende Regex-Ausdrücke nach dem Schließen der Suche verloren.

Dieses Feature macht Projektwechsel, Weitergabe und wiederholte Exporte deutlich flüssiger — und legt mit dem **Typst-Rückkanal** das zwingende Fundament dafür, dass künftige Buch-, Artikel- und Behördenvorlagen ihre Felder selbst deklarieren können.

---

## 2. User Stories

* **US-1 (`.djpr`-Projektdatei):** Als Autor möchte ich ein Buchprojekt direkt über eine `.djpr`-Datei (auch per Doppelklick im Windows-Explorer) öffnen können, während ältere Projekte mit reiner `projekt.yaml` weiterhin problemlos laufen.
* **US-2 (`.zip`-Projekttransport):** Als Autor möchte ich ein komplettes Buchprojekt (Manuskripte, Bilder, Literatur, Lexikon, Zeitschiene, Einstellungen — ohne `.snapshots/` und Cache) als portables `.zip`-Archiv weitergeben und auf einem anderen Rechner per Assistent sicher wieder entpacken können.
* **US-3 (Zweistufige Vorgaben inkl. B5):** Als Autor möchte ich pro Buchprojekt feste Export- und Theme-Defaults in `projekt.yaml` hinterlegen, während einzelne `.dj`-Dateien meine globalen Defaults aus `settings.json` nutzen — bei voller Freiheit, im Export-Dialog spontan abzuweichen.
* **US-4 (Typst-Rückkanal):** Als Nutzer oder Vorlagen-Autor möchte ich in einer `.typ`-Vorlage eigene `sys.inputs`-Parameter deklarieren, sodass der Export-Dialog automatisch die passenden Eingabefelder einblendet und nach Möglichkeit aus den Dokument-/Projekt-Metadaten vorbelegt.
* **US-5 (Regex-Verlauf & Favoriten):** Als Autor und Lektor möchte ich wiederkehrende Such-/Ersetzungsmuster (inkl. `$1`/`$2`-Gruppen) dauerhaft unter eigenem Namen speichern und sowohl im Suchdialog als auch in Lektorats-Plugins wiederverwenden können.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 D1 — `.djpr`-Projektmanifest & `.zip`-Transport
* **`.djpr`-Manifest:** Eine menschenlesbare YAML-Manifestdatei (z. B. `<projektname>.djpr`) im Projekt-Hauptordner identifiziert ein Projekt und ermöglicht das direkte Öffnen über Menü, Kommandozeile und Explorer-Doppelklick. Bestehende Projekte ohne `.djpr` bleiben zu 100 % kompatibel.
* **`.zip`-Export:** Packt alle relevanten Projektdateien (`projekt.yaml`, `*.djpr`, Manuskripte, Notizen, Bilder, `literatur.bib`, `lexikon.yaml`, `zeitschiene.yaml`, projektspezifische Vorlagen/CSL) in ein portables `.zip`-Archiv. Interne Sicherungen (`.snapshots/`), Backups und temporäre Caches werden ausgeschlossen.
* **`.zip`-Import-Assistent:** Fragt einen Zielordner ab, prüft auf Konflikte (kein stilles Überschreiben), entpackt sicher und bietet das direkte Öffnen des entpackten Projekts an.

### 3.2 D2 — Zweistufige Export- & Theme-Vorgaben (inkl. B5)
* **Projekt-Ebene (`projekt.yaml`):** Speichert langfristige Buch-/Satz-Defaults (Format, Vorlage, Papierformat, Spalten, Schriftgröße, Ränder, Fuß-/Endnoten, Zitierstil/CSL, Probeausgaben-Optionen) sowie ein optionales **Projekt-Theme**.
* **Globale Ebene (`settings.json`):** Speichert Standard-Exportvorgaben für einzelne `.dj`-Dateien (z. B. Briefe, Einzeltexte) sowie als Fallback-Basis, wenn ein Projekt keinen eigenen Wert vorgibt.
* **Prioritätskette im Export-Dialog:** `Gespeichertes Export-Profil (falls gewählt)` > `Projekt-Defaults (projekt.yaml)` > `Globale Defaults (settings.json)` > `Dokument-Metadaten (Titel/Autor/Brief-Felder)`. Spontane Änderungen im Dialog überschreiben gespeicherte Defaults niemals stillschweigend.
* **Projekt-Theme (B5):** Öffnet sich ein Projekt mit hinterlegtem Projekt-Theme, wechselt die Oberfläche automatisch dorthin. Beim Schließen des Projekts oder Öffnen einer Einzeldatei greift wieder das globale Standard-Theme.

### 3.3 D3 — Typst-Rückkanal & Regex-Favoriten
* **Typst-Header-Deklaration:** `.typ`-Vorlagen können im oberen Kommentarbereich erwartete `sys.inputs`-Felder deklarativ beschreiben: **Name**, **Typ** (`str`, `int`, `float`, `bool`, `choice`), **Label**, **Standardwert**, optionale **Auswahlwerte** (bei `choice`), optionale **Metadaten-Zuordnung** (`meta`) sowie optionale **Gruppe/Hilfetext**.
* **Dynamischer Bereich im Export-Dialog:** Enthält die gewählte `.typ`-Vorlage gültige Deklarationen, zeigt der Export-Dialog automatisch passende Bedienelemente (`QLineEdit`, `QSpinBox`, `QDoubleSpinBox`, `QCheckBox`, `QComboBox`), vorbelegt mit Metadaten oder Default. Vorlagen ohne Deklaration zeigen keinen leeren Zusatzbereich.
* **Übergabe an Typst:** Alle dynamischen Parameter werden als Strings über `ExportOptions.typst_extra_inputs` an `typst compile --input` übergeben.
* **Gemeinsamer Regex-Muster-Speicher:**
  * **Verlauf:** Speichert automatisch die letzten 20 Such-/Ersetzungsmuster.
  * **Benannte Favoriten:** Dauerhaftes Anlegen, Bearbeiten, Löschen und Laden benannter Muster (Name, Beschreibung, Suchmuster, Ersetzung, Regex-Flag, Groß-/Kleinschreibung) als JSON im Benutzerverzeichnis (`%APPDATA%\SchreibmaschinePY\` bzw. Portable-Ordner).
  * **Plugin-Zugriff:** Der Speicher liegt im Kern (`core/`), damit auch Plugins (z. B. `mikrotypografie.py`, `format_pruefung.py`) Muster lesen können.

---

## 4. Akzeptanzkriterien

1. Ein bestehendes Projekt ohne `.djpr` lässt sich unverändert öffnen; ein neu angelegtes Projekt enthält eine `.djpr`-Datei und startet per `python main.py "<pfad>.djpr"` direkt im Projekt.
2. Ein exportiertes Projekt-`.zip` enthält keinen `.snapshots/`-Ordner und keine Temp-Dateien; nach dem Entpacken über den Import-Assistenten lässt sich das Projekt sofort öffnen und als PDF exportieren.
3. Ein Projekt mit `paper: a5` und `theme: historiker` öffnet sich im Historiker-Theme und belegt im Export-Dialog `A5` vor; nach *Projekt schließen* greift sofort wieder das globale Theme und der globale Export-Default.
4. Eine `.typ`-Vorlage (Testfall: `buch_artikel_a4.typ`) mit deklarierten Feldern aller fünf Typen (`str`, `int`, `float`, `bool`, `choice`) blendet die passenden Widgets im Export-Dialog ein und übergibt geänderte Werte fehlerfrei an Typst.
5. Eine `.typ`-Vorlage ohne Header-Deklaration verhält sich exakt wie in `v4.4.0.0`.
6. Ein gespeicherter Regex-Favorit (inkl. `$1`-Gruppe) übersteht einen App-Neustart (auch im Portable-Modus) und lässt sich im Suchdialog mit einem Klick anwenden.

---

## 5. Edge Cases & Schutzregeln

* **ZIP-Sicherheit (Zip-Slip):** Pfade mit `..` oder absoluten Laufwerksangaben im `.zip`-Archiv werden vor dem Entpacken strikt abgewiesen.
* **Fehlerhafte Typst-Header:** Syntaktisch kaputte Kommentarzeilen in einer `.typ`-Datei werden fehlertolerant übersprungen (Log-Eintrag), ohne den Export-Dialog abstürzen zu lassen.
* **Defensives Typst:** Mitgelieferte `.typ`-Vorlagen parsen `sys.inputs` immer mit sicheren Fallbacks (Verfassung Artikel 7).
* **Keine Signal-Schleifen:** Beim Laden von Projekt- und Global-Defaults in Einstellungs-UI schützt ein `_loading`-Flag vor ungewolltem Rückspeichern (Verfassung Artikel 5).
* **Schlanker Nuitka-Kern:** Ausschließlich Python-Standardbibliothek (`zipfile`, `json`, `re`) + bestehende Basis-Pakete (`PySide6`, `PyYAML`).

---

## 6. Nicht-Ziele (Out of Scope)

* **D4 (Ressourcen-Downloader):** Eigenes Issue/Feature.
* **Büro- & Post-Modus (Block G / Issue #4):** Konsumiert später D3, wird hier nicht umgesetzt.
* **Verlaufslisten (max. 5 Projekte / Dateien):** Bereits in `v4.4.0.0` erledigt.
* 
