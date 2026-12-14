# Tasks 015 — Word-Briefvorlagen-Extraktor (`word_zu_typst`)

- [x] **T1:** `core/exporter.py` um `get_user_typst_templates_dir()`, Benutzer-Vorlagen-Scan in `list_available_typst_templates()` und Kopieren von `<stem>_assets/` in `_export_typst_pdf()` erweitern.
- [x] **T2:** OOXML-Extraktor (`extract_word_template`, `twips_to_mm`, Theme-/Style-/Header-/Footer-/Textbox-/Media-Parser mit Zip-Slip-Schutz) in `plugins/word_zu_typst.py` implementieren.
- [x] **T3:** Typst-Vorlagengenerator (`generate_typst_template` für DIN 5008 Form B & Freies Layout, `generate_abteilung_yaml`, `save_extracted_template`, `render_blindtext_preview_pdf`) mit sicherem Typst-Escaping implementieren.
- [x] **T4:** PySide6-3-Schritt-Assistent (`WordTemplateExtractorDialog`) inkl. Farbwähler, Logo-Thumbnail, Textfeld-Kopierbereich, Live-Typst-Vorschau, Blindtext-PDF-Sicht-Test und `register(ctx)`/`on_unload` implementieren.
- [x] **T5:** Umfassende Tests in `tests/test_spec015_word_zu_typst.py` (OOXML-Parsing, Zip-Slip, OLE2-Fehler, Typst-Escaping, reale `typst`-PDF-Kompilierung beider Layouts, Benutzer-Vorlagen-Discovery, Dialog-Smoke-Test) schreiben und grün laufen lassen.
