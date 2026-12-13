# Plan 006: Ausbau Fach-Import für TaxoLang v0.2.0

* **Spec:** `docs/specs/006-fachimport-taxolang-v02/spec.md`
* **Tasks:** `docs/specs/006-fachimport-taxolang-v02/tasks.md`

---

## 1. Architektur-Überblick

Die bestehende Import-Pipeline (`core/import_pipeline.py`) wird rückwärtskompatibel um eine schlanke **TaxoLang-Engine-Abstraktion** (`core/taxolang_engine.py`, analog zu `core/djot_engine.py`) erweitert. Alle Aufrufer in `core/import_pipeline.py` und `ui/fach_import_dialog.py` nutzen dieselbe Python-API, unabhängig davon, ob das native PyO3-Modul `taxolang` oder das CLI-Binary `taxolang.exe` (v0.2.0) aktiv ist.

```text
Quelle (.taxo | .taxo.list | .taxo.inv | Ordner)
  │
  ▼
core/taxolang_engine.py   (PyO3 `import taxolang` bevorzugt → Graceful Fallback `taxolang.exe` v0.2.0)
  ├── parse_file / parse_directory
  ├── build_tree / render_tree_mermaid
  ├── check_directory
  └── builtin_profiles / materialize_builtin_profile
  │
  ▼
core/import_pipeline.py   (Datenaufbereitung, Baum-Sortierung, WarenkundeIndex, Jinja2-Renderer)
  ├── prepare_taxolang_context            (Einzeldatei .taxo + Fix relation_type, unit, note, media)
  ├── prepare_taxolang_list_context       (Nebenformate .taxo.list & .taxo.inv)
  ├── prepare_taxolang_collection_context (Sammlungsordner + alphabetisch/hierarchisch + Übersicht)
  └── WarenkundeIndex                     (neu: "documents" + from_taxolang_source(file_or_dir))
  │
  ▼
assets/import_templates/taxolang/ (+ AppData User-Overrides)
  ├── botanik.dj.j2     (aktualisiert: Hinweise als > Blockquote, optionaler Bildnachweis)
  ├── warenkunde.dj.j2  (aktualisiert: Hinweise als > Blockquote, optionaler Bildnachweis)
  ├── liste.dj.j2       (neu: .taxo.list)
  ├── inventar.dj.j2    (neu: .taxo.inv)
  └── sammlung.dj.j2    (neu: Ordner-Kompendium inkl. optionaler Djot-Liste / Mermaid)
  │
  ▼
ui/fach_import_dialog.py  (Datei- oder Ordnerwahl, Backend-Status, Profil-Dropdown, Sortierung, Check-Banner, Warenkunde-Ordner)
```

---

## 2. Betroffene Dateien & Änderungen im Detail

### 2.1 Verfassung, Packaging & Build-Pipeline
* **`.specify/memory/constitution.md` (Artikel 3):** `taxolang` (Rust/PyO3-MIT-Modul mit vollständigem Graceful Fallback) neben `djot_core` aufnehmen.
* **`pyproject.toml`:**
  * `[project.optional-dependencies]` um `taxolang = ["taxolang"]` ergänzen.
  * `[tool.uv.sources]` um `taxolang = { path = "../TaxoLang/bindings/python" }` ergänzen.
  * Vorteil: `uv sync --extra taxolang` baut & installiert das native Modul lokal und 100 % offline, während ein isolierter Klon ohne Nachbarordner `../TaxoLang` weiterhin fehlerfrei per `uv sync` läuft.
* **`assets/bin/taxolang.exe`:** Aus `../TaxoLang` (`cargo build --release`) auf **v0.2.0** aktualisieren.
* **`build.ps1`:**
  * Prüfen, ob `../TaxoLang/target/release/taxo.exe` aktuell ist (bei Bedarf Hinweis/Kopie nach `assets/bin/taxolang.exe`).
  * Dynamisch prüfen, ob `taxolang` in der `uv`-Umgebung importierbar ist (`uv run python -c "import taxolang"`), und dann automatisch `--include-package=taxolang` an die Nuitka-Argumente anhängen.

### 2.2 Neues Modul: `core/taxolang_engine.py`
Schlanker Adapter nach dem Vorbild von `core/djot_engine.py`:
* `try: import taxolang` → `_NATIVE_MOD = taxolang`, sonst `None`.
* `get_backend_info(binary_path=None) -> TaxoBackendInfo` (`mode: "native" | "cli" | "none"`, `version: str`, `detail: str`).
* Einheitliche Funktionen (alle optional mit `force_cli: bool = False` für deterministische Paritäts-Tests und `binary_path: Path | None = None`):
  * `parse_file(path: Path, profile: Path | None = None) -> dict`
  * `parse_directory(path: Path, profile: Path | None = None) -> dict`
  * `build_tree(path: Path, profile: Path | None = None) -> dict`
  * `render_tree_mermaid(path: Path, profile: Path | None = None) -> str`
  * `check_directory(path: Path, profile: Path | None = None) -> dict`
  * `builtin_profiles() -> list[dict[str, str]]` (CLI-Fallback parst `taxo init --list`, statischer Fallback für alte Binaries)
  * `resolve_profile_spec(profile_spec: str | Path | None) -> AbstractContextManager[Path | None]`:
    * `None` / `""` / `"auto"` → `None` (TaxoLang-5-Stufen-Kaskade)
    * `"builtin:<name>"` (z. B. `"builtin:warenkunde"`) → holt TOML via `taxolang.get_builtin_profile(name)` bzw. `taxo init <name>` und stellt temporäre `.profile.toml` bereit.
    * Dateipfad → validierter `Path`.
* **Fehlerbehandlung für altes CLI (`0.1.0`):** Erkennt typische `clap`-/`usage`-Fehler bei v0.2.0-Features (z. B. unbekanntes Format `mermaid`, unbekannter Unterbefehl `init`, Ordner bei `parse`) und hebt eine verständliche `ImportPipelineError`-Meldung mit Hinweis auf TaxoLang ≥ v0.2.0.
* **CLI-Check-Parser:** `taxo check` liefert bei Fehlern Exit-Code `1` (kein Absturz!). Der CLI-Fallback akzeptiert Exit-Code `0` und `1`, parst `[FEHLER]`, `[WARNUNG]`, `[HINWEIS]` sowie die Abschlusszeile in exakt dieselbe Struktur `{"checked_files": int, "profile_name": str | None, "diagnostics": [...]}` wie `taxolang.check_directory()`.

### 2.3 Erweiterung `core/import_pipeline.py`
Alle bestehenden Funktionssignaturen und Rückgabefelder bleiben 100 % abwärtskompatibel:
1. **Nodes & Blöcke (`_render_taxo_nodes_to_text`, `prepare_taxolang_context`):**
   * `relation`: `rel = str(n.get("relation_type") or n.get("kind") or n.get("relation") or "").strip()`.
   * `attribute`: `unit = str(n.get("unit", "")).strip()`; Anzeige-Wert kombiniert `f"{val} {unit}"` (falls beide gesetzt; bei `%` wie `60-80 %` typografisch sauber mit Leerzeichen); `attributes`-Dict enthält zusätzlich `"unit": unit`.
   * `sections`: jeder Abschnitt liefert weiterhin `title`, `paragraphs` (rückwärtskompatibel), `blocks` **plus** `rendered_blocks: list[dict[str, str]]` mit `{"type": "paragraph" | "note", "text": "..."}` — so können Vorlagen Notizen gezielt als `> …` ausgeben.
   * `media`: aufbereitete Liste aus `data.get("media") or []` mit `path`, `filename`, `suffix`, `author`, `license`, `date`, `source`, `caption`, `credit_line` (fertig formatierte Bildnachweis-Zeile).
2. **Nebenformate (`is_taxolang_list_data`, `prepare_taxolang_list_context`):**
   * Erkennt `data.get("kind") in ("list", "inventory")`.
   * Bereitet `kind`, `title`, `meta`, `sections` (mit `title`, `items`, `notes`), `stats` (`total_items`, `checked_items`, `open_items`, `total_quantity`) auf.
   * Jeder Posten in `items` enthält: `checked` (`bool | None`), `id` (`str`), `quantity` (`int | float | None`), `quantity_display` (`str`, deutsch formatiert z. B. `1,5`), `text` (gerenderte Inline-Nodes), `notes` (`list[str]`), `attributes`, `relations`, `entity_refs`.
3. **Sammlungs-Aufbereitung (`prepare_taxolang_collection_context`):**
   * Nimmt `collection_data` (`parse_directory`), optional `tree_graph` (`build_tree`) und `mermaid` (`render_tree_mermaid`).
   * **Sortierung:**
     * `"alpha"`: nach normalisiertem Anzeigetitel (casefold).
     * `"tree"`: Tiefensuche ab `tree_graph["roots"]` über `children`, mit `visited`-Set gegen Zyklen und Mehrfach-Eltern (`parents:`), sodass **jeder existierende Eintrag exakt einmal** erscheint; nicht im Baum erfasste Einträge werden deterministisch alphabetisch angehängt.
   * **Djot-Stammbaum-Liste (`tree_djot_lines`):** Verschachtelte Djot-Aufzählung (`- Knoten`, `  - Kind`) aus `tree_graph`; virtuelle Eltern werden mit `(übergeordnet)` / `[?]` markiert, Zyklen sicher terminiert.
   * Jeder Einzeleintrag im Kontext ist vollständig über `prepare_taxolang_context()` aufbereitet (inkl. `id`, `normalized_id`, `path`).
4. **Warenkunde-Index (`WarenkundeIndex`):**
   * `from_json_file()` erkennt zusätzlich `raw.get("documents")` (TaxoLang-Sammlungs-JSON).
   * Neue Methode `from_taxolang_source(path: Path, *, profile_spec=None, binary_path=None) -> WarenkundeIndex`: akzeptiert sowohl eine `.json`-Datei als auch direkt einen **Ordner** (scannt über `parse_directory()` und lädt alle `documents` in den Index).
5. **Automatische Vorlagen-Empfehlung (`suggest_taxolang_template`):**
   * Ordner → `sammlung.dj.j2`
   * `.taxo.list` → `liste.dj.j2`
   * `.taxo.inv` → `inventar.dj.j2`
   * Einzeldatei `.taxo` → `warenkunde.dj.j2` (bei Warenkunde-Profil oder `kind`/`nutrition_per_100g` ohne `genus`/`rank`), sonst `botanik.dj.j2`.

### 2.4 Jinja2-Vorlagen (`assets/import_templates/taxolang/`)
* **`botanik.dj.j2` & `warenkunde.dj.j2`:**
  * Nutzen `sec.rendered_blocks` (Absätze normal, `note`-Blöcke als Djot-Blockzitat `> …`).
  * Neuer optionaler Abschnitt `### Abbildungen & Bildnachweise` **nur** wenn `media` nicht leer ist (kompakte Liste mit Bilddatei, Bildunterschrift und Urheber/Lizenz/Datum).
* **`liste.dj.j2` (neu):**
  * Dokumenttitel, optionale Metadaten-Zeile, Abschnitte mit Djot-Aufgabenlisten (`- [x]` / `- [ ]`) bzw. normaler Aufzählung, Mengen-Präfix (`3×`), eingerückte Posten-Notizen und Abschnitts-Hinweise (`> …`).
* **`inventar.dj.j2` (neu):**
  * Dokumenttitel, optionale Bestands-Zusammenfassung, pro Abschnitt saubere Djot-Tabelle (`| ID | Menge | Eintrag | Status / Hinweise |`) inkl. sauberem Pipe-Escaping.
* **`sammlung.dj.j2` (neu):**
  * Sammlungstitel, optionaler Übersichts-Abschnitt (entweder verschachtelte Djot-Gliederungsliste *oder* ```` ```mermaid ````-Block), anschließend alle aufbereiteten Einträge als einheitliche Unterkapitel (`## …` + kompakter Steckbrief + Abschnitte + ggf. Bildnachweise).

### 2.5 UI: `ui/fach_import_dialog.py`
* **Backend-Anzeige:** Zeigt `Natives Modul: taxolang v0.2.0` (grün) oder `CLI-Binary: … (taxo v0.2.0)` (grün) bzw. Warnhinweis bei alter Version / fehlendem Backend.
* **Quelle (TaxoLang):** Neben `Datei wählen…` (`*.taxo *.taxo.list *.taxo.inv`) ein kompakter Button `Ordner wählen…` (Sammlungs-Import).
* **Profil-Auswahl:** `QComboBox` mit *Automatisch (Profil-Kaskade)*, den eingebetteten Profilen (`biologie`, `warenkunde`, `screen`, `kosmos`) und *Eigene `.profile.toml`…* (blendet bei Bedarf das Dateipfad-Feld ein).
* **Sammlungs-Optionen (nur sichtbar, wenn ein Ordner gewählt ist):**
  * Sortierung: *Alphabetisch* / *Hierarchisch (Stammbaum)*
  * Stammbaum-Übersicht: *Keine* / *Djot-Gliederungsliste* / *Mermaid-Diagramm*
  * Button/Checkbox *Sammlung prüfen* + nicht-blockierendes Status-/Hinweis-Label (mit Klick/Details-Anzeige bei Warnungen/Fehlern).
* **Cooklang-Warenkunde:** Neben `JSON wählen…` ein Button `Ordner wählen…`, damit ein TaxoLang-Warenkunde-Ordner direkt verknüpft werden kann.
* **Signal-Hygiene:** Strikter `_loading`-Guard beim Umschalten zwischen Format, Datei/Ordner und Profil (Verfassung Artikel 5).

---

## 3. Risiken & Nuitka-Prüfpunkte

| Risiko | Gegenmaßnahme |
| :--- | :--- |
| Isolierter Klon ohne `../TaxoLang` bricht `uv sync` | `taxolang` als Optional-Extra (`[project.optional-dependencies]`), Code fällt per `try/except ImportError` sauber auf `taxolang.exe` zurück. |
| Nuitka verpackt `.pyd` von `taxolang` nicht | Expliziter Smoke-Check nach `uv sync --extra taxolang` + dynamisches `--include-package=taxolang` in `build.ps1` (identisch zu `djot_core`). |
| Altes `taxolang.exe` (`0.1.0`) in `%APPDATA%\SchreibmaschinePY\bin\` überlagert neues `assets/bin/taxolang.exe` | Klare Versionsanzeige im Dialog + aussagekräftige Fehlermeldung bei v0.2.0-Unterbefehlen; natives PyO3-Modul hat ohnehin Vorrang vor dem CLI-Binary. |
| Zyklen oder Mehrfach-Eltern in `taxo tree` verursachen Duplikate/Endlosschleifen | `visited`-Tracking beim Flattening & bei der Djot-Listen-Erzeugung + dedizierter Unit-Test mit Zirkelbezug & Mehrfach-Eltern (`Garam_Masala.taxo`). |
| Bestehende Tests oder Benutzer-Templates brechen | Alle bisherigen Schlüssel in `prepare_taxolang_context` (`title`, `scientific_name`, `meta`, `aliases`, `attributes`, `relations`, `entity_refs`, `sections[].paragraphs`, `raw`) bleiben 100 % erhalten. |
