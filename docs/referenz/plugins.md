# Code-Referenz: Plugins (`plugins/`)

> **Version:** `v5.1.0.0` | **Module:** 15 | [← Zurück zum Index](../CODE_REFERENZ.md)

Dynamisch geladene Erweiterungen nach Plugin-API v2.1.

## Plugin-Übersicht (`PLUGIN_META`)

| Datei | Name | Version | Kategorie | Modi | Beschreibung |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `bib_editor.py` | BibTeX-Editor | `1.0` | Sonstiges | `alle` | Bearbeitet bestehende Einträge in literatur.bib verlustfrei (inkl. Kurztitel, Verlag, Ort und schnellem Entfernen von URLs). |
| `bilder.py` | Bilder & Bildlayouts | `2.0` | Quellen & Medien | `alle` | Einzelbilder, 2er–6er-Bildreihen (::: bildreihe) und textumflossene Bilder (::: umfluss) mit Vorschau, automatischer Kopie in bilder/ und Schnellzugriff im Schreiben-Panel – nutzbar in allen Vorlagen (Buch, Artikel, Brief, Jahrbuch, HTML/ePub). |
| `blindtext.py` | Blindtext-Generator | `1.0.0` | Sonstiges | `alle` | Erzeugt mehrsprachigen Blindtext (Deutsch, Englisch, Pseudo-Latein) inkl. Djot-Format-Mix, export-sicherem Platzhalterbild und BibTeX-Zitaten. |
| `daisy_wheel.py` | Typenrad / Daisy Wheel | `2.0` | Optik & UI | `alle` | Realistisches rotierendes Typenrad (Hell-/Dunkel-Grafik mit Vektor-Fallback) inkl. 80er-Büro-Theme & Ansicht-Schalter. |
| `feinsatz.py` | Feinsatz & Typografie | `1.2` | Lektorat | `alle` | Feintypografie direkt im Schreiben-Panel & per Djot-Syntax: Sperrsatz, Versalien, Kapitälchen, Umbruchschutz, kein Einzug, Ausrichtung (links/zentriert/rechts), Vers-/Gedichtblöcke, Leerzeilen, Seitenumbruch, geschützte Leerzeichen, weiches Trennzeichen und Umschalter für den ruhigen Highlighter. |
| `fuellwoerter.py` | Stilprüfung (Füllwörter & Wiederholungen) | `1.0` | Sonstiges | `alle` | Findet Füllwörter, nahe Wortwiederholungen und doppelte Satzanfänge. |
| `handbuch.py` | Programm-Handbuch | `1.0` | Werkzeuge | `alle` | Erzeugt ein immer aktuelles Benutzerhandbuch als Djot-Datei (.dj) oder direkt als druckfertiges DIN-A4-PDF – inklusive Live-Übersicht aller Befehle, Tastenkürzel, aktiven Plugins, Themes, Vorlagen und Wörterbücher. |
| `jahrbuch.py` | Jahrbuch & Sammelband | `1.3` | Werkzeuge | `publication` | Beitragsköpfe (::: beitrag), Korrespondenzanschrift, Impressum-/Infoblöcke, Reihen-Einstellungen (projekt.yaml) und LaTeX-Import (.tex -> .dj) für Jahrbücher und Sammelbände. (Bildreihen & Umfluss liegen jetzt in Bilder & Bildlayouts.) |
| `komma_lektorat.py` | Komma- & Satzanfang-Hinweise (80/20) | `1.0` | Lektorat | `alle` | Pragmatische 80/20-Hinweise (⚠) für fehlende Kommas vor eindeutigen Konjunktionen und Infinitivgruppen (um/ohne/statt … zu) sowie Kleinschreibung am Satzanfang — 100 % offline und ohne stille Automatik. |
| `mikrotypografie.py` | Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate) | `1.2` | Sonstiges | `alle` | Setzt feste/schmale geschützte Leerzeichen, Bis-/Gedankenstriche, Auslassungs-Ellipsen und prüft Anführungszeichen nach Voreinstellung. |
| `openthesaurus.py` | OpenThesaurus (Synonyme) | `1.1` | Sonstiges | `alle` | Offline-Synonymwörterbuch über assets/dicts/openthesaurus.txt mit Kontextmenü und schwebendem Synonym-Fenster. |
| `schreibtisch_deko.py` | Schreibtisch- & Papier-Deko | `1.0` | Optik & UI | `publication` | Atmosphärische Schreibtisch- und Papier-Details mit 60-FPS-Caching: Kreatives Chaos (Stufe 0–3, deterministischer Seed), 4-Ecken- & eigene PNG-Requisiten, Lampen-Lichtkegel, Sci-Fi-Scanlines, Papier-Vignette, Akten-Lochung, Korrekturrand, Mikrodots-Punktraster, Blattstapel-Kante und dezente Stempel/Wasserzeichen. |
| `shortcut_drawer.py` | Shortcut-Spickzettel (Overlay) | `1.0` | Optik & UI | `alle` | Schnelles Shortcut-Overlay (Umschalt+F1) mit allen aktiven Kern- und Plugin-Kürzeln als Tastenkappen, Live-Suchfilter, direkter Ausführung per Klick und Pin-Modus. |
| `theme_editor.py` | Theme-Studio | `1.0` | Optik & UI | `publication` | Grafischer Live-Editor für eigene Themes: Farben mit WCAG-Kontrast-Ampel, Papier- & Schreibtisch-Texturen, Vollbild-Schreibtisch, Lineal-, Typenhebel- & Chassis-Auswahl mit Vorschau, Schriftart, Sound-Probehören, JSON-Import/-Export und direkte Projekt-Theme-Zuweisung. |
| `url_to_bib.py` | URL to Bib | `1.3` | Sonstiges | `alle` | Lädt Buch- & Web-Metadaten (DNB, OpenLibrary, Google Books mit HTML-Fallback, Amazon/ISBN, Zeno.org & Webseiten) und legt BibTeX-Einträge in literatur.bib an. |

## Inhaltsverzeichnis

- [`plugins/bib_editor.py`](#pluginsbib-editorpy) (858 Z.) — BibTeX-Editor
- [`plugins/bilder.py`](#pluginsbilderpy) (1230 Z.) — Bilder & Bildlayouts
- [`plugins/blindtext.py`](#pluginsblindtextpy) (963 Z.) — Blindtext-Generator
- [`plugins/daisy_wheel.py`](#pluginsdaisy-wheelpy) (291 Z.) — Typenrad / Daisy Wheel
- [`plugins/feinsatz.py`](#pluginsfeinsatzpy) (1236 Z.) — Feinsatz & Typografie
- [`plugins/fuellwoerter.py`](#pluginsfuellwoerterpy) (534 Z.) — Stilprüfung (Füllwörter & Wiederholungen)
- [`plugins/handbuch.py`](#pluginshandbuchpy) (968 Z.) — Programm-Handbuch
- [`plugins/jahrbuch.py`](#pluginsjahrbuchpy) (771 Z.) — Jahrbuch & Sammelband
- [`plugins/komma_lektorat.py`](#pluginskomma-lektoratpy) (593 Z.) — Komma- & Satzanfang-Hinweise (80/20)
- [`plugins/mikrotypografie.py`](#pluginsmikrotypografiepy) (730 Z.) — Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate)
- [`plugins/openthesaurus.py`](#pluginsopenthesauruspy) (632 Z.) — OpenThesaurus (Synonyme)
- [`plugins/schreibtisch_deko.py`](#pluginsschreibtisch-dekopy) (1146 Z.) — Schreibtisch- & Papier-Deko
- [`plugins/shortcut_drawer.py`](#pluginsshortcut-drawerpy) (1023 Z.) — Shortcut-Spickzettel (Overlay-Plugin) für SchreibmaschinePY (Plugin-API v2.1).
- [`plugins/theme_editor.py`](#pluginstheme-editorpy) (1334 Z.) — Theme-Studio
- [`plugins/url_to_bib.py`](#pluginsurl-to-bibpy) (960 Z.) — URL to Bib

---

## `plugins/bib_editor.py`

### Klassen

#### `class BibRecord` *(dataclass)* *(Z. 63)*

- **Felder:** `entry_type: str`, `key: str`, `fields: dict[str, str]`, `start: int`, `end: int`

#### `class BibEditorDialog(QDialog)` *(Z. 214)*

Vollständiger Editor zum Durchsuchen, Bearbeiten, Bereinigen und Löschen von literatur.bib-Einträgen.

- **`__init__(self, bib_path: Path | None, parent = None, theme: Theme | None = None) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`_find_entry_end(text: str, open_brace_pos: int) -> int`** *(Z. 71)*
  > Findet die schließende '}' eines BibTeX-Eintrags unter Berücksichtigung von Verschachtelung & Quotes.
- **`_parse_fields_preserving_braces(body: str) -> dict[str, str]`** *(Z. 92)*
  > Parst BibTeX-Felder und entfernt nur die äußeren Begrenzer ({...} oder "...").
- **`load_bib_records(bib_path: Path) -> list[BibRecord]`** *(Z. 154)*
  > Liest alle BibTeX-Einträge inklusive ihrer exakten Zeichen-Offsets in der Datei.
- **`format_bib_record(entry_type: str, key: str, fields: dict[str, str]) -> str`** *(Z. 183)*
  > Formatiert einen BibTeX-Eintrag sauber mit stabiler Feldreihenfolge.
- **`register(ctx) -> None`** *(Z. 843)*

---

## `plugins/bilder.py`

### Klassen

#### `class ImageInsertDialog(QDialog)` *(Z. 354)*

Komfortabler Dialog für Einzelbilder, Bildreihen (::: bildreihe) und Textumfluss (::: umfluss).

- **`__init__(self, ctx, initial_text: str = '', initial_tab: int = 0, parent = None)`**

### Funktionen

- **`_typst_str(val: str) -> str`** *(Z. 121)*
  > Escaped einen Python-String sicher für Typst-Anführungszeichen.
- **`_typst_markup(val: str) -> str`** *(Z. 131)*
  > Bereitet Text (inkl. '\'-Zeilenumbrüchen) für Typst-Markup-Blöcke [...] vor.
- **`preprocess_bilder_djot(djot_text: str, options: Any = None) -> str`** *(Z. 284)*
  > Wandelt ::: bildreihe und ::: umfluss vor Pandoc in Typst (PDF) oder HTML/ePub-Djot um.
- **`_slugify_filename(name: str) -> str`** *(Z. 298)*
  > Bereinigt Dateinamen für problemlose Djot-/Pandoc-/Typst-Pfade.
- **`_resolve_base_dir(ctx) -> tuple[Path | None, str]`** *(Z. 321)*
  > Ermittelt das Projektverzeichnis (oder den Ordner der aktuellen Datei).
- **`_list_project_images(images_dir: Path | None) -> list[tuple[str, Path]]`** *(Z. 336)*
  > Listet alle Bilder in bilder/ inkl. Unterordnern als (Anzeigepfad, Path).
- **`_mount_tools_panel_section(ctx, open_cb) -> QWidget | None`** *(Z. 1045)*
  > Hängt einen sauberen 'Bilder'-Abschnitt (3 Buttons) direkt unter 'Tabelle…' im Schreiben-Panel ein.
- **`register(ctx)`** *(Z. 1117)*
  > Einstiegspunkt des erweiterten Bild-Plugins.

---

## `plugins/blindtext.py`

### Klassen

#### `class BlindtextDialog(QDialog)` *(Z. 561)*

- **`__init__(self, ctx, parent = None)`**

### Funktionen

- **`_resolve_base_dir(ctx) -> Path | None`** *(Z. 155)*
  > Ermittelt den Projektordner oder Ordner der aktuellen Datei.
- **`_resolve_bib_path(ctx, base_dir: Path | None) -> Path | None`** *(Z. 171)*
  > Ermittelt den Pfad zur literatur.bib, falls bekannt oder im Projekt vorhanden.
- **`_ensure_demo_bib_entry(bib_path: Path) -> str`** *(Z. 203)*
  > Legt bei Bedarf einen sauberen Demo-Eintrag @blindtext2026 an.
- **`_generate_placeholder_image(base_dir: Path, filename: str = 'blindtext_platzhalter.png') -> Path`** *(Z. 237)*
  > Erzeugt eine dezente 800x450-Platzhaltergrafik im warmen Papier-Look.
- **`_decorate_inline(paragraph: str, lang: str) -> str`** *(Z. 354)*
  > Streut Djot-Inline-Formatierungen sauber in einen Absatz ein.
- **`generate_blindtext(cfg: dict, *, bib_key: str | None = None, image_rel_path: str | None = None, seed: int = 42) -> str`** *(Z. 371)*
- **`_register_action_safe(ctx, label: str, callback: Callable[[], None], shortcut: str = '')`** *(Z. 925)*
  > Bindet das Plugin robust an die vorhandene PluginContext-API.
- **`register(ctx)`** *(Z. 945)*

---

## `plugins/daisy_wheel.py`

### Funktionen

- **`_get_wheel_pixmap(is_dark: bool) -> QPixmap | None`** *(Z. 26)*
  > Lädt und cached das passende freigestellte Typenrad-PNG (hell für dunkle, dunkel für helle Themes).
- **`_draw_daisy_wheel(painter: QPainter, strike, progress: float, extend: float, impact: float, alpha: float, overlay) -> None`** *(Z. 42)*
  > 60-FPS-Zeichenroutine für das rotierende Typenrad unter der Schreiblinie.
- **`register(ctx) -> None`** *(Z. 184)*
  > Registriert den Daisy-Wheel-Renderer, das 80er-Theme, den Befehl und den Panel-Button.

---

## `plugins/feinsatz.py`

### Klassen

#### `class _FeinsatzConfigDialog(QDialog)` *(Z. 731)*

- **`__init__(self, ctx, parent = None)`**

### Funktionen

- **`toggle_inline_class_in_text(full_text: str, sel_start: int, sel_end: int, css_class: str) -> tuple[int, int, str, int, int]`** *(Z. 304)*
  > Reine Logik zum Ein-/Auswickeln von [...]{.<css_class>}.
  > Liefert (replace_start, replace_end, new_text, new_cursor_start, new_cursor_end).
- **`_insert_empty_div(ctx, css_class: str, label: str) -> None`** *(Z. 476)*
  > Fügt einen freistehenden Struktur-Div (z. B. ::: leerzeile) sauber zwischen Absätzen ein.
  >
  > Ist Text markiert, wird er nicht überschrieben — der Block rutscht stattdessen
  > DAU-sicher direkt unter den markierten Absatz.
- **`_attach_tools_panel_section(ctx, on_insert_shy, on_insert_nbsp, on_insert_nnbsp, on_toggle_shy, on_toggle_quiet, on_open_settings)`** *(Z. 519)*
  > Hängt einen einklappbaren Feinsatz-Block direkt in ui/tools_panel.py ein.
- **`register(ctx) -> None`** *(Z. 895)*

---

## `plugins/fuellwoerter.py`

### Klassen

#### `class StyleHit` *(dataclass)* *(Z. 95)*

- **Felder:** `word: str`, `start: int`, `length: int`, `line: int`, `info: str`

#### `class StyleCheckDialog(QDialog)` *(Z. 220)*

Schwebendes, nicht-modales Werkzeugfenster für die Stilprüfung.

- **`__init__(self, ctx)`**
- **`run_analysis(self)`**
- **`closeEvent(self, event)`**

### Funktionen

- **`_mask_djot(text: str) -> str`** *(Z. 103)*
  > Ersetzt Djot-Syntaxbereiche durch Leerzeichen gleicher Länge (Offsets bleiben exakt).
- **`find_fillers(text: str, filler_words: list[str]) -> list[StyleHit]`** *(Z. 118)*
- **`find_repetitions(text: str, window_size: int = 30, min_word_len: int = 4, stop_words: list[str] | None = None) -> list[StyleHit]`** *(Z. 141)*
- **`find_sentence_starts(text: str, min_streak: int = 2) -> list[StyleHit]`** *(Z. 173)*
- **`_attach_panel_button(ctx, on_open)`** *(Z. 466)*
  > Hängt einen dezenten Öffnen-Button unten ins Lektorat-Panel (ohne Duplikate beim Neuladen).
- **`register(ctx)`** *(Z. 490)*

---

## `plugins/handbuch.py`

### Klassen

#### `class _HandbuchDialog(QDialog)` *(Z. 696)*

- **`__init__(self, ctx, parent = None)`**

### Funktionen

- **`_djot_cell(text: Any) -> str`** *(Z. 51)*
  > Bereinigt Text sicher für Djot-Tabellenzellen.
- **`_collect_system_snapshot(ctx) -> dict[str, Any]`** *(Z. 82)*
  > Liest Plugins, Befehle, Themes, Vorlagen, Wörterbücher und CSL-Stile live aus.
- **`build_handbook_djot(snapshot: dict[str, Any], opts: dict[str, Any]) -> str`** *(Z. 161)*
  > Erzeugt das komplette Benutzerhandbuch als sauberen Djot-Text.
- **`book_templates_sorted(book_tpls: list[Path]) -> list[Path]`** *(Z. 553)*
  > Sortiert Buch-/Dokumentvorlagen (A4-Artikel, Buchdruck, Jahrbuch zuerst).
- **`register(ctx) -> None`** *(Z. 931)*

---

## `plugins/jahrbuch.py`

### Klassen

#### `class _JahrbuchConfigDialog(QDialog)` *(Z. 253)*

- **`__init__(self, cfg: dict[str, Any], project_root: Path | None, parent = None)`**
- **`values(self) -> dict[str, Any]`**

#### `class _BeitragDialog(QDialog)` *(Z. 387)*

- **`__init__(self, parent = None)`**
- **`build_djot(self) -> str`**

### Funktionen

- **`_typst_str(val: str) -> str`** *(Z. 51)*
  > Escaped einen Python-String sicher für Typst-Anführungszeichen.
- **`_typst_markup(val: str) -> str`** *(Z. 61)*
  > Bereitet Text für Typst-Markup-Blöcke [...] vor.
- **`_is_jahrbuch_template(options: Any) -> bool`** *(Z. 73)*
  > True, wenn explizit eine Jahrbuch- oder Mitteilungen-Typst-Vorlage gewählt ist.
- **`_parse_autor_sort_lines(body: str) -> tuple[bool, list[str]]`** *(Z. 119)*
  > Liest alle autor_sort-Zeilen aus einem ::: beitrag-Block.
- **`preprocess_jahrbuch_djot(djot_text: str, options: Any = None) -> str`** *(Z. 231)*
  > Wandelt Jahrbuch-Container vor Pandoc in Typst (PDF) oder Standard-Djot (ePub/HTML/ODT) um.
- **`_split_caption_quelle(raw: str) -> tuple[str, str]`** *(Z. 457)*
  > Trennt Bildunterschrift und {\scriptsize Quelle: ...} aus LaTeX-Captions.
- **`register(ctx) -> None`** *(Z. 626)*

---

## `plugins/komma_lektorat.py`

### Klassen

#### `class CommaHint` *(dataclass)* *(Z. 138)*

Ein einzelner Lektorats-Hinweis (⚠) mit exakten Zeichen-Offsets.

- **Felder:** `rule_id: str`, `category: str`, `start: int`, `end: int`, `original: str`, `replacement: str`, `line: int`, `reason: str`, `context: str`
- **`fingerprint(self) -> tuple[str, int, str]`**
  > Schlüssel zum Ignorieren eines Hinweises innerhalb der aktuellen Sitzung.

#### `class KommaLektoratDialog(QDialog)` *(Z. 344)*

Nicht-modaler Lektorats-Dialog für 80/20-Komma- & Satzanfang-Hinweise (⚠).

- **`__init__(self, ctx, parent = None)`**
- **`run_analysis(self) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`mask_protected_ranges(text: str) -> str`** *(Z. 157)*
  > Ersetzt geschützte Djot-Bereiche längentreu durch \x00 (Zeilenumbrüche bleiben erhalten).
- **`analyze_text(text: str, config: dict[str, Any] | None = None) -> list[CommaHint]`** *(Z. 306)*
  > Prüft Djot-Text rein offline auf 80/20-Komma- und Satzanfang-Hinweise.
  > Geschützte Djot-Bereiche bleiben vollständig unangetastet.
- **`register(ctx) -> None`** *(Z. 552)*

---

## `plugins/mikrotypografie.py`

### Klassen

#### `class TypoSuggestion` *(dataclass)* *(Z. 114)*

- **Felder:** `category: str`, `start: int`, `end: int`, `original: str`, `replacement: str`, `line: int`, `fixable: bool`, `note: str`

#### `class MicroTypographyDialog(QDialog)` *(Z. 362)*

Schwebendes Werkzeugfenster für Mikrotypografie & Sonderzeichen-Anzeige.

- **`__init__(self, ctx)`**
- **`run_analysis(self)`**
- **`closeEvent(self, event)`**

### Funktionen

- **`_mask_protected(text: str) -> str`** *(Z. 125)*
  > Ersetzt geschützte Bereiche durch '#' gleicher Länge (Offsets bleiben exakt).
- **`_visualize(s: str) -> str`** *(Z. 140)*
  > Macht unsichtbare Leerzeichen in der Vorschau-Liste lesbar.
- **`_resolve_typography_profile(ctx, profile_key: str) -> TypographyProfile`** *(Z. 157)*
  > Ermittelt das Ziel-Profil für Anführungszeichen (explizit oder aus Projekt-Voreinstellung).
- **`_check_quotes(text: str, masked: str, profile: TypographyProfile, add_fn, add_warning_fn) -> None`** *(Z. 181)*
  > Prüft doppelte und paarige einfache Anführungszeichen absatzweise gegen das Ziel-Profil.
- **`analyze_microtypography(text: str, cfg: dict, quote_profile: TypographyProfile | None = None) -> list[TypoSuggestion]`** *(Z. 224)*
- **`find_existing_special_spaces(text: str) -> list[tuple[int, int]]`** *(Z. 342)*
- **`find_existing_dashes(text: str) -> list[tuple[int, int]]`** *(Z. 346)*
- **`find_existing_quotes(text: str) -> list[tuple[int, int]]`** *(Z. 350)*
- **`_get_raw_editor_text(ctx) -> str`** *(Z. 354)*
  > Liest den Editor-Text inkl. \u00A0 (Qt's toPlainText() wandelt NBSP sonst in ' ' um).
- **`_attach_panel_button(ctx, on_open)`** *(Z. 652)*
  > Hängt einen dezenten Öffnen-Button unten ins Lektorat-Panel (ohne Duplikate beim Neuladen).
- **`register(ctx)`** *(Z. 679)*

---

## `plugins/openthesaurus.py`

### Klassen

#### `class LocalThesaurus` *(Z. 50)*

Lädt openthesaurus.txt einmalig (Lazy Loading) und indexiert alle Synsets.

- **`__init__(self) -> None`**
- **`find_dict_path(self) -> Path | None`**
- **`ensure_loaded(self) -> bool`**
- **`lookup(self, word: str, max_groups: int | None = 4, max_per_group: int | None = 8) -> tuple[list[list[tuple[str, str]]], int]`**
  > Liefert (Bedeutungsgruppen, Gesamtanzahl der Gruppen) ohne das gesuchte Wort selbst.

#### `class ThesaurusDialog(QDialog)` *(Z. 207)*

Schwebendes, nicht-modales Synonym-Fenster mit Suche, Verlauf und Cursor-Folgen.

- **`__init__(self, ctx) -> None`**
- **`load_from_cursor(self) -> None`**
- **`open_for_word(self, word: str, target_cursor: QTextCursor | None = None, record_history: bool = False) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`_clean_term(raw: str) -> str`** *(Z. 33)*
  > Entfernt Zusätze wie (ugs.) oder [fachspr.] für sauberes Einfügen.
- **`_match_case(original: str, replacement: str) -> str`** *(Z. 39)*
  > Passt die Groß-/Kleinschreibung des Synonyms an das Ausgangswort an.
- **`_extract_word_and_cursor(editor) -> tuple[str, QTextCursor | None]`** *(Z. 145)*
  > Ermittelt das markierte Wort oder das Wort unter dem Cursor samt passendem QTextCursor.
- **`_replace_with_synonym(editor, target_cursor: QTextCursor, original_word: str, synonym: str) -> tuple[QTextCursor, str]`** *(Z. 166)*
  > Ersetzt den Bereich von target_cursor und liefert den neuen Cursor-Bereich + eingesetztes Wort.
- **`register(ctx) -> None`** *(Z. 502)*
  > Einstiegspunkt des OpenThesaurus-Plugins.

---

## `plugins/schreibtisch_deko.py`

### Klassen

#### `class _DeskDecoEngine` *(Z. 155)*

Hält gecachte Ebenen (60 FPS) und rendert Schreibtisch- und Papier-Deko deterministisch.

- **`__init__(self, ctx)`**
- **`invalidate_cache(self) -> None`**
- **`clear_all_caches(self) -> None`**
- **`update_config(self, new_cfg: dict[str, Any], *, persist: bool = True) -> None`**
- **`reshuffle(self) -> int`**
- **`render_desk(self, painter: QPainter, info: dict[str, Any]) -> None`**
- **`_draw_under_sheet(painter: QPainter, side: str, paper_left: float, right_edge: float, y: float, rng: random.Random, dark_desk: bool) -> None`**
  > Halb unter dem Hauptblatt hervorschauende Karteikarte / Unterlage.
- **`_draw_postit(painter: QPainter, side: str, margin: float, right_edge: float, y: float, rng: random.Random, dark_desk: bool, theme_key: str) -> None`**
  > Leicht schräge Haftnotiz mit weichem Schatten und angedeuteten Notizzeilen.
- **`_draw_coffee_ring(painter: QPainter, side: str, margin: float, right_edge: float, y: float, rng: random.Random, dark_desk: bool) -> None`**
  > Dezenter, realistischer Kaffeetassen-Ring auf dem Schreibtisch.
- **`_draw_paperclip(painter: QPainter, side: str, margin: float, right_edge: float, y: float, rng: random.Random, dark_desk: bool) -> None`**
  > Kleine metallische Büroklammer mit Schlagschatten.
- **`_draw_pencil_marks(painter: QPainter, side: str, margin: float, right_edge: float, y: float, rng: random.Random, dark_desk: bool, theme: Any) -> None`**
  > Dezenter Korrekturstift / Randstrich-Satz auf dem Schreibtisch.
- **`render_paper(self, painter: QPainter, info: dict[str, Any]) -> None`**

#### `class DeskDecoDialog(QDialog)` *(Z. 838)*

Nicht-modaler, theme-fähiger Live-Konfigurationsdialog für Schreibtisch- & Papier-Deko.

- **`__init__(self, engine: _DeskDecoEngine, parent = None)`**
- **`apply_theme(self, theme: Any) -> None`**

### Funktionen

- **`normalize_deco_config(raw: dict[str, Any] | None) -> dict[str, Any]`** *(Z. 74)*
- **`_collect_custom_deco_pngs(theme_key: str = '') -> list[Path]`** *(Z. 125)*
  > Sammelt optionale freigestellte PNG-Requisiten aus Benutzer- & App-Deko-Ordnern.
  > 4-Ecken-Rahmen (*_tl/_tr/_bl/_br.png) werden ausgefiltert; themenspezifische Requisiten
  > (prop_<theme>_*.png) werden bevorzugt dem jeweiligen Theme zugeordnet.
- **`register(ctx) -> None`** *(Z. 1092)*

---

## `plugins/shortcut_drawer.py`

Shortcut-Spickzettel (Overlay-Plugin) für SchreibmaschinePY (Plugin-API v2.1).

Blendet per Umschalt+F1 (oder Statusleisten-Button) ein zentriertes, themenadaptives
Overlay mit allen aktuellen Kern- und Plugin-Tastenkürzeln als Tastenkappen ein.
- Live-Suchfilter (Titel, Kürzel, Kategorie, Stichwörter)
- Direkte Ausführung per Klick (oder Enter auf den ersten Treffer)
- Pin-Modus (📌) zum dauerhaften Offenlassen während des Schreibens
- 100 % dynamisch aus Kern + aktiven Plugins, sauberes Aufräumen via ctx.on_unload()

### Klassen

#### `class ShortcutEntry` *(dataclass)* *(Z. 80)*

Ein einzelner Eintrag im Shortcut-Spickzettel.

- **Felder:** `title: str`, `shortcut: str`, `tokens: list[str]`, `category: str`, `source: str`, `keywords: str`, `callback: Callable[[], Any] | None`

#### `class _ShortcutRowButton(QPushButton)` *(Z. 399)*

Klickbare Spickzettel-Zeile: links Befehlsname, rechts edle Tastenkappen-Badges.

- **`__init__(self, entry: ShortcutEntry, on_trigger: Callable[[ShortcutEntry], None], parent = None)`**

#### `class _HostResizeWatcher(QObject)` *(Z. 443)*

Beobachtet Größenänderungen am Hauptfenster/Host, damit die angepinnte Schublade am Blattrand bleibt.

- **`__init__(self, on_resize: Callable[[], None], parent = None)`**
- **`eventFilter(self, obj: QObject, event: QEvent) -> bool`**

#### `class ShortcutOverlayDialog(QWidget)` *(Z. 456)*

Shortcut-Overlay: zentriertes Popup (ungepinnt) oder halbtransparente linke Schublade bis zum Blattrand (angepinnt).

- **`__init__(self, ctx: Any, parent = None)`**
- **`_get_area_widget(self) -> QWidget | None`**
  > Referenzfläche für die Geometrie (centralWidget / Splitter) — wird NICHT als Parent genutzt!
- **`compute_pinned_geometry(self) -> tuple[int, int, int, int]`**
  > Berechnet (x, y, w, h) in MainWindow-Koordinaten links über dem Panel exakt bis zum Blattrand.
- **`reposition_pinned(self) -> None`**
  > Positioniert die angepinnte Schublade exakt links bis zum Blattrand.
- **`apply_theme(self, theme: Any) -> None`**
- **`refresh_entries(self) -> None`**
  > Lädt alle aktuellen Kern- & Plugin-Befehle neu und aktualisiert die Ansicht.
- **`popup_centered(self) -> None`**
  > Aktualisiert alle Kürzel, positioniert Overlay/Schublade passend und fokussiert die Suche.
- **`cleanup(self) -> None`**
  > Entfernt Event-Filter und schließt das Widget sauber.
- **`keyPressEvent(self, event: QKeyEvent) -> None`**

### Funktionen

- **`normalize_shortcut_tokens(raw: str) -> list[str]`** *(Z. 92)*
  > Zerlegt einen Shortcut-String (z. B. 'Ctrl+Shift+T' oder 'Strg++') in saubere Tastenkappen.
- **`format_shortcut_display(raw: str) -> str`** *(Z. 122)*
  > Liefert eine einheitlich normalisierte Textdarstellung (z. B. 'Strg+Umschalt+T').
- **`categorize_entry(title: str, shortcut: str, source: str, keywords: str) -> str`** *(Z. 128)*
  > Ordnet einen Befehl sauber in eine der 5 Spickzettel-Rubriken ein.
- **`_extra_editor_entries(ctx: Any) -> list[ShortcutEntry]`** *(Z. 190)*
  > Ergänzt direkte Editor- & Hauptfenster-Shortcuts, die nicht in get_core_commands() stehen.
- **`collect_shortcut_entries(ctx: Any, *, include_without_shortcut: bool = False) -> list[ShortcutEntry]`** *(Z. 280)*
  > Sammelt live alle Kern-, Editor- und Plugin-Befehle inkl. Callbacks und Tastenkappen.
- **`filter_shortcut_entries(entries: list[ShortcutEntry], query: str) -> list[ShortcutEntry]`** *(Z. 382)*
  > Filtert Shortcut-Einträge case-insensitiv über alle Wörter der Suchanfrage.
- **`register(ctx: Any) -> None`** *(Z. 969)*
  > Registriert das Shortcut-Spickzettel-Overlay samt Statusleisten-Button und on_unload-Hygiene.

---

## `plugins/theme_editor.py`

### Klassen

#### `class ColorSwatchButton(QPushButton)` *(Z. 186)*

Kompakter Farb-Button mit Farbkästchen und Hex-Code; öffnet nativen QColorDialog.

- **`__init__(self, initial_hex: str = '#FFFFFF', allow_empty: bool = False, parent = None)`**
- **`hex_color(self) -> str`**
- **`set_hex_color(self, hex_str: str) -> None`**

#### `class ThemeStudioDialog(QDialog)` *(Z. 236)*

Nicht-modaler 4-Reiter-Live-Editor für SchreibmaschinePY-Themes (Spec 010).

- **`__init__(self, ctx, parent = None)`**
- **`duplicate_working_theme(self, new_name: str) -> Theme`**
  > Legt eine kollisionsfreie Benutzer-Kopie des aktuellen Arbeits-Themes an.
- **`delete_theme_by_key(self, key: str) -> bool`**
  > Löscht ein Benutzer-Theme; fällt bei aktivem Theme sauber auf 'buero' zurück.
- **`import_theme_file(self, src_path: Path | str) -> Theme`**
  > Importiert eine Theme-JSON-Datei defensiv als neues kollisionsfreies Benutzer-Theme.
- **`assign_to_current_project(self) -> bool`**
  > Setzt das aktuelle Theme als Projekt-Theme in projekt.yaml.
- **`preview_sound(self, kind: str) -> tuple[bool, str]`**
  > Spielt den gewählten Tipp- oder Klingelsound sofort ab (auch bei stummem Tippsound).
- **`apply_theme(self, theme: Theme | None) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`evaluate_theme_contrast(theme: Theme) -> dict[str, dict[str, Any]]`** *(Z. 94)*
  > Bewertet die drei zentralen Lesbarkeits-Kontraste eines Themes nach WCAG 2.1:
  >   - text:       paper_bg <-> text_fg       (Ziel >= 4.5)
  >   - spellcheck: paper_bg <-> spellcheck_fg (Ziel >= 3.0)
  >   - editorial:  paper_bg <-> insert_fg & delete_fg (niedrigeres Paar, Ziel >= 3.0)
  > Liefert je Paar {'ratio', 'level' ('green'|'yellow'|'red'), 'target', 'detail'}.
- **`collect_asset_choices(subfolders: tuple[str, ...], exts: frozenset[str], *, include_none: bool = True, none_label: str = '— Keine —', extra_entries: list[tuple[str, str]] | None = None) -> list[tuple[str, str]]`** *(Z. 142)*
  > Sammelt verfügbare Assets aus Benutzer-Theme-Ordner (vorrangig) und assets/.
- **`register(ctx) -> None`** *(Z. 1288)*

---

## `plugins/url_to_bib.py`

### Klassen

#### `class _MetaHTMLParser(HTMLParser)` *(Z. 126)*

Extrahiert Meta-Tags, JSON-LD, <title>, erstes <h1> und Textstücke aus HTML-Dokumenten.

- **`__init__(self) -> None`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None`**
- **`handle_endtag(self, tag: str) -> None`**
- **`handle_data(self, data: str) -> None`**
- **`page_title(self) -> str`**
- **`first_h1(self) -> str`**

#### `class _FetchWorker(QThread)` *(Z. 631)*

- **`__init__(self, raw_input: str) -> None`**
- **`run(self) -> None`**

#### `class UrlToBibDialog(QDialog)` *(Z. 651)*

Dialog zum Abrufen von Buch-/Web-Metadaten per URL oder ISBN und Speichern in literatur.bib.

- **`__init__(self, bib_path, existing_entries: list[dict[str, str]], parent = None) -> None`**

### Funktionen

- **`make_citation_key(author: str, year: str, title: str, existing_keys: set[str]) -> str`** *(Z. 79)*
- **`_extract_title_tag_regex(html_text: str) -> str`** *(Z. 204)*
  > Fallback-Extraktion für <title>…</title> (bevorzugt aus <head>).
- **`_resolve_redirect_url(url: str, timeout: float = 8.0) -> str`** *(Z. 237)*
  > Löst Kurz-URLs (z. B. amzn.eu/d/...) auf ihre Ziel-URL auf.
- **`_fetch_dnb_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None`** *(Z. 261)*
  > Fragt die offene SRU-Schnittstelle der Deutschen Nationalbibliothek (oai_dc) ab.
- **`_fetch_book_by_isbn(isbn: str, source_url: str) -> dict[str, str]`** *(Z. 393)*
  > Kombiniert DNB (deutsch, ohne Rate-Limit), OpenLibrary und Google Books.
- **`resolve_reference(raw_input: str) -> dict[str, str]`** *(Z. 568)*
  > Ermittelt Metadaten aus einer URL oder ISBN und gibt ein normalisiertes Dict zurück.
- **`register(ctx) -> None`** *(Z. 953)*
