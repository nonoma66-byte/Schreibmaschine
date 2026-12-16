# Plan 020: Offline-Diktat & Audio-Transkription (`whisper.cpp`-Plugin)

* **Spec:** `docs/specs/020-offline-diktat-whisper/spec.md`
* **Ziel-Release:** v5.4.0
* **Architektur-Prinzip:** 100 % eigenständiges Plugin (`plugins/diktat_transkription.py`), nur Python-Standardbibliothek (`urllib.request`, `hashlib`, `zipfile`, `tempfile`, `subprocess`, `wave`, `re`, `os`, `shutil`, `pathlib`) + `PySide6` (`QtWidgets`, `QtCore`, optional `QtMultimedia`). Null neue Kern-Abhängigkeiten, null Änderungen an `core/` oder `ui/`.

---

## 1. Modul- & Datei-Übersicht

| Datei | Aktion | Aufgabe |
| :--- | :--- | :--- |
| `plugins/diktat_transkription.py` | **Neu** | Komplettes, in sich geschlossenes Plugin (Kategorie *Audio & Sprache*): Streaming-Downloader (Engine-ZIP & MIT-Modelle), Audio-Chunking (`ffmpeg silencedetect` + `wave`-Fallback), `whisper.cpp`-Runner (`QThread` mit Abbruch & Live-Abschnitten), optionaler Mikrofon-Rekorder (`PySide6.QtMultimedia`), nicht-modales Transkript-Fenster & Einrichtungsdialog |
| `Zusatzprogramme_installieren.cmd` | **Optional erweitern** | Punkt `[5/5] FFmpeg [OPTIONAL]` (`winget install Gyan.FFmpeg`) für komfortable MP3-/M4A-/Handy-Sprachmemo-Konvertierung & Pausenschnitt ergänzen |
| `tests/test_spec020_diktat_transkription.py` | **Neu** | Unit- & Integrations-Tests (mit Mock-Subprozessen, echtem `wave`-Chunking, Streaming-Download + Zip-Slip- & SHA-256-Schutz, Lexikon-Prompt, Transkript-Nachbearbeitung, Kapitel-Übergabe und `on_unload`-Cleanup) |

> **Hinweis zu `build.ps1`:** Da alles in `plugins/diktat_transkription.py` lebt und `build.ps1` bereits alle `plugins/*.py` kopiert sowie `--include-qt-plugins=sensible,multimedia` enthält, ist im Nuitka-Build lediglich zu prüfen, ob `PySide6.QtMultimedia` im Standalone-Build direkt importierbar ist (Defensiver `try/except ImportError`-Guard für die optionale Mikrofon-Funktion!).

---

## 2. Technische Details pro Baustein

### 2.1 Verzeichnisstruktur unter `ctx.data_dir` (Artikel 4)
* Basisordner: `ctx.data_dir` (`%APPDATA%\SchreibmaschinePY\plugin_data\diktat_transkription\` bzw. `<AppDir>\plugin_data\diktat_transkription\` im Portable-Modus).
* Unterordner:
  * `bin/` — entpackte `whisper-cli.exe` + zugehörige `.dll`-Dateien (`whisper.dll`, `ggml*.dll`).
  * `models/` — GGML-Modelle (`ggml-base.bin`, `ggml-small.bin`, `ggml-large-v3-turbo-q5_0.bin`, `ggml-medium.bin` sowie eigene `.bin`-Dateien).
* Konfigurationswerte über `ctx.load_config(...)` / `ctx.save_config(...)`:
  * `whisper_cli_path`: optionaler benutzerdefinierter Pfad (leer = Auto-Suche in `ctx.data_dir / "bin"` und `PATH`).
  * `ffmpeg_path`: optionaler Pfad zu `ffmpeg.exe` (leer = Auto-Suche im `PATH` + typische WinGet-Orte).
  * `model_filename`: zuletzt gewähltes Modell (z. B. `ggml-large-v3-turbo-q5_0.bin`).
  * `language`: `"de"` (Standard) | `"auto"` | `"en"` | `"fr"`.
  * `chunk_seconds`: `75` (Ziel-Chunk-Länge in Sekunden; `0` = am Stück).
  * `threads`: `0` (= automatisch `max(1, min(8, os.cpu_count() or 4))`).
  * `custom_urls`: `dict[str, str]` für überschriebene Download-URLs (analog Spec 012).

### 2.2 Streaming-Downloader & Modell-Katalog
* **Warum nicht `core.downloader.download_url_bytes`?**
  * `core/downloader.py` puffert kleine Dateien (`< 10 MB`) komplett als `bytes` im Arbeitsspeicher. Whisper-Modelle sind **142 MB bis 1,5 GB** groß — sie müssen zwingend in Blöcken (`256 KB`) direkt auf die Festplatte in eine `*.part`-Datei gestreamt werden.
* **Implementierung (`_stream_download_file` in `plugins/diktat_transkription.py`):**
  * Nur `http://` und `https://` erlaubt.
  * Streamt via `urllib.request.urlopen(..., timeout=30)` direkt nach `<target>.part` und füttert parallel `hashlib.sha256()`.
  * Prüft ersten Block auf HTML-Fehlerseiten (`<!doctype html`, `<html`) und prüft Mindestgröße.
  * Prüft ein `cancel_event` (`threading.Event`) nach jedem Block → bei Abbruch sofortiges Schließen und Löschen von `*.part`.
  * Prüft optionale erwartete `sha256` (bei Fehlschlag Löschen von `*.part` + klare Fehlermeldung).
  * Atomares Übernehmen via `os.replace(part_path, target_path)`.
* **ZIP-Entpacken für `whisper-bin-x64.zip` (`_extract_whisper_zip`):**
  * Striktes Zip-Slip-Schutzmuster: flache Extraktion aller benötigten `.exe`- und `.dll`-Dateien (`whisper-cli.exe`, `main.exe` als Alt-Name-Fallback, `*.dll`) direkt in `bin/` (keine `../`-Pfade).
* **Kuratierter MIT-Katalog (`WHISPER_CATALOG`):**
  * Engine: offizielles Windows-x64-Release von `ggml-org/whisper.cpp` (mit änderbarer URL).
  * Modelle (offizielles `huggingface.co/ggerganov/whisper.cpp/resolve/main/...`, alle MIT):
    1. `ggml-base.bin` (~142 MB, MIT — Schnelltest / sehr alte CPUs)
    2. `ggml-small.bin` (~465 MB, MIT — Kompakt & schnell)
    3. `ggml-large-v3-turbo-q5_0.bin` (~574 MB, MIT — **Empfohlen für Deutsch**)
    4. `ggml-medium.bin` (~1,5 GB, MIT — Sehr genau für lange Aufnahmen)

### 2.3 Audio-Vorbereitung & Chunking (`AudioChunker`)
* **Temporärordner:** `tempfile.TemporaryDirectory(prefix="sm_whisper_")` pro Transkriptionslauf; wird in `finally:` und bei `on_unload` garantiert abgeräumt.
* **Pfad A — mit `ffmpeg`:**
  1. Konvertiert die Quelldatei einmalig in eine temporäre `source_16k.wav` (`ffmpeg -y -i <in> -vn -ac 1 -ar 16000 [-af <filter>] -c:a pcm_s16le <out>`):
     * `audio_filter="soft"` (Standard): `highpass=f=85,lowpass=f=7600,dynaudnorm=f=150:g=15`
     * `audio_filter="strong"`: `highpass=f=85,lowpass=f=7600,afftdn=nr=12:nf=-25,dynaudnorm=f=150:g=15`
     * `audio_filter="off"`: kein `-af`-Filter.
  2. Bestimmt Gesamtdauer (aus `wave.open(source_16k.wav)` — braucht gar kein `ffprobe`!).
  3. Wenn `chunk_seconds > 0` und Dauer `> chunk_seconds * 1.25`:
     * Führt `ffmpeg -i source_16k.wav -af silencedetect=noise=-35dB:d=0.45 -f null -` aus und parst alle Stille-Mittelpunkte (`silence_start` / `silence_end`).
     * Wählt Schnittpunkte per `compute_chunk_ranges(total_sec, target_sec, silence_points, overlap_sec=2.0)`: sucht im Fenster `[target - 15s, target + 20s]` die nächste Sprechpause; gibt es keine, schneidet sauber bei `target` mit 2 s Überlappung.
     * Schneidet `source_16k.wav` extrem schnell (ohne Re-Encoding!) per Python-`wave`-Modul in `chunk_000.wav`, `chunk_001.wav`, …! *(Vorteil: nur 1× `ffmpeg`-Aufruf zum Konvertieren + 1× `silencedetect`, das Schneiden selbst dauert Millisekunden in reinem Python!)*
* **Pfad B — ohne `ffmpeg` (`wave`-Fallback):**
  * Prüft bei `.wav`-Dateien via `wave.open(...)`, ob es sich um PCM-WAV handelt (16 kHz Mono ideal; bei anderer Rate/Kanälen klare Warnung, dass `ffmpeg` benötigt wird, bzw. sauberes Chunking für `16 kHz Mono 16-bit PCM`).
  * Schneidet direkt über `wave` in `chunk_NNN.wav` mit 2 s Überlappung.

### 2.4 Transkriptions-Worker (`TranscriptionWorker(QThread)`)
* Läuft asynchron im Hintergrund, damit die gesamte SchreibmaschinePY-Oberfläche bedienbar bleibt.
* Pro Chunk `(idx, start_sec, end_sec, wav_path)`:
  * Baut Argumentliste für `whisper-cli.exe`:
    * `-m <model_path>`, `-f <wav_path>`, `-l <lang>`, `-t <threads>`, `--no-prints` / `-nt` (falls ohne Zeitstempel), optional `--prompt <prompt_text>`.
    * Schreibt Ausgabe über `-otxt -of <chunk_out_base>` (oder `-osrt` bei Zeitstempeln), liest Ergebnis UTF-8-sicher aus `<chunk_out_base>.txt` (robuster auf Windows als `stdout`-Codepages!).
  * Hält Referenz auf den laufenden `subprocess.Popen` → bei Klick auf **Abbrechen** oder `on_unload` wird `proc.terminate()` (mit kurzem `kill()`-Fallback) sofort aufgerufen!
  * Bereinigt typische Whisper-Artefakte (`[BLANK_AUDIO]`, `[STILLE]`, `[SILENCE]` werden entfernt; `[INAUDIBLE]`, `[UNVERSTÄNDLICH]`, `(unverständlich)`, `[Musik]`, `[Lachen]` usw. je nach `unclear_mode` als `{=UNKLAR: …=}` [Standard], `{% UNKLAR: … %}` oder entfernt) und emittiert Signale:
    * `progress(current_idx, total_chunks, status_text)`
    * `chunk_ready(idx, start_sec, text)` → UI hängt Text sofort live an!
    * `finished_ok(summary_text)` / `failed(error_message)`.

### 2.5 Optionales Direkt-Diktat (Mikrofon via `PySide6.QtMultimedia`)
* Defensiv gekapselt (`try: from PySide6.QtMultimedia import ... except ImportError: ...`).
* Nutzt `QAudioSource` / `QMediaDevices.defaultAudioInput()` mit `QAudioFormat` (`16000 Hz`, `1 Kanal`, `Int16`) und schreibt direkt in eine temporäre PCM-`.wav`-Datei (`wave.open`)!
  * **Riesiger Vorteil von `QAudioSource` + `wave` statt `QMediaRecorder`:** garantiert exakt `16 kHz Mono 16-bit PCM WAV` ohne Codec-Zicken unter Windows — funktioniert also **sofort mit `whisper-cli.exe` sogar komplett ohne `ffmpeg`**!
  * **Sprachaktivierung (RMS-Pegel direkt auf Int16-Blöcken):**
    * Live-Pegelbalken (`levelChanged(float)`).
    * Option *„Stille überspringen“* (Standard an) mit ~0,3-s-Vorlauf-Ringpuffer (`collections.deque`) und ~0,8-s-Nachlauf gegen abgehackte Wortanfänge.
    * Manuelles `⏸ Pause / ▶ Weiter` sowie optionaler Auto-Stopp nach konfigurierbarer Stille-Dauer (z. B. 15 s).
* Nach Stopp wird die Aufnahme direkt als aktuelle Audio-Quelle geladen (bei vorhandenem `ffmpeg` greift beim Transkribieren auch hier der blitzschnelle Sprachfilter, ohne dass die Live-Aufnahme selbst verzögert wird).

### 2.6 Nicht-modales Transkript-Fenster & Übergabe (`DiktatDialog`)
* **Nicht-modal (`show()`), in `open_dialogs` registriert und via `ctx.on_unload(...)` sauber geschlossen** (inkl. Abbruch laufender Downloads, Transkriptionen und Mikrofon-Aufnahmen — Artikel 6).
* **Aufbau:**
  1. **Oben (Quelle & Status):** Dateipfad + *Datei wählen…* (Drag & Drop aktiv), **🎙 Aufnehmen**, kompakter Status-Chip für `whisper.cpp` / Modell / `ffmpeg` + Button *⚙ Einrichten / Modelle…*.
  2. **Optionen-Zeile:** Modell-Dropdown, Sprache (`Deutsch`, `Auto`, `Englisch`, `Französisch`), Stückgröße (`Auto ~75 s`, `Kurz ~45 s`, `Lang ~120 s`, `Am Stück`), Checkboxen `Absätze je Stück` & `Zeitstempel`, kompaktes Feld `Eigennamen / Kontext` + Button *Aus Lexikon* (liest Stichwörter aus `ctx.lexicon`, sofern vorhanden).
  3. **Aktions- & Fortschrittsleiste:** *▶ Transkribieren* / *■ Abbrechen* + `QProgressBar` + Statuslabel.
  4. **Mitte (Schlichtes Transkript-Fenster):** Reines `QPlainTextEdit` ohne Rechtschreibung/Highlighting/Thesaurus; darüber 4 kleine Helfer (*Zeilen glätten*, *Zeitstempel entfernen*, *Kopieren*, *Leeren*).
  5. **Unten (Übergabe ins Manuskript):**
     * **Am Cursor einfügen** (`ctx.insert_text(...)` — nutzt Markierung falls vorhanden, sonst gesamten Text).
     * **Als neues Kapitel…** (bei offenem `ctx.project`: fragt Titel per `QInputDialog`, ruft `project.add_file(slug + ".dj", is_note=False, title=title)` auf, hängt das Transkript an, aktualisiert Projektbaum und öffnet das Kapitel im Editor).
     * **In neue Datei** (ruft `ctx.window.new_file()` auf und setzt den Text ein).

---

## 3. Risiken & Gegenmaßnahmen

* **Große Downloads (500 MB – 1,5 GB) & RAM/Netzabbrüche:** Striktes Block-Streaming auf `.part`-Datei (256-KB-Puffer), `cancel_event`, atomares `os.replace`, keine Datei im RAM gepuffert.
* **Veränderte GitHub-/HuggingFace-URLs in der Zukunft:** Alle URLs sind im Einrichtungsdialog einsehbar, frei editierbar und per *Standard wiederherstellen* rücksetzbar (wie Spec 012) — plus manuelle Dateiauswahl für lokal besorgte Binaries/Modelle.
* **Windows-Codepages bei `whisper-cli.exe`:** Ausgabe wird über `-otxt -of <temp_base>` in eine UTF-8-Datei geschrieben statt nur über `stdout`, damit Umlaute (`äöüß`) garantiert sauber ankommen.
* **Zombie-Prozesse beim Schließen oder Plugin-Reload:** `closeEvent` und `ctx.on_unload` stoppen aktive Aufnahme, setzen `cancel_event`, terminieren laufende `Popen`-Prozesse und schließen den Dialog sauber.
* **Fehlendes `QtMultimedia` oder Mikrofon im Headless-/Test- oder Minimal-Umfeld:** Defensiver Import-Guard und `defaultAudioInput().isNull()`-Prüfung stellen sicher, dass das Plugin und der Datei-Import immer stabil laufen.
