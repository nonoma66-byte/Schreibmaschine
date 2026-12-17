# Aufgabenliste (Spec 022): `text_core` („Buch-Turbo“)

Jede Etappe ist eigenständig lauffähig, manuell in SchreibmaschinePY prüfbar und mit automatisierten `pytest`-Tests abgesichert.

---

## Etappe 1 — T0 (Grundgerüst, Speicher-/Modell-Manager, Rust-Sidecar) + T6 (`{lang=...}`-Erkennung)

* [x] **1.1 Rust-Sidecar-Skelett (`rust/text-core/`)**
  * [x] `Cargo.toml` und Modulstruktur (`main.rs`, `protocol.rs`, `lang.rs`, `onnx_runtime.rs`) anlegen
  * [x] JSON-Lines-Loop (`stdin` → `stdout`) mit `ping`, `info`, `detect_lang`, `unload_models`, `shutdown`
  * [x] Eingebaute, leichtgewichtige Spracherkennung (`de`, `en`, `fr`, `la`, `it`, `es`) inkl. Rust-Unit-Tests (`cargo test`)
  * [x] Release-Build prüfen (`cargo build --release`) und Lizenz-Check der eingebundenen Crates
* [x] **1.2 Plugin-Grundgerüst & Speicher-Manager (`plugins/text_core.py`)**
  * [x] `PLUGIN_META` (Kategorie `"Lektorat"`, Modi `["publication", "office"]`), `register(ctx)` + sauberes `ctx.on_unload(...)`
  * [x] Längentreue Djot-Maskierung (`mask_djot_text`) für YAML, Code, `{...}`, `{% ... %}`, Links, URLs, Tabellen, Überschriften
  * [x] `TEXT_CORE_CATALOG` (Sidecar + T6 + T1 + T4 + T2/T3 + T5) mit realistischen Größen, Lizenzen und Prüfsummen-/Dateilisten
  * [x] Speicher- & Hygiene-Helfer: `_check_free_disk_space`, Speicherbelegung berechnen, fragmentfreies Entpacken/Bereinigen, Dev-Auto-Erkennung von `rust/text-core/target/release/text-core-sidecar.exe`
  * [x] `TextCoreDownloadWorker` (Streaming-Download mit Fortschritt, Abbruch, `.part`-Aufräumen)
* [x] **1.3 Sidecar-Client & `TextCoreService`**
  * [x] `TextCoreSidecarClient` (warmer Subprocess, `stderr`-Drain-Daemon-Thread gegen Windows-4-KB-Deadlock, Timeout, Auto-Restart, sauberer Shutdown)
  * [x] `TextCoreService` via `ctx.register_service("text_core", ...)` mit `is_available`, `detect_languages` (Sidecar + Pure-Python-Fallback)
* [x] **1.4 T6 `{lang=...}`-Analyse & UI (`TextCoreDialog`)**
  * [x] Nicht-modaler Dialog mit Tabs: **Analyse** (Start mit T6 Fremdsprachen-Finder) und **Einrichtung & Speicher** (Sidecar/Modelle laden/entfernen, Speicherbalken, `📂 Ordner öffnen`)
  * [x] Editor-Highlights (`ctx.set_highlights`), Trefferliste mit Springen, 1-Klick-Klammern (`[Text]{lang=xx}`), Ignorieren & Dokument-Versionsschutz
  * [x] Kontextmenü-Eintrag (`ctx.add_context_menu_hook`) für Markierung prüfen / `{lang=...}` vorschlagen
* [x] **1.5 Tests Etappe 1**
  * [x] `tests/test_spec022_text_core.py`: Djot-Maskierung, Speicherplatz-Check, Löschen/Bereinigen, Sidecar-Protokoll (echtes Binary + Mock), T6-Erkennung (DE/EN/FR/LA) & `{lang=...}`-Ersetzung

---

## Etappe 2 — T1 (Stummer Komma-Lektor + Diktat-Synergie) & T4 (Verwechslungs-Radar)

* [x] **2.1 ONNX-Runtime-Anbindung in `rust/text-core/` (`ort` + `tokenizers`)**
  * [x] `onnx_runtime.rs`: ONNX-Session-Cache (on-demand laden, per `unload_models` freigeben), CPU-Thread-Steuerung
  * [x] `punct.rs` (T1): Token-Klassifikation für Zeichensetzung auf Satz-/Absatz-Chunks mit Overlap
  * [x] `confusables.rs` (T4): Fill-Mask-Logit-Vergleich (`distilbert-base-german-cased` INT8) für deutsche Stolperpaare
* [x] **2.2 T1 im Plugin (`plugins/text_core.py`) + Diktat-Anbindung (`plugins/diktat_transkription.py`)**
  * [x] Strikter Python-Diff-Filter: lässt **nur** Komma-/Satzzeichen-Änderungen durch, blockiert garantiert jede Wortänderung
  * [x] Analyse-Tab-Integration: Komma-/Satzzeichen-Treffer mit 1-Klick-Übernahme/Ignorieren
  * [x] `service.punctuate_transcript(raw_text)` + optionale Checkbox in `plugins/diktat_transkription.py` (eingeklinkt in `postprocess_transcript_text`)
* [x] **2.3 T4 im Plugin (`plugins/text_core.py`)**
  * [x] Konfigurierbare Stolperpaar-Tabelle (*das/dass*, *seid/seit*, *wieder/wider*, *viel/fiel*, *den/denn*, *wen/wenn*, *in/ihn*, *im/ihm*, *tod/tot*, …) + Konfidenz-Schwellenwert
  * [x] Analyse-UI mit kurzer Begründung („Kontext-Vorschlag: *dass* statt *das* · 94 %“) und 1-Klick-Korrektur
* [x] **2.4 Tests Etappe 2**
  * [x] Unit- & Integrationstests für T1-Diff-Filter (inkl. Schutz vor Wortänderungen & Djot-Markern), Diktat-Hook und T4-Stolperpaar-Erkennung

---

## Etappe 3 — T2 (Begriffs-, Orts- & Namen-Radar) & T3 (Zeit- & Epochen-Finder)

* [x] **3.1 Zero-Shot-NER in `rust/text-core/src/ner.rs`**
  * [x] GLiNER-v2.1-Inferenz (Span-Extraktion mit frei übergebenen Etiketten & Schwellenwert)
  * [x] Tests mit deutschen Beispieltexten (Personen, Orte, Institutionen, Fachtermini, Büro-Felder)
* [x] **3.2 T2 UI & Projekt-Übernahme (`plugins/text_core.py`)**
  * [x] Frei konfigurierbare Etiketten-Profile (*Buch/Sachbuch*, *BriefmaschinePY/Büro*, eigene Labels)
  * [x] Abgleich gegen bestehende `lexikon.yaml` und `woerterbuch.txt` (Filter „Nur neue Begriffe“)
  * [x] 1-Klick-Übernahme in `lexikon.yaml` (`ProjectLexicon.upsert`), `woerterbuch.txt` oder Stichwort-Export
  * [x] Service-Methode `extract_entities(...)` für künftige BriefmaschinePY-E-Mail-Auswertung
* [x] **3.3 T3 Zeit- & Epochen-Finder (`plugins/text_core.py`)**
  * [x] Deterministischer deutscher Zeit-/Epochen-Matcher (auch ohne T2 nutzbar) + Kombination mit T2-Zeitentitäten
  * [x] Vorschlagliste mit 1-Klick-Anlage als Entwurf in `zeitschiene.yaml` (`ProjectTimeline.upsert`)
* [x] **3.4 Tests Etappe 3**
  * [x] Tests für T2-Abgleich/Lexikon-/Wörterbuch-Übernahme und T3-Zeitausdrücke/Zeitschiene-Entwürfe

---

## Etappe 4 — T5 (ProjektGedächtnis & Doppelungs-Radar) & Abschluss

* [x] **4.1 Lokaler Projekt-Index-Cache (`plugins/text_core.py`)**
  * [x] Absatz-Zerlegung für Projekt-`.dj`-Dateien & Notizen, Extraktion verknüpfter `@key`-Zitate aus `literatur.bib`
  * [x] Inkrementeller Hash-Cache unter `plugin_data/text_core/cache/` (Neuberechnung nur bei geänderten Dateien)
* [x] **4.2 Ähnlichkeits-Engines (Basis 0 MB + optionales Embedding)**
  * [x] Sofort nutzbare TF-IDF-/Wort-+Zeichen-n-Gramm-Suche (0 MB Download)
  * [x] Optionales Embedding-Upgrade über `rust/text-core/src/embed.rs` (`embed`-Befehl)
* [x] **4.3 UI: Notiz-Echo & Doppelungs-Radar**
  * [x] Tab **ProjektGedächtnis**: live/on-demand passende Notizen zum aktuellen Absatz inkl. 1-Klick-`[@key]`-Übernahme
  * [x] **Doppelungs-Radar**: kapitelübergreifende Duplikat-Warnungen mit Sprung zu beiden Stellen
* [x] **4.4 Dokumentation, Lizenz-Check & Abschluss**
  * [x] `plugins/handbuch.py` um `text_core` („Buch-Turbo“) ergänzen
  * [x] `THIRD_PARTY_LICENSES.txt` prüfen/ergänzen (Lizenz-Audit `rust/text-core`: 100 % permissiv, 0 GPL/proprietär)
  * [x] Gesamte Testsuite (`pytest` + `cargo test`) grün verifizieren
