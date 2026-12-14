# Spec 015 — Word-Briefvorlagen-Extraktor (`word_zu_typst`)

**Bezug:** GitHub Issue #5 · **Zielversion:** v5.2.0  
**Typ:** Eigenständiges Migrations-Plugin (`plugins/word_zu_typst.py`, Kategorie *Büro & Post*) + kleine Benutzer-Vorlagen-Erweiterung in `core/exporter.py`

---

## 1. Motivation & Problemstellung

Behörden, Vereine, Kanzleien, Firmen und Privatanwender besitzen häufig gewachsene Word-Briefvorlagen (`.dotx` oder `.docx`) mit definiertem Briefkopf, Logo, Hausfarbe, Seitenrändern und mehrspaltiger Fußzeile. Ein blinder 1:1-Layout-Konverter von Word nach Typst erzeugt erfahrungsgemäß unwartbaren Koordinaten-Code (insbesondere bei schwebenden Textfeldern, Rahmen und Word-Tabellen).

Stattdessen soll ein **schlanker, rückstandslos entfernbarer Migrations-Assistent** als Plugin entstehen, der die verwertbaren Bausteine aus einer `.dotx`- oder `.docx`-Datei sauber per Python-Standardbibliothek extrahiert, dem Menschen zur Prüfung/Anpassung vorlegt und daraus eine **saubere, wartbare Typst-Briefvorlage (`.typ`)** für SchreibmaschinePY erzeugt — inklusive optionalem Sicht-Test per Typst-PDF mit Blindtext.

---

## 2. Leitplanken & Nicht-Ziele

- **Reine Standardbibliothek + PySide6:** Auswertung der OOXML-Archive ausschließlich über `zipfile` und `xml.etree.ElementTree` (keine neuen Drittpakete wie `python-docx`, 100 % offline).
- **Kein blinder Koordinaten-Import:** Schwebende Word-Textfelder (`<w:txbxContent>`) werden nicht als absolute Koordinaten geraten, sondern als kopierbare Textvorschau bereitgestellt.
- **Sicherheit (Artikel 4 & 6):**
  - Strikter **Zip-Slip-Schutz** beim Entpacken von Medien aus `word/media/*`.
  - Gespeicherte Vorlagen landen standardmäßig im Benutzer-/Portable-Datenordner (`get_user_data_dir() / "templates"`), niemals im schreibgeschützten Installationsverzeichnis.
  - Eigenständiges Plugin: Durch Entfernen von `plugins/word_zu_typst.py` verschwindet das Migrationswerkzeug rückstandslos.
- **Nicht-Ziele:**
  - Kein Import alter binärer `.doc`/`.dot`-Dateien (OLE2); diese werden freundlich erkannt und mit Hinweis auf „In Word/LibreOffice als `.docx`/`.dotx` speichern“ abgewiesen.
  - Keine automatische Umwandlung von Vektor-Dateien im Windows-Spezialformat `.emf`/`.wmf` (diese werden als Warnung markiert, weil Typst sie nicht nativ einbetten kann).

---

## 3. Funktionale Anforderungen

### 3.1 OOXML-Extraktor (reine Logik, UI-frei & testbar)

Aus einer `.dotx`- oder `.docx`-Datei werden folgende Bestandteile extrahiert:

1. **Seitenformat & Ränder (`word/document.xml` → `w:sectPr`)**
   - `w:pgSz` (`w:w`, `w:h`, `w:orient`) und `w:pgMar` (`w:top`, `w:right`, `w:bottom`, `w:left`, `w:header`, `w:footer`).
   - Umrechnung Twips → Millimeter: `mm = twips / 1440 * 25.4` (auf 0,1 mm gerundet).
   - Erkennung gängiger Papierformate (A4, A5, Letter) mit Fallback auf exakte Maße (`width`, `height`).
2. **Typografie & Farben (`word/styles.xml`, optional `word/theme/theme1.xml`)**
   - Standard-Schriftart aus `w:docDefaults` bzw. Normal-Stil (`w:rFonts` mit Auflösung von Theme-Referenzen `+mj-lt` / `+mn-lt` aus `theme1.xml`).
   - Standard-Schriftgröße (`w:sz` in Halbpunkten → pt, z. B. `21` → `10.5 pt`) und Zeilenabstand (`w:spacing/@w:line`).
   - Haus-/Akzentfarben aus Überschriften-Stilen (`Heading1`/`Überschrift 1`) und `theme1.xml` (`a:clrScheme/a:accent1`..`a:accent6`), bereinigt auf gültige 6-stellige Hex-Werte (`#RRGGBB`).
3. **Eingebettete Medien / Logos (`word/media/*`)**
   - Inventar aller eingebetteten Bilddateien mit Dateiname, Format, Dateigröße und Hinweis auf Typst-Kompatibilität:
     - Direkt nutzbar: `.png`, `.jpg`, `.jpeg`, `.svg`, `.gif`, `.webp`
     - Nicht direkt von Typst unterstützt (Warnung): `.emf`, `.wmf`, `.bmp`, `.tif`, `.tiff`
   - Sicherer Export ausgewählter Bilder mit Pfad-Bereinigung (nur Dateiname, kein `..` oder absoluter Pfad) und Größenlimit.
4. **Kopf- und Fußzeilen (`word/header*.xml`, `word/footer*.xml`)**
   - Auslesen von Absätzen (`w:p`) **und Tabellenspalten** (`w:tbl/w:tr/w:tc`), da Word-Geschäftsbriefe ihre 2- oder 3-spaltigen Fußzeilen (Adresse, Bankverbindung, Kontakt/Register) fast immer als Tabelle anlegen.
   - Automatische Zuordnung einer 1-, 2- oder 3-spaltigen Fußzeile auf `footer_1`, `footer_2`, `footer_3` und `footer_cols`.
   - Erkennung einer ersten abweichenden Seite (`w:titlePg` / `header1.xml` vs. `footer1.xml`), sodass relevante Kopf-/Fußzeilen nicht untergehen.
5. **Schwebende Textfelder (`<w:txbxContent>`)**
   - Einsammeln aller Textblöcke aus `w:txbxContent` über `document.xml`, `header*.xml` und `footer*.xml` (dedupliziert, da Word moderne `mc:AlternateContent` oft doppelt als DrawingML + VML-Fallback speichert!).
   - Bereitstellung als kopierbare Textliste für den Benutzer (z. B. Absenderangaben, Infospalte, Aktenzeichen-Vorlagen).

### 3.2 Typst-Vorlagengenerator

Erzeugt validen, sauber kommentierten Typst-Code in zwei wählbaren Basis-Layouts:

1. **Basis A: DIN 5008 Form B (SchreibmaschinePY-Geschäftsbrief)** *(Standard)*
   - Kompatibel zu sämtlichen `sys.inputs` aus `assets/templates/brief_geschaeftlich.typ` (`sender_name`, `sender_address`, `sender_city`, `sender_country`, `sender_contact`, `recipient_name`, `recipient_street`, `recipient_city`, `recipient_country`, `recipient`, `subject`, `date`, `reference`, `logo`, `footer_cols`, `footer_1..3`, `footer`, `font_size`, `lang`, `fold_marks`).
   - Übernimmt extrahierte/angepasste Schriftart (mit sicheren Fallback-Schriften), Schriftgröße, Akzentfarbe (für Trennlinien, Betreff/Überschriften), Logo-Default (`<stem>_assets/<logo>`), Kopfzeile und Fußzeilenspalten als Defaults in `sys.inputs.at(..., default: ...)`.
   - Enthält Falz-/Lochmarken (abschaltbar über `fold_marks`), DIN-5008-Adressfenster, rechte Infospalte (oder klassische Kopfzeile), `#import "table_style.typ"` / `#import "image_style.typ"` und `#include "content.typ"`.
2. **Basis B: Freies Layout (Maße aus Word-Vorlage)**
   - Übernimmt die extrahierten Seitenmaße und Ränder (`left`, `right`, `top`, `bottom`), Kopfzeile mit Logo, Akzentfarbe, Schrift und Fußzeile direkt.
   - Bleibt dennoch voll kompatibel zu `#include "content.typ"` und den wichtigsten `sys.inputs` (`font_size`, `lang`, `subject`, `date`, `logo`, `footer_1..3`).

**Sicheres Typst-Escaping:** Alle in die `.typ`-Vorlage geschriebenen Zeichenketten (Dateinamen, Fußzeilen, Schriftnamen, Kopfzeilen) werden sauber für Typst-Strings (`\"`, `\\`) bzw. Typst-Markup escaped, sodass Sonderzeichen wie `#`, `$`, `@`, `<`, `>`, `*`, `_` oder Anführungszeichen niemals Syntaxfehler beim Kompilieren auslösen.

### 3.3 Optionale `abteilung.yaml`-Vorlage

Auf Wunsch wird neben der `.typ`-Datei (oder in einem wählbaren Projektordner) eine `abteilung.yaml` mit kommentiertem Grundgerüst angelegt (Absender, Kontakt, Fußzeilenspalten, Logo-Pfad, Akzentfarbe, Name der erzeugten Typst-Vorlage), damit wiederkehrende Briefdaten sauber von der Layout-Vorlage getrennt verwaltet werden können.

### 3.4 3-Schritt-Assistent (PySide6-Dialog)

Aufrufbar über **Extras → Briefvorlage aus Word (.dotx/.docx) extrahieren…** (sowie über die Befehlspalette):

- **Schritt 1 — Word-Vorlage laden:**
  - Dateiauswahl (`.dotx`, `.docx`), sofortige Analyse, kompakte Status-Zusammenfassung (Papierformat, Ränder, Schrift, gefundene Farben, Logos, Fußzeilenspalten, Textfelder, ggf. Warnhinweise).
- **Schritt 2 — Extrahierte Werte prüfen & Layout wählen:**
  - Basis-Layout wählen (*DIN 5008 Form B* vs. *Freies Layout*).
  - Editierbare Parameter: Vorlagenname (Vorschlag `brief_<dateiname>.typ`), Seitenformat & Ränder (mm), Schriftfamilie, Schriftgröße (pt), Zeilenabstand, Akzentfarbe (Hex + Klick-Vorschau/Farbdialog), Logo-Auswahl aus extrahierten Bildern (mit Thumbnail-Vorschau, Breite in mm, Position), Kopfzeile, Fußzeilen-Spalten (1–3 Spalten, frei editierbar).
  - Separater Tab/Bereich **„Extrahierte Textfelder“**: Listet alle gefundenen `<w:txbxContent>`-Blöcke mit „Kopieren“-Button auf (z. B. zum Übernehmen in Absender oder Fußzeile).
  - Live-Reiter **„Typst-Vorschau“**: Zeigt den generierten `.typ`-Code (schreibgeschützt, mit Kopier-Button).
- **Schritt 3 — Speichern & Sicht-Test:**
  - Zielordner-Auswahl (Standard: Benutzer-Vorlagenordner `get_user_data_dir() / "templates"`, sodass die Vorlage sofort im Export-Dialog verfügbar ist!).
  - Checkbox: „Begleitende `abteilung.yaml` mit Vorgaben speichern“.
  - Button **„Test-PDF mit Blindtext erstellen“**: Kompilierung über `ctx.render_typst(...)` (in einem temporären Ordner mit Blindtext-`content.typ` und den `*_style.typ`-Hilfsdateien) und automatisches Öffnen des erzeugten PDFs.
  - Button **„Vorlage speichern“**: Schreibt `<name>.typ`, kopiert ggf. das gewählte Logo nach `<zielordner>/<stem>_assets/<logo>` und zeigt eine klare Rückmeldung inkl. Pfad.

### 3.5 Kern-Erweiterung in `core/exporter.py` (Benutzer-Vorlagen)

Damit aus Word erzeugte Vorlagen sofort im normalen Brief-Export von SchreibmaschinePY nutzbar sind, ohne ins Installationsverzeichnis schreiben zu müssen:

1. `list_available_typst_templates(prefix="")` durchsucht künftig **zuerst** `get_user_data_dir() / "templates"` und **danach** `assets/templates/` (Deduplizierung nach Dateiname, Benutzer-Vorlage gewinnt bei Namensgleichheit; analog zu `list_available_csl_files` aus Spec 012).
2. `Exporter._export_typst_pdf()` kopiert neben `*_style.typ` automatisch einen optionalen Geschwister-Ordner `<template_src.stem>_assets/` (falls vorhanden) in den temporären Typst-Kompilierordner, sodass eingebettete Logos einer Benutzer-Vorlage ohne manuelle Zusatzkonfiguration gerendert werden.

---

## 4. Akzeptanzkriterien

1. Ein synthetisches `.dotx`/`.docx`-Archiv mit `document.xml` (A4, Ränder in Twips), `styles.xml` (Schriftart, Größe, Farbe), `theme1.xml`, `header1.xml`, 3-spaltiger Tabelle in `footer1.xml`, `<w:txbxContent>` (inkl. `mc:AlternateContent`-Duplikat) und PNG-Logo in `word/media/` wird verlustfrei und ohne externe Pakete geparst.
2. Zip-Slip-Pfade (`../../evil.png`) in `word/media/` werden sicher neutralisiert bzw. abgewiesen; `.emf`/`.wmf`-Bilder erzeugen eine verständliche Warnung.
3. Beide generierten Vorlagen-Modi (**DIN 5008 Form B** und **Freies Layout**) kompilieren mit lokalem `typst` fehlerfrei zu einer gültigen PDF-Datei (auch bei Sonderzeichen `# $ @ " \` in Kopf-/Fußzeilen).
4. Gespeicherte Benutzer-Vorlagen (`brief_*.typ`) in `get_user_data_dir() / "templates"` erscheinen automatisch in `list_available_typst_templates(prefix="brief")` und damit im Export-Dialog.
5. Das Plugin lässt sich sauber entladen (`on_unload`) und vollständig entfernen, ohne Kernfunktionen zu beeinträchtigen.
