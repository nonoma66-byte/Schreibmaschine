# Code-Referenz: Benutzeroberfläche (`ui/`)

> **Version:** `v5.6.0.0` | **Module:** 29 | [← Zurück zum Index](../CODE_REFERENZ.md)

PySide6-Fenster, Editor, Highlighter, Panels und Dialoge.

## Inhaltsverzeichnis

- [`ui/__init__.py`](#ui-init-py) (0 Z.)
- [`ui/bib_dialog.py`](#uibib-dialogpy) (442 Z.)
- [`ui/capsule_manager.py`](#uicapsule-managerpy) (837 Z.) — Block-Folding & Theme-konforme Kapseln (`CapsuleManager`) für `TypewriterEditor` (`QTextEdit`).
- [`ui/command_palette.py`](#uicommand-palettepy) (144 Z.)
- [`ui/editor.py`](#uieditorpy) (2782 Z.)
- [`ui/export_dialog.py`](#uiexport-dialogpy) (2045 Z.)
- [`ui/fach_import_dialog.py`](#uifach-import-dialogpy) (625 Z.) — Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang v0.2.0 & Cooklang (.cook).
- [`ui/glyph_picker.py`](#uiglyph-pickerpy) (393 Z.)
- [`ui/help_dialogs.py`](#uihelp-dialogspy) (391 Z.)
- [`ui/highlighter.py`](#uihighlighterpy) (1150 Z.)
- [`ui/hover_preview.py`](#uihover-previewpy) (698 Z.) — Hover-Vorschau, Element-Erkennung & asynchroner Typst-SVG-Cache (`ui/hover_preview.py`).
- [`ui/import_dialog.py`](#uiimport-dialogpy) (202 Z.)
- [`ui/lexicon_panel.py`](#uilexicon-panelpy) (615 Z.)
- [`ui/main_window.py`](#uimain-windowpy) (2199 Z.)
- [`ui/notes_panel.py`](#uinotes-panelpy) (299 Z.)
- [`ui/plugin_dialog.py`](#uiplugin-dialogpy) (185 Z.)
- [`ui/project_settings_panel.py`](#uiproject-settings-panelpy) (589 Z.)
- [`ui/project_tree.py`](#uiproject-treepy) (526 Z.)
- [`ui/resource_downloader_dialog.py`](#uiresource-downloader-dialogpy) (532 Z.) — Theme-konformer Ressourcen-Downloader-Dialog (Spec 012 / Issue #1).
- [`ui/ruler_widgets.py`](#uiruler-widgetspy) (1123 Z.)
- [`ui/search_dialog.py`](#uisearch-dialogpy) (783 Z.)
- [`ui/settings_dialog.py`](#uisettings-dialogpy) (567 Z.)
- [`ui/splash.py`](#uisplashpy) (248 Z.)
- [`ui/table_dialog.py`](#uitable-dialogpy) (1237 Z.) — PySide6-Tabelleneditor für SchreibmaschinePY.
- [`ui/taxo_card_editor.py`](#uitaxo-card-editorpy) (978 Z.) — Eigenständiger, profilgesteuerter TaxoLang-Zettel-Editor (`ui/taxo_card_editor.py`).
- [`ui/timeline_dialog.py`](#uitimeline-dialogpy) (571 Z.)
- [`ui/tools_panel.py`](#uitools-panelpy) (252 Z.)
- [`ui/typst_params_widget.py`](#uitypst-params-widgetpy) (259 Z.) — Wiederverwendbares Qt-Formular-Widget für Typst-`@param`-Vorlagenfelder (`ui/typst_params_widget.py`).
- [`ui/view_panel.py`](#uiview-panelpy) (248 Z.)

---

## `ui/__init__.py`

---

## `ui/bib_dialog.py`

### Klassen

#### `class BibDialog(QDialog)` *(Z. 151)*

Durchsucht projektbezogene literatur.bib, legt Einträge an und fügt [@key] ein.

- **`__init__(self, bib_path: Path | None, parent = None)`**

### Funktionen

- **`_clean_bib_value(raw: str) -> str`** *(Z. 43)*
  > Glättet Whitespace und entfernt JabRef-Schutzklammern für die Anzeige.
- **`_parse_bib_fields(body: str) -> dict[str, str]`** *(Z. 50)*
  > Parst BibTeX-Felder robust (verschachtelte {...}, "...", mehrzeilig, nackte Zahlen).
- **`parse_bib_entries(bib_path: Path) -> list[dict[str, str]]`** *(Z. 117)*
  > Liest .bib-Einträge (auch JabRef-Dateien) ohne externe Parser-Abhängigkeit aus.

---

## `ui/capsule_manager.py`

Block-Folding & Theme-konforme Kapseln (`CapsuleManager`) für `TypewriterEditor` (`QTextEdit`).

Klappt komplexe, mehrzeilige Djot-Blöcke (`raw_block` mit `=typst`, `::: bildreihe`)
sowie alleinstehende Bildzeilen (`![Alt](pfad){...}`) rein optisch auf eine ruhige,
Theme-konforme Kapsel-Zeile ein, ohne den zugrunde liegenden `.dj`-Plaintext jemals
zu verändern (Artikel 1 der Verfassung).

Funktionen:
- Block-Folding via `QTextBlock.setVisible(False)` + sauberer Layout-Invalidierung
- Auf-/Zuklappen einzelner Kapseln zum Rohtext-Bearbeiten (`Strg+Umschalt+K` oder Badge-Klick)
- Globales Ein-/Ausschalten der Kapseln (`set_enabled`)
- Pfeiltasten-Navigation überspringt eingeklappte Zeilen sauber
- Atomares Löschen per Backspace/Entf in einem einzigen Undo-Schritt (`Strg+Z`)

### Klassen

#### `class CapsuleItem` *(dataclass)* *(Z. 52)*

Repräsentiert eine einzelne Block- oder Bild-Kapsel im Editor.

- **Felder:** `key: str`, `kind: str`, `start_pos: int`, `end_pos: int`, `start_block: int`, `end_block: int`, `label: str`, `subtitle: str`, `span: Any`, `folded: bool`
- **`line_count(self) -> int`**
- **`is_multiline(self) -> bool`**

#### `class CapsuleManager(QObject)` *(Z. 75)*

Verwaltet eingeklappte Djot-Kapseln für einen `TypewriterEditor` (`QTextEdit`).

- **`__init__(self, editor, analyzer = None, parent: QObject | None = None)`**
- **`enabled(self) -> bool`**
- **`capsules(self) -> list[CapsuleItem]`**
- **`set_enabled(self, enabled: bool) -> None`**
- **`toggle_enabled(self) -> bool`**
- **`set_plugin_providers(self, providers: dict[str, dict[str, Any]]) -> None`**
  > Registriert Plugin-Kapsel-Provider für beliebige `::: <klasse>`-Divs (z. B. `einblendung`, `rezept`).
- **`set_analyzer(self, analyzer) -> None`**
- **`rebuild_from_analyzer(self) -> None`**
- **`rebuild(self, spans: list[Any]) -> None`**
  > Berechnet alle Kapseln aus den aktuellen Spans und setzt die Block-Sichtbarkeit.
- **`capsule_at_block(self, block_num: int) -> CapsuleItem | None`**
- **`capsule_ending_before(self, block_num: int) -> CapsuleItem | None`**
- **`capsule_at_point(self, viewport_pos: QPointF) -> CapsuleItem | None`**
- **`toggle_capsule(self, cap: CapsuleItem) -> bool`**
  > Schaltet eine einzelne Kapsel zwischen eingeklappt (True) und Quelltext (False) um.
- **`toggle_at_cursor(self) -> bool | None`**
  > Klappt die Kapsel an der aktuellen Cursor-Position auf oder zu (z. B. Strg+Umschalt+K).
- **`handle_mouse_press(self, viewport_pos: QPointF) -> bool`**
  > Behandelt Klick auf das `[▸ Quelltext]` / `[▾ Einklappen]`-Badge einer Kapsel.
- **`delete_capsule_atomically(self, cap: CapsuleItem) -> bool`**
  > Löscht den gesamten Quelltext-Span einer Kapsel in einem einzigen Undo-Schritt.
- **`handle_key_press(self, event) -> bool`**
  > Fängt Navigation & atomares Löschen rund um eingeklappte Kapseln ab.
  >
  > Gibt True zurück, wenn das Ereignis vollständig behandelt wurde.
- **`paint_capsules(self, painter: QPainter, paper_left: float, paper_w: float) -> None`**
  > Zeichnet eingeklappte Kapseln (und dezente Randlinien für aufgeklappte Blöcke).

---

## `ui/command_palette.py`

### Klassen

#### `class PaletteCommand` *(dataclass)* *(Z. 18)*

- **Felder:** `title: str`, `shortcut: str`, `callback: Callable[[], None]`, `keywords: str`

#### `class CommandPalette(QDialog)` *(Z. 25)*

Mauslose Befehlspalette (Strg+P) zum schnellen Auslösen aller App-Aktionen.

- **`__init__(self, commands: list[PaletteCommand], parent = None)`**
- **`set_commands(self, commands: list[PaletteCommand])`**
- **`keyPressEvent(self, event: QKeyEvent)`**
- **`popup_centered_on(self, parent_widget)`**

---

## `ui/editor.py`

### Klassen

#### `class TypebarStrike` *(dataclass)* *(Z. 95)*

- **Felder:** `char: str`, `start_x: float`, `start_y: float`, `target_x: float`, `target_y: float`, `created_at: float`, `duration_s: float`

#### `class FixedTypewriterOverlay(QWidget)` *(Z. 105)*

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
- **`ruler_y_top(self) -> float`**
  > Vertikale Position des Zeilenlineals (Walzen-Linie bei F9 an, sonst unterer Rand).
- **`paintEvent(self, event)`**
- **`_draw_strike_micro_effect(self, painter: QPainter, strike: TypebarStrike, impact: float, alpha: float)`**
  > Dezente Einschlag-Mikroeffekte je nach theme.strike_effect.
- **`_draw_laser_strike(self, painter: QPainter, strike: TypebarStrike, extend: float, impact: float, alpha: float)`**
  > Sci-Fi-Laserstrahl: hauchdünner Kern + roter Glüh-Halo + Einschlagfunken.
- **`_draw_image_strike(self, painter: QPainter, strike: TypebarStrike, extend: float, impact: float, alpha: float)`**
  > Dreht und skaliert eine senkrechte Typenhebel-Grafik (Kopf oben, Stange unten).

#### `class TypewriterEditor(QTextEdit)` *(Z. 672)*

Ablenkungsarmer Djot-Editor mit 80-Zeichen-Papier, Zoom, Ghostwriter, Mechanik & Normseiten.

- **`__init__(self, parent = None)`**
- **`register_typebar_renderer(self, style_name: str, draw_fn: Callable)`**
- **`clear_plugin_typebar_renderers(self)`**
- **`register_desk_renderer(self, draw_fn: Callable) -> None`**
- **`register_paper_renderer(self, draw_fn: Callable) -> None`**
- **`clear_plugin_canvas_renderers(self) -> None`**
- **`set_atmosphere_effects(self, enabled: bool) -> None`**
  > Globaler Ruhe-Schalter für Texturen, desk_image, Einschlag-Effekte, Shake & Deko-Renderer.
- **`all_ruler_actions(self) -> dict[str, RulerAction]`**
- **`register_core_ruler_action(self, action: RulerAction) -> None`**
- **`register_ruler_action(self, *, action_id: str, label: str, callback: Callable, title: str = '', tooltip: str = '', is_active: Callable[[], bool] | None = None, category: str = 'Plugins', plugin_id: str = '') -> None`**
- **`clear_plugin_ruler_actions(self) -> None`**
- **`ruler_slots(self) -> dict[str, list[str]]`**
- **`set_ruler_slots(self, slots: dict[str, list[str]] | None, *, emit_signal: bool = False) -> None`**
- **`reset_ruler_slots(self) -> None`**
- **`refresh_ruler_caps(self) -> None`**
- **`sync_ruler_caps_geometry(self) -> None`**
- **`is_inline_active(self, kind: str) -> bool`**
  > Prüft leichtgewichtig, ob der Cursor in einer Djot-Inline-Formatierung steht.
- **`is_heading_active(self) -> bool`**
- **`is_blockquote_active(self) -> bool`**
- **`apply_theme(self, theme: Theme)`**
- **`set_font_size(self, pt: int)`**
- **`zoom_in(self)`**
- **`zoom_out(self)`**
- **`reset_zoom(self)`**
- **`set_mono_font(self, enabled: bool)`**
- **`set_ruler_visible(self, enabled: bool)`**
- **`set_typebars_visible(self, enabled: bool)`**
- **`set_sound_enabled(self, enabled: bool)`**
- **`set_ambience_enabled(self, enabled: bool)`**
- **`set_ambience_volume(self, volume: float)`**
- **`set_office_mode(self, is_office: bool)`**
- **`set_justify_preview(self, enabled: bool)`**
  > Schaltet die optionale Blocksatz-Vorschau im Editor um (Spec 009).
- **`_apply_visual_alignments(self)`**
  > Wendet Live-Ausrichtungen (::: zentriert / ::: rechts) und optionalen Blocksatz
  > rein optisch an — ohne Textänderungen, ohne Geändert-Sternchen und ohne Undo-Ballast.
- **`set_typography_profile(self, profile: TypographyProfile)`**
- **`set_page_profile(self, profile: PageProfile)`**
- **`set_page_breaks_visible(self, enabled: bool)`**
- **`set_capsules_enabled(self, enabled: bool)`**
- **`toggle_capsules_enabled(self) -> bool`**
- **`toggle_capsule_at_cursor(self) -> bool | None`**
- **`set_plugin_manager(self, plugin_manager) -> None`**
  > Injiziert den PluginManager für hover_providers, element_handlers & capsule_providers (Artikel 5).
- **`set_resource_resolvers(self, *, base_dirs_provider: Callable[[], list[Path]] | None = None, typst_exe_provider: Callable[[], str | None] | None = None) -> None`**
- **`hide_hover_preview(self) -> None`**
- **`trigger_hover_at(self, viewport_pos: QPointF, global_pos: QPoint | None = None) -> bool`**
  > Zeigt die passende Hover-Vorschau an `viewport_pos` an. Gibt True bei Treffer zurück.
- **`activate_element_at(self, viewport_pos: QPointF, *, capsule = None) -> bool`**
  > Löst Plugin-Element-Handler oder eingebaute Aktionen für das Element an `viewport_pos` aus.
- **`get_pagination_stats(self) -> PaginationStats`**
- **`set_project_context(self, dict_path: Path, doc_paths: list[Path])`**
- **`set_spellcheck_enabled(self, enabled: bool)`**
- **`set_spellcheck_language(self, lang: str)`**
- **`set_ghostwriter_enabled(self, enabled: bool)`**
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
- **`paper_width(self) -> float`**
  > Berechnet die Papierbreite dynamisch für exakt 80 Zeichen bei aktueller Schriftgröße.
- **`paper_horizontal_bounds(self) -> tuple[float, float]`**
- **`eventFilter(self, watched: QObject, event: QEvent) -> bool`**
- **`resizeEvent(self, event)`**
- **`paintEvent(self, event)`**
- **`_draw_page_breaks(self, painter: QPainter, paper_left: float, paper_w: float, vh: float)`**
  > Zeichnet optische Normseiten-/Brief-Trenner direkt auf das Papierblatt.
- **`undo(self)`**
  > Überspringt reine optische Ausrichtungs-Schritte ohne Rohtextänderung.
- **`redo(self)`**
  > Überspringt reine optische Ausrichtungs-Schritte beim Wiederherstellen.
- **`keyPressEvent(self, event)`**
- **`mousePressEvent(self, event)`**
- **`mouseDoubleClickEvent(self, event)`**
- **`mouseMoveEvent(self, event)`**
- **`leaveEvent(self, event)`**
- **`wheelEvent(self, event)`**
- **`contextMenuEvent(self, event)`**
- **`add_context_menu_hook(self, hook_fn)`**
- **`set_plugin_highlights(self, plugin_id: str, ranges: list[tuple[int, int]], color: str = '#F3E5AB')`**
- **`clear_plugin_highlights(self, plugin_id: str)`**
- **`lookup_web(self, provider: str = 'duden', term: str | None = None) -> bool`**
  > Öffnet Duden, Wiktionary, Wikipedia oder Google zuverlässig im Browser.
- **`set_typewriter_mode(self, enabled: bool)`**
- **`set_focus_mode(self, enabled: bool)`**
- **`join_lines(self) -> bool`**
  > Fasst markierte Zeilen (absatzweise) oder ohne Auswahl die aktuelle mit der
  > nächsten nicht-leeren Zeile intelligent zusammen (Strg+J, ein Undo-Schritt).
- **`wrap_selection(self, prefix: str, suffix: str | None = None)`**
- **`smart_toggle_inline(self, kind: str, prefix: str, suffix: str | None = None) -> bool`**
  > Schaltet eine Djot-Inline-Formatierung kontextsensitiv um (entpackt statt doppelt zu verschachteln).
  >
  > Gibt True zurück, wenn die Formatierung angewendet wurde, und False, wenn sie entfernt wurde.
- **`smart_toggle_div(self, class_name: str = 'brief', *, wrap_current_line: bool = False) -> bool`**
  > Schaltet einen Djot-Div-Container (::: klasse) kontextsensitiv um.
  >
  > Steht der Cursor bereits in einem passenden ::: klasse-Block, werden die
  > umschließenden Rahmenzeilen sauber entfernt statt doppelt zu verschachteln.
  > Gibt True zurück, wenn eingefügt/umschlossen wurde, und False, wenn entfernt wurde.
- **`set_heading_level(self, level: int)`**
  > Setzt die aktuelle Zeile auf H1–H6 (erneutes Drücken entfernt die Überschrift wieder).
- **`cycle_heading_level(self)`**
  > Schaltet die aktuelle Zeile zyklisch durch: # -> ## -> ### -> normaler Absatz.
- **`insert_div_block(self, class_name: str = 'brief')`**
  > Umschließt die Auswahl (oder fügt einen neuen) Djot-Div-Container ::: ein.
- **`insert_code_block(self, language: str = '')`**
  > Umschließt die Auswahl mit einem Djot-Codeblock ```.
- **`toggle_blockquote(self)`**
  > Setzt oder entfernt '>' am Zeilenanfang der markierten Zeilen.
- **`insert_scene_break(self)`**
  > Fügt eine saubere Djot-Trennlinie (Szenenwechsel) ein, ohne markierten Text zu löschen.
- **`insert_definition_item(self)`**
  > Fügt eine Djot-Definitionsliste (: Begriff) ein.
- **`insert_footnote(self)`**

---

## `ui/export_dialog.py`

### Klassen

#### `class ExportDialog(QDialog)` *(Z. 126)*

Aufgeräumter 3-Tab-Export-Dialog (Schnellstart, Inhalt & Layout, Typografie & Quellen).

- **`__init__(self, settings: AppSettings, current_text: str, current_doc: DjotDocument | None = None, project: BookProject | None = None, project_lang: str = 'de', parent = None, plugin_manager = None)`**
- **`_on_book_template_changed(self)`**
  > Belegt beim Auswählen einer Jahrbuch-Vorlage automatisch das Jahrbuch-Format (170 × 240 mm) vor.
- **`_safe_export_stem(name: str, fallback: str = 'dokument') -> str`**
  > Erzeugt einen dateisystemsicheren Dateinamen-Stamm (ohne Endung).
- **`_run_post_export_hooks(self, post_hooks: list[dict[str, Any]], result_path: Path, fmt_key: str, options: ExportOptions) -> tuple[Path, list[str], list[str]]`**
  > Führt Export-Nachbearbeitungen im Hintergrund mit Fortschrittsdialog und Abbrechen aus.
- **`_handle_export_error(self, exc: ExportError) -> None`**
  > Zeigt Exportfehler verständlich an und bietet bei Typst-Fehlern einen Sprung ins Dokument.

---

## `ui/fach_import_dialog.py`

Fach-Import-Dialog (`ui/fach_import_dialog.py`) für TaxoLang v0.2.0 & Cooklang (.cook).

Nutzt die einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) und die
TaxoLang-Engine (`core/taxolang_engine.py`, PyO3 bevorzugt mit CLI-Fallback) und
rendert Einzeldateien (`.taxo`, `.taxo.list`, `.taxo.inv`), ganze Sammlungsordner
sowie `.cook`-Rezepte über Jinja2-Templates aus `assets/import_templates/` direkt
zu sauberem Djot.

### Klassen

#### `class FachImportDialog(QDialog)` *(Z. 61)*

Import-Dialog für strukturierte Fachdaten (TaxoLang / Cooklang → Djot).

- **`__init__(self, parent = None, *, initial_dir: Path | None = None)`**
- **`current_format(self) -> str`**
- **`generate_preview(self) -> bool`**
  > Führt Extraktion, Aufbereitung und Jinja2-Rendering aus und füllt die Vorschau.

---

## `ui/glyph_picker.py`

### Klassen

#### `class GlyphEntry` *(dataclass)* *(Z. 23)*

- **Felder:** `char: str`, `name: str`, `category: str`, `keywords: str`

#### `class _GlyphButton(QPushButton)` *(Z. 175)*

- **`__init__(self, entry: GlyphEntry, parent = None)`**
- **`enterEvent(self, event)`**

#### `class GlyphPickerPopup(QDialog)` *(Z. 190)*

Schnelles Glyphen- und Sonderzeichen-Popup (Strg+G) mit Suche & Favoriten.

- **`__init__(self, recent_glyphs: list[str] | None = None, parent = None)`**
- **`keyPressEvent(self, event: QKeyEvent)`**
- **`popup_centered_on(self, parent_widget)`**

---

## `ui/help_dialogs.py`

### Klassen

#### `class SyntaxHelpDialog(QDialog)` *(Z. 259)*

Kompakte Djot-Syntax- und Shortcut-Referenz (F1).

- **`__init__(self, parent = None)`**

#### `class AboutDialog(QDialog)` *(Z. 281)*

„Über SchreibmaschinePY“-Dialog mit Sternbild Gemini, GitHub-Avatar & Leitspruch.

- **`__init__(self, parent = None)`**

### Funktionen

- **`_read_app_version() -> str`** *(Z. 70)*
  > Liest die Projektversion defensiv aus `snap_config.ini` (Nuitka-sicher).
- **`_build_gemini_medallion(size: int = 96) -> QPixmap`** *(Z. 89)*
  > Zeichnet ein rundes Sternbild-Gemini-Medaillon (Zwillinge: Castor & Pollux) per QPainter.
- **`_build_human_avatar_medallion(size: int = 96) -> QPixmap`** *(Z. 198)*
  > Lädt den lokalen GitHub-Avatar offline aus `assets/about_avatar_human.png` als rundes Medaillon.

---

## `ui/highlighter.py`

### Klassen

#### `class DjotHighlighter(QSyntaxHighlighter)` *(Z. 57)*

Theme-fähiges Djot-Highlighting mit optischer Beruhigung (Spec 005 Phase 2 / Block F1):
- Nutzt bei angebundenem `DocumentAnalyzer` + `djot_core` die exakten `jotdown`-Spans
  inkl. mehrzeiliger Formatierungen, präzisem Syntax-Concealing (Marker-Grenzen)
  und effizientem Block-Diff-Rehighlighting.
- Fällt ohne `djot_core` oder während eines laufenden Debounce-Tipps nahtlos auf
  die bewährten Zeilen-Regex-Regeln zurück.
- Erhält Feinsatz-Klassen (.sperren, .versalien, .kapitaelchen, .eng, .kein-umbruch),
  hochgestellte Fußnoten & BibTeX-Zitate, Sonder-Leerzeichen und `spylls`-Rechtschreibung.

- **`__init__(self, document, theme: Theme | None = None, base_font_size: int = 12, spellchecker = None)`**
- **`_attach_to_editor(self, document)`**
  > Verbindet sich automatisch mit cursorPositionChanged des QTextEdit (falls vorhanden).
- **`set_analyzer(self, analyzer) -> None`**
  > Verbindet den Highlighter mit einem `DocumentAnalyzer` für AST-basiertes Highlighting.
- **`uses_native_spans(self) -> bool`**
- **`_block_signature(self, blk_pos: int, blk_end: int, spans: list[Any]) -> tuple`**
  > Erzeugt eine kompakte, relative Signatur der Spans eines Blocks fürs Diff-Rehighlighting.
- **`_refresh_changed_blocks(self) -> None`**
  > Rehighlightet nach einem Analyzer-Update nur Blöcke mit veränderten Spans.
- **`set_quiet_mode(self, enabled: bool)`**
  > Aktiviert oder deaktiviert die optische Beruhigung inaktiver Zeilen.
- **`toggle_quiet_mode(self) -> bool`**
- **`set_active_block(self, block_number: int)`**
  > Erlaubt explizites Nachführen der aktiven Zeile (falls kein Editor-Parent existiert).
- **`_find_raw_block_range(self, block_num: int) -> tuple[int, int] | None`**
  > Ermittelt Anfangs- und Endzeile eines ```=typst ... ```- oder Frontmatter-Blocks.
- **`set_theme(self, theme: Theme)`**
- **`apply_theme(self, theme: Theme)`**
- **`refresh_font_scale(self)`**
- **`set_base_font_size(self, size: int)`**
- **`set_spellchecker(self, spellchecker)`**
- **`set_spellcheck_enabled(self, enabled: bool)`**
- **`set_default_language(self, lang: str)`**
- **`set_show_special_spaces(self, enabled: bool)`**
- **`_merge_range_format(self, start: int, length: int, extra_fmt: QTextCharFormat) -> None`**
  > Mischt ein Format in einen Zeilenbereich, ohne bestehende Attribute (z. B. Fett + Kursiv) zu löschen.
- **`_clip_to_block(self, start: int, end: int, blk_pos: int, blk_len: int) -> tuple[int, int]`**
  > Projiziert Dokument-Offsets auf lokale Block-Indizes `[0..blk_len]`.
- **`highlightBlock(self, text: str)`**
- **`_highlight_block_legacy(self, text: str) -> None`**
  > Bewährter Zeilen-Regex-Pfad als 100 %-Fallback (ohne djot_core oder während Debounce).

### Funktionen

- **`_blend_color(fg_hex: str, bg_hex: str, toward_bg: float) -> QColor`** *(Z. 41)*
  > Mischt eine Vordergrundfarbe sanft in Richtung Papierfarbe (funktioniert in hellen & dunklen Themes).

---

## `ui/hover_preview.py`

Hover-Vorschau, Element-Erkennung & asynchroner Typst-SVG-Cache (`ui/hover_preview.py`).

Ermöglicht interaktives Papier im `TypewriterEditor` auf Basis von `DocumentAnalyzer`-Spans
und erfüllt damit gemeinsam Spec 005 (Etappe 3.2) und Spec 004 (AP 1):
- Erkennt Djot-Elemente an Cursor-/Mausposition (`raw_block`, `table`, `image`, `image_row`,
  `footnote`, `citation`).
- Rendert Typst-Snippets asynchron über `typst compile --format svg` (SHA-256-Cache,
  `CREATE_NO_WINDOW`, `QSvgRenderer`).
- Zeigt Bild-Thumbnails, Fußnotentexte, BibTeX-Kurzinfos und beliebige Plugin-Hover-Provider
  in einem fokusschonenden, Theme-konformen Popup an.

### Klassen

#### `class TypstSvgPreviewCache(QObject)` *(Z. 383)*

Asynchroner, SHA-256-gecachter SVG-Renderer für Typst-Snippets (`typst compile --format svg`).

- **`__init__(self, *, typst_exe_resolver: Callable[[], str | None] | None = None, templates_dir: Path | None = None, max_entries: int = 64, parent: QObject | None = None)`**
- **`hash_snippet(snippet: str) -> str`**
- **`get_cached(self, snippet: str) -> bytes | None`**
- **`compile_sync(self, snippet: str, *, root_dir: Path | None = None) -> bytes`**
  > Kompiliert ein Typst-Snippet synchron zu SVG-Bytes (nutzbar für Tests & Worker).
- **`request_svg(self, snippet: str, *, root_dir: Path | None = None) -> tuple[str, bytes | None]`**
  > Liefert `(hash_key, cached_svg_or_None)` und startet bei Cache-Miss einen Hintergrund-Build.

#### `class HoverPreviewPopup(QFrame)` *(Z. 499)*

Fokusschonendes, Theme-konformes Hover-Popup für SVGs, Thumbnails & HTML-Tooltips.

- **`__init__(self, parent = None, theme: Theme | None = None)`**
- **`pending_svg_key(self) -> str | None`**
- **`apply_theme(self, theme: Theme) -> None`**
- **`show_html(self, html_text: str, global_pos: QPoint, *, title: str = '', hint: str = '') -> None`**
- **`show_image_file(self, img_path: Path, global_pos: QPoint, *, title: str = '', hint: str = '') -> bool`**
- **`show_svg_loading(self, svg_key: str, global_pos: QPoint, *, title: str = '', hint: str = '') -> None`**
- **`render_svg_bytes(self, svg_bytes: bytes) -> QPixmap | None`**
- **`show_svg(self, svg_bytes: bytes, global_pos: QPoint, *, title: str = '', hint: str = '') -> bool`**
- **`update_pending_svg(self, svg_key: str, svg_bytes: bytes) -> bool`**
- **`update_pending_error(self, svg_key: str, error_msg: str) -> None`**

### Funktionen

- **`_find_legacy_image_div_at(doc, pos: int) -> tuple[str, int, int] | None`** *(Z. 50)*
  > Findet einen aufgeklappten Legacy-`::: bildreihe {...}`- oder `::: umfluss {...}`-Block um `pos`.
- **`find_footnote_definition_text(full_text: str, label: str) -> str | None`** *(Z. 96)*
  > Sucht den Definitionstext für eine Fußnote `[^label]: ...` im aktuellen Dokument.
- **`find_footnote_definition_pos(full_text: str, label: str) -> int | None`** *(Z. 111)*
  > Liefert den Zeichen-Offset der Fußnoten-Definition `[^label]:` (für Strg+Klick-Sprung).
- **`detect_element_at(editor, pos: int, *, capsule = None) -> tuple[str, dict[str, Any]] | None`** *(Z. 119)*
  > Erkennt das interaktive Djot-Element an einer Dokument-Position (UTF-16) oder Kapsel.
  >
  > Gibt `(element_type, info_dict)` zurück oder `None`.
- **`resolve_image_file(url: str, base_dirs: list[Path] | None = None) -> Path | None`** *(Z. 354)*
  > Löst einen relativen oder absoluten Bildpfad sicher lokal auf.

---

## `ui/import_dialog.py`

### Klassen

#### `class ImportDialog(QDialog)` *(Z. 26)*

Importiert .docx, .odt, .html oder .md via Pandoc sauber als Djot.

- **`__init__(self, settings: AppSettings, project: BookProject | None = None, parent = None, plugin_manager = None)`**

---

## `ui/lexicon_panel.py`

### Klassen

#### `class CategoryManagerDialog(QDialog)` *(Z. 43)*

Verwaltet die projektbezogenen Kategorien und deren Reihenfolge fürs Glossar.

- **`__init__(self, categories: list[str], parent = None)`**
- **`categories(self) -> list[str]`**

#### `class LexiconPanel(QWidget)` *(Z. 169)*

Linker Tab 'Lexikon': Projektlexikon für Figuren, Orte, eigene Kategorien & Djot-Glossar.

- **`__init__(self, parent = None)`**
- **`load_project_lexicon(self, project_root: Path | None)`**
- **`focus_search(self)`**
- **`apply_theme(self, theme: Theme)`**

---

## `ui/main_window.py`

### Klassen

#### `class MainWindow(QMainWindow)` *(Z. 67)*

- **`__init__(self, on_status = None, settings: AppSettings | None = None, themes: dict[str, Theme] | None = None)`**
- **`_on_editor_element_activated(self, element_type: str, info: dict)`**
  > Standard-Handler für interaktive Djot-Elemente (Tabellen-Kapseln & Raw-Blöcke).
- **`_on_cursor_context_changed(self, spans: list)`**
  > Reicht den aktuellen Djot-Span-Kontext am Cursor an ToolsPanel und Plugins weiter.
- **`_rebuild_recent_menus(self)`**
  > Aktualisiert die Untermenüs 'Zuletzt geöffnete Dateien' & 'Zuletzt geöffnete Projekte'.
- **`register_view_mode(self, mode_id: str, label: str, widget, on_activate = None)`**
- **`switch_view_mode(self, mode_id: str = 'editor')`**
- **`toggle_view_mode(self, mode_id: str)`**
- **`remove_view_mode(self, mode_id: str)`**
- **`_confirm_discard_or_save(self) -> bool`**
  > Fragt bei ungesicherten Änderungen nach. Liefert False bei Abbruch.
- **`new_file(self)`**
  > Erstellt eine neue, leere Einzeldatei im Editor.
- **`_default_dialog_dir(self, *, prefer_project_parent: bool = False) -> Path`**
  > Ermittelt den sinnvollsten Startordner für Dateidialoge (Fallback: Dokumente-Ordner).
- **`create_new_project(self)`**
- **`open_project(self, folder_path: Path | str | bool | None = None)`**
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
- **`open_single_file(self)`**
- **`load_document(self, path: Path)`**
- **`save_current(self, create_snapshot: bool = False)`**
- **`save_as(self)`**
  > Speichert das aktuelle Dokument unter einem neuen Dateinamen.
- **`save_milestone(self)`**
- **`open_lexicon_tab(self)`**
- **`open_timeline_dialog(self)`**
- **`open_fach_import_dialog(self)`**
  > Öffnet den JSON-Fach-Import-Dialog für TaxoLang (.taxo) & Cooklang (.cook).
- **`open_import_dialog(self)`**
- **`open_bib_dialog(self)`**
- **`open_export_dialog(self)`**
- **`_jump_to_export_error(self, chapter_path: Path | None, line_1based: int, matched_text: str)`**
  > Springt nach einem Typst-Exportfehler zur zugeordneten Zeile (ggf. inkl. Kapitelwechsel).
- **`open_resource_downloader(self, initial_category: str = 'dicts')`**
- **`open_app_settings(self)`**
- **`open_plugin_manager(self)`**
- **`open_search_dialog(self, project_mode: bool = False)`**
- **`open_glyph_picker(self)`**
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
- **`toggle_left_panel(self)`**
- **`toggle_right_panel(self)`**
- **`open_notes_tab(self)`**
- **`toggle_menubar(self)`**
- **`toggle_justify_preview(self)`**
- **`toggle_atmosphere_effects(self)`**
- **`join_editor_lines(self)`**
- **`_register_core_ruler_actions(self)`**
  > Registriert die 13 Kern-Formatierungsaktionen für die runden Lineal-Endknöpfe (Spec 007).
- **`_is_path_in_project(self, path: Path | None) -> bool`**
  > Prüft, ob eine geöffnete Datei innerhalb des aktuellen Projektordners liegt.
- **`_is_project_theme_active(self) -> bool`**
  > True, wenn ein Projekt mit gültigem Projekt-Theme für die aktuelle Ansicht aktiv ist.
- **`_effective_theme_key(self) -> str`**
  > Bestimmt das effektive Theme: Projekt-Theme (falls aktiv) > globales Theme.
- **`_apply_effective_theme(self)`**
  > Wendet das effektive Theme an, ohne das globale Standard-Theme zu überschreiben.
- **`refresh_themes(self, reload_disk: bool = True)`**
  > Lädt Kern-, Benutzer- und Plugin-Themes neu und aktualisiert die Auswahl.
- **`apply_theme(self, theme: Theme)`**
- **`closeEvent(self, event)`**

---

## `ui/notes_panel.py`

### Klassen

#### `class _EditorialItem` *(dataclass)* *(Z. 24)*

- **Felder:** `kind: str`, `content: str`, `line: int`, `start: int`, `end: int`

#### `class NotesPanel(QWidget)` *(Z. 48)*

Lektorats-Tab: Farbige Lektorats-Buttons + Liste aller Marker inkl. Annehmen/Verwerfen.

- **`__init__(self, parent = None)`**
- **`apply_theme(self, theme: Theme)`**
- **`update_from_text(self, text: str)`**

---

## `ui/plugin_dialog.py`

### Klassen

#### `class PluginManagerDialog(QDialog)` *(Z. 23)*

Aktiviert, deaktiviert und pinnt installierte Plugins nach Kategorien.

- **`__init__(self, plugins: list[PluginInfo], parent = None, pinned_ids: list[str] | None = None)`**
- **`disabled_plugin_ids(self) -> list[str]`**
- **`pinned_plugin_ids(self) -> list[str]`**

---

## `ui/project_settings_panel.py`

### Klassen

#### `class ProjectSettingsPanel(QWidget)` *(Z. 54)*

Linker Tab für alle projektbezogenen Einstellungen (Sprache, Typografie, Theme, Export-Defaults, CSL, Normseite).

- **`__init__(self, parent = None)`**
- **`set_available_themes(self, themes: dict[str, Theme])`**
  > Aktualisiert die wählbaren Projekt-Themes (inkl. Benutzer- und Plugin-Themes).
- **`set_available_languages(self, tags: list[str])`**
- **`load_from_project(self, project_root: Path | None, global_defaults: dict[str, Any])`**
  > Lädt Einstellungen aus projekt.yaml (oder greift auf globale Defaults zurück).
- **`current_export_defaults(self) -> dict[str, Any]`**
  > Liefert die projektspezifischen Export-Überschreibungen (leer, wenn global geerbt wird).
- **`current_values(self) -> dict[str, Any]`**
- **`apply_theme(self, theme: Theme)`**

---

## `ui/project_tree.py`

### Klassen

#### `class _ReorderTreeWidget(QTreeWidget)` *(Z. 32)*

QTreeWidget mit sauberem Drag-and-Drop innerhalb von Manuskript / Notizen.

- **`__init__(self, parent = None)`**
- **`dropEvent(self, event: QDropEvent)`**

#### `class ProjectTreePanel(QWidget)` *(Z. 66)*

Versteckbare Projekt-Seitenleiste mit Kapitelbaum, Tag-Filter und YAML-Metadaten (inkl. Brief).

- **`__init__(self, parent = None)`**
- **`apply_theme(self, theme: Theme)`**
- **`set_project(self, project: BookProject | None)`**
- **`refresh_tag_filter(self)`**
- **`refresh_tree(self)`**
- **`show_document_metadata(self, doc: DjotDocument | None)`**
  > Zeigt die YAML-Metadaten (inkl. Brief-Feldern) der aktuell geöffneten Datei an.

---

## `ui/resource_downloader_dialog.py`

Theme-konformer Ressourcen-Downloader-Dialog (Spec 012 / Issue #1).

Erlaubt das optionale Ein-Klick-Nachladen fremdlizenzierter Zusatz-Ressourcen
(Hunspell-Wörterbücher, OpenThesaurus, CSL-Zitierstile, ECI-ICC-Farbprofile)
inkl. SHA-256-Integritätsprüfung, editierbarer URLs & Fortschrittsanzeige.

### Klassen

#### `class _DownloadWorker(QThread)` *(Z. 48)*

- **`__init__(self, *, spec: ResourceSpec | None = None, custom_csl_url: str = '', custom_csl_sha256: str = '', custom_urls: dict[str, str] | None = None, custom_hashes: dict[str, str] | None = None, user_data_dir: Path | None = None)`**
- **`cancel(self) -> None`**
- **`run(self) -> None`**

#### `class ResourceDownloaderDialog(QDialog)` *(Z. 105)*

Zentraler 4-Reiter-Dialog zum Nachladen optionaler Ressourcen (mit SHA-256-Prüfung).

- **`__init__(self, settings: AppSettings | None = None, *, initial_category: str = 'dicts', theme: Any = None, user_data_dir: Path | None = None, parent: QWidget | None = None)`**
- **`apply_theme(self, theme: Any) -> None`**
- **`closeEvent(self, event) -> None`**

---

## `ui/ruler_widgets.py`

### Klassen

#### `class RulerAction` *(dataclass)* *(Z. 41)*

Einzelne belegbare Aktion für die 3+3 runden Lineal-Endknöpfe.

- **Felder:** `action_id: str`, `label: str`, `title: str`, `tooltip: str`, `callback: Callable[[], Any]`, `category: str`, `is_active: Callable[[], bool] | None`, `plugin_id: str`

#### `class RulerEndCapWidget(QWidget)` *(Z. 628)*

Eigenständiges, klickbares End-Kapsel-Widget links oder rechts am Zeilenlineal.
Zeichnet bis zu 3 runde, thematisch gestaltete Bedienelemente — das große 60-FPS-Overlay
bleibt dadurch zu 100 % maus-transparent.

- **`__init__(self, side: str, editor: Any)`**
- **`set_data(self, slot_ids: list[str], actions_registry: dict[str, RulerAction]) -> None`**
- **`visible_action_ids(self) -> list[str]`**
- **`refresh_active_states(self) -> None`**
- **`paintEvent(self, event)`**
- **`_draw_cap_housing(self, painter: QPainter, style: str, pal: dict[str, QColor | bool]) -> None`**
  > Zeichnet die zum ruler_style passende End-Kapsel-Halterung unter den runden Knöpfen.
- **`mouseMoveEvent(self, event)`**
- **`leaveEvent(self, event)`**
- **`mousePressEvent(self, event)`**
- **`contextMenuEvent(self, event)`**
- **`build_context_menu(self, target_slot: int | None = None) -> QMenu`**
  > Baut das Rechtsklick-Konfigurationsmenü für die Slots dieser Lineal-Seite.

### Funktionen

- **`_get_brass_ruler_pixmap() -> QPixmap | None`** *(Z. 31)*
  > Lädt die fotorealistische Antik-Messing-Linealtextur einmalig (Nuitka- & Portable-sicher).
- **`normalize_ruler_style(style: str | None) -> str`** *(Z. 54)*
- **`compute_margin_warning_level(col: int, target_cols: int = MARGIN_WARN_END_COL) -> float`** *(Z. 59)*
  > Liefert die optische Randwarner-Intensität (0.0 bis 1.0):
  >   - Spalte 0..71  -> 0.0 (inaktiv)
  >   - Spalte 72..80 -> 0.35..1.0
  >   - > 80          -> 1.0
- **`_style_palette(style: str, theme: Any) -> dict[str, QColor | bool]`** *(Z. 75)*
  > Liefert eine abgestimmte Farbpalette für Lineal, Zeiger, Schieber und Knöpfe.
- **`compute_selection_slider_span(editor: Any, text_left: float, text_right: float) -> tuple[float, float, bool] | None`** *(Z. 257)*
  > Berechnet die horizontale Ausdehnung der Auswahl-Schieber auf dem Lineal.
  > Liefert (x_start, x_end, is_multiline) oder None ohne Auswahl.
- **`draw_themed_ruler(painter: QPainter, editor: Any, *, y_top: float, overlay_width: float, opacity_factor: float, carriage_flash: bool = False, docked_bottom: bool = False) -> dict[str, float]`** *(Z. 298)*
  > Zeichnet das prozedurale Theme-Zeilenlineal inkl. Randwarner (Spalte 72–80),
  > Auswahl-Schiebern und Zeigergabel. Gibt Geometrie-Metriken zurück.
- **`_draw_selection_riders(painter: QPainter, x1: float, x2: float, y_top: float, ruler_h: float, pal: dict[str, QColor | bool], alpha: float) -> None`** *(Z. 532)*
  > Zeichnet zwei haptische Tab-Reiter an den linken und rechten Kanten der Textauswahl.

---

## `ui/search_dialog.py`

### Klassen

#### `class _FavoriteSaveDialog(QDialog)` *(Z. 42)*

Kleiner Dialog zum Speichern/Bearbeiten eines benannten Regex-Favoriten.

- **`__init__(self, *, find: str, replace: str, regex: bool, case_sensitive: bool, name: str = '', description: str = '', parent = None)`**
- **`result_values(self) -> tuple[str, str]`**

#### `class SearchReplaceDialog(QDialog)` *(Z. 103)*

Nicht-blockierender Dialog für lokales und projektweites Suchen & Ersetzen (inkl. Regex, Verlauf & Favoriten).

- **`__init__(self, editor, get_project_fn, save_current_fn, parent = None, regex_store: RegexPatternStore | None = None)`**
- **`open_tab(self, project_mode: bool = False, prefill: str = '')`**
- **`apply_favorite_by_name(self, name: str) -> bool`**
  > Wählt einen gespeicherten Favoriten per Namen aus und übernimmt ihn in den aktiven Tab.
- **`find_next_local(self) -> bool`**
- **`replace_one_local(self)`**
- **`replace_all_local(self)`**
- **`search_project(self)`**
- **`replace_all_project(self)`**

### Funktionen

- **`_translate_regex_replacement(replacement: str) -> str`** *(Z. 37)*
  > Erlaubt $1, $2 ... (wie in VS Code / JS) zusätzlich zu Pythons \1.

---

## `ui/settings_dialog.py`

### Klassen

#### `class SettingsDialog(QDialog)` *(Z. 65)*

Globale Programmeinstellungen (Sprache, Tool-Pfade, Wörterbücher, Normseite).

- **`__init__(self, settings: AppSettings, parent = None)`**

---

## `ui/splash.py`

### Klassen

#### `class TypewriterSplash(QSplashScreen)` *(Z. 13)*

Start-Poster (Splash Screen) mit Titel 'Die Schreibmaschine', Version, Credits & Status.

- **`__init__(self, theme: Theme | None = None, version: str = '4.2', theme_key: str = '')`**
- **`_build_fallback_poster(self) -> QPixmap`**
  > Zeichnet ein typografisches Poster im Stil des aktiven Themes.
- **`set_status(self, message: str, progress: float | None = None)`**
  > Aktualisiert Statusmeldung & optionalen Fortschritt (0.0 bis 1.0) sofort sichtbar.
- **`drawContents(self, painter: QPainter)`**
  > Blendet bei eigenem Bild oben Titel + Version ein und unten Status, Credits + Fortschritt.
- **`finish_gracefully(self, window, min_ms: int = 750)`**
  > Zeigt das Fenster an und schließt das Poster nach einer kurzen Mindestzeit.

---

## `ui/table_dialog.py`

PySide6-Tabelleneditor für SchreibmaschinePY.

Die reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Logik liegt
entkoppelt in core/tables.py und wird hier aus Kompatibilitätsgründen re-exportiert.

### Klassen

#### `class TableGridWidget(QTableWidget)` *(Z. 133)*

QTableWidget, das bei Tab in der letzten Zelle automatisch eine Zeile anhängt.

- **`keyPressEvent(self, event: QKeyEvent)`**

#### `class TableEditorDialog(QDialog)` *(Z. 163)*

Tabelleneditor für einfache Djot-Tabellen und erweiterte Typst-Tabellen (colspan/rowspan & Stil).

- **`__init__(self, initial_data: DjotTableData | None = None, parent = None)`**
- **`collect_data(self) -> DjotTableData`**
- **`get_djot(self) -> str`**

---

## `ui/taxo_card_editor.py`

Eigenständiger, profilgesteuerter TaxoLang-Zettel-Editor (`ui/taxo_card_editor.py`).

Wiederverwendbares PySide6-Widget ohne Abhängigkeiten zu SchreibmaschinePY-Interna
(keine Importe aus `core`, `ui.*` oder `plugins`) — direkt einsetzbar in
SchreibmaschinePY, Kochmaschine und einem eigenständigen TaxoLang-Editor.

### Klassen

#### `class TaxoCardReference` *(dataclass)* *(Z. 52)*

Leichtgewichtige Referenz auf einen vorhandenen Zettel (für `parent:` & `@`-Hilfe).

- **Felder:** `card_id: str`, `title: str`, `kind: str`
- **`display_label(self) -> str`**

#### `class TaxoProfileSchema` *(dataclass)* *(Z. 66)*

Geparstes TaxoLang-`.profile.toml`-Schema für die Formular-Generierung.

- **Felder:** `name: str`, `description: str`, `hierarchy_field: str`, `multi_parent_field: str`, `kind_field: str`, `allowed_kinds: list[str]`, `required_fields: list[str]`, `optional_fields: list[str]`, `alias_qualifiers: list[str]`, `recommended_traits: list[str]`
- **`default_notizkasten(cls) -> TaxoProfileSchema`**
- **`from_toml_text(cls, toml_text: str) -> TaxoProfileSchema`**
- **`from_toml_file(cls, path: Path) -> TaxoProfileSchema`**

#### `class TaxoCardDocument` *(dataclass)* *(Z. 154)*

Verlustfreie Repräsentation eines `.taxo`-Zettels (Frontmatter + Fließtext).

- **Felder:** `meta: dict[str, Any]`, `body: str`, `yaml_error: str | None`, `raw_fallback: str`
- **`parse(cls, raw_text: str) -> TaxoCardDocument`**
- **`to_text(self) -> str`**

#### `class _SigilPlainTextEdit(QPlainTextEdit)` *(Z. 233)*

Fließtextfeld mit unaufdringlicher `@`- und `#`-Vervollständigung.

- **`__init__(self, parent: QWidget | None = None) -> None`**
- **`set_completion_sources(self, entities: list[str], traits: list[str]) -> None`**
- **`keyPressEvent(self, event: QKeyEvent) -> None`**

#### `class TaxoCardEditor(QWidget)` *(Z. 331)*

Profilgesteuerter Zettel-Editor mit dynamischem Formular, einklappbaren
Optionalfeldern, `+ Feld`, Sigil-Hilfe und verlustfreiem Rohtext-Umschalter.

- **`__init__(self, profile: TaxoProfileSchema | None = None, parent: QWidget | None = None) -> None`**
- **`set_profile(self, schema: TaxoProfileSchema) -> None`**
- **`set_known_cards(self, cards: list[TaxoCardReference]) -> None`**
- **`load_text(self, raw_text: str, *, card_id: str = '') -> None`**
  > Lädt einen `.taxo`-Quelltext ohne Signal-Schleifen in den Editor.
- **`to_text(self) -> str`**
  > Liefert den aktuellen, konsistenten `.taxo`-Quelltext.
- **`mode(self) -> str`**
- **`is_dirty(self) -> bool`**
- **`mark_clean(self) -> None`**
- **`set_mode(self, mode: str) -> bool`**
  > Wechselt verlustfrei zwischen `'form'` und `'raw'`.
- **`add_custom_field(self, field_name: str, initial_value: str = '') -> bool`**
  > Fügt ein freies YAML-Feld dem Formular hinzu (programmatisch oder via `+ Feld`).
- **`showEvent(self, event) -> None`**
- **`_adjust_splitter_for_meta(self) -> None`**
  > Passt den vertikalen Splitter automatisch an die echte Formularhöhe an:
  > Eingeklappt ohne Scrollbar, aufgeklappt großzügig (und jederzeit frei ziehbar).
- **`_sync_form_to_doc(self) -> None`**
  > Überträgt Formular-Werte verlustfrei zurück in `self._doc`.

---

## `ui/timeline_dialog.py`

### Klassen

#### `class TimelineDialog(QDialog)` *(Z. 31)*

Arbeitsfenster für die Projekt-Zeitschiene (Liste + Spuren-Matrix + Kapitelsprung + BibTeX-Auswahl).

- **`__init__(self, project_root: Path, chapters: list[str] | None = None, lexicon_terms: list[str] | None = None, parent = None)`**

---

## `ui/tools_panel.py`

### Klassen

#### `class ToolsPanel(QWidget)` *(Z. 19)*

Rechter Tab 'Schreiben': Reiner Werkzeugkasten für Djot-Formatierung, Blöcke, Sprache & Glyphen.

- **`__init__(self, parent = None)`**
- **`update_active_context(self, spans: list) -> None`**
  > Spiegelt die am Cursor aktiven Djot-Spans live auf die Format-Buttons wider.
- **`set_language_tags(self, tags: list[str])`**
- **`apply_theme(self, theme: Theme)`**

---

## `ui/typst_params_widget.py`

Wiederverwendbares Qt-Formular-Widget für Typst-`@param`-Vorlagenfelder (`ui/typst_params_widget.py`).

Vollständig entkoppelt von Buch- und Projektlogik — direkt wiederverwendbar in
SchreibmaschinePY, Kochmaschine (Etiketten-/Rezeptdruck) und TaxoLang-Editor (Steckbriefe).

API (Spec 004, AP 2):
- `load_template(path_or_source, *, metadata=None, initial_values=None) -> list[TypstParam]`
- `get_values() -> dict[str, str]`
- `set_values(values: dict[str, Any]) -> None`
- `reset_defaults(*, metadata=None) -> None`
- `has_params() -> bool`
- Signal `valuesChanged(dict)`

### Klassen

#### `class TypstParamsWidget(QWidget)` *(Z. 42)*

Generiert aus Typst-`@param`-Kommentaren automatisch ein gruppiertes Qt-Formular.

- **`__init__(self, parent: QWidget | None = None)`**
- **`params(self) -> list[TypstParam]`**
- **`param_widgets(self) -> dict[str, tuple[TypstParam, QWidget]]`**
- **`has_params(self) -> bool`**
- **`clear(self) -> None`**
- **`load_template(self, path_or_source: Path | str, *, metadata: dict[str, str] | None = None, initial_values: dict[str, Any] | None = None) -> list[TypstParam]`**
  > Lädt `@param`-Felder aus einer `.typ`-Datei oder direktem Typst-Quelltext.
- **`read_widget_value(param: TypstParam, widget: QWidget) -> str`**
- **`get_values(self) -> dict[str, str]`**
  > Liefert alle Parameterwerte als Typst-`sys.inputs`-taugliches `dict[str, str]`.
- **`set_values(self, values: dict[str, Any]) -> None`**
  > Setzt Parameterwerte programmatisch ohne mehrfache Signal-Schleifen.
- **`reset_defaults(self, *, metadata: dict[str, str] | None = None) -> None`**
  > Setzt alle geladenen Felder auf ihre Standard-/Metadaten-Werte zurück.

---

## `ui/view_panel.py`

### Klassen

#### `class ViewPanel(QWidget)` *(Z. 22)*

Rechter Tab 'Ansicht': Mechanik, Zoom, Theme, Schreibhilfen & App-Steuerung.

- **`__init__(self, parent = None)`**
- **`update_ambience_state(self, theme: Theme, *, atmosphere_enabled: bool, office_mode: bool = False) -> None`**
  > Aktualisiert Sichtbarkeit & Hinweis der Ambience-Steuerung passend zum Theme und Modus.
- **`apply_theme(self, theme: Theme)`**
