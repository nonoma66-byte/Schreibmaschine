# ⌨️ SchreibmaschinePY

> 🇩🇪 [Deutsche Version](README.md) | 🇬🇧 **English** · 🧭 **[Beginner Guide (Components, Disk Space & Djot Examples)](docs/BEGINNER_GUIDE.en.md)**

![Version](https://img.shields.io/badge/Version-5.6.0.0-blue)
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

## ✨ Highlights & Features (v5.6.0.0)

### 🆕 What’s New in v5.6.0.0 (2026-12-19)
* **TaxoLang Note Box, Profile Card Editor & Chapter Radar (`plugins/taxo_kasten.py`, `ui/taxo_card_editor.py`, Spec 023):** Portable project Zettelkasten (`<project>/taxo/`, one UTF-8 `.taxo` file per card with `.profile.toml`, included automatically in `.zip` project transport, 3-tier engine fallback: PyO3 `taxolang 0.2.0` → CLI → Pure-Python). Ships the decoupled, resizable & maximizable **`TaxoCardEditor`** widget (dynamic form generated from `.profile.toml`, collapsible optional fields, vertical splitter, `parent:` autocomplete, `+ Field`, sigil helpers `@`/`~`/`#`/`&`, lossless Form ↔ Raw toggle), an incremental **Chapter & Section Radar** (matches titles, `~` synonyms & invisible `{% @ID %}` anchors, multi-select *Shared Appearances* filter with exact editor jump), portable collection copy (including media suffixes like `.portrait.jpg`), *Insert into Manuscript* (`::: infobox`, glossary, anchor), Tree/Category/Chronology views, Ghostwriter completions, lossless **1-click migration** from `lexikon.yaml`/`zeitschiene.yaml`, and optional `text_core` integration (T2/T3 card drafts & T5 Project Memory indexing).
* **Image Capsules & In-Place Editing (`plugins/bilder.py`, `ui/capsule_manager.py`, `ui/hover_preview.py`, `ui/main_window.py`):** Double-clicking, `Ctrl+Click`, context menu, or `Ctrl+Alt+B` on single images, `::: bildreihe`, and `::: umfluss` blocks (both native Djot `{...}\n::: bildreihe` and legacy syntax) now reliably preloads image previews, captions, and attributes and replaces the existing block cleanly in-place without duplication — including robust image path resolution and URL decoding.
* **Build & Theme Polish (`build.ps1`, `plugins/handbuch.py`):** Explicitly bundles `ui.taxo_card_editor` and `core.taxolang_engine` in the Nuitka standalone build, matches panel/dialog scrollbars and contrast across dark and light themes (including *Christmas / Fireside*), and updates the built-in Handbook and reference docs.

### 🆕 Previously in v5.5.0.0 (2026-12-17)
* **Local Text Analysis Suite `text_core` (“Buch-Turbo”, `plugins/text_core.py`, `rust/text-core/`, Spec 022):** 100% local, modular CPU analysis suite with zero cloud APIs and zero generative rewriting — cleanly decoupled via the optional portable Rust ONNX sidecar (`text-core-sidecar.exe` v0.4.0 with `ort` + `tokenizers`, strictly outside the Nuitka core). Ships all 7 modules: **T0** sidecar & model manager with disk-space checks & clean removal; **T6** `{lang=...}` foreign-quote detection (DE/EN/FR/LA/IT/ES) + context menu; **T1** silent comma & punctuation checker (strict zero-word-change diff filter + dictation hook); **T4** German confusables radar (*das/dass, seid/seit, wieder/wider, viel/fiel, den/denn, …*); **T2** GLiNER zero-shot NER with one-click export to `lexikon.yaml` & `woerterbuch.txt`; **T3** time & epoch finder with one-click drafts in `zeitschiene.yaml`; **T5** Project Memory (incremental hash cache, note echo with `@key` citations from `literatur.bib`, and cross-chapter duplicate radar).
* **Native Rust Audio Core & Theme Ambience (`rust/audio-core/`, `core/sound.py`, `core/themes.py`, `plugins/theme_editor.py`, `THIRD_PARTY_LICENSES.txt`, Spec 021):** Optional lightweight Rust/PyO3 DSP module using strictly patent-free audio codecs (`wav`/`mp3`/`flac`/`ogg`, no AAC), `nnnoiseless` speech denoising, 6 organic typing sound variations, and seamless procedural stereo ambience per theme (*fireplace*, *rain*, *historian grandfather clock*, *sci-fi hum*, *steampunk clockwork*) — integrated into the View panel and **Theme Studio** with live preview.
* **Offline Dictation v1.2 (`plugins/diktat_transkription.py`):** GPU/CUDA/Vulkan hardware advisor, pre-download disk-space checks & cleanup UI for engines and models, live waveform progress widget, *Continue Dictating* in the live overlay, atomic live-to-quality-pass replacement without duplication, Windows 4 KB `stderr` pipe deadlock fix for `whisper-server`, repetition-loop guard, and optional `text_core` (T1) punctuation smoothing.
* **Typesetting, Microtypography & UI Polish (`assets/templates/*.typ`, `plugins/mikrotypografie.py`, `plugins/handbuch.py`, `ui/help_dialogs.py`, `ui/main_window.py`):** Prevents TeX `!‘ → ¡` / `?‘ → ¿` ligatures in *New Computer Modern* across all Typst templates, adds automatic italic correction & non-breaking hairline spacing before footnote/endnote markers after italic quotes (`_„Zitat“_[^1]`), expands Microtypography (v1.3) with italic-quote normalization and upright editorial brackets (`[…]`, `Wortteil[b]`), starts with a clean blank sheet, updates the built-in Handbook (formulas, charts, dictation & `text_core`), and introduces a redesigned *About SchreibmaschinePY* dialog featuring the Gemini constellation, GitHub avatar & motto.

### 🖋️ Typewriter Feel & Atmosphere
* **60 FPS Mechanics Overlay:** Scrolling paper sheet, **interactive theme ruler** (6 material styles incl. photorealistic antique brass & festive Christmas pine-and-gold with ruby bauble buttons, cols 72–80 margin warning, selection sliders & 3+3 configurable end-cap buttons), pixmap caching for chassis & textures, and animated typebars (vector, brass PNG, laser, SVG, or daisywheel via plugin) with optional 1-px chassis recoil and keystroke micro-effects.
* **Curated Genre Themes, Desk Deco & Theme Studio:** *Office*, *The Historian*, *Fantasy / Steampunk*, *Christmas / Fireplace Study* (seasonal default Dec 1 – Jan 6), *Sci-Fi*, *Crime / Noir*, *Paper*, *Sepia* & *Night* — live-customizable in the built-in **Theme Studio** (WCAG contrast indicators, fonts, textures, chassis, sound preview, JSON import/export, project theme) and extensible via **`schreibtisch_deko.py`** (4-corner frames, props, Creative Chaos).
* **Paper Layout Preview & Line Comfort:** Live block alignment (`::: zentriert` / `::: rechts`), optional justified-text preview with live `\u00AD` hyphenation, and smart line joining with de-hyphenation (`Ctrl+J`).
* **Live Sound Switching & Focus:** Optional keystroke sounds and carriage-return bell (via `QtMultimedia`; theme WAV files can be generated with `generate_theme_sounds.py`), focus mode (`F8`), typewriter mode (`F9`), global *Atmosphere Effects* toggle, toggleable panels (`F11` / `Ctrl+M`), command palette (`Ctrl+P`), and `F1` syntax help.

![SchreibmaschinePY Steampunk Live Demo (60 FPS Mechanics, Brass Ruler & Desk Deco)](docs/screenshots/demo_steampunk.webp)

### 📚 Book & Project Workshop
* **Project Tree (`F10`) & `.djpr` Project File:** Drag-and-drop chapter and note management, direct opening via `.djpr` project manifests (including Explorer double-click), portable `.zip` project export/import (excluding `.snapshots/`/caches, with Zip-Slip protection), YAML frontmatter, tags, word counter, autosave, and rotating snapshots.
* **Author Tools:** Project lexicon (characters, places, terms), timeline (`zeitschiene.yaml`) with chapter jump, built-in table editor, and glyph picker (`Ctrl+G`).
* **Standard Page & Letter Dividers:** Visual page-break lines in the editor (without cluttering the `.dj` file) plus a live page counter in the status bar.
* **Find & Replace with History & Favorites:** Local (`Ctrl+F`) and project-wide (`Ctrl+Shift+H`) with regex (`$1`/`$2`), automatic history (up to 20 entries), and persistent named favorites (`regex_patterns.json`, portable-safe).

### 🧐 Language, Editing & Ghostwriter
* **Multilingual Spellcheck:** Powered by `spylls` (Hunspell dictionaries), custom project dictionary (`woerterbuch.txt`), and inline language tags (`[word]{lang=en}`).
* **Ghostwriter:** Calm, project-aware inline word completion shown as faint ghost text (accept with `Tab`).
* **Editorial Panel:** Manage invisible notes (`{% comment %}`), insertions (`{+new+}`), and deletions (`{-old-}`) with one-click accept/reject plus web lookups (Duden, Wiktionary, Wikipedia).

### 🖨️ Professional Export & Import (Pandoc, Typst & Specialist Import)
* **Book & Document Export with Prepress, E-Book Proofing & Two-Tier Defaults:** Book PDF (Typst), **PDF/X-3 / PDF/X-1a / PDF/X-4 prepress** and compact **E-Book / Email proofing PDFs** (`-dPDFSETTINGS=/ebook`, 150 dpi RGB) via Ghostscript sidecar, **DOCX (Microsoft Word)**, ePub, HTML mini-CMS, ODT, LaTeX, ICML, and Markdown — with separate global export defaults (`settings.json`) and per-project overrides (`projekt.yaml`), a Typst-to-HTML bridge for editable tables, and automatic offline caching of remote images (`http`/`https`).
* **Dynamic Typst `@param` Feedback Channel:** `.typ` templates can declaratively describe custom `sys.inputs` options in their header (e.g. `buch_artikel_a4.typ`), automatically rendered as native widgets in the Export Dialog.
* **DIN 5008 Business Letters:** Editable Typst letter templates with info column, letter metadata in the project tree, and reusable sender and 1–3 column footer profiles.
* **Citations & Bibliography:** Project `.bib` manager and automated citations via Pandoc `--citeproc` including custom Lua filters for Djot citations.
* **Specialist Data Import (TaxoLang v0.2.0 & Cooklang):** Unified JSON + Jinja2 import pipeline for **TaxoLang** (`.taxo`, `.taxo.list`, `.taxo.inv`, and full collection folders with taxonomy sorting, Djot/Mermaid overview, and validation via native PyO3 `taxolang` module + CLI fallback) and **Cooklang** (`.cook`, with serving scaling, unit normalization, and pantry synonym matching against JSON or directly against a TaxoLang folder).
* **Import & Clean Paste:** Import `.docx`, `.odt`, `.html`, and `.md` into clean Djot, plus *“Clean Paste as Djot”* from the clipboard (`Ctrl+Shift+V`).

| Export Dialog (Pandoc & Typst) | Specialist Import (TaxoLang & Cooklang) |
| :---: | :---: |
| ![Export Dialog](docs/screenshots/screen_export.jpg) | ![Specialist Import Dialog](docs/screenshots/screen_fach_import.jpg) |

### 🧩 Modular Plugin System (API v2.1)
* **Dedicated Top-Level `Plugins` Menu:** Automatic grouping by category (*Lektorat*, *Quellen & Medien*, *Optik & UI*, *Werkzeuge*, *Audio & Sprache*, *Büro & Post*, *KI*) and dynamic **pinning** of up to 4 favorites in the plugin manager.
* **Live Reload & Nuitka-Ready:** Plugins (`.py`/`.pyc`) are loaded dynamically from `plugins/` or `%APPDATA%\SchreibmaschinePY\plugins\`, isolated on errors, and reloaded without restarting.
* **Bundled Plugins:**
<!-- AUTO:PLUGINS:START -->
  * **Audio & Sprache:** `diktat_transkription.py` (v1.2) — Offline-Diktat & Transkription (whisper.cpp)
  * **Büro & Post:** `word_zu_typst.py` (v1.0.0) — Word-Briefvorlagen-Extraktor
  * **Lektorat:** `feinsatz.py` (v1.2) — Feinsatz & Typografie, `format_pruefung.py` (v1.0) — Import-Formatprüfung & Fußnoten, `komma_lektorat.py` (v1.0) — Komma- & Satzanfang-Hinweise (80/20), `text_core.py` (v1.0) — Text-Analyse-Paket (text_core)
  * **Optik & UI:** `daisy_wheel.py` (v2.0) — Typenrad / Daisy Wheel, `papier_vorschau.py` (v1.0) — Papier-Lesevorschau, `schreibtisch_deko.py` (v1.0) — Schreibtisch- & Papier-Deko, `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay), `theme_editor.py` (v1.0) — Theme-Studio
  * **Quellen & Medien:** `bilder.py` (v2.1) — Bilder & Bildlayouts, `diagramme.py` (v2.0) — Diagramm- & Daten-Werkstatt
  * **Sonstiges:** `bib_editor.py` (v1.0) — BibTeX-Editor, `blindtext.py` (v1.0.0) — Blindtext-Generator, `fuellwoerter.py` (v1.0) — Stilprüfung (Füllwörter & Wiederholungen), `mikrotypografie.py` (v1.3) — Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate), `openthesaurus.py` (v1.1) — OpenThesaurus (Synonyme), `taxo_kasten.py` — taxo_kasten.py, `url_to_bib.py` (v1.3) — URL to Bib
  * **Werkzeuge:** `druckvorstufe.py` (v1.0) — Druckvorstufe (PDF/X), `formel_werkstatt.py` (v1.0) — Formel-Werkstatt, `handbuch.py` (v1.0) — Programm-Handbuch, `jahrbuch.py` (v1.3) — Jahrbuch & Sammelband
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
| **Themes & Mechanics** | `register_theme(theme)`, `register_typebar_renderer(style, draw_fn)`, `register_ruler_action(...)`, `register_desk_renderer(fn)`, `register_paper_renderer(fn)` | Custom themes, 60 FPS typebar/desk/paper renderers, and configurable ruler end-cap actions |
| **Interactive Paper** | `register_element_handler(type, fn)`, `register_hover_provider(type, fn)`, `register_capsule_provider(fn)` | Context handlers, hover tooltips, and custom foldable block capsules for Djot elements (`image`, `citation`, `footnote`, `div:<class>`, …) |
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

# Install dependencies (including native djot_core)
uv sync

# Optional: include local TaxoLang PyO3 bindings (if ../TaxoLang is present)
uv sync --extra taxolang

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
| `Ctrl + J` | Smart join lines (with automatic de-hyphenation) |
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