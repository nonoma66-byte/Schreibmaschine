# 🧭 Beginner Guide: Welcome to SchreibmaschinePY

> 🇩🇪 [Deutscher Einsteiger-Guide](EINSTEIGER_GUIDE.md) | 🇬🇧 **English** · [Back to Overview](../README.en.md)

**SchreibmaschinePY** has grown into a full-featured book, writing, and business-letter workshop. The best part for getting started: **you do not need to learn or install everything on day one.**

This beginner guide explains in plain terms:
1. What you can build and write with SchreibmaschinePY,
2. which components and external tools are needed for what (and which ones are completely optional),
3. how much disk space a **Minimal**, **Medium**, and **Full** setup requires,
4. how to write and export your first document in 5 minutes — including simple **Djot examples**.

---

## 1. The Core Philosophy in 30 Seconds

* **100% local & you own your files:** All manuscripts, notes, lexicons, timelines, and bibliographies are stored as clean, human-readable plaintext files (`.dj`, `.yaml`, `.bib`) on your own drive — no subscription, no forced cloud, no proprietary database.
* **Calm writing, professional typesetting:** While writing, you see a quiet sheet of paper (optionally with typewriter mechanics, subtle keystroke sounds, and ambient soundscapes). Only when you export do **Typst** and **Pandoc** take over professional book and letter layout.
* **Modular by design:** Spellcheck dictionaries, PDF typesetting, offline dictation, and the local “Buch-Turbo” text analysis suite (`text_core`) are strictly opt-in — download only what you need, and remove any module with one click whenever you want.

---

## 2. What Can You Do with SchreibmaschinePY?

| Use Case | Built-in Tools in SchreibmaschinePY |
| :--- | :--- |
| **📖 Writing a novel or story** | Book project (`manuskript/` + `notizen/`), project lexicon for characters & places (`lexikon.yaml`), chronological timeline (`zeitschiene.yaml`), focus mode (`F8`), typewriter roller (`F9`), standard-page dividers |
| **📚 Non-fiction, chronicles & yearbooks** | Bibliography manager (`literatur.bib`, citations `[@key]`), footnotes & endnotes, image grids (`Ctrl+Alt+B`), formula workshop (`Ctrl+Alt+F`), 100% offline Mermaid & CSV/Excel data charts (`Ctrl+Alt+D`), anthology/yearbook layout, PDF/X prepress |
| **✉️ DIN 5008 business letters & mail** | Letter metadata, editable DIN 5008 Typst templates, sender & footer profiles, Word letterhead extractor (`.dotx`/`.docx` → Typst) |
| **🎙️ Offline dictation & interview transcripts** | Local dictation (`Ctrl+Alt+T`) via microphone (fast live captions + background quality pass) or audio import (`.wav`, `.mp3`, `.flac`, `.ogg` directly without FFmpeg) |
| **🔎 Calm editing without generative AI rewriting** | Spellcheck (`spylls`), filler-word radar (`Ctrl+Alt+S`), comma hints (`Ctrl+Alt+K`), microtypography (`Ctrl+Alt+M`), editorial tracking (`{+add+}`, `{-del-}`, `{% note %}`), and the local **`text_core`** suite (`Ctrl+Alt+A`) |

---

## 3. Which Components Do You Need for What?

You do **not** have to install everything. Here is what comes built in and what can be added optionally:

| Component | What is it used for? | Required? | How to install |
| :--- | :--- | :---: | :--- |
| **SchreibmaschinePY** (Setup or Portable) | Editor, themes, typing sound variations & ambience (`audio_core`), book projects, lexicon, timeline, paper preview (`F5`), offline charts & Mermaid, base editing plugins | **Yes** | [GitHub Releases](https://github.com/nonoma66-byte/Schreibmaschine/releases) |
| **Hunspell Dictionaries & OpenThesaurus** | Offline spellcheck (`de_DE`, `en_GB`, `fr_FR`) and German synonyms | Recommended | Inside the app: *Werkzeuge → Zusatz-Ressourcen herunterladen…* |
| **Pandoc + Typst** | Exporting **Book PDF, DIN 5008 Letter PDF, DOCX, ePub, HTML, ODT**, citations (`--citeproc`), and live formula preview | Recommended for export | Double-click `Zusatzprogramme_installieren.cmd` in the app folder |
| **Ghostscript** | Only needed for **PDF/X prepress** (CMYK print shops) & compact **E-Book / Email proofing PDFs** | Optional | Via `Zusatzprogramme_installieren.cmd` |
| **whisper.cpp + Whisper model** | **Offline dictation** & audio transcription (`Ctrl+Alt+T`) | Optional | 1-click inside Dictation dialog → *⚙ Einrichten / Modelle…* (includes GPU advisor) |
| **FFmpeg** | Only needed if you import **`.m4a`, `.aac`, `.opus` (WhatsApp), or video files** (`.wav`/`.mp3`/`.flac`/`.ogg` already work without FFmpeg!) | Optional | Via `winget` / `Zusatzprogramme_installieren.cmd` |
| **`text-core-sidecar` + ONNX models** | **Local Text Analysis (`Ctrl+Alt+A`):** T1 comma checker, T4 German confusables (*das/dass*), T2 GLiNER NER, T5+ semantic search *(T6 language tags, T3 time finder & T5 base memory work with 0 MB!)* | Optional | Import sidecar ZIP from [GitHub Releases](https://github.com/nonoma66-byte/Schreibmaschine/releases); download individual models in the *Einrichtung & Speicher* tab |
| **MiKTeX / LaTeX** | Only needed if you explicitly want **LaTeX** export instead of **Typst** | Optional | Via `Zusatzprogramme_installieren.cmd` |

---

## 4. Disk Space Compass: Minimal · Medium · Full Setup

Realistic disk-space requirements on Windows 64-bit:

### 🟢 Tier 1 — Minimal (“Just sit down and write”) · **~240–260 MB**
* **Includes:** SchreibmaschinePY (~230 MB unpacked) + 1–2 Hunspell dictionaries (~5 MB) + OpenThesaurus (~2 MB).
* **Best for:** Distraction-free drafting, organizing projects, editing, live Paper Preview (`F5`), offline Mermaid & CSV/Excel charts, T6 `{lang=...}` detection, T3 time/epoch finder, and T5 lexical Project Memory.
* **Note:** No Pandoc, Typst, or ML models required at all for this tier.

### 🟡 Tier 2 — Medium (“Publish books, letters & PDFs” — **Recommended**) · **~450–650 MB**
* **Includes:** Everything in *Minimal* (~250 MB) + **Pandoc** (~150 MB) + **Typst** (~45 MB) + optional **Ghostscript** (~90 MB) & CSL citation styles (~2 MB).
* **Best for:** 90% of authors — publication-grade book PDFs, yearbooks, DIN 5008 letters, DOCX/ePub exports, live math formulas, and prepress PDFs.

### 🔵 Tier 3 — Full Workshop (“Offline Dictation + `text_core` ONNX”) · **~1.5–3.5 GB**
You pick each model individually by checkbox — both the **Dictation** and **`text_core`** managers check free disk space before every download and let you delete any model cleanly with one click:

| Optional Module | Approx. Size | Notes |
| :--- | ---: | :--- |
| `whisper.cpp` Engine (CPU / OpenBLAS) | 15–35 MB | Works on any standard PC/laptop |
| `whisper.cpp` Engine (NVIDIA CUDA 11.8 / 12.4) | 250–450 MB | Only for NVIDIA GPUs (built-in hardware advisor checks first) |
| Whisper model `base-q5` (fast live dictation) | ~60 MB | Very responsive even on older CPUs |
| Whisper model `small` (all-round quality) | ~465 MB | High-accuracy daily transcription |
| Whisper model `medium` / `large-v3-turbo` | ~1.5–1.6 GB | Maximum accuracy for long recordings |
| `text-core-sidecar.exe` (ONNX CPU) | ~26 MB | Shared once across all `text_core` ONNX modules |
| `text_core` **T4** Confusables Radar (*das/dass, seid/seit*) | ~89 MB | Very compact, high everyday value |
| `text_core` **T5+** Project Memory (Semantic Upgrade) | ~130 MB | Enhances the 0 MB base index with semantic matching |
| `text_core` **T1** Silent Comma Checker & Dictation Smoothing | ~282 MB | Guaranteed zero word rewrites |
| `text_core` **T2** Zero-Shot NER Radar (GLiNER) | ~350 MB | Extract names, places & terms into `lexikon.yaml` |

> **Typical full-comfort setup (Medium + `small` Whisper + `text_core` T1/T4):** around **1.5–1.8 GB** total — 100% offline, zero cloud fees.

---

## 5. Your First 5 Steps

1. **Install or unpack:**
   * *Installer:* Run `SchreibmaschinePY_Setup.exe` (**no** admin rights required).
   * *Portable (USB/folder):* Extract `SchreibmaschinePY_Portable.zip` and launch `SchreibmaschinePY.exe`.
2. **Pick your writing atmosphere:**
   In the right-hand **Ansicht (View)** panel, choose a theme (*Papier*, *Der Historiker*, *Steampunk*, *Nacht*, *Büro*, etc.). One click on **Atmosphäre-Effekte** mutes all visual/audio desk effects whenever you want pure minimalism.
3. **Download a dictionary (1 minute):**
   Go to *Werkzeuge → Zusatz-Ressourcen herunterladen…* → check `de_DE` / `en_GB` → **Laden**. Spellcheck activates immediately without restarting.
4. **Create your first document or book project:**
   * Single article or letter: just start typing on the blank sheet and save with `Ctrl+S` (`.dj`).
   * Full book: *Datei → Neues Buchprojekt…* creates `manuskript/`, `notizen/`, `bilder/`, and the `.djpr` manifest automatically.
5. **Try your first PDF export:**
   Run `Zusatzprogramme_installieren.cmd` once to install Pandoc & Typst. Then press `Ctrl+E` → select *Buch-PDF (Typst)* → **Exportieren**!

---

## 6. Quick Djot Primer with Simple Examples

**Djot** is a clean, unambiguous evolution of Markdown. Everything stays readable as plain text — and almost every element can also be inserted via toolbar buttons or shortcuts.

### Headings & Inline Formatting
```djot
# Chapter 1: Setting Out

## A Quiet Morning

Regular prose with *bold text*, _italic text_, and `inline code`.
Subscripts and superscripts work cleanly too: H~2~O and 18^th^ century.
```

### Blockquotes, Language Tags & Footnotes
```djot
> “Words stay yours when they live in open plaintext files.”

Tag foreign quotes for accurate spellcheck and hyphenation:
He lived by the principle [in dubio pro reo]{lang=la}.

A statement with a footnote[^1] and a BibTeX citation from literatur.bib [@Mueller1998].

[^1]: Footnote text can sit right underneath the paragraph.
```

### Lists & Simple Tables
```djot
- First item
- Second item
  - Indented sub-item

| Chapter | Status | Length |
| :--- | :--- | ---: |
| 01 Setting Out | done | 12 pages |
| 02 Arrival | draft | 8 pages |
```

### Editorial Markup (Great for Revising)
```djot
The old phrase {-is removed-} and {+the new one goes in+}.
Highlight key passages with {=yellow marker=}.
{% Private note to myself — never appears in the exported PDF! %}
```

### Images, Math & Diagrams (Usually Inserted via Dialog)
```djot
![Town hall around 1900](bilder/townhall.jpg){width=75%}

Inline formula: $`E = m \cdot c^2`

::: diagramm
```mermaid
flowchart LR
    Idea --> Draft --> Editing --> Print
```
:::
```

### Typesetting Blocks (Clean Layout Without Raw Code)
```djot
::: zentriert
*Epigraph for this chapter*
:::

::: vers
Line one stays right here,
Line two follows directly below.
:::
```

---

## 7. The 12 Most Useful Everyday Shortcuts

No need to memorize dozens of keys — press **`Ctrl+P`** (Command Palette) to search any feature by name, or **`Shift+F1`** for the visual cheat sheet!

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+P` | **Command Palette** (search all core & plugin commands) |
| `F1` / `Shift+F1` | Djot syntax help / visual shortcut cheat sheet |
| `Ctrl+S` / `Ctrl+E` | Save / **Export** (PDF, Letter, DOCX, ePub, HTML) |
| `F5` | Toggle **Paper Reading Preview** |
| `F8` / `F9` | Focus mode (dim surrounding paragraphs) / Typewriter roller |
| `F10` / `F11` / `F12` | Toggle Project Tree / Right Panel / Editorial Tab |
| `Ctrl+F` / `Ctrl+Shift+H` | Find in document / Find across entire book project |
| `Ctrl+B` / `Ctrl+I` | **Bold** (`*…*`) / *Italic* (`_…_`) |
| `Ctrl+Alt+M` | **Microtypography** (spaces, dashes, quotes, italic quotes) |
| `Ctrl+Alt+F` / `Ctrl+Alt+D` | **Formula Workshop** / **Mermaid & Data Charts** |
| `Ctrl+Alt+T` | **Offline Dictation** (`whisper.cpp`) |
| `Ctrl+Alt+A` | **Local Text Analysis `text_core`** (“Buch-Turbo”) |

---

## 8. Where Are My Files & Settings Stored?

* **Your manuscripts & projects:** Right where you choose to save them (e.g. `Documents\MyBook\`). Copy the folder, put it on a USB drive, or share it via *Datei → Projekt als ZIP exportieren…*.
* **Settings, dictionaries & optional models:**
  * *Installed version:* stored in `%APPDATA%\SchreibmaschinePY\` (updating the app **never** wipes your settings or downloaded models).
  * *Portable version:* thanks to `portable.flag`, everything stays neatly inside the extracted app folder.
* **Tip — Custom Handbook:** Under *Plugins → Werkzeuge → Programm-Handbuch erstellen…*, SchreibmaschinePY generates an up-to-date manual (as Djot or directly as an A4 PDF) tailored to your currently active plugins and themes!

---

*Happy writing and crafting — “Developed by Gemini and a Human”.* ✦
