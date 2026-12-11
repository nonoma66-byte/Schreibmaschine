# Code-Referenz: Kernlogik (`core/`)

> **Version:** `v4.5.2.0` | **Module:** 20 | [← Zurück zum Index](../CODE_REFERENZ.md)

UI-entkoppelte Kernmodule für Projekte, Dokumente, Export/Import, Tabellen, Typografie und Plugins.

## Inhaltsverzeichnis

- [`core/__init__.py`](#core-init-py) (0 Z.)
- [`core/completer.py`](#corecompleterpy) (87 Z.)
- [`core/djot_parser.py`](#coredjot-parserpy) (119 Z.)
- [`core/document.py`](#coredocumentpy) (100 Z.)
- [`core/exporter.py`](#coreexporterpy) (1842 Z.)
- [`core/i18n.py`](#corei18npy) (93 Z.)
- [`core/lexicon.py`](#corelexiconpy) (261 Z.)
- [`core/pagination.py`](#corepaginationpy) (83 Z.)
- [`core/plugins.py`](#corepluginspy) (979 Z.)
- [`core/project.py`](#coreprojectpy) (506 Z.)
- [`core/regex_store.py`](#coreregex-storepy) (288 Z.) — Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).
- [`core/settings.py`](#coresettingspy) (515 Z.)
- [`core/sound.py`](#coresoundpy) (113 Z.)
- [`core/spellchecker.py`](#corespellcheckerpy) (197 Z.)
- [`core/tables.py`](#coretablespy) (1966 Z.) — Reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Schicht für Tabellen
- [`core/themes.py`](#corethemespy) (463 Z.)
- [`core/timeline.py`](#coretimelinepy) (236 Z.)
- [`core/typography.py`](#coretypographypy) (96 Z.)
- [`core/typst_params.py`](#coretypst-paramspy) (377 Z.) — Deklarativer Typst-Rückkanal-Parser (// @param ...).
- [`core/typst_runner.py`](#coretypst-runnerpy) (116 Z.)

---

## `core/__init__.py`

---

## `core/completer.py`

### Klassen

#### `class GhostwriterCompleter` *(Z. 10)*

Projektbezogene Wortvervollständigung („Ghostwriter“):
Speist sich aus Projektwörterbuch (woerterbuch.txt) sowie längeren Wörtern
aus dem aktuellen Manuskript und liefert den fehlenden Wortrest als Geistertext.

- **`__init__(self, min_prefix: int = 3, min_doc_word_len: int = 6)`**
- **`set_priority_words(self, words: set[str] | list[str]) -> None`**
  > Setzt bevorzugte Begriffe (Eigennamen, Orte, Fachbegriffe aus woerterbuch.txt).
- **`update_from_text(self, text: str) -> None`**
  > Aktualisiert den lebenden Wort-Index aus dem aktuellen Dokument.
- **`add_project_files(self, paths: list[Path]) -> None`**
  > Erweitert die bevorzugten Wörter um längere Begriffe aus anderen Projektdateien.
- **`suggest_suffix(self, prefix: str) -> str | None`**
  > Gibt den noch fehlenden Rest des besten passenden Wortes zurück
  > (oder None, wenn kein sinnvoller Vorschlag existiert).

---

## `core/djot_parser.py`

### Klassen

#### `class Heading` *(dataclass)* *(Z. 8)*

- **Felder:** `level: int`, `text: str`, `line: int`, `offset: int`

#### `class EditorialNote` *(dataclass)* *(Z. 16)*

- **Felder:** `text: str`, `line: int`, `start: int`, `end: int`

#### `class EditorialItem` *(dataclass)* *(Z. 24)*

- **Felder:** `kind: str`, `text: str`, `line: int`, `start: int`, `end: int`

#### `class FootnoteRef` *(dataclass)* *(Z. 33)*

- **Felder:** `label: str`, `line: int`, `start: int`, `end: int`, `is_definition: bool`

### Funktionen

- **`extract_headings(text: str) -> list[Heading]`** *(Z. 57)*
  > Liest alle Djot-Überschriften (# bis ######) inkl. Zeile und Position aus.
- **`extract_notes(text: str) -> list[EditorialNote]`** *(Z. 72)*
  > Liest alle Lektorats-Kommentare ({% ... %}) aus.
- **`extract_editorial_items(text: str) -> list[EditorialItem]`** *(Z. 87)*
  > Liest alle Lektorats-Markierungen ({% %}, {= =}, {+ +}, {- -}) chronologisch aus.
- **`extract_footnotes(text: str) -> list[FootnoteRef]`** *(Z. 106)*
  > Liest alle Fußnoten-Verweise ([^1]) und Definitionen ([^1]:) aus.

---

## `core/document.py`

### Klassen

#### `class DjotDocument` *(dataclass)* *(Z. 11)*

Repräsentiert eine einzelne .dj-Datei (YAML-Metadaten + reiner Djot-Text).

- **Felder:** `path: Path`, `body: str`, `metadata: dict[str, Any]`
- **`title(self) -> str`**
- **`status(self) -> str`**
- **`tags(self) -> list[str]`**
- **`tags(self, values: list[str])`**
- **`word_count(self) -> int`**
- **`load(cls, path: Path) -> DjotDocument`**
  > Lädt eine .dj-Datei und trennt einen optionalen YAML-Kopf ab.
- **`save(self) -> None`**
  > Speichert Metadaten (falls vorhanden) und Djot-Text sauber getrennt.

### Funktionen

- **`split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]`** *(Z. 61)*
  > Trennt einen YAML-Kopf (--- ... ---) am Dateianfang vom eigentlichen Djot-Text.
- **`join_frontmatter(metadata: dict[str, Any], body: str) -> str`** *(Z. 89)*
  > Fügt YAML-Metadaten und Djot-Text wieder zu einer Datei zusammen.

---

## `core/exporter.py`

### Klassen

#### `class ExportOptions` *(dataclass)* *(Z. 507)*

Konfiguration für einen einzelnen Export-Lauf.

- **Felder:** `format_key: str`, `output_path: Path`, `title: str`, `subtitle: str`, `author: str`, `imprint: str`, `lang: str`, `paper: str`, `columns: int`, `font_size: float`, `margin_inside: float`, `margin_outside: float`, `include_frontmatter: bool | None`, `include_toc: bool`, `toc_depth: int`, `template_path: Path | None`, `sender_name: str`, `sender_address: str`, `sender_contact: str`, `recipient: str`, `subject: str`, `letter_date: str`, `reference: str`, `footer_text: str`, `logo_path: Path | None`, `fold_marks: bool`, `cover_path: Path | None`, `css_path: Path | None`, `resource_dir: Path | None`, `extra_meta: dict[str, str]`, `typst_extra_inputs: dict[str, str]`, `extra_typst_files: list[Path]`, `typst_imports: list[str]`, `extra_css: list[str]`, `extra_lua_filters: list[Path]`, `bibliography_path: Path | None`, `csl_path: Path | None`, `auto_csl: bool`, `citeproc: bool`, `include_bibliography: bool`

#### `class TypstErrorLocation` *(dataclass)* *(Z. 558)*

Strukturierte Ortsangabe für einen Typst-Kompilierungsfehler.

- **Felder:** `source_file: str`, `typst_line: int`, `typst_col: int`, `message: str`, `is_template_error: bool`, `typst_snippet: str`, `djot_line: int | None`, `matched_text: str`, `chapter_index: int | None`, `chapter_title: str`, `chapter_path: Path | None`

#### `class ExportError(RuntimeError)` *(Z. 574)*

Wird geworfen, wenn Pandoc oder Typst einen Fehler meldet.

- **`__init__(self, message: str, *, location: TypstErrorLocation | None = None)`**

#### `class ImportMediaResult` *(dataclass)* *(Z. 1014)*

Ergebnis eines Dokument-Imports inkl. extrahierter Medien (noch nicht auf Platte geschrieben).

- **Felder:** `djot_text: str`, `media_files: dict[str, bytes]`

#### `class Exporter` *(Z. 1134)*

Zentrale Export- und Import-Engine für Pandoc & Typst.

- **`__init__(self, settings: AppSettings, plugin_manager = None)`**
- **`pandoc_exe(self) -> str`**
- **`typst_exe(self) -> str`**
- **`_resolve_resource_dir(opt: ExportOptions) -> Path | None`**
  > Ermittelt das Basisverzeichnis für relative Medienpfade (z. B. bilder/).
- **`_append_citation_args(self, cmd: list[str], opt: ExportOptions, tmp_dir: Path) -> None`**
  > Aktiviert Bildunterschriften/Ausrichtung, Plugin-Lua-Filter sowie [@key]-Zitate (--citeproc).
- **`collect_project_chapters(project: BookProject) -> list[tuple[str, str]]`**
  > Liest alle Kapitel eines Projekts als [(Titel, Djot-Text), ...] ein.
- **`collect_project_chapter_paths(project: BookProject) -> list[Path]`**
  > Liefert die aufgelösten Dateipfade der Projektkapitel in derselben Reihenfolge wie collect_project_chapters.
- **`merge_chapters_djot(chapters: list[tuple[str, str]]) -> str`**
- **`export_djot(self, djot_text: str, options: ExportOptions, chapters: list[tuple[str, str]] | None = None, chapter_paths: list[Path | None] | None = None) -> Path`**
- **`import_file_with_media(self, source_path: Path) -> ImportMediaResult`**
  > Importiert .docx, .odt, .html oder .md via Pandoc nach Djot und sammelt eingebettete Bilder sauber ein.
  >
  > Alle Bildpfade im zurückgegebenen Djot zeigen portabel auf 'bilder/<dateiname>'.
  > Die zugehörigen Bilddaten liegen als Bytes in ImportMediaResult.media_files und werden
  > erst bei tatsächlicher Übernahme ins Zielverzeichnis geschrieben.
- **`import_file_to_djot(self, source_path: Path, target_media_dir: Path | None = None) -> str`**
  > Importiert .docx, .odt, .html oder .md über Pandoc sauber nach Djot (ohne Style-Ballast).
- **`html_to_djot(self, html_snippet: str) -> str`**
  > Wandelt HTML aus der Zwischenablage sauber in Djot um (entfernt CSS-, Div- & Span-Ballast).

### Funktionen

- **`is_helper_typst_file(filename: str) -> bool`** *(Z. 442)*
  > Prüft, ob eine .typ-Datei ein internes Hilfsmodul statt einer Hauptvorlage ist.
- **`list_available_typst_templates(prefix: str = '') -> list[Path]`** *(Z. 450)*
  > Listet alle nutzbaren Typst-Hauptvorlagen aus assets/templates/ (ohne Hilfsmodule).
- **`list_available_csl_files(project_root: Path | None = None) -> list[tuple[str, Path]]`** *(Z. 461)*
  > Listet verfügbare .csl-Dateien auf (Projektordner vor assets/csl vor assets/templates).
- **`resolve_csl_path(csl_ref: str, project_root: Path | None = None) -> Path | None`** *(Z. 484)*
  > Löst einen CSL-Dateinamen oder Pfad (z. B. aus projekt.yaml) zu einer echten Datei auf.
- **`parse_typst_error_location(stderr: str) -> tuple[str, int, int, str] | None`** *(Z. 610)*
  > Extrahiert (Dateiname, Zeile, Spalte, Kurztext) aus einer Typst-Fehlermeldung.
- **`_extract_probe_tokens(typst_line_text: str) -> list[str]`** *(Z. 626)*
  > Gewinnt saubere Such-Tokens (Wörter/Pfade/Zitate) aus einer Typst-Codezeile.
- **`locate_typst_error_in_djot(content_typ_text: str, typst_line: int, djot_source: str, *, summary_msg: str = '', chapters: list[tuple[str, str]] | None = None, chapter_paths: list[Path | None] | None = None) -> tuple[int | None, str, int | None, str, Path | None]`** *(Z. 732)*
  > Ordnet eine Zeilennummer in content.typ der wahrscheinlichsten Stelle im .dj-Manuskript zu.
  >
  > Liefert (djot_line_1based, matched_text, chapter_index, chapter_title, chapter_path).
- **`_run_cmd(cmd: list[str], cwd: Path | None = None, input_text: str | None = None) -> str`** *(Z. 809)*
  > Führt ein externes CLI-Werkzeug sauber (unter Windows ohne Konsolenfenster) aus.
- **`_localize_typst_remote_images(content_typ: Path, tmp_dir: Path) -> None`** *(Z. 866)*
  > Lädt http(s)-Bilder in content.typ lokal in tmp_dir herunter (Typst blockt Netzwerkzugriff).
- **`_localize_typst_local_images(content_typ: Path, tmp_dir: Path, res_dir: Path | None) -> None`** *(Z. 920)*
  > Kopiert lokale Bilder außerhalb von tmp_dir (z. B. absolute Pfade oder ../...) in den Typst-Root.
  >
  > Verhindert Typst-Fehler vom Typ 'access denied: cannot read outside of root',
  > ohne das eigentliche .dj-Manuskript zu verändern.
- **`save_imported_media(djot_text: str, media_files: dict[str, bytes], target_base_dir: Path) -> tuple[str, int]`** *(Z. 1021)*
  > Speichert importierte Medien kollisionsfrei nach <target_base_dir>/bilder/ und aktualisiert Pfade im Djot.
  >
  > Liefert (aktualisierter_djot_text, anzahl_gespeicherter_oder_wiederverwendeter_bilder).
- **`_prepend_typst_imports(content_typ: Path, imports: list[str], tmp_dir: Path) -> None`** *(Z. 1066)*
  > Schreibt angeforderte Typst-Modul-Imports (#import "<modul>.typ": *) an den Kopf von content.typ.
- **`_register_icml_custom_styles(icml_path: Path) -> None`** *(Z. 1100)*
  > Trägt eigene Div-Absatzformate (ParagraphStyle/...) sauber in <RootParagraphStyleGroup> der ICML ein.
- **`_prefix_chapter_footnotes(body: str, prefix: str) -> str`** *(Z. 1126)*
  > Macht Fußnoten-Labels ([^1], [^1]:) pro Kapitel eindeutig, damit sie beim Projekt-Export nicht kollidieren.

---

## `core/i18n.py`

### Klassen

#### `class I18nManager` *(Z. 11)*

Schlanke JSON-Übersetzungsverwaltung mit automatischem Fallback auf Deutsch.

- **`__init__(self, i18n_dir: Path | None = None, language: str = 'de')`**
- **`reload(self) -> None`**
- **`available_languages(self) -> list[tuple[str, str]]`**
  > Gibt [(code, anzeigename), ...] zurück.
- **`set_language(self, language: str) -> None`**
- **`tr(self, key: str, **kwargs) -> str`**

### Funktionen

- **`init_i18n(language: str = 'de') -> I18nManager`** *(Z. 78)*
- **`set_language(language: str) -> None`** *(Z. 84)*
- **`available_languages() -> list[tuple[str, str]]`** *(Z. 88)*
- **`tr(key: str, **kwargs) -> str`** *(Z. 92)*

---

## `core/lexicon.py`

### Klassen

#### `class LexiconEntry` *(dataclass)* *(Z. 26)*

Ein einzelner Eintrag im Projektlexikon (Figur, Ort, Epoche, Fachbegriff, …).

- **Felder:** `term: str`, `category: str`, `aliases: list[str]`, `description: str`, `notes: str`, `in_glossary: bool`
- **`matches(self, query: str, category_filter: str = '') -> bool`**
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: dict[str, Any]) -> LexiconEntry | None`**

#### `class ProjectLexicon` *(Z. 85)*

Lädt und speichert lexikon.yaml (inkl. eigener Projekt-Kategorien) und generiert Djot-Glossare.

- **`__init__(self, path: Path | None = None, entries: list[LexiconEntry] | None = None, categories: list[str] | None = None)`**
- **`_sync_entry_categories(self) -> None`**
  > Stellt sicher, dass jede in Einträgen genutzte Kategorie in self.categories vorkommt.
- **`load(cls, path: Path) -> ProjectLexicon`**
- **`save(self) -> None`**
- **`set_categories(self, categories: list[str]) -> None`**
- **`ensure_category(self, category: str) -> str`**
- **`upsert(self, entry: LexiconEntry, old_term: str | None = None) -> None`**
- **`remove(self, term: str) -> None`**
- **`all_terms(self) -> list[str]`**
  > Liefert alle Begriffe, Namen, Einzelwörter und Aliase für Ghostwriter & Rechtschreibung.
- **`render_glossary_djot(self, heading: str = 'Glossar', category_filter: str = '', group_by_category: bool = False) -> str`**
  > Erzeugt eine Djot-Definitionsliste (wahlweise A–Z oder nach Kategorien gruppiert).

---

## `core/pagination.py`

### Klassen

#### `class PageProfile` *(dataclass)* *(Z. 7)*

Konfiguration für Normseiten- oder DIN-5008-Brief-Berechnung.

- **Felder:** `mode: str`, `chars_per_page: int`, `letter_first_page_chars: int`, `letter_follow_page_chars: int`
- **`first_limit(self) -> int`**
- **`follow_limit(self) -> int`**

#### `class PaginationStats` *(dataclass)* *(Z. 27)*

Ergebnis der Live-Seitenberechnung für Editor und Statusleiste.

- **Felder:** `total_chars: int`, `total_pages: int`, `current_page: int`, `exact_pages: float`, `break_offsets: list[tuple[int, int]]`, `mode: str`

### Funktionen

- **`compute_pagination(text: str, cursor_pos: int, profile: PageProfile) -> PaginationStats`** *(Z. 38)*
  > Berechnet Seitenumbrüche, aktuelle Seite und exakte Normseiten-Zahl.

---

## `core/plugins.py`

### Klassen

#### `class _BackgroundWorker(QThread)` *(Z. 63)*

Zentraler Hintergrund-Thread für Plugin-Aufgaben (Netzwerk, CLI-Tools, KI).

- **`__init__(self, fn: Callable[[], Any], parent = None) -> None`**
- **`run(self) -> None`**

#### `class PluginCommand` *(dataclass)* *(Z. 82)*

- **Felder:** `plugin_id: str`, `title: str`, `callback: Callable[[], Any]`, `shortcut: str`, `keywords: str`, `menu_label: str | None`, `category: str`

#### `class PluginInfo` *(dataclass)* *(Z. 93)*

- **Felder:** `plugin_id: str`, `name: str`, `version: str`, `description: str`, `category: str`, `admin_only: bool`, `modes: list[str]`, `path: Path | None`, `error: str | None`, `enabled: bool`, `hidden_reason: str`

#### `class AppContext` *(Z. 107)*

Offizielle Schnittstelle (API v2.1), die jedes Plugin in register(ctx) erhält.

- **`__init__(self, manager: PluginManager, plugin_id: str, category: str = 'Sonstiges')`**
- **`window(self)`**
- **`editor(self)`**
- **`project(self)`**
- **`current_doc(self)`**
- **`theme(self)`**
  > Liefert das aktuell aktive Theme-Objekt.
- **`is_admin(self) -> bool`**
  > True zuhause (unverwaltet) oder im Büro mit --admin; False im gesperrten Büro-Normalbetrieb.
- **`app_mode(self) -> str`**
  > Aktiver Anwendungsmodus: 'publication' oder 'office'.
- **`data_dir(self) -> Path`**
  > Beschreibbarer Datenordner für größere Plugin-Daten (z. B. Modelle, Caches).
- **`bib_path(self) -> Path | None`**
- **`lexicon(self)`**
- **`timeline(self)`**
  > Liefert die ProjectTimeline (zeitschiene.yaml) des aktuellen Projekts, falls offen.
- **`regex_store(self)`**
  > Liefert den gemeinsamen Regex-Verlauf & Favoriten-Speicher (regex_patterns.json).
- **`add_command(self, title: str, callback: Callable[[], Any], shortcut: str = '', keywords: str = '', menu_label: str | None = None, category: str | None = None) -> None`**
  > Registriert einen Befehl für Plugins-Menü, Befehlspalette (Strg+P) und optional Shortcut.
- **`get_all_commands(self) -> list[dict[str, str]]`**
  > Liefert alle Kern- und Plugin-Befehle inkl. Shortcuts (z. B. für Shortcut-Spickzettel).
- **`add_context_menu_hook(self, hook_fn: Callable[[Any, Any], None]) -> None`**
  > Hängt eine Funktion hook_fn(menu, editor) ins Rechtsklick-Menü des Editors ein.
- **`on(self, event_name: str, callback: Callable[..., Any]) -> None`**
  > Abonniert App-Events: on_project_opened, on_document_opened, on_document_saved,
  > on_text_changed_debounced, on_export_options, on_after_export, on_theme_changed.
- **`emit(self, event_name: str, *args: Any, **kwargs: Any) -> None`**
  > Sendet ein Event über den Plugin-Event-Bus (auch für eigene Plugin-Events).
- **`register_service(self, name: str, service: Any) -> None`**
  > Registriert einen benannten Service für andere Plugins (z. B. 'warenkunde').
- **`get_service(self, name: str, default: Any = None) -> Any`**
  > Liefert einen von einem anderen Plugin registrierten Service oder default.
- **`on_unload(self, callback: Callable[[], Any]) -> None`**
  > Registriert eine Aufräumfunktion (wird beim Deaktivieren/Neuladen und Beenden aufgerufen).
- **`register_theme(self, theme) -> None`**
  > Registriert ein zusätzliches Theme-Objekt und aktualisiert die Theme-Auswahl.
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None`**
  > Registriert eine eigene 60-FPS-Zeichenroutine für theme.typebar_style (z. B. 'daisywheel').
- **`register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None`**
  > Registriert einen Bearbeitungs-Handler für Djot-Elemente ('image', 'citation', 'footnote', ...).
- **`register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None`**
  > Registriert einen Hover-Tooltip-Provider (liefert HTML/Text) für ein Djot-Element.
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None`**
  > Wandelt Plugin-Blöcke (z. B. ::: rezept) vor Pandoc in Djot oder Raw-Typst um.
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None`**
  > Bereinigt oder transformiert Djot-Text direkt nach Import oder bereinigtem Einfügen.
- **`register_metadata_schema(self, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
  > Registriert ein Zusatz-Metadaten-Schema für den YAML-Kopf im linken Projektpanel.
- **`add_bib_entry(self, entry_type: str, key: str, fields: dict[str, str], bib_path: Path | None = None) -> tuple[bool, str]`**
  > Schreibt einen BibTeX-Eintrag dublettensicher in literatur.bib.
- **`register_view_mode(self, mode_id: str, label: str, widget, shortcut: str = '', on_activate: Callable[[], Any] | None = None) -> None`**
  > Registriert eine alternative Hauptansicht im mittleren QStackedWidget (z. B. Papier-Vorschau).
- **`switch_view_mode(self, mode_id: str = 'editor') -> None`**
  > Wechselt die mittlere Hauptansicht (z. B. zurück auf 'editor' oder auf ein Plugin-View).
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
  > Fügt einen eigenen Tab links ('left') oder rechts ('right') ein (wird beim Neuladen abgeräumt).
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str = '')`**
  > Hängt einen Button an ein Seitenpanel ('notes', 'tools', 'view', 'project') und räumt ihn sauber ab.
- **`add_status_widget(self, widget) -> None`**
  > Fügt ein dauerhaftes Widget in die Statusleiste ein (wird beim Neuladen abgeräumt).
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> _BackgroundWorker`**
  > Führt fn() in einem sicheren QThread aus und liefert das Ergebnis an den UI-Thread zurück.
- **`render_typst(self, template: str | Path, output_pdf: str | Path, *, inputs: dict[str, Any] | None = None, data: dict[str, Any] | None = None, root_dir: str | Path | None = None, font_paths: list[Path] | None = None, cwd: str | Path | None = None)`**
  > Kompiliert eine Typst-Vorlage (optional mit JSON-Daten) über den konfigurierten Typst-Pfad.
- **`get_text(self) -> str`**
- **`get_selection(self) -> str`**
- **`insert_text(self, text: str) -> None`**
- **`replace_selection(self, text: str) -> None`**
- **`set_highlights(self, ranges: list[tuple[int, int]], color: str = '#F3E5AB') -> None`**
  > Hebt Textbereiche [(start, length), ...] farbig im Editor hervor.
- **`clear_highlights(self) -> None`**
- **`add_completer_words(self, words: list[str] | set[str]) -> None`**
  > Fügt dem Ghostwriter-Completer zusätzliche Vorschlagswörter hinzu.
- **`show_status(self, message: str, timeout_ms: int = 3500) -> None`**
- **`load_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]`**
  > Lädt globale Plugin-Einstellungen aus <user_data_dir>/plugin_configs/.
- **`save_config(self, data: dict[str, Any]) -> None`**
  > Speichert globale Plugin-Einstellungen als JSON im Benutzerordner.
- **`load_project_config(self, default: dict[str, Any] | None = None) -> dict[str, Any]`**
  > Lädt projektbezogene Plugin-Daten unter plugins.<plugin_id> aus projekt.yaml.
- **`save_project_config(self, data: dict[str, Any]) -> bool`**
  > Speichert projektbezogene Plugin-Daten unter plugins.<plugin_id> in projekt.yaml.

#### `class PluginManager` *(Z. 553)*

Lädt .py- und .pyc-Plugins (API v2.1), verwaltet Kategorien, Pinning, Hooks & Rechte.

- **`__init__(self, window, is_admin: bool = True, app_mode: str = 'publication')`**
- **`run_unload_hooks(self) -> None`**
  > Führt alle registrierten on_unload-Callbacks sicher aus.
- **`clear_loaded(self) -> None`**
  > Entfernt alle geladenen Plugin-Befehle, Shortcuts, Events, Views, Tabs, Buttons & Hooks.
- **`register_command(self, cmd: PluginCommand) -> None`**
- **`register_event(self, event_name: str, callback: Callable[..., Any]) -> None`**
- **`register_unload_hook(self, callback: Callable[[], Any]) -> None`**
- **`register_theme(self, theme) -> None`**
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable[..., Any]) -> None`**
- **`register_element_handler(self, element_type: str, callback: Callable[..., Any]) -> None`**
- **`register_hover_provider(self, element_type: str, callback: Callable[..., str | None]) -> None`**
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int = 50) -> None`**
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int = 50) -> None`**
- **`run_export_preprocessors(self, djot_text: str, options: Any) -> str`**
  > Führt alle registrierten Export-Preprocessoren nach Priorität aus.
- **`run_import_postprocessors(self, djot_text: str, source_kind: str = 'import') -> str`**
  > Führt alle registrierten Import-Postprocessoren nach Priorität aus.
- **`register_metadata_schema(self, plugin_id: str, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
- **`register_view_mode(self, plugin_id: str, mode_id: str, label: str, widget, shortcut: str = '', on_activate: Callable[[], Any] | None = None, category: str = 'Werkzeuge') -> None`**
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str = '') -> QPushButton | None`**
- **`add_status_widget(self, widget) -> None`**
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None, on_error: Callable[[str], None] | None = None) -> _BackgroundWorker`**
- **`emit(self, event_name: str, *args, **kwargs) -> None`**
- **`register_service(self, name: str, service: Any) -> None`**
- **`get_service(self, name: str, default: Any = None) -> Any`**
- **`load_all(self, disabled_ids: set[str] | list[str] | None = None) -> None`**
  > Scannt alle Plugin-Ordner und lädt alle nicht deaktivierten .py- und .pyc-Plugins.
- **`populate_menu(self, menu, on_manage: Callable[[], Any] | None = None, pinned_ids: list[str] | None = None) -> None`**
  > Füllt das Top-Level-Menü 'Plugins' mit Schnellzugriff (Pinning) und Kategorie-Untermenüs.

### Funktionen

- **`get_plugin_dirs() -> list[Path]`** *(Z. 48)*
  > Liefert alle Plugin-Suchordner (Programmordner + Benutzerordner inkl. Portable-Modus).

---

## `core/project.py`

### Klassen

#### `class ProjectArchiveError(RuntimeError)` *(Z. 38)*

Wird geworfen, wenn ein Projekt-ZIP nicht sicher exportiert oder importiert werden kann.


#### `class BookProject` *(dataclass)* *(Z. 87)*

Verwaltet einen Buchprojekt-Ordner inkl. projekt.yaml, .djpr-Manifest, Reihenfolge und Snapshots.

- **Felder:** `root: Path`, `title: str`, `author: str`, `typography_profile: str`, `autosave_seconds: int`, `max_snapshots: int`, `theme: str`, `export_defaults: dict[str, Any]`, `chapters: list[str]`, `notes: list[str]`
- **`root_dir(self) -> Path`**
- **`config_path(self) -> Path`**
- **`djpr_path(self) -> Path`**
  > Liefert die vorhandene .djpr-Datei oder den Standardpfad für das Projektmanifest.
- **`manuscript_dir(self) -> Path`**
- **`notes_dir(self) -> Path`**
- **`snapshots_dir(self) -> Path`**
- **`write_djpr_manifest(self, filename: str | None = None) -> Path`**
  > Schreibt das menschenlesbare .djpr-Projektmanifest im Projekt-Hauptordner.
- **`create(cls, root: Path, title: str, author: str = '') -> BookProject`**
  > Legt ein neues, sauberes Buchprojekt mit erstem Kapitel, Notizdatei und .djpr-Manifest an.
- **`load(cls, root: Path | str) -> BookProject`**
  > Öffnet ein bestehendes Buchprojekt (Ordner oder .djpr-Datei) und gleicht Dateien ab.
- **`save_config(self) -> None`**
  > Speichert die projekt.yaml und erhält dabei bestehende Zusatzblöcke (z. B. settings, plugins).
- **`sync_files(self) -> None`**
  > Entfernt gelöschte Dateien aus der Liste und nimmt neue .dj-Dateien automatisch auf.
- **`add_file(self, filename: str, is_note: bool = False, title: str | None = None) -> Path`**
  > Legt eine neue Kapitel- oder Notizdatei an und trägt sie in projekt.yaml ein.
- **`get_all_document_paths(self) -> list[Path]`**
- **`get_all_tags(self) -> list[str]`**
  > Sammelt alle im Projekt verwendeten Tags alphabetisch.
- **`create_snapshot(self, file_path: Path, milestone_label: str | None = None) -> Path | None`**
  > Erstellt eine Sicherungskopie im .snapshots/-Ordner.
  > - Ohne milestone_label: rotierender automatischer Puffer (max_snapshots Stück pro Datei).
  > - Mit milestone_label: dauerhafter Meilenstein (wird nicht automatisch gelöscht).

### Funktionen

- **`_slugify_project_name(name: str, fallback: str = 'projekt') -> str`** *(Z. 42)*
  > Erzeugt einen dateisystemsicheren Dateinamen (ohne Endung) aus dem Projekttitel.
- **`resolve_project_root(path: Path | str) -> tuple[Path, Path]`** *(Z. 54)*
  > Löst einen Projektordner, eine .djpr-Manifestdatei oder eine projekt.yaml
  > zu `(project_root, config_path)` auf.
- **`resolve_export_defaults(settings: AppSettings | None, project: BookProject | None = None) -> dict[str, Any]`** *(Z. 344)*
  > Führt die zweistufigen Export-Defaults zusammen:
  > Grundwerte < Globale Defaults (settings.json) < Projekt-Defaults (projekt.yaml).
  > Gibt immer ein vollständiges, validiertes Dictionary zurück.
- **`_is_zip_excluded(rel_path: Path) -> bool`** *(Z. 362)*
  > Prüft, ob ein relativer Projektpfad beim ZIP-Export ausgelassen werden soll.
- **`export_project_zip(project: BookProject, zip_path: Path | str) -> Path`** *(Z. 375)*
  > Packt alle relevanten Projektdateien portabel in ein .zip-Archiv.
  > Schließt .snapshots/, Caches und temporäre Dateien zuverlässig aus.
- **`_validate_zip_member(info: zipfile.ZipInfo, dest_root: Path) -> Path | None`** *(Z. 411)*
  > Validiert einen ZIP-Eintrag streng gegen Zip-Slip, absolute Pfade und Symlinks.
- **`import_project_zip(zip_path: Path | str, target_dir: Path | str, *, allow_overwrite: bool = False) -> Path`** *(Z. 435)*
  > Entpackt ein exportiertes Projekt-ZIP sicher in `target_dir` (mit Zip-Slip- und Konfliktprüfung)
  > und liefert den aufgelösten Projekt-Hauptordner zurück.

---

## `core/regex_store.py`

Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).

Schlankes Standardbibliothek-Modul für persistente Such-/Ersetzungsmuster
(inkl. $1/$2-Gruppen), direkt wiederverwendbar in SchreibmaschinePY,
Kochmaschine, TaxoLang-Editor und Screenmaschine.

Standard-Ablage:
    get_user_data_dir() / "regex_patterns.json" (automatisch Portable-sicher)

### Klassen

#### `class RegexHistoryEntry` *(dataclass)* *(Z. 51)*

Ein automatisch gemerkter Such-/Ersetzungs-Eintrag im Verlauf.

- **Felder:** `find: str`, `replace: str`, `regex: bool`, `case_sensitive: bool`
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexHistoryEntry | None`**

#### `class RegexFavorite` *(dataclass)* *(Z. 83)*

Ein benannter, dauerhaft gespeicherter Such-/Ersetzungs-Favorit.

- **Felder:** `name: str`, `find: str`, `replace: str`, `description: str`, `regex: bool`, `case_sensitive: bool`
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexFavorite | None`**

#### `class RegexPatternStore` *(Z. 121)*

Verwaltet Suchverlauf (max. 20) und benannte Regex-Favoriten als JSON.

- **`__init__(self, path: Path | str | None = None, *, max_history: int = DEFAULT_MAX_HISTORY) -> None`**
- **`load(self) -> RegexPatternStore`**
  > Lädt Verlauf und Favoriten fehlertolerant von der Platte.
- **`save(self) -> Path`**
  > Schreibt den aktuellen Stand als menschenlesbares UTF-8-JSON.
- **`list_history(self) -> list[RegexHistoryEntry]`**
- **`add_history(self, find: str, replace: str = '', *, regex: bool = False, case_sensitive: bool = False) -> RegexHistoryEntry | None`**
  > Merkt ein Muster ganz oben im Verlauf (dublettenfrei, max. `max_history`).
- **`clear_history(self) -> None`**
- **`list_favorites(self) -> list[RegexFavorite]`**
- **`get_favorite(self, name: str) -> RegexFavorite | None`**
- **`upsert_favorite(self, name: str, find: str, replace: str = '', *, description: str = '', regex: bool = True, case_sensitive: bool = False) -> RegexFavorite`**
  > Legt einen benannten Favoriten an oder aktualisiert einen bestehenden (Name case-insensitive).
- **`delete_favorite(self, name: str) -> bool`**
  > Löscht einen benannten Favoriten und gibt True zurück, falls er existierte.

### Funktionen

- **`translate_dollar_replacement(replacement: str) -> str`** *(Z. 28)*
  > Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \1.
- **`default_regex_store_path() -> Path`** *(Z. 40)*
  > Liefert den Portable-sicheren Standardpfad für regex_patterns.json.

---

## `core/settings.py`

### Klassen

#### `class AppSettings` *(dataclass)* *(Z. 334)*

Globale Programmeinstellungen (gespeichert in settings.json).

- **Felder:** `ui_language: str`, `default_project_language: str`, `theme: str`, `show_menubar: bool`, `tool_paths: dict[str, str]`, `language_dicts: dict[str, str]`, `normseite: dict[str, int]`, `export_defaults: dict[str, Any]`, `recent_glyphs: list[str]`, `recent_files: list[str]`, `recent_projects: list[str]`, `disabled_plugins: list[str]`, `pinned_plugins: list[str]`
- **`add_recent_file(self, path: Path | str, limit: int = 5) -> None`**
  > Merkt eine zuletzt geöffnete Datei (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_file(self, path: Path | str) -> None`**
- **`clear_recent_files(self) -> None`**
- **`add_recent_project(self, path: Path | str, limit: int = 5) -> None`**
  > Merkt einen zuletzt geöffneten Projektordner (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_project(self, path: Path | str) -> None`**
- **`clear_recent_projects(self) -> None`**
- **`auto_detect_missing_tools(self, verify_existing: bool = True) -> bool`**
  > Füllt leere oder defekte Programmpfade automatisch mit funktionierenden Binaries.
  > Bei verify_existing=False (Programmstart) werden bestehende Dateipfade ohne Subprozess akzeptiert.
- **`available_tools(self) -> dict[str, bool]`**
  > Liefert den Verfügbarkeitsstatus aller Export-/Import-Werkzeuge.
- **`to_dict(self) -> dict[str, Any]`**
- **`load(cls, path: Path | None = None) -> AppSettings`**
- **`save(self, path: Path | None = None) -> None`**

### Funktionen

- **`normalize_export_defaults(raw: dict[str, Any] | None, *, partial: bool = False) -> dict[str, Any]`** *(Z. 45)*
  > Normalisiert und validiert ein Export-Defaults-Dictionary defensiv gegen fehlende
  > oder ungültige Werte.
  > - partial=False: liefert immer alle Schlüssel mit sicheren Fallbacks (für settings.json).
  > - partial=True: liefert nur explizit gesetzte, gültige Überschreibungen (für projekt.yaml).
- **`get_app_base_dir() -> Path`** *(Z. 128)*
  > Liefert das Programmverzeichnis – sowohl im Dev-Modus als auch unter Nuitka (--standalone).
- **`get_user_data_dir() -> Path`** *(Z. 135)*
  > Liefert den beschreibbaren Benutzer-Datenordner (%APPDATA%\SchreibmaschinePY).
  > Liegt eine Datei 'portable.flag' im Programmordner, wird portabel dort gespeichert.
- **`get_default_documents_dir() -> Path`** *(Z. 150)*
  > Liefert den echten Dokumente-Ordner des Benutzers (auch bei verschobenen
  > Windows-Bibliotheken wie D:\Users\...\Dokumente oder OneDrive).
  > Fällt defensiv auf ~/Documents bzw. das Home-Verzeichnis zurück.
- **`_is_working_executable(exe_path: str) -> bool`** *(Z. 204)*
  > Prüft einmalig (gecacht), ob eine ausführbare Datei wirklich startet (--version -> Exit 0).
- **`_iter_tool_candidates(tool_key: str) -> list[str]`** *(Z. 227)*
  > Sammelt alle möglichen Fundorte (kompletter PATH + typische Windows-Installationsordner).
- **`detect_tool_path(tool_key: str) -> str`** *(Z. 272)*
  > Sucht externe Programme (Pandoc, Typst, LaTeX) und überspringt defekte Shims.
- **`is_tool_available(path_str: str) -> bool`** *(Z. 280)*
  > Prüft, ob ein konfigurierter Programmpfad existiert und tatsächlich ausführbar ist.
- **`get_dict_dirs() -> list[Path]`** *(Z. 294)*
  > Liefert alle Suchordner für Hunspell-Wörterbücher (.dic/.aff):
  > zuerst das Benutzerverzeichnis (%APPDATA%\SchreibmaschinePY\dicts),
  > danach assets/dicts im Programmverzeichnis (Nuitka- & Portable-sicher).
- **`list_installed_dicts(dicts_dir: Path | None = None) -> list[str]`** *(Z. 311)*
  > Listet alle vorhandenen Hunspell-Wörterbücher (.dic + .aff) aus Benutzer- und App-Ordner auf.
- **`_norm_path_key(path_str: str) -> str`** *(Z. 324)*
  > Normalisiert einen Pfad für dublettenfreie Vergleiche (unter Windows case-insensitive).

---

## `core/sound.py`

### Klassen

#### `class TypewriterSound` *(Z. 14)*

Spielt Tippgeräusche und Wagenrücklauf-Klingel ab (inkl. Live-Soundwechsel pro Theme).

- **`__init__(self, parent = None, enabled: bool = False)`**
- **`set_sounds(self, key_path: Path | None = None, bell_path: Path | None = None)`**
  > Schaltet Tipp- und Klingel-Sound live um (None = Standard-WAV).
- **`play_key(self)`**
- **`play_return(self)`**
- **`play_bell(self)`**
- **`stop(self)`**
  > Stoppt laufende Sound-Effekte sauber (z. B. beim Beenden der App).
- **`_ensure_default_sounds(self)`**
  > Erzeugt beim ersten Start einfache Standard-WAVs, falls keine eigenen vorhanden sind.

---

## `core/spellchecker.py`

### Klassen

#### `class SpellChecker` *(Z. 16)*

Kapselt spylls (Hunspell), Sprach-Tags ({lang=...}) und das Projektwörterbuch.

- **`__init__(self, dicts_dir: Path | None = None, default_lang: str = 'de_DE')`**
- **`_scan_available_dicts(self) -> None`**
  > Merkt sich alle vorhandenen .dic/.aff-Paare (Lazy Loading beim ersten Zugriff).
- **`available_languages(self) -> list[str]`**
- **`has_dictionaries(self) -> bool`**
- **`set_project_dictionary(self, path: Path | None) -> None`**
  > Lädt die projektbezogene woerterbuch.txt (ein Wort pro Zeile).
- **`add_to_project_dictionary(self, word: str) -> bool`**
  > Fügt ein Wort (z. B. Eigenname/Ort) dauerhaft zu woerterbuch.txt hinzu.
- **`is_correct(self, word: str, lang: str | None = None) -> bool`**
  > Prüft ein einzelnes Wort gegen Projektwörterbuch und Hunspell (mit Cache).
- **`suggest(self, word: str, lang: str | None = None, max_results: int = 6) -> list[str]`**
  > Liefert bis zu max_results Korrekturvorschläge für ein unbekanntes Wort.
- **`set_language_map(self, mapping: dict[str, str]) -> None`**
  > Speichert die Zuweisung aus den Programmeinstellungen (z. B. la -> __ignore__).

---

## `core/tables.py`

Reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Schicht für Tabellen
in SchreibmaschinePY (ohne Qt-Abhängigkeiten).

Unterstützt:
- Einfache Djot-Tabellen (Pipe-Syntax + '^ Beschriftung')
- Erweiterte Typst-Tabellen (colspan, rowspan, mehrzeilige table.header,
  Spaltenbreiten, Zell-Umbrüche, optionale Pro-Tabelle-Stilüberschreibungen)
- Import aus HTML-Zwischenablage (Word, Writer, Excel, Calc, Browser)
- Direkt-Import aus .docx und .odt (reine Python-Standardbibliothek)

### Klassen

#### `class TableStyleOptions` *(dataclass)* *(Z. 49)*

Optionale Pro-Tabelle-Überschreibungen für table_style.typ.

Leere Strings / None bedeuten: Dokument-Standard aus Export-Dialog übernehmen.

- **Felder:** `border: str`, `zebra: str`, `header_bg: str`, `zebra_bg: str`, `density: str`, `stroke_width: str`, `caption_pos: str`, `full_width: bool | None`
- **`has_overrides(self) -> bool`**
- **`to_typst_args(self) -> list[str]`**
  > Liefert bereinigte Typst-Schlüsselwortargumente für #with-table-style(...).

#### `class DjotTableData` *(dataclass)* *(Z. 104)*

Repräsentiert eine Djot- oder erweiterte Typst-Tabelle (inkl. verbundener Zellen & Mehrzeilenkopf).

- **Felder:** `rows: list[list[str]]`, `alignments: list[str]`, `col_widths: list[str]`, `header_rows: int`, `has_footer: bool`, `caption: str`, `spans: list[tuple[int, int, int, int]]`, `force_typst: bool`, `style: TableStyleOptions`
- **`has_header(self) -> bool`**

#### `class _HtmlTableParser(HTMLParser)` *(Z. 1289)*

- **`__init__(self)`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]])`**
- **`handle_endtag(self, tag: str)`**
- **`handle_data(self, data: str)`**

### Funktionen

- **`normalize_spans(spans: list[tuple[int, int, int, int]], row_count: int, col_count: int) -> list[tuple[int, int, int, int]]`** *(Z. 128)*
  > Bereinigt Spans auf gültige, nicht-überlappende Bereiche innerhalb des Rasters.
- **`sanitize_spans_for_header(spans: list[tuple[int, int, int, int]], header_rows: int) -> list[tuple[int, int, int, int]]`** *(Z. 149)*
  > Stellt sicher, dass kein Span in table.header über die Kopfzeilen-Grenze hinausragt.
  >
  > Typst bricht mit Fehler ab, wenn eine Zelle innerhalb von table.header(...) einen
  > rowspan hat, der in die Datenzeilen hineinragt. Solche Spans werden sicher auf
  > header_rows gekürzt (bzw. bei rs=1, cs=1 entfernt).
- **`span_crosses_header_boundary(spans: list[tuple[int, int, int, int]], header_rows: int) -> bool`** *(Z. 169)*
  > Prüft, ob mindestens ein Span die Grenze zwischen Kopf- und Datenzeilen kreuzt.
- **`infer_safe_header_rows(header_rows: int, spans: list[tuple[int, int, int, int]], row_count: int, max_header: int = 4) -> int`** *(Z. 178)*
  > Berechnet eine konsistente Kopfzeilen-Anzahl ohne Grenzüberschreitungen durch Spans.
- **`is_valid_typst_width(raw: str) -> bool`** *(Z. 204)*
  > Prüft, ob eine Spaltenbreiten-Angabe gültiges Typst-Format besitzt.
- **`needs_typst_table(data: DjotTableData) -> bool`** *(Z. 225)*
  > Prüft, ob die Tabelle erweiterte Typst-Funktionen benötigt.
- **`_split_djot_row(line: str) -> list[str]`** *(Z. 247)*
  > Zerlegt eine Djot-Tabellenzeile sauber an unescapten '|'-Zeichen.
- **`_escape_cell(text: str) -> str`** *(Z. 278)*
  > Maskiert '|' und entfernt Zeilenumbrüche innerhalb einer Djot-Zelle.
- **`parse_djot_table(block_text: str) -> DjotTableData | None`** *(Z. 306)*
  > Parst einen klassischen Djot-Tabellenblock (inkl. optionaler '^ Beschriftung').
- **`_render_simple_djot_table(data: DjotTableData) -> str`** *(Z. 370)*
  > Erzeugt eine spaltenbündige Djot-Tabelle.
- **`_escape_typst_line(line: str) -> str`** *(Z. 438)*
  > Escaped problematische Typst-Sonderzeichen defensiv, erhält aber echtes *fett* und _kursiv_.
  >
  > Schützt insbesondere:
  > - #, $, @, <, >, [, ], `
  > - // und /* (Typst-Kommentare, z. B. in URLs https://... oder Aktenzeichen)
  > - ungepaarte * oder _ (z. B. Geburtsstern *1892, 5 * 3, datei_name_1)
  > - Zeilenanfangs-Syntax (- , + , = )
- **`_format_typst_content(text: str, force_bold: bool = False) -> str`** *(Z. 515)*
  > Wandelt Zelltext inkl. '\'-Umbruch sauber in Typst-Markup [...] um.
- **`_unformat_typst_content(inner: str) -> str`** *(Z. 533)*
  > Wandelt Typst-Zellinhalt wieder lesbar für das Editor-Raster um.
- **`render_typst_table(data: DjotTableData) -> str`** *(Z. 565)*
  > Erzeugt einen sauberen ```=typst-Block mit table.header, colspan & rowspan.
- **`render_djot_table(data: DjotTableData) -> str`** *(Z. 678)*
  > Rendert einfache Tabellen als Djot, komplexe Tabellen als Typst-Block.
- **`_format_html_cell_text(text: str, force_bold: bool = False) -> str`** *(Z. 694)*
  > Wandelt Zelltext (*fett*, _kursiv_, '\'-Umbrüche) sicher in HTML-Inline-Markup um.
- **`render_html_table(data: DjotTableData) -> str`** *(Z. 716)*
  > Rendert eine DjotTableData als semantische HTML-Tabelle (inkl. colspan, rowspan, thead, tfoot).
- **`convert_typst_tables_for_fallback(djot_text: str) -> str`** *(Z. 810)*
  > Wandelt ```=typst-Tabellenblöcke für Nicht-Typst-Exporte in HTML-Fallback-Blöcke um.
  >
  > Nicht-Tabellen-Typst-Blöcke (z. B. #beitrag, #bildreihe, #umfluss) bleiben unverändert.
- **`_parse_with_table_style(body: str) -> TableStyleOptions`** *(Z. 989)*
  > Extrahiert optionale Pro-Tabelle-Stiloptionen aus #with-table-style(...)[...].
- **`parse_typst_table(block_text: str) -> DjotTableData | None`** *(Z. 1029)*
  > Parst einen ```=typst-Tabellenblock (inkl. #with-table-style, #figure, table.header, colspan, rowspan).
- **`find_djot_table_at_cursor(full_text: str, cursor_pos: int) -> tuple[int, int, DjotTableData] | None`** *(Z. 1201)*
  > Sucht eine Djot- oder ```=typst-Tabelle am Cursor und liefert (start, end, DjotTableData).
- **`parse_html_table(html_text: str) -> DjotTableData | None`** *(Z. 1500)*
  > Extrahiert die erste HTML-Tabelle aus der Zwischenablage inkl. colspan/rowspan.
- **`parse_delimited_table(raw_text: str, caption: str = '') -> DjotTableData | None`** *(Z. 1582)*
  > Parst Tab- oder Semikolon-getrennten Klartext (inkl. CSV-Anführungszeichen).
- **`extract_docx_tables(path: Path) -> list[DjotTableData]`** *(Z. 1692)*
  > Extrahiert alle Tabellen aus einer .docx-Datei inkl. gridSpan, vMerge und tblHeader.
- **`extract_odt_tables(path: Path) -> list[DjotTableData]`** *(Z. 1855)*
  > Extrahiert alle Tabellen aus einer .odt-Datei inkl. verbundener Zellen & Kopfzeilen.

---

## `core/themes.py`

### Klassen

#### `class Theme` *(dataclass)* *(Z. 64)*

- **Felder:** `key: str`, `name: str`, `desk_bg: str`, `paper_bg: str`, `paper_border: str`, `text_fg: str`, `dim_fg: str`, `marker_fg: str`, `heading_fg: str`, `footnote_fg: str`, `comment_fg: str`, `highlight_bg: str`, `sup_sub_fg: str`, `container_fg: str`, `code_fg: str`, `code_bg: str`, `selection_bg: str`, `toolbar_bg: str`, `toolbar_border: str`, `toolbar_fg: str`, `button_hover: str`, `button_checked: str`, `insert_fg: str`, `delete_fg: str`, `spellcheck_fg: str`, `nbsp_bg: str`, `thinspace_bg: str`, `ruler_tint: str`, `ribbon_accent: str`, `typebar_style: str`, `typebar_color: str`, `font_family: str`, `chassis_image: str`, `typebar_image: str`, `paper_texture: str`, `desk_texture: str`, `splash_image: str`, `sound_key: str`, `sound_bell: str`

### Funktionen

- **`get_app_root() -> Path`** *(Z. 11)*
  > Nuitka- (--standalone) und dev-sicherer Projekt-/Programmordner.
- **`get_builtin_themes_dir() -> Path`** *(Z. 18)*
- **`get_user_themes_dir() -> Path`** *(Z. 22)*
  > Schreibbares Benutzerverzeichnis für eigene Themes (%APPDATA%\SchreibmaschinePY\themes).
- **`resolve_theme_asset(ref: str, subdirs: tuple[str, ...] = ('',)) -> Path | None`** *(Z. 33)*
  > Löst einen Dateinamen oder relativen Pfad aus einem Theme Nuitka-sicher auf.
  > Suchreihenfolge: absoluter Pfad -> Benutzer-Themes -> Projekt/assets/<subdir> -> Projektordner.
- **`_theme_from_dict(key: str, data: dict) -> Theme`** *(Z. 383)*
  > Erstellt ein Theme mit sicheren Fallbacks für fehlende oder leere Standardfelder.
- **`load_all_themes(themes_dir: Path | None = None) -> dict[str, Theme]`** *(Z. 411)*
  > Lädt Themes in der Reihenfolge:
  > 1. Eingebaute Themes
  > 2. Mitgelieferte .json-Themes aus assets/themes/
  > 3. Benutzer-Themes aus %APPDATA%\SchreibmaschinePY\themes\ (dürfen überschreiben)
- **`sanitize_theme_key(name: str) -> str`** *(Z. 435)*
  > Erzeugt aus einem Theme-Namen einen sicheren Dateinamen (ohne .json).
- **`save_user_theme(theme: Theme) -> Path`** *(Z. 441)*
  > Speichert ein Theme als .json im schreibbaren Benutzer-Theme-Ordner.
- **`is_user_theme(key: str) -> bool`** *(Z. 453)*
- **`delete_user_theme(key: str) -> bool`** *(Z. 457)*
  > Löscht eine Benutzer-Theme-Datei (eingebaute Themes bleiben erhalten).

---

## `core/timeline.py`

### Klassen

#### `class TimelineEvent` *(dataclass)* *(Z. 25)*

Ein einzelnes Ereignis auf der Projekt-Zeitschiene.

- **Felder:** `event_id: str`, `date_label: str`, `sort_key: str`, `title: str`, `track: str`, `location: str`, `characters: list[str]`, `chapter: str`, `source_key: str`, `notes: str`
- **`effective_sort_key(self) -> tuple[str, str]`**
- **`matches(self, query: str = '', track_filter: str = '') -> bool`**
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: dict[str, Any]) -> TimelineEvent | None`**

#### `class ProjectTimeline` *(Z. 110)*

Lädt und speichert zeitschiene.yaml und generiert Djot-Zeittafeln.

- **`__init__(self, path: Path | None = None, events: list[TimelineEvent] | None = None, tracks: list[str] | None = None)`**
- **`load(cls, path: Path) -> ProjectTimeline`**
- **`save(self) -> None`**
- **`ensure_track(self, track: str) -> str`**
- **`upsert(self, event: TimelineEvent) -> None`**
- **`remove(self, event_id: str) -> None`**
- **`render_djot_table(self, heading: str = 'Zeittafel', track_filter: str = '') -> str`**
  > Erzeugt eine saubere Djot-Tabelle für den Anhang oder das Manuskript.

---

## `core/typography.py`

### Klassen

#### `class TypographyProfile` *(dataclass)* *(Z. 5)*

- **Felder:** `key: str`, `name: str`, `double_open: str`, `double_close: str`, `single_open: str`, `single_close: str`, `en_dash: bool`, `ellipsis: bool`, `enabled: bool`

#### `class TypographyEngine` *(Z. 67)*

Prüft beim Tippen, ob ein Zeichen typografisch ersetzt werden soll.

- **`__init__(self, profile: TypographyProfile | None = None)`**
- **`process(self, typed_char: str, text_before: str) -> tuple[int, str] | None`**
  > Gibt (anzahl_zu_loeschender_zeichen, ersatztext) zurück
  > oder None, wenn das Zeichen normal getippt werden soll.

---

## `core/typst_params.py`

Deklarativer Typst-Rückkanal-Parser (// @param ...).

Reines Standardbibliothek-Modul ohne GUI- oder App-Abhängigkeiten — direkt
wiederverwendbar in SchreibmaschinePY, Kochmaschine, TaxoLang-Editor und Screenmaschine.

Unterstützte Header-Syntax in .typ-Vorlagen:
    // @param <key> | <type[(args)]> | <label> [| default=<val>] [| meta=<meta_key>] [| group=<name>] [| hint=<text>]

Unterstützte Typen:
    - str
    - bool
    - int  oder int(min..max)
    - float oder float(min..max)
    - choice(a,b,c)

### Klassen

#### `class TypstParam` *(dataclass)* *(Z. 40)*

Ein aus einer .typ-Vorlage deklarativ gelesener sys.inputs-Parameter.

- **Felder:** `key: str`, `param_type: str`, `label: str`, `default: str`, `choices: tuple[str, ...]`, `min_value: float | None`, `max_value: float | None`, `meta: str`, `group: str`, `hint: str`
- **`default_as_bool(self) -> bool`**
- **`default_as_int(self, fallback: int = 0) -> int`**
- **`default_as_float(self, fallback: float = 0.0) -> float`**
- **`resolve_initial_value(self, metadata: Mapping[str, Any] | None = None) -> str`**
  > Bestimmt den Startwert für die UI: prüft zuerst eine optionale Metadaten-Zuordnung
  > (auch kommagetrennte Fallback-Schlüssel wie 'titel,title') und fällt auf `default` zurück.
- **`format_typst_input(self, value: Any) -> str`**
  > Konvertiert einen UI-/Python-Wert in das erwartete Typst-sys.inputs-Stringformat.

### Funktionen

- **`parse_typst_params_from_text(text: str, *, source: str = '<string>') -> list[TypstParam]`** *(Z. 243)*
  > Parst alle gültigen `// @param ...`-Deklarationen aus einem Typst-Quelltext.
  > Fehlerhafte Zeilen werden protokolliert und sicher übersprungen.
- **`parse_typst_params(template_path: Path | str) -> list[TypstParam]`** *(Z. 324)*
  > Liest und parst alle `// @param`-Deklarationen einer `.typ`-Vorlagendatei fehlertolerant.
- **`group_typst_params(params: Iterable[TypstParam], default_group: str = 'Allgemein') -> list[tuple[str, list[TypstParam]]]`** *(Z. 337)*
  > Gruppiert Parameter stabil in ihrer Deklarationsreihenfolge nach `group`.

---

## `core/typst_runner.py`

### Klassen

#### `class TypstError(RuntimeError)` *(Z. 15)*

Wird geworfen, wenn Typst nicht gefunden wird oder die Kompilierung fehlschlägt.


#### `class TypstResult` *(dataclass)* *(Z. 20)*

- **Felder:** `output_pdf: Path`, `warnings: str`

### Funktionen

- **`render_typst(template: Path, output_pdf: Path, *, inputs: dict[str, Any] | None = None, data: dict[str, Any] | None = None, typst_bin: str | Path | None = None, root_dir: Path | None = None, font_paths: list[Path] | None = None, cwd: Path | None = None) -> TypstResult`** *(Z. 25)*
  > Kompiliert eine Typst-Vorlage in ein PDF.
  >
  > Unterstützt sowohl klassische Key-Value-Inputs (`inputs`) als auch
  > strukturierte JSON-Daten (`data`), die Typst über `json(sys.inputs.data)`
  > einlesen kann – sicher innerhalb von `--root`.
