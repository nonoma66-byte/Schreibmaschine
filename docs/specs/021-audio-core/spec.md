# Spec 021: Projektübergreifendes Rust-Audiomodul `audio-core` (`speech` + `synth`) & CPU-Optimierung für Offline-Diktat

* **Status:** Festgezogen (bereit zur Umsetzung in 2 Etappen)
* **Ziel-Release:** v5.5.0
* **Bezug:** Spec 020 (`docs/specs/020-offline-diktat-whisper/`) / GitHub-Issue `#6` (*Offline-Diktat / Whisper*)
* **Ökosystem:** Wiederverwendbar für **SchreibmaschinePY**, **BriefmaschinePY** und **Screenmaschine** (einheitliche Rust/PyO3-Konvention unter `rust/`, kompatibel mit künftigen optionalen Modulen wie `text_core`)
* **Verfassungs-Bezug:** Artikel 2 (100 % offline), Artikel 3 (schlanker Nuitka-Kern, winziges optionales Rust-DSP-Modul mit vollständigem Graceful Fallback, kein ML-/ONNX-Ballast), Artikel 4 (Cache & Nutzerdaten strikt unter `get_user_data_dir()` bzw. Portable-Ordner), Artikel 5 & 6 (lose Kopplung, Schutz von Djot-Markern), Artikel 8 (strikte Lizenz- & Patent-Disziplin, `THIRD_PARTY_LICENSES.txt`), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

1. **Ein neutraler Audio-Baustein für das gesamte Ökosystem:**
   `audio-core` bleibt strikt frei von Whisper-, Qt-, ONNX- oder Schreibmaschine-Logik. Dadurch lässt sich dasselbe Rust-Crate sowohl in **SchreibmaschinePY** (Diktat-Aufbereitung, lebendige Tipp-Variationen, Genre-Ambience) als auch in der **Screenmaschine** (Kiosk-/Ausstellungs-Ambience, UI-Interaktionsklänge, optionale spätere Sprachfunktionen) einsetzen.
2. **Flexible Binary-Größe über Cargo Feature Flags:**
   Die Trennung in `speech` (Dekodierung patentfreier Audioformate, Resampling, Sprach-DSP, RNNoise) und `synth` (Tipp-Variationen, prozedurale Ambience) erlaubt es, für SchreibmaschinePY beide Features in einer `.pyd` zu bündeln und für leichtgewichtige Builds (z. B. Screenmaschine ohne Diktat) ein winziges Mini-Binary nur mit `synth` (~350–500 KB) zu kompilieren.
3. **FFmpeg für Standard-Audioformate überflüssig machen & CPU-Latenz drastisch senken:**
   Im Diktat-Plugin übernimmt `audio_core` Dekodierung patentfreier Formate (`.wav`, `.mp3`, `.flac`, `.ogg`/Vorbis), 16-kHz-Resampling, Sprachfilterung und Single-Pass-Pausenerkennung direkt im RAM. Gleichzeitig werden Live-Diktat (Stufe 1) und Quality-Pass (Stufe 2) konsequent auf normale CPUs ohne NVIDIA-GPU optimiert.
4. **Blütenweiße Patent- & Lizenzhygiene (bewusst ohne AAC):**
   Um keinerlei Patent-Grauzone (Via-LA-Patentpool für AAC) in eigene Binaries oder Installer zu ziehen, verzichtet `audio-core` bewusst auf `aac`/`isomp4` in `symphonia`. Nutzer, die `.m4a`-, `.aac`-, `.opus`- (inkl. WhatsApp-Opus-in-`.ogg`) oder Video-Dateien importieren, werden transparent über den bestehenden **FFmpeg-Fallback** bedient oder transkodieren die Datei vorab.
5. **Lebendige Tippgeräusche & lizenzfreie Ambience ohne Datenballast:**
   Statt 20+ MB fertiger Audio-Dateien im Installer erzeugt `audio_core` organische Tasten-Variationen und nahtlose 25-Sekunden-Ambience-Loops in wenigen Millisekunden direkt per DSP und cacht sie im beschreibbaren Nutzerordner.

---

## 2. Abgrenzung & Nicht-Ziele

* **Kein AAC-/Patent-Codec im eigenen Binary:** `symphonia` wird ausschließlich mit patentfreien Codecs (`mp3`, `ogg`, `vorbis`, `flac`, `wav`, `pcm`) gebaut.
* **Kein Opus-Decoder in `audio-core` v1:** `.opus` und Opus-Streams innerhalb von `.ogg`-Containern fallen sauber auf den FFmpeg-Fallback zurück.
* **Strikt getrennt von `text_core` / ONNX:** `audio-core` bindet niemals `ort` / ONNX Runtime oder ML-Sprachmodelle ein. Die spätere Synergie mit einem optionalen `text_core`-Plugin (T1 Komma-Glättung für Rohtranskripte) erfolgt ausschließlich lose gekoppelt über `ctx.get_service("text_core")`.
* **Kein Zwang zur Rust-Extension:** Fehlt `audio_core*.pyd` oder ein Feature, laufen sowohl `plugins/diktat_transkription.py` als auch `core/sound.py` still und fehlerfrei über den bestehenden Python-/FFmpeg-Pfad weiter.

---

## 3. User Stories

* **US-1 (Diktat-Import ohne FFmpeg für offene Formate):** Als Autor möchte ich `.wav`-, `.mp3`-, `.flac`- und `.ogg`-(Vorbis)-Aufnahmen direkt ohne installiertes FFmpeg importieren, filtern, an Sprechpausen stückeln und transkribieren können.
* **US-2 (Transparenter Fallback für Spezialformate):** Wenn ich eine `.m4a`-, `.aac`-, WhatsApp-`.opus`/`.ogg`- oder Videodatei importiere, greift automatisch FFmpeg (falls vorhanden) oder ich erhalte einen klaren, hilfreichen Hinweis.
* **US-3 (Flüssiges CPU-Live-Diktat):** Als Autor auf einem normalen 4-Kern-Laptop ohne NVIDIA-GPU möchte ich beim Live-Diktat deutlich schnellere Satz-Ausgabe, weniger Hänger und saubere Stimmen ohne Hintergrundbrummen erleben.
* **US-4 (Schneller, nahtloser Quality-Pass & Datei-Transkript):** Bei längeren Aufnahmen sollen Abschnitte ohne wiederholtes Modell-Nachladen verarbeitet werden, Eigennamen über Abschnittsgrenzen stabil bleiben und bei erzwungener Überlappung keine doppelten Wortgruppen entstehen.
* **US-5 (Lebendige Schreibmaschine & optionale Ambience):** Als Autor möchte ich organische, abwechslungsreiche Tastenanschläge (ohne „Maschinengewehr-Effekt“) und auf Wunsch dezente, knackfreie Theme-Ambience — im Büro-Modus (`BriefmaschinePY`) und bei deaktivierten *Atmosphäre-Effekten* bleibt alles absolut still.
* **US-6 (Volle Lizenz- und Rechtssicherheit):** Als Entwickler wie Nutzer möchte ich klare Drittanbieter-Lizenznachweise (`THIRD_PARTY_LICENSES.txt`) und keine patentbelasteten Codecs im ausgelieferten Paket.

---

## 4. Funktionale Anforderungen (Was?)

### 4.1 Allgemeine API (`audio_core`, immer aktiv)
* **`capabilities() -> list[str]`**
  Liefert die einkompilierten Cargo-Features zurück (z. B. `["speech", "synth"]` oder `["synth"]`), damit Python-Module gezielt prüfen können, welche Funktionen verfügbar sind.

### 4.2 Feature `speech` — Sprach-DSP, patentfreie Dekodierung & Pausenerkennung

#### Filterstufen (`mode`)
* **`"off"` (Roh-Audio):** Nur Dekodierung/Resampling auf 16 kHz Mono Int16 PCM + optionale Pausenerkennung.
* **`"soft"` (Standard für Mikrofon & saubere Aufnahmen):**
  1. DC-Offset-Entfernung & Biquad-Bandpass (**80 Hz Hochpass**, **7.600 Hz Tiefpass**).
  2. **Weiches Noise Gate** (Default `-42 dB`) mit sanfter Attack- (~5 ms) und Release-Rampe (~80 ms) gegen Klick-Artefakte.
  3. **Sanfte Pegel-Normalisierung (AGC / Soft-Limiter) mit Schutzdeckel:** Hebt leise Sprecher/Laptop-Mikros auf Ziel-RMS an, begrenzt die maximale Verstärkung jedoch (z. B. max. +12 bis +15 dB) und greift erst oberhalb eines Mindest-RMS (~`-45 dB`), damit leise Atemgeräusche oder Raumrauschen nicht hochgezogen werden und Whisper nicht halluziniert.
* **`"strong"` (verrauschte Umgebung / Sitzungssaal / PC-Lüfter):**
  * Alles aus `"soft"` **plus** neuronale Rauschunterdrückung über `nnnoiseless` (internes Resampling 16 kHz → 48 kHz → 16 kHz in 10-ms-Frames).

#### Python-API (`speech`)
1. **`clean_pcm16(pcm_bytes: bytes, mode: str = "soft", sample_rate: int = 16000) -> bytes`**
   * Verarbeitet rohe 16-Bit-Signed-Little-Endian-Mono-PCM-Bytes direkt im RAM (< 1 ms bei `"soft"`).
   * Gibt den Python-GIL während der Verarbeitung frei.
2. **`prepare_wav_and_silences(in_path: str, out_wav_path: str, mode: str = "soft", silence_db: float = -35.0, min_silence_sec: float = 0.45, trim_long_silence: bool = False) -> tuple[float, list[float]]`**
   * **Single-Pass-Streaming** (RAM-schonend auch für mehrstündige Sitzungen): dekodiert blockweise via `symphonia` (`mp3`, `ogg`, `vorbis`, `flac`, `wav`, `pcm`), mischt auf Mono, resampelt via `rubato` auf 16 kHz, filtert nach `mode`, schreibt `out_wav_path` und sammelt in 20-ms-RMS-Fenstern alle Sprechpausen (`< silence_db` für `>= min_silence_sec`) als Mittelpunkte in Sekunden.
   * Optional (`trim_long_silence=True`, nur ohne Zeitstempel): kürzt überlange Stille-Blöcke (> 1,5 s) beim Schreiben auf 0,4 s.
   * Meldet nicht unterstützte Codecs (z. B. Opus in `.ogg`, AAC in `.m4a`) mit klarer Exception zurück, sodass der Aufrufer nahtlos auf FFmpeg zurückfallen kann.
3. **`detect_wav_silences(wav_path: str, silence_db: float = -35.0, min_silence_sec: float = 0.45) -> tuple[float, list[float]]`**
   * Analysiert eine bestehende 16-kHz-WAV (z. B. `session_full.wav` im Quality-Pass) ohne Re-Encoding und liefert `(duration_sec, silence_midpoints_sec)`.

### 4.3 Feature `synth` — Tipp-Variationen & prozedurale Ambience

#### Python-API (`synth`)
1. **`generate_key_variations(in_wav_path: str, out_dir: str, count: int = 6, pitch_jitter: float = 0.03, seed: int = 42) -> list[str]`**
   * Liest eine Basis-Tipp-WAV (z. B. `historiker_key.wav`) ein und erzeugt `count` subtile Variationen mit minimaler Tonhöhen-Abweichung (`±pitch_jitter`), leicht variiertem Tiefpassfilter und winziger Pegel-Nuance.
   * Schreibt die Dateien deterministisch (`seed`) in `out_dir` und gibt die erzeugten Dateipfade zurück.
2. **`generate_ambience(preset: str, out_wav_path: str, duration_sec: float = 25.0, sample_rate: int = 44100, seed: int = 42) -> None`**
   * Erzeugt eine **nahtlose Stereo-Loop-WAV** (intern ca. 2 Sekunden länger gerechnet und per weichem Crossfade in den Anfang überblendet, sodass beim Loopen kein Knacken entsteht).
   * **Start-Presets:**
     * `"rain"` (*Krimi / Noir*): gefiltertes Rosa-/Braunrauschen + zufällige, weiche Tropfen-Impulse.
     * `"fireplace"` (*Weihnachten / Kaminzimmer*): tiefes, langsam moduliertes Braunrauschen + unregelmäßige Knister-/Knack-Impulse.
     * `"scifi_hum"` (*Sci-Fi*): tiefe Sinus-/Dreieck-Drones (~55 Hz + Obertöne) mit langsamer LFO-Modulation.
     * `"clock_room"` (*Der Historiker*): trockener Doppel-Impuls (Tick/Tack) im Sekundentakt + minimaler Room-Tone.
     * `"clockwork_steam"` (*Fantasy / Steampunk*): metallisches Pendel-Ticken + sporadisches Bandpass-Zischen.
     * `"soft_room"` (*optional / Screenmaschine-Kiosk*): kaum hörbare, warme Raumruhe ohne rhythmische Impulse.

### 4.4 Integration in `plugins/diktat_transkription.py` (Etappe 1 — Priorität)

#### A. Live-Diktat (Stufe 1)
* **Gekürzter Audio-Kontext:** `_WhisperLocalServer.start()` startet im Live-Modus mit `-ac 512` (~10,24 s Kontext statt 30 s — inkl. defensivem Fallback ohne `-ac`, falls eine fremde/ältere `whisper-server.exe` das Flag nicht kennt); `live_max_utt_sec` im `_MicRecorder` bleibt inklusive Vorlauf-Puffer auf max. `9.5 s` begrenzt.
* **Kein Temperatur-Retry-Loop:** `transcribe_wav_bytes()` sendet zusätzlich `temperature_inc=0.0`.
* **Schnellere Satz-Auslösung:** `_MicRecorder.live_pause_sec` von `0.75` auf `0.50` senken.
* **Quantisiertes Live-Modell:** `WHISPER_MODEL_ITEMS` bietet für `model_base` standardmäßig `ggml-base-q5_1.bin` (~60 MB) an; bestehende `ggml-base.bin`-Installationen bleiben über `pick_fast_live_model()` vollständig kompatibel.
* **Live-Filterung ohne Doppel-Filterung:** In `_MicRecorder._flush_live_utterance()` wird `raw_pcm` **roh** in `session_full.wav` mitgeschrieben (für einen sauberen, unverfälschten Quality-Pass) und bei vorhandenem `audio_core` (Feature `speech`) sowie `audio_filter != "off"` einmalig per `audio_core.clean_pcm16(...)` gefiltert, bevor die WAV-Bytes an `whisper-server.exe` gesendet werden.

#### B. Datei-Import & Quality-Pass (Stufe 2)
* **Priorität in `prepare_audio_chunks()`:**
  1. Ist `audio_core` mit Feature `speech` verfügbar und die Dateiendung patentfrei unterstützt (`.wav`, `.mp3`, `.ogg`, `.flac`), wird `prepare_wav_and_silences()` genutzt.
  2. Schlägt der Rust-Decoder fehl (z. B. Opus in `.ogg`) oder handelt es sich um ein anderes Format (`.m4a`, `.aac`, `.opus`, `.wma`, `.mp4`, `.mkv`, `.webm`) oder fehlt `audio_core`, greift automatisch der bestehende FFmpeg- bzw. `wave`-Fallback.
  3. Im Quality-Pass auf `session_full.wav`: Bei `audio_filter == "off"` ermittelt `detect_wav_silences()` die Sprechpausen ohne Re-Encoding; bei aktivem Filter (`"soft"` / `"strong"`) bereitet `prepare_wav_and_silences()` die rohe `session_full.wav` im Single-Pass sauber auf (garantiert keine Doppel-Filterung).
* **CPU-Decoding-Defaults:** `TranscriptionWorker` nutzt `-bs 2`, `-bo 1` und `--temperature-inc 0.0`.
* **Warmes Modell bei Multi-Chunk (`len(chunks) > 1`):** Ist `whisper-server.exe` vorhanden und `include_timestamps=False`, startet `TranscriptionWorker` einmalig `_WhisperLocalServer` (mit vollem Kontext `audio_ctx=0`, `-bs 2 -bo 1`) für alle Abschnitte. Bei `include_timestamps=True`, Einzel-Chunk oder fehlendem Server bleibt `whisper-cli.exe` aktiv.
* **Text-Kontextweiterreichung, Nahtstellen-Deduplizierung & `text_core`-Andockstelle:**
  * Die letzten ~120 Zeichen des gereinigten vorherigen Abschnitts (ohne Djot-Marker) werden an den Prompt für den nächsten Abschnitt angehängt.
  * Eine Hilfsfunktion `dedupe_overlap(prev_text, next_text)` entfernt doppelte 2–6-Wort-Überlappungen bei erzwungenem 2-s-Overlap.
  * Die Text-Nachbereitung nach dem Zusammenfügen wird als klar getrennte Stufe gekapselt (**vor** dem Einfügen von Djot-Markern wie `{=UNKLAR: …=}`), sodass sich später ein optionales `text_core`-Plugin (T1 Komma-Glättung) lose über `ctx.get_service("text_core")` einklinken kann.

#### C. Globale Thread-Berechnung & UI-Status
* In `LiveDiktatWorker` und `TranscriptionWorker` wird bei `threads <= 0` auf physische Kerne begrenzt: `max(2, min(8, (os.cpu_count() or 4) // 2))`.
* Einrichtungsdialog und Statuszeile zeigen klar an: `Audio-Engine: ✓ (Rust / audio_core)` bzw. `FFmpeg (Fallback)`.

### 4.5 Integration in `core/sound.py` (Etappe 2 — nach erstem Diktat-Test)
* Prüft beim Initialisieren `audio_core is not None and "synth" in audio_core.capabilities()`.
* **Tipp-Variationen:** Generiert beim ersten Laden eines Themes on-demand 6 Variationen in einen beschreibbaren Cache-Ordner (`get_user_data_dir() / "cache" / "sounds"` bzw. Portable-Cache) und spielt sie per Zufall/Round-Robin über einen `QSoundEffect`-Pool ab (sodass schnelle Anschläge sich nicht gegenseitig abschneiden).
* **Ambience-Loop:** Generiert den zum Theme passenden 25-s-Loop einmalig on-demand (~15–50 ms) und spielt ihn über einen eigenen `QSoundEffect` (`Loop.Infinite`) mit separatem Lautstärkeregler und Aus-Schalter ab — gekoppelt an den globalen Ruhe-Schalter *Atmosphäre-Effekte* und im Büro-Modus (`BriefmaschinePY`) komplett deaktiviert.

---

## 5. Edge Cases & Fehlertoleranz

* **Opus-Datei mit Endung `.ogg` (WhatsApp/Signal):** `audio_core.prepare_wav_and_silences()` wirft einen klaren Fehler (`unsupported codec`), `prepare_audio_chunks()` fängt diesen ab und fällt automatisch auf FFmpeg zurück (bzw. meldet verständlich, dass für `.opus`/`.m4a` FFmpeg benötigt wird).
* **Fehlendes `audio_core*.pyd`:** `try: import audio_core except ImportError: audio_core = None` — null Abstürze, volle Abwärtskompatibilität zu Spec 020.
* **Sehr leise oder stille Live-Sätze:** AGC-Deckel (+12 bis +15 dB) + Mindest-RMS verhindern das Hochziehen von Grundrauschen und damit Whisper-Halluzinationen.
* **Abbruch während Streaming-Verarbeitung / Server-Lauf:** Temporäre Dateien werden in `tempfile.TemporaryDirectory` garantiert bereinigt; `_WhisperLocalServer` wird bei Abbruch und `on_unload` sauber beendet.
* **Schreibgeschützter Programmordner:** Cache für Tipp-Variationen und Ambience-Loops liegt ausschließlich im beschreibbaren Benutzer-/Portable-Verzeichnis (Artikel 4).

---

## 6. Akzeptanzkriterien

1. **Ohne FFmpeg lauffähig (`speech`, patentfrei):** `.wav`-, `.mp3`-, `.flac`- und `.ogg`-(Vorbis)-Dateien lassen sich ohne installiertes `ffmpeg.exe` importieren, filtern (`off`, `soft`, `strong`), an Sprechpausen stückeln und transkribieren.
2. **Sauberer Fallback für AAC/Opus/Video:** `.m4a`, `.aac`, `.opus` und Opus-in-`.ogg` nutzen ohne Absturz automatisch den FFmpeg-Fallback (bzw. geben bei fehlendem FFmpeg eine verständliche Meldung aus).
3. **Spürbar schnelleres Live-Diktat & Quality-Pass:** Mit `ggml-base-q5_1.bin`, `-ac 512`, `temperature_inc=0.0`, `live_pause_sec=0.50` sowie `-bs 2 -bo 1`, physischer Thread-Zahl und warmem Server bei Multi-Chunk laufen beide Stufen auf einer normalen 4-Kern-CPU deutlich flüssiger als zuvor; `session_full.wav` wird niemals doppelt gefiltert.
4. **Saubere Schnittkanten:** Eigennamen bleiben über Abschnitte hinweg stabil; bei erzwungenem 2-s-Overlap entstehen keine doppelten Wortgruppen; die Nachbereitung ist sauber für künftige `text_core`-Dienste gekapselt.
5. **Saubere Synthese (`synth`):** `generate_ambience` erzeugt alle Presets in < 50 ms als nahtlose, knackfreie Loops; `generate_key_variations` liefert hörbar organische, subtile Tipp-Variationen über einen `QSoundEffect`-Pool.
6. **Unabhängige Feature-Builds:** `cargo check --no-default-features --features synth` und `cargo check --no-default-features --features speech` kompilieren beide fehlerfrei und unabhängig voneinander.
7. **Sicherer Fallback & Lizenz-Compliance:** Fehlt `audio_core*.pyd`, laufen Diktat-Plugin und `core/sound.py` fehlerfrei weiter; `THIRD_PARTY_LICENSES.txt` (inkl. MPL-2.0 + `symphonia`-Quellenverweis, BSD-3-Clause, Apache-2.0, MIT) liegt im Repo sowie im Setup/Portable-Paket bei; `cargo license` meldet keine inkompatiblen Lizenzen.
