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
├── core/                            # Kernlogik (settings, project, document, exporter, plugins, themes, sound, spellchecker, typography, i18n, lexicon, timeline, pagination)
├── ui/                              # PySide6-Oberfläche (main_window, editor, highlighter, project_tree, Dialoge, Panels, splash)
├── plugins/                         # Dynamisch geladene Plugins (.py/.pyc) nach API v2.1
├── assets/                          # Vorlagen (templates/, csl/), dicts/, i18n/, themes/, sounds/, chassis/, typebars/, textures/, splash/, app.ico
├── .specify/memory/constitution.md  # Unveränderliche Architektur-Leitplanken
└── specs/                           # Spec-Driven Development: pro Feature spec.md, plan.md, tasks.md
