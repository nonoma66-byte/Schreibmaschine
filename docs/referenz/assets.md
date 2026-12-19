# Code-Referenz: Assets & Typst-Vorlagen (`assets/`)

> **Version:** `v5.6.0.0` | **Typst-Vorlagen:** 10 | [← Zurück zum Index](../CODE_REFERENZ.md)

Automatisch aus den `.typ`-Vorlagen (`assets/templates/`) sowie der Ordnerstruktur unter `assets/` generiert.

## Inhaltsverzeichnis (Typst-Vorlagen)

- [`assets/templates/brief_din5008.typ`](#assetstemplatesbrief-din5008typ) (122 Z.) — SchreibmaschinePY — Geschäftsbrief & Privatbrief nach DIN 5008 (Form B)
- [`assets/templates/brief_geschaeftlich.typ`](#assetstemplatesbrief-geschaeftlichtyp) (160 Z.) — SchreibmaschinePY — Geschäftsbrief (DIN 5008 Form B) mit durchgehender rechter Info-Spalte
- [`assets/templates/buch_artikel_a4.typ`](#assetstemplatesbuch-artikel-a4typ) (422 Z.) — SchreibmaschinePY — Schlichte DIN-A4-Artikel-Vorlage (KOMA scrartcl-Stil)
- [`assets/templates/buch_druck.typ`](#assetstemplatesbuch-drucktyp) (297 Z.) — SchreibmaschinePY — Parametrisierbare Buchdruck-Vorlage (Typst)
- [`assets/templates/buch_jahrbuch.typ`](#assetstemplatesbuch-jahrbuchtyp) (414 Z.) — SchreibmaschinePY — Universelle Jahrbuch- & Sammelband-Vorlage (Typst)
- [`assets/templates/feinsatz.typ`](#assetstemplatesfeinsatztyp) (130 Z.) — SchreibmaschinePY — Modulare Feinsatz- & Typografie-Bausteine
- [`assets/templates/formel_style.typ`](#assetstemplatesformel-styletyp) (62 Z.) — SchreibmaschinePY — Formel-Bausteine (Nummerierte Gleichungen & Legenden)
- [`assets/templates/image_style.typ`](#assetstemplatesimage-styletyp) (334 Z.) — SchreibmaschinePY — Zentrales Abbildungs-Styling (Rahmen & Ausnahmen)
- [`assets/templates/jahrbuch_bausteine.typ`](#assetstemplatesjahrbuch-bausteinetyp) (450 Z.) — SchreibmaschinePY — Modulare Jahrbuch- & Sammelband-Bausteine
- [`assets/templates/table_style.typ`](#assetstemplatestable-styletyp) (278 Z.) — SchreibmaschinePY — Zentrales Tabellen-Styling für Buchdruck & Geschäftsbriefe

---

## `assets/templates/brief_din5008.typ`

SchreibmaschinePY — Geschäftsbrief & Privatbrief nach DIN 5008 (Form B)

- **Imports:** `table_style.typ` (apply-table-style), `image_style.typ` (apply-image-style, no-frame)

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `sender_name` | `"Max Mustermann"` |
| `sender_address` | `"Musterstraße 1 · 06844 Dessau-Roßlau"` |
| `sender_contact` | `""` |
| `recipient` | `"Empfänger\nMusterstraße 2\n12345 Musterstadt"` |
| `subject` | `"Betreff"` |
| `date` | `datetime.today().display("[day].[month].[year]")` |
| `reference` | `""` |
| `footer` | `""` |
| `logo` | `""` |
| `font_size` | `"10.5"` |
| `lang` | `"de"` |
| `fold_marks` | `"true"` |

---

## `assets/templates/brief_geschaeftlich.typ`

SchreibmaschinePY — Geschäftsbrief (DIN 5008 Form B) mit durchgehender rechter Info-Spalte

- **Imports:** `table_style.typ` (apply-table-style), `image_style.typ` (apply-image-style, no-frame)

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `sender_name` | `"Max Mustermann"` |
| `sender_address` | `"Musterstraße 1"` |
| `sender_city` | `"06844 Dessau-Roßlau"` |
| `sender_country` | `""` |
| `sender_contact` | `""` |
| `recipient_name` | `""` |
| `recipient_street` | `""` |
| `recipient_city` | `""` |
| `recipient_country` | `""` |
| `recipient` | `""` |
| `subject` | `"Betreff"` |
| `date` | `datetime.today().display("[day].[month].[year]")` |
| `reference` | `""` |
| `logo` | `""` |
| `footer_cols` | `"1"` |
| `footer_1` | `sys.inputs.at("footer", default: "")` |
| `footer` | `""` |
| `footer_2` | `""` |
| `footer_3` | `""` |
| `font_size` | `"10.5"` |
| `lang` | `"de"` |
| `fold_marks` | `"true"` |

---

## `assets/templates/buch_artikel_a4.typ`

SchreibmaschinePY — Schlichte DIN-A4-Artikel-Vorlage (KOMA scrartcl-Stil)
Ablage: assets/templates/buch_artikel_a4.typ
Ohne Titelei-Ballast und ohne erzwungene Seitenumbrüche vor Überschriften.
Ideal für Aufsätze, Handbücher, Protokolle, Gutachten und Alltagstexte.
Alle Optionen lassen sich direkt über --input (Export-Dialog / D3-Rückkanal)
oder bequem hier im Kopfbereich anpassen.

- **Imports:** `table_style.typ` (apply-table-style), `image_style.typ` (apply-image-style)

### Deklarative `@param`-Optionen (Export-Dialog)

| Schlüssel | Typ | Beschriftung | Standard | Gruppe |
| :--- | :--- | :--- | :--- | :--- |
| `font_family` | `choice(serif, sans, cmr)` | Schriftfamilie | `serif` | Typografie |
| `heading_font` | `choice(match, sans, serif)` | Überschriften-Schrift | `match` | Typografie |
| `par_style` | `choice(halfskip, indent)` | Absatzstil | `halfskip` | Typografie |
| `justify` | `bool` | Blocksatz | `true` | Typografie |
| `heading_numbering` | `choice(none, 1.1)` | Kapitelnummerierung | `none` | Struktur |
| `header_mode` | `choice(none, title, section, custom)` | Kopfzeile | `none` | Kopf- & Fußzeile |
| `header_text` | `str` | Eigener Kopfzeilentext | `` | Kopf- & Fußzeile |
| `header_rule` | `bool` | Trennlinie unter Kopfzeile | `true` | Kopf- & Fußzeile |
| `page_num_pos` | `choice(bottom-center, bottom-right, top-right, none)` | Seitenzahl-Position | `bottom-center` | Kopf- & Fußzeile |
| `page_num_style` | `choice(1, of)` | Seitenzahl-Stil | `1` | Kopf- & Fußzeile |
| `page_num_first` | `bool` | Seitenzahl auf Seite 1 | `true` | Kopf- & Fußzeile |
| `start_page` | `int(1..9999)` | Startseitenzahl | `1` | Kopf- & Fußzeile |
| `margin_top` | `float(8..45)` | Rand oben (mm) | `25` | Seitenränder |
| `margin_bottom` | `float(8..45)` | Rand unten (mm) | `25` | Seitenränder |
| `frame_images` | `bool` | Bilder fein rahmen (0,4 pt) | `true` | Typografie |

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `paper` | `"a4"` |
| `lang` | `"de"` |
| `cmyk_black` | `"false"` |
| `title` | `""` |
| `subtitle` | `""` |
| `author` | `""` |
| `imprint` | `""` |
| `frontmatter` | `"false"` |
| `toc` | `"false"` |
| `font_family` | `"serif"` |
| `heading_font` | `"match"` |
| `par_style` | `"halfskip"` |
| `justify` | `"true"` |
| `heading_numbering` | `"none"` |
| `header_mode` | `"none"` |
| `header_text` | `""` |
| `header_rule` | `"true"` |
| `page_num_pos` | `"bottom-center"` |
| `page_num_style` | `"1"` |
| `page_num_first` | `"true"` |
| `notes_mode` | `"footnotes"` |
| `endnotes_links` | `"true"` |
| `endnotes_title` | `""` |

### Öffentliche Funktionen & Makros

- **`#render_endnotes(as_chapter_end: false)`** *(Z. 230)*
  > --- 5. Fußnoten (umbrechbar mit hängendem Einzug) & Endnoten ---

---

## `assets/templates/buch_druck.typ`

SchreibmaschinePY — Parametrisierbare Buchdruck-Vorlage (Typst)
Ablage: assets/templates/buch_druck.typ
Alle Werte lassen sich über den Export-Dialog (--input) oder direkt hier anpassen.

- **Imports:** `table_style.typ` (apply-table-style), `image_style.typ` (apply-image-style)

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `paper` | `"a5"` |
| `columns` | `"1"` |
| `font_size` | `"10.5"` |
| `margin_inside` | `"20"` |
| `margin_outside` | `"16"` |
| `margin_top` | `"18"` |
| `margin_bottom` | `"20"` |
| `bleed_mm` | `"0"` |
| `cmyk_black` | `"false"` |
| `lang` | `"de"` |
| `title` | `""` |
| `subtitle` | `""` |
| `author` | `""` |
| `imprint` | `""` |
| `frontmatter` | `"true"` |
| `toc` | `"false"` |
| `toc_depth` | `"2"` |
| `notes_mode` | `"footnotes"` |
| `endnotes_links` | `"true"` |
| `endnotes_title` | `""` |

### Öffentliche Funktionen & Makros

- **`#render_endnotes(as_chapter_end: false)`** *(Z. 31)*

---

## `assets/templates/buch_jahrbuch.typ`

SchreibmaschinePY — Universelle Jahrbuch- & Sammelband-Vorlage (Typst)
Ablage: assets/templates/buch_jahrbuch.typ
Vollständig parametrisiert über Export-Dialog & plugins/jahrbuch.py (projekt.yaml)

- **Imports:** `table_style.typ` (apply-table-style), `image_style.typ` (apply-image-style, no-frame), `jahrbuch_bausteine.typ` (*)

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `paper` | `"jahrbuch"` |
| `columns` | `"1"` |
| `font_size` | `"10"` |
| `lang` | `"de"` |
| `series_title` | `sys.inputs.at("title", default: "Jahrbuch")` |
| `title` | `"Jahrbuch"` |
| `subtitle` | `""` |
| `volume` | `sys.inputs.at("band", default: "")` |
| `band` | `""` |
| `year` | `sys.inputs.at("jahr", default: "")` |
| `jahr` | `""` |
| `editor` | `sys.inputs.at("author", default: "")` |
| `author` | `""` |
| `imprint` | `""` |
| `publisher_info` | `""` |
| `issn` | `""` |
| `isbn` | `""` |
| `signet` | `""` |
| `frontmatter` | `"false"` |
| `toc` | `"false"` |
| `footnote_relax` | `"true"` |
| `bleed_mm` | `"0"` |
| `margin_mode` | `"auto"` |
| `div` | `"10"` |
| `bcor` | `"4"` |
| `margin_inside` | `"23"` |
| `margin_outside` | `"30"` |
| `margin_top` | `"20"` |
| `margin_bottom` | `"34"` |

---

## `assets/templates/feinsatz.typ`

SchreibmaschinePY — Modulare Feinsatz- & Typografie-Bausteine
Ablage: assets/templates/feinsatz.typ
Wird von plugins/feinsatz.py automatisch über ExportOptions.typst_imports
eingebunden und funktioniert mit jeder Typst-Vorlage (Buch, Jahrbuch, Brief).

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `feinsatz_sperren_tracking` | `"0.12"` |
| `feinsatz_sperren_spacing` | `"140"` |
| `feinsatz_versalien_scale` | `"0.92"` |
| `feinsatz_versalien_tracking` | `"0.06"` |
| `feinsatz_kap_tracking` | `"0.05"` |
| `feinsatz_eng_tracking` | `"-0.015"` |
| `feinsatz_leerzeile` | `"1.0"` |
| `feinsatz_block_gap` | `"0.9"` |

### Öffentliche Funktionen & Makros

- **`#sperren(body)`** *(Z. 20)*
  > Klassischer Sperrsatz ohne Ligaturen und mit leicht erhöhtem Wortabstand
- **`#versalien(body)`** *(Z. 28)*
  > Leicht verkleinerte, spationierte Versalien (z. B. für Abkürzungen wie DIN, ISBN, LASA)
- **`#kapitaelchen(body)`** *(Z. 35)*
  > Spationierte Kapitälchen (z. B. für Personennamen oder Rubriken)
- **`#kein_umbruch(body)`** *(Z. 41)*
  > Geschützte Inline-Box gegen Zeilenumbruch (Signaturen, Namenskürzel, Daten)
- **`#eng(body)`** *(Z. 44)*
  > Minimal engerer Satz (unauffälliger Mikroschubs gegen einzelne Hurenkind-Zeilen)
- **`#unterstrichen(body)`** *(Z. 50)*
  > Sauberes Unterstreichen im Fließtext (strikt getrennt von Lektorats-{+Einfügen+})
- **`#zusammenhalten(body)`** *(Z. 55)*
  > Verhindert Seitenumbruch innerhalb des Blocks (z. B. kurzes Gedicht, Signaturblock)
- **`#kein_einzug(body)`** *(Z. 64)*
  > Absatz / Block ohne Erstzeileneinzug (wie \noindent in LaTeX)
- **`#ausrichten_rechts(body)`** *(Z. 70)*
  > Manuelle Ausrichtung trotz globalem Blocksatz (mit sauberem vertikalem Abstand)
- **`#ausrichten_zentriert(body)`** *(Z. 77)*
- **`#ausrichten_links(body)`** *(Z. 84)*
- **`#vers(body)`** *(Z. 93)*
- **`#vers_zentriert(body)`** *(Z. 103)*
- **`#leerzeile(hoehe: auto)`** *(Z. 114)*
- **`#halbe_leerzeile()`** *(Z. 118)*
- **`#seitenumbruch()`** *(Z. 122)*
- **`#rechte_seite()`** *(Z. 126)*

---

## `assets/templates/formel_style.typ`

SchreibmaschinePY — Formel-Bausteine (Nummerierte Gleichungen & Legenden)
Ablage: assets/templates/formel_style.typ
Wird über ExportOptions.typst_imports automatisch in content.typ eingebunden.

### Öffentliche Funktionen & Makros

- **`#sm_formel(body, nummeriert: true, beschriftung: none, label_name: none, supplement: [Gl.])`** *(Z. 27)*

---

## `assets/templates/image_style.typ`

SchreibmaschinePY — Zentrales Abbildungs-Styling (Rahmen & Ausnahmen)
Nutzt echte Außenrahmen-Geometrie (analog zu LaTeX \fbox mit fboxsep=0pt).

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `frame_images` | `sys.inputs.at("image_frame", default: "")` |
| `image_frame` | `""` |
| `image_frame_width` | `""` |
| `image_frame_color` | `"cmyk"` |

### Öffentliche Funktionen & Makros

- **`#no-frame(body)`** *(Z. 24)*
- **`#frame-box(body, stroke_w: default_frame_width, stroke_col: cmyk(0%, 0%, 0%, 100%))`** *(Z. 31)*
  > Zeichnet einen exakt anliegenden Außenrahmen ohne Überlappung mit dem Bild
- **`#apply-image-style(doc, default_frame: true)`** *(Z. 40)*
- **`#wrap-content(fig, body, align: top + left, column-gutter: 4.5mm, row-gutter: 0.35em)`** *(Z. 166)*
  > Reiner Offline-Ersatz für wrap-content (kompatible Signatur zu @preview/wrap-it)

---

## `assets/templates/jahrbuch_bausteine.typ`

SchreibmaschinePY — Modulare Jahrbuch- & Sammelband-Bausteine
Ablage: assets/templates/jahrbuch_bausteine.typ
Wird über ExportOptions.typst_imports automatisch in content.typ eingebunden
und bietet auch in Standard-Buchvorlagen einen sauberen neutralen Fallback.

- **Imports:** `image_style.typ` (no-frame, frame-box, wrap-content)

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `series_title` | `sys.inputs.at("title", default: "")` |
| `title` | `""` |
| `volume` | `sys.inputs.at("band", default: "")` |
| `band` | `""` |
| `year` | `sys.inputs.at("jahr", default: "")` |
| `jahr` | `""` |

### Öffentliche Funktionen & Makros

- **`#jb_zeilen(txt)`** *(Z. 11)*
  > Wandelt "\" in echte Zeilenumbrüche (für Titelblatt & Beitragskopf) bzw. Leerzeichen (für Verzeichnisse)
- **`#jb_einzeilig(txt)`** *(Z. 12)*
- **`#satzspiegel(width, height, div: 10, bcor: 0mm)`** *(Z. 19)*
  > 1. Automatische Satzspiegel-Berechnung (KOMA-Script DIV-Prinzip + BCOR)
- **`#start_rechts()`** *(Z. 34)*
  > 2. Rechter Seitenstart (nativ über pagebreak(to: "odd"), ohne Layout-Schleife) Markiert übersprungene linke Vakatseiten über ein Label-Paar für den Footer.
- **`#beitrag(rubrik: "Aufsätze", autor: "", autor_sort: auto, ort: "", titel: "", untertitel: "", reihe: auto, band: auto, jahr: auto)`** *(Z. 43)*
  > 3. Beitragskopf (ersetzt manuelle Kapitelköpfe & Zähler-Resets)
- **`#bild(pfad, beschreibung, quelle: none, width: 100%, rahmen: true, placement: auto)`** *(Z. 155)*
  > Einzelbild: #bild("bilder/x.jpg", [Beschreibung], quelle: [Quelle: ...], width: 80%, rahmen: true)
- **`#bildreihe(eintraege, beschreibung, quelle: none, hoehe: 4.5cm, abstand: 3.5mm, zeilenabstand: 4.5mm, buchstaben: true, rahmen: true, modus: "klassisch", ausrichtung: bottom, spalten: auto, placement: auto)`** *(Z. 189)*
- **`#umfluss(pfad, body, breite: 3.8cm, seite: left, abstand: 4.5mm, rahmen: true, versatz: 0.22em, oben: 0.62em, unten: 0pt)`** *(Z. 412)*
  > Textumflossenes Bild (z. B. Buchcover bei Rezensionen, bündig zur Textoberkante)
- **`#korrespondenz(..zeilen, label: "Korrespondenzanschrift:")`** *(Z. 443)*
  > 5. Korrespondenzanschrift am Beitragsende

---

## `assets/templates/table_style.typ`

SchreibmaschinePY — Zentrales Tabellen-Styling für Buchdruck & Geschäftsbriefe
Unterstützt ein- und mehrzeilige Tabellenköpfe (table.header), verbundene Zellen
(colspan/rowspan) sowie optionale Pro-Tabelle-Stilüberschreibungen via #with-table-style(...).

### Unterstützte `sys.inputs`

| Schlüssel | Standardwert |
| :--- | :--- |
| `table_border` | `"booktabs"` |
| `table_zebra` | `"none"` |
| `table_header_bg` | `"#EAE6DC"` |
| `table_zebra_bg` | `"#F5F3EE"` |
| `table_footer_hl` | `"false"` |
| `table_density` | `"normal"` |
| `table_caption_pos` | `"top"` |
| `table_full_width` | `"true"` |

### Öffentliche Funktionen & Makros

- **`#with-table-style(border: auto, zebra: auto, header_bg: auto, zebra_bg: auto, density: auto, stroke_width: auto, caption_pos: auto, full_width: auto, footer_hl: auto, body)`** *(Z. 17)*
  > Optionale Pro-Tabelle-Überschreibungen (nicht gesetzte Parameter erben den Dokument-Standard)
- **`#apply-table-style(doc)`** *(Z. 120)*

---

## Asset-Inventar (`assets/`)

| Unterordner | Anzahl Dateien | Beispiele |
| :--- | ---: | :--- |
| `assets/bin/` | 3 | `cook2json.exe`, `README.txt`, `taxolang.exe` |
| `assets/chassis/` | 10 | `christmas_chassis.png`, `daisywheel_chassis.jpg`, `daisywheel_chassis.png`, `krimi_chassis.jpg`, `krimi_chassis.png`, … (+5) |
| `assets/csl/` | 4 | `deutsche-sprache.csl`, `deutsches-archaologisches-institut-romisch-germanische-kommission-author-date.csl`, `stadtarchiv.csl`, `stadtarchiv_lang.csl` |
| `assets/deco/` | 28 | `deco_christmas_bl.png`, `deco_christmas_br.png`, `deco_christmas_tl.png`, `deco_christmas_tr.png`, `deco_historiker_bl.png`, … (+23) |
| `assets/dicts/` | 8 | `de_DE.aff`, `de_DE.dic`, `en_GB.aff`, `en_GB.dic`, `fr_FR.aff`, … (+3) |
| `assets/i18n/` | 2 | `de.json`, `en.json` |
| `assets/import_templates/` | 6 | `kochbuch.dj.j2`, `botanik.dj.j2`, `inventar.dj.j2`, `liste.dj.j2`, `sammlung.dj.j2`, … (+1) |
| `assets/lua/` | 5 | `clean_import.lua`, `djot_citations.lua`, `djot_endnotes_pos.lua`, `djot_figures.lua`, `djot_icml_divs.lua` |
| `assets/sounds/` | 16 | `bell.wav`, `buero_bell.wav`, `buero_key.wav`, `christmas_bell.wav`, `christmas_key.wav`, … (+11) |
| `assets/splash/` | 6 | `splash_buero.jpg`, `splash_buero80.jpg`, `splash_christmas.jpg`, `splash_historiker.jpg`, `splash_krimi.jpg`, … (+1) |
| `assets/templates/` | 11 | `brief_din5008.typ`, `brief_geschaeftlich.typ`, `buch_artikel_a4.typ`, `buch_druck.typ`, `buch_jahrbuch.typ`, … (+6) |
| `assets/textures/` | 11 | `desk_carbon.png`, `desk_christmas_full.jpg`, `desk_filz.png`, `desk_holz.png`, `desk_schiefer.png`, … (+6) |
| `assets/typebars/` | 5 | `daisywheel_dark.png`, `daisywheel_light.png`, `typenhebel_messing.svg`, `typenhebel_stahl.svg`, `typenhebel_steampunk.png` |
