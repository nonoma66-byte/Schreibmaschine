# 🧭 Einsteiger-Guide: Willkommen bei SchreibmaschinePY

> 🇩🇪 **Deutsch** | 🇬🇧 [English Beginner Guide](BEGINNER_GUIDE.en.md) · [Zurück zur Übersicht](../README.md)

**SchreibmaschinePY** ist über viele Releases zu einer ausgewachsenen Buch-, Schreib- und Briefwerkstatt herangewachsen. Die gute Nachricht für den Anfang: **Du musst am ersten Tag nichts davon alles gleichzeitig nutzen.**

Dieser Leitfaden erklärt in einfachen Worten:
1. Was du mit SchreibmaschinePY alles machen kannst,
2. welche Zusatzprogramme und Module du wofür brauchst (und was komplett optional ist),
3. wie viel Speicherplatz eine **Minimal-**, **Medium-** und **Vollausbau-Installation** benötigt,
4. wie du in 5 Minuten dein erstes Dokument schreibst — inklusive einfacher **Djot-Beispiele**.

---

## 1. Das Grundprinzip in 30 Sekunden

* **100 % lokal & deine Dateien gehören dir:** Alle Texte liegen als einfache, offene Klartext-Dateien (`.dj`, `.yaml`, `.bib`) auf deiner Festplatte — kein Abo, keine Cloud-Pflicht, keine geschlossene Datenbank.
* **Ruhig schreiben, professionell drucken:** Beim Schreiben siehst du nur dein Blatt Papier (auf Wunsch mit Schreibmaschinen-Feeling, Tippgeräuschen und Theme-Ambience). Erst beim Export übernimmt **Typst** bzw. **Pandoc** den Buchsatz.
* **Alles Erweiterte ist ein Baukasten:** Ob Rechtschreibung, PDF-Druck, Offline-Diktat oder der lokale „Buch-Turbo“ (`text_core`) — du schaltest nur zu, was du wirklich brauchst, und kannst geladene Module jederzeit wieder entfernen.

---

## 2. Was kann ich mit SchreibmaschinePY anstellen?

| Vorhaben | Typische Werkzeuge in SchreibmaschinePY |
| :--- | :--- |
| **📖 Roman oder Erzählung schreiben** | Buchprojekt (`manuskript/` + `notizen/`), Projektlexikon für Figuren & Orte (`lexikon.yaml`), Zeitschiene (`zeitschiene.yaml`), Fokus-Modus (`F8`), Schreibmaschinen-Walze (`F9`), Normseiten-Trenner |
| **📚 Sachbuch, Chronik oder Jahrbuch** | Literaturverwaltung (`literatur.bib`, Zitate `[@key]`), Fuß- & Endnoten, Bilder & Bildreihen (`Strg+Alt+B`), Formel-Werkstatt (`Strg+Alt+F`), Offline-Mermaid- & CSV/Excel-Diagramme (`Strg+Alt+D`), Jahrbuch-Sammelband, PDF/X-Druckvorstufe |
| **✉️ DIN-5008-Geschäftsbriefe & Post** | Brief-Metadaten, editierbare DIN-5008-Typst-Vorlagen, Absender- & Fußzeilen-Profile, Word-Briefvorlagen-Extraktor (`.dotx`/`.docx` → Typst) |
| **🎙️ Diktieren & Interviews abtippen** | Offline-Diktat (`Strg+Alt+T`) per Mikrofon (Live-Untertitel + Qualitäts-Durchlauf) oder Datei-Import (`.wav`, `.mp3`, `.flac`, `.ogg` direkt ohne FFmpeg) |
| **🔎 Ruhiges Lektorat ohne KI-Umschreiben** | Rechtschreibung (`spylls`), Füllwörter-Check (`Strg+Alt+S`), Komma-Hinweise (`Strg+Alt+K`), Mikrotypografie (`Strg+Alt+M`), Lektorats-Spuren (`{+neu+}`, `{-alt-}`, `{% Notiz %}`) sowie der lokale Buch-Turbo **`text_core`** (`Strg+Alt+A`) |

---

## 3. Welche Komponenten brauche ich wofür?

Du musst **nicht** alles installieren. Diese Übersicht zeigt dir auf einen Blick, was schon drin ist und was du optional nachladen kannst:

| Komponente | Wofür wird sie gebraucht? | Pflicht? | Woher bekomme ich sie? |
| :--- | :--- | :---: | :--- |
| **SchreibmaschinePY** (Setup oder Portable) | Editor, Themes, Tipp-Variationen & Ambience (`audio_core`), Buchprojekte, Lexikon, Zeitschiene, Papier-Vorschau (`F5`), Offline-Diagramme, Lektorats-Basis | **Ja** | [GitHub Releases](https://github.com/nonoma66-byte/Schreibmaschine/releases) |
| **Hunspell-Wörterbücher & OpenThesaurus** | Rechtschreibprüfung (`de_DE`, `en_GB`, `fr_FR`) und Synonym-Nachschlagen | Empfohlen | Direkt in der App: *Werkzeuge → Zusatz-Ressourcen herunterladen…* |
| **Pandoc + Typst** | Export nach **Buch-PDF, DIN-5008-Brief-PDF, DOCX, ePub, HTML, ODT**, Literaturverzeichnis (`--citeproc`) & Formel-Live-Vorschau | Für Export empfohlen | Doppelklick auf `Zusatzprogramme_installieren.cmd` im Programmordner |
| **Ghostscript** | Nur für **PDF/X-Druckvorstufe** (CMYK-Druckerei) & kompakte **E-Book-/E-Mail-Korrektur-PDF** | Optional | Über `Zusatzprogramme_installieren.cmd` |
| **whisper.cpp + Whisper-Modell** | **Offline-Diktat** & Audio-Transkription (`Strg+Alt+T`) | Optional | 1-Klick im Diktat-Fenster → *⚙ Einrichten / Modelle…* (inkl. GPU-Berater) |
| **FFmpeg** | Nur nötig, wenn du **`.m4a`, `.aac`, `.opus` (WhatsApp) oder Videos** transkribieren willst (`.wav`/`.mp3`/`.flac`/`.ogg` gehen bereits ohne FFmpeg!) | Optional | Über `winget` / `Zusatzprogramme_installieren.cmd` |
| **`text-core-sidecar` + ONNX-Modelle** | **Buch-Turbo (`Strg+Alt+A`):** T1 Komma-Lektor, T4 Verwechslungs-Radar (*das/dass*), T2 GLiNER-NER, T5+ Semantik *(T6 Spracherkennung, T3 Zeit-Finder & T5-Basis funktionieren schon mit 0 MB!)* | Optional | Sidecar-ZIP von [GitHub Releases](https://github.com/nonoma66-byte/Schreibmaschine/releases) importieren; Einzelmodelle per Klick im Tab *Einrichtung & Speicher* |
| **MiKTeX / LaTeX** | Nur nötig, falls du ausdrücklich über **LaTeX** statt **Typst** exportieren möchtest | Optional | Über `Zusatzprogramme_installieren.cmd` |

---

## 4. Speicherplatz-Kompass: Minimal · Medium · Vollausbau

Alle Angaben beziehen sich auf den realen Platzbedarf auf der Festplatte (Windows 64-Bit):

### 🟢 Stufe 1 — Minimal („Einfach ruhig losschreiben“) · **ca. 240–260 MB**
* **Enthalten:** SchreibmaschinePY (~230 MB entpackt) + 1–2 Hunspell-Wörterbücher (~5 MB) + OpenThesaurus (~2 MB).
* **Ideal für:** Reines Schreiben, Sammeln, Gliedern, Lektorieren, Papier-Lesevorschau (`F5`), Offline-Diagramme, T6 Fremdsprachen-Finder, T3 Zeit-Finder und T5 ProjektGedächtnis-Basis.
* **Hinweis:** Du brauchst für diese Stufe noch kein Pandoc, kein Typst und keine KI-Modelle.

### 🟡 Stufe 2 — Medium („Bücher, Briefe & PDFs fertig setzen“ — **Empfohlen**) · **ca. 450–650 MB**
* **Enthalten:** Alles aus *Minimal* (~250 MB) + **Pandoc** (~150 MB) + **Typst** (~45 MB) + optional **Ghostscript** (~90 MB) & CSL-Zitierstile (~2 MB).
* **Ideal für:** 90 % aller Autorinnen und Autoren — fertige Buch-PDFs, Jahrbücher, DIN-5008-Briefe, Word/ePub-Exporte, Formeln mit Live-Vorschau und Druckvorstufe.

### 🔵 Stufe 3 — Vollausbau („Komplett-Werkstatt mit Offline-Diktat & Buch-Turbo“) · **ca. 1,5–3,5 GB**
Hier entscheidest du Baustein für Baustein per Häkchen — sowohl im **Diktat-Plugin** als auch in **`text_core`** siehst du vor jedem Download den freien Speicherplatz und kannst jedes Modell per 1-Klick wieder entfernen:

| Optionaler Baustein | Platzbedarf (ca.) | Hinweis |
| :--- | ---: | :--- |
| `whisper.cpp` Engine (CPU / OpenBLAS) | 15–35 MB | Für normale PCs/Laptops |
| `whisper.cpp` Engine (NVIDIA CUDA 11.8 / 12.4) | 250–450 MB | Nur für NVIDIA-Grafikkarten (Hardware-Berater prüft vorab) |
| Whisper-Modell `base-q5` (schnelles Live-Diktat) | ~60 MB | Super flott auch auf älteren CPUs |
| Whisper-Modell `small` (Allround-Qualität) | ~465 MB | Sehr gute deutsche Erkennung |
| Whisper-Modell `medium` / `large-v3-turbo` | ~1,5–1,6 GB | Maximale Genauigkeit für lange Sitzungen |
| `text-core-sidecar.exe` (ONNX CPU) | ~26 MB | Einmalig für alle ONNX-Module von `text_core` |
| `text_core` **T4** Verwechslungs-Radar (*das/dass, seid/seit*) | ~89 MB | Sehr kompakt, großer Praxisnutzen |
| `text_core` **T5+** ProjektGedächtnis (Semantik-Upgrade) | ~130 MB | Ergänzt die 0-MB-Basis um thematische Ähnlichkeit |
| `text_core` **T1** Stummer Komma-Lektor & Diktat-Glättung | ~282 MB | Garantiert 0 Wortänderungen |
| `text_core` **T2** Begriffs-, Orts- & Namen-Radar (GLiNER) | ~350 MB | Zero-Shot-NER für Lexikon, Wörterbuch & Büro |

> **Typische Praxis-Kombination (Medium + Diktat `small` + `text_core` T1/T4):** rund **1,5–1,8 GB** auf der Platte — 100 % offline, 0 Cloud-Kosten.

---

## 5. Dein erster Start in 5 einfachen Schritten

1. **Installieren oder entpacken:**
   * *Komfortabel:* `SchreibmaschinePY_Setup.exe` ausführen (benötigt **keine** Admin-Rechte).
   * *Ohne Installation (USB-Stick/Ordner):* `SchreibmaschinePY_Portable.zip` entpacken und `SchreibmaschinePY.exe` starten.
2. **Atmosphäre nach Geschmack wählen:**
   Rechts im Panel **Ansicht** wählst du ein Theme (z. B. *Papier*, *Der Historiker*, *Steampunk*, *Nacht* oder *Büro*). Über den Schalter **Atmosphäre-Effekte** kannst du Deko, Texturen und Ambience jederzeit auf einen Klick komplett ruhig stellen.
3. **Wörterbuch nachladen (1 Minute):**
   *Werkzeuge → Zusatz-Ressourcen herunterladen…* → Häkchen bei `de_DE` (und optional `OpenThesaurus`) → **Laden**. Die Rechtschreibprüfung ist sofort aktiv.
4. **Erstes Dokument oder Buchprojekt anlegen:**
   * Für einen einzelnen Text oder Brief: einfach direkt auf dem leeren Blatt losschreiben und mit `Strg+S` als `.dj` speichern.
   * Für ein Buch: *Datei → Neues Buchprojekt…* legt automatisch die Ordner `manuskript/`, `notizen/`, `bilder/` und die Projektdatei `.djpr` an.
5. **Ersten PDF-Export ausprobieren:**
   Falls Pandoc & Typst noch nicht installiert sind, einmal `Zusatzprogramme_installieren.cmd` ausführen. Danach genügt `Strg+E` → Format *Buch-PDF (Typst)* → **Exportieren**!

---

## 6. Djot-Schnellkurs: Die wichtigsten Beispiele zum Abtippen

**Djot** ist eine besonders klare Weiterentwicklung von Markdown. Alles bleibt im Klartext gut lesbar — und fast alles kannst du auch einfach per Schaltfläche oder Tastenkürzel einfügen.

### Überschriften & Textauszeichnung
```djot
# Kapitel 1: Der Aufbruch

## Ein ruhiger Morgen

Normaler Fließtext mit *Fettschrift*, _Kursivschrift_ und `Inline-Code`.
Chemische Formeln oder Ordnungszahlen gehen mit H~2~O und dem 18^ten^ Jahrhundert.
```

### Zitate, Sprach-Tags & Fußnoten
```djot
> „Wer schreibt, bleibt — besonders wenn die Dateien offener Klartext sind.“

Im Text kannst du fremdsprachige Begriffe für die Rechtschreibung markieren:
Er folgte dem Grundsatz [in dubio pro reo]{lang=la}.

Eine Aussage mit Fußnote[^1] und Literaturverweis aus literatur.bib [@Mueller1998].

[^1]: Der Text der Fußnote kann einfach direkt unter dem Absatz stehen.
```

### Aufzählungen & einfache Tabellen
```djot
- Erster Punkt
- Zweiter Punkt
  - Eingerückter Unterpunkt

| Kapitel | Status | Umfang |
| :--- | :--- | ---: |
| 01 Aufbruch | fertig | 12 Seiten |
| 02 Ankunft | Entwurf | 8 Seiten |
```

### Lektorats-Markierungen (ideal zum Überarbeiten)
```djot
Der alte Satz {-wird gestrichen-} und {+kommt frisch hinein+}.
Wichtige Stellen markierst du mit {=gelbem Textmarker=}.
{% Interne Notiz an mich selbst — erscheint niemals im fertigen PDF! %}
```

### Bilder, Formeln & Diagramme (meist per Dialog eingefügt)
```djot
![Ansicht des Rathauses um 1900](bilder/rathaus.jpg){width=75%}

Inline-Formel: $`E = m \cdot c^2`

::: diagramm
```mermaid
flowchart LR
    Idee --> Entwurf --> Lektorat --> Druck
```
:::
```

### Typografie-Blöcke (Feinsatz ohne Roh-Code)
```djot
::: zentriert
*Motto dieses Kapitels*
:::

::: vers
Zeile eins bleibt genau hier,
Zeile zwei folgt direkt darunter.
:::
```

---

## 7. Die 12 wichtigsten Tastenkürzel für den Alltag

Du musst dir keine lange Liste merken — über **`Strg+P`** (Befehlspalette) findest du jeden Befehl per Suchwort, und **`Umschalt+F1`** öffnet jederzeit den grafischen Spickzettel!

| Tastenkürzel | Funktion |
| :--- | :--- |
| `Strg+P` | **Befehlspalette** (alle Funktionen & Plugins durchsuchen) |
| `F1` / `Umschalt+F1` | Djot-Syntaxhilfe / grafischer Shortcut-Spickzettel |
| `Strg+S` / `Strg+E` | Speichern / **Exportieren** (PDF, Brief, Word, ePub, HTML) |
| `F5` | **Papier-Lesevorschau** ein-/ausschalten |
| `F8` / `F9` | Fokus-Modus (Absatz hervorheben) / Schreibmaschinen-Walze |
| `F10` / `F11` / `F12` | Projektbaum / Rechtes Panel / Lektorats-Tab umschalten |
| `Strg+F` / `Strg+Umschalt+H` | Suchen im Dokument / Suchen im gesamten Buchprojekt |
| `Strg+B` / `Strg+I` | **Fett** (`*…*`) / *Kursiv* (`_…_`) |
| `Strg+Alt+M` | **Mikrotypografie** (Leerzeichen, Striche, Anführungszeichen, Kursiv-Zitate) |
| `Strg+Alt+F` / `Strg+Alt+D` | **Formel-Werkstatt** / **Diagramm- & Daten-Werkstatt** |
| `Strg+Alt+T` | **Offline-Diktat** (`whisper.cpp`) |
| `Strg+Alt+A` | **Text-Analyse-Paket `text_core`** („Buch-Turbo“) |

---

## 8. Wo liegen meine Dateien & Einstellungen?

* **Deine Texte & Projekte:** Genau dort, wo du sie speicherst (z. B. `Dokumente\MeinBuch\`). Ein Buchprojekt lässt sich jederzeit einfach kopieren, auf einen USB-Stick ziehen oder über *Datei → Projekt als ZIP exportieren…* weitergeben.
* **Einstellungen, Wörterbücher & Modelle:**
  * *Installierte Version:* unter `%APPDATA%\SchreibmaschinePY\` (Programm-Updates überschreiben deine Einstellungen und Modelle **nicht**).
  * *Portable-Version:* dank `portable.flag` bleibt alles direkt im entpackten Programmordner.
* **Tipp für eigene Dokumentation:** Über *Plugins → Werkzeuge → Programm-Handbuch erstellen…* generiert SchreibmaschinePY jederzeit ein aktuelles, individuelles Benutzerhandbuch (als Djot oder direkt als DIN-A4-PDF) passend zu genau deinen aktiven Plugins und Themes!

---

*Viel Freude beim Schreiben, Tüfteln und Gestalten — „Developed by Gemini and a Human“.* ✦
