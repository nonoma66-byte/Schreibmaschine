# Code-Referenz: SchreibmaschinePY

- **Version:** `v4.5.0.0` (`4.5.0.0`) | **Stand:** `2026-12-08 17:10`
> Automatisch aus den Python-Docstrings generiert.

## Inhaltsverzeichnis

- [`core/__init__.py`](#core--init--py)
- [`core/completer.py`](#corecompleterpy)
- [`core/djot_parser.py`](#coredjot-parserpy)
- [`core/document.py`](#coredocumentpy)
- [`core/exporter.py`](#coreexporterpy)
- [`core/i18n.py`](#corei18npy)
- [`core/lexicon.py`](#corelexiconpy)
- [`core/pagination.py`](#corepaginationpy)
- [`core/plugins.py`](#corepluginspy)
- [`core/project.py`](#coreprojectpy)
- [`core/regex_store.py`](#coreregex-storepy)
- [`core/settings.py`](#coresettingspy)
- [`core/sound.py`](#coresoundpy)
- [`core/spellchecker.py`](#corespellcheckerpy)
- [`core/themes.py`](#corethemespy)
- [`core/timeline.py`](#coretimelinepy)
- [`core/typography.py`](#coretypographypy)
- [`core/typst_params.py`](#coretypst-paramspy)
- [`core/typst_runner.py`](#coretypst-runnerpy)
- [`generate_theme_sounds.py`](#generate-theme-soundspy)
- [`main.py`](#mainpy)
- [`plugins/bib_editor.py`](#pluginsbib-editorpy)
- [`plugins/bilder.py`](#pluginsbilderpy)
- [`plugins/blindtext.py`](#pluginsblindtextpy)
- [`plugins/chassis_picker.py`](#pluginschassis-pickerpy)
- [`plugins/daisy_wheel.py`](#pluginsdaisy-wheelpy)
- [`plugins/feinsatz.py`](#pluginsfeinsatzpy)
- [`plugins/fuellwoerter.py`](#pluginsfuellwoerterpy)
- [`plugins/handbuch.py`](#pluginshandbuchpy)
- [`plugins/jahrbuch.py`](#pluginsjahrbuchpy)
- [`plugins/komma_lektorat.py`](#pluginskomma-lektoratpy)
- [`plugins/mikrotypografie.py`](#pluginsmikrotypografiepy)
- [`plugins/openthesaurus.py`](#pluginsopenthesauruspy)
- [`plugins/url_to_bib.py`](#pluginsurl-to-bibpy)
- [`ui/__init__.py`](#ui--init--py)
- [`ui/bib_dialog.py`](#uibib-dialogpy)
- [`ui/command_palette.py`](#uicommand-palettepy)
- [`ui/editor.py`](#uieditorpy)
- [`ui/export_dialog.py`](#uiexport-dialogpy)
- [`ui/glyph_picker.py`](#uiglyph-pickerpy)
- [`ui/help_dialogs.py`](#uihelp-dialogspy)
- [`ui/highlighter.py`](#uihighlighterpy)
- [`ui/import_dialog.py`](#uiimport-dialogpy)
- [`ui/lexicon_panel.py`](#uilexicon-panelpy)
- [`ui/main_window.py`](#uimain-windowpy)
- [`ui/notes_panel.py`](#uinotes-panelpy)
- [`ui/plugin_dialog.py`](#uiplugin-dialogpy)
- [`ui/project_settings_panel.py`](#uiproject-settings-panelpy)
- [`ui/project_tree.py`](#uiproject-treepy)
- [`ui/search_dialog.py`](#uisearch-dialogpy)
- [`ui/settings_dialog.py`](#uisettings-dialogpy)
- [`ui/splash.py`](#uisplashpy)
- [`ui/table_dialog.py`](#uitable-dialogpy)
- [`ui/timeline_dialog.py`](#uitimeline-dialogpy)
- [`ui/tools_panel.py`](#uitools-panelpy)
- [`ui/view_panel.py`](#uiview-panelpy)

---

## `core/__init__.py`

---

## `core/completer.py`

### Klassen

#### `class GhostwriterCompleter`

Projektbezogene Wortvervollständigung („Ghostwriter“):
Speist sich aus Projektwörterbuch (woerterbuch.txt) sowie längeren Wörtern
aus dem aktuellen Manuskript und liefert den fehlenden Wortrest als Geistertext.

- **`__init__(self, min_prefix: int, min_doc_word_len: int)`**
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

#### `class Heading`

#### `class EditorialNote`

#### `class EditorialItem`

#### `class FootnoteRef`

### Funktionen

#### `_line_number_at(text: str, pos: int) -> int`

#### `extract_headings(text: str) -> list[Heading]`

Liest alle Djot-Überschriften (# bis ######) inkl. Zeile und Position aus.


#### `extract_notes(text: str) -> list[EditorialNote]`

Liest alle Lektorats-Kommentare ({% ... %}) aus.


#### `extract_editorial_items(text: str) -> list[EditorialItem]`

Liest alle Lektorats-Markierungen ({% %}, {= =}, {+ +}, {- -}) chronologisch aus.


#### `extract_footnotes(text: str) -> list[FootnoteRef]`

Liest alle Fußnoten-Verweise ([^1]) und Definitionen ([^1]:) aus.


---

## `core/document.py`

### Klassen

#### `class DjotDocument`

Repräsentiert eine einzelne .dj-Datei (YAML-Metadaten + reiner Djot-Text).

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

#### `split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]`

Trennt einen YAML-Kopf (--- ... ---) am Dateianfang vom eigentlichen Djot-Text.


#### `join_frontmatter(metadata: dict[str, Any], body: str) -> str`

Fügt YAML-Metadaten und Djot-Text wieder zu einer Datei zusammen.


---

## `core/exporter.py`

### Klassen

#### `class ExportOptions`

Konfiguration für einen einzelnen Export-Lauf.

#### `class ExportError`

Wird geworfen, wenn Pandoc oder Typst einen Fehler meldet.

#### `class Exporter`

Zentrale Export- und Import-Engine für Pandoc & Typst.

- **`__init__(self, settings: AppSettings, plugin_manager)`**
- **`pandoc_exe(self) -> str`**
- **`typst_exe(self) -> str`**
- **`_resolve_resource_dir(opt: ExportOptions) -> Path | None`**
  > Ermittelt das Basisverzeichnis für relative Medienpfade (z. B. bilder/).
- **`_append_citation_args(self, cmd: list[str], opt: ExportOptions, tmp_dir: Path) -> None`**
  > Aktiviert Bildunterschriften/Ausrichtung, Plugin-Lua-Filter sowie [@key]-Zitate (--citeproc).
- **`collect_project_chapters(project: BookProject) -> list[tuple[str, str]]`**
  > Liest alle Kapitel eines Projekts als [(Titel, Djot-Text), ...] ein.
- **`merge_chapters_djot(chapters: list[tuple[str, str]]) -> str`**
- **`export_djot(self, djot_text: str, options: ExportOptions, chapters: list[tuple[str, str]] | None) -> Path`**
- **`_export_typst_pdf(self, djot_text: str, opt: ExportOptions, is_letter: bool) -> Path`**
- **`_export_pandoc_direct(self, djot_text: str, opt: ExportOptions) -> Path`**
- **`_export_html_site(self, djot_text: str, opt: ExportOptions, chapters: list[tuple[str, str]] | None) -> Path`**
- **`import_file_to_djot(self, source_path: Path) -> str`**
  > Importiert .docx, .odt, .html oder .md über Pandoc sauber nach Djot (ohne Style-Ballast).
- **`html_to_djot(self, html_snippet: str) -> str`**
  > Wandelt HTML aus der Zwischenablage sauber in Djot um (entfernt CSS-, Div- & Span-Ballast).

### Funktionen

#### `is_helper_typst_file(filename: str) -> bool`

Prüft, ob eine .typ-Datei ein internes Hilfsmodul statt einer Hauptvorlage ist.


#### `list_available_typst_templates(prefix: str) -> list[Path]`

Listet alle nutzbaren Typst-Hauptvorlagen aus assets/templates/ (ohne Hilfsmodule).


#### `list_available_csl_files(project_root: Path | None) -> list[tuple[str, Path]]`

Listet verfügbare .csl-Dateien auf (Projektordner vor assets/csl vor assets/templates).


#### `resolve_csl_path(csl_ref: str, project_root: Path | None) -> Path | None`

Löst einen CSL-Dateinamen oder Pfad (z. B. aus projekt.yaml) zu einer echten Datei auf.


#### `_run_cmd(cmd: list[str], cwd: Path | None, input_text: str | None) -> str`

Führt ein externes CLI-Werkzeug sauber (unter Windows ohne Konsolenfenster) aus.


#### `_guess_image_ext(url: str, content_type: str, data: bytes) -> str`

#### `_localize_typst_remote_images(content_typ: Path, tmp_dir: Path) -> None`

Lädt http(s)-Bilder in content.typ lokal in tmp_dir herunter (Typst blockt Netzwerkzugriff).


#### `_prepend_typst_imports(content_typ: Path, imports: list[str], tmp_dir: Path) -> None`

Schreibt angeforderte Typst-Modul-Imports (#import "<modul>.typ": *) an den Kopf von content.typ.


#### `_register_icml_custom_styles(icml_path: Path) -> None`

Trägt eigene Div-Absatzformate (ParagraphStyle/...) sauber in <RootParagraphStyleGroup> der ICML ein.


---

## `core/i18n.py`

### Klassen

#### `class I18nManager`

Schlanke JSON-Übersetzungsverwaltung mit automatischem Fallback auf Deutsch.

- **`__init__(self, i18n_dir: Path | None, language: str)`**
- **`reload(self) -> None`**
- **`available_languages(self) -> list[tuple[str, str]]`**
  > Gibt [(code, anzeigename), ...] zurück.
- **`set_language(self, language: str) -> None`**
- **`tr(self, key: str, **kwargs) -> str`**

### Funktionen

#### `init_i18n(language: str) -> I18nManager`

#### `set_language(language: str) -> None`

#### `available_languages() -> list[tuple[str, str]]`

#### `tr(key: str, **kwargs) -> str`

---

## `core/lexicon.py`

### Klassen

#### `class LexiconEntry`

Ein einzelner Eintrag im Projektlexikon (Figur, Ort, Epoche, Fachbegriff, …).

- **`matches(self, query: str, category_filter: str) -> bool`**
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: dict[str, Any]) -> LexiconEntry | None`**

#### `class ProjectLexicon`

Lädt und speichert lexikon.yaml (inkl. eigener Projekt-Kategorien) und generiert Djot-Glossare.

- **`__init__(self, path: Path | None, entries: list[LexiconEntry] | None, categories: list[str] | None)`**
- **`_normalize_categories(cats: list[str]) -> list[str]`**
- **`_sync_entry_categories(self) -> None`**
  > Stellt sicher, dass jede in Einträgen genutzte Kategorie in self.categories vorkommt.
- **`_sort_entries(self) -> None`**
- **`load(cls, path: Path) -> ProjectLexicon`**
- **`save(self) -> None`**
- **`set_categories(self, categories: list[str]) -> None`**
- **`ensure_category(self, category: str) -> str`**
- **`upsert(self, entry: LexiconEntry, old_term: str | None) -> None`**
- **`remove(self, term: str) -> None`**
- **`all_terms(self) -> list[str]`**
  > Liefert alle Begriffe, Namen, Einzelwörter und Aliase für Ghostwriter & Rechtschreibung.
- **`render_glossary_djot(self, heading: str, category_filter: str, group_by_category: bool) -> str`**
  > Erzeugt eine Djot-Definitionsliste (wahlweise A–Z oder nach Kategorien gruppiert).

---

## `core/pagination.py`

### Klassen

#### `class PageProfile`

Konfiguration für Normseiten- oder DIN-5008-Brief-Berechnung.

- **`first_limit(self) -> int`**
- **`follow_limit(self) -> int`**

#### `class PaginationStats`

Ergebnis der Live-Seitenberechnung für Editor und Statusleiste.

### Funktionen

#### `compute_pagination(text: str, cursor_pos: int, profile: PageProfile) -> PaginationStats`

Berechnet Seitenumbrüche, aktuelle Seite und exakte Normseiten-Zahl.


---

## `core/plugins.py`

### Klassen

#### `class _BackgroundWorker`

Zentraler Hintergrund-Thread für Plugin-Aufgaben (Netzwerk, CLI-Tools, KI).

- **`__init__(self, fn: Callable[[], Any], parent) -> None`**
- **`run(self) -> None`**

#### `class PluginCommand`

#### `class PluginInfo`

#### `class AppContext`

Offizielle Schnittstelle (API v2.1), die jedes Plugin in register(ctx) erhält.

- **`__init__(self, manager: PluginManager, plugin_id: str, category: str)`**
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
- **`add_command(self, title: str, callback: Callable[[], Any], shortcut: str, keywords: str, menu_label: str | None, category: str | None) -> None`**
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
- **`get_service(self, name: str, default: Any) -> Any`**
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
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int) -> None`**
  > Wandelt Plugin-Blöcke (z. B. ::: rezept) vor Pandoc in Djot oder Raw-Typst um.
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int) -> None`**
  > Bereinigt oder transformiert Djot-Text direkt nach Import oder bereinigtem Einfügen.
- **`register_metadata_schema(self, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
  > Registriert ein Zusatz-Metadaten-Schema für den YAML-Kopf im linken Projektpanel.
- **`add_bib_entry(self, entry_type: str, key: str, fields: dict[str, str], bib_path: Path | None) -> tuple[bool, str]`**
  > Schreibt einen BibTeX-Eintrag dublettensicher in literatur.bib.
- **`register_view_mode(self, mode_id: str, label: str, widget, shortcut: str, on_activate: Callable[[], Any] | None) -> None`**
  > Registriert eine alternative Hauptansicht im mittleren QStackedWidget (z. B. Papier-Vorschau).
- **`switch_view_mode(self, mode_id: str) -> None`**
  > Wechselt die mittlere Hauptansicht (z. B. zurück auf 'editor' oder auf ein Plugin-View).
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
  > Fügt einen eigenen Tab links ('left') oder rechts ('right') ein (wird beim Neuladen abgeräumt).
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str)`**
  > Hängt einen Button an ein Seitenpanel ('notes', 'tools', 'view', 'project') und räumt ihn sauber ab.
- **`add_status_widget(self, widget) -> None`**
  > Fügt ein dauerhaftes Widget in die Statusleiste ein (wird beim Neuladen abgeräumt).
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None, on_error: Callable[[str], None] | None) -> _BackgroundWorker`**
  > Führt fn() in einem sicheren QThread aus und liefert das Ergebnis an den UI-Thread zurück.
- **`render_typst(self, template: str | Path, output_pdf: str | Path, *, inputs: dict[str, Any] | None, data: dict[str, Any] | None, root_dir: str | Path | None, font_paths: list[Path] | None, cwd: str | Path | None)`**
  > Kompiliert eine Typst-Vorlage (optional mit JSON-Daten) über den konfigurierten Typst-Pfad.
- **`get_text(self) -> str`**
- **`get_selection(self) -> str`**
- **`insert_text(self, text: str) -> None`**
- **`replace_selection(self, text: str) -> None`**
- **`set_highlights(self, ranges: list[tuple[int, int]], color: str) -> None`**
  > Hebt Textbereiche [(start, length), ...] farbig im Editor hervor.
- **`clear_highlights(self) -> None`**
- **`add_completer_words(self, words: list[str] | set[str]) -> None`**
  > Fügt dem Ghostwriter-Completer zusätzliche Vorschlagswörter hinzu.
- **`show_status(self, message: str, timeout_ms: int) -> None`**
- **`_config_path(self) -> Path`**
- **`load_config(self, default: dict[str, Any] | None) -> dict[str, Any]`**
  > Lädt globale Plugin-Einstellungen aus <user_data_dir>/plugin_configs/.
- **`save_config(self, data: dict[str, Any]) -> None`**
  > Speichert globale Plugin-Einstellungen als JSON im Benutzerordner.
- **`_project_yaml_path(self) -> Path | None`**
- **`load_project_config(self, default: dict[str, Any] | None) -> dict[str, Any]`**
  > Lädt projektbezogene Plugin-Daten unter plugins.<plugin_id> aus projekt.yaml.
- **`save_project_config(self, data: dict[str, Any]) -> bool`**
  > Speichert projektbezogene Plugin-Daten unter plugins.<plugin_id> in projekt.yaml.

#### `class PluginManager`

Lädt .py- und .pyc-Plugins (API v2.1), verwaltet Kategorien, Pinning, Hooks & Rechte.

- **`__init__(self, window, is_admin: bool, app_mode: str)`**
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
- **`register_export_preprocessor(self, fn: Callable[[str, Any], str], priority: int) -> None`**
- **`register_import_postprocessor(self, fn: Callable[[str, str], str], priority: int) -> None`**
- **`run_export_preprocessors(self, djot_text: str, options: Any) -> str`**
  > Führt alle registrierten Export-Preprocessoren nach Priorität aus.
- **`run_import_postprocessors(self, djot_text: str, source_kind: str) -> str`**
  > Führt alle registrierten Import-Postprocessoren nach Priorität aus.
- **`register_metadata_schema(self, plugin_id: str, schema_id: str, title: str, fields: list[dict[str, Any]]) -> None`**
- **`register_view_mode(self, plugin_id: str, mode_id: str, label: str, widget, shortcut: str, on_activate: Callable[[], Any] | None, category: str) -> None`**
- **`add_panel_tab(self, side: str, widget, title: str) -> None`**
- **`add_panel_button(self, panel: str, label: str, callback: Callable[[], Any], tooltip: str) -> QPushButton | None`**
- **`add_status_widget(self, widget) -> None`**
- **`run_background(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None, on_error: Callable[[str], None] | None) -> _BackgroundWorker`**
- **`emit(self, event_name: str, *args, **kwargs) -> None`**
- **`register_service(self, name: str, service: Any) -> None`**
- **`get_service(self, name: str, default: Any) -> Any`**
- **`load_all(self, disabled_ids: set[str] | list[str] | None) -> None`**
  > Scannt alle Plugin-Ordner und lädt alle nicht deaktivierten .py- und .pyc-Plugins.
- **`_load_single_plugin(self, plugin_id: str, path: Path, default_cat: str) -> None`**
- **`populate_menu(self, menu, on_manage: Callable[[], Any] | None, pinned_ids: list[str] | None) -> None`**
  > Füllt das Top-Level-Menü 'Plugins' mit Schnellzugriff (Pinning) und Kategorie-Untermenüs.

### Funktionen

#### `get_plugin_dirs() -> list[Path]`

Liefert alle Plugin-Suchordner (Programmordner + Benutzerordner inkl. Portable-Modus).


---

## `core/project.py`

### Klassen

#### `class ProjectArchiveError`

Wird geworfen, wenn ein Projekt-ZIP nicht sicher exportiert oder importiert werden kann.

#### `class BookProject`

Verwaltet einen Buchprojekt-Ordner inkl. projekt.yaml, .djpr-Manifest, Reihenfolge und Snapshots.

- **`root_dir(self) -> Path`**
- **`config_path(self) -> Path`**
- **`djpr_path(self) -> Path`**
  > Liefert die vorhandene .djpr-Datei oder den Standardpfad für das Projektmanifest.
- **`manuscript_dir(self) -> Path`**
- **`notes_dir(self) -> Path`**
- **`snapshots_dir(self) -> Path`**
- **`write_djpr_manifest(self, filename: str | None) -> Path`**
  > Schreibt das menschenlesbare .djpr-Projektmanifest im Projekt-Hauptordner.
- **`create(cls, root: Path, title: str, author: str) -> BookProject`**
  > Legt ein neues, sauberes Buchprojekt mit erstem Kapitel, Notizdatei und .djpr-Manifest an.
- **`load(cls, root: Path | str) -> BookProject`**
  > Öffnet ein bestehendes Buchprojekt (Ordner oder .djpr-Datei) und gleicht Dateien ab.
- **`save_config(self) -> None`**
  > Speichert die projekt.yaml und erhält dabei bestehende Zusatzblöcke (z. B. settings, plugins).
- **`sync_files(self) -> None`**
  > Entfernt gelöschte Dateien aus der Liste und nimmt neue .dj-Dateien automatisch auf.
- **`add_file(self, filename: str, is_note: bool, title: str | None) -> Path`**
  > Legt eine neue Kapitel- oder Notizdatei an und trägt sie in projekt.yaml ein.
- **`get_all_document_paths(self) -> list[Path]`**
- **`get_all_tags(self) -> list[str]`**
  > Sammelt alle im Projekt verwendeten Tags alphabetisch.
- **`create_snapshot(self, file_path: Path, milestone_label: str | None) -> Path | None`**
  > Erstellt eine Sicherungskopie im .snapshots/-Ordner.
  > - Ohne milestone_label: rotierender automatischer Puffer (max_snapshots Stück pro Datei).
  > - Mit milestone_label: dauerhafter Meilenstein (wird nicht automatisch gelöscht).

### Funktionen

#### `_slugify_project_name(name: str, fallback: str) -> str`

Erzeugt einen dateisystemsicheren Dateinamen (ohne Endung) aus dem Projekttitel.


#### `resolve_project_root(path: Path | str) -> tuple[Path, Path]`

Löst einen Projektordner, eine .djpr-Manifestdatei oder eine projekt.yaml
zu `(project_root, config_path)` auf.


#### `resolve_export_defaults(settings: AppSettings | None, project: BookProject | None) -> dict[str, Any]`

Führt die zweistufigen Export-Defaults zusammen:
Grundwerte < Globale Defaults (settings.json) < Projekt-Defaults (projekt.yaml).
Gibt immer ein vollständiges, validiertes Dictionary zurück.


#### `_is_zip_excluded(rel_path: Path) -> bool`

Prüft, ob ein relativer Projektpfad beim ZIP-Export ausgelassen werden soll.


#### `export_project_zip(project: BookProject, zip_path: Path | str) -> Path`

Packt alle relevanten Projektdateien portabel in ein .zip-Archiv.
Schließt .snapshots/, Caches und temporäre Dateien zuverlässig aus.


#### `_validate_zip_member(info: zipfile.ZipInfo, dest_root: Path) -> Path | None`

Validiert einen ZIP-Eintrag streng gegen Zip-Slip, absolute Pfade und Symlinks.


#### `import_project_zip(zip_path: Path | str, target_dir: Path | str, *, allow_overwrite: bool) -> Path`

Entpackt ein exportiertes Projekt-ZIP sicher in `target_dir` (mit Zip-Slip- und Konfliktprüfung)
und liefert den aufgelösten Projekt-Hauptordner zurück.


---

## `core/regex_store.py`

Gemeinsamer Regex-Verlauf & Favoriten-Speicher (D3b).

Schlankes Standardbibliothek-Modul für persistente Such-/Ersetzungsmuster
(inkl. $1/$2-Gruppen), direkt wiederverwendbar in SchreibmaschinePY,
Kochmaschine, TaxoLang-Editor und Screenmaschine.

Standard-Ablage:
    get_user_data_dir() / "regex_patterns.json" (automatisch Portable-sicher)

### Klassen

#### `class RegexHistoryEntry`

Ein automatisch gemerkter Such-/Ersetzungs-Eintrag im Verlauf.

- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexHistoryEntry | None`**

#### `class RegexFavorite`

Ein benannter, dauerhaft gespeicherter Such-/Ersetzungs-Favorit.

- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: Any) -> RegexFavorite | None`**

#### `class RegexPatternStore`

Verwaltet Suchverlauf (max. 20) und benannte Regex-Favoriten als JSON.

- **`__init__(self, path: Path | str | None, *, max_history: int) -> None`**
- **`load(self) -> RegexPatternStore`**
  > Lädt Verlauf und Favoriten fehlertolerant von der Platte.
- **`save(self) -> Path`**
  > Schreibt den aktuellen Stand als menschenlesbares UTF-8-JSON.
- **`list_history(self) -> list[RegexHistoryEntry]`**
- **`add_history(self, find: str, replace: str, *, regex: bool, case_sensitive: bool) -> RegexHistoryEntry | None`**
  > Merkt ein Muster ganz oben im Verlauf (dublettenfrei, max. `max_history`).
- **`clear_history(self) -> None`**
- **`list_favorites(self) -> list[RegexFavorite]`**
- **`get_favorite(self, name: str) -> RegexFavorite | None`**
- **`upsert_favorite(self, name: str, find: str, replace: str, *, description: str, regex: bool, case_sensitive: bool) -> RegexFavorite`**
  > Legt einen benannten Favoriten an oder aktualisiert einen bestehenden (Name case-insensitive).
- **`delete_favorite(self, name: str) -> bool`**
  > Löscht einen benannten Favoriten und gibt True zurück, falls er existierte.

### Funktionen

#### `translate_dollar_replacement(replacement: str) -> str`

Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \1.


#### `default_regex_store_path() -> Path`

Liefert den Portable-sicheren Standardpfad für regex_patterns.json.


---

## `core/settings.py`

### Klassen

#### `class AppSettings`

Globale Programmeinstellungen (gespeichert in settings.json).

- **`add_recent_file(self, path: Path | str, limit: int) -> None`**
  > Merkt eine zuletzt geöffnete Datei (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_file(self, path: Path | str) -> None`**
- **`clear_recent_files(self) -> None`**
- **`add_recent_project(self, path: Path | str, limit: int) -> None`**
  > Merkt einen zuletzt geöffneten Projektordner (neueste zuerst, max. `limit` Einträge).
- **`remove_recent_project(self, path: Path | str) -> None`**
- **`clear_recent_projects(self) -> None`**
- **`auto_detect_missing_tools(self, verify_existing: bool) -> bool`**
  > Füllt leere oder defekte Programmpfade automatisch mit funktionierenden Binaries.
  > Bei verify_existing=False (Programmstart) werden bestehende Dateipfade ohne Subprozess akzeptiert.
- **`available_tools(self) -> dict[str, bool]`**
  > Liefert den Verfügbarkeitsstatus aller Export-/Import-Werkzeuge.
- **`to_dict(self) -> dict[str, Any]`**
- **`load(cls, path: Path | None) -> AppSettings`**
- **`save(self, path: Path | None) -> None`**

### Funktionen

#### `normalize_export_defaults(raw: dict[str, Any] | None, *, partial: bool) -> dict[str, Any]`

Normalisiert und validiert ein Export-Defaults-Dictionary defensiv gegen fehlende
oder ungültige Werte.
- partial=False: liefert immer alle Schlüssel mit sicheren Fallbacks (für settings.json).
- partial=True: liefert nur explizit gesetzte, gültige Überschreibungen (für projekt.yaml).


#### `get_app_base_dir() -> Path`

Liefert das Programmverzeichnis – sowohl im Dev-Modus als auch unter Nuitka (--standalone).


#### `get_user_data_dir() -> Path`

Liefert den beschreibbaren Benutzer-Datenordner (%APPDATA%\SchreibmaschinePY).
Liegt eine Datei 'portable.flag' im Programmordner, wird portabel dort gespeichert.


#### `get_default_documents_dir() -> Path`

Liefert den echten Dokumente-Ordner des Benutzers (auch bei verschobenen
Windows-Bibliotheken wie D:\Users\...\Dokumente oder OneDrive).
Fällt defensiv auf ~/Documents bzw. das Home-Verzeichnis zurück.


#### `_is_working_executable(exe_path: str) -> bool`

Prüft einmalig (gecacht), ob eine ausführbare Datei wirklich startet (--version -> Exit 0).


#### `_iter_tool_candidates(tool_key: str) -> list[str]`

Sammelt alle möglichen Fundorte (kompletter PATH + typische Windows-Installationsordner).


#### `detect_tool_path(tool_key: str) -> str`

Sucht externe Programme (Pandoc, Typst, LaTeX) und überspringt defekte Shims.


#### `is_tool_available(path_str: str) -> bool`

Prüft, ob ein konfigurierter Programmpfad existiert und tatsächlich ausführbar ist.


#### `get_dict_dirs() -> list[Path]`

Liefert alle Suchordner für Hunspell-Wörterbücher (.dic/.aff):
zuerst das Benutzerverzeichnis (%APPDATA%\SchreibmaschinePY\dicts),
danach assets/dicts im Programmverzeichnis (Nuitka- & Portable-sicher).


#### `list_installed_dicts(dicts_dir: Path | None) -> list[str]`

Listet alle vorhandenen Hunspell-Wörterbücher (.dic + .aff) aus Benutzer- und App-Ordner auf.


#### `_norm_path_key(path_str: str) -> str`

Normalisiert einen Pfad für dublettenfreie Vergleiche (unter Windows case-insensitive).


---

## `core/sound.py`

### Klassen

#### `class TypewriterSound`

Spielt Tippgeräusche und Wagenrücklauf-Klingel ab (inkl. Live-Soundwechsel pro Theme).

- **`__init__(self, parent, enabled: bool)`**
- **`set_sounds(self, key_path: Path | None, bell_path: Path | None)`**
  > Schaltet Tipp- und Klingel-Sound live um (None = Standard-WAV).
- **`play_key(self)`**
- **`play_return(self)`**
- **`play_bell(self)`**
- **`stop(self)`**
  > Stoppt laufende Sound-Effekte sauber (z. B. beim Beenden der App).
- **`_ensure_default_sounds(self)`**
  > Erzeugt beim ersten Start einfache Standard-WAVs, falls keine eigenen vorhanden sind.
- **`_write_click_wav(path: Path)`**
- **`_write_bell_wav(path: Path)`**

---

## `core/spellchecker.py`

### Klassen

#### `class SpellChecker`

Kapselt spylls (Hunspell), Sprach-Tags ({lang=...}) und das Projektwörterbuch.

- **`__init__(self, dicts_dir: Path | None, default_lang: str)`**
- **`_scan_available_dicts(self) -> None`**
  > Merkt sich alle vorhandenen .dic/.aff-Paare (Lazy Loading beim ersten Zugriff).
- **`available_languages(self) -> list[str]`**
- **`has_dictionaries(self) -> bool`**
- **`_resolve_lang(self, lang: str | None) -> str | None`**
- **`_get_dictionary(self, lang: str | None)`**
- **`set_project_dictionary(self, path: Path | None) -> None`**
  > Lädt die projektbezogene woerterbuch.txt (ein Wort pro Zeile).
- **`add_to_project_dictionary(self, word: str) -> bool`**
  > Fügt ein Wort (z. B. Eigenname/Ort) dauerhaft zu woerterbuch.txt hinzu.
- **`is_correct(self, word: str, lang: str | None) -> bool`**
  > Prüft ein einzelnes Wort gegen Projektwörterbuch und Hunspell (mit Cache).
- **`suggest(self, word: str, lang: str | None, max_results: int) -> list[str]`**
  > Liefert bis zu max_results Korrekturvorschläge für ein unbekanntes Wort.
- **`set_language_map(self, mapping: dict[str, str]) -> None`**
  > Speichert die Zuweisung aus den Programmeinstellungen (z. B. la -> __ignore__).

---

## `core/themes.py`

### Klassen

#### `class Theme`

### Funktionen

#### `get_app_root() -> Path`

Nuitka- (--standalone) und dev-sicherer Projekt-/Programmordner.


#### `get_builtin_themes_dir() -> Path`

#### `get_user_themes_dir() -> Path`

Schreibbares Benutzerverzeichnis für eigene Themes (%APPDATA%\SchreibmaschinePY\themes).


#### `resolve_theme_asset(ref: str, subdirs: tuple[str, ...]) -> Path | None`

Löst einen Dateinamen oder relativen Pfad aus einem Theme Nuitka-sicher auf.
Suchreihenfolge: absoluter Pfad -> Benutzer-Themes -> Projekt/assets/<subdir> -> Projektordner.


#### `_theme_from_dict(key: str, data: dict) -> Theme`

Erstellt ein Theme mit sicheren Fallbacks für fehlende Felder.


#### `load_all_themes(themes_dir: Path | None) -> dict[str, Theme]`

Lädt Themes in der Reihenfolge:
1. Eingebaute Themes
2. Mitgelieferte .json-Themes aus assets/themes/
3. Benutzer-Themes aus %APPDATA%\SchreibmaschinePY\themes\ (dürfen überschreiben)


#### `sanitize_theme_key(name: str) -> str`

Erzeugt aus einem Theme-Namen einen sicheren Dateinamen (ohne .json).


#### `save_user_theme(theme: Theme) -> Path`

Speichert ein Theme als .json im schreibbaren Benutzer-Theme-Ordner.


#### `is_user_theme(key: str) -> bool`

#### `delete_user_theme(key: str) -> bool`

Löscht eine Benutzer-Theme-Datei (eingebaute Themes bleiben erhalten).


---

## `core/timeline.py`

### Klassen

#### `class TimelineEvent`

Ein einzelnes Ereignis auf der Projekt-Zeitschiene.

- **`effective_sort_key(self) -> tuple[str, str]`**
- **`matches(self, query: str, track_filter: str) -> bool`**
- **`to_dict(self) -> dict[str, Any]`**
- **`from_dict(cls, raw: dict[str, Any]) -> TimelineEvent | None`**

#### `class ProjectTimeline`

Lädt und speichert zeitschiene.yaml und generiert Djot-Zeittafeln.

- **`__init__(self, path: Path | None, events: list[TimelineEvent] | None, tracks: list[str] | None)`**
- **`_normalize_tracks(tracks: list[str]) -> list[str]`**
- **`_sync_event_tracks(self) -> None`**
- **`_sort_events(self) -> None`**
- **`load(cls, path: Path) -> ProjectTimeline`**
- **`save(self) -> None`**
- **`ensure_track(self, track: str) -> str`**
- **`upsert(self, event: TimelineEvent) -> None`**
- **`remove(self, event_id: str) -> None`**
- **`render_djot_table(self, heading: str, track_filter: str) -> str`**
  > Erzeugt eine saubere Djot-Tabelle für den Anhang oder das Manuskript.

---

## `core/typography.py`

### Klassen

#### `class TypographyProfile`

#### `class TypographyEngine`

Prüft beim Tippen, ob ein Zeichen typografisch ersetzt werden soll.

- **`__init__(self, profile: TypographyProfile | None)`**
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

#### `class TypstParam`

Ein aus einer .typ-Vorlage deklarativ gelesener sys.inputs-Parameter.

- **`default_as_bool(self) -> bool`**
- **`default_as_int(self, fallback: int) -> int`**
- **`default_as_float(self, fallback: float) -> float`**
- **`resolve_initial_value(self, metadata: Mapping[str, Any] | None) -> str`**
  > Bestimmt den Startwert für die UI: prüft zuerst eine optionale Metadaten-Zuordnung
  > (auch kommagetrennte Fallback-Schlüssel wie 'titel,title') und fällt auf `default` zurück.
- **`format_typst_input(self, value: Any) -> str`**
  > Konvertiert einen UI-/Python-Wert in das erwartete Typst-sys.inputs-Stringformat.

### Funktionen

#### `_parse_type_spec(type_spec: str, *, source: str, line_no: int) -> tuple[str, tuple[str, ...], float | None, float | None] | None`

#### `_normalize_default(ptype: str, raw_default: str, choices: tuple[str, ...], min_val: float | None, max_val: float | None, *, source: str, line_no: int) -> str`

#### `parse_typst_params_from_text(text: str, *, source: str) -> list[TypstParam]`

Parst alle gültigen `// @param ...`-Deklarationen aus einem Typst-Quelltext.
Fehlerhafte Zeilen werden protokolliert und sicher übersprungen.


#### `parse_typst_params(template_path: Path | str) -> list[TypstParam]`

Liest und parst alle `// @param`-Deklarationen einer `.typ`-Vorlagendatei fehlertolerant.


#### `group_typst_params(params: Iterable[TypstParam], default_group: str) -> list[tuple[str, list[TypstParam]]]`

Gruppiert Parameter stabil in ihrer Deklarationsreihenfolge nach `group`.


#### `_self_test() -> None`

---

## `core/typst_runner.py`

### Klassen

#### `class TypstError`

Wird geworfen, wenn Typst nicht gefunden wird oder die Kompilierung fehlschlägt.

#### `class TypstResult`

### Funktionen

#### `render_typst(template: Path, output_pdf: Path, *, inputs: dict[str, Any] | None, data: dict[str, Any] | None, typst_bin: str | Path | None, root_dir: Path | None, font_paths: list[Path] | None, cwd: Path | None) -> TypstResult`

Kompiliert eine Typst-Vorlage in ein PDF.

Unterstützt sowohl klassische Key-Value-Inputs (`inputs`) als auch
strukturierte JSON-Daten (`data`), die Typst über `json(sys.inputs.data)`
einlesen kann – sicher innerhalb von `--root`.


---

## `generate_theme_sounds.py`

### Funktionen

#### `save_wav(filename: str, samples: list[float]) -> None`

speichert als WAV-Audio ins /assets/sound


#### `lowpass(samples: list[float], alpha: float) -> list[float]`

LOW-Pass Filter


#### `make_buero() -> None`

Sound für das Büro-Theme: Sehr dezenter, weicher Laptop-/Bürotastatur-Klick + Sanfter, unaufdringlicher Büro-Ping


#### `make_historiker() -> None`

Sound für das Historiker-Theme: Trockener, klassischer mechanischer Anschlag (Erika / Olympia) + Helle, klare Messing-Klingel


#### `make_steampunk() -> None`

Sound für das Steampunk-Theme: Schwerer, tiefer Messing-/Zahnrad-Anschlag + Dumpfe, warme Messingglocke


#### `make_scifi() -> None`

Sound für das SciFy-Theme: Kurzer, trockener Laser-Zirp (Frequenz-Sweep von 2600 Hz -> 420 Hz) + Subtiler Raumschiff-Sonar-/Terminal-Doppelping für Enter


#### `make_krimi() -> None`

Sound für das Krimi-Theme: Harter, metallischer Noir-Anschlag + Scharfe, knackige Metallklingel


#### `make_daisywheel() -> None`

Schnelles elektrisches 80er-Typenrad-Klacken (kurzes Anlauf-Tick + präziser Hammer + Klassischer 80er-Jahre-Elektronik-Piep


---

## `main.py`

### Funktionen

#### `_setup_error_logging() -> logging.Logger | None`

Richtet ein rotierendes error.log im Benutzerverzeichnis ein (Portable- & Nuitka-sicher).


#### `_extract_startup_target(args: list[str]) -> Path | None`

Liest eine per Doppelklick oder Kommandozeile übergebene Datei (.dj/.djpr) oder einen Projektordner aus.


#### `main()`

---

## `plugins/bib_editor.py`

### Klassen

#### `class BibRecord`

#### `class BibEditorDialog`

Vollständiger Editor zum Durchsuchen, Bearbeiten, Bereinigen und Löschen von literatur.bib-Einträgen.

- **`__init__(self, bib_path: Path | None, parent) -> None`**
- **`_build_ui(self) -> None`**
- **`_apply_styles(self) -> None`**
- **`_reload_file(self, keep_key: str) -> None`**
- **`_apply_filter(self, _text: str, select_key: str) -> None`**
- **`_confirm_discard_if_dirty(self) -> bool`**
- **`_on_row_changed(self, current_row: int, _c: int, prev_row: int, _pc: int) -> None`**
- **`_ensure_type_in_combo(self, entry_type: str) -> None`**
- **`_clear_form(self) -> None`**
- **`_load_record_into_form(self, rec: BibRecord) -> None`**
- **`_start_new_record(self) -> None`**
- **`_clear_url_fields(self) -> None`**
- **`_collect_fields(self) -> dict[str, str]`**
- **`_build_current_bibtex(self) -> str`**
- **`_on_field_edited(self) -> None`**
- **`_refresh_preview(self) -> None`**
- **`_save_current(self) -> bool`**
- **`_delete_current_record(self) -> None`**
- **`_copy_bibtex(self) -> None`**
- **`_insert_citation(self) -> None`**
- **`_close_checked(self) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

#### `_find_entry_end(text: str, open_brace_pos: int) -> int`

Findet die schließende '}' eines BibTeX-Eintrags unter Berücksichtigung von Verschachtelung & Quotes.


#### `_parse_fields_preserving_braces(body: str) -> dict[str, str]`

Parst BibTeX-Felder und entfernt nur die äußeren Begrenzer ({...} oder "...").


#### `load_bib_records(bib_path: Path) -> list[BibRecord]`

Liest alle BibTeX-Einträge inklusive ihrer exakten Zeichen-Offsets in der Datei.


#### `format_bib_record(entry_type: str, key: str, fields: dict[str, str]) -> str`

Formatiert einen BibTeX-Eintrag sauber mit stabiler Feldreihenfolge.


#### `_backup_bib(bib_path: Path) -> None`

#### `_open_bib_editor(ctx) -> None`

#### `register(ctx) -> None`

---

## `plugins/bilder.py`

### Klassen

#### `class ImageInsertDialog`

Komfortabler Dialog zum Auswählen, Ausrichten, Kopieren und Einfügen von Bildern in Djot.

- **`__init__(self, ctx, initial_alt: str, parent)`**
- **`_build_ui(self, initial_alt: str) -> None`**
- **`_populate_project_images(self) -> None`**
- **`_browse_file(self) -> None`**
- **`_on_existing_selected(self, index: int) -> None`**
- **`_on_path_text_changed(self, text: str) -> None`**
- **`_update_image_preview(self, path: Path) -> None`**
- **`_target_relative_path(self) -> str`**
- **`_build_djot_snippet(self, img_path: str) -> str`**
- **`_update_preview_djot(self) -> None`**
- **`_copy_image_if_needed(self, src: Path) -> str`**
- **`_on_accept(self) -> None`**

### Funktionen

#### `_slugify_filename(name: str) -> str`

Bereinigt Dateinamen für problemlose Djot-/Pandoc-/Typst-Pfade.


#### `_format_file_size(num_bytes: int) -> str`

#### `_resolve_base_dir(ctx) -> tuple[Path | None, str]`

Ermittelt das Projektverzeichnis (oder den Ordner der aktuellen Datei).


#### `register(ctx)`

Einstiegspunkt des Bild-Plugins.


---

## `plugins/blindtext.py`

### Klassen

#### `class BlindtextDialog`

- **`__init__(self, ctx, parent)`**
- **`_build_ui(self)`**
- **`_load_cfg_to_ui(self)`**
- **`_collect_cfg(self) -> dict`**
- **`_apply_preset(self, unit: str, amount: int)`**
- **`_reshuffle(self)`**
- **`_preview_bib_key(self, cfg: dict) -> str | None`**
- **`_preview_image_path(self, cfg: dict) -> str | None`**
- **`_update_preview(self)`**
- **`_on_insert(self)`**

### Funktionen

#### `_resolve_base_dir(ctx) -> Path | None`

Ermittelt den Projektordner oder Ordner der aktuellen Datei.


#### `_resolve_bib_path(ctx, base_dir: Path | None) -> Path | None`

Ermittelt den Pfad zur literatur.bib, falls bekannt oder im Projekt vorhanden.


#### `_read_bib_keys(bib_path: Path | None) -> list[str]`

#### `_ensure_demo_bib_entry(bib_path: Path) -> str`

Legt bei Bedarf einen sauberen Demo-Eintrag @blindtext2026 an.


#### `_find_existing_project_images(base_dir: Path | None) -> list[Path]`

#### `_generate_placeholder_image(base_dir: Path, filename: str) -> Path`

Erzeugt eine dezente 800x450-Platzhaltergrafik im warmen Papier-Look.


#### `_make_latin_sentence(rng: random.Random) -> str`

#### `_sentence_stream(lang: str, style: str, seed: int | None)`

#### `_build_paragraphs(lang: str, style: str, unit: str, amount: int, seed: int) -> list[str]`

#### `_decorate_inline(paragraph: str, lang: str) -> str`

Streut Djot-Inline-Formatierungen sauber in einen Absatz ein.


#### `generate_blindtext(cfg: dict, *, bib_key: str | None, image_rel_path: str | None, seed: int) -> str`

#### `_register_action_safe(ctx, label: str, callback: Callable[[], None], shortcut: str)`

Bindet das Plugin robust an die vorhandene PluginContext-API.


#### `register(ctx)`

---

## `plugins/chassis_picker.py`

### Klassen

#### `class ChassisPickerDialog`

Nicht-modaler Live-Tester für Typenwerk-Chassis-Bilder.

- **`__init__(self, ctx, parent)`**
- **`_build_ui(self) -> None`**
- **`_collect_images(self) -> list[tuple[str, str]]`**
  > Liefert [(Anzeigename, chassis_image_wert), ...].
- **`_reload_list(self) -> None`**
- **`_apply_chassis(self, value: str) -> None`**
- **`_update_preview(self, value: str) -> None`**
- **`_on_item_selected(self, current: QListWidgetItem | None, _previous) -> None`**
- **`_browse_image(self) -> None`**
- **`_save_to_theme(self) -> None`**

### Funktionen

#### `register(ctx) -> None`

---

## `plugins/daisy_wheel.py`

### Funktionen

#### `_draw_daisy_wheel(painter: QPainter, strike, progress: float, extend: float, impact: float, alpha: float, overlay) -> None`

60-FPS-Zeichenroutine für das rotierende 2D-Typenrad unter der Schreiblinie.


#### `register(ctx) -> None`

Registriert den Daisy-Wheel-Renderer, das 80er-Theme, den Befehl und den Panel-Button.


---

## `plugins/feinsatz.py`

### Klassen

#### `class _FeinsatzConfigDialog`

- **`__init__(self, ctx, parent)`**
- **`_apply_dict(self, data: dict[str, Any]) -> None`**
- **`_load_scope_values(self) -> None`**
- **`_reset_defaults(self) -> None`**
- **`_current_values(self) -> dict[str, float | int]`**
- **`_save(self) -> None`**

### Funktionen

#### `_get_plugin_data_dir(ctx) -> Path`

#### `_ensure_file(path: Path, content: str) -> Path`

#### `_load_effective_config(ctx) -> dict[str, Any]`

#### `_build_feinsatz_css(cfg: dict[str, Any]) -> str`

#### `toggle_inline_class_in_text(full_text: str, sel_start: int, sel_end: int, css_class: str) -> tuple[int, int, str, int, int]`

Reine Logik zum Ein-/Auswickeln von [...]{.<css_class>}.
Liefert (replace_start, replace_end, new_text, new_cursor_start, new_cursor_end).


#### `_toggle_span(ctx, css_class: str, label: str) -> None`

#### `_toggle_div(ctx, css_class: str, label: str) -> None`

#### `_insert_empty_div(ctx, css_class: str, label: str) -> None`

Fügt einen freistehenden Struktur-Div (z. B. ::: leerzeile) sauber zwischen Absätzen ein.


#### `_attach_tools_panel_section(ctx, on_insert_shy, on_insert_nbsp, on_insert_nnbsp, on_toggle_shy, on_toggle_quiet, on_open_settings)`

Hängt einen einklappbaren Feinsatz-Block direkt in ui/tools_panel.py ein.


#### `register(ctx) -> None`

---

## `plugins/fuellwoerter.py`

### Klassen

#### `class StyleHit`

#### `class StyleCheckDialog`

Schwebendes, nicht-modales Werkzeugfenster für die Stilprüfung.

- **`__init__(self, ctx)`**
- **`_build_ui(self)`**
- **`_build_settings_tab(self) -> QWidget`**
- **`_load_settings_into_ui(self)`**
- **`_parse_word_list(raw: str) -> list[str]`**
- **`_save_settings(self)`**
- **`_reset_defaults(self)`**
- **`run_analysis(self)`**
- **`_populate_fillers(self)`**
- **`_populate_list(self, widget: QListWidget, hits: list[StyleHit], empty_msg: str)`**
- **`_jump_to_item(self, item: QListWidgetItem)`**
- **`_update_editor_highlights(self)`**
- **`_clear_highlights_clicked(self)`**
- **`closeEvent(self, event)`**

### Funktionen

#### `_mask_djot(text: str) -> str`

Ersetzt Djot-Syntaxbereiche durch Leerzeichen gleicher Länge (Offsets bleiben exakt).


#### `_line_number_at(text: str, pos: int) -> int`

#### `find_fillers(text: str, filler_words: list[str]) -> list[StyleHit]`

#### `find_repetitions(text: str, window_size: int, min_word_len: int, stop_words: list[str] | None) -> list[StyleHit]`

#### `find_sentence_starts(text: str, min_streak: int) -> list[StyleHit]`

#### `_attach_panel_button(ctx, on_open)`

Hängt einen dezenten Öffnen-Button unten ins Lektorat-Panel (ohne Duplikate beim Neuladen).


#### `register(ctx)`

---

## `plugins/handbuch.py`

### Klassen

#### `class _HandbuchDialog`

- **`__init__(self, ctx, parent)`**
- **`_current_opts(self) -> dict[str, Any]`**
- **`_refresh_preview(self) -> None`**
- **`_on_insert(self) -> None`**
- **`_on_save_dj(self) -> None`**
- **`_on_export_pdf(self) -> None`**

### Funktionen

#### `_djot_cell(text: Any) -> str`

Bereinigt Text sicher für Djot-Tabellenzellen.


#### `_detect_app_version() -> str`

#### `_collect_system_snapshot(ctx) -> dict[str, Any]`

Liest Plugins, Befehle, Themes, Vorlagen, Wörterbücher und CSL-Stile live aus.


#### `build_handbook_djot(snapshot: dict[str, Any], opts: dict[str, Any]) -> str`

Erzeugt das komplette Benutzerhandbuch als sauberen Djot-Text.


#### `book_templates_sorted(book_tpls: list[Path]) -> list[Path]`

Sortiert Buch-/Dokumentvorlagen (A4-Artikel, Buchdruck, Jahrbuch zuerst).


#### `_build_pdf_export_options(output_path: Path, template_path: Path | None, opts: dict[str, Any], snapshot: dict[str, Any])`

#### `_export_handbook_pdf(ctx, djot_text: str, opts: dict[str, Any], snapshot: dict[str, Any], parent) -> None`

#### `register(ctx) -> None`

---

## `plugins/jahrbuch.py`

### Klassen

#### `class _JahrbuchConfigDialog`

- **`__init__(self, cfg: dict[str, Any], project_root: Path | None, parent)`**
- **`_pick_signet(self) -> None`**
- **`values(self) -> dict[str, Any]`**

#### `class _BeitragDialog`

- **`__init__(self, parent)`**
- **`_auto_sort(self, text: str) -> None`**
- **`build_djot(self) -> str`**

### Funktionen

#### `_typst_str(val: str) -> str`

Escaped einen Python-String sicher für Typst-Anführungszeichen.


#### `_typst_markup(val: str) -> str`

Bereitet Text für Typst-Markup-Blöcke [...] vor.


#### `_is_typst_book_export(options: Any) -> bool`

#### `_is_jahrbuch_template(options: Any) -> bool`

True, wenn explizit eine Jahrbuch- oder Mitteilungen-Typst-Vorlage gewählt ist.


#### `_parse_kv_lines(body: str) -> dict[str, str]`

#### `_convert_beitrag_typst(match: re.Match) -> str`

#### `_convert_beitrag_fallback(match: re.Match) -> str`

#### `_parse_bildreihe(match: re.Match)`

#### `_convert_bildreihe_typst(match: re.Match) -> str`

#### `_convert_bildreihe_fallback(match: re.Match) -> str`

#### `_convert_korresp_typst(match: re.Match) -> str`

#### `_convert_korresp_fallback(match: re.Match) -> str`

#### `preprocess_jahrbuch_djot(djot_text: str, options: Any) -> str`

Wandelt Jahrbuch-Container vor Pandoc in Typst (PDF) oder Standard-Djot (ePub/HTML/ODT) um.


#### `_split_caption_quelle(raw: str) -> tuple[str, str]`

Trennt Bildunterschrift und {\scriptsize Quelle: ...} aus LaTeX-Captions.


#### `_clean_tex_path(p: str) -> str`

#### `_import_jahrbuch_latex(ctx) -> None`

#### `register(ctx) -> None`

---

## `plugins/komma_lektorat.py`

### Klassen

#### `class CommaHint`

Ein einzelner Lektorats-Hinweis (⚠) mit exakten Zeichen-Offsets.

- **`fingerprint(self) -> tuple[str, int, str]`**
  > Schlüssel zum Ignorieren eines Hinweises innerhalb der aktuellen Sitzung.

#### `class KommaLektoratDialog`

Nicht-modaler Lektorats-Dialog für 80/20-Komma- & Satzanfang-Hinweise (⚠).

- **`__init__(self, ctx, parent)`**
- **`_build_ui(self) -> None`**
- **`_load_cfg_to_ui(self) -> None`**
- **`_on_rules_changed(self) -> None`**
- **`_reset_ignored(self) -> None`**
- **`run_analysis(self) -> None`**
- **`_show_hit_detail(self, hit: CommaHint) -> None`**
- **`_update_highlights(self) -> None`**
- **`_current_hit(self) -> CommaHint | None`**
- **`_jump_to_item(self, item: QListWidgetItem) -> None`**
- **`_apply_selected(self, _item) -> None`**
- **`_ignore_selected(self) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

#### `mask_protected_ranges(text: str) -> str`

Ersetzt geschützte Djot-Bereiche längentreu durch \x00 (Zeilenumbrüche bleiben erhalten).


#### `_line_number_at(text: str, pos: int) -> int`

#### `_extract_context(text: str, start: int, end: int, radius: int) -> str`

#### `_find_conjunction_commas(text: str, masked: str) -> list[CommaHint]`

#### `_find_infinitive_commas(text: str, masked: str) -> list[CommaHint]`

#### `_word_before_dot(masked: str, dot_pos: int) -> str`

#### `_find_sentence_start_caps(text: str, masked: str) -> list[CommaHint]`

#### `analyze_text(text: str, config: dict[str, Any] | None) -> list[CommaHint]`

Prüft Djot-Text rein offline auf 80/20-Komma- und Satzanfang-Hinweise.
Geschützte Djot-Bereiche bleiben vollständig unangetastet.


#### `_get_raw_editor_text(ctx) -> str`

#### `register(ctx) -> None`

---

## `plugins/mikrotypografie.py`

### Klassen

#### `class TypoSuggestion`

#### `class MicroTypographyDialog`

Schwebendes Werkzeugfenster für Mikrotypografie & Sonderzeichen-Anzeige.

- **`__init__(self, ctx)`**
- **`_build_ui(self)`**
- **`_load_cfg_to_ui(self)`**
- **`_on_rules_changed(self)`**
- **`run_analysis(self)`**
- **`_update_highlights(self)`**
- **`_jump_to_item(self, item: QListWidgetItem)`**
- **`_apply_single(self, _item)`**
- **`_apply_all(self)`**
- **`closeEvent(self, event)`**

### Funktionen

#### `_mask_protected(text: str) -> str`

Ersetzt geschützte Bereiche durch '#' gleicher Länge (Offsets bleiben exakt).


#### `_line_at(text: str, pos: int) -> int`

#### `_visualize(s: str) -> str`

Macht unsichtbare Leerzeichen in der Vorschau-Liste lesbar.


#### `_iter_paragraph_spans(text: str) -> list[tuple[int, int]]`

#### `_resolve_typography_profile(ctx, profile_key: str) -> TypographyProfile`

Ermittelt das Ziel-Profil für Anführungszeichen (explizit oder aus Projekt-Voreinstellung).


#### `_check_quotes(text: str, masked: str, profile: TypographyProfile, add_fn, add_warning_fn) -> None`

Prüft doppelte und paarige einfache Anführungszeichen absatzweise gegen das Ziel-Profil.


#### `analyze_microtypography(text: str, cfg: dict, quote_profile: TypographyProfile | None) -> list[TypoSuggestion]`

#### `find_existing_special_spaces(text: str) -> list[tuple[int, int]]`

#### `find_existing_dashes(text: str) -> list[tuple[int, int]]`

#### `find_existing_quotes(text: str) -> list[tuple[int, int]]`

#### `_get_raw_editor_text(ctx) -> str`

Liest den Editor-Text inkl. \u00A0 (Qt's toPlainText() wandelt NBSP sonst in ' ' um).


#### `_attach_panel_button(ctx, on_open)`

Hängt einen dezenten Öffnen-Button unten ins Lektorat-Panel (ohne Duplikate beim Neuladen).


#### `register(ctx)`

---

## `plugins/openthesaurus.py`

### Klassen

#### `class LocalThesaurus`

Lädt openthesaurus.txt einmalig (Lazy Loading) und indexiert alle Synsets.

- **`__init__(self) -> None`**
- **`find_dict_path(self) -> Path | None`**
- **`ensure_loaded(self) -> bool`**
- **`lookup(self, word: str, max_groups: int | None, max_per_group: int | None) -> tuple[list[list[tuple[str, str]]], int]`**
  > Liefert (Bedeutungsgruppen, Gesamtanzahl der Gruppen) ohne das gesuchte Wort selbst.

#### `class ThesaurusDialog`

Schwebendes, nicht-modales Synonym-Fenster mit Suche, Verlauf und Cursor-Folgen.

- **`__init__(self, ctx) -> None`**
- **`_build_ui(self) -> None`**
- **`_load_config(self) -> None`**
- **`_save_config(self) -> None`**
- **`_on_follow_toggled(self, checked: bool) -> None`**
- **`_on_editor_cursor_changed(self) -> None`**
- **`_sync_from_cursor_if_changed(self) -> None`**
- **`load_from_cursor(self) -> None`**
- **`open_for_word(self, word: str, target_cursor: QTextCursor | None, record_history: bool) -> None`**
- **`_on_manual_search(self) -> None`**
- **`_lookup_selected_synonym(self) -> None`**
- **`_go_back(self) -> None`**
- **`_lookup_word(self, word: str, record_history: bool) -> None`**
- **`_selected_clean_synonym(self) -> str`**
- **`_update_action_buttons(self) -> None`**
- **`_apply_selected_synonym(self, *_args) -> None`**
- **`_release_follow_guard(self) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

#### `_clean_term(raw: str) -> str`

Entfernt Zusätze wie (ugs.) oder [fachspr.] für sauberes Einfügen.


#### `_match_case(original: str, replacement: str) -> str`

Passt die Groß-/Kleinschreibung des Synonyms an das Ausgangswort an.


#### `_extract_word_and_cursor(editor) -> tuple[str, QTextCursor | None]`

Ermittelt das markierte Wort oder das Wort unter dem Cursor samt passendem QTextCursor.


#### `_replace_with_synonym(editor, target_cursor: QTextCursor, original_word: str, synonym: str) -> tuple[QTextCursor, str]`

Ersetzt den Bereich von target_cursor und liefert den neuen Cursor-Bereich + eingesetztes Wort.


#### `_populate_synonym_menu(menu: QMenu, editor, word: str, target_cursor: QTextCursor, groups: list[list[tuple[str, str]]]) -> None`

#### `register(ctx) -> None`

Einstiegspunkt des OpenThesaurus-Plugins.


---

## `plugins/url_to_bib.py`

### Klassen

#### `class _MetaHTMLParser`

Extrahiert Meta-Tags, JSON-LD, <title>, erstes <h1> und Textstücke aus HTML-Dokumenten.

- **`__init__(self) -> None`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None`**
- **`handle_endtag(self, tag: str) -> None`**
- **`handle_data(self, data: str) -> None`**
- **`page_title(self) -> str`**
- **`first_h1(self) -> str`**

#### `class _FetchWorker`

- **`__init__(self, raw_input: str) -> None`**
- **`run(self) -> None`**

#### `class UrlToBibDialog`

Dialog zum Abrufen von Buch-/Web-Metadaten per URL oder ISBN und Speichern in literatur.bib.

- **`__init__(self, bib_path, existing_entries: list[dict[str, str]], parent) -> None`**
- **`_build_ui(self) -> None`**
- **`_prefill_clipboard(self) -> None`**
- **`_start_fetch(self) -> None`**
- **`_on_fetch_ok(self, data: dict[str, str]) -> None`**
- **`_on_fetch_failed(self, err_msg: str) -> None`**
- **`_on_year_or_author_changed(self) -> None`**
- **`_build_bibtex(self) -> str`**
- **`_refresh_preview(self) -> None`**
- **`_copy_bibtex(self) -> None`**
- **`_save_entry(self) -> None`**

### Funktionen

#### `_normalize_key_part(raw: str) -> str`

#### `_author_surname(author_field: str) -> str`

#### `_year_part(year_field: str) -> str`

#### `make_citation_key(author: str, year: str, title: str, existing_keys: set[str]) -> str`

#### `_clean_isbn(raw: str) -> str`

#### `_extract_google_books_id(url: str) -> str`

#### `_extract_amazon_asin(url: str) -> str`

#### `_extract_title_tag_regex(html_text: str) -> str`

Fallback-Extraktion für <title>…</title> (bevorzugt aus <head>).


#### `_http_get_text(url: str, timeout: float) -> str`

#### `_resolve_redirect_url(url: str, timeout: float) -> str`

Löst Kurz-URLs (z. B. amzn.eu/d/...) auf ihre Ziel-URL auf.


#### `_merge_book_data(primary: dict[str, str], secondary: dict[str, str]) -> dict[str, str]`

#### `_fetch_dnb_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None`

Fragt die offene SRU-Schnittstelle der Deutschen Nationalbibliothek (oai_dc) ab.


#### `_fetch_openlibrary_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None`

#### `_parse_google_books_volume(vol: dict[str, Any], fallback_url: str) -> dict[str, str]`

#### `_fetch_google_books_api_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None`

#### `_fetch_book_by_isbn(isbn: str, source_url: str) -> dict[str, str]`

Kombiniert DNB (deutsch, ohne Rate-Limit), OpenLibrary und Google Books.


#### `_fetch_google_books_by_id(volume_id: str, original_url: str) -> dict[str, str]`

#### `_extract_json_ld_fields(raw_blocks: list[str]) -> dict[str, str]`

#### `_fetch_generic_or_zeno(url: str, prefetched_html: str | None) -> dict[str, str]`

#### `resolve_reference(raw_input: str) -> dict[str, str]`

Ermittelt Metadaten aus einer URL oder ISBN und gibt ein normalisiertes Dict zurück.


#### `_open_url_to_bib(ctx) -> None`

#### `register(ctx) -> None`

---

## `ui/__init__.py`

---

## `ui/bib_dialog.py`

### Klassen

#### `class BibDialog`

Durchsucht projektbezogene literatur.bib, legt Einträge an und fügt [@key] ein.

- **`__init__(self, bib_path: Path | None, parent)`**
- **`_build_ui(self)`**
- **`_add_optional_field(self, field_key: str, label_text: str, placeholder: str)`**
- **`_on_type_changed(self)`**
- **`_apply_styles(self)`**
- **`_reload_entries(self, select_key: str)`**
- **`_apply_filter(self, _text: str, select_key: str)`**
- **`_selected_key(self) -> str`**
- **`_insert_selected(self)`**
- **`_add_entry(self)`**

### Funktionen

#### `_clean_bib_value(raw: str) -> str`

Glättet Whitespace und entfernt JabRef-Schutzklammern für die Anzeige.


#### `_parse_bib_fields(body: str) -> dict[str, str]`

Parst BibTeX-Felder robust (verschachtelte {...}, "...", mehrzeilig, nackte Zahlen).


#### `parse_bib_entries(bib_path: Path) -> list[dict[str, str]]`

Liest .bib-Einträge (auch JabRef-Dateien) ohne externe Parser-Abhängigkeit aus.


---

## `ui/command_palette.py`

### Klassen

#### `class PaletteCommand`

#### `class CommandPalette`

Mauslose Befehlspalette (Strg+P) zum schnellen Auslösen aller App-Aktionen.

- **`__init__(self, commands: list[PaletteCommand], parent)`**
- **`_build_ui(self)`**
- **`_apply_styles(self)`**
- **`set_commands(self, commands: list[PaletteCommand])`**
- **`_populate(self, query: str)`**
- **`_activate_item(self, item: QListWidgetItem)`**
- **`keyPressEvent(self, event: QKeyEvent)`**
- **`popup_centered_on(self, parent_widget)`**

---

## `ui/editor.py`

### Klassen

#### `class TypebarStrike`

#### `class FixedTypewriterOverlay`

Fest in der App verankertes Mechanik-Overlay (V4: Caching, Stile & Plugin-Renderer).

- **`__init__(self, editor: TypewriterEditor)`**
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable)`**
- **`clear_plugin_typebar_renderers(self)`**
- **`reload_theme_assets(self, theme: Theme)`**
  > Lädt Chassis- und Typenhebel-Grafiken einmalig beim Theme-Wechsel.
- **`_load_chassis_image(self, theme: Theme) -> QPixmap | None`**
  > Lädt das Theme-Chassis (oder Standard-typenwerk.png/.jpg) Nuitka-sicher.
- **`_load_typebar_image(self, theme: Theme) -> QPixmap | None`**
  > Lädt eine freigestellte Typenhebel-Grafik (PNG oder SVG) einmalig in ein QPixmap.
- **`sync_geometry(self)`**
- **`trigger_strike(self, char: str)`**
- **`trigger_carriage_return(self)`**
- **`_tick(self)`**
- **`paintEvent(self, event)`**
- **`_draw_fixed_ruler(self, painter: QPainter, now: float)`**
- **`_draw_typebasket_or_image(self, painter: QPainter)`**
- **`_draw_strikes(self, painter: QPainter, now: float)`**
- **`_draw_vector_strike(self, painter: QPainter, strike: TypebarStrike, extend: float, impact: float, alpha: float, brass: bool)`**
- **`_draw_laser_strike(self, painter: QPainter, strike: TypebarStrike, extend: float, impact: float, alpha: float)`**
  > Sci-Fi-Laserstrahl: hauchdünner Kern + roter Glüh-Halo + Einschlagfunken.
- **`_draw_image_strike(self, painter: QPainter, strike: TypebarStrike, extend: float, impact: float, alpha: float)`**
  > Dreht und skaliert eine senkrechte Typenhebel-Grafik (Kopf oben, Stange unten).

#### `class TypewriterEditor`

Ablenkungsarmer Djot-Editor mit 80-Zeichen-Papier, Zoom, Ghostwriter, Mechanik & Normseiten.

- **`__init__(self, parent)`**
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable)`**
- **`clear_plugin_typebar_renderers(self)`**
- **`_load_texture_brush(ref: str, subdirs: tuple[str, ...]) -> QBrush | None`**
- **`apply_theme(self, theme: Theme)`**
- **`_apply_font(self)`**
- **`set_font_size(self, pt: int)`**
- **`zoom_in(self)`**
- **`zoom_out(self)`**
- **`reset_zoom(self)`**
- **`set_mono_font(self, enabled: bool)`**
- **`set_ruler_visible(self, enabled: bool)`**
- **`set_typebars_visible(self, enabled: bool)`**
- **`set_sound_enabled(self, enabled: bool)`**
- **`set_typography_profile(self, profile: TypographyProfile)`**
- **`set_page_profile(self, profile: PageProfile)`**
- **`set_page_breaks_visible(self, enabled: bool)`**
- **`get_pagination_stats(self) -> PaginationStats`**
- **`_recompute_page_breaks(self)`**
- **`set_project_context(self, dict_path: Path, doc_paths: list[Path])`**
- **`set_spellcheck_enabled(self, enabled: bool)`**
- **`set_spellcheck_language(self, lang: str)`**
- **`set_ghostwriter_enabled(self, enabled: bool)`**
- **`_update_ghostwriter(self)`**
- **`set_html_to_djot_converter(self, fn)`**
  > Registriert eine Funktion (html_str -> djot_str) für bereinigtes Einfügen.
- **`paste_plain_text(self)`**
  > Fügt die Zwischenablage als reinen, unformatierten Text ein.
- **`paste_cleaned_djot(self)`**
  > Wandelt HTML aus der Zwischenablage via Pandoc sauber nach Djot um (Fallback: Reintext).
- **`paste_special_dialog(self)`**
  > Fragt bei HTML in der Zwischenablage kurz nach: 'Bereinigt als Djot' vs. 'Reiner Text'.
- **`toPlainText(self) -> str`**
  > Erhält feste Leerzeichen (\u00A0), die Qt's Standard-toPlainText() sonst in ' ' wandelt.
- **`setPlainText(self, text: str)`**
- **`_apply_line_spacing(self)`**
- **`paper_width(self) -> float`**
  > Berechnet die Papierbreite dynamisch für exakt 80 Zeichen bei aktueller Schriftgröße.
- **`paper_horizontal_bounds(self) -> tuple[float, float]`**
- **`_update_document_margins(self)`**
- **`eventFilter(self, watched: QObject, event: QEvent) -> bool`**
- **`resizeEvent(self, event)`**
- **`paintEvent(self, event)`**
- **`_draw_page_breaks(self, painter: QPainter, paper_left: float, paper_w: float, vh: float)`**
  > Zeichnet optische Normseiten-/Brief-Trenner direkt auf das Papierblatt.
- **`_align_cursor_to_platen(self)`**
- **`keyPressEvent(self, event)`**
- **`wheelEvent(self, event)`**
- **`contextMenuEvent(self, event)`**
- **`add_context_menu_hook(self, hook_fn)`**
- **`set_plugin_highlights(self, plugin_id: str, ranges: list[tuple[int, int]], color: str)`**
- **`clear_plugin_highlights(self, plugin_id: str)`**
- **`_apply_plugin_highlights(self)`**
- **`_replace_word_cursor(self, cursor: QTextCursor, replacement: str)`**
- **`_add_to_dictionary(self, word: str)`**
- **`lookup_web(self, provider: str, term: str | None) -> bool`**
  > Öffnet Duden, Wiktionary, Wikipedia oder Google zuverlässig im Browser.
- **`_current_or_selected_word(self) -> str`**
- **`set_typewriter_mode(self, enabled: bool)`**
- **`set_focus_mode(self, enabled: bool)`**
- **`_on_cursor_moved(self)`**
- **`_on_text_changed(self)`**
- **`_on_scrolled(self)`**
- **`_update_focus_dimming(self)`**
- **`wrap_selection(self, prefix: str, suffix: str | None)`**
- **`set_heading_level(self, level: int)`**
  > Setzt die aktuelle Zeile auf H1–H6 (erneutes Drücken entfernt die Überschrift wieder).
- **`insert_div_block(self, class_name: str)`**
  > Umschließt die Auswahl (oder fügt einen neuen) Djot-Div-Container ::: ein.
- **`insert_code_block(self, language: str)`**
  > Umschließt die Auswahl mit einem Djot-Codeblock ```.
- **`toggle_blockquote(self)`**
  > Setzt oder entfernt '>' am Zeilenanfang der markierten Zeilen.
- **`insert_scene_break(self)`**
  > Fügt eine saubere Djot-Trennlinie (Szenenwechsel) ein.
- **`insert_definition_item(self)`**
  > Fügt eine Djot-Definitionsliste (: Begriff) ein.
- **`insert_footnote(self)`**

---

## `ui/export_dialog.py`

### Klassen

#### `class ExportDialog`

Aufgeräumter 3-Tab-Export-Dialog (Schnellstart, Inhalt & Layout, Typografie & Quellen).

- **`__init__(self, settings: AppSettings, current_text: str, current_doc: DjotDocument | None, project: BookProject | None, project_lang: str, parent, plugin_manager)`**
- **`_build_ui(self)`**
- **`_build_quick_tab(self) -> QWidget`**
- **`_build_layout_tab(self) -> QWidget`**
- **`_build_book_page(self) -> QWidget`**
- **`_build_letter_page(self) -> QWidget`**
- **`_build_pandoc_page(self) -> QWidget`**
- **`_build_typo_tab(self) -> QWidget`**
- **`_build_table_style_group(self) -> QGroupBox`**
- **`_apply_table_preset(self, preset_key: str)`**
- **`_pick_table_header_color(self)`**
- **`_update_header_color_btn(self)`**
- **`_load_export_profiles(self, select_name: str)`**
- **`_collect_export_profile(self) -> dict`**
- **`_on_export_profile_selected(self)`**
- **`_save_export_profile(self)`**
- **`_delete_export_profile(self)`**
- **`_create_dynamic_params_group(self, scope: str) -> QGroupBox`**
- **`_clear_layout(self, layout) -> None`**
- **`_collect_template_metadata(self) -> dict[str, str]`**
- **`_create_param_widget(self, param: TypstParam, initial_val: str) -> QWidget`**
- **`_rebuild_dynamic_params(self, scope: str) -> None`**
- **`_read_param_widget_value(param: TypstParam, widget: QWidget) -> str`**
- **`_collect_dynamic_typst_inputs(self, scope: str) -> dict[str, str]`**
- **`_apply_dynamic_typst_inputs(self, scope: str, values: dict) -> None`**
- **`_on_book_template_changed(self)`**
  > Belegt beim Auswählen einer Jahrbuch-Vorlage automatisch das Jahrbuch-Format (170 × 240 mm) vor.
- **`_on_letter_template_changed(self)`**
- **`_populate_typst_templates(self, combo: QComboBox, default_name: str, prefix: str)`**
- **`_populate_csl_styles(self)`**
- **`_read_json_profiles(path: Path) -> dict[str, dict]`**
- **`_write_json_profiles(path: Path, profiles: dict[str, dict])`**
- **`_load_sender_profiles(self, select_name: str)`**
- **`_on_quick_sender_changed(self)`**
- **`_on_sender_profile_selected(self)`**
- **`_save_sender_profile(self)`**
- **`_delete_sender_profile(self)`**
- **`_update_footer_columns_ui(self)`**
- **`_load_footer_profiles(self, select_name: str)`**
- **`_on_footer_profile_selected(self)`**
- **`_save_footer_profile(self)`**
- **`_delete_footer_profile(self)`**
- **`_prefill_defaults(self)`**
- **`_save_letter_metadata_to_doc(self)`**
- **`_current_format_spec(self) -> tuple[str, str, str, tuple[str, ...]]`**
- **`_default_output_path(self, fmt_key: str, ext: str) -> Path`**
- **`_refresh_summary(self)`**
- **`_on_format_changed(self)`**
- **`_browse_output(self)`**
- **`_default_media_dir(self) -> str`**
- **`_browse_logo(self)`**
- **`_browse_cover(self)`**
- **`_browse_css(self)`**
- **`_run_export(self)`**

### Funktionen

#### `_is_helper_typst_file(filename: str) -> bool`

---

## `ui/glyph_picker.py`

### Klassen

#### `class GlyphEntry`

#### `class _GlyphButton`

- **`__init__(self, entry: GlyphEntry, parent)`**
- **`enterEvent(self, event)`**

#### `class GlyphPickerPopup`

Schnelles Glyphen- und Sonderzeichen-Popup (Strg+G) mit Suche & Favoriten.

- **`__init__(self, recent_glyphs: list[str] | None, parent)`**
- **`_build_ui(self)`**
- **`_apply_styles(self)`**
- **`_select_category(self, category: str)`**
- **`_entries_for_current_view(self) -> list[GlyphEntry]`**
- **`_refresh_grid(self)`**
- **`_show_entry_info(self, entry: GlyphEntry)`**
- **`_emit_glyph(self, char: str)`**
- **`keyPressEvent(self, event: QKeyEvent)`**
- **`popup_centered_on(self, parent_widget)`**

---

## `ui/help_dialogs.py`

### Klassen

#### `class SyntaxHelpDialog`

Kompakte Djot-Syntax- und Shortcut-Referenz (F1).

- **`__init__(self, parent)`**

#### `class AboutDialog`

„Über die App“-Dialog mit Entwickler-Nennung.

- **`__init__(self, parent)`**

---

## `ui/highlighter.py`

### Klassen

#### `class DjotHighlighter`

Theme-fähiges Djot-Highlighting mit optischer Beruhigung (Block F1):
- Minimiert Djot-Marker (#, *, _, ^, ~, {=}, {+}, {-}, {%}, Spans), Div-Rahmen (:::)
  und rohe Export-Einsprengsel (```=typst ... ```) in inaktiven Zeilen.
- Expandiert die aktive Cursor-Zeile (und den aktiven Roh-Block) automatisch auf volle Größe.
- Stellt Inline-Fußnoten ([^1]) und Zitate ([@key]) in inaktiven Zeilen dezent hochgestellt dar.
- Zeigt Feinsatz-Klassen (.sperren, .versalien, .kapitaelchen, .eng) direkt visuell an.

- **`__init__(self, document, theme: Theme | None, base_font_size: int, spellchecker)`**
- **`_attach_to_editor(self, document)`**
  > Verbindet sich automatisch mit cursorPositionChanged des QTextEdit (falls vorhanden).
- **`set_quiet_mode(self, enabled: bool)`**
  > Aktiviert oder deaktiviert die optische Beruhigung inaktiver Zeilen.
- **`toggle_quiet_mode(self) -> bool`**
- **`set_active_block(self, block_number: int)`**
  > Erlaubt explizites Nachführen der aktiven Zeile (falls kein Editor-Parent existiert).
- **`_on_editor_cursor_moved(self)`**
- **`_find_raw_block_range(self, block_num: int) -> tuple[int, int] | None`**
  > Ermittelt Anfangs- und Endzeile eines ```=typst ... ```-Blocks, falls block_num darin liegt.
- **`_update_active_block(self, new_block_num: int)`**
- **`_is_current_block_active(self) -> bool`**
- **`set_theme(self, theme: Theme)`**
- **`apply_theme(self, theme: Theme)`**
- **`refresh_font_scale(self)`**
- **`set_base_font_size(self, size: int)`**
- **`set_spellchecker(self, spellchecker)`**
- **`set_spellcheck_enabled(self, enabled: bool)`**
- **`set_default_language(self, lang: str)`**
- **`set_show_special_spaces(self, enabled: bool)`**
- **`_fmt(self, color: str | QColor | None, bg: str | QColor | None, bold: bool, italic: bool, strikeout: bool, scale: float, min_pt: float, valign: QTextCharFormat.VerticalAlignment | None) -> QTextCharFormat`**
- **`_build_rules(self)`**
- **`_span_format_for_attrs(self, attr_text: str) -> QTextCharFormat`**
- **`highlightBlock(self, text: str)`**
- **`_highlight_spelling(self, text: str)`**

### Funktionen

#### `_blend_color(fg_hex: str, bg_hex: str, toward_bg: float) -> QColor`

Mischt eine Vordergrundfarbe sanft in Richtung Papierfarbe (funktioniert in hellen & dunklen Themes).


---

## `ui/import_dialog.py`

### Klassen

#### `class ImportDialog`

Importiert .docx, .odt, .html oder .md via Pandoc sauber als Djot.

- **`__init__(self, settings: AppSettings, project: BookProject | None, parent, plugin_manager)`**
- **`_build_ui(self)`**
- **`_browse_source(self)`**
- **`_on_accept(self)`**
- **`_apply_styles(self)`**

---

## `ui/lexicon_panel.py`

### Klassen

#### `class CategoryManagerDialog`

Verwaltet die projektbezogenen Kategorien und deren Reihenfolge fürs Glossar.

- **`__init__(self, categories: list[str], parent)`**
- **`_build_ui(self, categories: list[str])`**
- **`_apply_preset(self)`**
- **`_add_category(self)`**
- **`_remove_current(self)`**
- **`_move_current(self, delta: int)`**
- **`categories(self) -> list[str]`**

#### `class LexiconPanel`

Linker Tab 'Lexikon': Projektlexikon für Figuren, Orte, eigene Kategorien & Djot-Glossar.

- **`__init__(self, parent)`**
- **`_build_ui(self)`**
- **`_refresh_category_combos(self, keep_edit_text: str | None)`**
- **`_open_category_manager(self)`**
- **`load_project_lexicon(self, project_root: Path | None)`**
- **`focus_search(self)`**
- **`_set_project_loaded(self, loaded: bool)`**
- **`_render_list(self)`**
- **`_on_selection_changed(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None)`**
- **`_on_item_double_clicked(self, item: QListWidgetItem)`**
- **`_start_new_entry(self)`**
- **`_clear_form(self)`**
- **`_save_current_entry(self)`**
- **`_delete_current_entry(self)`**
- **`_insert_selected_term(self)`**
- **`_emit_glossary(self, as_chapter: bool)`**
- **`apply_theme(self, theme: Theme)`**

---

## `ui/main_window.py`

### Klassen

#### `class MainWindow`

- **`__init__(self, on_status, settings: AppSettings | None, themes: dict[str, Theme] | None)`**
- **`_setup_menubar(self)`**
- **`_rebuild_recent_menus(self)`**
  > Aktualisiert die Untermenüs 'Zuletzt geöffnete Dateien' & 'Zuletzt geöffnete Projekte'.
- **`_open_recent_file(self, path: Path)`**
- **`_open_recent_project(self, folder: Path)`**
- **`_clear_recent_files(self)`**
- **`_clear_recent_projects(self)`**
- **`_setup_statusbar(self)`**
- **`_populate_theme_combo(self)`**
- **`register_view_mode(self, mode_id: str, label: str, widget, on_activate)`**
- **`switch_view_mode(self, mode_id: str)`**
- **`toggle_view_mode(self, mode_id: str)`**
- **`remove_view_mode(self, mode_id: str)`**
- **`_wire_signals(self)`**
- **`_setup_shortcuts(self)`**
- **`_confirm_discard_or_save(self) -> bool`**
  > Fragt bei ungesicherten Änderungen nach. Liefert False bei Abbruch.
- **`new_file(self)`**
  > Erstellt eine neue, leere Einzeldatei im Editor.
- **`_default_dialog_dir(self, *, prefer_project_parent: bool) -> Path`**
  > Ermittelt den sinnvollsten Startordner für Dateidialoge (Fallback: Dokumente-Ordner).
- **`create_new_project(self)`**
- **`open_project(self, folder_path: Path | str | bool | None)`**
- **`open_project_file(self)`**
  > Öffnet ein Buchprojekt direkt über seine .djpr-Projektdatei.
- **`create_project_manifest(self)`**
  > Erzeugt oder aktualisiert die .djpr-Projektdatei für das aktuell geöffnete Projekt.
- **`export_project_as_zip(self)`**
  > Exportiert das aktuelle Buchprojekt (ohne .snapshots/ und Caches) als portables .zip-Archiv.
- **`import_project_from_zip(self)`**
  > Assistent zum sicheren Entpacken und Öffnen eines exportierten Projekt-ZIPs.
- **`close_project(self)`**
  > Schließt das aktuelle Buchprojekt und wechselt zurück in den Einzeldatei-Modus.
- **`_load_project_into_ui(self)`**
- **`open_single_file(self)`**
- **`load_document(self, path: Path)`**
- **`save_current(self, create_snapshot: bool)`**
- **`save_as(self)`**
  > Speichert das aktuelle Dokument unter einem neuen Dateinamen.
- **`save_milestone(self)`**
- **`_autosave(self)`**
- **`_on_text_changed(self)`**
- **`_emit_text_changed_debounced(self)`**
- **`_on_metadata_changed(self, title: str, status: str, tags: list)`**
- **`_on_letter_metadata_changed(self, data: dict)`**
- **`_on_typography_changed(self, key: str)`**
- **`_on_autosave_interval_changed(self, seconds: int)`**
- **`_on_snapshot_limit_changed(self, limit: int)`**
- **`_on_project_theme_changed(self, theme_key: str)`**
- **`_on_project_export_defaults_changed(self, export_defaults: dict)`**
- **`_apply_page_profile(self, vals: dict)`**
- **`_update_word_count(self)`**
- **`_update_window_title(self)`**
- **`_on_lexicon_changed(self, terms: list[str])`**
- **`_insert_block_at_cursor(self, djot_block: str)`**
- **`_save_glossary_as_chapter(self, djot_text: str)`**
- **`open_lexicon_tab(self)`**
- **`open_timeline_dialog(self)`**
- **`_jump_to_project_chapter(self, filename: str)`**
- **`_jump_to_range(self, start: int, end: int)`**
- **`_resolve_editorial_range(self, start: int, end: int, replacement: str)`**
- **`_convert_clipboard_html_to_djot(self, html_snippet: str) -> str`**
- **`open_import_dialog(self)`**
- **`open_bib_dialog(self)`**
- **`open_export_dialog(self)`**
- **`open_app_settings(self)`**
- **`open_plugin_manager(self)`**
- **`open_search_dialog(self, project_mode: bool)`**
- **`_jump_to_match(self, path: Path, start: int, length: int)`**
- **`_reload_after_project_replace(self)`**
- **`open_glyph_picker(self)`**
- **`_insert_glyph(self, glyph: str)`**
- **`open_table_dialog(self)`**
- **`apply_language_tag(self)`**
- **`open_syntax_help(self)`**
- **`open_about_dialog(self)`**
- **`get_core_commands(self) -> list[PaletteCommand]`**
- **`open_command_palette(self)`**
- **`toggle_ruler(self)`**
- **`toggle_typebars(self)`**
- **`toggle_focus_mode(self)`**
- **`toggle_typewriter_mode(self)`**
- **`_set_left_panel_visible(self, visible: bool)`**
- **`toggle_left_panel(self)`**
- **`toggle_right_panel(self)`**
- **`open_notes_tab(self)`**
- **`toggle_menubar(self)`**
- **`_set_menubar_visible(self, visible: bool, persist: bool)`**
- **`_is_path_in_project(self, path: Path | None) -> bool`**
  > Prüft, ob eine geöffnete Datei innerhalb des aktuellen Projektordners liegt.
- **`_is_project_theme_active(self) -> bool`**
  > True, wenn ein Projekt mit gültigem Projekt-Theme für die aktuelle Ansicht aktiv ist.
- **`_effective_theme_key(self) -> str`**
  > Bestimmt das effektive Theme: Projekt-Theme (falls aktiv) > globales Theme.
- **`_apply_effective_theme(self)`**
  > Wendet das effektive Theme an, ohne das globale Standard-Theme zu überschreiben.
- **`refresh_themes(self, reload_disk: bool)`**
  > Lädt Kern-, Benutzer- und Plugin-Themes neu und aktualisiert die Auswahl.
- **`_on_theme_combo_changed(self)`**
- **`apply_theme(self, theme: Theme)`**
- **`closeEvent(self, event)`**

---

## `ui/notes_panel.py`

### Klassen

#### `class _EditorialItem`

#### `class NotesPanel`

Lektorats-Tab: Farbige Lektorats-Buttons + Liste aller Marker inkl. Annehmen/Verwerfen.

- **`__init__(self, parent)`**
- **`_build_ui(self)`**
- **`apply_theme(self, theme: Theme)`**
- **`update_from_text(self, text: str)`**
- **`_render_list(self)`**
- **`_selected_editorial(self) -> _EditorialItem | None`**
- **`_on_clicked(self, item: QListWidgetItem)`**
- **`_on_accept(self)`**
- **`_on_reject(self)`**

---

## `ui/plugin_dialog.py`

### Klassen

#### `class PluginManagerDialog`

Aktiviert, deaktiviert und pinnt installierte Plugins nach Kategorien.

- **`__init__(self, plugins: list[PluginInfo], parent, pinned_ids: list[str] | None)`**
- **`_build_ui(self)`**
- **`_on_item_changed(self, item: QTableWidgetItem)`**
- **`_open_plugin_folder(self)`**
- **`disabled_plugin_ids(self) -> list[str]`**
- **`pinned_plugin_ids(self) -> list[str]`**

---

## `ui/project_settings_panel.py`

### Klassen

#### `class ProjectSettingsPanel`

Linker Tab für alle projektbezogenen Einstellungen (Sprache, Typografie, Theme, Export-Defaults, CSL, Normseite).

- **`__init__(self, parent)`**
- **`_build_ui(self)`**
- **`_populate_theme_combo(self)`**
- **`set_available_themes(self, themes: dict[str, Theme])`**
  > Aktualisiert die wählbaren Projekt-Themes (inkl. Benutzer- und Plugin-Themes).
- **`_populate_template_combo(self)`**
- **`_populate_csl_combo(self, project_root: Path | None)`**
- **`_toggle_custom_page_fields(self, custom: bool)`**
- **`_toggle_custom_export_fields(self, *_args)`**
- **`set_available_languages(self, tags: list[str])`**
- **`load_from_project(self, project_root: Path | None, global_defaults: dict[str, Any])`**
  > Lädt Einstellungen aus projekt.yaml (oder greift auf globale Defaults zurück).
- **`current_export_defaults(self) -> dict[str, Any]`**
  > Liefert die projektspezifischen Export-Überschreibungen (leer, wenn global geerbt wird).
- **`current_values(self) -> dict[str, Any]`**
- **`_on_changed(self, *_args)`**
- **`_save_to_project_yaml(self, vals: dict[str, Any])`**
- **`apply_theme(self, theme: Theme)`**

---

## `ui/project_tree.py`

### Klassen

#### `class _ReorderTreeWidget`

QTreeWidget mit sauberem Drag-and-Drop innerhalb von Manuskript / Notizen.

- **`__init__(self, parent)`**
- **`dropEvent(self, event: QDropEvent)`**

#### `class ProjectTreePanel`

Versteckbare Projekt-Seitenleiste mit Kapitelbaum, Tag-Filter und YAML-Metadaten (inkl. Brief).

- **`__init__(self, parent)`**
- **`_build_ui(self)`**
- **`_on_toggle_letter_meta(self, checked: bool)`**
- **`apply_theme(self, theme: Theme)`**
- **`_set_controls_enabled(self, enabled: bool)`**
- **`set_project(self, project: BookProject | None)`**
- **`refresh_tag_filter(self)`**
- **`refresh_tree(self)`**
- **`_make_file_item(self, doc: DjotDocument, section: str) -> QTreeWidgetItem`**
- **`show_document_metadata(self, doc: DjotDocument | None)`**
  > Zeigt die YAML-Metadaten (inkl. Brief-Feldern) der aktuell geöffneten Datei an.
- **`_emit_metadata(self)`**
- **`_emit_letter_metadata(self)`**
- **`_on_item_clicked(self, item: QTreeWidgetItem, _column: int)`**
- **`_on_order_changed(self)`**
- **`_add_file(self, is_note: bool)`**

---

## `ui/search_dialog.py`

### Klassen

#### `class _FavoriteSaveDialog`

Kleiner Dialog zum Speichern/Bearbeiten eines benannten Regex-Favoriten.

- **`__init__(self, *, find: str, replace: str, regex: bool, case_sensitive: bool, name: str, description: str, parent)`**
- **`_validate_and_accept(self)`**
- **`result_values(self) -> tuple[str, str]`**

#### `class SearchReplaceDialog`

Nicht-blockierender Dialog für lokales und projektweites Suchen & Ersetzen (inkl. Regex, Verlauf & Favoriten).

- **`__init__(self, editor, get_project_fn, save_current_fn, parent, regex_store: RegexPatternStore | None)`**
- **`_build_ui(self)`**
- **`_build_pattern_bar(self) -> QWidget`**
- **`_build_local_tab(self) -> QWidget`**
- **`_build_project_tab(self) -> QWidget`**
- **`_apply_styles(self)`**
- **`open_tab(self, project_mode: bool, prefill: str)`**
- **`_active_fields(self) -> tuple[QLineEdit, QLineEdit, QCheckBox, QCheckBox]`**
- **`_apply_pattern_to_active_tab(self, find: str, replace: str, *, regex: bool, case_sensitive: bool) -> None`**
- **`_refresh_favorites_combo(self, select_name: str) -> None`**
- **`_update_favorite_meta_ui(self) -> None`**
- **`_on_favorite_selected(self) -> None`**
- **`apply_favorite_by_name(self, name: str) -> bool`**
  > Wählt einen gespeicherten Favoriten per Namen aus und übernimmt ihn in den aktiven Tab.
- **`_save_current_favorite(self) -> None`**
- **`_delete_selected_favorite(self) -> None`**
- **`_refresh_history_combo(self) -> None`**
- **`_on_history_selected(self) -> None`**
- **`_clear_history(self) -> None`**
- **`_record_history(self, find: str, replace: str, *, regex: bool, case_sensitive: bool) -> None`**
- **`_compile_pattern(query: str, case_sensitive: bool, use_regex: bool, status_label: QLabel) -> re.Pattern | None`**
- **`_build_replacer(replacement: str, use_regex: bool)`**
- **`find_next_local(self) -> bool`**
- **`replace_one_local(self)`**
- **`replace_all_local(self)`**
- **`search_project(self)`**
- **`_on_result_clicked(self, item: QListWidgetItem)`**
- **`replace_all_project(self)`**

### Funktionen

#### `_translate_regex_replacement(replacement: str) -> str`

Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \1.


---

## `ui/settings_dialog.py`

### Klassen

#### `class SettingsDialog`

Globale Programmeinstellungen (Sprache, Tool-Pfade, Wörterbücher, Normseite).

- **`__init__(self, settings: AppSettings, parent)`**
- **`_build_general_tab(self) -> QWidget`**
- **`_build_tools_tab(self) -> QWidget`**
- **`_browse_tool(self, key: str) -> None`**
- **`_auto_detect_tools(self) -> None`**
- **`_update_tool_status(self, key: str) -> None`**
- **`_build_dicts_tab(self) -> QWidget`**
- **`_add_dict_row(self, tag: str, dict_name: str) -> None`**
- **`_remove_selected_dict_row(self) -> None`**
- **`_build_page_tab(self) -> QWidget`**
- **`_build_export_tab(self) -> QWidget`**
- **`_on_exp_toc_toggled(self, checked: bool) -> None`**
- **`_browse_export_output_dir(self) -> None`**
- **`_on_save(self) -> None`**

---

## `ui/splash.py`

### Klassen

#### `class TypewriterSplash`

Start-Poster (Splash Screen) mit Titel 'Die Schreibmaschine', Version, Credits & Status.

- **`__init__(self, theme: Theme | None, version: str)`**
- **`_find_splash_image(self) -> Path | None`**
- **`_load_or_build_pixmap(self) -> QPixmap`**
- **`_build_fallback_poster(self) -> QPixmap`**
  > Zeichnet ein typografisches Poster im Stil des aktiven Themes.
- **`set_status(self, message: str, progress: float | None)`**
  > Aktualisiert Statusmeldung & optionalen Fortschritt (0.0 bis 1.0) sofort sichtbar.
- **`drawContents(self, painter: QPainter)`**
  > Blendet bei eigenem Bild oben Titel + Version ein und unten Status, Credits + Fortschritt.
- **`finish_gracefully(self, window, min_ms: int)`**
  > Zeigt das Fenster an und schließt das Poster nach einer kurzen Mindestzeit.

---

## `ui/table_dialog.py`

### Klassen

#### `class DjotTableData`

Repräsentiert eine Djot-Tabelle samt Ausrichtung, Kopf-/Fußzeile und Beschriftung.

#### `class TableGridWidget`

QTableWidget, das bei Tab in der letzten Zelle automatisch eine Zeile anhängt.

- **`keyPressEvent(self, event: QKeyEvent)`**

#### `class TableEditorDialog`

Kompakter Djot-Tabelleneditor (neu anlegen & bestehende Tabellen bearbeiten).

- **`__init__(self, initial_data: DjotTableData | None, parent)`**
- **`_build_ui(self)`**
- **`_load_data_into_ui(self)`**
- **`_on_dimensions_changed(self)`**
- **`_append_row(self)`**
- **`_remove_current_row(self)`**
- **`_append_col(self)`**
- **`_remove_current_col(self)`**
- **`_paste_from_clipboard(self)`**
- **`_on_current_cell_changed(self, _row: int, col: int, _prev_r: int, _prev_c: int)`**
- **`_sync_alignment_buttons(self, col: int)`**
- **`_set_current_col_alignment(self, mode: str)`**
- **`_on_options_changed(self)`**
- **`_refresh_headers_and_styles(self)`**
- **`collect_data(self) -> DjotTableData`**
- **`get_djot(self) -> str`**
- **`_update_preview(self)`**
- **`_apply_styles(self)`**

### Funktionen

#### `_split_djot_row(line: str) -> list[str]`

Zerlegt eine Djot-Tabellenzeile sauber an unescapten '|'-Zeichen.


#### `_escape_cell(text: str) -> str`

Maskiert '|' und entfernt Zeilenumbrüche innerhalb einer Zelle.


#### `_is_separator_row(cells: list[str]) -> bool`

#### `_parse_alignment(sep_cell: str) -> str`

#### `_is_bold_cell(text: str) -> bool`

#### `parse_djot_table(block_text: str) -> DjotTableData | None`

Parst einen Djot-Tabellenblock (inkl. optionaler '^ Beschriftung').


#### `find_djot_table_at_cursor(full_text: str, cursor_pos: int) -> tuple[int, int, DjotTableData] | None`

Sucht eine Djot-Tabelle an der Cursor-Position und liefert (start, end, DjotTableData).


#### `render_djot_table(data: DjotTableData) -> str`

Erzeugt eine sauber spaltenbündige Djot-Tabelle.


---

## `ui/timeline_dialog.py`

### Klassen

#### `class TimelineDialog`

Arbeitsfenster für die Projekt-Zeitschiene (Liste + Spuren-Matrix + Kapitelsprung + BibTeX-Auswahl).

- **`__init__(self, project_root: Path, chapters: list[str] | None, lexicon_terms: list[str] | None, parent)`**
- **`_build_ui(self)`**
- **`_populate_bib_sources(self)`**
- **`_current_source_key(self) -> str`**
- **`_set_source_key(self, key: str)`**
- **`_refresh_tracks(self, keep_edit_track: str | None)`**
- **`_apply_track_preset(self)`**
- **`_filtered_events(self) -> list[TimelineEvent]`**
- **`_render_views(self)`**
- **`_load_event_into_form(self, ev: TimelineEvent)`**
- **`_start_new_event(self)`**
- **`_on_list_selection_changed(self)`**
- **`_on_list_double_clicked(self, row: int, _col: int)`**
- **`_on_matrix_clicked(self, row: int, col: int)`**
- **`_on_matrix_double_clicked(self, row: int, col: int)`**
- **`_add_lex_as_char(self)`**
- **`_set_lex_as_loc(self)`**
- **`_jump_to_selected_chapter(self)`**
- **`_save_event(self) -> bool`**
- **`_delete_event(self)`**
- **`_emit_djot_table(self)`**
- **`_apply_styles(self)`**

---

## `ui/tools_panel.py`

### Klassen

#### `class ToolsPanel`

Rechter Tab 'Schreiben': Reiner Werkzeugkasten für Djot-Formatierung, Blöcke, Sprache & Glyphen.

- **`__init__(self, parent)`**
- **`_section_label(self, text: str) -> QLabel`**
- **`_divider(self) -> QFrame`**
- **`_make_btn(self, text: str, tooltip: str) -> QPushButton`**
- **`_build_ui(self)`**
- **`set_language_tags(self, tags: list[str])`**
- **`apply_theme(self, theme: Theme)`**

---

## `ui/view_panel.py`

### Klassen

#### `class ViewPanel`

Rechter Tab 'Ansicht': Mechanik, Zoom, Theme, Schreibhilfen & App-Steuerung.

- **`__init__(self, parent)`**
- **`_section_label(self, text: str) -> QLabel`**
- **`_divider(self) -> QFrame`**
- **`_make_btn(self, text: str, checkable: bool, tooltip: str) -> QPushButton`**
- **`_build_ui(self)`**
- **`apply_theme(self, theme: Theme)`**
