# Plan 015 — Word-Briefvorlagen-Extraktor (`word_zu_typst`)

## 1. Architektur & Modulgrenzen

Gemäß Spec 015 und Verfassung (Artikel 2, 4, 6) trennen wir strikt zwischen:

1. **Kern-Erweiterung (minimal-invasiv) in `core/exporter.py`:**
   - `get_user_typst_templates_dir() -> Path`: Liefert `get_user_data_dir() / "templates"` (portable-safe gemäß Artikel 4).
   - `list_available_typst_templates(prefix: str = "") -> list[Path]`: Durchsucht zuerst `get_user_typst_templates_dir()` und danach `TEMPLATES_DIR` (`assets/templates/`), dedupliziert nach kleingeschriebenem Dateinamen (Benutzer-Vorlagen überschreiben gleichnamige Standardvorlagen), sortiert alphabetisch und wendet optional `prefix` an.
   - `Exporter._export_typst_pdf()`: Kopiert neben `*_style.typ` einen optionalen Geschwister-Asset-Ordner `template_src.parent / f"{template_src.stem}_assets"` nach `tmp_dir / f"{template_src.stem}_assets"`, sodass extrahierte Logos in Benutzer-Vorlagen direkt beim Brief-Export gefunden werden.

2. **Eigenständiges Migrations-Plugin `plugins/word_zu_typst.py` (Kategorie *Büro & Post*):**
   - **Datenmodelle (UI-frei, `dataclasses`):**
     - `ExtractedImage`: `archive_path`, `filename`, `ext`, `size_bytes`, `data: bytes`, `typst_supported: bool`, `warning: str`.
     - `WordTemplateData`: `source_path`, `page_width_mm`, `page_height_mm`, `paper_name`, `orientation`, `margin_top_mm`, `margin_right_mm`, `margin_bottom_mm`, `margin_left_mm`, `header_dist_mm`, `footer_dist_mm`, `font_family`, `font_size_pt`, `line_spacing`, `accent_color`, `detected_colors`, `header_lines`, `footer_columns` (1–3 Spalten), `textboxes`, `images`, `warnings`.
     - `TemplateBuildConfig`: editierbare Parameter für Schritt 2/3 (`layout_mode`: `"din5008"` | `"free"`, `template_stem`, Maße, Schrift, Farbe, Logo-Auswahl + Breite/Position, Kopf-/Fußzeilen, Absender-Defaults, Falzmarken).
   - **OOXML-Extraktor (reine Stdlib `zipfile` + `xml.etree.ElementTree`):**
     - `twips_to_mm(twips: int | float) -> float`: `round(twips / 1440.0 * 25.4, 1)`
     - `extract_word_template(path: Path) -> WordTemplateData`:
       - Prüft Dateiexistenz, erkennt OLE2-Header (`\xd0\xcf\x11\xe0`) für altes `.doc`/`.dot` mit hilfreicher Fehlermeldung, prüft gültiges ZIP.
       - Liest `word/theme/theme1.xml` für Major/Minor-Latin-Fonts (`a:majorFont/a:latin`, `a:minorFont/a:latin`) und `a:clrScheme/a:accent1..6`.
       - Liest `word/document.xml` → letztes `w:sectPr` (Seitenmaß `w:pgSz`, Ränder `w:pgMar`).
       - Liest `word/styles.xml` → `w:docDefaults` & Normal-Stil (`w:rFonts`, `w:sz`, `w:spacing`) + Überschriften-Farben (`Heading1`/`Überschrift 1`).
       - Liest `word/header*.xml` & `word/footer*.xml` → Absätze & Tabellen (`w:tbl/w:tr/w:tc` → Spalten-Extraktion auf 1–3 Spalten).
       - Sammelt alle `<w:txbxContent>` über `document.xml`, `header*.xml`, `footer*.xml` mit Deduplizierung (vermeidet doppelte Treffer durch `mc:AlternateContent` + VML-Fallback).
       - Liest `word/media/*` mit striktem **Zip-Slip-Schutz** (nur bereinigter Basisname, keine `..`/Pfadtrenner, Größenlimit 20 MB pro Bild) und kennzeichnet `.emf`/`.wmf`/`.bmp`/`.tif` als Warnung.
   - **Typst-Generator & Export-Helfer (UI-frei):**
     - `_typst_str(text: str) -> str`: Sicheres Escaping für Typst-String-Literale (`\`, `"`, Steuerzeichen).
     - `generate_typst_template(cfg: TemplateBuildConfig) -> str`:
       - Modus `"din5008"`: Erzeugt vollständige, kommentierte DIN-5008-Form-B-Vorlage kompatibel zu `brief_geschaeftlich.typ` (`sys.inputs`, Falz-/Lochmarken, Adressfenster, rechte Infospalte oder Kopfzeile, Logo-Default, 1–3-spaltige Fußzeile, Akzentfarbe, `table_style.typ`/`image_style.typ`, `#include "content.typ"`).
       - Modus `"free"`: Übernimmt die extrahierten Seitenmaße und Ränder direkt, bettet Logo, Kopfzeile, Akzentfarbe und Fußzeile ein und bleibt kompatibel zu `#include "content.typ"` sowie `sys.inputs`.
     - `generate_abteilung_yaml(cfg: TemplateBuildConfig) -> str`: Sauberes YAML-Grundgerüst mit Absender-, Kontakt-, Logo-, Farb- und Fußzeilen-Vorgaben.
     - `save_extracted_template(cfg: TemplateBuildConfig, output_dir: Path, *, write_abteilung_yaml: bool = False) -> tuple[Path, Path | None, Path | None]`: Schreibt `<stem>.typ`, kopiert ggf. das gewählte Logo nach `<output_dir>/<stem>_assets/<logo_name>` (Zip-Slip-geprüft) und optional `abteilung.yaml`.
     - `render_blindtext_preview_pdf(cfg: TemplateBuildConfig, output_pdf: Path, *, render_fn=None) -> Path`: Kompiliert die erzeugte `.typ`-Vorlage in einem temporären Arbeitsordner zusammen mit realistischem deutschem Blindtext (`content.typ`), den eingebetteten `table_style.typ`/`image_style.typ` aus `assets/templates/` und dem ausgewählten Logo via `ctx.render_typst` (bzw. `core.typst_runner.render_typst`).
   - **PySide6-3-Schritt-Dialog (`WordTemplateExtractorDialog`):**
     - Schritt 1 (Quelle laden): Dateiauswahl `.dotx`/`.docx`, Sofort-Analyse, Status-Karten & Warnungsbox.
     - Schritt 2 (Prüfen & Anpassen): `QTabWidget` mit 3 Unter-Reitern:
       1. *Layout & Design*: Basis-Layout (`DIN 5008 Form B` / `Freies Layout`), Vorlagenname, Papierformat & Ränder (mm), Schriftart, Schriftgröße, Zeilenabstand, Akzentfarbe (Hex + Swatches der gefundenen Word-Farben + `QColorDialog`), Logo-Auswahl mit Thumbnail-Vorschau, Breite & Position, Falzmarken.
       2. *Kopf-, Fußzeile & Textfelder*: Kopfzeilentext, Fußzeilen-Spaltenzahl (1–3) + 3 editierbare Spaltenfelder, sowie die Liste aller extrahierten `<w:txbxContent>`-Textfelder mit „Kopieren“- und „In Fußzeile/Kopfzeile übernehmen“-Aktionen.
       3. *Typst-Vorschau*: Live aktualisierte, kopierbare Vorschau des erzeugten `.typ`-Quellcodes.
     - Schritt 3 (Speichern & Sicht-Test): Zielordner (Default: `get_user_typst_templates_dir()`), Checkbox `abteilung.yaml`, Button **„Test-PDF mit Blindtext erstellen“** (öffnet PDF über `QDesktopServices.openUrl`), Button **„Vorlage speichern“**.
     - Theme-Anbindung über `ctx.theme` (konsistent mit `Theme.button_bg`, `input_bg`, `input_fg`, `bg`, `fg`).
   - **Plugin-Verdrahtung (`register(ctx)`):**
     - `PLUGIN_META` (Kategorie *Büro & Post*, Version `1.0.0`).
     - Registriert `ctx.add_command("word_zu_typst", "Briefvorlage aus Word (.dotx/.docx) extrahieren…", ..., menu="Extras")`.
     - `ctx.on_unload(...)` schließt ggf. offene Dialoge sauber.

---

## 2. Betroffene Dateien

- **Änderung:** `core/exporter.py` (`get_user_typst_templates_dir`, `list_available_typst_templates`, Kopieren von `<stem>_assets` in `_export_typst_pdf`).
- **Neu:** `plugins/word_zu_typst.py`.
- **Neu:** `tests/test_spec015_word_zu_typst.py`.

---

## 3. Verifikation

- Automatisierte Tests (`uv run --no-sync pytest tests/test_spec015_word_zu_typst.py`):
  1. Synthetische `.dotx`/`.docx`-ZIPs (inkl. `document.xml`, `styles.xml`, `theme1.xml`, `header1.xml`, 3-spaltige Tabelle in `footer1.xml`, `mc:AlternateContent`-Textfeld-Duplikat, PNG-Logo + EMF-Warnung).
  2. Zip-Slip-Schutz (`../../evil.png` wird auf sicheren Dateinamen neutralisiert bzw. blockiert) und freundliche Ablehnung von OLE2-`.doc`.
  3. Typst-Escaping für Sonderzeichen (`#`, `$`, `@`, `"`, `\`) in Kopf-/Fußzeile und Absender.
  4. Echte Kompilierung beider Modi (**DIN 5008 Form B** und **Freies Layout**) mit lokalem `typst` → gültiges `%PDF-`-Ergebnis!
  5. Benutzer-Vorlagen-Discovery (`list_available_typst_templates(prefix="brief")` findet `brief_firma.typ` aus temporärem `user_data_dir/templates`).
  6. Dialog-Smoke-Test (PySide6 headless/offscreen: Öffnen, Analyse einer synthetischen `.dotx`, Live-Vorschau, Speichern inkl. `abteilung.yaml` und `_assets/`).
