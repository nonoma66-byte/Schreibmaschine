# ⌨️ SchreibmaschinePY

> 🇩🇪 [Deutsche Version](README.md) | 🇬🇧 **English**

![Version](https://img.shields.io/badge/Version-4.5.1.0-blue)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt)-41CD52?logo=qt&logoColor=white)
![Markup](https://img.shields.io/badge/Markup-Djot-8A2BE2)
![Typesetting](https://img.shields.io/badge/Export-Pandoc%20%26%20Typst-239DAD)
![Plugin API](https://img.shields.io/badge/Plugin--API-v2.1-F59E0B)
![License](https://img.shields.io/badge/License-MIT-green)

**SchreibmaschinePY** is a distraction-free **Djot editor** and a full-featured **book & writing workshop** for novels, non-fiction, academic papers, and DIN 5008 business letters.

It combines the calm, tactile focus of a classic mechanical typewriter with modern author tools, a modular plugin system (**API v2.1**), and professional book and letter typesetting powered by **Pandoc** and **Typst** — built entirely on open, human-readable plaintext files (`.dj`, `.yaml`, `.bib`).

---

## 🤝 About This Project: A “One AI, One Human” Project

> *“Developed by Gemini and a Human”*

**SchreibmaschinePY** started as a hands-on **learning-by-doing project** driven by curiosity about modern writing and publishing tools:
* Exploring clean, modern markup languages like **[Djot](https://djot.net/)** in real-world writing,
* finally getting hands-on experience with **[Typst](https://typst.app/)** for book and letter typesetting,
* and discovering what is possible today when a human and an AI collaborate step by step to turn an idea into a full desktop application.

The project is built in tandem with **[Google Gemini](https://gemini.google.com/)** as a coding co-pilot — from software architecture, Python/PySide6, Lua filters, and Typst templates all the way to the Nuitka build pipeline. If you are curious about what this kind of workflow feels like, feel free to check out [Gemini](https://gemini.google.com/) yourself.

---

![SchreibmaschinePY Hauptansicht](docs/screenshots/screen_01.jpg)

---

## ✨ Highlights & Features (v4.5.1.0)

### 🆕 What’s New in v4.5.1.0 (2026-12-11)
* **Table Editor & Styling (`core/tables.py`, `ui/table_dialog.py`, `table_style.typ`):** Multicolumn/rowspan (`=typst` roundtrip), multi-row headers, HTML clipboard & `.docx`/`.odt` import, insert row/column at cursor, collapsible per-table style options (borders, stroke width, zebra, density, colors, width), Booktabs fix under `rowspan` headers, and automatic export fallback for HTML, ePub, ODT, LaTeX, ICML, and Markdown.
* **Images & 100% Offline Text Wrap (`bilder.py` v2.0, `image_style.typ`):** Unified 3-tab dialog (single image, 2–6 image row, text wrap) with quick-access buttons in the Writing panel, uniform image frames across all templates (unframed letterhead logos, `.ohne-rahmen`/`rahmen=false`), and pure offline Typst wrapping without `@preview/wrap-it`.
* **Import Media & Jump-to-Typst-Error:** `.docx`/`.odt` import automatically extracts embedded images collision-free into `bilder/`; external local image paths are localized automatically into the Typst root during export; Typst compilation errors offer a one-click jump to the manuscript line or project chapter.
* **Yearbook, Editorial & Microtypography:** New offline 80/20 editorial plugin `komma_lektorat.py` (comma & sentence-start hints), yearbook `::: impressum` / `::: nach_autoren` blocks & multi-author sorting, per-chapter unique footnotes on project export, and complete `assets/templates/feinsatz.typ`.
* **Documentation Tool (`tools/generate_docs.py`):** Deterministic AST & Typst generator producing modular references under `docs/referenz/` with optional README sync (`--sync-readme`, `--check`).

### 🖋️ Typewriter Feel & Atmosphere
* **60 FPS Mechanics Overlay:** Scrolling paper sheet, fixed acrylic line ruler, pixmap caching for chassis & textures, and animated typebars (vector, brass, laser, PNG/SVG, or daisywheel via plugin).
* **5 Curated Genre Themes + Project & Custom Themes:** *Paper/Office*, *The Historian*, *Fantasy / Steampunk*, *Sci-Fi*, and *Crime / Noir* — extensible via custom `.json` themes or plugins, plus optional per-project themes (`projekt.yaml`) with automatic theme switching on project open/close.
* **Live Sound Switching:** Optional keystroke sounds and carriage-return bell (via `QtMultimedia`; theme WAV files can be generated with `generate_theme_sounds.py`).
* **Distraction-Free Writing:** Focus mode (`F8`), typewriter mode with fixed typing line (`F9`), toggleable panels (`F11` / `Ctrl+M`), command palette (`Ctrl+P`), and `F1` syntax help.

### 📚 Book & Project Workshop
* **Project Tree (`F10`) & `.djpr` Project File:** Drag-and-drop chapter and note management, direct opening via `.djpr` project manifests (including Explorer double-click), portable `.zip` project export/import (excluding `.snapshots/`/caches, with Zip-Slip protection), YAML frontmatter, tags, word counter, autosave, and rotating snapshots.
* **Author Tools:** Project lexicon (characters, places, terms), timeline (`zeitschiene.yaml`) with chapter jump, built-in table editor, and glyph picker (`Ctrl+G`).
* **Standard Page & Letter Dividers:** Visual page-break lines in the editor (without cluttering the `.dj` file) plus a live page counter in the status bar.
* **Find & Replace with History & Favorites:** Local (`Ctrl+F`) and project-wide (`Ctrl+Shift+H`) with regex (`$1`/`$2`), automatic history (up to 20 entries), and persistent named favorites (`regex_patterns.json`, portable-safe).

### 🧐 Language, Editing & Ghostwriter
* **Multilingual Spellcheck:** Powered by `spylls` (Hunspell dictionaries), custom project dictionary (`woerterbuch.txt`), and inline language tags (`[word]{lang=en}`).
* **Ghostwriter:** Calm, project-aware inline word completion shown as faint ghost text (accept with `Tab`).
* **Editorial Panel:** Manage invisible notes (`{% comment %}`), insertions (`{+new+}`), and deletions (`{-old-}`) with one-click accept/reject plus web lookups (Duden, Wiktionary, Wikipedia).

### 🖨️ Professional Export & Import (Pandoc & Typst)
* **Book & Document Export with Two-Tier Defaults:** Book PDF (Typst), ePub, HTML mini-CMS, ODT, LaTeX, ICML, and Markdown — with separate global export defaults (`settings.json`) and per-project overrides (`projekt.yaml`). Remote images (`http`/`https`) are automatically cached locally before Typst runs (with an offline fallback).
* **Dynamic Typst `@param` Feedback Channel:** `.typ` templates can declaratively describe custom `sys.inputs` options in their header (e.g. `buch_artikel_a4.typ`), automatically rendered as native widgets in the Export Dialog.
* **DIN 5008 Business Letters:** Editable Typst letter templates with info column, letter metadata in the project tree, and reusable sender and 1–3 column footer profiles.
* **Citations & Bibliography:** Project `.bib` manager and automated citations via Pandoc `--citeproc` including custom Lua filters for Djot citations.
* **Import & Clean Paste:** Import `.docx`, `.odt`, `.html`, and `.md` into clean Djot, plus *“Clean Paste as Djot”* from the clipboard (`Ctrl+Shift+V`).

### 🧩 Modular Plugin System (API v2.1)
* **Dedicated Top-Level `Plugins` Menu:** Automatic grouping by category (*Lektorat*, *Quellen & Medien*, *Optik & UI*, *Werkzeuge*, *Audio & Sprache*, *Büro & Post*, *KI*) and dynamic **pinning** of up to 4 favorites in the plugin manager.
* **Live Reload & Nuitka-Ready:** Plugins (`.py`/`.pyc`) are loaded dynamically from `plugins/` or `%APPDATA%\SchreibmaschinePY\plugins\`, isolated on errors, and reloaded without restarting.
* **Bundled Plugins:**
<!-- AUTO:PLUGINS:START -->
  * **Lektorat:** `feinsatz.py` (v1.2) — Feinsatz & Typografie, `komma_lektorat.py` (v1.0) — Komma- & Satzanfang-Hinweise (80/20)
  * **Optik & UI:** `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay)
  * **Quellen & Medien:** `bilder.py` (v2.0) — Bilder & Bildlayouts
  * **Sonstiges:** `bib_editor.py` (v1.0) — BibTeX-Editor, `blindtext.py` (v1.0.0) — Blindtext-Generator, `chassis_picker.py` (v1.1) — Chassis-Auswahl & Tester, `daisy_wheel.py` (v1.2) — Typenrad / Daisy Wheel, `fuellwoerter.py` (v1.0) — Stilprüfung (Füllwörter & Wiederholungen), `mikrotypografie.py` (v1.2) — Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate), `openthesaurus.py` (v1.1) — OpenThesaurus (Synonyme), `url_to_bib.py` (v1.3) — URL to Bib
  * **Werkzeuge:** `handbuch.py` (v1.0) — Programm-Handbuch, `jahrbuch.py` (v1.3) — Jahrbuch & Sammelband
<!-- AUTO:PLUGINS:END -->

---

## 🔌 Plugin API v2.1 — Interfaces & Hooks

Each plugin is a standalone `.py` file inside `plugins/` with an optional `PLUGIN_META` dictionary and a `register(ctx: AppContext)` function.

### Metadata (`PLUGIN_META`)
| Field | Type | Purpose |
| :--- | :--- | :--- |
| `name`, `version`, `description` | `str` | Displayed in **Manage Plugins…** |
| `category` | `str` | Submenu category under `Plugins` (fallback: `"Sonstiges"`) |
| `admin_only` | `bool` | Hides admin/setup-only plugins unless launched with `--admin` |
| `modes` | `list[str]` | Restricts a plugin to specific app modes (e.g. `["publication"]` or `["office"]`) |

### `AppContext` (`ctx`) — Available Interfaces
| Area | Methods / Properties | Purpose |
| :--- | :--- | :--- |
| **Core & State** | `ctx.window`, `ctx.editor`, `ctx.project`, `ctx.current_doc`, `ctx.theme`, `ctx.bib_path`, `ctx.lexicon`, `ctx.timeline`, `ctx.regex_store`, `ctx.is_admin`, `ctx.app_mode`, `ctx.data_dir` | Direct access to active app objects, regex favorites, admin/mode state, and writable plugin data folder |
| **Editor & Text** | `get_text()`, `get_selection()`, `insert_text()`, `replace_selection()`, `set_highlights(ranges, color)`, `clear_highlights()`, `add_completer_words(words)` | Read/insert text, highlight ranges, and feed the Ghostwriter completer |
| **Menu, UI & Views** | `add_command(...)`, `get_all_commands()`, `add_context_menu_hook(fn)`, `add_panel_tab(side, widget, title)`, `add_panel_button(panel, label, cb)`, `add_status_widget(widget)`, `register_view_mode(...)`, `switch_view_mode(id)`, `show_status(msg)` | Register commands (menu, `Ctrl+P`, shortcut), context menus, sidebar tabs/buttons, status bar widgets & custom views in `QStackedWidget` |
| **Themes & Mechanics** | `register_theme(theme)`, `register_typebar_renderer(style, draw_fn)` | Custom themes and 60 FPS typebar/effect renderers |
| **Interactive Paper** | `register_element_handler(type, fn)`, `register_hover_provider(type, fn)` | Context handlers and hover tooltips for Djot elements (`image`, `citation`, `footnote`, …) |
| **Export, Import & Bib** | `register_export_preprocessor(fn, priority=50)`, `register_import_postprocessor(fn, priority=50)`, `register_metadata_schema(id, title, fields)`, `add_bib_entry(type, key, fields)` | Pre-/post-processing in `core/exporter.py` (including `ExportOptions.extra_typst_files`, `extra_css`, `extra_lua_filters`), metadata schemas, and duplicate-safe writes to `literatur.bib` |
| **Events & Lifecycle** | `ctx.on(event, cb)`, `ctx.on_unload(cb)` | Events: `on_project_opened`, `on_document_opened`, `on_document_saved`, `on_text_changed_debounced`, `on_export_options`, `on_after_export`, `on_theme_changed` + clean teardown on reload/exit |
| **Threads & Config** | `run_background(fn, on_done, on_error)`, `load_config()` / `save_config()`, `load_project_config()` / `save_project_config()` | Built-in `QThread` helper plus global (`%APPDATA%`/portable JSON) and project-level (`projekt.yaml`) settings |

### Minimal Plugin Example (API v2.1)
```python
PLUGIN_META = {
    "name": "My Example Plugin",
    "version": "1.0",
    "category": "Werkzeuge",
    "description": "Small example for Plugin API v2.1.",
}

def register(ctx):
    ctx.add_command(
        title="Show word count in status bar",
        callback=lambda: ctx.show_status(f"Words: {len(ctx.get_text().split())}"),
        shortcut="Ctrl+Alt+W",
        keywords="stats words example",
    )
```

---

## 🚀 Installation & Getting Started

### Option 1: Windows Installer or Portable ZIP
The build pipeline produces a per-user Windows installer (no admin rights required) as well as a portable ZIP:
* **Installer:** `SchreibmaschinePY_Setup.exe` (installs to `%LOCALAPPDATA%\Programs\SchreibmaschinePY`, stores settings in `%APPDATA%\SchreibmaschinePY\`, offers optional `.dj` & `.djpr` file associations and direct downloads for Pandoc & Typst).
* **Portable:** `SchreibmaschinePY_Portable.zip` (includes `portable.flag` so all settings and plugin data stay inside the app folder).

### Option 2: Run from Source (Development)
Requires **Python 3.14** (recommended via [uv](https://docs.astral.sh/uv/)).

```bash
# Clone the repository
git clone https://github.com/nonoma66-byte/SchreibmaschinePY.git
cd SchreibmaschinePY

# Install dependencies (PySide6, PyYAML, spylls)
uv pip install -r requirements.txt

# Launch the app
uv run python main.py
```

### Optional External Tools (for Export & Import)
For exporting to PDF, ePub, Word/ODT, or HTML, SchreibmaschinePY integrates with open-source CLI tools:
* **[Pandoc](https://pandoc.org/)** (conversion, import & `--citeproc`)
* **[Typst](https://typst.app/)** (book PDFs & DIN 5008 letters)
* Optional: **[MiKTeX](https://miktex.org/) / LaTeX**

On Windows, these can be installed directly during setup or via the included `Zusatzprogramme_installieren.cmd` helper (using `winget`, no admin rights required). Paths can be auto-detected inside the app via `Ctrl+,` (*Settings → External Tools*).

---

## ⌨️ Key Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + P` | Open Command Palette (core & plugin commands) |
| `F1` | Djot syntax cheat sheet & help |
| `Ctrl + ,` | Open application settings |
| `Ctrl + O` / `Ctrl + S` | Open / save file |
| `Ctrl + B` / `Ctrl + I` | **Bold** (`*text*`) / *Italic* (`_text_`) |
| `Ctrl + Shift + F` | Insert numbered footnote (`[^1]`) |
| `Ctrl + G` | Glyph & special character picker |
| `Ctrl + Shift + V` | Clean paste as Djot from clipboard |
| `Ctrl + F` / `Ctrl + Shift + H` | Find & replace (document / project-wide) |
| `F8` / `F9` | Toggle focus mode / typewriter mode |
| `F10` / `F11` / `Ctrl + M` | Toggle project tree / right panel / menu bar |

---

## 🏗️ Project Structure (Overview)

```text
SchreibmaschinePY/
├── main.py                              # Entry point, double-click file open & splash screen
├── build.ps1 / installer.iss            # Nuitka (--standalone), Inno Setup & Portable ZIP
├── Zusatzprogramme_installieren.cmd     # Interactive winget helper for Pandoc, Typst & MiKTeX
├── generate_theme_sounds.py             # Generator for the 12 theme WAV sounds
├── core/                                # Core logic (project, document, exporter, Plugin API v2.1, themes, sound, spellcheck)
├── ui/                                  # PySide6 UI (editor, project tree, dialogs, highlighter)
├── plugins/                             # Extensions (editorial, BibTeX, images, visuals, tools)
├── assets/                              # Templates (Typst/CSS/CSL), dictionaries, i18n, themes, sounds & icons
├── tools/generate_docs.py               # AST & Typst generator for the modular code reference
└── docs/                                # Specifications (specs/) & code reference (CODE_REFERENZ.md + referenz/)
```

> 📖 **Code & Template Reference:** The auto-generated modular overview (`root`, `core`, `ui`, `plugins`, `assets`) is available in [`docs/CODE_REFERENZ.md`](docs/CODE_REFERENZ.md).

---

## 📦 Building Your Own Windows Release

SchreibmaschinePY is fully **Nuitka-ready** (`--standalone`). Using PowerShell, you can create a complete release (EXE + Installer + Portable ZIP) in a single run (the version is read automatically from `snap_config.ini`):

```powershell
# Full build (Nuitka + Inno Setup + Portable ZIP)
.\build.ps1

# Clean rebuild (removes previous build artifacts first)
.\build.ps1 -Clean

# Repackage Installer & Portable ZIP only (skip Nuitka)
.\build.ps1 -SkipNuitka
```

---

## 🗺️ Roadmap

* **New v2.1 Plugins:** Import formatting checker (`format_pruefung.py`), footnote cleanup with BibTeX conversion, shortcut cheat sheet, sound picker, theme studio, and optional offline dictation & audio transcription (Whisper sidecar).
* **Interactive Paper & Preview:** Collapsible Djot markers in the editor, foldable table cards, hover tooltips, and toggleable paper preview via `jotdown`.
* **Project & Export Comfort:** `.djpr` project manifest, portable `.zip` project transfer, two-level export defaults, and dynamic Typst template feedback.
* **Office & Mail Mode (`BriefmaschinePY`):** Streamlined mode / second build target from the same codebase tailored for official and business correspondence (including PDF/A, `.djtpl` department packages, and custom splash branding).

---

## 📄 License & Third-Party Software

Released under the **MIT License** (see [`LICENSE.txt`](LICENSE.txt); provided *“AS IS”* without warranty).  
SchreibmaschinePY is built on open-source projects: **Python**, **PySide6 (Qt)**, **PyYAML**, **spylls**, **OpenThesaurus**, **Hunspell**, plus the optional external tools **Pandoc** and **Typst**.