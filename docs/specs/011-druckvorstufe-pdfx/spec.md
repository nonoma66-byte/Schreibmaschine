# Spec 011: Druckvorstufe & PDF/X-3-Export (Ghostscript-Plugin)

* **Status:** Entwurf (zur Freigabe)
* **Ziel-Release:** v5.2.0
* **Basis-Stand:** v5.1.0.0 (Plugin-API v2.1, Export-Dialog, Typst-`@param`-Rückkanal, `on_after_export`)
* **Verfassungs-Bezug:** Artikel 2 (100 % Offline-Betrieb, optionale Download-Links), Artikel 3 (Sidecar-Prinzip — Ghostscript strikt extern via `subprocess`), Artikel 4 (`%APPDATA%\SchreibmaschinePY\icc\` + `portable.flag`), Artikel 5 (Kern kennt keine Plugins — generischer Export-Dialog-Hook), Artikel 6 (Plugin-Hygiene & `on_unload`), Artikel 8 (Lizenz-Disziplin: AGPL-Ghostscript & ECI-ICC-Profile bleiben außerhalb von Repo, Installer & Portable-ZIP), Artikel 9 (SDD)

---

## 1. Ziel & Motivation (Warum?)

Typst (Stand v0.15.1) erzeugt hervorragende Druck-PDFs und unterstützt nativ `PDF/A` und `PDF/UA-1`, liefert jedoch noch kein **PDF/X-3** (oder **PDF/X-1a**), keine expliziten Druckerei-Rahmen (`TrimBox` / `BleedBox`) und keine CMYK-Farbraumkonvertierung samt eingebettetem **ICC-Ausgabeprofil (`OutputIntent`)**.

Viele Buch- und Online-Druckereien (z. B. BoD, tredition, WirMachenDruck, Flyeralarm, Saxoprint, lokale Offset- und Digitaldruckereien) fordern genau diese Angaben:
* **PDF/X-3:2002** (Ghostscript-nativ), **PDF/X-3:2003** (PDF 1.4), **PDF/X-1a:2001** (strikt CMYK) oder **PDF/X-4** (PDF 1.6 mit Live-Transparenzen) samt vollständig eingebetteten Schriften,
* **CMYK-Farbraum** mit druckereitauglichem ICC-Profil (z. B. *ISO Coated v2 300% (ECI)* für Bilderdruck oder *PSO Uncoated v3 (FOGRA52)* für ungestrichenes Werkdruckpapier) und maximalem Farbauftrag (z. B. 300 %),
* **Sauberes Tiefschwarz (100 % K)** für Fließtext statt 4-Farb-Buntschwarz,
* **Korrekte PDF-Seitenrahmen:** Endformatrahmen (`TrimBox`), optionaler Beschnittzugabe-Rahmen (`BleedBox`, typischerweise 3 mm umlaufend) und `MediaBox`.

Das neue Plugin **`plugins/druckvorstufe.py`** übernimmt diese Druckvorstufen-Aufbereitung über das lokal installierte **Ghostscript** (`gswin64c.exe` / `gs`) — sowohl als eigenständiges Werkzeug für beliebige PDF-Dateien als auch per bequemem **Haken direkt im Export-Dialog**.

---

## 2. User Stories

* **US-1 (Ein-Klick-Komfort direkt beim Export):** Als Autor möchte ich direkt im Export-Dialog einen Haken *„Für Druckerei aufbereiten (PDF/X-3)“* setzen können, damit mein frisch aus Typst erzeugtes Buch-PDF ohne Zwischenschritte druckfertig im Zielordner landet.
* **US-2 (Bestehendes PDF nachträglich aufbereiten):** Als Autor möchte ich über *Plugins → Werkzeuge → Druckvorstufe (PDF/X-3)…* auch ein bereits fertiges PDF auswählen, ein Druckerei-Preset wählen und in PDF/X-3 mit CMYK-Profil und Rahmen konvertieren können.
* **US-3 (Klare Presets statt Kryptik):** Als Autor möchte ich verständliche Voreinstellungen (z. B. *Buchdruck Werkdruckpapier*, *Farbbuch / Bilderdruck 300%*, *Benutzerdefiniert*) nutzen können, ohne Ghostscript-Kommandozeilen-Flags auswendig lernen zu müssen.
* **US-4 (Beschnittzugabe & Seitenrahmen im Griff):** Als Autor möchte ich festlegen können, ob mein Dokument keinen Beschnitt hat (reines Textbuch → `TrimBox` = Endformat) oder eine Beschnittzugabe (z. B. 3 mm umlaufend für randabfallende Bilder/Seiten) samt korrekter `TrimBox`/`BleedBox` und optionalen Schnittmarken erhalten soll.
* **US-5 (Einfache, lizenzsaubere Einrichtung):** Wenn Ghostscript oder ein ECI-ICC-Profil noch fehlt, möchte ich im Dialog sofort sehen, was fehlt, über offizielle Links zu Ghostscript und `eci.org` gelangen und heruntergeladene `.icc`-Dateien (oder ECI-`.zip`-Archive) mit einem Klick in meinen Benutzerordner übernehmen können.
* **US-6 (Gewissheit vor dem Druckerei-Upload):** Nach der Umwandlung möchte ich einen kurzen, verständlichen Prüfbericht (*Preflight*) sehen (Seitenanzahl, Endformat in mm, `TrimBox`/`BleedBox`, PDF/X-Version, verwendetes ICC-Profil, Dateigröße), damit ich die Datei mit gutem Gefühl hochladen kann.

---

## 3. Funktionale Anforderungen (Was?)

### 3.1 Strikte Lizenz- & Sidecar-Trennung (Artikel 3 & 8)
* **Ghostscript (Artifex, AGPL v3):**
  * Wird **niemals** im Git-Repository, Nuitka-Build, Inno-Setup-Installer oder Portable-ZIP mitgeliefert.
  * Aufruf ausschließlich als externer Prozess (`subprocess`, asynchron im Hintergrund-Thread, damit die Oberfläche flüssig bleibt).
  * **Automatische Erkennung:** Sucht `gswin64c.exe` / `gswin32c.exe` / `gs` im `PATH`, in typischen Windows-Installationspfaden (`C:\Program Files\gs\gs*\bin\`, `%LOCALAPPDATA%\Programs\gs\...`) sowie über einen frei wählbaren benutzerdefinierten Pfad in der Plugin-Konfiguration.
  * **Einrichtungs-Hilfe:** Zeigt erkannte Ghostscript-Version oder — falls fehlend — einen direkten Link zur offiziellen Artifex-Downloadseite sowie den Hinweis auf `winget install ArtifexSoftware.Ghostscript` (optional auch als anwählbarer Punkt in `Zusatzprogramme_installieren.cmd`).
* **ICC-Farbprofile (ECI u. a.):**
  * Es werden **keine** fremdlizenzierten `.icc`-Dateien ins Git-Repository oder in den Installer/Portable-Build aufgenommen.
  * **Speicherort:** Eigener Benutzerordner `%APPDATA%\SchreibmaschinePY\icc\` (im Portable-Modus relativ `icc/`), zusätzlich liest das Plugin automatisch eventuell bereits im Windows-Farbspeicher (`%WINDIR%\System32\spool\drivers\color\`) vorhandene `.icc`/`.icm`-Profile aus.
  * **Import & Download-Hilfe:** Im Dialog gibt es:
    1. Offizielle Download-Links zu **eci.org** (mit kurzer Erklärung, welches Profil für *gestrichenes Bilderdruckpapier* vs. *ungestrichenes Buch-/Werkdruckpapier* gedacht ist),
    2. Button **„ICC-Profil / ECI-ZIP importieren…“**, der einzelne `.icc`/`.icm`-Dateien oder direkt die offiziellen `.zip`-Archive von `eci.org` sicher (mit Zip-Slip-Schutz) in den Benutzer-ICC-Ordner entpackt,
    3. Button **„ICC-Ordner öffnen“**.
  * **Sofort-Fallback:** Solange kein ECI-Profil importiert wurde, erkennt das Plugin optional das bereits lokal mit Ghostscript installierte Standard-CMYK-Profil (`default_cmyk.icc`), kennzeichnet es jedoch deutlich als *„Nur Test/Fallback — für professionelle Druckereien bitte ECI-Profil (z. B. ISO Coated v2 300% oder PSO Uncoated v3) importieren“*.

### 3.2 Integration direkt im Export-Dialog (generischer Plugin-API-v2.1-Hook)
* **Entkoppelter Kern (Artikel 5):** Der Export-Dialog (`ui/export_dialog.py`) importiert niemals `druckvorstufe.py`. Stattdessen erhält die Plugin-API v2.1 eine kleine, wiederverwendbare Erweiterungsstelle, über die Plugins optionale Nachbearbeitungs-Steuerelemente in den *Schnellstart*-Tab des Export-Dialogs einklinken können (gefiltert nach Export-Format, z. B. PDF).
* **Komfort-Haken im Export-Dialog:**
  * Sobald ein PDF-Exportformat gewählt ist (`pdf`, `pdf_letter`, `pdf_latex`) und das Plugin aktiv ist, erscheint im Export-Dialog eine kompakte Zeile:
    * Checkbox: **`Für Druckerei aufbereiten (PDF/X-3)`** (merkt sich den Zustand optional global oder pro Projekt),
    * daneben eine kurze Status-/Preset-Anzeige (z. B. *„ISO Coated v2 300% · 3 mm Beschnitt“* oder *„⚠ Ghostscript nicht gefunden“*),
    * kleiner Button **`Einstellungen…`**, der direkt den Druckvorstufen-Dialog öffnet.
  * **Verhalten beim Exportieren:**
    1. Typst (bzw. LaTeX) erzeugt zunächst wie gewohnt die PDF-Datei (wenn im Profil Beschnitt > 0 mm und „Typst-Beschnitt nutzen“ aktiv ist, übergibt das Plugin über `on_export_options` einen optionalen `bleed`-Wert an kompatible `.typ`-Vorlagen).
    2. Direkt danach greift der `on_after_export`-Hook des Plugins, konvertiert das erzeugte PDF im Hintergrund per Ghostscript nach PDF/X-3 und speichert je nach Einstellung entweder als `<dateiname>_druck_pdfx3.pdf` (Standard — erhält die normale Bildschirm-PDF) oder überschreibt die Zieldatei direkt.
    3. Bei Fehlern (z. B. Ghostscript fehlt oder Profil ungültig) bleibt die erzeugte Standard-PDF unbeschädigt erhalten und der Nutzer erhält eine verständliche Meldung mit Korrekturhinweis.

### 3.3 Eigenständiger Druckvorstufen-Dialog (`plugins/druckvorstufe.py`)
* **Erreichbarkeit:** *Plugins → Werkzeuge → Druckvorstufe (PDF/X-3)…* sowie Befehlspalette (`Strg+P`); nicht-modal (`QDialog.show()`), Theme-konform und mit sauberem `ctx.on_unload(...)`.
* **Bereich 1 — Ein- & Ausgabe (für Direkt-Konvertierung):**
  * Quell-PDF auswählen (Standard: zuletzt exportiertes PDF des Projekts),
  * Ziel-PDF (Vorschlag: `<quelle>_pdfx3.pdf`),
  * Option *„Original-PDF nach erfolgreicher Konvertierung behalten“* (Standard: an).
* **Bereich 2 — Druck-Standard & Farbprofil (CMYK):**
  * **Druckerei-Preset:**
    * *Buchdruck (Werkdruckpapier / ungestrichen — PDF/X-3:2002, 0 mm Beschnitt)*
    * *Bilderdruck / Farbbuch (gestrichen, 300 % Farbauftrag — PDF/X-3:2002, 3 mm Beschnitt)*
    * *Klassischer Druckstandard (PDF/X-3:2003, PDF 1.4, 3 mm Beschnitt)*
    * *Strikter Druckstandard (PDF/X-1a:2001, nur CMYK)*
    * *Moderner Digital-/Offsetdruck (PDF/X-4, PDF 1.6, Live-Transparenzen)*
    * *Benutzerdefiniert*
  * **PDF/X-Standard:**
    * `PDF/X-3:2002` *(Standard / empfohlen — Ghostscript-nativ via `-dPDFX`, PDF 1.3, Transparenzen flachgerechnet)*
    * `PDF/X-3:2003` *(PDF 1.4, Transparenzen flachgerechnet, CMYK + OutputIntent + XMP)*
    * `PDF/X-1a:2001` *(PDF 1.3, strikt nur CMYK/Graustufen)*
    * `PDF/X-4` *(PDF 1.6, Live-Transparenzen bleiben erhalten, CMYK + ICC OutputIntent + `pdfxid`-XMP; mit transparentem Hinweis im Dialog, dass Ghostscript keinen eigenen X-4-Validator mitbringt)*
  * **Farbraum & ICC-Profil:** Auswahl aus allen gefundenen CMYK-ICC-Profilen (Benutzer-ICC-Ordner + Windows-Farbspeicher + GS-Fallback), plus wählbarer *OutputConditionIdentifier* (automatisch passend zum gewählten Profil vorbelegt, z. B. `FOGRA39` / `FOGRA51` / `FOGRA52`).
  * **Text-Schwarz schützen (100 % K):** Checkbox (Standard: aktiv), die sicherstellt, dass reiner schwarzer Buchtext als echtes 100 %-K-Schwarz erhalten bleibt und nicht in 4-Farb-Buntschwarz aufgespalten wird (inkl. optionaler Unterstützung über Typst-Export-Optionen für reines CMYK-Textschwarz).
  * **Bildauflösung & Komprimierung:** Ziel-DPI für Farbbilder/Graustufen (Standard `300 dpi`) und Strichgrafiken (`1200 dpi`), verlustfreie oder qualitativ hochwertige Komprimierung.
* **Bereich 3 — Seitenrahmen & Beschnittzugabe (Boxes & Bleed):**
  * **Beschnittzugabe (`Bleed`):** `0 mm` (Standard für reine Textbücher), `2 mm`, `3 mm` (Standard für randabfallenden Buchdruck) oder freier Wert `0–10 mm`.
  * **Beschnitt-Modus:**
    * *Quell-PDF ist bereits Endformat:* `TrimBox` entspricht der Seitengröße; bei Beschnitt > 0 mm wird die `MediaBox`/`BleedBox` symmetrisch um den Beschnitt erweitert (weißer Sicherheitsrand für Druckereien, die zwingend Endformat + 3 mm verlangen).
    * *Quell-PDF enthält bereits Beschnitt (randabfallend):* `MediaBox`/`BleedBox` entsprechen der größeren gelieferten Seite, und `TrimBox` wird exakt um den gewählten Beschnitt nach innen eingerückt (für künftige randabfallende Typst-Seiten/Cover).
  * **Optional:** Checkbox *„Schnittmarken / Passkreuze außerhalb der BleedBox ergänzen“* (Standard: aus, da die meisten Online-Buchdruckereien wie BoD/WirMachenDruck ausdrücklich **ohne** Schnittmarken, aber **mit** `TrimBox` + `BleedBox` anliefern lassen!).
* **Bereich 4 — Status, Einrichtung & Preflight-Kurzbericht:**
  * Kompakter Einrichtungs-Status (Ghostscript-Pfad/Version, Anzahl gefundener ICC-Profile, Buttons für *Ghostscript wählen*, *ICC/ZIP importieren*, *Download-Hilfe*).
  * Nach der Konvertierung: kompakter, leicht verständlicher **Preflight-Kurzbericht** direkt im Dialog (PDF-Version, PDF/X-Kennung `GTS_PDFXVersion`, Seitenanzahl, Endformat `TrimBox` in mm, `BleedBox` in mm, OutputIntent/ICC-Name, Dateigröße, ggf. Warnungen).

### 3.4 Optionale Beschnitt-Vorbereitung in Typst-Vorlagen
* Standard-Buchvorlagen (`buch_druck.typ`, `buch_jahrbuch.typ`, `buch_artikel_a4.typ`) bleiben **100 % rückwärtskompatibel** (Standard `bleed = 0mm` → identische Ausgabe wie bisher).
* Perspektivisch/optional kann ein defensiver `sys.inputs`-Parameter `bleed_mm` (`default: "0"`) vorgesehen werden, der die Typst-Seite um `2 × bleed_mm` vergrößert und die Seitenränder entsprechend um `bleed_mm` erhöht, sodass randabfallende Bilder/Farbbalken sauber in den Beschnitt laufen können, während der Satzspiegel unverändert im Endformat sitzt.

---

## 4. Akzeptanzkriterien

1. **Lizenz- & Build-Hygiene:** Weder Ghostscript-Binaries noch fremdlizenzierte `.icc`-Profile liegen im Git-Repository, im Nuitka-Build, im Installer oder im Portable-ZIP.
2. **Saubere Degradierung ohne Ghostscript:** Ist Ghostscript nicht installiert, startet SchreibmaschinePY fehlerfrei, der Export-Dialog funktioniert normal und das Plugin zeigt einen klaren Hinweis samt Download-Link statt abzustürzen.
3. **Valide PDF/X-Ausgabe:** Eine aus Typst erzeugte DIN-A5-Test-PDF wird per Ghostscript zuverlässig in alle angebotenen Modi (`PDF/X-3:2002`, `PDF/X-3:2003`, `PDF/X-1a:2001`, `PDF/X-4`) umgewandelt – jeweils mit passender PDF-Version (`1.3`/`1.4`/`1.6`), `GTS_PDFXVersion`-Kennung (und bei X-4 `pdfxid`-XMP), gültigem `OutputIntents`-Eintrag mit eingebettetem ICC-Profil sowie exakten `MediaBox`, `BleedBox` und `TrimBox`.
4. **Korrekte Box-Geometrie:**
   * Bei DIN A5 (`148 × 210 mm`) mit `0 mm` Beschnitt gilt `TrimBox == BleedBox == MediaBox == 148 × 210 mm` (± 0,2 mm Rundungstoleranz durch pt-Umrechnung).
   * Bei DIN A5 mit `3 mm` Beschnitt gilt `TrimBox == 148 × 210 mm` und `BleedBox == 154 × 216 mm` (zentriert).
5. **Komfort-Haken im Export-Dialog:** Ist das Plugin aktiv und ein PDF-Format gewählt, erscheint der Druckvorstufen-Haken im Export-Dialog; bei Deaktivierung des Plugins oder Wahl von DOCX/ePub/HTML verschwindet er sauber. Die Export-Pipeline bleibt dabei vollständig entkoppelt (Artikel 5).
6. **ICC-Import & Portable-Sicherheit:** Das Importieren einer `.icc`-Datei oder eines ECI-`.zip`-Archivs legt die Profile in `%APPDATA%\SchreibmaschinePY\icc\` (bzw. relativ im Portable-Modus) ab und macht sie sofort im Profil-Dropdown auswählbar.
7. **Asynchrone Ausführung & Plugin-Hygiene:** Die Ghostscript-Konvertierung blockiert die GUI nicht (Fortschrittsanzeige/Abbrechen möglich); beim Deaktivieren/Neuladen des Plugins schließen sich offene Dialoge rückstandslos (`ctx.on_unload`).

---

## 5. Edge Cases & Schutzregeln

* **Umlaute & Leerzeichen in Dateipfaden:** Ghostscript unter Windows reagiert empfindlich auf Sonderzeichen/Umlaute in `-sOutputFile` oder PostScript-`pdfmark`-Dateien. Alle Pfade müssen sauber (UTF-8 / kurzpfadsicher bzw. über ein temporäres ASCII-Arbeitsverzeichnis mit anschließendem atomarem Kopieren ans Ziel) an Ghostscript übergeben werden.
* **Verschiedene Seitengrößen im Dokument:** Besteht ein Quell-PDF aus gemischten Seitenformaten (z. B. Hoch- und Querformat), berechnet das Plugin `TrimBox`/`BleedBox` zuverlässig pro Seite statt blind ein einziges Format über alle Seiten zu stülpen.
* **Zip-Slip beim ICC-ZIP-Import:** Beim Entpacken von ECI-ZIP-Archiven werden ausschließlich `.icc`/`.icm`-Dateien flach (nur Dateiname, ohne Pfad-Traversal `../`) in den ICC-Ordner kopiert.
* **Transparenzen & RGBA-Bilder:** Typst-PDFs mit halbtransparenten PNGs oder Schatten werden durch Ghostscripts PDF/X-3-Konvertierung sauber flachgerechnet (Transparenz-Reduzierung), ohne dass der Vorgang abbricht.
* **Fehlgeschlagener Ghostscript-Lauf:** Bei Exit-Code ≠ 0 wird keine defekte halbe Ziel-PDF hinterlassen; das vollständige Ghostscript-Fehlerprotokoll ist im Dialog einsehbar (inkl. Kopieren-Button).
* **Kein Überschreiben der Bildschirm-PDF ohne Zustimmung:** Standardmäßig entsteht eine separate `*_pdfx3.pdf`, sodass die kleinere, schnelle RGB-Bildschirm-PDF unversehrt bleibt.

---

## 6. Nicht-Ziele (Out of Scope)

* **Vollwertiger Druckerei-Preflight à la Adobe Acrobat Pro / Callas pdfToolbox:** Der integrierte Kurzbericht prüft die zentralen Strukturdaten (PDF/X-Header, Boxen, OutputIntent, Seitenformat/-zahl), ersetzt aber bei kritischen Großauflagen nicht die finale Druckerei-Prüfung oder den Probedruck.
* **Eigener Buchcover-Designer (Rückenbreiten-Berechnung / Umschlag-Layout):** Die Berechnung von Buchrücken und vollflächigem Umschlag-Bogen bleibt ein mögliches separates Feature; dieses Plugin bereitet fertige Innenteil- oder Umschlag-PDFs druckreif auf.
* **Mitliefern von Ghostscript oder ECI-ICC-Profilen im Release:** Aus Lizenzgründen (AGPL v3 / ECI-Nutzungsbedingungen) strikt ausgeschlossen.
