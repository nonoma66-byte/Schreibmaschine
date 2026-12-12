# ⌨️ SchreibmaschinePY

> 🇩🇪 **Deutsch** | 🇬🇧 [English version](README.en.md)

![Version](https://img.shields.io/badge/Version-5.0.0.0-blue)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt)-41CD52?logo=qt&logoColor=white)
![Markup](https://img.shields.io/badge/Markup-Djot-8A2BE2)
![Satz](https://img.shields.io/badge/Export-Pandoc%20%26%20Typst-239DAD)
![Plugin-API](https://img.shields.io/badge/Plugin--API-v2.1-F59E0B)
![Lizenz](https://img.shields.io/badge/Lizenz-MIT-green)

**SchreibmaschinePY** ist ein ablenkungsarmer **Djot-Editor** und eine vollwertige **Buch- & Schreibwerkstatt** für Romane, Sachbücher, wissenschaftliche Arbeiten und DIN-5008-Geschäftsbriefe.

Die Anwendung verbindet das ruhige, fokussierte Gefühl einer echten mechanischen Schreibmaschine mit modernen Autoren-Werkzeugen, einem modularen Plugin-System (**API v2.1**) und professionellem Buch- und Briefsatz über **Pandoc** und **Typst** – vollständig auf Basis offener, menschenlesbarer Plaintext-Dateien (`.dj`, `.yaml`, `.bib`).

---

## 🤝 Über dieses Projekt: Ein „Eine-KI-ein-Mann-Projekt“

> *„Developed by Gemini and a Human“*

**SchreibmaschinePY** entstand als echtes **Learning-by-Doing-Projekt** aus Neugier an modernen Text-Werkzeugen:
* Neue, saubere Auszeichnungssprachen wie **[Djot](https://djot.net/)** praktisch kennenlernen,
* endlich einmal professionellen Buch- und Briefsatz mit **[Typst](https://typst.app/)** ausprobieren,
* und ausloten, was heute im Zusammenspiel zwischen Mensch und KI möglich ist, wenn man eine Idee Schritt für Schritt zu einer ausgewachsenen Desktop-Anwendung ausbaut.

Entwickelt wird das Projekt gemeinsam im Tandem mit **[Google Gemini](https://gemini.google.com/)** als Programmier-Co-Pilot – von der Architektur über Python/PySide6, Lua-Filter und Typst-Vorlagen bis hin zur Nuitka-Build-Pipeline. Wenn du neugierig bist, wie sich so ein gemeinsamer Workflow anfühlt, schau gern selbst einmal bei [Gemini](https://gemini.google.com/) vorbei.

---

![SchreibmaschinePY Hauptansicht](docs/screenshots/screen_01.jpg)

---

## ✨ Highlights & Funktionen (Stand v5.0.0.0)

<!-- AUTO:RECENT:START -->
### 🆕 Neu in v5.0.0.0 (2026-12-12)
* **Native Djot-Parser-Engine (`djot_core`, Rust/PyO3 + `jotdown`):** Lokale, MIT-lizenzierte Rust-Erweiterung (`djot_core/`, eingebunden über `pyproject.toml`/`uv` und Nuitka) mit O(N)-Unicode- & Qt-UTF-16-Offsets, YAML-Frontmatter-Erkennung und 100 % sicherem Graceful Fallback (`core/djot_engine.py`).
* **Hybrid-WYSIWYG & Live-Kontext (`core/document_analyzer.py`, `ui/editor.py`, `ui/tools_panel.py`, `plugins/feinsatz.py`):** Entprellter `DocumentAnalyzer` (120 ms, `contentsChange`-Schutz), live mitlaufende Format-Buttons, benutzerfreundliche, fehlerverzeihende Smart-Toggles (Entpacken statt Doppelverschachtelung, exklusiver Ausrichtungswechsel `links`/`zentriert`/`rechts`, Erhalt markierten Textes bei Strukturblöcken) sowie AST-gestütztes Syntax-Highlighting mit präzisem Syntax-Concealing & Block-Diff-Rehighlighting (`ui/highlighter.py`, `core/djot_parser.py`).
* **Block-Kapseln & Interaktives Papier (`ui/capsule_manager.py`, `ui/hover_preview.py`):** Theme-konformes Folding für mehrzeilige `=typst`-Blöcke, `::: bildreihe` und Einzelbilder (Aufklappen via `[▸ Quelltext]` / `Strg+Umschalt+K`, überspringende Pfeiltasten-Navigation, atomares Löschen in einem Undo-Schritt), asynchrone gecachte Typst-SVG-Hover-Vorschauen (`QSvgRenderer`), Bild-Thumbnails, Fußnoten-/BibTeX-Tooltips sowie scharfgeschaltete Plugin-API-v2.1-Hooks (`hover_providers` & `element_handlers` für Tabellen, Bilder, BibTeX).
* **Typst-HTML-Brücke, DOCX-Export & ausgelagerte Lua-Filter (`core/typst_bridge.py`, `assets/lua/`):** Alle 5 Pandoc-Lua-Filter sauber nach `assets/lua/` ausgelagert; neuer `typst compile --features html --format html`-Pre-Processor übersetzt `=typst`-Blöcke rückwärts für weiterbearbeitbare Word- (`.docx`), ODT-, ePub-, HTML- und ICML-Exporte (mit Offline-Fallback über `core/tables.py`); neues Exportziel **DOCX (Microsoft Word)**.
* **Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`, `ui/fach_import_dialog.py`, `tools/cook2json/`):** Fachdaten-Import für **TaxoLang (`.taxo`)** und **Cooklang (`.cook`)** über externe MIT-Binaries (`taxolang.exe`/`taxo.exe`, neues Rust-CLI `cook2json.exe`), Cooklang-Portionsskalierung, Einheiten-Normalisierung, Warenkunde-Synonym-/Alias-Abgleich und Jinja2-Templates in `assets/import_templates/` (mit Benutzer-Overrides in AppData und `| djot`-Escaping).
* **Ökosystem-Baukasten (Spec 004 komplett):** Zentrales `APP_NAME` (inkl. Portable-Support für `themes/`), eigenständiges wiederverwendbares `ui/typst_params_widget.py` sowie Theme-Anpassung für `plugins/bib_editor.py` und `ui/fach_import_dialog.py`.
<!-- AUTO:RECENT:END -->

### 🖋️ Schreibmaschinen-Gefühl & Atmosphäre
* **60-FPS-Mechanik-Overlay:** Hochrollendes Papierblatt, fest verankertes Acryl-Zeilenlineal, Pixmap-Caching für Chassis & Texturen sowie animierte Typenhebel (Vektor, Messing, Laser, PNG/SVG oder Typenrad via Plugin).
* **5 kuratierte Genre-Themes + Projekt- & eigene Themes:** *Papier/Büro*, *Der Historiker*, *Fantasy / Steampunk*, *Sci-Fi* und *Krimi / Noir* – erweiterbar über eigene `.json`-Themes oder Plugins sowie optional fest pro Projekt (`projekt.yaml`) mit automatischem Theme-Wechsel beim Öffnen/Schließen.
* **Live-Soundwechsel:** Optionaler Tippsound und Wagenrücklauf-Klingel (über `QtMultimedia`; eigene Theme-Sounds lassen sich über `generate_theme_sounds.py` generieren).
* **Ablenkungsfreies Schreiben:** Fokus-Modus (`F8`), Schreibmaschinen-Modus mit fester Schreiblinie (`F9`), ausblendbare Leisten (`F11` / `Strg+M`), Befehlspalette (`Strg+P`) und F1-Syntaxhilfe.

### 📚 Buch- & Projektwerkstatt
* **Projektbaum (`F10`) & `.djpr`-Projektdatei:** Kapitel- und Notizverwaltung per Drag-and-Drop, direktes Öffnen über `.djpr`-Projektmanifeste (inkl. Explorer-Doppelklick), portabler `.zip`-Projekttransport (ohne `.snapshots/`/Cache, mit Zip-Slip-Schutz), YAML-Kopf, Tags, Wortzähler, Autosave und rotierende Snapshots.
* **Autoren-Werkzeuge:** Projektlexikon (Figuren, Orte, Begriffe), Zeitschiene (`zeitschiene.yaml`) mit Kapitelsprung, integrierter Tabelleneditor und Glyphen-Picker (`Strg+G`).
* **Normseiten- & Brief-Trenner:** Optische Seitentrennlinien im Editor (ohne Text-Müll in der `.dj`-Datei) inklusive Live-Seitenzähler in der Statusleiste.
* **Suchen & Ersetzen mit Verlauf & Favoriten:** Lokal (`Strg+F`) und projektweit (`Strg+Umschalt+H`) inkl. Regex (`$1`/`$2`), automatischem Suchverlauf (max. 20) und dauerhaft speicherbaren Favoriten (`regex_patterns.json`, Portable-sicher).

### 🧐 Sprache, Lektorat & Ghostwriter
* **Mehrsprachige Rechtschreibprüfung:** Powered by `spylls` (Hunspell-Wörterbücher), eigenem Projektwörterbuch (`woerterbuch.txt`) und Sprach-Auszeichnungen im Text (`[Wort]{lang=en}`).
* **Ghostwriter:** Ruhige, projektbezogene Wortvervollständigung als blasser Geistertext (Übernahme per `Tab`).
* **Lektorats-Panel:** Verwaltung von unsichtbaren Notizen (`{% Kommentar %}`), Einfügungen (`{+neu+}`) und Streichungen (`{-alt-}`) mit direktem Annehmen/Verwerfen sowie Web-Nachschlagen (Duden, Wiktionary, Wikipedia).

### 🖨️ Professioneller Export & Import (Pandoc & Typst)
* **Buch- & Dokument-Export mit zweistufigen Vorgaben:** Buch-PDF (Typst), ePub, HTML-Mini-CMS, ODT, LaTeX, ICML und Markdown — mit getrennten globalen Export-Standardwerten (`settings.json`) und Projekt-Überschreibungen (`projekt.yaml`). Online-Bilder (`http`/`https`) werden vor dem Typst-Lauf automatisch lokal zwischengespeichert (inkl. Offline-Fallback).
* **Dynamischer Typst-`@param`-Rückkanal:** `.typ`-Vorlagen können eigene `sys.inputs`-Stellschrauben deklarativ im Kopfbereich beschreiben (z. B. `buch_artikel_a4.typ`), die der Export-Dialog automatisch als passende Bedienelemente einblendet.
* **DIN-5008-Geschäftsbrief:** Editierbare Typst-Briefvorlagen inkl. rechter Info-Spalte, Brief-Metadaten im Projektbaum sowie speicherbaren Absender- und 1–3-spaltigen Fußzeilen-Profilen.
* **Quellen & Literaturverzeichnis:** Projektbezogene `.bib`-Verwaltung und automatisches Zitieren über Pandoc `--citeproc` inkl. Lua-Filter für Djot-Zitate.
* **Import & Bereinigung:** Import von `.docx`, `.odt`, `.html` und `.md` nach Djot sowie *„Bereinigt als Djot einfügen“* aus der Zwischenablage (`Strg+Umschalt+V`).

### 🧩 Modulares Plugin-System (API v2.1)
* **Eigenes Top-Level-Menü `Plugins`:** Automatische Gruppierung nach Kategorien (*Lektorat*, *Quellen & Medien*, *Optik & UI*, *Werkzeuge*, *Audio & Sprache*, *Büro & Post*, *KI*) sowie dynamisches **Anpinnen** von bis zu 4 Favoriten im Plugin-Manager.
* **Live-Neuladen & Nuitka-Tauglichkeit:** Plugins (`.py`/`.pyc`) werden dynamisch aus `plugins/` bzw. `%APPDATA%\SchreibmaschinePY\plugins\` geladen, bei Fehlern isoliert abgefangen und ohne Neustart neu geladen.
* **Bereits enthaltene Plugins:**
<!-- AUTO:PLUGINS:START -->
  * **Lektorat:** `feinsatz.py` (v1.2) — Feinsatz & Typografie, `komma_lektorat.py` (v1.0) — Komma- & Satzanfang-Hinweise (80/20)
  * **Optik & UI:** `daisy_wheel.py` (v2.0) — Typenrad / Daisy Wheel, `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay)
  * **Quellen & Medien:** `bilder.py` (v2.0) — Bilder & Bildlayouts
  * **Sonstiges:** `bib_editor.py` (v1.0) — BibTeX-Editor, `blindtext.py` (v1.0.0) — Blindtext-Generator, `chassis_picker.py` (v1.1) — Chassis-Auswahl & Tester, `fuellwoerter.py` (v1.0) — Stilprüfung (Füllwörter & Wiederholungen), `mikrotypografie.py` (v1.2) — Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate), `openthesaurus.py` (v1.1) — OpenThesaurus (Synonyme), `url_to_bib.py` (v1.3) — URL to Bib
  * **Werkzeuge:** `handbuch.py` (v1.0) — Programm-Handbuch, `jahrbuch.py` (v1.3) — Jahrbuch & Sammelband
<!-- AUTO:PLUGINS:END -->

---

## 🔌 Plugin-API v2.1 — Schnittstellen & Hooks

Jedes Plugin ist eine eigenständige `.py`-Datei im Ordner `plugins/` mit optionalem `PLUGIN_META`-Dictionary und einer Funktion `register(ctx: AppContext)`.

### Metadaten (`PLUGIN_META`)
| Feld | Typ | Bedeutung |
| :--- | :--- | :--- |
| `name`, `version`, `description` | `str` | Anzeige im Dialog **Plugins verwalten…** |
| `category` | `str` | Kategorie-Untermenü im `Plugins`-Menü (Fallback: `"Sonstiges"`) |
| `admin_only` | `bool` | Blendet reine Einrichtungs-/Admin-Plugins ohne `--admin` aus |
| `modes` | `list[str]` | Begrenzt das Plugin auf bestimmte Modi (z. B. `["publication"]` oder `["office"]`) |

### `AppContext` (`ctx`) — Verfügbare Schnittstellen
| Bereich | Methoden / Eigenschaften | Aufgabe |
| :--- | :--- | :--- |
| **Kern & Status** | `ctx.window`, `ctx.editor`, `ctx.project`, `ctx.current_doc`, `ctx.theme`, `ctx.bib_path`, `ctx.lexicon`, `ctx.timeline`, `ctx.regex_store`, `ctx.is_admin`, `ctx.app_mode`, `ctx.data_dir` | Direkter Zugriff auf aktive App-Objekte, Regex-Favoriten, Rechte-/Modus-Status und beschreibbaren Datenordner |
| **Editor & Text** | `get_text()`, `get_selection()`, `insert_text()`, `replace_selection()`, `set_highlights(ranges, color)`, `clear_highlights()`, `add_completer_words(words)` | Text lesen/einfügen, farbige Markierungen setzen und den Ghostwriter füttern |
| **Menü, UI & Ansichten** | `add_command(...)`, `get_all_commands()`, `add_context_menu_hook(fn)`, `add_panel_tab(side, widget, title)`, `add_panel_button(panel, label, cb)`, `add_status_widget(widget)`, `register_view_mode(...)`, `switch_view_mode(id)`, `show_status(msg)` | Befehle (Menü, `Strg+P`, Shortcut), Kontextmenü, Seitenpanel-Tabs/-Buttons, Statusleisten-Widgets & eigene Ansichten im `QStackedWidget` |
| **Themes & Mechanik** | `register_theme(theme)`, `register_typebar_renderer(style, draw_fn)` | Eigene Themes und 60-FPS-Typenhebel-/Effekt-Renderer |
| **Interaktives Papier** | `register_element_handler(type, fn)`, `register_hover_provider(type, fn)` | Kontext-Handler und Hover-Tooltips für Djot-Elemente (`image`, `citation`, `footnote`, …) |
| **Export, Import & Bib** | `register_export_preprocessor(fn, priority=50)`, `register_import_postprocessor(fn, priority=50)`, `register_metadata_schema(id, title, fields)`, `add_bib_entry(type, key, fields)` | Vor-/Nachbearbeitung in `core/exporter.py` (inkl. `ExportOptions.extra_typst_files`, `extra_css`, `extra_lua_filters`), Metadaten-Schemas und dublettensicheres Schreiben in `literatur.bib` |
| **Events & Lebenszyklus** | `ctx.on(event, cb)`, `ctx.on_unload(cb)` | Events: `on_project_opened`, `on_document_opened`, `on_document_saved`, `on_text_changed_debounced`, `on_export_options`, `on_after_export`, `on_theme_changed` + sauberes Aufräumen beim Neuladen/Beenden |
| **Threads & Config** | `run_background(fn, on_done, on_error)`, `load_config()` / `save_config()`, `load_project_config()` / `save_project_config()` | Zentraler `QThread`-Helfer sowie globale (JSON in `%APPDATA%`/Portable) und projektbezogene (`projekt.yaml`) Einstellungen |

### Minimalbeispiel für ein Plugin (API v2.1)
```python
PLUGIN_META = {
    "name": "Mein Beispiel-Plugin",
    "version": "1.0",
    "category": "Werkzeuge",
    "description": "Kleines Beispiel für die Plugin-API v2.1.",
}

def register(ctx):
    ctx.add_command(
        title="Wortzahl in Statusleiste anzeigen",
        callback=lambda: ctx.show_status(f"Wörter: {len(ctx.get_text().split())}"),
        shortcut="Ctrl+Alt+W",
        keywords="statistik woerter beispiel",
    )
```

---

## 🚀 Installation & Start

### Option 1: Windows-Installer oder Portable-Version
Über die Build-Pipeline entstehen eine benutzerbezogene Setup-Datei (ohne Administratorrechte) sowie eine portable ZIP-Version:
* **Installer:** `SchreibmaschinePY_Setup.exe` (installiert unter `%LOCALAPPDATA%\Programs\SchreibmaschinePY`, speichert Einstellungen unter `%APPDATA%\SchreibmaschinePY\`, bietet optionale `.dj`- & `.djpr`-Dateiverknüpfungen und direkten Download von Pandoc & Typst).
* **Portable:** `SchreibmaschinePY_Portable.zip` (enthält eine `portable.flag`, sodass alle Einstellungen und Plugin-Daten direkt im Programmordner bleiben).

### Option 2: Aus dem Quellcode starten (Entwicklung)
Voraussetzung ist **Python 3.14** (empfohlen über [uv](https://docs.astral.sh/uv/)).

```bash
# Repository klonen
git clone https://github.com/nonoma66-byte/SchreibmaschinePY.git
cd SchreibmaschinePY

# Abhängigkeiten installieren (PySide6, PyYAML, spylls)
uv pip install -r requirements.txt

# Anwendung starten
uv run python main.py
```

### Optionale Zusatzprogramme (für Export & Import)
Für den Export nach PDF, ePub, Word/ODT oder HTML nutzt SchreibmaschinePY externe Open-Source-Werkzeuge:
* **[Pandoc](https://pandoc.org/)** (Konvertierung, Import & `--citeproc`)
* **[Typst](https://typst.app/)** (Buch-PDF & DIN-5008-Briefe)
* Optional: **[MiKTeX](https://miktex.org/) / LaTeX**

Unter Windows können diese direkt über den Installer oder das beiliegende Skript `Zusatzprogramme_installieren.cmd` (via `winget`, ohne Admin-Rechte) eingerichtet werden. Die Pfade lassen sich in der App unter `Strg+,` (*Einstellungen → Externe Programme*) automatisch erkennen.

---

## ⌨️ Wichtige Tastenkürzel

| Tastenkürzel | Funktion |
| :--- | :--- |
| `Strg + P` | Befehlspalette öffnen (Kern- & Plugin-Befehle) |
| `F1` | Djot-Syntax-Spickzettel & Hilfe |
| `Strg + ,` | Programmeinstellungen öffnen |
| `Strg + O` / `Strg + S` | Datei öffnen / speichern |
| `Strg + B` / `Strg + I` | **Fett** (`*Text*`) / *Kursiv* (`_Text_`) |
| `Strg + Umschalt + F` | Neue nummerierte Fußnote einfügen (`[^1]`) |
| `Strg + G` | Glyphen- & Sonderzeichen-Picker |
| `Strg + Umschalt + V` | Bereinigt als Djot aus der Zwischenablage einfügen |
| `Strg + F` / `Strg + Umschalt + H` | Suchen/Ersetzen (Dokument / Projektweit) |
| `F8` / `F9` | Fokus-Modus / Schreibmaschinen-Modus umschalten |
| `F10` / `F11` / `Strg + M` | Projektbaum / Leiste / Menüleiste ein- & ausblenden |

---

## 🏗️ Projektstruktur (Überblick)

```text
SchreibmaschinePY/
├── main.py                              # Einstiegspunkt, Doppelklick-Öffnen & Splash-Screen
├── build.ps1 / installer.iss            # Nuitka (--standalone), Inno Setup & Portable-ZIP
├── Zusatzprogramme_installieren.cmd     # Interaktiver winget-Helfer für Pandoc, Typst & MiKTeX
├── generate_theme_sounds.py             # Generator für die 12 Theme-WAV-Sounds
├── core/                                # Kernlogik (Projekt, Dokument, Exporter, Plugin-API v2.1, Themes, Sound, Rechtschreibung)
├── ui/                                  # PySide6-Oberfläche (Editor, Projektbaum, Dialoge, Highlighter)
├── plugins/                             # Erweiterungen (Lektorat, BibTeX, Bilder, Optik, Werkzeuge)
├── assets/                              # Vorlagen (Typst/CSS/CSL), Wörterbücher, i18n, Themes, Sounds & Icons
├── tools/generate_docs.py               # AST- & Typst-Generator für die aufgeteilte Code-Referenz
└── docs/                                # Spezifikationen (specs/) & Code-Referenz (CODE_REFERENZ.md + referenz/)
```

> 📖 **Code- & Vorlagen-Referenz:** Die automatisch generierte Übersicht nach Bereichen (`root`, `core`, `ui`, `plugins`, `assets`) liegt unter [`docs/CODE_REFERENZ.md`](docs/CODE_REFERENZ.md).

---

## 📦 Eigenes Windows-Build erstellen

SchreibmaschinePY ist vollständig **Nuitka-tauglich** (`--standalone`). Mit PowerShell lässt sich ein kompletter Release-Build (EXE + Installer + Portable ZIP) in einem Durchlauf erzeugen (die Version wird automatisch aus `snap_config.ini` gelesen):

```powershell
# Kompletter Build (Nuitka + Inno Setup + Portable ZIP)
.\build.ps1

# Sauberer Neubau (löscht vorher alte Build-Artefakte)
.\build.ps1 -Clean

# Nur Installer & Portable ZIP neu packen (ohne Nuitka)
.\build.ps1 -SkipNuitka
```

---

## 🗺️ Ausblick (Roadmap)

* **Neue v2.1-Plugins:** Import-Formatprüfung (`format_pruefung.py`), Fußnoten-Bereinigung mit BibTeX-Überführung, Shortcut-Spickzettel, Sound-Picker, Theme-Studio sowie optionales Offline-Diktat & Audio-Transkription (Whisper-Sidecar).
* **Interaktives Papier & Vorschau:** Minimierbare Djot-Marker im Editor, einklappbare Tabellen-Karten, Hover-Tooltips und umschaltbare Papier-Vorschau via `jotdown`.
* **Projekt- & Export-Komfort:** `.djpr`-Projektmanifest, portabler `.zip`-Projekttransport, zweistufige Export-Defaults und dynamischer Typst-Rückkanal.
* **Büro- & Post-Modus (`BriefmaschinePY`):** Schlanker Modus bzw. zweites Build-Ziel derselben Codebasis speziell für Behörden- und Geschäftspost (inkl. PDF/A, `.djtpl`-Abteilungspaketen und anpassbarem Splash-Branding).

---

### 📚 Wörterbücher & Thesaurus (`assets/dicts/`)
Aus Lizenzgründen (z. B. LGPL bei vielen Hunspell- und OpenThesaurus-Wörterbüchern) werden externe Wörterbücher nicht fest mit dem Release oder Installer ausgeliefert. Du kannst sie jederzeit selbst ergänzen:

* **Rechtschreibprüfung (Hunspell):** Lege passende `.dic`- und `.aff`-Dateien im Ordner `assets/dicts/` ab (z. B. `de_DE.dic` + `de_DE.aff`, `en_GB.dic` + `en_GB.aff`, `fr_FR.dic` + `fr_FR.aff`) und weise Sprach-Tags (`{lang=...}`) unter **Strg+,** (*Programmeinstellungen → Wörterbücher*) zu.
* **Projektwörterbuch:** Eigene Namen oder Fachbegriffe lassen sich direkt per Rechtsklick in die projektbezogene `woerterbuch.txt` übernehmen.
* **Thesaurus:** Für Synonyme kann bei Bedarf eine lokale `openthesaurus.txt` (samt eigener Lizenzdatei) in `assets/dicts/` abgelegt werden.

---

## 📄 Lizenz & Drittanbieter

Veröffentlicht unter der **MIT-Lizenz** (Details siehe [`LICENSE.txt`](LICENSE.txt); Auslieferung *„AS IS“* ohne Gewährleistung).  
SchreibmaschinePY baut auf Open-Source-Projekten auf: **Python**, **PySide6 (Qt)**, **PyYAML**, **spylls**, **OpenThesaurus**, **Hunspell** sowie den optionalen externen Werkzeugen **Pandoc** und **Typst**.