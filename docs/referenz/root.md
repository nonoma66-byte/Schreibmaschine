# Code-Referenz: Einstieg & Werkzeuge (`root` / `tools/`)

> **Version:** `v5.6.0.0` | **Module:** 5 | [← Zurück zum Index](../CODE_REFERENZ.md)

Startskripte im Projektstamm sowie Entwickler-Werkzeuge unter `tools/`.

## Inhaltsverzeichnis

- [`generate_textures.py`](#generate-texturespy) (604 Z.)
- [`generate_theme_sounds.py`](#generate-theme-soundspy) (252 Z.)
- [`main.py`](#mainpy) (149 Z.)
- [`tools/generate_docs.py`](#toolsgenerate-docspy) (889 Z.) — AST- & Typst-Dokumentationsgenerator für SchreibmaschinePY.
- [`tools/record_demo_webp.py`](#toolsrecord-demo-webppy) (277 Z.) — Nimmt einen kurzen, animierten WebP-Demo-Film eines SchreibmaschinePY-Themes auf

---

## `generate_textures.py`

### Funktionen

- **`_sample_periodic(grid: list[list[float]], x: int, y: int, tile: int = TILE_SIZE) -> float`** *(Z. 38)*
  > Bilineares, mathematisch nahtloses Torus-Sampling auf einem periodischen Gitter.
- **`_fbm_field(octaves: list[tuple[int, float, int]], tile: int = TILE_SIZE) -> list[float]`** *(Z. 60)*
  > Erzeugt ein periodisches 2D-Rauschfeld in [0.0, 1.0] über mehrere Oktaven.
- **`make_paper_buetten(out_dir: Path = PAPER_DIR) -> Path`** *(Z. 96)*
  > Feines Bütten-/Archivpapier mit dezentem Korn und zarten eingestreuten Fasern (6–11 % Alpha).
- **`make_paper_pergament(out_dir: Path = PAPER_DIR) -> Path`** *(Z. 130)*
  > Weich wolkiges Pergamentkorn (7–13 % Alpha).
- **`make_paper_akte(out_dir: Path = PAPER_DIR) -> Path`** *(Z. 146)*
  > Raues Akten-/Recyclingpapier mit feinem Korn und zarten Sprenkeln (7–14 % Alpha).
- **`make_paper_techgrid(out_dir: Path = PAPER_DIR) -> Path`** *(Z. 170)*
  > Hauchfeines technisches Koordinatenraster für Sci-Fi / Notizen (6–11 % Alpha).
- **`make_desk_filz(out_dir: Path = DESK_DIR) -> Path`** *(Z. 193)*
  > Gewebter Archiv-Filz mit feiner Textilstruktur (7–13 % Alpha).
- **`make_desk_holz(out_dir: Path = DESK_DIR) -> Path`** *(Z. 213)*
  > Nahtlose dunkle Werkbank-/Holzmaserung (8–14 % Alpha).
- **`make_desk_schiefer(out_dir: Path = DESK_DIR) -> Path`** *(Z. 236)*
  > Feine Beton-/Schiefer-Oberfläche (7–13 % Alpha).
- **`make_desk_carbon(out_dir: Path = DESK_DIR) -> Path`** *(Z. 254)*
  > Nahtloses diagonales Carbon-Köpergewebe (8–14 % Alpha).
- **`_save_corner_quad(base_tl: QImage, deco_dir: Path, prefix: str, *, overwrite_existing: bool = False) -> list[Path]`** *(Z. 288)*
  > Speichert eine 256×256 Oben-Links-Ecke sowie die exakt gespiegelten Varianten tr/bl/br.
- **`_make_corner_historiker() -> QImage`** *(Z. 315)*
  > Klassische Messing-Buchecke mit doppelter Zierlinie & Eckrosette (256×256 RGBA, oben links).
- **`_make_corner_steampunk() -> QImage`** *(Z. 375)*
  > Genietete Messing-Eckplatte mit ineinandergreifendem Zahnrad (256×256 RGBA, oben links).
- **`_make_corner_scifi() -> QImage`** *(Z. 460)*
  > Cyan-HUD-Eckmodul mit Doppelkontur, Ticks und Status-Punkt (256×256 RGBA, oben links).
- **`_make_corner_krimi() -> QImage`** *(Z. 510)*
  > Dunkle Akten-/Fotoecke mit karmesinrotem Dossier-Streifen (256×256 RGBA, oben links).
- **`generate_theme_corner_decos(deco_dir: Path = DECO_DIR) -> list[Path]`** *(Z. 552)*
  > Erzeugt 4 themenspezifische 4-Ecken-Sets (je tl/tr/bl/br, 256×256 RGBA-PNG).
- **`generate_all_textures(paper_dir: Path = PAPER_DIR, desk_dir: Path = DESK_DIR, deco_dir: Path = DECO_DIR) -> list[Path]`** *(Z. 563)*
  > Erzeugt alle 8 Start-Texturen sowie die 4 themenspezifischen 4-Ecken-Deko-Sets.

---

## `generate_theme_sounds.py`

### Funktionen

- **`save_wav(filename: str, samples: list[float]) -> None`** *(Z. 13)*
  > speichert als WAV-Audio ins /assets/sound
- **`lowpass(samples: list[float], alpha: float) -> list[float]`** *(Z. 29)*
  > LOW-Pass Filter
- **`make_buero() -> None`** *(Z. 39)*
  > Sound für das Büro-Theme: Sehr dezenter, weicher Laptop-/Bürotastatur-Klick + Sanfter, unaufdringlicher Büro-Ping
- **`make_historiker() -> None`** *(Z. 53)*
  > Sound für das Historiker-Theme: Trockener, klassischer mechanischer Anschlag (Erika / Olympia) + Helle, klare Messing-Klingel
- **`make_steampunk() -> None`** *(Z. 79)*
  > Sound für das Steampunk-Theme: Schwerer, tiefer Messing-/Zahnrad-Anschlag + Dumpfe, warme Messingglocke
- **`make_scifi() -> None`** *(Z. 105)*
  > Sound für das SciFy-Theme: Kurzer, trockener Laser-Zirp (Frequenz-Sweep von 2600 Hz -> 420 Hz) + Subtiler Raumschiff-Sonar-/Terminal-Doppelping für Enter
- **`make_krimi() -> None`** *(Z. 132)*
  > Sound für das Krimi-Theme: Harter, metallischer Noir-Anschlag + Scharfe, knackige Metallklingel
- **`make_daisywheel() -> None`** *(Z. 157)*
  > Schnelles elektrisches 80er-Typenrad-Klacken (kurzes Anlauf-Tick + präziser Hammer + Klassischer 80er-Jahre-Elektronik-Piep
- **`make_christmas() -> None`** *(Z. 187)*
  > Sound für das Weihnachts-Theme: Klassischer mechanischer Schreibmaschinen-Anschlag + festliches Weihnachtsglöckchen.

---

## `main.py`

### Funktionen

- **`_setup_error_logging() -> logging.Logger | None`** *(Z. 19)*
  > Richtet ein rotierendes error.log im Benutzerverzeichnis ein (Portable- & Nuitka-sicher).
- **`_extract_startup_target(args: list[str]) -> Path | None`** *(Z. 84)*
  > Liest eine per Doppelklick oder Kommandozeile übergebene Datei (.dj/.djpr) oder einen Projektordner aus.
- **`main()`** *(Z. 99)*

---

## `tools/generate_docs.py`

AST- & Typst-Dokumentationsgenerator für SchreibmaschinePY.

Erzeugt eine nach Projektbereichen getrennte Code- und Vorlagen-Referenz
(reine Python-Standardbibliothek, 100 % offline, deterministisch ohne Zeitstempel):
  - docs/CODE_REFERENZ.md        (kompakter Übersichts-Index)
  - docs/referenz/root.md        (Einstiegspunkte & Werkzeuge im Root / tools/)
  - docs/referenz/core.md        (Kernmodule unter core/)
  - docs/referenz/ui.md          (PySide6-Oberfläche unter ui/)
  - docs/referenz/plugins.md     (Plugins unter plugins/ inkl. PLUGIN_META-Tabelle)
  - docs/referenz/assets.md      (Typst-Vorlagen unter assets/templates/ & Asset-Inventar)

Optionale README-Synchronisation (--sync-readme):
  - Aktualisiert Versions-Badges & Überschriften in README.md / README.en.md aus snap_config.ini
  - Aktualisiert markierte Blöcke (<!-- AUTO:PLUGINS:START --> ... <!-- AUTO:PLUGINS:END -->
    sowie <!-- AUTO:RECENT:START --> ... <!-- AUTO:RECENT:END --> in README.md aus 02_CHANGELOG.md)

Aufruf:
  uv run python tools/generate_docs.py
  uv run python tools/generate_docs.py --sync-readme
  uv run python tools/generate_docs.py --check

### Klassen

#### `class PyFuncInfo` *(dataclass)* *(Z. 144)*

- **Felder:** `name: str`, `signature: str`, `doc: str`, `lineno: int`, `is_private: bool`

#### `class PyClassInfo` *(dataclass)* *(Z. 153)*

- **Felder:** `name: str`, `bases: list[str]`, `doc: str`, `lineno: int`, `is_dataclass: bool`, `fields: list[tuple[str, str]]`, `methods: list[PyFuncInfo]`

#### `class PyModuleInfo` *(dataclass)* *(Z. 164)*

- **Felder:** `rel_path: str`, `doc: str`, `classes: list[PyClassInfo]`, `functions: list[PyFuncInfo]`, `plugin_meta: dict[str, Any] | None`, `line_count: int`

#### `class TypstFuncInfo` *(dataclass)* *(Z. 400)*

- **Felder:** `name: str`, `params: str`, `comment: str`, `lineno: int`

#### `class TypstTemplateInfo` *(dataclass)* *(Z. 408)*

- **Felder:** `rel_path: str`, `header_doc: str`, `imports: list[str]`, `params: list[Any]`, `sys_inputs: list[tuple[str, str]]`, `functions: list[TypstFuncInfo]`, `line_count: int`

### Funktionen

- **`read_project_version() -> tuple[str, str]`** *(Z. 52)*
  > Liest Projektname und Version aus snap_config.ini (Single Source of Truth).
- **`parse_python_module(path: Path) -> PyModuleInfo`** *(Z. 173)*
  > Analysiert eine Python-Datei rein statisch per ast.parse (ohne Import-Seiteneffekte).
- **`render_python_section(title: str, subtitle: str, modules: list[PyModuleInfo], version: str, *, include_plugin_table: bool = False) -> str`** *(Z. 254)*
- **`_extract_typst_sys_inputs(src: str) -> list[tuple[str, str]]`** *(Z. 352)*
  > Extrahiert alle sys.inputs.at("key", default: ...) mit balancierten Klammern.
- **`_extract_typst_fn_params(lines: list[str], start_idx: int) -> str`** *(Z. 418)*
  > Sammelt (auch mehrzeilige) Funktionsparameter bis zur schließenden Klammer.
- **`parse_typst_template(path: Path) -> TypstTemplateInfo`** *(Z. 443)*
  > Analysiert eine .typ-Vorlage statisch (Kopfkommentar, Imports, @param, sys.inputs, #let-Funktionen).
- **`render_assets_section(templates: list[TypstTemplateInfo], version: str) -> str`** *(Z. 520)*
- **`render_index(name: str, version: str, counts: dict[str, int]) -> str`** *(Z. 609)*
- **`_extract_latest_changelog_bullets(max_items: int = 6) -> tuple[str, list[str]]`** *(Z. 647)*
  > Liest den obersten Release-Block aus 02_CHANGELOG.md.
- **`sync_readme_file(path: Path, version: str, plugin_modules: list[PyModuleInfo], *, lang: str, check_only: bool = False) -> tuple[bool, list[str]]`** *(Z. 700)*
  > Synchronisiert Version & optionale AUTO-Marker in README.md / README.en.md.
- **`_write_or_check(path: Path, content: str, check_only: bool) -> bool`** *(Z. 761)*
  > Schreibt Datei bei Bedarf und meldet True, falls der Inhalt abweicht/geändert wurde.
- **`collect_and_generate(*, sync_readme: bool = False, check_only: bool = False) -> int`** *(Z. 772)*
- **`main(argv: list[str] | None = None) -> int`** *(Z. 870)*

---

## `tools/record_demo_webp.py`

Nimmt einen kurzen, animierten WebP-Demo-Film eines SchreibmaschinePY-Themes auf
(inkl. Live-Tippen, fliegender Typenhebel, Einschlag-Fünkchen, Lineal-Auswahl-Schieber
und Schreibtisch-Deko).

Voraussetzung: ffmpeg mit libwebp im PATH.
Beispiel:
    uv run python tools/record_demo_webp.py
    uv run python tools/record_demo_webp.py --theme scifi --out docs/demo_scifi.webp

### Funktionen

- **`build_demo_editor(theme_key: str, width: int, height: int) -> tuple[TypewriterEditor, PluginManager]`** *(Z. 39)*
- **`record_demo_webp(*, theme_key: str = 'steampunk', headline: str = '# SchreibmaschinePY', line_text: str = 'Developed by Gemini and a Human', footnote_text: str = 'https://nonoma66-byte.github.io', out_path: Path = …, width: int = 1280, height: int = 720, out_width: int = 960, fps: int = 20, quality: int = 74, preview_frame_out: Path | None = None) -> Path`** *(Z. 99)*
- **`main() -> None`** *(Z. 245)*
