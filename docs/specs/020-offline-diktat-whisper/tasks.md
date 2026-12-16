# Tasks 020: Offline-Diktat & Audio-Transkription (`whisper.cpp`-Plugin)

## Etappe 1 — Grundlagen, Streaming-Downloader & Audio-Chunking (`plugins/diktat_transkription.py`)
- [x] Plugin-Grundgerüst `plugins/diktat_transkription.py` (`PLUGIN_META`, Kategorie *Audio & Sprache*, Pfadauflösung unter `ctx.data_dir` für `bin/` und `models/`, Konfigurations-Defaults) anlegen.
- [x] Arbeitsspeicherschonenden Streaming-Downloader (`_stream_download_file` mit `*.part`, 256-KB-Blöcken, laufendem SHA-256, HTML-Fehlererkennung, Abbruch & atomarem `os.replace`) sowie Zip-Slip-sicheres `_extract_whisper_zip` umsetzen.
- [x] Kuratierten MIT-Katalog (`whisper-bin-x64.zip` + `base`, `small`, `large-v3-turbo-q5_0`, `medium`) inkl. frei änderbarer URLs und manuellem Datei-Import hinterlegen.
- [x] Audio-Chunking implementieren: `ffmpeg`-Erkennung, 3-stufiger Sprachfilter (`soft`/`strong`/`off`), Konvertierung nach `16 kHz Mono PCM WAV`, `silencedetect`-Pausenerkennung, `compute_chunk_ranges()` (mit Überlappungs-Fallback), schnelles Python-`wave`-Schneiden in `tempfile.TemporaryDirectory` sowie `wave`-Fallback für reine WAV-Dateien ohne `ffmpeg`.

## Etappe 2 — `whisper.cpp`-Runner, Textbereinigung & Transkript-Fenster
- [x] `TranscriptionWorker(QThread)` implementieren: stückweise Ausführung von `whisper-cli.exe` (UTF-8-Ausgabe via `-otxt -of`, `--prompt` für Eigennamen, `CREATE_NO_WINDOW`, sauberer Prozess-Abbruch via `terminate()`/`kill()`), Live-Signale (`progress`, `chunk_ready`) und garantierte Bereinigung der Temp-Dateien.
- [x] Hilfsfunktionen zur schlichten Textbereinigung (`clean_whisper_text` inkl. Unklar-Marker `{=UNKLAR: …=}` / `{% UNKLAR: … %}` / Entfernen, `strip_timestamps`, `smooth_paragraphs`, `extract_lexicon_prompt_words`) umsetzen.
- [x] Einrichtungsdialog (`_WhisperSetupDialog`) für 1-Klick-Download von `whisper.cpp` und Modellen (inkl. MIT-Lizenzhinweis, Fortschrittsbalken, Abbrechen, änderbaren URLs & manuellen Pfaden) bauen.
- [x] Nicht-modales Hauptfenster (`DiktatDialog`) bauen: Datei-Import (inkl. Drag & Drop), Sprach-/Modell-/Chunk-Auswahl, Eigennamen-Feld (*Aus Lexikon*), Start/Abbrechen, Fortschritt, schlichtes `QPlainTextEdit` ohne Lektorats-Ballast, kleine Text-Helfer und Übergabe-Buttons (*Am Cursor einfügen*, *Als neues Kapitel…*, *In neue Datei*).

## Etappe 3 — Optionales Mikrofon-Diktat, Plugin-Registrierung & Helfer-Skript
- [x] Optionalen Mikrofon-Rekorder (`PySide6.QtMultimedia.QAudioSource` → direkt `16 kHz Mono 16-bit PCM WAV` in Temp-Datei, inkl. RMS-Pegelbalken, Sprachaktivierung mit Vor-/Nachlauf-Ringpuffer, Pause/Weiter und optionalem Auto-Stopp bei Stille) integrieren.
- [x] Plugin-Registrierung (`register(ctx)`): Befehl (`Strg+Alt+T`), Panel-Button, Kontextmenü sowie striktes `ctx.on_unload(...)`-Cleanup (schließt Fenster, stoppt Aufnahme/Download/Subprozesse, löscht Temp-Ordner).
- [x] `Zusatzprogramme_installieren.cmd` optional um `[5/5] FFmpeg` (`Gyan.FFmpeg`) erweitern.

## Etappe 4 — Tests, Nuitka-Check & Praxis-Abnahme
- [x] `tests/test_spec020_diktat_transkription.py` anlegen: Tests für Streaming-Download (inkl. Abbruch, SHA-256-Fehler & Zip-Slip), `compute_chunk_ranges` & `wave`-Chunking, Textbereinigung & Lexikon-Prompt, gemockten `whisper-cli`-Worker (Live-Ausgabe & Abbruch), Dialog-Übergabe (Cursor / Neues Kapitel / Neue Datei) sowie `on_unload`-Cleanup.
- [x] Testsuite ausführen (`uv run pytest`) und prüfen, dass `build.ps1` / Nuitka-Konfiguration keine fehlenden Module meldet (`PySide6.QtMultimedia` bereits über `core/sound.py` & `--include-qt-plugins=multimedia` abgedeckt).
- [x] Manueller Praxis-Test in SchreibmaschinePY: `whisper.cpp` + MIT-Modell per 1-Klick herunterladen, MP3/WAV-Aufnahme stückweise live transkribieren, Text ins Manuskript / neues Kapitel übernehmen, optional Mikrofon-Test, Plugin deaktivieren/neu laden.
