# Spec 012: Zentraler Ressourcen-Downloader (Wörterbücher, OpenThesaurus, CSL & ECI-ICC-Profile)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.2.0
* **GitHub-Issue:** `#1` (*Erweiterung Plugins um Download von Openthesaurus, Wörterbuch und CSL*)
* **Basis-Stand:** v5.1.0.0 + Spec 011 (`plugins/druckvorstufe.py`, `core/settings.py`, `core/spellchecker.py`, `core/exporter.py`, `ui/settings_dialog.py`, `ui/export_dialog.py`, `plugins/openthesaurus.py`)
* **Verfassungs-Bezug:** Artikel 2 (defensives Online-Verhalten — App bleibt 100 % offline-fähig, Downloads sind rein optional & abbrechbar), Artikel 3 (nur Python-Standardbibliothek `urllib` + `zipfile` + PySide6, keine neuen `pip`-Pakete), Artikel 4 (strikte Ablage in `%APPDATA%\SchreibmaschinePY\` bzw. relativ im Portable-Modus), Artikel 5 (saubere Entkopplung), Artikel 8 (fremdlizenzierte Wörterbücher, OpenThesaurus, CSL-Stile & ECI-ICC-Profile bleiben vollständig außerhalb von Repo, Installer & Portable-ZIP), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Aus Lizenzgründen (LGPL/GPL bei Hunspell-Wörterbüchern und OpenThesaurus, CC-BY-SA bei vielen Zotero-CSL-Zitierstilen, ECI-Nutzungsbedingungen bei CMYK-Druckprofilen) werden diese Zusatzdateien bewusst **nicht** im Git-Repository, Installer oder Portable-ZIP mitgeliefert.

Bisher müssen Nutzer sie selbst im Browser zusammensuchen, entpacken und manuell in Unterordner kopieren. Der **zentrale Ressourcen-Downloader (`core/downloader.py`)** macht das Nachladen direkt aus der Oberfläche heraus zu einem sicheren **Ein-Klick-Vorgang** — inklusive **frei änderbarer URLs** (für künftige Link-Wechsel oder eigene Behörden-/Intranet-Spiegelserver) und sofortiger Wirksamkeit ohne Programmneustart.

---

## 2. User Stories

* **US-1 (Wörterbücher per Klick einrichten):** Als Autor möchte ich direkt in den Programmeinstellungen (*Strg+, → Wörterbücher*) deutsche, englische oder französische Hunspell-Wörterbücher (`.dic` + `.aff`) herunterladen können, damit die Rechtschreibprüfung sofort aktiv ist.
* **US-2 (OpenThesaurus nachladen):** Als Autor möchte ich im OpenThesaurus-Plugin direkt einen *„Jetzt herunterladen…“*-Button sehen, wenn `openthesaurus.txt` noch fehlt, statt die Datei erst selbst im Netz suchen zu müssen.
* **US-3 (CSL-Zitierstile ergänzen):** Als wissenschaftlicher Autor möchte ich direkt neben dem CSL-Dropdown im Export-Dialog per *„+ Stil laden…“* beliebte Zitierstile (z. B. *Deutsche Sprache*, *RGK/DAI*, *APA*, *Chicago* oder eine eigene CSL-URL) in meinen Benutzerordner laden können.
* **US-4 (ECI-ICC-Farbprofile für die Druckvorstufe):** Als Buchautor möchte ich direkt aus dem Druckvorstufen-Dialog (`plugins/druckvorstufe.py`) die offiziellen ECI-Offset-Profile (*ISO Coated v2 300%* / *PSO Uncoated v3 FOGRA52*) per Klick herunterladen und entpacken lassen können.
* **US-5 (Zukunftssichere & Intranet-taugliche URLs):** Als Anwender oder Behörden-Admin möchte ich jede hinterlegte Standard-URL jederzeit einsehen, anpassen (z. B. auf einen internen Spiegelserver) und bei Bedarf auf den Standardwert zurücksetzen können.
* **US-6 (Offline-Sicherheit & saubere Fehlerbehandlung):** Ohne Internetverbindung, hinter einem Proxy oder bei geänderter Gegenstelle darf die App niemals hängenbleiben oder halbfertige Dateien hinterlassen; stattdessen erscheint eine klare Meldung mit dem Hinweis, dass die URL angepasst oder eine lokale Datei manuell importiert werden kann.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Zentrales Download- & Entpack-Modul (`core/downloader.py`)
* **Reine Standardbibliothek + PySide6:** Arbeitet ausschließlich mit `urllib.request`, `zipfile`, `gzip`, `pathlib`, `tempfile` und `QThread` (keine Fremdpakete wie `requests`).
* **Unterstützte Pakettypen:**
  * Einzeldateien (z. B. `.csl`, `.dic`, `.aff`, `.txt`, `.icc`),
  * Dateipaare (z. B. Hunspell `.dic` + `.aff` aus zwei URLs oder aus einem gemeinsamen `.zip`/`.oxt`-Archiv),
  * ZIP-Archive mit gezielter Extraktion (z. B. `openthesaurus.txt` aus dem OpenThesaurus-ZIP, `.icc`/`.icm`-Profile aus ECI-ZIPs, `.dic`/`.aff` aus LibreOffice-/Hunspell-Archiven).
* **Sicherheit & Robustheit:**
  * Nur `http://` und `https://` erlaubt (keine `file://`- oder sonstigen Schemata).
  * **Zip-Slip-Schutz:** Beim Entpacken werden Pfade strikt normalisiert (flache Extraktion bzw. Containment-Prüfung gegen den Zielordner; keine `../`-Ausbrüche).
  * **SHA-256-Integritätsprüfung (`hashlib.sha256`):**
    * Für statische bzw. auf einen festen Stand gepinnte Standard-Ressourcen (Hunspell-Wörterbücher, kuratierte CSL-Stile, ECI-ICC-Archive) ist eine erwartete **SHA-256-Prüfsumme** hinterlegt. Stimmt der Hash nach dem Download nicht überein, wird der Vorgang **sofort abgebrochen**, die temporäre Datei gelöscht und eine klare Sicherheitswarnung angezeigt (erwartet vs. erhalten).
    * Für täglich neu erzeugte Roll-Archive wie `OpenThesaurus-Textversion.zip` (oder benutzerdefinierte Intranet-URLs ohne hinterlegten Hash) greift die strenge Inhaltsvalidierung (ZIP-Struktur, UTF-8-Text, kein HTML/Binary), und die berechnete SHA-256-Prüfsumme wird zur Transparenz angezeigt (optional vom Nutzer/Admin pro Eintrag hinterlegbar).
  * **Atomares Schreiben:** Downloads landen zuerst in einer temporären Datei und werden erst nach erfolgreicher SHA-256- & Strukturprüfung (nicht leer, gültige Struktur — z. B. XML bei `.csl`, `acsp`+`CMYK` bei `.icc`, gültige Größe bei `.dic`/`.aff`/`.txt`) an den endgültigen Zielort verschoben.
  * **Fortschrittsdialog (`DownloadProgressDialog`):** Zeigt Dateiname, Quelle, Fortschrittsbalken (MB / Prozent oder unbestimmt bei fehlendem `Content-Length`), Statusmeldung und **Abbrechen**-Button (beendet den Transfer sauber und löscht Teil-Dateien).
  * Konfigurierbares Timeout (Standard 30 s) und klarer User-Agent (`SchreibmaschinePY/<version>`).

### 3.2 Konfigurierbare Ressourcen-URLs (`core/settings.py`)
* Neues Feld `resource_urls: dict[str, str]` in `AppSettings` (`settings.json`), defensiv gemergt mit einem mitgelieferten Standard-Katalog (`DEFAULT_RESOURCE_URLS`).
* Standard-Katalog (alle URLs vom Nutzer änderbar & per **„Standard-URLs wiederherstellen“** zurücksetzbar):
  * **Wörterbücher (`dicts/`):**
    * `dict_de_DE_dic` / `dict_de_DE_aff` (Deutsch `de_DE`)
    * `dict_en_GB_dic` / `dict_en_GB_aff` (Englisch `en_GB`)
    * `dict_fr_FR_dic` / `dict_fr_FR_aff` (Französisch `fr_FR`)
  * **OpenThesaurus (`dicts/openthesaurus.txt`):**
    * `openthesaurus_zip` (offizielles Text-ZIP von `openthesaurus.de`)
  * **CSL-Zitierstile (`csl/`):**
    * Kuratierte Vorauswahl aus dem offiziellen Zotero-CSL-Repository (z. B. `deutsche-sprache.csl`, `rgk-dai.csl`, `apa.csl`, `chicago-note-bibliography.csl`) plus freies Eingabefeld für beliebige `.csl`-Direkt-URLs.
  * **ECI-ICC-Farbprofile (`icc/`):**
    * `eci_offset_2009_zip` (*ISO Coated v2 300% (ECI)* — Bilderdruck/Farbbuch)
    * `eci_offset_2015_zip` (*PSO Coated v3 / PSO Uncoated v3 FOGRA52* — Werkdruck & moderner Offset)

### 3.3 Einheitliche Suchpfade im Benutzerverzeichnis (Artikel 4)
* **Wörterbücher:** `%APPDATA%\SchreibmaschinePY\dicts\` (bzw. `<AppDir>\dicts\` im Portable-Modus) hat bereits Vorrang vor `assets/dicts/`. `SpellChecker` erhält eine saubere `reload_dictionaries()`-Methode, sodass frisch geladene Wörterbücher sofort greifen.
* **OpenThesaurus:** `%APPDATA%\SchreibmaschinePY\dicts\openthesaurus.txt` wird bereits vor `assets/dicts/` gesucht; nach dem Download lädt das Plugin den Index direkt neu.
* **CSL-Zitierstile:** `core/exporter.py` (`list_available_csl_files` & `resolve_csl_path`) wird um `%APPDATA%\SchreibmaschinePY\csl\` (bzw. `<AppDir>\csl\`) erweitert — Suchreihenfolge: Projektordner → Benutzer-`csl/` → `assets/csl/` → `assets/templates/`.
* **ICC-Profile:** `%APPDATA%\SchreibmaschinePY\icc\` (bzw. `<AppDir>\icc\`) ist bereits seit Spec 011 aktiv.

### 3.4 UI-Integration an genau den Stellen, wo der Nutzer sie braucht
1. **Zentraler Ressourcen-Manager-Dialog (`ui/resource_downloader_dialog.py`):**
   * Übersichtliche Tabelle/Kartenansicht nach Kategorien (*Wörterbücher*, *OpenThesaurus*, *Zitierstile (CSL)*, *Druck-Farbprofile (ECI-ICC)*) mit Live-Status (*✓ Installiert* / *Fehlt*), **Herunterladen**-Button, editierbarem **URL-Feld** pro Eintrag, **Standard-URL wiederherstellen** sowie **Zielordner öffnen**.
   * Erreichbar über **Extras → Zusatz-Ressourcen herunterladen…** (und `Strg+P`) sowie direkt aus den jeweiligen Fachdialogen (vorgefiltert auf die passende Kategorie!).
2. **`ui/settings_dialog.py` (Tab *Wörterbücher*):**
   * Button **„Wörterbücher herunterladen…“** direkt im Wörterbuch-Tab; nach erfolgreichem Download aktualisieren sich die Dropdowns und `SpellChecker` sofort.
3. **`plugins/openthesaurus.py`:**
   * Fehlt `openthesaurus.txt`, zeigt das Synonym-Fenster (und der Hinweisdialog) direkt einen Button **„OpenThesaurus jetzt herunterladen…“** (mit änderbarer URL) und lädt das Wörterbuch anschließend automatisch nach.
4. **`ui/export_dialog.py` (Tab *Typografie & Quellen*):**
   * Kompakter Button **„+ Stil laden…“** direkt neben dem CSL-Dropdown (lädt entweder einen kuratierten CSL-Stil oder eine frei eingegebene `.csl`-URL nach Benutzer-`csl/` und wählt ihn sofort im Dropdown aus).
5. **`plugins/druckvorstufe.py`:**
   * Button **„ECI-Profile direkt laden…“** neben dem bestehenden manuellen Import-Button (öffnet den Ressourcen-Downloader vorgefiltert auf *Druck-Farbprofile* und aktualisiert das ICC-Dropdown sofort nach dem Download).

---

## 4. Akzeptanzkriterien

1. **Lizenz- & Offline-Treue:** Keine fremden `.dic`, `.aff`, `openthesaurus.txt`, `.csl` oder `.icc`-Dateien werden im Repo/Installer gebündelt; ohne Internetverbindung startet und arbeitet die App vollständig fehlerfrei.
2. **Konfigurierbare URLs persistent:** Geänderte URLs werden in `settings.json` unter `resource_urls` gespeichert, bleiben nach Neustart erhalten und lassen sich per „Standard wiederherstellen“ zurücksetzen.
3. **SHA-256-Prüfung, sicheres Entpacken & atomares Schreiben:** Bei abweichender SHA-256-Prüfsumme bricht der Download mit klarer Sicherheitsmeldung ab, ohne die Zieldatei zu schreiben; ein abgebrochener oder fehlgeschlagener Download hinterlässt keine kaputte Zieldatei; ein manipuliertes ZIP mit `../../evil.txt` wird sicher abgefangen (Zip-Slip-Test).
4. **Sofortige Wirksamkeit ohne Neustart:**
   * Nach dem Laden eines Wörterbuchs erscheint es sofort in `list_installed_dicts()` und im `SettingsDialog`.
   * Nach dem Laden eines CSL-Stils erscheint er sofort in `list_available_csl_files()` und im `ExportDialog`.
   * Nach dem Laden von `openthesaurus.txt` liefert `plugins/openthesaurus.py` sofort Synonyme.
   * Nach dem Laden eines ECI-ICC-ZIPs erscheinen die CMYK-Profile sofort in `plugins/druckvorstufe.py`.
5. **Portable-Modus respektiert:** Bei aktiver `portable.flag` landen sämtliche Downloads relativ im Programmordner (`dicts/`, `csl/`, `icc/`) statt in `%APPDATA%`.
6. **Theme-konforme Oberfläche:** Der neue Ressourcen-Manager-Dialog nutzt `Theme.button_bg` / `input_bg` / `input_fg` und fügt sich nahtlos in alle 8 Themes (inkl. Steampunk) ein.

---

## 5. Edge Cases & Schutzregeln

* **HTTP-Fehler, Redirects & kaputte Links:** 404/503/DNS-/SSL-/Timeout-Fehler zeigen eine verständliche deutsche Meldung inklusive betroffener URL und Hinweis, dass die URL direkt im Dialog angepasst werden kann.
* **Dateivalidierung vor Übernahme:**
  * `.csl`: muss gültiges XML mit `<style` enthalten (fängt z. B. versehentliche HTML-Fehlerseiten statt Raw-XML ab!).
  * `.icc` / `.icm`: muss gültigen ICC-Header (`acsp` + `CMYK`) enthalten.
  * `.dic` / `.aff` / `openthesaurus.txt`: darf keine HTML-Fehlerseite (`<!doctype html` / `<html`) sein und muss Mindestgröße erfüllen.
* **Gleichzeitige Downloads:** Während ein Download läuft, verhindert der Dialog versehentliche Doppelklicks auf denselben Eintrag, erlaubt aber jederzeit sauberes Abbrechen.
* **Proxy / Firmennetzwerk:** `urllib.request` respektiert unter Windows automatisch die System-Proxy-Einstellungen aus der Registry/Umgebung (`HTTP_PROXY`/`HTTPS_PROXY`).

---

## 6. Nicht-Ziele (Out of Scope)

* **Automatische Hintergrund-Downloads beim App-Start:** Downloads erfolgen ausschließlich auf ausdrücklichen Klick des Nutzers (Verfassung Artikel 2 — kein ungefragtes „Nach-Hause-Telefonieren“).
* **Eigener Paketmanager mit Versionierung/Auto-Updates für externe Ressourcen:** Nutzer können vorhandene Ressourcen bei Bedarf bewusst erneut herunterladen (überschreiben), es gibt aber keine automatische Update-Prüfung im Hintergrund.
