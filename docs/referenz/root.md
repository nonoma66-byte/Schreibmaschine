# Code-Referenz: Einstieg & Werkzeuge (`root` / `tools/`)

> **Version:** `v5.0.0.0` | **Module:** 3 | [← Zurück zum Index](../CODE_REFERENZ.md)

Startskripte im Projektstamm sowie Entwickler-Werkzeuge unter `tools/`.

## Inhaltsverzeichnis

- [`generate_theme_sounds.py`](#generate-theme-soundspy) (194 Z.)
- [`main.py`](#mainpy) (149 Z.)
- [`tools/generate_docs.py`](#toolsgenerate-docspy) (889 Z.) — AST- & Typst-Dokumentationsgenerator für SchreibmaschinePY.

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
