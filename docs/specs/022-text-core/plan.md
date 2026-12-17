# Technischer Plan (Spec 022): `text_core` („Buch-Turbo“)

* **Basis:** `docs/specs/022-text-core/spec.md`
* **Architekturprinzip:** 100 % optionales Brücken-Plugin (`plugins/text_core.py`) + portables Rust-ONNX-Sidecar (`rust/text-core/`), strikt außerhalb des Nuitka-Kerns (Verfassung Artikel 3).

---

## 1. Gesamtarchitektur

```text
SchreibmaschinePY (Nuitka-Kern: Python 3.14 + PySide6, 0 ML-Deps)
  └── plugins/text_core.py  (Plugin-API v2.1, Kategorie "Lektorat")
        ├── TextCoreService  --> ctx.register_service("text_core", service)
        │     ├── diktat_transkription.py (T1 optional)
        │     └── BriefmaschinePY / Block G (T2 optional)
        ├── TextCoreManager  (Katalog, Speicherplatz-Check, Download, Entpacken, Löschen)
        ├── TextCoreSidecarClient  (warmer Subprocess, JSON-Lines stdin/stdout + stderr-Drain)
        ├── Pure-Python-Fallbacks  (Djot-Maskierung, T6-Trigramm, T3-Zeitregeln, T5-TF-IDF)
        └── UI: TextCoreDialog (Tabs: Analyse/Treffer, ProjektGedächtnis, Einrichtung & Speicher)

Externes Sidecar (%APPDATA%\SchreibmaschinePY\plugin_data\text_core\bin\)
  └── text-core-sidecar.exe  (gebaut aus rust/text-core/)
        ├── JSON-Lines-Protokoll über stdin/stdout (1 Request-Zeile -> 1 Response-Zeile)
        ├── Modul-Cache im RAM (lädt ONNX-Sessions on-demand + unload-Befehl)
        ├── Crates: ort (ONNX Runtime CPU), tokenizers (HuggingFace JSON-Tokenizer),
        │           serde / serde_json, whatlang (oder eigenes Trigramm-Profil für T6)
        └── Modelle unter %APPDATA%\SchreibmaschinePY\plugin_data\text_core\models\<id>\
```

### Warum JSON-Lines über `stdin`/`stdout` (statt HTTP)?
* Kein offener TCP-Port nötig (auch in strengen Büro-/Firewall-Umgebungen für `BriefmaschinePY` unproblematisch).
* Lebenszyklus automatisch an Elternprozess gekoppelt; sauberer Shutdown via `{"id": ..., "cmd": "shutdown"}` + `terminate()`/`kill()`-Fallback in `ctx.on_unload(...)`.
* **Windows-Sicherheit (Lesson Learned aus Spec 021):** `stderr` wird zwingend durch einen eigenen Daemon-Thread (`_start_stderr_drain`) in einen Ringpuffer (80 Zeilen) geleert, damit kein 4-KB-Pipe-Deadlock entstehen kann.
* UTF-8-Kodierung explizit erzwungen (`PYTHONIOENCODING` / Rust `BufRead` UTF-8).

---

## 2. Sidecar-Protokoll (`text-core-sidecar.exe`)

Jede Anfrage ist eine einzelne JSON-Zeile auf `stdin`, jede Antwort eine einzelne JSON-Zeile auf `stdout`:

```json
// Anfrage
{"id": 1, "cmd": "ping"}
{"id": 2, "cmd": "info"}
{"id": 3, "cmd": "detect_lang", "text": "Alea iacta est.", "default_lang": "de"}
{"id": 4, "cmd": "punctuate", "model_dir": "...", "text": "..."}
{"id": 5, "cmd": "confusables", "model_dir": "...", "text": "...", "candidates": [...]}
{"id": 6, "cmd": "ner", "model_dir": "...", "text": "...", "labels": ["Person", "Ort"], "threshold": 0.45}
{"id": 7, "cmd": "embed", "model_dir": "...", "texts": ["..."]}
{"id": 8, "cmd": "unload_models"}
{"id": 9, "cmd": "shutdown"}

// Antwort
{"id": 1, "ok": true, "result": {"version": "0.1.0", "onnx": true, "capabilities": ["detect_lang", "punctuate", "confusables", "ner", "embed"]}}
{"id": 4, "ok": false, "error": "Modell nicht gefunden: ..."}
```

* Vorteile: trivial testbar per `pytest` (sowohl gegen das echte Binary als auch gegen ein leichtes Mock-Sidecar-Skript), klare Fehlercodes, keine externen RPC-Frameworks nötig.

---

## 3. Verzeichnis- & Speicher-Layout (`plugin_data/text_core`)

Analog zu `plugins/diktat_transkription.py` liegt alles unter `ctx.data_dir` (`get_user_data_dir() / "plugin_data" / "text_core"`):

```text
plugin_data/text_core/
├── bin/
│   ├── text-core-sidecar.exe
│   ├── onnxruntime.dll          (falls dynamisch gelinkt)
│   └── version.json             (installierte Sidecar-Version & Herkunft)
├── models/
│   ├── t1_punct_compact/        (oder t1_punct_multilang/)
│   ├── t4_confusables_de/
│   ├── t2_gliner_multi/
│   └── t5_embed_multi/
└── cache/
    └── project_index_<hash>.json  (T5 Absatz-Hash-Cache)
```

### Speicherplatz- & Hygiene-Regeln (1:1 bewährt aus Spec 020/021)
* `_check_free_disk_space(target_dir, required_bytes, safety_multiplier)` via `shutil.disk_usage(...)` **vor** Download und **vor** Entpacken.
* Download in `.part`-Datei mit Fortschritts-Callback & Abbruch-Flag (`Cancel`), erst bei Erfolg atomar umbenennen / in frischen Ordner entpacken.
* Beim Aktualisieren eines Moduls oder des Sidecars: vorheriges Sidecar sauber beenden (`stop()`), alte Dateien rückstandslos bereinigen (keine DLL- oder Modell-Fragmente).
* UI zeigt pro Komponente Dateigröße, Status (`✓ Installiert` / `○ Nicht geladen` / `⚡ Eingebaut (0 MB)`), Button `⬇ Laden` / `🗑 Entfernen` sowie oben einen kombinierten Speicherbalken (`text_core belegt: X MB · Frei auf Laufwerk: Y GB`) + `📂 Ordner öffnen`.

---

## 4. Modell-Katalog & Lizenz-Übersicht

| ID | Modul | Empfohlenes Modell / Verfahren | Format | Größe ca. | Lizenz |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `sidecar` | T0 | `text-core-sidecar.exe` (+ `onnxruntime.dll`) | Win64 ZIP | ~18–25 MB | MIT / Apache-2.0 |
| `t6_lang` | T6 | Integriertes Trigramm-/Profil-Modell (DE/EN/FR/LA/IT/ES) | eingebaut | **0 MB** | MIT |
| `t1_punct` | T1 | Quantisiertes DE/Multilang Punctuation ONNX INT8 (`fullstop-punctuation-multilang-large` INT8; optional kompakte Stufe) | ONNX INT8 + `tokenizer.json` | ~300 MB (kompakt ~40–70 MB) | MIT |
| `t4_confusables` | T4 | `onnx-community/distilbert-base-german-cased` (Fill-Mask INT8) | ONNX INT8 + `tokenizer.json` | ~70 MB | Apache-2.0 |
| `t2_ner` | T2+T3 | `onnx-community/gliner_multi-v2.1` (Zero-Shot-NER INT8) | ONNX INT8 + `tokenizer.json` | ~350 MB | Apache-2.0 |
| `t5_base` | T5 | Lokaler TF-IDF / Char-n-Gramm-Index (eingebaut) | eingebaut | **0 MB** | MIT |
| `t5_embed` | T5+ | `minishlab/potion-multilingual-128M` (int8/fp16) oder `paraphrase-multilingual-MiniLM-L12-v2` INT8 | ONNX/Safetensors + `tokenizer.json` | ~130–250 MB | MIT / Apache-2.0 |

* **Hinweis zur Katalog-Konfiguration:** URLs, Dateilisten (`files`), erwartete Größen und SHA-256-Prüfsummen (wo stabil) werden zentral als `TEXT_CORE_CATALOG` in `plugins/text_core.py` gepflegt — zusätzlich gibt es einen manuellen Ordner-Import/Pfad-Check für Offline-Nutzer und Entwickler (lokal kompiliertes `rust/text-core/target/release/text-core-sidecar.exe` wird im Dev-Modus automatisch erkannt!).

---

## 5. Modul-Details & Betroffene Dateien

### Neue Dateien
1. `plugins/text_core.py` — Hauptplugin (API v2.1, Kategorie `"Lektorat"`, Modi `["publication", "office"]`):
   * Maskierung (`mask_djot_text`), Katalog & Speicher-Manager (`TextCoreStorage`), Downloader (`TextCoreDownloadWorker`), Sidecar-Client (`TextCoreSidecarClient`), `TextCoreService` (`ctx.register_service("text_core", ...)`), Analyse-Logik & `TextCoreDialog`.
2. `rust/text-core/Cargo.toml` & `rust/text-core/src/` (`main.rs`, `protocol.rs`, `lang.rs`, `onnx_runtime.rs`, `punct.rs`, `confusables.rs`, `ner.rs`, `embed.rs`):
   * Eigenständiges Rust-Binary (`text-core-sidecar`), kein PyO3 nötig — baut unabhängig von der Python-Version und bleibt 100 % außerhalb des Nuitka-Kerns.
   * Feature-Flag `onnx` (default an; für extrem schnelle reine Proto-Builds oder Tests auch `--no-default-features` baubar).
3. `tests/test_spec022_text_core.py` — umfassende Unit- & Integrationstests (Etappe für Etappe erweitert).

### Gezielte, minimale Erweiterungen bestehender Dateien (ab Etappe 2–4)
* `plugins/diktat_transkription.py` (Etappe 2): Optionale Checkbox *„Zeichensetzung mit text_core (T1) glätten“* (nur aktivierbar, wenn `ctx.get_service("text_core")` T1 meldet) → reicht `service.punctuate_transcript` an `postprocess_transcript_text(..., punctuation_fn=...)` weiter.
* `plugins/handbuch.py` (Etappe 4): Kurzes Kapitel/Abschnitt zu `text_core` („Buch-Turbo“), Einrichtungs- & Modellverwaltung.
* `THIRD_PARTY_LICENSES.txt` (bei Auslieferung eigener Sidecar-Releases): Ergänzung der statisch gelinkten Rust-Crates aus `rust/text-core/`.
* **Unberührt bleiben:** `build.ps1` / `installer.iss` bündeln `text-core-sidecar.exe` bewusst **nicht** in den Kern (bleibt optionaler Nachlade-Download); `core/` und `ui/` bleiben komplett frei von `text_core`-Imports (Artikel 5).

---

## 6. Nuitka- & Verfassungs-Prüfpunkte

* **Artikel 3 (Nuitka-Kern):** `plugins/text_core.py` importiert ausschließlich Python-Stdlib + `PySide6` + `core.lexicon`/`core.timeline` (bereits im Kern). Null neue Einträge in `requirements.txt`!
* **Artikel 4 (Pfade):** Alle Binaries, Modelle und Caches liegen strikt unter `ctx.data_dir` (`get_user_data_dir()` / Portable-Ordner). Kein Schreiben ins Programmverzeichnis.
* **Artikel 6 (Hygiene & Textintegrität):**
  * `ctx.on_unload(...)` stoppt das Sidecar, bricht laufende Downloads sauber ab, schließt den Dialog und ruft `ctx.clear_highlights()` auf.
  * Strikter Python-Diff-Filter in T1 garantiert: nur Satzzeichen-Änderungen, niemals Wort-Ersetzungen.
  * Dokument-Fingerabdruck (SHA-1/Länge) verhindert versetzte Korrekturen nach zwischenzeitlichem Tippen.

---

## 7. Risiken & Gegenmaßnahmen

| Risiko | Gegenmaßnahme |
| :--- | :--- |
| `ort` (Rust ONNX Runtime) braucht unter Windows passende `onnxruntime.dll` | `ort` mit `load-dynamic` oder `download-binaries` klar konfigurieren; Sidecar meldet beim `info`-Befehl sauber `onnx: true/false` inkl. Diagnosemeldung; `bin/`-Check prüft vollständiges Vorhandensein. |
| Lange Download-Dateien (~300–350 MB) brechen bei instabilem WLAN ab | Streaming-Download in `.part`-Datei, HTTP-Resume/Retry, klare Fortschrittsanzeige in MB, Abbrechen-Button ohne Dateireste. |
| Fehlalarme bei Komma- oder *das/dass*-Prüfung nerven beim Schreiben | Konfidenz-Schwellenwert konfigurierbar; niemals Auto-Korrektur ohne Klick; „Ignorieren“-Liste pro Sitzung; dezente Markierung statt greller Unterstreichung. |
| Große GLiNER-/Transformer-Inferenz auf älterer CPU dauert mehrere Sekunden | Immer asynchron in `ctx.run_background(...)`, Absatz-Chunking mit Fortschritt & Abbruch, warmes Sidecar ohne Modell-Neuladen pro Absatz. |
| `gliner_multi-v2.1` Input-Tensoren sind komplexer als Standard-Token-Classification | Dedizierte Rust-Unit-Tests gegen echte Beispiel-Tokenizer-Outputs + klares Isolieren der Tensor-Aufbereitung in `rust/text-core/src/ner.rs`. |
