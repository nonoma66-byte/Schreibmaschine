# GEMINI.md — Arbeitsanweisung für SchreibmaschinePY

Dieses Repository enthält **SchreibmaschinePY** (aktueller Stand: v4.4.0, Plugin-API v2.1), einen ablenkungsarmen **Djot-Editor** und eine modulare Buch-, Schreib- und Briefwerkstatt auf Basis von Python, PySide6, Pandoc und Typst.

> **Wichtig:** Lies vor jeder Architektur- oder Code-Änderung die Projekt-Verfassung in `.specify/memory/constitution.md`. Sie hat Vorrang vor Ad-hoc-Lösungen.

---

## 1. Tech-Stack & Laufzeitumgebung

* **Sprache & Paketverwaltung:** Python 3.14, verwaltet über `uv` (`uv pip install -r requirements.txt`)
* **GUI:** PySide6 (Qt, Fusion-Basisstil + QSS-Themes aus `core/themes.py`)
* **Kern-Abhängigkeiten:** `PySide6`, `PyYAML`, `spylls` (Hunspell-kompatible Rechtschreibung)
* **Dateiformate:** Djot (`.dj` mit YAML-Frontmatter), YAML (`projekt.yaml`, `lexikon.yaml`, `zeitschiene.yaml`), BibTeX (`literatur.bib`)
* **Externe Satz-Werkzeuge (optional/Benutzerbereich):** Pandoc (inkl. Lua-Filter & `--citeproc`), Typst (Buch-PDF, DIN-5008-Briefe), optional MiKTeX/LaTeX sowie perspektivisch Rust/`jotdown`
* **Build & Distribution (Windows 64-Bit):** Nuitka (`--standalone`) + Inno Setup (`installer.iss`, benutzerbezogen ohne Admin-Rechte) + Portable ZIP (`portable.flag`)

---

## 2. Projektstruktur

```text
SchreibmaschinePY/
├── main.py                          # Einstiegspunkt, Doppelklick-Öffnen (.dj), Splash-Screen
├── build.ps1 / installer.iss        # Nuitka-Build, Inno-Setup-Installer & Portable-ZIP
├── snap_config.ini                  # Projektversion (wird von build.ps1 automatisch ausgelesen)
├── Zusatzprogramme_installieren.cmd # winget-Helfer für Pandoc, Typst & MiKTeX
├── generate_theme_sounds.py         # Generator für die 12 Theme-WAV-Sounds
├── core/                            # Kernlogik (settings, project, document, exporter, plugins, themes, sound, spellchecker, typography, i18n, lexicon, timeline, pagination), typst_runner
├── ui/                              # PySide6-Oberfläche (main_window, editor, highlighter, project_tree, Dialoge, Panels, splash)
├── plugins/                         # Dynamisch geladene Plugins (.py/.pyc) nach API v2.1
├── assets/                          # Vorlagen (templates/, csl/), dicts/, i18n/, themes/, sounds/, chassis/, typebars/, textures/, splash/, app.ico
├── .specify/memory/constitution.md  # Unveränderliche Architektur-Leitplanken
└── docs/specs/                      # Spec-Driven Development: pro Feature spec.md, plan.md, tasks.md
```

---

## 3. Wichtige Befehle

```powershell
# Abhängigkeiten einrichten
uv pip install -r requirements.txt

# Anwendung starten (Entwicklung)
uv run python main.py

# Kompletter Release-Build (Nuitka + Inno Setup + Portable ZIP)
.\build.ps1 -Clean
```

---

## 4. Plugin-API v2.1 (Kurzreferenz)

Plugins liegen in `plugins/` oder `%APPDATA%\SchreibmaschinePY\plugins\` und werden dynamisch per `importlib` geladen (inkl. Live-Reload ohne Neustart).

* **Pflichtstruktur:** Optionales `PLUGIN_META`-Dict (`name`, `version`, `description`, `category`, `admin_only`, `modes`) + `register(ctx: AppContext)`.
* **Kategorien:** *Lektorat*, *Quellen & Medien*, *Optik & UI*, *Werkzeuge*, *Audio & Sprache*, *Büro & Post*, *KI* (Fallback: *Sonstiges*).
* **Zentrale `ctx`-Schnittstellen:**
  * Status & Daten: `window`, `editor`, `project`, `current_doc`, `theme`, `bib_path`, `lexicon`, `timeline`, `is_admin`, `app_mode`, `data_dir`
  * Editor: `get_text()`, `get_selection()`, `insert_text()`, `replace_selection()`, `set_highlights()`, `clear_highlights()`, `add_completer_words()`
  * UI & Menüs: `add_command()`, `get_all_commands()`, `add_context_menu_hook()`, `add_panel_tab()`, `add_panel_button()`, `add_status_widget()`, `register_view_mode()`, `switch_view_mode()`, `show_status()`
  * Optik & Interaktion: `register_theme()`, `register_typebar_renderer()`, `register_element_handler()`, `register_hover_provider()`
  * Export/Import/Bib: `register_export_preprocessor(fn, priority=50)`, `register_import_postprocessor(fn, priority=50)`, `register_metadata_schema()`, `add_bib_entry()`, `render_typst()`
  * Events, Services & Helfer: `ctx.on(event, cb)`, `ctx.emit(event, *args, **kwargs)`, `register_service(name, obj)`, `get_service(name, default=None)`, `ctx.on_unload(cb)`, `run_background()`, `load_config()`/`save_config()`, `load_project_config()`/`save_project_config()`


---

## 5. Arbeitsweise & Code-Ausgabe

1. **Spec-Driven Development (SDD):** Bei neuen Features oder größeren Umbauten immer zuerst `docs/specs/<nr>-<feature>/spec.md` → `plan.md` → `tasks.md` abstimmen, bevor Code geschrieben wird. Kleine Bugfixes können direkt umgesetzt werden.
2. **Kleine, testbare Etappen:** Größere Features in überschaubare, einzeln prüfbare Schritte aufteilen. Keine stillen Komplett-Umbauten an unbeteiligten Modulen.
3. **Code-Ausgabe im Dialog:**
   * Bei kleinen, punktuellen Änderungen: exakte Dateinamen sowie 2–3 Kontextzeilen davor/danach angeben.
   * Bei umfangreichen Umbauten oder verschachtelten Änderungen: die vollständige Methode oder komplette Datei sauber eingerückt ausgeben, um Einrückungsfehler zu vermeiden.
4. **Keine stillen Regressionen:** Bestehende Verdrahtungen (Lexikon, Zeitschiene, BibTeX, Tabelleneditor, Brief-Metadaten, Plugin-Hooks) niemals aus dem Gedächtnis kürzen oder überschreiben — im Zweifel erst die aktuelle Quelldatei anfordern.
5. **Sprache:** Code-Bezeichner, Klassen und Methoden auf Englisch (wie im Bestand); UI-Texte, Kommentare, Dokumentation, Specs und Commit-Hinweise auf Deutsch (mit sauberer i18n-Anbindung über `core/i18n.py`, wo sinnvoll).

---

## 6. Geschwisterprojekte & Ökosystem

SchreibmaschinePY teilt Architektur-Bausteine und die **Plugin-API v2.1** mit zwei Geschwisterprojekten (lokal als Nachbarordner unter `../Kochmaschine` und `../TaxoLang`):

* **Kochmaschine** (`https://github.com/nonoma66-byte/Kochmaschine`): Dateibasiertes Cooklang-Ökosystem (PC-Küchen-Werkstatt, Android-App, Typst-Etiketten/Druck und SchreibmaschinePY-Plugin für `::: rezept`-Blöcke im Kochbuchsatz).
* **TaxoLang** (`https://github.com/nonoma66-byte/TaxoLang`): Menschenlesbares, langzeitstabiles `.taxo`-Klartextformat mit profilbasiertem Parser (Biologie, Archive, Profil `warenkunde`), angebunden als Service-Plugin (`ctx.register_service("warenkunde", ...)` / `ctx.get_service(...)`).

**Verbindliche Rücksichtnahmen in SchreibmaschinePY:**
* **Plugin-API v2.1 stabil halten:** Keine stillen Breaking Changes an `AppContext` (`emit`, `register_service`, `get_service`, `render_typst`, `register_export_preprocessor`, `register_element_handler`, `register_hover_provider`), damit Plugins ohne Umbau in SchreibmaschinePY und Kochmaschine laufen.
* **Wiederverwendbare Kernmodule:** `core/typst_runner.py`, `core/plugins.py` und künftige Helfer (`core/typst_params.py`, `core/regex_store.py`) schlank und sauber entkoppelt halten.
* **Export-Erweiterbarkeit:** Zusammenspiel aus `@param`-Vorlagen-Inputs, `extra_typst_files`, `typst_imports` und Plugin-Hooks (`on_export_options`, `register_export_preprocessor`) stets intakt halten.
