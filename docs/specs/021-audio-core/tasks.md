# Tasks 021: Projektübergreifendes Rust-Audiomodul `audio-core` & CPU-Optimierung für Offline-Diktat

## Etappe 1 — Rust-Crate `audio-core` (`speech` + `synth`) & Diktat-Optimierung (`plugins/diktat_transkription.py` v1.2)

### 1.1 Crate-Grundgerüst, Lizenzen & DSP-Kern (`rust/audio-core/`)
- [x] `rust/audio-core/` mit `Cargo.toml` (`pyo3` mit `abi3-py310`, Features `default = ["speech", "synth"]`, `speech` mit patentfreien `symphonia`-Codecs `mp3, ogg, vorbis, flac, wav, pcm` — ohne `aac`/`isomp4` — plus `rubato` & `nnnoiseless`, `synth = []`), `pyproject.toml` (`maturin`) und `src/lib.rs` (`capabilities()`) anlegen.
- [x] `src/dsp.rs` umsetzen: DC-Blocker, Biquad-Bandpass (80 Hz / 7.600 Hz), weiches Noise Gate (`-42 dB`, Attack ~5 ms / Release ~80 ms), AGC mit Max-Gain-Cap (+14 dB) & Mindest-RMS-Schwelle (-45 dBFS) sowie `tanh`-Soft-Limiter.
- [x] `src/speech.rs` umsetzen (mit GIL-Freigabe): `clean_pcm16()`, Single-Pass-Streaming-`prepare_wav_and_silences()` (inkl. `"soft"`, `"strong"` via `nnnoiseless` 16→48→16 kHz, 20-ms-RMS-Pausenerkennung, `trim_long_silence`) und `detect_wav_silences()`.
- [x] `src/synth.rs` umsetzen (mit GIL-Freigabe): `generate_key_variations()` (deterministisch per `seed`, Pitch-Jitter, Tiefpass- & Pegel-Nuance) und `generate_ambience()` (6 Presets: `rain`, `fireplace`, `scifi_hum`, `clock_room`, `clockwork_steam`, `soft_room`, nahtloser 2-s-Crossfade-Stereo-Loop).
- [x] Feature-Unabhängigkeit & Rust-Tests prüfen: `cargo test`, `cargo check --no-default-features --features synth` und `cargo check --no-default-features --features speech`.
- [x] `THIRD_PARTY_LICENSES.txt` modular im Repo-Root anlegen (`## audio_core` mit Lizenztexten/Hinweisen für `pyo3`, `hound`, `rubato`, `nnnoiseless` und `symphonia` inkl. MPL-2.0 & Quellcode-Link) und transitive Crates per `cargo license` / `cargo metadata` gegenchecken.

### 1.2 Diktat-Plugin v1.2 (`plugins/diktat_transkription.py`)
- [x] Optionale `audio_core`-Einbindung (`try/except ImportError`) + Statusanzeige im Einrichtungsdialog und in der Statuszeile (`Audio-Engine: ✓ (Rust / audio_core)` bzw. `FFmpeg (Fallback)`) umsetzen.
- [x] Globale physische Thread-Berechnung `default_whisper_threads()` (`max(2, min(8, (os.cpu_count() or 4) // 2))`) in `LiveDiktatWorker` und `TranscriptionWorker` nutzen.
- [x] Live-Diktat (Stufe 1) optimieren: `_WhisperLocalServer` um `beam_size`, `best_of`, `audio_ctx` (inkl. `-ac 512` & defensivem Fallback) sowie `temperature_inc=0.0` erweitern; `live_pause_sec` auf `0.50` senken, `live_max_utt_sec` inkl. Pre-Roll <= `9.5 s` absichern; `ggml-base-q5_1.bin` im Katalog ergänzen (`pick_fast_live_model()` bleibt kompatibel zu `ggml-base.bin`).
- [x] Live-Filterung ohne Doppel-Filterung umsetzen: `_MicRecorder._flush_live_utterance()` schreibt `raw_pcm` unverändert in `session_full.wav` und filtert den Live-Satz per `audio_core.clean_pcm16()` vor dem Senden an `whisper-server.exe`.
- [x] Datei-Import & Quality-Pass (Stufe 2) optimieren: `prepare_audio_chunks()` nutzt `audio_core.prepare_wav_and_silences()` für patentfreie Formate (`.wav`, `.mp3`, `.ogg`, `.flac`) mit automatischem FFmpeg-Fallback bei `.m4a`/`.aac`/`.opus`/Opus-in-`.ogg`/Video; Quality-Pass nutzt `detect_wav_silences()` bzw. Single-Pass-Filter auf `session_full.wav`.
- [x] `TranscriptionWorker` erweitern: `-bs 2 -bo 1 --temperature-inc 0.0`, warmer `_WhisperLocalServer` bei Multi-Chunk (`len(chunks) > 1` und `include_timestamps=False`), Prompt-Kontextweiterreichung (~120 Zeichen ohne Djot-Marker), `dedupe_overlap(prev_text, next_text)` sowie sauber gekapselte Postprocessing-Stufe (vor Djot-Markern, vorbereitet für künftiges `ctx.get_service("text_core")`).

### 1.3 Build-Anbindung & Tests für Etappe 1
- [x] `build.ps1` und `installer.iss` erweitern: `audio_core` optional per `--include-package=audio_core` in Nuitka aufnehmen und `THIRD_PARTY_LICENSES.txt` in Setup & Portable-ZIP bündeln.
- [x] `tests/test_spec021_audio_core.py` anlegen: Tests für `audio_core` (`capabilities`, `clean_pcm16` inkl. AGC-Schutz, `prepare_wav_and_silences`, `detect_wav_silences`, `generate_key_variations`, `generate_ambience` < 50 ms) sowie Diktat-v1.2-Tests (Fallback bei fehlendem `audio_core`, Opus/M4A-Fallback, `dedupe_overlap`, Thread-Berechnung, Warm-Server-Routing, keine Doppel-Filterung).
- [x] Praxis-Abnahme Etappe 1: Live-Diktat und MP3/WAV-Import ohne FFmpeg auf normaler CPU testen (inkl. Prüfung von `-ac 512` gegen `whisper-server.exe` `b5907`).
- [x] Bonus Etappe 1: Waveform-Fortschritts- & Live-Wellenform-Widget (`_WaveformProgressWidget` + `compute_wav_waveform`) in `DiktatDialog` und `_LiveCaptionOverlay` integriert.

---

## Etappe 2 — Tipp-Variationen & prozedurale Ambience in `core/sound.py` (nach Abnahme Etappe 1)

- [x] `core/sound.py` optional an `audio_core` (`"synth" in capabilities()`) anbinden — mit vollständigem Fallback auf bestehende Basis-WAVs.
- [x] Deterministischen Cache unter `get_user_data_dir() / "cache" / "sounds"` (Portable-sicher) + `QSoundEffect`-Pool (6 Variationen, Round-Robin/Zufall ohne direkte Wiederholung) für Tippgeräusche implementieren.
- [x] Prozeduralen Ambience-Loop (`QSoundEffect` mit `Loop.Infinite`, separater Lautstärkeregler & Aus-Schalter) in `core/sound.py`, `core/themes.py` und UI integrieren — gekoppelt an *Atmosphäre-Effekte* und im Büro-Modus (`BriefmaschinePY`) komplett deaktiviert.
- [x] Tests in `tests/test_spec021_audio_core.py` um `core/sound.py` (Cache-Erzeugung, Pool-Rotation, Fallback ohne `audio_core`, Ruhe-/Büro-Deaktivierung) erweitern und Loop-Übergang unter Windows probehören.
