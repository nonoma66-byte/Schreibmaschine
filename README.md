# ⌨️ SchreibmaschinePY

> 🇩🇪 **Deutsch** | 🇬🇧 [English version](README.en.md) · 🧭 **[Einsteiger-Guide (Komponenten, Speicherplatz & Djot-Beispiele)](docs/EINSTEIGER_GUIDE.md)**

![Version](https://img.shields.io/badge/Version-5.5.0.0-blue)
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

## ✨ Highlights & Funktionen (Stand v5.5.0.0)

<!-- AUTO:RECENT:START -->
### 🆕 Neu in v5.5.0.0 (2026-12-17)
* **Lokales Text-Analyse-Paket `text_core` („Buch-Turbo“, `plugins/text_core.py`, `rust/text-core/`, Spec 022):** 100 % lokales, modulares CPU-Analyse-Paket ohne Cloud-APIs und ohne generative Textumschreibung — entkoppelt über das portable Rust-ONNX-Sidecar (`text-core-sidecar.exe` v0.4.0 mit `ort` + `tokenizers`, streng außerhalb des Nuitka-Kerns). Enthält alle 7 Bausteine (**T0** Sidecar- & Modell-Manager mit Speicherplatz-Check, Speicherbalken & rückstandslosem Entfernen; **T6** `{lang=...}`-Fremdsprachen-Finder für DE/EN/FR/LA/IT/ES inkl. Kontextmenü; **T1** Stummer Komma-Lektor mit striktem Diff-Filter & Diktat-Anbindung; **T4** Verwechslungs-Radar für *das/dass, seid/seit, wieder/wider, viel/fiel, den/denn, …*; **T2** Zero-Shot-NER mit GLiNER INT8 inkl. 1-Klick-Übernahme nach `lexikon.yaml` & `woerterbuch.txt`; **T3** Zeit- & Epochen-Finder mit 1-Klick-Entwürfen in `zeitschiene.yaml`; **T5** ProjektGedächtnis mit inkrementellem Hash-Cache, Notiz-Echo samt `@key` aus `literatur.bib` und kapitelübergreifendem Doppelungs-Radar).
* **Natives Rust-Audiomodul `audio-core` & Theme-Ambience (`rust/audio-core/`, `core/sound.py`, `core/themes.py`, `plugins/theme_editor.py`, `THIRD_PARTY_LICENSES.txt`, Spec 021):** Optionales leichtgewichtiges Rust/PyO3-DSP-Modul mit patentfreien Audio-Codecs (`wav`/`mp3`/`flac`/`ogg` ohne AAC), RNNoise-Sprachfilter (`nnnoiseless`), 6-fach organischen Tipp-Variationen und nahtloser prozeduraler Stereo-Ambience pro Theme (*Kaminfeuer*, *Regen*, *Historiker-Standuhr*, *Sci-Fi-Brummen*, *Steampunk-Uhrwerk*) — steuerbar im Ansicht-Panel, gekoppelt an *Atmosphäre-Effekte* (stumm im Büro-Modus) und direkt im **Theme-Studio** inkl. Probehören auswählbar.
* **Offline-Diktat v1.2 (`plugins/diktat_transkription.py`):** GPU-/CUDA-/Vulkan-Hardware-Berater (automatische Empfehlung passender `whisper.cpp`-Builds), Vorab-Speicherplatzprüfung & Löschverwaltung für Engine und Modelle, Waveform-Fortschrittsanzeige, *Weiterdiktieren*-Button im Live-Overlay, atomare Live→Qualitätspass-Ersetzung ohne Dopplungen, Behebung des Windows-4-KB-`stderr`-Deadlocks im warmen `whisper-server`, Anti-Loop-Filter gegen Whisper-Wiederholungen sowie optionale Anbindung an `text_core` (T1).
* **Buchsatz-, Mikrotypografie- & UI-Feinschliff (`assets/templates/*.typ`, `plugins/mikrotypografie.py`, `plugins/handbuch.py`, `ui/help_dialogs.py`, `ui/main_window.py`):** Verhindert TeX-Ligaturen (`!‘ → ¡` / `?‘ → ¿`) in *New Computer Modern* & allen Typst-Vorlagen, ergänzt automatischen Kursiv-Ausgleich und nicht-umbruchfähigen Haarspalt vor Fuß- & Endnotenziffern nach kursiven Zitaten (`_„Zitat“_[^1]`), erweitert die Mikrotypografie (v1.3) um Kursiv-Zitate (`„_Text_“` → `_„Text“_`) und aufrechte Autoren-Einschübe (`[…]`, `Wortteil[b]`), startet mit einem leeren Blatt, ergänzt das Handbuch um Formel-Werkstatt, Diagramme, Offline-Diktat und `text_core` und gestaltet *Über SchreibmaschinePY* mit Sternbild Gemini, GitHub-Avatar & Leitspruch neu.
<!-- AUTO:RECENT:END -->

### 🖋️ Schreibmaschinen-Gefühl & Atmosphäre
* **60-FPS-Mechanik-Overlay:** Hochrollendes Papierblatt, **interaktives Theme-Lineal** (6 Materialstile inkl. fotorealistischem Antik-Messing & festlichem Weihnachts-Lineal mit Rubin-Kugel-Endknöpfen, Randwarner Spalte 72–80, Auswahl-Schieber & 3+3 frei belegbare End-Knöpfe), Pixmap-Caching für Chassis & Texturen sowie animierte Typenhebel (Vektor, Messing-PNG, Laser, SVG oder Typenrad via Plugin) samt optionalem 1-px-Chassis-Rückstoß und Einschlag-Mikroeffekten.
* **Kuratierte Genre-Themes, Schreibtisch-Deko & Theme-Studio:** *Büro*, *Der Historiker*, *Fantasy / Steampunk*, *Weihnachten / Kaminzimmer* (saisonaler Standard 1. Dez.–6. Jan.), *Sci-Fi*, *Krimi / Noir*, *Papier*, *Sepia* & *Nacht* – live anpassbar im integrierten **Theme-Studio** (WCAG-Kontrast-Ampel, Schriftart, Texturen, Chassis, Sound-Probehören, JSON-Import/-Export, Projekt-Theme) sowie atmosphärisch erweiterbar über **`schreibtisch_deko.py`** (4-Ecken-Rahmen, Requisiten, Kreatives Chaos).
* **Papier-Satzansicht & Zeilenkomfort:** Live-Ausrichtung (`::: zentriert` / `::: rechts`), optionale Blocksatz-Vorschau inkl. Live-Silbentrennung (`\u00AD`) und intelligentes Zeilenverbinden mit De-Hyphenation (`Strg+J`).
* **Live-Soundwechsel & Fokus:** Optionaler Tippsound und Wagenrücklauf-Klingel (über `QtMultimedia`; eigene Theme-Sounds via `generate_theme_sounds.py`), Fokus-Modus (`F8`), Schreibmaschinen-Modus (`F9`), globaler Ruhe-Schalter *Atmosphäre-Effekte*, ausblendbare Leisten (`F11` / `Strg+M`), Befehlspalette (`Strg+P`) und `F1`-Syntaxhilfe.

![SchreibmaschinePY Steampunk Live-Demo (60-FPS-Mechanik, Messing-Lineal & Schreibtisch-Deko)](docs/screenshots/demo_steampunk.webp)

### 📚 Buch- & Projektwerkstatt
* **Projektbaum (`F10`) & `.djpr`-Projektdatei:** Kapitel- und Notizverwaltung per Drag-and-Drop, direktes Öffnen über `.djpr`-Projektmanifeste (inkl. Explorer-Doppelklick), portabler `.zip`-Projekttransport (ohne `.snapshots/`/Cache, mit Zip-Slip-Schutz), YAML-Kopf, Tags, Wortzähler, Autosave und rotierende Snapshots.
* **Autoren-Werkzeuge:** Projektlexikon (Figuren, Orte, Begriffe), Zeitschiene (`zeitschiene.yaml`) mit Kapitelsprung, integrierter Tabelleneditor und Glyphen-Picker (`Strg+G`).
* **Normseiten- & Brief-Trenner:** Optische Seitentrennlinien im Editor (ohne Text-Müll in der `.dj`-Datei) inklusive Live-Seitenzähler in der Statusleiste.
* **Suchen & Ersetzen mit Verlauf & Favoriten:** Lokal (`Strg+F`) und projektweit (`Strg+Umschalt+H`) inkl. Regex (`$1`/`$2`), automatischem Suchverlauf (max. 20) und dauerhaft speicherbaren Favoriten (`regex_patterns.json`, Portable-sicher).

### 🧐 Sprache, Lektorat & Ghostwriter
* **Mehrsprachige Rechtschreibprüfung:** Powered by `spylls` (Hunspell-Wörterbücher), eigenem Projektwörterbuch (`woerterbuch.txt`) und Sprach-Auszeichnungen im Text (`[Wort]{lang=en}`).
* **Ghostwriter:** Ruhige, projektbezogene Wortvervollständigung als blasser Geistertext (Übernahme per `Tab`).
* **Lektorats-Panel:** Verwaltung von unsichtbaren Notizen (`{% Kommentar %}`), Einfügungen (`{+neu+}`) und Streichungen (`{-alt-}`) mit direktem Annehmen/Verwerfen sowie Web-Nachschlagen (Duden, Wiktionary, Wikipedia).

### 🖨️ Professioneller Export & Import (Pandoc, Typst & Fach-Import)
* **Buch- & Dokument-Export mit Druckvorstufe, E-Book-PDF & klugen Dateinamen:** Buch-PDF (Typst), **PDF/X-3 / PDF/X-1a / PDF/X-4 Druckvorstufe** sowie kompakte **E-Book- / E-Mail-Korrektur-PDF** (`-dPDFSETTINGS=/ebook`, 150 dpi RGB) über Ghostscript-Sidecar mit CMYK-ICC-Profilen, RGB→CMYK-Bildwandlung, Beschnittzugabe & Preflight, **DOCX (Microsoft Word)**, ePub, HTML-Mini-CMS, ODT, LaTeX, ICML und Markdown — mit zweistufigen Vorgaben (`settings.json`/`projekt.yaml`), automatischem Kapitel-Dateinamen (`<Projekt>_<Kapitel>.pdf`), Typst-zu-HTML-Brücke sowie Offline-Caching von Online-Bildern.
* **Zentraler Ressourcen-Downloader (SHA-256-geprüft):** Nachladen von Hunspell-Wörterbüchern (`de_DE`/`en_GB`/`fr_FR`), OpenThesaurus, CSL-Zitierstilen und ECI-ICC-Farbprofilen direkt aus dem Programm heraus (mit Prüfsummen-Verifizierung und sofortigem Live-Neuladen).
* **Umschaltbare Papier-Lesevorschau (`F5`):** Sofortige gerenderte Buch- & Schreibmaschinen-Leseansicht (natives Rust `djot_core.render_html`), wahlweise als Reinfassung oder mit sichtbarem Lektorat, inkl. Blocksatz, Zoom, BibTeX-Kurzzitaten und Offline-Tabellen.
* **DIN-5008-Geschäftsbrief & Word-Extraktor:** Editierbare Typst-Briefvorlagen (inkl. Benutzer-Vorlagen in `%APPDATA%\SchreibmaschinePY\templates\`), Brief-Metadaten, Absender-/Fußzeilen-Profile sowie **Word-Briefvorlagen-Extraktor** (`.dotx`/`.docx` → DIN-5008-/freies Typst-Layout inkl. Blindtext-PDF-Sichtprobe).
* **Dynamischer Typst-`@param`-Rückkanal:** `.typ`-Vorlagen können eigene `sys.inputs`-Stellschrauben deklarativ im Kopfbereich beschreiben (z. B. `buch_artikel_a4.typ`), die der Export-Dialog automatisch als passende Bedienelemente einblendet.
* **Quellen & Literaturverzeichnis:** Projektbezogene `.bib`-Verwaltung und automatisches Zitieren über Pandoc `--citeproc` inkl. Lua-Filter für Djot-Zitate.
* **Fachdaten-Import (TaxoLang v0.2.0 & Cooklang):** Einheitliche JSON- & Jinja2-Pipeline für **TaxoLang** (`.taxo`, `.taxo.list`, `.taxo.inv` sowie ganze Sammlungsordner inkl. Stammbaum-Sortierung, Djot-/Mermaid-Übersicht und Sammlungs-Prüfung über natives PyO3-Modul `taxolang` mit CLI-Fallback) und **Cooklang** (`.cook`, inkl. Portionsskalierung, Einheiten-Normalisierung und Warenkunde-Synonym-Abgleich direkt gegen JSON oder TaxoLang-Ordner).
* **Import, Formatprüfung & Fußnoten-Werkzeuge:** Import von `.docx`, `.odt`, `.html` und `.md` nach Djot, *„Bereinigt als Djot einfügen“* (`Strg+Umschalt+V`) sowie der 2-Tab-Assistent **Import-Formatprüfung & Fußnoten-Bereinigung** (sichere Struktur-Fixes, sequenzielle Fußnoten-Neunummerierung & Offline-Übernahme von Literatur-Fußnoten nach `literatur.bib`).

| Export-Dialog (Pandoc & Typst) | Fachdaten-Import (TaxoLang & Cooklang) |
| :---: | :---: |
| ![Exportieren-Dialog](docs/screenshots/screen_export.jpg) | ![Fachdaten-Import-Dialog](docs/screenshots/screen_fach_import.jpg) |

### 🧩 Modulares Plugin-System (API v2.1)
* **Eigenes Top-Level-Menü `Plugins`:** Automatische Gruppierung nach Kategorien (*Lektorat*, *Quellen & Medien*, *Optik & UI*, *Werkzeuge*, *Audio & Sprache*, *Büro & Post*, *KI*) sowie dynamisches **Anpinnen** von bis zu 4 Favoriten im Plugin-Manager.
* **Live-Neuladen & Nuitka-Tauglichkeit:** Plugins (`.py`/`.pyc`) werden dynamisch aus `plugins/` bzw. `%APPDATA%\SchreibmaschinePY\plugins\` geladen, bei Fehlern isoliert abgefangen und ohne Neustart neu geladen.
* **Bereits enthaltene Plugins:**
<!-- AUTO:PLUGINS:START -->
  * **Audio & Sprache:** `diktat_transkription.py` (v1.2) — Offline-Diktat & Transkription (whisper.cpp)
  * **Büro & Post:** `word_zu_typst.py` (v1.0.0) — Word-Briefvorlagen-Extraktor
  * **Lektorat:** `feinsatz.py` (v1.2) — Feinsatz & Typografie, `format_pruefung.py` (v1.0) — Import-Formatprüfung & Fußnoten, `komma_lektorat.py` (v1.0) — Komma- & Satzanfang-Hinweise (80/20), `text_core.py` (v1.0) — Text-Analyse-Paket (text_core)
  * **Optik & UI:** `daisy_wheel.py` (v2.0) — Typenrad / Daisy Wheel, `papier_vorschau.py` (v1.0) — Papier-Lesevorschau, `schreibtisch_deko.py` (v1.0) — Schreibtisch- & Papier-Deko, `shortcut_drawer.py` (v1.0) — Shortcut-Spickzettel (Overlay), `theme_editor.py` (v1.0) — Theme-Studio
  * **Quellen & Medien:** `bilder.py` (v2.1) — Bilder & Bildlayouts, `diagramme.py` (v2.0) — Diagramm- & Daten-Werkstatt
  * **Sonstiges:** `bib_editor.py` (v1.0) — BibTeX-Editor, `blindtext.py` (v1.0.0) — Blindtext-Generator, `fuellwoerter.py` (v1.0) — Stilprüfung (Füllwörter & Wiederholungen), `mikrotypografie.py` (v1.3) — Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate), `openthesaurus.py` (v1.1) — OpenThesaurus (Synonyme), `url_to_bib.py` (v1.3) — URL to Bib
  * **Werkzeuge:** `druckvorstufe.py` (v1.0) — Druckvorstufe (PDF/X), `formel_werkstatt.py` (v1.0) — Formel-Werkstatt, `handbuch.py` (v1.0) — Programm-Handbuch, `jahrbuch.py` (v1.3) — Jahrbuch & Sammelband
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
| **Themes & Mechanik** | `register_theme(theme)`, `register_typebar_renderer(style, draw_fn)`, `register_ruler_action(...)`, `register_desk_renderer(fn)`, `register_paper_renderer(fn)` | Eigene Themes, 60-FPS-Typenhebel-, Schreibtisch- & Papier-Renderer sowie belegbare Lineal-Endknöpfe |
| **Interaktives Papier** | `register_element_handler(type, fn)`, `register_hover_provider(type, fn)`, `register_capsule_provider(fn)` | Kontext-Handler, Hover-Tooltips und eigene faltbare Block-Kapseln für Djot-Elemente (`image`, `citation`, `footnote`, `div:<klasse>`, …) |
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

# Abhängigkeiten installieren (inkl. nativem djot_core)
uv sync

# Optional mit lokalen TaxoLang-PyO3-Bindings (sofern ../TaxoLang vorhanden)
uv sync --extra taxolang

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
| `Strg + J` | Zeilen intelligent verbinden (inkl. Worttrennungs-Bereinigung) |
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
├── generate_theme_sounds.py             # Generator für die 14 Theme-WAV-Sounds (inkl. Weihnachten)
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