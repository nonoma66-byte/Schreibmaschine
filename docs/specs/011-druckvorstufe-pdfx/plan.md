# Plan 011: Druckvorstufe & PDF/X-Export (Ghostscript-Plugin)

* **Zugehörige Spec:** [`spec.md`](spec.md)
* **Ziel-Release:** v5.2.0
* **Architektur-Leitplanken:** Verfassung Artikel 2, 3, 4, 5, 6, 7, 8, 9 (`constitution.md`)

---

## 1. Architektur-Übersicht

Die Umsetzung trennt strikt zwischen **schlanker Plugin-API-Erweiterung im Kern**, **optionaler Typst-Vorlagen-Vorbereitung** und der **gesamten Druckvorstufen-Logik im eigenständigen Plugin**:

```text
ExportDialog (ui/export_dialog.py)
   │  ruft generische Hooks aus PluginManager.export_dialog_hooks ab
   │  (kennt weder Ghostscript noch druckvorstufe.py — Artikel 5)
   ▼
Plugin: plugins/druckvorstufe.py  (Kategorie: "Werkzeuge", API v2.1)
   ├── Export-Dialog-Zeile (Checkbox "Für Druckerei aufbereiten (PDF/X)" + Preset + "Einstellungen…")
   ├── Nicht-modaler Dialog "Druckvorstufe (PDF/X)…" (4 Bereiche + Preflight-Bericht)
   ├── Ghostscript-Erkennung & -Runner (subprocess, ASCII-Temp-Verzeichnis, --permit-file-read)
   ├── ICC-Profil-Manager (%APPDATA%\SchreibmaschinePY\icc\ bzw. portable icc\, ECI-ZIP-Import)
   ├── PDF-Seiten- & Preflight-Inspektor (GS -dNODISPLAY Seitenboxen + Stdlib-Strukturcheck)
   └── Asynchroner Hintergrund-Worker (QThread / ctx.run_background, abbrechbar)
```

---

## 2. Betroffene Dateien & Änderungen

### 2.1 Kern — Plugin-API v2.1 & Export-Dialog (minimal, rein additiv)
1. **`core/plugins.py`**
   * Neue Methode auf `AppContext` & `PluginManager`:
     ```python
     ctx.register_export_dialog_hook(
         hook_id: str,
         factory: Callable[[Any], dict[str, Any] | None],
         formats: tuple[str, ...] | list[str] | None = None,
     )
     ```
   * Rückgabewert von `factory(dialog)` (alle Schlüssel optional außer `widget`):
     * `widget`: `QWidget` — wird im *Schnellstart*-Tab des Export-Dialogs unterhalb von *„Nach dem Export direkt öffnen“* eingeblendet.
     * `on_format_changed(fmt_key: str)`: aktualisiert Sichtbarkeit/Status bei Formatwechsel.
     * `apply_to_options(options: ExportOptions)`: ergänzt optionale `typst_extra_inputs` (z. B. `bleed_mm`, `cmyk_black`) vor dem Export-Lauf.
     * `post_export(result_path: Path, fmt_key: str, options: ExportOptions) -> tuple[Path | None, str] | None`: optionale Nachbearbeitung direkt nach erfolgreichem Export (liefert optional neuen Zielpfad + kompakten Hinweistext für die Abschlussmeldung).
   * Beim Entladen (`PluginManager.clear_loaded()`) wird `self._export_dialog_hooks.clear()` sauber geleert (Artikel 6).
2. **`ui/export_dialog.py`**
   * In `_build_quick_tab()`: Einbindung eines leichten Container-Layouts für registrierte `export_dialog_hooks` aus `self.exporter.plugin_manager`.
   * In `_on_format_changed()`: automatisches Ein-/Ausblenden der Hook-Widgets anhand ihres `formats`-Filters sowie Aufruf von `on_format_changed(fmt_key)`.
   * In `_run_export()`:
     * Vor `export_djot(...)`: Aufruf aller aktiven `apply_to_options(options)`.
     * Nach `export_djot(...)`: Aufruf aller aktiven `post_export(result_path, fmt_key, options)` (mit defensivem Fehler-Handling: scheitert ein Post-Hook, bleibt `result_path` intakt und der Nutzer sieht eine klare Warnung statt Crash).
     * `chk_open_after` öffnet das finale Ergebnis; `QMessageBox.information` hängt eventuelle Kurzberichte der Post-Hooks sauber an.

### 2.2 Optionaler Typst-Vorlagen-Komfort (100 % rückwärtskompatibel)
3. **`assets/templates/buch_druck.typ`**, **`assets/templates/buch_jahrbuch.typ`**, **`assets/templates/buch_artikel_a4.typ`**
   * Defensive Auswertung zweier optionaler `sys.inputs` (Artikel 7):
     * `bleed_mm` (`default: "0"`): Bei `bleed_mm > 0` wird die Seitengröße aus dem Standardformat (z. B. A5 = `148mm × 210mm`, A4 = `210mm × 297mm`, Taschenbuch = `135mm × 215mm`, Jahrbuch = `170mm × 240mm`) explizit um `2 * bleed_mm` vergrößert und alle vier Seitenränder werden um `+ bleed_mm` erhöht, sodass der Satzspiegel exakt im Endformat sitzt. Bei `0` (Default) bleibt alles 100 % unverändert.
     * `cmyk_black` (`default: "false"`): Bei `"true"` setzt die Vorlage `#set text(fill: cmyk(0%, 0%, 0%, 100%))`, damit Buch-Fließtext bereits ab Typst als reines 100 %-K-Schwarz vorliegt.

### 2.3 Neues Plugin — `plugins/druckvorstufe.py`
4. **`plugins/druckvorstufe.py`** (Kategorie: `"Werkzeuge"`, `PLUGIN_META` v1.0)
   * **Konstanten & Presets:**
     * `PDFX_STANDARDS`:
       * `"pdfx3_2002"`: **PDF/X-3:2002 (Ghostscript-nativ, empfohlen)** → `-dPDFX`, PDF 1.3, Transparenzen flachgerechnet, `/GTS_PDFXVersion (PDF/X-3:2002)`
       * `"pdfx3_2003"`: **PDF/X-3:2003 (PDF 1.4)** → `-dCompatibilityLevel=1.4`, `-dEmbedAllFonts=true`, `-dSubsetFonts=true`, `-dHaveTransparency=false`, CMYK + ICC OutputIntent + `/GTS_PDFXVersion (PDF/X-3:2003)` + XMP
       * `"pdfx1a_2001"`: **PDF/X-1a:2001 (strikt CMYK)** → `-dPDFX`, PDF 1.3, strikt CMYK, `/GTS_PDFXVersion (PDF/X-1:2001)` + `/GTS_PDFXConformance (PDF/X-1a:2001)`
       * `"pdfx4"`: **PDF/X-4 (PDF 1.6, Live-Transparenzen)** → `-dCompatibilityLevel=1.6`, `-dEmbedAllFonts=true`, `-dSubsetFonts=true`, CMYK + ICC OutputIntent + `pdfxid:GTS_PDFXVersion (PDF/X-4)` XMP (mit transparentem Hinweis im UI)
     * `PRINT_PRESETS`:
       * `werkdruck_uncoated` (*Buchdruck Werkdruckpapier / ungestrichen* — PDF/X-3:2002, 0 mm Beschnitt, FOGRA52 / PSO Uncoated v3 bevorzugt)
       * `bilderdruck_coated_300` (*Farbbuch / Bilderdruck 300 %* — PDF/X-3:2002, 3 mm Beschnitt, FOGRA39 / ISO Coated v2 300% bevorzugt)
       * `klassik_x3_2003` (*Klassischer Druckstandard PDF/X-3:2003* — PDF 1.4, 3 mm Beschnitt, FOGRA39)
       * `strikt_x1a` (*Strikter Druckstandard PDF/X-1a:2001* — nur CMYK, 3 mm Beschnitt, FOGRA39)
       * `modern_x4` (*Moderner Digital-/Offsetdruck PDF/X-4* — PDF 1.6 mit Live-Transparenzen, 3 mm Beschnitt, FOGRA51/FOGRA39)
       * `custom` (*Benutzerdefiniert*)
   * **Ghostscript-Erkennung (`find_ghostscript`, `get_ghostscript_version`):**
     * Prüft benutzerdefinierten Pfad → `shutil.which("gswin64c")` / `gswin32c` / `gs` → Standard-Windows-Ordner (`C:\Program Files\gs\gs*\bin\gswin64c.exe`, `C:\Program Files (x86)\gs\...`, `%LOCALAPPDATA%\Programs\gs\...`), nach Version absteigend sortiert.
   * **ICC-Profil-Verwaltung (`get_icc_dir`, `discover_icc_profiles`, `import_icc_or_zip`):**
     * Benutzerordner `ctx.data_dir / "icc"` (automatisch `%APPDATA%\SchreibmaschinePY\icc\` bzw. `<AppDir>\icc\` im Portable-Modus — Artikel 4!).
     * Liest CMYK-Profile aus Benutzerordner, optional Windows-Farbspeicher (`%WINDIR%\System32\spool\drivers\color`) und (markiert als Fallback) Ghostscripts `iccprofiles/default_cmyk.icc`.
     * Erkennt CMYK-Profile sicher über den ICC-Header-Farbraum (Bytes 16..20 == `b"CMYK"`) und liest den eingebetteten `desc`-Profilnamen aus (reine Stdlib, kein Fremdpaket!).
     * `import_icc_or_zip(path)`: kopiert `.icc`/`.icm` oder entpackt alle `.icc`/`.icm` aus einem ECI-`.zip` flach (strikt ohne Pfad-Traversal `Path(member).name`) in `icc/`.
     * Automatische Zuordnung bekannter `OutputConditionIdentifier` (`FOGRA39`, `FOGRA51`, `FOGRA52`, `CGATS TR001`) anhand des Dateinamens.
   * **Ghostscript-Pipeline (`convert_pdf_to_pdfx`, `inspect_pdf_preflight`):**
     * Arbeitet immer in einem ASCII-`TemporaryDirectory(prefix="smpy_pdfx_")` (kopiert Quell-PDF → `input.pdf`, ICC → `profile.icc`, optional GS `gray_to_k.icc` → `gray_to_k.icc`), damit Windows-Umlaute und Leerzeichen niemals PostScript-Fehler auslösen.
     * Nutzt `--permit-file-read=<tmpdir>/` (SAFER bleibt aktiv!).
     * Liest exakte Seitenabmessungen jeder Seite aus `input.pdf` (via kurzem `gswin64c -dNODISPLAY` Skript, das pro Seite `[llx lly urx ury]` ausgibt).
     * Generiert dynamisch `pdfx_def.ps` (DOCINFO, ICC-Stream `/N 4`, `OutputIntent`, bei X-3:2003 / X-4 zusätzlich sauberen XMP-Metadaten-Stream) sowie `boxes_and_marks.ps` (`BeginPage`-Prozedur für exakte `MediaBox`, `BleedBox`, `TrimBox` pro Seite — sowohl für Modus *„Quelle = Endformat (+ optionaler Beschnitt-Rand außen)“* als auch Modus *„Quelle enthält bereits Beschnitt (TrimBox eingerückt)“*, plus optionale feine 0,25-pt-Schnittmarken außerhalb der `BleedBox`).
     * Kopiert `output.pdf` nach erfolgreichem Lauf (`returncode == 0` und Größe > 0) atomar an den echten UTF-8-Zielpfad.
     * Erzeugt über `inspect_pdf_preflight(pdf_path, gs_exe)` einen kompakten, objektiven Strukturbericht (PDF-Version, `GTS_PDFXVersion`, `OutputIntent`/ICC eingebettet, Seitenzahl, Endformat `TrimBox` in mm, `BleedBox` in mm, Dateigröße, Warnungen).
   * **Benutzeroberfläche:**
     * Nicht-modaler Dialog `PrepressDialog(QDialog)` mit 4 klaren Gruppen (Ein-/Ausgabe, Druck-Standard & CMYK-Profil, Seitenrahmen & Beschnitt, Einrichtung & Preflight-Kurzbericht), Live-Theme-Sync (`apply_theme` mit `button_bg`/`input_bg`/`input_fg`) und sauberem `ctx.on_unload`.
     * Kompakter Fortschrittsstatus während der Hintergrund-Konvertierung (`QThread` mit Abbruchmöglichkeit).
     * Export-Dialog-Hook-Widget: Checkbox + Preset-Label + `Einstellungen…`-Button; bei Aktivierung im Export-Dialog synchroner/sauberer Durchlauf nach Typst mit Fortschritts-Cursor und direktem Preflight-Ergebnis in der Abschlussmeldung.

### 2.4 Einrichtung & Hygiene
5. **`Zusatzprogramme_installieren.cmd`**
   * Optionaler 4. Schritt `[4/4] Ghostscript [OPTIONAL — FUER DRUCKEREI-PDF/X]` mit automatischer Erkennung (`gswin64c --version`) und `winget install --id ArtifexSoftware.Ghostscript ...` (Standard: überspringbar, kein Zwang!).
6. **`.gitignore` & `build.ps1`**
   * `.gitignore` um `icc/` und `*.icc` / `*.icm` ergänzen, damit niemals versehentlich ECI-Profile ins Repository geraten.
   * `build.ps1`: Sicherheits-Strip für eventuelle lokale `assets\icc\*.icc` (Artikel 8).

---

## 3. Nuitka-, Lizenz- & Risiko-Prüfpunkte

* **Nuitka-Kompatibilität:** `plugins/druckvorstufe.py` nutzt ausschließlich Python-Standardbibliothek (`subprocess`, `tempfile`, `zipfile`, `shutil`, `re`, `struct`, `pathlib`, `json`) und bereits gebündelte `PySide6`-Module (`QtCore`, `QtGui`, `QtWidgets`). Keine neuen `pip`-Abhängigkeiten!
* **Lizenz-Hygiene:**
  * Ghostscript (AGPL v3) wird ausschließlich als externes Programm aufgerufen, niemals gebündelt.
  * ECI-ICC-Profile werden niemals mitgeliefert, sondern vom Nutzer selbst importiert (Download-Links zu `https://www.eci.org/de/downloads` im Dialog).
* **Ghostscript-Risiken & Gegenmaßnahmen:**
  * *SAFER-Fehler bei `(file) (r) file`*: explizit `--permit-file-read=<tmpdir>/` übergeben (bereits gegen lokal installiertes GS 10.02.1 verifiziert).
  * *Umlaute/Leerzeichen im Pfad*: striktes ASCII-Arbeitsverzeichnis für GS, Kopie ans eigentliche Ziel per Python `shutil.copy2`.
  * *Misch-Seitenformate*: Seitenboxen werden per `BeginPage` dynamisch anhand der jeweiligen Seitengröße berechnet.
  * *4-Farb-Schwarz*: In Typst-Vorlagen über `cmyk_black="true"` direkt an der Quelle gelöst + `gray_to_k.icc` in Ghostscript.

---

## 4. Teststrategie (`tests/test_spec011_druckvorstufe.py`)

1. **Unit-Tests (offline, ohne Ghostscript-Zwang):**
   * ICC-Header-Parser (`CMYK` vs. `RGB`-Ablehnung, `desc`-Name), Zip-Slip-Schutz bei `import_icc_or_zip`, OutputConditionIdentifier-Heuristik.
   * Box-Geometrie-Rechner (mm → pt für DIN A5 mit 0 mm und 3 mm Beschnitt in beiden Modi: *Endformat* vs. *inkl. Beschnitt*, inkl. Schnittmarken-Ausdehnung).
   * `pdfx_def.ps`- und `boxes_and_marks.ps`-Generator für alle 4 Modi (`pdfx3_2002`, `pdfx3_2003`, `pdfx1a_2001`, `pdfx4`).
   * Plugin-API-v2.1-Hook (`register_export_dialog_hook`): Sichtbarkeit nach Format, `apply_to_options`, `post_export`, saubere Degradierung ohne Plugin & `on_unload`-Hygiene.
2. **Echte End-to-End-Integrationstests (automatisch aktiv, wenn `gswin64c` + `typst` lokal installiert sind):**
   * Erzeugt eine reale DIN-A5-PDF mit Typst (inkl. `bleed_mm="3"` & `cmyk_black="true"`), konvertiert sie mit Ghostscript 10.x in alle 4 Modi (`PDF/X-3:2002`, `PDF/X-3:2003`, `PDF/X-1a:2001`, `PDF/X-4`) und prüft per `inspect_pdf_preflight`:
     * PDF-Header (`1.3` / `1.4` / `1.6`), `GTS_PDFXVersion`, eingebettetes `OutputIntent`, exakte `TrimBox` (`148 × 210 mm` ± 0,2 mm) und `BleedBox` (`154 × 216 mm` ± 0,2 mm), sowie Umlaut-Zielpfad (`Büchlein_ÄÖÜ_pdfx3.pdf`)!
