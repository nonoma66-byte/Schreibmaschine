# Code-Referenz: Plugins (`plugins/`)

> **Version:** `v5.4.0.0` | **Module:** 22 | [← Zurück zum Index](../CODE_REFERENZ.md)

Dynamisch geladene Erweiterungen nach Plugin-API v2.1.

## Plugin-Übersicht (`PLUGIN_META`)

| Datei | Name | Version | Kategorie | Modi | Beschreibung |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `bib_editor.py` | BibTeX-Editor | `1.0` | Sonstiges | `alle` | Bearbeitet bestehende Einträge in literatur.bib verlustfrei (inkl. Kurztitel, Verlag, Ort und schnellem Entfernen von URLs). |
| `bilder.py` | Bilder & Bildlayouts | `2.1` | Quellen & Medien | `alle` | Einzelbilder, 2er–6er-Bildreihen & Bildraster (::: bildreihe mit Proportional-, Einpassen-, Kachel- und Klassik-Modus) sowie textumflossene Bilder (::: umfluss) mit Vorschau, automatischer Kopie in bilder/ und Schnellzugriff im Schreiben-Panel. |
| `blindtext.py` | Blindtext-Generator | `1.0.0` | Sonstiges | `alle` | Erzeugt mehrsprachigen Blindtext (Deutsch, Englisch, Pseudo-Latein) inkl. Djot-Format-Mix, export-sicherem Platzhalterbild und BibTeX-Zitaten. |
| `daisy_wheel.py` | Typenrad / Daisy Wheel | `2.0` | Optik & UI | `alle` | Realistisches rotierendes Typenrad (Hell-/Dunkel-Grafik mit Vektor-Fallback) inkl. 80er-Büro-Theme & Ansicht-Schalter. |
| `diagramme.py` | Diagramm- & Daten-Werkstatt | `2.0` | Quellen & Medien | `alle` | 100 % offline Mermaid-Diagramme (Flussdiagramme, TaxoLang-Stammbäume, Sequenz, Mindmap, Zeitleiste) sowie Daten-Diagramme aus Zwischenablage, CSV/TSV, Excel (.xlsx) & Calc (.ods) (Säulen, Balken, Linie, Kreis/Donut, XY, Zeitspannen) als gestochen scharfe SVG-Abbildungen für PDF (Typst), HTML, ePub & Word. |
| `diktat_transkription.py` | Offline-Diktat & Transkription (whisper.cpp) | `1.1` | Audio & Sprache | `alle` | 100 % lokale Audio-Transkription & echtes Live-Diktat über whisper.cpp (MIT) — mit warmem whisper-server, barrierearmem großem Untertitel-Overlay, 1-Klick-Modell-Downloader, pausenbasiertem Stückeln, Sprachfilter, Lexikon-Eigennamen-Hilfe und Djot-Unklar-Markern. |
| `druckvorstufe.py` | Druckvorstufe (PDF/X) | `1.0` | Werkzeuge | `alle` | Bereitet Typst- und andere PDFs über externes Ghostscript druckreif für Buch- und Online-Druckereien auf: PDF/X-3:2002, PDF/X-3:2003, PDF/X-1a:2001 & PDF/X-4, CMYK-Konvertierung mit ECI-ICC-Profilen, 100-%-K-Textschwarz, TrimBox/BleedBox, Beschnittzugabe, optionale Schnittmarken, Preflight-Kurzbericht und Export-Dialog-Haken. |
| `feinsatz.py` | Feinsatz & Typografie | `1.2` | Lektorat | `alle` | Feintypografie direkt im Schreiben-Panel & per Djot-Syntax: Sperrsatz, Versalien, Kapitälchen, Umbruchschutz, kein Einzug, Ausrichtung (links/zentriert/rechts), Vers-/Gedichtblöcke, Leerzeilen, Seitenumbruch, geschützte Leerzeichen, weiches Trennzeichen und Umschalter für den ruhigen Highlighter. |
| `format_pruefung.py` | Import-Formatprüfung & Fußnoten | `1.0` | Lektorat | `alle` | Prüft Manuskripte nach .docx/.odt-Import auf Format-Altlasten, nummeriert Fußnoten lückenlos neu (1, 2, 3, …) und überführt Literatur-Fußnoten halbautomatisch nach literatur.bib + [@key]. |
| `formel_werkstatt.py` | Formel-Werkstatt | `1.0` | Werkzeuge | `alle` | Formel-Editor mit Baukasten (Mathematik, Analysis, Matrizen, Griechisch, Physik & Chemie), 100 % offline Live-Vorschau über Typst und nummerierten Gleichungen (::: formel) mit Querverweis-Labels. |
| `fuellwoerter.py` | Stilprüfung (Füllwörter & Wiederholungen) | `1.0` | Sonstiges | `alle` | Findet Füllwörter, nahe Wortwiederholungen und doppelte Satzanfänge. |
| `handbuch.py` | Programm-Handbuch | `1.0` | Werkzeuge | `alle` | Erzeugt ein immer aktuelles Benutzerhandbuch als Djot-Datei (.dj) oder direkt als druckfertiges DIN-A4-PDF – inklusive Live-Übersicht aller Befehle, Tastenkürzel, aktiven Plugins, Themes, Vorlagen und Wörterbücher. |
| `jahrbuch.py` | Jahrbuch & Sammelband | `1.3` | Werkzeuge | `publication` | Beitragsköpfe (::: beitrag), Korrespondenzanschrift, Impressum-/Infoblöcke, Reihen-Einstellungen (projekt.yaml) und LaTeX-Import (.tex -> .dj) für Jahrbücher und Sammelbände. (Bildreihen & Umfluss liegen jetzt in Bilder & Bildlayouts.) |
| `komma_lektorat.py` | Komma- & Satzanfang-Hinweise (80/20) | `1.0` | Lektorat | `alle` | Pragmatische 80/20-Hinweise (⚠) für fehlende Kommas vor eindeutigen Konjunktionen und Infinitivgruppen (um/ohne/statt … zu) sowie Kleinschreibung am Satzanfang — 100 % offline und ohne stille Automatik. |
| `mikrotypografie.py` | Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate) | `1.2` | Sonstiges | `alle` | Setzt feste/schmale geschützte Leerzeichen, Bis-/Gedankenstriche, Auslassungs-Ellipsen und prüft Anführungszeichen nach Voreinstellung. |
| `openthesaurus.py` | OpenThesaurus (Synonyme) | `1.1` | Sonstiges | `alle` | Offline-Synonymwörterbuch über assets/dicts/openthesaurus.txt mit Kontextmenü und schwebendem Synonym-Fenster. |
| `papier_vorschau.py` | Papier-Lesevorschau | `1.0` | Optik & UI | `alle` | Blitzschnelle, umschaltbare Papier-Lesevorschau (F5) im aktuellen Theme — powered by jotdown (djot_core), mit Reinfassung-/Lektorats-Umschalter, Buch-Serif/Schreibmaschine, Blocksatz, Zoom, Bildern, Tabellen, Fußnoten & BibTeX. |
| `schreibtisch_deko.py` | Schreibtisch- & Papier-Deko | `1.0` | Optik & UI | `publication` | Atmosphärische Schreibtisch- und Papier-Details mit 60-FPS-Caching: Kreatives Chaos (Stufe 0–3, deterministischer Seed), 4-Ecken- & eigene PNG-Requisiten, Lampen-Lichtkegel, Sci-Fi-Scanlines, Papier-Vignette, Akten-Lochung, Korrekturrand, Mikrodots-Punktraster, Blattstapel-Kante und dezente Stempel/Wasserzeichen. |
| `shortcut_drawer.py` | Shortcut-Spickzettel (Overlay) | `1.0` | Optik & UI | `alle` | Schnelles Shortcut-Overlay (Umschalt+F1) mit allen aktiven Kern- und Plugin-Kürzeln als Tastenkappen, Live-Suchfilter, direkter Ausführung per Klick und Pin-Modus. |
| `theme_editor.py` | Theme-Studio | `1.0` | Optik & UI | `publication` | Grafischer Live-Editor für eigene Themes: Farben mit WCAG-Kontrast-Ampel, Papier- & Schreibtisch-Texturen, Vollbild-Schreibtisch, Lineal-, Typenhebel- & Chassis-Auswahl mit Vorschau, Schriftart, Sound-Probehören, JSON-Import/-Export und direkte Projekt-Theme-Zuweisung. |
| `url_to_bib.py` | URL to Bib | `1.3` | Sonstiges | `alle` | Lädt Buch- & Web-Metadaten (DNB, OpenLibrary, Google Books mit HTML-Fallback, Amazon/ISBN, Zeno.org & Webseiten) und legt BibTeX-Einträge in literatur.bib an. |
| `word_zu_typst.py` | Word-Briefvorlagen-Extraktor | `1.0.0` | Büro & Post | `alle` | Extrahiert Maße, Schrift, Farben, Logos, Kopf-/Fußzeilen und Textfelder aus Word-Vorlagen (.dotx/.docx) und erzeugt saubere Typst-Briefvorlagen. |

## Inhaltsverzeichnis

- [`plugins/bib_editor.py`](#pluginsbib-editorpy) (858 Z.) — BibTeX-Editor
- [`plugins/bilder.py`](#pluginsbilderpy) (1516 Z.) — Bilder & Bildlayouts
- [`plugins/blindtext.py`](#pluginsblindtextpy) (963 Z.) — Blindtext-Generator
- [`plugins/daisy_wheel.py`](#pluginsdaisy-wheelpy) (291 Z.) — Typenrad / Daisy Wheel
- [`plugins/diagramme.py`](#pluginsdiagrammepy) (2046 Z.) — Diagramm- & Daten-Werkstatt
- [`plugins/diktat_transkription.py`](#pluginsdiktat-transkriptionpy) (3542 Z.) — Offline-Diktat & Audio-Transkription (`plugins/diktat_transkription.py`, Spec 020 / Issue #6).
- [`plugins/druckvorstufe.py`](#pluginsdruckvorstufepy) (2188 Z.) — Druckvorstufen-Plugin (PDF/X-3, PDF/X-1a & PDF/X-4) via externem Ghostscript.
- [`plugins/feinsatz.py`](#pluginsfeinsatzpy) (1236 Z.) — Feinsatz & Typografie
- [`plugins/format_pruefung.py`](#pluginsformat-pruefungpy) (1199 Z.) — Import-Formatprüfung & Fußnoten-Bereinigung mit BibTeX-Überführung (Spec 014).
- [`plugins/formel_werkstatt.py`](#pluginsformel-werkstattpy) (1198 Z.) — Formel-Werkstatt
- [`plugins/fuellwoerter.py`](#pluginsfuellwoerterpy) (534 Z.) — Stilprüfung (Füllwörter & Wiederholungen)
- [`plugins/handbuch.py`](#pluginshandbuchpy) (968 Z.) — Programm-Handbuch
- [`plugins/jahrbuch.py`](#pluginsjahrbuchpy) (772 Z.) — Jahrbuch & Sammelband
- [`plugins/komma_lektorat.py`](#pluginskomma-lektoratpy) (593 Z.) — Komma- & Satzanfang-Hinweise (80/20)
- [`plugins/mikrotypografie.py`](#pluginsmikrotypografiepy) (730 Z.) — Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate)
- [`plugins/openthesaurus.py`](#pluginsopenthesauruspy) (663 Z.) — OpenThesaurus (Synonyme)
- [`plugins/papier_vorschau.py`](#pluginspapier-vorschaupy) (768 Z.) — Umschaltbare Papier-Lesevorschau für SchreibmaschinePY (Spec 013 / Issue #2 F3).
- [`plugins/schreibtisch_deko.py`](#pluginsschreibtisch-dekopy) (1262 Z.) — Schreibtisch- & Papier-Deko
- [`plugins/shortcut_drawer.py`](#pluginsshortcut-drawerpy) (1023 Z.) — Shortcut-Spickzettel (Overlay-Plugin) für SchreibmaschinePY (Plugin-API v2.1).
- [`plugins/theme_editor.py`](#pluginstheme-editorpy) (1336 Z.) — Theme-Studio
- [`plugins/url_to_bib.py`](#pluginsurl-to-bibpy) (980 Z.) — URL to Bib
- [`plugins/word_zu_typst.py`](#pluginsword-zu-typstpy) (1973 Z.) — Plugin: Word-Briefvorlagen-Extraktor (.dotx/.docx -> Typst).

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

#### `class ImageInsertDialog(QDialog)` *(Z. 505)*

Komfortabler Dialog für Einzelbilder, Bildreihen (::: bildreihe) und Textumfluss (::: umfluss).

- **`__init__(self, ctx, initial_text: str = '', initial_tab: int = 0, parent = None)`**
- **`_prefill_from_row_match(self, match: re.Match) -> None`**
  > Lädt eine bestehende ::: bildreihe vollständig zum Bearbeiten in den Dialog.

### Funktionen

- **`_typst_str(val: str) -> str`** *(Z. 170)*
  > Escaped einen Python-String sicher für Typst-Anführungszeichen.
- **`_typst_markup(val: str) -> str`** *(Z. 180)*
  > Bereitet Text (inkl. '\'-Zeilenumbrüchen) für Typst-Markup-Blöcke [...] vor.
- **`_normalize_dim_value(val: str) -> str`** *(Z. 201)*
  > Normalisiert deutsche Dezimalkommas und Leerzeichen in Maßangaben (z. B. '5,5 cm' -> '5.5cm').
- **`_format_djot_attr(key: str, val: str) -> str`** *(Z. 212)*
  > Formatiert ein Djot-Attribut spezifikationskonform (quotiert bei '.', '%', Leerzeichen usw.).
- **`preprocess_bilder_djot(djot_text: str, options: Any = None) -> str`** *(Z. 435)*
  > Wandelt ::: bildreihe und ::: umfluss vor Pandoc in Typst (PDF) oder HTML/ePub-Djot um.
- **`_slugify_filename(name: str) -> str`** *(Z. 449)*
  > Bereinigt Dateinamen für problemlose Djot-/Pandoc-/Typst-Pfade.
- **`_resolve_base_dir(ctx) -> tuple[Path | None, str]`** *(Z. 472)*
  > Ermittelt das Projektverzeichnis (oder den Ordner der aktuellen Datei).
- **`_list_project_images(images_dir: Path | None) -> list[tuple[str, Path]]`** *(Z. 487)*
  > Listet alle Bilder in bilder/ inkl. Unterordnern als (Anzeigepfad, Path).
- **`_mount_tools_panel_section(ctx, open_cb) -> QWidget | None`** *(Z. 1331)*
  > Hängt einen sauberen 'Bilder'-Abschnitt (3 Buttons) direkt unter 'Tabelle…' im Schreiben-Panel ein.
- **`register(ctx)`** *(Z. 1403)*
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

## `plugins/diagramme.py`

### Klassen

#### `class _SvgPreviewWidget(QLabel)` *(Z. 651)*

Nuitka-sichere SVG-Vorschau auf Basis von PySide6.QtSvg.QSvgRenderer.

- **`__init__(self, parent = None)`**
- **`set_svg_xml(self, svg_xml: str | None, *, max_w: int = 480) -> None`**

#### `class _PatternAssignmentDialog(QDialog)` *(Z. 707)*

Erlaubt dem Benutzer die freie Muster-Zuordnung je Serie, Balken, Slice oder Gruppe.

- **`__init__(self, slots: list[str], current_patterns: list[str], parent = None)`**

#### `class DiagramEditorDialog(QDialog)` *(Z. 803)*

Zwei-Reiter-Werkstatt für Mermaid- & Daten-Diagramme mit 100 %-Offline-SVG-Vorschau.

- **`__init__(self, ctx: Any, initial_text: str = '', *, initial_tab: int = 0, parent = None)`**
- **`build_djot(self) -> str`**

### Funktionen

- **`_render_via_mmdc(source: str, mmdc_exe: str) -> tuple[str | None, str | None]`** *(Z. 283)*
  > Rendert Mermaid optional über lokales mmdc mit htmlLabels=false für Typst-Kompatibilität.
- **`render_diagram_svg(mermaid_src: str, *, preset: str = 'print', mmdc_path: str = '', prefer_sidecar: bool = False) -> tuple[str | None, str | None]`** *(Z. 314)*
  > Rendert Mermaid zu SVG (100 % offline eingebaut, optionaler mmdc-Sidecar).
- **`parse_diagramm_div(match: re.Match) -> dict[str, Any]`** *(Z. 364)*
- **`parse_chart_div(match: re.Match) -> dict[str, Any]`** *(Z. 407)*
  > Parst einen `::: chart`-Block (natives `{...}\n::: chart` und Fallback `::: chart {...}`).
- **`preprocess_diagramme_djot(djot_text: str, options: Any = None, *, default_preset: str = 'print', mmdc_path: str = '', prefer_sidecar: bool = False) -> str`** *(Z. 538)*
  > Rendert `::: diagramm`, `::: chart` und ```` ```mermaid ```` vor Pandoc zu lokalen SVG-Abbildungen.
- **`_pattern_icon(pattern_key: str) -> QIcon`** *(Z. 688)*
  > Rendert ein kleines, gecachtes Muster-Vorschau-Icon für ComboBoxen.
- **`register(ctx) -> None`** *(Z. 1932)*
  > Einstiegspunkt der Diagramm- & Daten-Werkstatt.

---

## `plugins/diktat_transkription.py`

Offline-Diktat & Audio-Transkription (`plugins/diktat_transkription.py`, Spec 020 / Issue #6).

Vollständig eigenständiges Plugin (Kategorie "Audio & Sprache") auf Basis von:
- `whisper.cpp` (`whisper-cli.exe`, MIT-Lizenz) + kuratierte MIT-Whisper-Modelle (GGML),
- optionalem `ffmpeg`-Sidecar (Formatkonvertierung, schneller Sprachfilter & `silencedetect`-Chunking)
  mit eingebautem `wave`-Fallback für `16 kHz Mono 16-bit PCM WAV`,
- optionalem Mikrofon-Rekorder via `PySide6.QtMultimedia` (direkt als `16 kHz Mono PCM WAV`,
  inkl. Live-Pegel, Sprachaktivierung mit Vor-/Nachlauf-Ringpuffer, Pause & optionalem Auto-Stopp).

Importiert null externe ML-Pakete und schreibt Binaries/Modelle strikt in `ctx.data_dir`
(Verfassung Artikel 1, 2, 3, 4, 5, 6 & 8).

### Klassen

#### `class WhisperDownloadItem` *(dataclass)* *(Z. 103)*

- **Felder:** `id: str`, `title: str`, `filename: str`, `size_hint: str`, `license_hint: str`, `description: str`, `default_url: str`, `kind: str`, `recommended: bool`

#### `class WhisperDownloadError(RuntimeError)` *(Z. 354)*

Benutzerverständlicher Fehler beim Herunterladen oder Entpacken.


#### `class WhisperDownloadCancelled(WhisperDownloadError)` *(Z. 358)*

Wird geworfen, wenn der Nutzer einen laufenden Download abbricht.


#### `class DownloadWorker(QThread)` *(Z. 889)*

- **`__init__(self, item: WhisperDownloadItem, url: str, data_dir: Path, parent = None)`**
- **`cancel(self) -> None`**
- **`run(self) -> None`**

#### `class TranscriptionWorker(QThread)` *(Z. 938)*

- **`__init__(self, *, audio_path: Path, whisper_cli: Path, model_path: Path, ffmpeg_exe: Path | None, language: str = 'de', chunk_seconds: int = 75, audio_filter: str = 'soft', unclear_mode: str = 'highlight', include_timestamps: bool = False, prompt_text: str = '', threads: int = 0, parent = None)`**
- **`cancel(self) -> None`**
- **`run(self) -> None`**

#### `class _WhisperLocalServer` *(Z. 1143)*

Hält ein Whisper-Modell über `whisper-server.exe` auf 127.0.0.1 warm im RAM.

- **`__init__(self, *, server_exe: Path, model_path: Path, language: str = 'de', threads: int = 4)`**
- **`is_running(self) -> bool`**
- **`start(self, *, cancel_event: threading.Event | None = None, timeout_sec: float = 35.0) -> None`**
- **`transcribe_wav_bytes(self, wav_bytes: bytes, *, prompt: str = '', language: str = '') -> str`**
- **`stop(self) -> None`**

#### `class LiveDiktatWorker(QThread)` *(Z. 1283)*

Transkribiert eingehende Sprachsätze verzögerungsarm über einen warmen `whisper-server.exe`.

- **`__init__(self, *, server_exe: Path | None, whisper_cli: Path | None, model_path: Path, language: str = 'de', unclear_mode: str = 'highlight', base_prompt: str = '', threads: int = 0, parent = None)`**
- **`enqueue_utterance(self, wav_bytes: bytes, is_long_pause: bool = False) -> None`**
- **`stop_gracefully(self) -> None`**
- **`cancel(self) -> None`**
- **`run(self) -> None`**

#### `class _MicRecorder(QObject)` *(Z. 1444)*

Nimmt direkt 16 kHz Mono 16-bit PCM WAV auf — wahlweise als Datei oder Live-Satz-Stream.

- **`__init__(self, parent = None)`**
- **`is_available() -> bool`**
- **`start(self, *, skip_silence: bool = True, auto_stop_seconds: int = 0, live_mode: bool = False) -> bool`**
- **`toggle_pause(self) -> bool`**
- **`_effective_threshold(self, rms: float) -> float`**
  > Passt die Sprachschwelle sanft an leise Laptops wie auch rauschende Headsets an.
- **`_process_live_pcm(self, data: bytes, rms: float, chunk_dur: float) -> bool`**
  > Segmentiert laufendes Audio im Live-Modus an kurzen Sprechpausen (~0,75 s).
- **`stop(self) -> Path | None`**
- **`cleanup_temp(self) -> None`**

#### `class _LiveCaptionOverlay(QWidget)` *(Z. 1756)*

Großes, kontrastreiches, halbtransparentes Live-Diktat-Overlay (barrierearm, frei skalierbar).

- **`__init__(self, *, font_pt: int = 28, parent = None)`**
- **`paintEvent(self, _event) -> None`**
- **`mousePressEvent(self, event) -> None`**
- **`mouseMoveEvent(self, event) -> None`**
- **`mouseReleaseEvent(self, event) -> None`**
- **`position_over_anchor(self, anchor_widget: Any = None) -> None`**
  > Positioniert das Overlay großzügig & ruhig über dem Hauptfenster oder Bildschirm.
- **`set_status(self, text: str) -> None`**
- **`set_level(self, level: float, *, is_speech: bool = False) -> None`**
- **`set_paused(self, paused: bool) -> None`**
- **`set_live_controls_active(self, active: bool) -> None`**
- **`set_quality_progress(self, visible: bool, current: int = 0, total: int = 0, label: str = '') -> None`**
- **`set_ready_for_insert(self, ready: bool) -> None`**
- **`set_direct_cursor_mode(self, enabled: bool) -> None`**
- **`clear_captions(self, *, quality_pass_enabled: bool = True, live_model: str = '', quality_model: str = '') -> None`**
- **`set_full_text(self, text: str) -> None`**
  > Zeigt nach dem Quality-Pass die verfeinerte Gesamt-Fassung groß & kontrastreich an.
- **`append_sentence(self, text: str) -> None`**
- **`caption_lbl(self) -> QTextEdit`**
  > Abwärtskompatibler Zugriff auf den Overlay-Textbereich.

#### `class _WhisperSetupDialog(QDialog)` *(Z. 2173)*

Einrichtung von whisper.cpp (MIT), MIT-Modellen (Streaming-Download) & optionalem FFmpeg.

- **`__init__(self, data_dir: Path, config: dict[str, Any], parent = None)`**
- **`closeEvent(self, event) -> None`**

#### `class DiktatDialog(QDialog)` *(Z. 2483)*

Schlichtes, nicht-modales Fenster für Offline-Audio-Transkription & Direkt-Diktat.

- **`__init__(self, ctx: Any, parent = None)`**
- **`dragEnterEvent(self, event: QDragEnterEvent) -> None`**
- **`dropEvent(self, event: QDropEvent) -> None`**
- **`start_live_dictation(self) -> bool`**
  > Startet das warme Live-Diktat (whisper-server.exe + Satz-Streaming + barrierearmes Overlay).
- **`_start_quality_pass(self, session_wav: Path) -> bool`**
  > Startet nach Stopp des Live-Servers den verlustfreien Quality-Pass mit dem Qualitäts-Modell.
- **`shutdown(self) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`get_bin_dir(data_dir: Path) -> Path`** *(Z. 225)*
- **`get_models_dir(data_dir: Path) -> Path`** *(Z. 231)*
- **`find_whisper_cli(data_dir: Path, configured_path: str = '') -> Path | None`** *(Z. 237)*
- **`find_whisper_server(data_dir: Path, configured_cli_path: str = '') -> Path | None`** *(Z. 260)*
  > Sucht `whisper-server.exe` neben `whisper-cli.exe`, in `ctx.data_dir/bin` oder im PATH.
- **`find_ffmpeg(configured_path: str = '') -> Path | None`** *(Z. 280)*
- **`list_installed_models(data_dir: Path) -> list[Path]`** *(Z. 308)*
- **`pick_fast_live_model(data_dir: Path, quality_model: Path) -> tuple[Path, bool, str]`** *(Z. 318)*
  > Wählt fürs CPU-Live-Diktat das schnellste installierte kleine Modell (`base` → `tiny` → `small`).
  >
  > Liefert `(live_model_path, is_fast_enough, optional_hint)`.
- **`get_audio_filter_chain(filter_key: str) -> str`** *(Z. 344)*
- **`_stream_download_file(url: str, target_path: Path, *, expected_sha256: str = '', min_bytes: int = 1024, cancel_event: threading.Event | None = None, on_progress: Callable[[int, int], None] | None = None, timeout: int = 30) -> str`** *(Z. 375)*
  > Lädt eine beliebig große Datei blockweise (256 KB) in `*.part` und verschiebt sie atomar.
- **`_extract_whisper_zip(zip_path: Path, bin_dir: Path) -> Path`** *(Z. 460)*
  > Entpackt `.exe`- und `.dll`-Dateien aus einem whisper.cpp-ZIP flach und Zip-Slip-sicher.
- **`parse_silencedetect_stderr(stderr_text: str) -> list[float]`** *(Z. 511)*
  > Extrahiert die Mittelpunkte erkannter Sprechpausen (in Sekunden) aus ffmpeg-`silencedetect`.
- **`compute_chunk_ranges(total_sec: float, target_sec: float, silence_points: list[float] | None = None, *, overlap_sec: float = 2.0) -> list[tuple[float, float]]`** *(Z. 537)*
  > Berechnet `(start_sec, end_sec)`-Intervalle — bevorzugt an Sprechpausen, sonst mit Überlappung.
- **`slice_wav_chunks(wav_path: Path, ranges: list[tuple[float, float]], out_dir: Path) -> list[tuple[int, float, float, Path]]`** *(Z. 581)*
  > Schneidet eine PCM-WAV-Datei extrem schnell per Standardbibliothek `wave` in Stücke.
- **`get_wav_info(wav_path: Path) -> tuple[int, int, int, float]`** *(Z. 612)*
  > Liefert `(channels, sampwidth, framerate, duration_sec)` einer WAV-Datei.
- **`prepare_audio_chunks(audio_path: Path, temp_dir: Path, *, ffmpeg_exe: Path | None, chunk_seconds: int = 75, audio_filter: str = 'soft', cancel_event: threading.Event | None = None, on_status: Callable[[str], None] | None = None, register_proc: Callable[[subprocess.Popen | None], None] | None = None) -> list[tuple[int, float, float, Path]]`** *(Z. 623)*
  > Bereitet eine Audio-/Videodatei für `whisper-cli.exe` vor und teilt sie temporär in Stücke.
- **`clean_whisper_text(text: str, *, unclear_mode: str = 'highlight') -> str`** *(Z. 793)*
  > Bereinigt Whisper-Ausgaben: entfernt Stille-Marker und wandelt unklare Stellen in Djot-Marker um.
- **`strip_timestamps(text: str) -> str`** *(Z. 819)*
  > Entfernt SRT- und `[00:00:00 --> 00:00:05]`-Zeitstempel aus dem Transkript.
- **`smooth_paragraphs(text: str) -> str`** *(Z. 828)*
  > Führt harte Einzel-Zeilenumbrüche innerhalb von Absätzen zu ruhigem Fließtext zusammen.
- **`extract_lexicon_prompt_words(lexicon: Any, *, max_chars: int = 240) -> str`** *(Z. 839)*
  > Extrahiert Eigennamen & Fachbegriffe aus `ctx.lexicon` als kompakten `--prompt` für whisper.cpp.
- **`_pcm16_to_wav_bytes(pcm_bytes: bytes, *, framerate: int = 16000) -> bytes`** *(Z. 1107)*
  > Verpackt rohe 16-kHz-Mono-Int16-PCM-Samples blitzschnell im RAM als gültige WAV.
- **`_encode_multipart_form(fields: dict[str, str], files: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]`** *(Z. 1118)*
  > Erzeugt einen RFC-7578 `multipart/form-data`-Body in reiner Standardbibliothek.
- **`compute_pcm16_rms(pcm_bytes: bytes) -> float`** *(Z. 1433)*
  > Berechnet normierten RMS-Pegel (0.0 bis 1.0) auf 16-Bit-Little-Endian-PCM-Samples.
- **`register(ctx) -> None`** *(Z. 3462)*
  > Einstiegspunkt des Plugins Offline-Diktat & Audio-Transkription.

---

## `plugins/druckvorstufe.py`

Druckvorstufen-Plugin (PDF/X-3, PDF/X-1a & PDF/X-4) via externem Ghostscript.

Lizenz- & Architektur-Prinzipien (Verfassung Artikel 2, 3, 4, 5, 6, 8):
- Ghostscript (Artifex, AGPL v3) wird strikt als externes Sidecar-Werkzeug via subprocess
  aufgerufen und niemals im Repository, Nuitka-Build, Installer oder Portable-ZIP gebündelt.
- ICC-Farbprofile (z. B. ECI ISO Coated v2 300%, PSO Uncoated v3 FOGRA52) werden niemals
  mitgeliefert, sondern vom Nutzer in %APPDATA%\SchreibmaschinePY\icc\ (bzw. portable icc\)
  importiert oder aus dem Windows-Farbspeicher gelesen.
- Reines Python (Stdlib) + PySide6 — keine zusätzlichen pip-Abhängigkeiten.

### Klassen

#### `class IccProfileInfo` *(dataclass)* *(Z. 234)*

- **Felder:** `path: Path`, `name: str`, `color_space: str`, `source: str`, `is_fallback: bool`, `condition_id: str`, `condition_desc: str`
- **`display_label(self) -> str`**

#### `class PageBoxSpec` *(dataclass)* *(Z. 250)*

- **Felder:** `media_box: tuple[float, float, float, float]`, `bleed_box: tuple[float, float, float, float]`, `trim_box: tuple[float, float, float, float]`, `translate_x: float`, `translate_y: float`, `trim_w_mm: float`, `trim_h_mm: float`, `bleed_w_mm: float`, `bleed_h_mm: float`

#### `class PreflightReport` *(dataclass)* *(Z. 263)*

- **Felder:** `pdf_path: Path`, `pdf_version: str`, `pdfx_version: str`, `has_output_intent: bool`, `output_condition: str`, `page_count: int`, `trim_w_mm: float`, `trim_h_mm: float`, `bleed_w_mm: float`, `bleed_h_mm: float`, `media_w_mm: float`, `media_h_mm: float`, `file_size_kb: float`, `source_size_kb: float`, `is_ebook_mode: bool`, `warnings: list[str]`
- **`format_summary(self) -> str`**

#### `class ConversionResult` *(dataclass)* *(Z. 321)*

- **Felder:** `ok: bool`, `output_path: Path | None`, `preflight: PreflightReport | None`, `log_text: str`, `error_message: str`

#### `class _PrepressWorker(QThread)` *(Z. 1287)*

- **`__init__(self, src_pdf: Path, dst_pdf: Path, cfg: dict[str, Any], gs_exe: Path, title: str = '')`**
- **`run(self) -> None`**

#### `class PrepressDialog(QDialog)` *(Z. 1306)*

- **`__init__(self, ctx, parent: QWidget | None = None)`**
- **`apply_theme(self, theme: Any) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`find_ghostscript(custom_path: str = '') -> Path | None`** *(Z. 345)*
  > Sucht Ghostscript (gswin64c.exe / gswin32c.exe / gs) defensiv im System.
- **`get_ghostscript_version(gs_exe: Path | None) -> str`** *(Z. 383)*
- **`get_icc_dir(data_dir: Path) -> Path`** *(Z. 415)*
- **`parse_icc_metadata(path: Path) -> tuple[str, str]`** *(Z. 421)*
  > Liest Farbraum (Bytes 16..20, z. B. 'CMYK', 'RGB ', 'GRAY') und den eingebetteten
  > Profilnamen ('desc'-Tag) aus einer ICC-/ICM-Datei ohne externe Bibliotheken.
- **`guess_output_condition(name_or_filename: str) -> tuple[str, str]`** *(Z. 468)*
  > Ordnet bekannten ECI-/FOGRA-Profilnamen den passenden OutputConditionIdentifier zu.
- **`discover_icc_profiles(data_dir: Path, gs_exe: Path | None = None) -> list[IccProfileInfo]`** *(Z. 490)*
  > Findet alle gültigen CMYK-ICC-Profile (Benutzerordner → Windows-Farbspeicher → GS-Fallback).
- **`import_icc_or_zip(src_path: Path, target_icc_dir: Path) -> list[Path]`** *(Z. 550)*
  > Importiert eine einzelne .icc/.icm-Datei oder entpackt alle gültigen CMYK-Profile
  > flach (Zip-Slip-sicher!) aus einem ECI-.zip-Archiv in den Benutzer-ICC-Ordner.
- **`_ps_escape(text: str) -> str`** *(Z. 611)*
  > Escapet Strings sicher für PostScript-Klammerliterale (ASCII).
- **`compute_pdfx_boxes(page_w_pt: float, page_h_pt: float, bleed_mm: float = 0.0, bleed_mode: str = 'add_margin', crop_marks: bool = False) -> PageBoxSpec`** *(Z. 617)*
  > Berechnet MediaBox, BleedBox, TrimBox sowie den Versatz (translate_x/y) in PostScript-Points.
  >
  > - bleed_mode == "add_margin": Quell-PDF ist Endformat; bei bleed_mm > 0 wird symmetrisch erweitert.
  > - bleed_mode == "already_included": Quell-PDF enthält bereits Beschnitt (z. B. Typst bleed_mm);
  >   TrimBox wird um bleed_mm nach innen eingerückt.
- **`build_pdfx_def_ps(*, standard_key: str, icc_ascii_path: str, title: str, output_condition_id: str, output_condition_desc: str) -> str`** *(Z. 691)*
  > Erzeugt die Ghostscript-pdfmark-Konfiguration für PDF/X-3:2002, X-3:2003, X-1a:2001 oder X-4.
- **`build_boxes_and_marks_ps(box: PageBoxSpec, crop_marks: bool = False) -> str`** *(Z. 794)*
  > Erzeugt PostScript-BeginPage/EndPage-Anweisungen für TrimBox, BleedBox und optionale Schnittmarken.
- **`query_pdf_page_boxes(pdf_path: Path, gs_exe: Path) -> list[dict[str, tuple[float, float, float, float]]]`** *(Z. 857)*
  > Liest MediaBox, BleedBox und TrimBox pro Seite zuverlässig über Ghostscript -dNODISPLAY aus.
- **`inspect_pdf_preflight(pdf_path: Path, gs_exe: Path | None = None, *, ebook_mode: bool = False, source_size_kb: float = 0.0) -> PreflightReport`** *(Z. 912)*
  > Führt einen leichten, rein lokalen Struktur-Preflight auf der fertigen PDF-Datei aus.
- **`default_pdfx_output_path(src_pdf: Path, standard_key: str) -> Path`** *(Z. 996)*
- **`convert_pdf_to_pdfx(src_pdf: Path, dst_pdf: Path, cfg: dict[str, Any], gs_exe: Path, *, title: str = '') -> ConversionResult`** *(Z. 1006)*
  > Konvertiert eine beliebige Quell-PDF über externes Ghostscript in eine druckfertige
  > PDF/X-Datei (PDF/X-3:2002, PDF/X-3:2003, PDF/X-1a:2001 oder PDF/X-4).
  > Arbeitet strikt in einem ASCII-Temporärverzeichnis mit --permit-file-read.
- **`register(ctx) -> None`** *(Z. 1976)*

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

## `plugins/format_pruefung.py`

Import-Formatprüfung & Fußnoten-Bereinigung mit BibTeX-Überführung (Spec 014).

Lektorats-Plugin (Kategorie: Lektorat, Plugin-API v2.1):
- Reiter 1: Spürt typische .docx/.odt/OCR-Import-Altlasten auf (Mehrfach-Leerzeichen,
  3+ Leerzeilen, Leerzeichen vor Satzzeichen, Trennstrich-Umbrüche mit Bindestrich-Schutz,
  überflüssige Pandoc-Escapes, Überschriften-Ebenensprünge, verwaiste Fußnoten).
- Reiter 2: Nummeriert Fußnoten lückenlos neu (1, 2, 3, …) und überführt Literatur-Fußnoten
  halbautomatisch in literatur.bib + [@key, S. …]-Zitate.
- Strikt Artikel-6-konform: längentreue Maskierung geschützter Djot-Bereiche, keine stillen
  Eingriffe, 1 Undo-Schritt pro Aktion, sauberes Aufräumen über on_unload.

### Klassen

#### `class FormatIssue` *(dataclass)* *(Z. 67)*

- **Felder:** `rule_id: str`, `category: str`, `start: int`, `end: int`, `line: int`, `original: str`, `replacement: str | None`, `detail: str`
- **`is_warning(self) -> bool`**

#### `class FootnoteRef` *(dataclass)* *(Z. 83)*

- **Felder:** `label: str`, `start: int`, `end: int`, `line: int`

#### `class FootnoteDef` *(dataclass)* *(Z. 91)*

- **Felder:** `label: str`, `start: int`, `end: int`, `label_start: int`, `label_end: int`, `line: int`, `body: str`

#### `class ParsedBibCandidate` *(dataclass)* *(Z. 102)*

- **Felder:** `entry_type: str`, `key: str`, `author: str`, `title: str`, `year: str`, `address: str`, `publisher: str`, `prefix: str`, `locator: str`

#### `class FormatCheckDialog(QDialog)` *(Z. 694)*

- **`__init__(self, ctx, parent: QWidget | None = None)`**
- **`run_format_scan(self) -> None`**
- **`refresh_footnotes(self) -> None`**
- **`apply_theme(self, theme: Any) -> None`**
- **`closeEvent(self, event) -> None`**

### Funktionen

- **`_mask_protected(text: str) -> str`** *(Z. 135)*
  > Ersetzt geschützte Bereiche längentreu durch '#' (Zeilenumbrüche bleiben erhalten).
- **`scan_format_issues(text: str, enabled_rules: dict[str, bool] | None = None) -> list[FormatIssue]`** *(Z. 164)*
  > Prüft Djot-Text außerhalb geschützter Bereiche auf Import-Altlasten & Strukturhinweise.
- **`apply_safe_issues_to_text(text: str, issues: list[FormatIssue]) -> tuple[str, int]`** *(Z. 344)*
  > Wendet nicht-überlappende, sichere Korrekturen (replacement != None) auf Text an.
- **`scan_footnotes(text: str) -> tuple[list[FootnoteRef], list[FootnoteDef]]`** *(Z. 370)*
  > Findet alle Djot-Fußnotenverweise und (auch mehrzeilige) Fußnotendefinitionen.
- **`renumber_footnotes_text(text: str) -> tuple[str, list[tuple[str, str]]]`** *(Z. 443)*
  > Nummeriert alle Fußnoten in Lesereihenfolge lückenlos auf '1', '2', '3', ... um.
  > Liefert (neuer_text, [(alt_label, neu_label), ...]).
- **`classify_footnote_as_literature(body: str) -> tuple[bool, str]`** *(Z. 482)*
  > Offline-Heuristik: unterscheidet Literatur-Fußnoten von reinen Inhalts-Anmerkungen.
- **`parse_literature_footnote(body: str, existing_keys: set[str] | None = None) -> ParsedBibCandidate`** *(Z. 516)*
  > Zerlegt eine deutsche/internationale Literatur-Fußnote heuristisch in BibTeX-Felder.
- **`format_djot_citation(key: str, prefix: str = '', locator: str = '') -> str`** *(Z. 629)*
- **`replace_footnote_with_citation(text: str, label: str, citation_str: str, *, remove_definition: bool = True) -> str`** *(Z. 642)*
  > Ersetzt [^label] durch citation_str und entfernt auf Wunsch die Definition [^label]: ... sauber.
- **`_apply_full_text_single_undo(editor: Any, new_text: str) -> None`** *(Z. 676)*
  > Ersetzt den gesamten Editor-Text atomar in einem einzigen Undo-Schritt.
- **`register(ctx) -> None`** *(Z. 1146)*

---

## `plugins/formel_werkstatt.py`

### Klassen

#### `class _SvgPreviewWidget(QLabel)` *(Z. 578)*

Nuitka-sichere SVG-Vorschau auf Basis von PySide6.QtSvg.QSvgRenderer.

- **`__init__(self, parent = None)`**
- **`set_svg_bytes(self, svg_bytes: bytes | None, *, max_w: int = 640, max_h: int = 124, max_scale: float = 1.6) -> None`**

#### `class FormulaEditorDialog(QDialog)` *(Z. 610)*

Komfortabler Formel-Editor mit Baustein-Palette und Offline-Typst-Live-Vorschau.

- **`__init__(self, ctx: Any, initial_text: str = '', parent = None)`**
- **`closeEvent(self, event) -> None`**
- **`build_djot(self) -> str`**

### Funktionen

- **`parse_formel_block(match: re.Match) -> dict[str, Any]`** *(Z. 110)*
  > Parst einen ::: formel {...} Block in strukturierte Felder.
- **`preprocess_formel_djot(djot_text: str, options: Any = None) -> str`** *(Z. 211)*
  > Wandelt ::: formel-Blöcke vor Pandoc um (Codeblöcke bleiben geschützt).
- **`latex_to_typst_fallback(expr: str) -> str`** *(Z. 350)*
  > Leichtgewichtiger Offline-Übersetzer LaTeX -> Typst-Math für Live-Vorschau ohne Pandoc.
- **`_ensure_typst_math(expr: str) -> str`** *(Z. 393)*
  > Übersetzt versehentliche LaTeX-Befehle (z. B. '\sqrt{2}') in Typst-Math ('sqrt(2)').
  >
  > Reines Typst-Math enthält keine mehrbuchstabigen Backslash-Befehle (\[A-Za-z]{2,})
  > und bleibt unverändert.
- **`render_formula_preview_svg(ctx: Any, expr: str, *, syntax: str = 'latex', cache_dir: Path, pandoc_cache: dict[str, str] | None = None) -> tuple[bytes | None, str]`** *(Z. 439)*
  > Rendert eine Formel 100 % offline über Typst als SVG-Bytes (für QSvgWidget).
- **`register(ctx) -> None`** *(Z. 1097)*
  > Einstiegspunkt der Formel-Werkstatt.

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
- **`register(ctx) -> None`** *(Z. 627)*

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
- **`register(ctx) -> None`** *(Z. 533)*
  > Einstiegspunkt des OpenThesaurus-Plugins.

---

## `plugins/papier_vorschau.py`

Umschaltbare Papier-Lesevorschau für SchreibmaschinePY (Spec 013 / Issue #2 F3).

- Nutzt das native Rust-Modul `djot_core` (`jotdown::html::render_to_string`) mit
  sicherem Python-Fallback (`core/djot_engine.render_html`) — kein QtWebEngine!
- Registriert sich vollständig entkoppelt über `ctx.register_view_mode("papier_vorschau", ..., shortcut="F5")`
  und fügt einen Schnell-Button im Ansicht-Panel hinzu.
- Unterstützt Theme-Look, Buch-Serif vs. Schreibmaschine, Blocksatz, Zoom,
  Lektorat-Umschalter (Reinfassung vs. Änderungen sichtbar), YAML-Titelkopf,
  Ausrichtungen (`zentriert`/`rechts`/`hinweis`), Feinsatz-Klassen, lokale Bilder,
  klickbare Fußnoten, BibTeX-Kurzbelege und Offline-`=typst`-Tabellen.

### Klassen

#### `class _PaperBrowser(QTextBrowser)` *(Z. 464)*

QTextBrowser mit sicherer Link-Behandlung (externe URLs im Systembrowser) und Doppelklick-Rücksprung.

- **`__init__(self, on_jump_back, parent = None)`**
- **`mouseDoubleClickEvent(self, event) -> None`**

#### `class PaperPreviewWidget(QWidget)` *(Z. 490)*

Mittlere Papier-Leseansicht (registriert über ctx.register_view_mode).

- **`__init__(self, ctx, parent = None)`**
- **`_jump_back_to_editor(self) -> None`**
  > Springt per Doppelklick ungefähr an die gelesene Textstelle im Editor zurück.
- **`refresh(self, preserve_scroll: bool = True) -> None`**
- **`apply_theme(self, theme: Any) -> None`**

### Funktionen

- **`extract_yaml_and_body(text: str) -> tuple[dict[str, Any], str]`** *(Z. 67)*
  > Trennt optionales YAML-Frontmatter sauber vom Djot-Fließtext.
- **`load_bib_short_map(bib_path: Path | None) -> dict[str, str]`** *(Z. 87)*
  > Erzeugt eine leichte Map key -> 'Nachname, Jahr' aus literatur.bib.
- **`_render_typst_table_to_html(body: str) -> str`** *(Z. 122)*
  > Wandelt einen =typst-Tabellenblock offline über core/tables.py in ein lesbares HTML-<table> um.
- **`prepare_djot_for_preview(djot_text: str, *, editorial_mode: str = 'clean', bib_map: dict[str, str] | None = None) -> tuple[dict[str, Any], str]`** *(Z. 160)*
  > Bereitet Djot für die schnelle HTML-Lesevorschau auf (ohne das Manuskript zu verändern):
  > - YAML-Frontmatter extrahieren
  > - =typst-Blöcke (Tabellen -> HTML-Table, sonstige -> dezenter Hinweis)
  > - Lektorats-Modus: 'clean' (Reinfassung) vs. 'tracked' (Änderungen & Notizen sichtbar)
  > - Optionale BibTeX-Kurzbelege für [@key]
- **`postprocess_preview_html(raw_html: str, *, theme: Any, max_img_width: int = 560) -> str`** *(Z. 220)*
  > Passt jotdown-HTML an QTextBrowsers CSS-Subset an (Ausrichtungen, Feinsatz, Bildbreiten).
- **`build_preview_html(djot_text: str, *, theme: Any, font_mode: str = 'serif', justify: bool = True, editorial_mode: str = 'clean', zoom_pct: int = 100, bib_map: dict[str, str] | None = None, editor_font_family: str = 'Courier Prime') -> str`** *(Z. 274)*
  > Erzeugt das fertige, Theme-gestylte HTML-Dokument für die Papier-Lesevorschau.
- **`register(ctx) -> None`** *(Z. 735)*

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

#### `class DeskDecoDialog(QDialog)` *(Z. 954)*

Nicht-modaler, theme-fähiger Live-Konfigurationsdialog für Schreibtisch- & Papier-Deko.

- **`__init__(self, engine: _DeskDecoEngine, parent = None)`**
- **`apply_theme(self, theme: Any) -> None`**

### Funktionen

- **`normalize_deco_config(raw: dict[str, Any] | None) -> dict[str, Any]`** *(Z. 74)*
- **`_collect_custom_deco_pngs(theme_key: str = '') -> list[Path]`** *(Z. 125)*
  > Sammelt optionale freigestellte PNG-Requisiten aus Benutzer- & App-Deko-Ordnern.
  > 4-Ecken-Rahmen (*_tl/_tr/_bl/_br.png) werden ausgefiltert; themenspezifische Requisiten
  > (prop_<theme>_*.png) werden bevorzugt dem jeweiligen Theme zugeordnet.
- **`register(ctx) -> None`** *(Z. 1208)*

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

#### `class ColorSwatchButton(QPushButton)` *(Z. 187)*

Kompakter Farb-Button mit Farbkästchen und Hex-Code; öffnet nativen QColorDialog.

- **`__init__(self, initial_hex: str = '#FFFFFF', allow_empty: bool = False, parent = None)`**
- **`hex_color(self) -> str`**
- **`set_hex_color(self, hex_str: str) -> None`**

#### `class ThemeStudioDialog(QDialog)` *(Z. 237)*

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

- **`evaluate_theme_contrast(theme: Theme) -> dict[str, dict[str, Any]]`** *(Z. 95)*
  > Bewertet die drei zentralen Lesbarkeits-Kontraste eines Themes nach WCAG 2.1:
  >   - text:       paper_bg <-> text_fg       (Ziel >= 4.5)
  >   - spellcheck: paper_bg <-> spellcheck_fg (Ziel >= 3.0)
  >   - editorial:  paper_bg <-> insert_fg & delete_fg (niedrigeres Paar, Ziel >= 3.0)
  > Liefert je Paar {'ratio', 'level' ('green'|'yellow'|'red'), 'target', 'detail'}.
- **`collect_asset_choices(subfolders: tuple[str, ...], exts: frozenset[str], *, include_none: bool = True, none_label: str = '— Keine —', extra_entries: list[tuple[str, str]] | None = None) -> list[tuple[str, str]]`** *(Z. 143)*
  > Sammelt verfügbare Assets aus Benutzer-Theme-Ordner (vorrangig) und assets/.
- **`register(ctx) -> None`** *(Z. 1290)*

---

## `plugins/url_to_bib.py`

### Klassen

#### `class _MetaHTMLParser(HTMLParser)` *(Z. 144)*

Extrahiert Meta-Tags, JSON-LD, <title>, erstes <h1> und Textstücke aus HTML-Dokumenten.

- **`__init__(self) -> None`**
- **`handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None`**
- **`handle_endtag(self, tag: str) -> None`**
- **`handle_data(self, data: str) -> None`**
- **`page_title(self) -> str`**
- **`first_h1(self) -> str`**

#### `class _FetchWorker(QThread)` *(Z. 651)*

- **`__init__(self, raw_input: str) -> None`**
- **`run(self) -> None`**

#### `class UrlToBibDialog(QDialog)` *(Z. 671)*

Dialog zum Abrufen von Buch-/Web-Metadaten per URL oder ISBN und Speichern in literatur.bib.

- **`__init__(self, bib_path, existing_entries: list[dict[str, str]], parent = None) -> None`**

### Funktionen

- **`_host_matches_domain(host: str, domain: str) -> bool`** *(Z. 68)*
  > Prüft exakt auf die angegebene Domain oder eine ihrer Subdomains.
- **`make_citation_key(author: str, year: str, title: str, existing_keys: set[str]) -> str`** *(Z. 97)*
- **`_extract_title_tag_regex(html_text: str) -> str`** *(Z. 222)*
  > Fallback-Extraktion für <title>…</title> (bevorzugt aus <head>).
- **`_resolve_redirect_url(url: str, timeout: float = 8.0) -> str`** *(Z. 255)*
  > Löst Kurz-URLs (z. B. amzn.eu/d/...) auf ihre Ziel-URL auf.
- **`_fetch_dnb_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None`** *(Z. 279)*
  > Fragt die offene SRU-Schnittstelle der Deutschen Nationalbibliothek (oai_dc) ab.
- **`_fetch_book_by_isbn(isbn: str, source_url: str) -> dict[str, str]`** *(Z. 411)*
  > Kombiniert DNB (deutsch, ohne Rate-Limit), OpenLibrary und Google Books.
- **`resolve_reference(raw_input: str) -> dict[str, str]`** *(Z. 586)*
  > Ermittelt Metadaten aus einer URL oder ISBN und gibt ein normalisiertes Dict zurück.
- **`register(ctx) -> None`** *(Z. 973)*

---

## `plugins/word_zu_typst.py`

Plugin: Word-Briefvorlagen-Extraktor (.dotx/.docx -> Typst).

Eigenständiges, rückstandslos entfernbares Migrations-Plugin (Spec 015 / Issue #5):
Extrahiert Seitenmaße, Ränder, Schriftart, Farben, eingebettete Logos,
Kopf-/Fußzeilen (inkl. mehrspaltiger Tabellen) sowie schwebende Textfelder
per Python-Standardbibliothek (zipfile + xml.etree.ElementTree) und erzeugt
saubere, DIN-5008- oder freiformatige Typst-Briefvorlagen für SchreibmaschinePY.

### Klassen

#### `class WordExtractError(ValueError)` *(Z. 79)*

Benutzerfreundlicher Fehler beim Lesen einer Word-Vorlage.


#### `class ExtractedImage` *(dataclass)* *(Z. 84)*

Ein aus word/media/ extrahiertes Bild.

- **Felder:** `archive_path: str`, `filename: str`, `ext: str`, `size_bytes: int`, `data: bytes`, `typst_supported: bool`, `warning: str`

#### `class WordTemplateData` *(dataclass)* *(Z. 97)*

Strukturiertes Analyseergebnis einer .dotx/.docx-Datei.

- **Felder:** `source_path: Path`, `page_width_mm: float`, `page_height_mm: float`, `paper_name: str`, `orientation: str`, `margin_top_mm: float`, `margin_right_mm: float`, `margin_bottom_mm: float`, `margin_left_mm: float`, `header_dist_mm: float`, `footer_dist_mm: float`, `font_family: str`, `font_size_pt: float`, `line_spacing: float`, `accent_color: str`, `detected_colors: list[str]`, `header_lines: list[str]`, `footer_columns: list[str]`, `textboxes: list[str]`, `images: list[ExtractedImage]`, `warnings: list[str]`

#### `class TemplateBuildConfig` *(dataclass)* *(Z. 124)*

Editierbare Konfiguration zur Erzeugung einer Typst-Briefvorlage.

- **Felder:** `layout_mode: str`, `template_stem: str`, `paper_name: str`, `page_width_mm: float`, `page_height_mm: float`, `margin_top_mm: float`, `margin_right_mm: float`, `margin_bottom_mm: float`, `margin_left_mm: float`, `font_family: str`, `font_size_pt: float`, `line_spacing: float`, `accent_color: str`, `logo_image: ExtractedImage | None`, `logo_width_mm: float`, `logo_position: str`, `header_text: str`, `footer_cols: int`, `footer_1: str`, `footer_2: str`, `footer_3: str`, `sender_name: str`, `sender_address: str`, `sender_city: str`, `sender_contact: str`, `fold_marks: bool`

#### `class WordTemplateExtractorDialog(QDialog)` *(Z. 1264)*

3-Schritt-Dialog zum Extrahieren einer Word-Vorlage (.dotx/.docx) nach Typst.

- **`__init__(self, ctx: AppContext, parent: QWidget | None = None)`**
- **`load_word_file(self, path: Path) -> bool`**
  > Lädt und analysiert eine .dotx/.docx-Datei und befüllt die Felder.
- **`build_config(self) -> TemplateBuildConfig`**
  > Liest die aktuelle UI-Konfiguration als TemplateBuildConfig aus.

### Funktionen

- **`twips_to_mm(twips: int | float) -> float`** *(Z. 160)*
  > Wandelt OOXML-Twips (1/20 pt = 1/1440 Zoll) in Millimeter um.
- **`normalize_hex_color(value: str | None) -> str | None`** *(Z. 165)*
  > Bereinigt einen 6-stelligen Hex-Farbwert zu '#RRGGBB' oder None.
- **`sanitize_template_stem(raw_name: str, *, ensure_brief_prefix: bool = True) -> str`** *(Z. 179)*
  > Erzeugt einen sicheren Dateinamen-Stamm (ohne .typ).
- **`sanitize_asset_filename(raw_name: str) -> str`** *(Z. 196)*
  > Bereinigt einen Medien-Dateinamen auf einen sicheren Basisnamen.
- **`_detect_paper_name(width_mm: float, height_mm: float) -> str`** *(Z. 205)*
  > Ordnet erkannte Seitenmaße einem Typst-Standardformat zu.
- **`_parse_theme(root: ET.Element | None) -> tuple[str | None, str | None, list[str]]`** *(Z. 252)*
  > Liest Major-/Minor-Latin-Font und Akzentfarben aus word/theme/theme1.xml.
- **`_extract_paragraph_text(p_elem: ET.Element, *, skip_textboxes: bool = True) -> str`** *(Z. 315)*
  > Liest den reinen Text eines w:p-Elements ohne schwebende Textfelder und mc:Fallback.
- **`_extract_textboxes_from_root(root: ET.Element | None) -> list[str]`** *(Z. 345)*
  > Sammelt alle <w:txbxContent>-Textblöcke ohne mc:Fallback-Duplikate.
- **`_extract_footer_columns(root: ET.Element) -> list[str]`** *(Z. 372)*
  > Extrahiert 1–3 Spalten aus einer Word-Fußzeile (Tabellen bevorzugt).
- **`_extract_header_lines(root: ET.Element) -> list[str]`** *(Z. 419)*
  > Liest sichtbare Kopfzeilen-Absätze (auch aus Kopfzeilen-Tabellen).
- **`_is_unsafe_archive_member(name: str) -> bool`** *(Z. 444)*
  > Prüft auf Zip-Slip (.., führende Slashes, Windows-Laufwerke).
- **`extract_word_template(path: str | Path) -> WordTemplateData`** *(Z. 453)*
  > Analysiert eine .dotx- oder .docx-Datei vollständig per Python-Stdlib.
- **`config_from_word_data(data: WordTemplateData) -> TemplateBuildConfig`** *(Z. 715)*
  > Erstellt eine sinnvolle Start-Konfiguration aus den extrahierten Word-Daten.
- **`_typst_str(text: str) -> str`** *(Z. 756)*
  > Escaped einen Python-String sicher als Typst-String-Literal.
- **`_font_tuple_literal(primary_font: str) -> str`** *(Z. 768)*
  > Erzeugt eine sichere Typst-Font-Fallback-Liste.
- **`generate_typst_template(cfg: TemplateBuildConfig) -> str`** *(Z. 787)*
  > Erzeugt eine saubere, kommentierte Typst-Briefvorlage für SchreibmaschinePY.
- **`generate_abteilung_yaml(cfg: TemplateBuildConfig) -> str`** *(Z. 1120)*
  > Erzeugt ein kommentiertes abteilung.yaml-Grundgerüst passend zur Vorlage.
- **`save_extracted_template(cfg: TemplateBuildConfig, output_dir: str | Path, *, write_abteilung_yaml: bool = False) -> tuple[Path, Path | None, Path | None]`** *(Z. 1163)*
  > Speichert .typ-Vorlage, optionales Logo (<stem>_assets/) und optional abteilung.yaml.
- **`render_blindtext_preview_pdf(cfg: TemplateBuildConfig, output_pdf: str | Path, *, render_fn: Callable[..., object] | None = None) -> Path`** *(Z. 1216)*
  > Kompiliert die konfigurierte Vorlage mit deutschem Blindtext als Sichtprobe.
- **`register(ctx: AppContext) -> None`** *(Z. 1945)*
  > Registriert den Word-Briefvorlagen-Extraktor im Plugins-Menü und der Befehlspalette.
