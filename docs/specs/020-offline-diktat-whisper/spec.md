# Spec 020: Offline-Diktat & Audio-Transkription (`whisper.cpp`-Plugin)

* **Status:** Abgeschlossen (v5.4.0)
* **Ziel-Release:** v5.4.0
* **GitHub-Issue:** `#6` (*Offline-Diktat / Whisper*)
* **Basis-Stand:** v5.3.0.0+ (Plugin-API v2.1, `ctx.data_dir`, `ctx.lexicon`, `PySide6.QtMultimedia` im Build)
* **Verfassungs-Bezug:** Artikel 1 (Plaintext-First `.dj`), Artikel 2 (100 % offline nach einmaligem Modell-Download, defensives Online-Verhalten), Artikel 3 (schlanker Nuitka-Kern — striktes Plugin + externes Sidecar `whisper.cpp` / optional `ffmpeg`, keine ML-Pakete im Kern), Artikel 4 (strikte Ablage in `ctx.data_dir` bzw. Portable-Ordner, temporäre Chunks nur in `tempfile`), Artikel 5 & 6 (Entkopplung, sauberes `on_unload` inkl. Beenden laufender Subprozesse), Artikel 8 (100 % MIT-Lizenz bei Engine & Whisper-Modellen, kein Bundling im Installer), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Autoren, Journalisten, Historiker und Sachbuchschreiber halten Ideen oft als Sprachmemo auf dem Smartphone fest, zeichnen Vorträge oder Gespräche auf oder diktieren Rohfassungen direkt am Schreibtisch. Bisher müssen solche Aufnahmen extern abgetippt oder über Cloud-Dienste (mit Datenschutz- und Abo-Problemen) transkribiert werden.

Mit diesem Feature erhält SchreibmaschinePY ein **vollständig eigenständiges, optionales Plugin** (`plugins/diktat_transkription.py`, Kategorie *Audio & Sprache*), das Sprachaufnahmen **100 % lokal und offline** über **`whisper.cpp` (MIT-Lizenz)** in reinen Text umwandelt. Das Plugin ist bewusst schlank gehalten: ein übersichtliches, nicht-modales Transkript-Fenster ohne doppelte Rechtschreib- oder Lektoratslogik, in dem der Text Stück für Stück erscheint und direkt ins Manuskript (am Cursor, als neues Kapitel oder als neue Datei) übernommen wird.

> **Bewusste Abgrenzung:** `WhisperX` (Mehrpersonen-Sprechererkennung mit PyTorch/HuggingFace-Token) sowie LLM-/KI-Nachbearbeitung (Ollama) sind ausdrücklich **nicht** Teil dieser Spec und bleiben einer späteren Ausbaustufe vorbehalten.

---

## 2. User Stories

* **US-1 (Einfache 1-Klick-Einrichtung ohne Kompilieren):** Als Autor möchte ich das vorkompilierte `whisper.cpp` (`whisper-cli.exe`, MIT) und ein passendes MIT-Sprachmodell direkt im Plugin per Klick herunterladen können — ohne Compiler, ohne Python-Pakete und ohne Admin-Rechte.
* **US-2 (Audio-Dateien in mundgerechten Stücken transkribieren):** Als Autor möchte ich eine `.mp3`-, `.m4a`-, `.ogg`-, `.flac`-, `.mp4`- oder `.wav`-Datei laden (oder per Drag & Drop hineinziehen), die temporär automatisch an Sprechpausen in handliche Abschnitte geschnitten wird, sodass der transkribierte Text **Abschnitt für Abschnitt live** erscheint und ich den Vorgang jederzeit abbrechen kann.
* **US-3 (Schlichtes Transkript-Fenster & flexible Übergabe):** Als Autor möchte ich das Ergebnis im schlichten Transkript-Fenster kurz überfliegen (und bei Bedarf Kleinigkeiten direkt korrigieren) und den Text dann per Klick **am Cursor einfügen**, **als neues Kapitel** (oder Notiz) im offenen Buchprojekt anlegen oder **in eine neue Datei** übernehmen.
* **US-4 (Eigennamen & Fachbegriffe aus dem Projekt-Lexikon):** Als Roman- oder Sachbuchautor möchte ich optional Eigennamen, Ortsnamen oder Fachbegriffe (auf Wunsch per Klick aus dem offenen Projekt-Lexikon übernommen) als Kontext-Hinweis mitgeben, damit Whisper sie direkt richtig schreibt.
* **US-5 (Schnelles Direkt-Diktat am Mikrofon):** Als Autor möchte ich direkt aus demselben Fenster eine kurze oder längere Sprachnotiz über mein Mikrofon aufnehmen (*Aufnehmen / Stopp*) und sofort transkribieren lassen können.
* **US-6 (Volle Lizenz- und Offline-Transparenz):** Als privater wie gewerblicher Autor möchte ich bei Engine und Modellen klar sehen, dass sie unter der **MIT-Lizenz** stehen, nichts im Installationsordner landet und nach dem Download alles zu 100 % ohne Internet funktioniert.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Strikt als eigenständiges Plugin (`plugins/diktat_transkription.py`)
* Kategorie: **Audio & Sprache**, erreichbar über Befehlspalette (`Strg+P`), Plugins-Menü, Werkzeugleiste und Shortcut (`Strg+Alt+T`).
* **Kein Eingriff in den Nuitka-Kern:** Weder `core/` noch `ui/` importieren das Plugin; es nutzt ausschließlich Plugin-API v2.1 (`ctx.data_dir`, `ctx.insert_text`, `ctx.lexicon`, `ctx.project`, `ctx.window`, `ctx.load_config` / `ctx.save_config`, `ctx.on_unload`).
* **Lizenz- & Datentrennung (Art. 4 & 8):**
  * Weder `whisper-cli.exe` noch Modell-Dateien werden im Git-Repository, Installer oder Portable-ZIP mitgeliefert.
  * Alle heruntergeladenen Binaries und Modelle landen ausschließlich in `ctx.data_dir` (`%APPDATA%\SchreibmaschinePY\plugin_data\diktat_transkription\` bzw. relativ im Portable-Modus):
    * `bin/` — `whisper-cli.exe` samt zugehöriger DLLs aus dem offiziellen Windows-x64-Release,
    * `models/` — GGML-Modelldateien (`ggml-*.bin`).

### 3.2 Einrichtung & Streaming-Download (Engine + MIT-Modelle)
* **Programmpaket (`whisper.cpp`, MIT):**
  * Offizielles vorkompiliertes Windows-x64-Release-ZIP (`whisper-bin-x64.zip` von `ggml-org/whisper.cpp`), inkl. frei änderbarer URL und optionalem manuellem Pfadfeld (z. B. für eigene Vulkan-/GPU-Builds).
* **Kuratierte Modell-Auswahl (alle MIT-lizenziert, privat & kommerziell frei):**
  * **Kompakt / Schnell:** `ggml-small.bin` (~465 MB) — flott auch auf älteren CPUs, gut für kurze Notizen.
  * **Empfohlen für Deutsch:** `ggml-large-v3-turbo-q5_0.bin` (~574 MB) — sehr hohe Genauigkeit auf Deutsch bei überschaubarer Größe.
  * **Hochpräzise:** `ggml-medium.bin` (~1,5 GB) — sehr ruhig und genau für lange Vorträge/Aufnahmen.
  * **Minimal (Test/Alt-PC):** `ggml-base.bin` (~142 MB).
  * Zusätzlich Möglichkeit, eine lokal bereits vorhandene `.bin`-Modelldatei einzubinden oder eine eigene Download-URL (z. B. Intranet-Spiegel) einzutragen.
* **Sicherer, arbeitsspeicherschonender Download:**
  * Streaming-Download in kleinen Blöcken direkt auf die Festplatte (`*.part`-Zwischendatei — niemals 1,5 GB in den RAM laden!), mit Fortschrittsbalken (MB / Prozent), **Abbrechen**-Button, optionaler SHA-256-Prüfung, HTML-Fehlerseiten-Erkennung, Zip-Slip-Schutz beim Entpacken und atomarem Umbenennen am Ende.
  * Abbruch oder Verbindungsfehler hinterlassen keine kaputten Dateien.

### 3.3 Audio-Vorbereitung & intelligentes temporäres Stückeln
* **Unterstützte Eingabeformate:** `.wav`, `.mp3`, `.m4a`, `.aac`, `.ogg`, `.opus`, `.flac`, `.wma`, `.mp4`, `.mkv`, `.webm`.
* **Zweistufige Audio-Pipeline (alle Zwischendateien strikt in `tempfile.TemporaryDirectory`):**
  1. **Mit `ffmpeg` (empfohlener externer Sidecar, automatisch im `PATH` oder per Pfadfeld gefunden):**
     * Wandelt jedes Audio-/Videoformat in `16 kHz, Mono, 16-bit PCM WAV` (das optimale Format für `whisper.cpp`).
     * **Schneller 3-stufiger Sprachfilter** (wählbar, ~0,05–0,15 s pro Minute Audio):
       * *Sanft (Standard):* Hochpass (85 Hz gegen Brummen/Lüfter), Tiefpass (7,6 kHz) und sanfte Lautstärke-Angleichung (`dynaudnorm`).
       * *Stark (verrauscht):* zusätzlich sanfte Hintergrund-Rauschdämpfung (`afftdn`).
       * *Aus (Roh):* unverändert für saubere Studio-Aufnahmen.
     * Bei längeren Aufnahmen (> 90 s): erkennt per `ffmpeg silencedetect` natürliche Sprechpausen und schneidet die Datei in mundgerechte Stücke von ca. **60–90 Sekunden** (mit konfigurierbarer Zielgröße bzw. Option *„Am Stück verarbeiten“*), ohne mitten im Wort abzuschneiden. Falls keine geeignete Pause gefunden wird, greift ein sauberer Schnitt mit 2 Sekunden Überlappung.
  2. **Ohne `ffmpeg` (eingebauter Standardbibliothek-Fallback über `wave`):**
     * Bereits vorliegende unkomprimierte `.wav`-Dateien (16 kHz Mono PCM, inkl. eigener Mikrofonaufnahmen!) werden komplett ohne `ffmpeg` verarbeitet und bei Bedarf über `wave` in handliche Zeitstücke geteilt.
     * Bei `.mp3`/`.m4a`/etc. ohne `ffmpeg` erscheint ein freundlicher Hinweis mit Link/Anleitung zur optionalen `ffmpeg`-Installation (z. B. via `Zusatzprogramme_installieren.cmd`).
* **Rückstandsloses Aufräumen:** Sämtliche temporären Audio-Stücke werden direkt nach Abschluss, Abbruch oder Schließen/Entladen des Plugins gelöscht.

### 3.4 Schlichtes, nicht-modales Transkript-Fenster
* **Bewusst reduziert:** Einfaches `QPlainTextEdit` ohne Rechtschreibprüfung, ohne Syntax-Highlighter, ohne Thesaurus — nur sauberer Klartext mit minimaler direkter Korrekturmöglichkeit.
* **Eingabe- & Steuerungsbereich:**
  * Audio-Datei wählen (inkl. Drag & Drop aufs Fenster) **oder** **🎙 Mikrofon-Aufnahme** (*Aufnehmen* / *Pause* / *Stopp* mit Laufzeit- & Live-Pegelanzeige via `PySide6.QtMultimedia`):
    * **Sprachaktivierung („Stille überspringen“, Standard an):** Überspringt lange Denkpausen mit kurzem Vorlauf-Ringpuffer (~0,3 s) und Nachlauf (~0,8 s), sodass keine Wortanfänge abgeschnitten werden.
    * **Optionaler Auto-Stopp** nach konfigurierbarer Stille-Dauer (z. B. 15 s) für freihändiges Diktieren.
  * **Sprache:** *Deutsch (`de`, Standard)*, *Automatisch erkennen (`auto`)*, *Englisch (`en`)*, *Französisch (`fr`)*.
  * **Modell-Auswahl** (zeigt installierte Modelle direkt an + Button *„Einrichten / Modelle…“*).
  * **Sprachfilter (`ffmpeg`):** *Sanft (Standard)*, *Stark (Hintergrund dämpfen)* oder *Aus (Roh)*.
  * **Unklare Stellen / Nebengeräusche:** Reine Stille-Marker (`[BLANK_AUDIO]`, `[STILLE]`) werden immer entfernt; unverständliche Stellen (`[INAUDIBLE]`, `[UNVERSTÄNDLICH]`, `[Musik]` usw.) per Dropdown wahlweise als:
    * **Marker `{=UNKLAR: …=}` (Standard)** — leuchtet gelb wie ein Textmarker im Editor und erscheint im Lektoratspanel,
    * **Notiz `{% UNKLAR: … %}`** — erscheint im Lektoratspanel und bleibt im Export unsichtbar,
    * **Entfernen**.
  * **Eigennamen / Fachbegriffe (`--prompt`):** Kompaktes Textfeld + optionaler Klick-Button *„Aus Projekt-Lexikon füllen“* (übernimmt Stichwörter aus `ctx.lexicon`, gekürzt auf sinnvolle Prompt-Länge).
  * **Optionen:** Checkbox *„Absätze zwischen Stücken trennen“* (Standard an) und *„Zeitstempel einblenden“* (Standard aus).
  * **Start / Abbrechen** + Fortschrittsbalken (`Abschnitt 3 / 12 · 01:45 verarbeitet…`).
* **Live-Ausgabe & Nachbearbeitung:**
  * Jeder fertig transkribierte Abschnitt wird **sofort** im Textfeld angehängt (GUI bleibt jederzeit reaktionsfähig).
  * Kleine Helfer-Aktionen über dem Textfeld: *Zeitstempel entfernen*, *Zeilenumbrüche glätten*, *Leeren*, *In Zwischenablage*.
* **Übergabe ins Manuskript:**
  * **Am Cursor einfügen** (fügt gesamten Text oder aktuelle Markierung im Transkript-Fenster in den Haupteditor ein).
  * **Als neues Kapitel anlegen** (aktiv bei offenem Buchprojekt: fragt Kapiteltitel ab, legt `.dj`-Datei in `manuskript/` an, trägt sie in `projekt.yaml` ein und öffnet sie im Editor).
  * **Als neue Datei öffnen** (öffnet eine neue, leere Datei im Editor und setzt das Transkript ein).

---

## 4. Akzeptanzkriterien

1. Ohne Internetverbindung und ohne installiertes `whisper.cpp` startet SchreibmaschinePY fehlerfrei; das Plugin zeigt klar an, was fehlt und wie es eingerichtet wird.
2. Über den Einrichtungsdialog lassen sich `whisper.cpp` (Windows-x64-ZIP) und mindestens ein MIT-Modell gestreamt (ohne hohen RAM-Verbrauch) nach `ctx.data_dir` herunterladen, abbrechen und verifizieren.
3. Eine mehrminütige Audio-Datei wird temporär in mundgerechte Stücke geteilt, im Hintergrund transkribiert und Abschnitt für Abschnitt live im Textfenster ausgegeben; nach Abschluss oder Abbruch existieren keine temporären Chunk-Dateien mehr.
4. Reine `16 kHz Mono PCM WAV`-Dateien lassen sich auch ohne `ffmpeg` über den eingebauten `wave`-Fallback transkribieren.
5. Der transkribierte Text lässt sich per Klick am Cursor einfügen, als neues Kapitel im offenen Buchprojekt anlegen oder in eine neue Datei übernehmen.
6. Ein laufender Transkriptions- oder Download-Vorgang lässt sich jederzeit sauber abbrechen (Subprozess wird beendet); `ctx.on_unload()` schließt offene Fenster und räumt laufende Worker/Temp-Dateien ohne Fenster-Leichen auf.

---

## 5. Randfälle & Schutzregeln

* **Abgebrochener oder abgebrochener Download:** `.part`-Dateien werden beim Abbruch oder Fehler gelöscht; bestehende funktionierende Modelle werden niemals überschrieben, bevor der neue Download komplett & valide ist.
* **Sehr lange oder stille Aufnahmen:** Stille Abschnitte erzeugen keine leeren Absatz-Wüsten; typische Whisper-Leermarker wie `[BLANK_AUDIO]` oder `(Musik)` werden optional sauber bereinigt.
* **Sonderzeichen / Leerzeichen / Umlaute in Dateipfaden:** `subprocess.run` erhält strikt Argumentlisten (niemals `shell=True`), `creationflags=subprocess.CREATE_NO_WINDOW` auf Windows, und UTF-8-Ausgabe (`-otxt` bzw. `stdout` mit `encoding="utf-8", errors="replace"`).
* **Fehlendes Mikrofon:** Wenn kein Audio-Eingabegerät vorhanden ist (oder `QtMultimedia` kein Gerät meldet), bleibt der Aufnahme-Button ruhig deaktiviert bzw. zeigt einen klaren Hinweis, während der Datei-Import uneingeschränkt funktioniert.
* **Portable-Modus:** Bei aktiver `portable.flag` liegen `whisper-cli.exe` und alle `.bin`-Modelle portabel unter `<AppDir>\plugin_data\diktat_transkription\`.
