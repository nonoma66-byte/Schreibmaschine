# Plan 001: Technische Architektur für Block D (D1–D3)

* **Spec:** `docs/specs/001-block-d-projekt-export-komfort/spec.md`
* **Verfassungs-Check:** Artikel 1 (Plaintext/YAML/JSON), Artikel 3 (nur Stdlib + PySide6/PyYAML), Artikel 4 (`get_user_data_dir()` + `portable.flag`), Artikel 5 (Entkopplung, `_loading`-Flag), Artikel 7 (defensive Typst-`sys.inputs`).

---

## 1. Datenformate & Konventionen

### 1.1 `.djpr`-Projektmanifest (D1)
Flache, menschenlesbare YAML-Datei im Projekt-Root (z. B. `MeinRoman.djpr`), die auf das Projekt zeigt — kein doppelter Datenbestand gegenüber `projekt.yaml`:

```yaml
format: schreibmaschine-project
schema_version: 1
manifest: projekt.yaml
title: Mein Roman
```

* Beim Öffnen einer `.djpr`-Datei löst `BookProject.load(path)` automatisch `path.parent` (bzw. das angegebene `manifest`) auf.
* Beim Anlegen eines neuen Projekts wird `<slug>.djpr` automatisch neben `projekt.yaml` erzeugt; für bestehende Projekte gibt es eine optionale Aktion *„Projektdatei (.djpr) erzeugen“*.

### 1.2 Zweistufige Defaults (D2 & B5)
* **Global (`settings.json` via `core/settings.py`):**

```json
{
  "export_defaults": {
    "format_key": "pdf_book",
    "template_name": "",
    "paper": "a5",
    "columns": 1,
    "font_size": 10.5,
    "margin_inside": 20.0,
    "margin_outside": 16.0,
    "notes_mode": "footnotes",
    "csl_style": "",
    "include_toc": false,
    "toc_depth": 2,
    "output_dir": ""
  }
}
```

* **Projekt (`projekt.yaml` via `core/project.py`):**

```yaml
theme: ""              # leer = globales Standard-Theme nutzen
export_defaults: {}    # nur gesetzte Schlüssel überschreiben globale Defaults
```

### 1.3 Typst-Rückkanal-Header (D3)
Einheitliche, leicht lesbare Kommentar-Syntax im oberen Bereich einer `.typ`-Vorlage (Standard-Kommentar `//`, daher zu 100 % valides Typst für jede Typst-Version):

```typst
// @param font_family | choice(serif,sans,cmr) | Schriftfamilie | default=serif | group=Typografie
// @param par_style   | choice(halfskip,indent) | Absatzstil | default=halfskip | group=Typografie
// @param justify     | bool | Blocksatz | default=true | group=Typografie
// @param header_mode | choice(none,title,section,custom) | Kopfzeile | default=none | group=Kopf- & Fußzeile
// @param header_text | str | Eigener Kopfzeilentext | default= | meta=titel | group=Kopf- & Fußzeile
// @param toc_depth   | int(1..6) | Gliederungstiefe | default=2 | group=Struktur
```

* **Format:** `// @param <key> | <type[(args)]> | <label> [| default=<val>] [| meta=<meta_key>] [| group=<name>] [| hint=<text>]`
* **Unterstützte Typen:** `str`, `int` (optional `int(min..max)`), `float` (optional `float(min..max)`), `bool`, `choice(a,b,c)`.
* **Referenz-Vorlage für den Praxistest:** `assets/templates/buch_artikel_a4.typ` bringt alle Parameter bereits im Code mit und bekommt als erste Vorlage den `@param`-Header.

### 1.4 Gemeinsamer Regex-Muster-Speicher (D3)
Ablage unter `get_user_data_dir() / "regex_patterns.json"` (automatisch Portable-sicher):

```json
{
  "version": 1,
  "history": [
    {"find": "\\s{2,}", "replace": " ", "regex": true, "case_sensitive": false}
  ],
  "favorites": [
    {
      "name": "Doppelte Leerzeichen",
      "description": "Entfernt doppelte Leerzeichen im Fließtext",
      "find": "(?<=\\S) {2,}(?=\\S)",
      "replace": " ",
      "regex": true,
      "case_sensitive": false
    }
  ]
}
```

---

## 2. Datei-für-Datei-Bauplan

| Bereich | Datei | Konkrete Änderungen |
| :--- | :--- | :--- |
| **D1 Manifest & ZIP** | `core/project.py` | `BookProject.load()` akzeptiert sowohl Ordner als auch `.djpr`-Dateien; `create_djpr_manifest()`; neue Hilfsfunktionen `export_project_zip(project, zip_path)` (filtert `.snapshots/`, `__pycache__/`, `*.tmp`) und `import_project_zip(zip_path, target_dir)` mit Zip-Slip-Schutz (`Path.resolve().is_relative_to(...)`). |
| **D1 App-Start & UI** | `main.py`, `ui/main_window.py`, `installer.iss` | In `main.py` CLI-Argument `.djpr` direkt an `open_project(...)` durchreichen; in `ui/main_window.py` Menüpunkte *Projekt als ZIP exportieren…* und *Projekt aus ZIP importieren…* sowie `.djpr` im Datei-Öffnen-Filter; optional `.djpr`-Verknüpfung in `installer.iss`. |
| **D2 & B5 Defaults** | `core/settings.py`, `core/project.py` | `export_defaults: dict[str, Any]` mit sicheren Fallbacks in `AppSettings`; `theme: str` und `export_defaults: dict[str, Any]` in `BookProject` (`projekt.yaml`) inkl. Merge-Helfer `resolve_export_defaults(settings, project)`. |
| **D2 & B5 UI** | `ui/settings_dialog.py`, `ui/project_tree.py`, `ui/main_window.py`, `ui/export_dialog.py` | Globale Export-Defaults in `SettingsDialog`; Projekt-Theme & Projekt-Export-Defaults im Projekt-Einstellungen-Tab (jeweils mit `_loading`-Flag); automatischer Theme-Wechsel in `main_window.py` beim Projekt-Öffnen/-Schließen; `ExportDialog._prefill_defaults()` nutzt `resolve_export_defaults(...)`. |
| **D3 Typst-Parser** | `core/typst_params.py` *(neu)* | Kleines, reines Stdlib-Modul (`TypstParam`-Dataclass + `parse_typst_params(template_path) -> list[TypstParam]`), fehlertolerant, unit-testbar ohne Qt. |
| **D3 Export-UI** | `ui/export_dialog.py`, `core/exporter.py`, `assets/templates/buch_artikel_a4.typ` | Bei Vorlagen-Wechsel im `ExportDialog` `parse_typst_params(...)` aufrufen und dynamische Widget-Gruppe („Vorlagen-Optionen“) aufbauen; Werte bei `_run_export()` in `ExportOptions.typst_extra_inputs` übernehmen (in `core/exporter.py` sicherstellen, dass `typst_extra_inputs` sowohl für `pdf_book` als auch `pdf_letter` angehängt wird). |
| **D3 Regex-Speicher** | `core/regex_store.py` *(neu)*, `core/plugins.py`, `ui/search_dialog.py` | `RegexPatternStore` (load/save, `add_history`, `upsert_favorite`, `delete_favorite`, `list_favorites`) in `get_user_data_dir() / "regex_patterns.json"`; Zugriff über `ctx.regex_store` in `AppContext`; Integration von Verlauf-Dropdown & Favoriten-Verwaltung in `ui/search_dialog.py`. |

---

## 3. Risiken & Gegenmaßnahmen

* **Export-Dialog wird überladen:** Dynamische Typst-Felder aus D3 kommen in einen eigenen, nur bei Bedarf sichtbaren Bereich (in Tab 2 „Inhalt & Layout“ oder als eigener einklappbarer Abschnitt), damit Tab 1 („Schnellstart“) schlank bleibt.
* **Kollision mit bestehenden `typst_extra_inputs`:** Dynamische `@param`-Werte werden zuerst eingefügt, explizite Plugin-Hooks (`on_export_options`) laufen danach und behalten Vorrang, falls ein Plugin gezielt überschreibt.
* **Nuitka-Build:** Keine neuen Drittanbieter-Pakete; alle neuen Dateien liegen unter `core/` und werden automatisch mitkompiliert. `buch_artikel_a4.typ` liegt bereits im gebündelten `assets/templates/`-Ordner.
* **Rückwärtskompatibilität:** Alle neuen Felder in `settings.json` und `projekt.yaml` nutzen `.get(...)` mit vollständigen Defaults.
