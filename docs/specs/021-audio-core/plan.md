# Plan 021: Projektübergreifendes Rust-Audiomodul `audio-core` & CPU-Optimierung für Offline-Diktat

* **Spec:** `docs/specs/021-audio-core/spec.md`
* **Ziel-Release:** v5.5.0
* **Architektur-Prinzip:** Neues, neutrales Rust/PyO3-Crate unter `rust/audio-core/` (`abi3-py310`, analog zu `djot_core`), komplett frei von Qt-, Whisper-, ONNX- oder App-Logik. Optionale Nutzung in `plugins/diktat_transkription.py` (Etappe 1) und `core/sound.py` (Etappe 2) mit 100 % Graceful Fallback.

---

## 1. Modul- & Datei-Übersicht

| Datei / Ordner | Aktion | Aufgabe |
| :--- | :--- | :--- |
| `rust/audio-core/Cargo.toml` | **Neu** | PyO3-Crate (`cdylib`, `abi3-py310`), Feature-Flags `default = ["speech", "synth"]`, `speech` (patentfreie `symphonia`-Codecs `mp3, ogg, vorbis, flac, wav, pcm` — **ohne `aac`/`isomp4`** — + `rubato` + `nnnoiseless`), `synth` (keine Zusatz-Crates) |
| `rust/audio-core/pyproject.toml` | **Neu** | `maturin`-Build-Konfiguration für Python-Modul `audio_core` |
| `rust/audio-core/src/lib.rs` | **Neu** | PyO3-Modulregistrierung (`capabilities()` + bedingte Registrierung von `speech`- und `synth`-Funktionen) |
| `rust/audio-core/src/dsp.rs` | **Neu** | Abhängigkeitsfreie DSP-Bausteine (DC-Blocker, Biquad-Filter 80 Hz / 7.6 kHz / Tiefpass, RMS-Pegel, weiches Noise Gate mit Attack/Release, AGC mit Max-Gain-Cap & Soft-Limiter) |
| `rust/audio-core/src/speech.rs` | **Neu** | Feature `speech`: `clean_pcm16`, Streaming-`prepare_wav_and_silences` (`symphonia` + `rubato` + `nnnoiseless` + `hound`), `detect_wav_silences` — alle mit GIL-Freigabe |
| `rust/audio-core/src/synth.rs` | **Neu** | Feature `synth`: `generate_key_variations` (Pitch-Jitter, leichter Tiefpass, Pegel-Nuance) und `generate_ambience` (6 Presets, 2-s-Crossfade-Loop, Stereo 44,1 kHz) — alle mit GIL-Freigabe |
| `plugins/diktat_transkription.py` | **Ändern (v1.2)** | Etappe 1: `audio_core`-Einbindung mit Fallback, Live-Optimierungen (`-ac 512`, `temperature_inc=0.0`, `live_pause_sec=0.50`, `ggml-base-q5_1.bin`, rohes `session_full.wav` + Live-`clean_pcm16`), Multi-Chunk-Warm-Server (`-bs 2 -bo 1`), Prompt-Kontextweiterreichung, `dedupe_overlap()`, physische Thread-Zahl, gekapselte Postprocessing-Stufe (vorbereitet für `text_core` T1), Statusanzeige |
| `core/sound.py` | **Ändern** | Etappe 2: Optionale `audio_core` (`synth`)-Anbindung, deterministischer Cache unter `get_user_data_dir() / "cache" / "sounds"`, `QSoundEffect`-Pool für Tipp-Variationen, Ambience-Loop (`Loop.Infinite`) mit Lautstärke & Aus-Schalter |
| `ui/view_panel.py` / `ui/main_window.py` / `core/settings.py` / `core/themes.py` | **Minimal erweitern (Etappe 2)** | Optionaler Ambience-Schalter & Lautstärkeregler (gekoppelt an *Atmosphäre-Effekte*, im Büro-Modus `BriefmaschinePY` deaktiviert) + Theme-Preset-Zuordnung |
| `THIRD_PARTY_LICENSES.txt` | **Neu** | Modular gegliederte Drittanbieter-Lizenzen (Abschnitt `## audio_core`: `pyo3`, `hound`, `rubato`, `nnnoiseless`, `symphonia` inkl. MPL-2.0 & Quellcode-Link; vorbereitet für spätere Module wie `text_core`) |
| `build.ps1` & `installer.iss` | **Ändern** | `audio_core` optional analog zu `taxolang` per `--include-package=audio_core` in Nuitka aufnehmen; `THIRD_PARTY_LICENSES.txt` in Setup (`installer.iss`) und Portable-ZIP bündeln |
| `tests/test_spec021_audio_core.py` | **Neu** | Python- & Integrations-Tests für `audio_core` (`capabilities`, `clean_pcm16`, `prepare_wav_and_silences`, `detect_wav_silences`, `generate_key_variations`, `generate_ambience`), Diktat-v1.2-Logik (`dedupe_overlap`, Opus/M4A-Fallback, Thread-Zahl, Warm-Server-Routing, keine Doppel-Filterung) und `core/sound.py`-Fallback |

---

## 2. Technische Details pro Baustein

### 2.1 Rust-Crate `rust/audio-core/`
* **Cargo-Konfiguration (`Cargo.toml`):**
  ```toml
  [package]
  name = "audio-core"
  version = "0.1.0"
  edition = "2021"
  license = "MIT"
  description = "Neutrales Audio-DSP- & Synthese-Modul (PyO3) für SchreibmaschinePY und Screenmaschine"

  [lib]
  name = "audio_core"
  crate-type = ["cdylib"]

  [features]
  default = ["speech", "synth"]
  speech = ["dep:symphonia", "dep:rubato", "dep:nnnoiseless"]
  synth = []

  [dependencies]
  pyo3 = { version = "0.30", features = ["extension-module", "abi3-py310"] }
  hound = "3.5"
  symphonia = { version = "0.5", default-features = false, features = ["mp3", "ogg", "vorbis", "flac", "wav", "pcm"], optional = true }
  rubato = { version = "0.16", optional = true }
  nnnoiseless = { version = "0.5", optional = true }
  ```
  *(Konkrete Minor-Versionen beim ersten `cargo check` gegen crates.io verifizieren; `symphonia` bewusst mit `default-features = false` und strikt ohne `aac`/`isomp4`!)*
* **GIL-Freigabe:** Alle rechenintensiven PyO3-Funktionen nutzen `py.allow_threads(|| ...)` (bzw. `py.detach(...)` je nach PyO3-Version), damit die PySide6-GUI niemals blockiert.
* **Speichersicherheit & Streaming (`prepare_wav_and_silences`):**
  * Dekodiert Paket für Paket aus `symphonia`, mischt Multi-Channel-Frames direkt auf `f32` Mono herunter, schiebt Blöcke durch `rubato` (falls Quell-Samplerate != 16.000 Hz), führt den DSP-Filter (und bei `"strong"` zusätzlich `nnnoiseless` über 16 kHz → 48 kHz → 16 kHz in 480-Sample-Frames) aus, ermittelt parallel in 20-ms-Fenstern (320 Samples) den RMS-Pegel für die Pausenerkennung und streamt die `i16`-Samples direkt via `hound::WavWriter` auf Platte.
  * Option `trim_long_silence=True`: Ring-/Zustandsautomat hält beim Schreiben Stille-Blöcke > 1,5 s auf max. 0,4 s (nur sinnvoll bei `include_timestamps=False`).
* **AGC-Sicherheit in `dsp.rs`:**
  * DC-Blocker (`y[n] = x[n] - x[n-1] + 0.995 * y[n-1]`) → Biquad Highpass 80 Hz → Biquad Lowpass 7.600 Hz.
  * Weiches Noise Gate: Threshold `-42 dB`, Attack ~5 ms, Release ~80 ms, sanfte Absenkung (z. B. -18 dB Floor statt hartem Stummschalten, klingt natürlicher für Whisper).
  * AGC / Soft-Limiter: Ziel-RMS ca. `-20 dBFS`, **Max-Gain-Cap `+14 dB`**, aktiv erst ab Block-RMS > `-45 dBFS`, dahinter sanfter `tanh`-Soft-Limiter gegen Clipping.

### 2.2 Integration in `plugins/diktat_transkription.py` (Etappe 1)
* **Optionale Modul-Erkennung:**
  ```python
  try:
      import audio_core as _audio_core
  except ImportError:
      _audio_core = None
  ```
  Hilfsfunktion `_has_audio_core_speech() -> bool`: prüft `_audio_core is not None and "speech" in _audio_core.capabilities()`.
* **Patentfreie Endungsliste für `audio_core`:** `_AUDIO_CORE_EXTS = (".wav", ".mp3", ".ogg", ".flac")`.
  In `prepare_audio_chunks()`:
  1. Wenn `_has_audio_core_speech()` und `src.suffix.lower() in _AUDIO_CORE_EXTS`:
     Aufruf `audio_core.prepare_wav_and_silences(...)` in `try/except Exception`.
  2. Schlägt `audio_core` fehl (z. B. Opus in `.ogg` oder beschädigter Header) oder liegt ein anderes Format vor (`.m4a`, `.aac`, `.opus`, `.mp4`, `.mkv`, `.webm`, `.wma`):
     automatischer Weiterfall auf den bestehenden `ffmpeg`-Pfad (bzw. `wave`-Pfad für 16-kHz-WAV).
* **Live-Diktat & keine Doppel-Filterung:**
  * `_MicRecorder` erhält optionales Feld `audio_filter: str = "soft"` (Default aus Plugin-Konfig).
  * In `_flush_live_utterance()`:
    1. `raw_pcm` wird **unverändert (roh)** in `self._wav` (`session_full.wav`) geschrieben.
    2. Für den Live-Satz an `whisper-server.exe` wird bei `_has_audio_core_speech()` und `self.audio_filter != "off"` `live_pcm = _audio_core.clean_pcm16(raw_pcm, mode=self.audio_filter, sample_rate=16000)` erzeugt.
  * `self.live_pause_sec = 0.50`, `self.live_max_utt_sec = 9.0` (inkl. 0,3 s Pre-Roll sicher < 9,5 s und unterhalb von `-ac 512` ≈ 10,24 s).
* **`_WhisperLocalServer` parametrisierbar machen:**
  * Neue Konstruktor-Parameter: `beam_size: int = 1`, `best_of: int = 1`, `audio_ctx: int = 0`.
  * Wenn `audio_ctx > 0`: `cmd.extend(["-ac", str(audio_ctx)])` — beim Start defensiv testen; falls der Server direkt mit „unknown argument: -ac“ abbricht, einmaliger automatischer Neustart ohne `-ac` (Kompatibilität zu fremden/älteren Builds).
  * `transcribe_wav_bytes()` sendet zusätzlich `"temperature_inc": "0.0"`.
* **Quality-Pass & Multi-Chunk (`TranscriptionWorker`):**
  * Standard-Flags für `whisper-cli.exe`: `-bs 2`, `-bo 1`, `--temperature-inc 0.0`.
  * Bei `len(chunks) > 1`, `not self.include_timestamps` und vorhandenem `whisper-server.exe`: einmaliger Start von `_WhisperLocalServer(..., beam_size=2, best_of=1, audio_ctx=0)` für alle Chunks; sauberer Abbruch über `cancel()` stoppt auch den Server.
  * Kontextweiterreichung: nach jedem Chunk werden die letzten ~120 Zeichen des bereinigten Textes (ohne Djot-Marker) an den Basis-Prompt (`prompt_text`) für den Folge-Chunk angehängt.
  * `dedupe_overlap(prev_text: str, next_text: str) -> str`: prüft bei überlappenden Chunks (2-s-Overlap) die letzten 2–6 Wörter von `prev_text` gegen die ersten 2–6 Wörter von `next_text` (case-/satzzeichen-tolerant) und entfernt doppelte Nahtstellen.
  * **Gekapselte Nachbereitung (Vorbereitung für `text_core` T1):** `postprocess_transcript_text(raw_text, *, unclear_mode, punctuation_fn=None)` führt optionale Zeichensetzungs-Glättung **vor** dem Erzeugen von Djot-Markern aus; spätere Anbindung über `ctx.get_service("text_core")` benötigt dann nur noch 3 Zeilen ohne Querverbindung.
* **Modell-Katalog & Threads:**
  * `model_base` nutzt `ggml-base-q5_1.bin` (~60 MB, MIT, HuggingFace `ggerganov/whisper.cpp`), `pick_fast_live_model()` bevorzugt `base-q5` → `base` → `tiny` → `small`.
  * Zentrale Hilfsfunktion `default_whisper_threads() -> int`: `return max(2, min(8, (os.cpu_count() or 4) // 2))`.

### 2.3 Integration in `core/sound.py` (Etappe 2)
* **Cache-Verzeichnis (Artikel 4):** `get_user_data_dir() / "cache" / "sounds"` (funktioniert automatisch im Standard- und Portable-Modus).
* **Tipp-Variationen:** Hash/Mtime + Dateiname der Basis-WAV dient als Cache-Schlüssel (`<stem>_v0.wav` .. `<stem>_v5.wav`). Pool aus 6 `QSoundEffect`-Instanzen verhindert das Abschneiden schneller Tastenanschläge; Auswahl per zufälliger Rotation ohne unmittelbare Wiederholung.
* **Ambience-Loop:** Theme-Feld `sound_ambience: str = ""` (z. B. `"rain"`, `"fireplace"`, `"scifi_hum"`, `"clock_room"`, `"clockwork_steam"`, `"soft_room"`). Generierung on-demand als `ambience_<preset>.wav` im Cache; separater `QSoundEffect` mit `QSoundEffect.Loop.Infinite`, eigener Lautstärke und Aus-Schalter.
* **Ruhe- & Büro-Disziplin:** Wird *Atmosphäre-Effekte* deaktiviert oder läuft `app_mode == "office"` (`BriefmaschinePY`), bleibt Ambience vollständig aus und gestoppt.

### 2.4 Build, Nuitka & Lizenzen
* **Lokaler Entwicklungstest:** `maturin develop --release` in `rust/audio-core/` (installiert `audio_core` in die `uv`-Umgebung).
* **Screenmaschine-Mini-Build:** `maturin build --release --no-default-features --features synth`.
* **Nuitka-Einbindung (`build.ps1`):** Analog zu `taxolang`:
  ```powershell
  uv run --no-sync python -c "import audio_core" 2>$null
  if ($LASTEXITCODE -eq 0) {
      $nuitkaArgs += "--include-package=audio_core"
  }
  ```
* **Installer & Portable (`installer.iss` & `build.ps1`):** `THIRD_PARTY_LICENSES.txt` explizit mit ausliefern.

---

## 3. Risiken & Gegenmaßnahmen

| Risiko | Gegenmaßnahme |
| :--- | :--- |
| `whisper-server.exe` (`b5907`) kennt `-ac` oder `temperature_inc` anders als erwartet | Vor dem Verdrahten gegen das lokale `b5907`-Binary testen; defensiven Fallback bei Startfehler einbauen |
| `symphonia` v0.5 liefert bei WhatsApp-`.ogg` (Opus) einen Fehler | In `prepare_audio_chunks()` jede Decoder-Exception abfangen und sauber auf FFmpeg zurückfallen + Unit-Test dafür |
| AGC zieht stille Live-Schnipsel hoch → Whisper-Halluzinationen | Fester Max-Gain-Cap (+14 dB) + Mindest-RMS-Schwelle (-45 dBFS) in `dsp.rs` |
| `QSoundEffect` macht unter Windows beim Loop-Wechsel einen winzigen Klick | Nach Etappe 2 explizit unter Windows probehören; bei Bedarf Loop-Länge / Crossfade-Kurve nachjustieren |
| Transitive Rust-Abhängigkeiten mit unerwarteter Lizenz | Vor Release einmalig `cargo license` / `cargo metadata` prüfen |
