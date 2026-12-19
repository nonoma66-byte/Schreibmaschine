from __future__ import annotations

import configparser
from dataclasses import fields as dataclass_fields
from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)


PLUGIN_META = {
    "name": "Programm-Handbuch",
    "version": "1.0",
    "category": "Werkzeuge",
    "description": (
        "Erzeugt ein immer aktuelles Benutzerhandbuch als Djot-Datei (.dj) oder "
        "direkt als druckfertiges DIN-A4-PDF – inklusive Live-Übersicht aller "
        "Befehle, Tastenkürzel, aktiven Plugins, Themes, Vorlagen und Wörterbücher."
    ),
}

_HELPER_TYPST_MODULES = {
    "table_style.typ",
    "feinsatz.typ",
    "jahrbuch_bausteine.typ",
}


# -----------------------------------------------------------------------------
# Live-Systemdaten aus der laufenden SchreibmaschinePY-Instanz sammeln
# -----------------------------------------------------------------------------
def _djot_cell(text: Any) -> str:
    """Bereinigt Text sicher für Djot-Tabellenzellen."""
    s = str(text or "").replace("\r\n", " ").replace("\n", " ").replace("|", "\\|")
    return " ".join(s.split())


def _detect_app_version() -> str:
    try:
        from PySide6.QtWidgets import QApplication

        ver = QApplication.applicationVersion().strip()
        if ver:
            return ver
    except Exception:
        pass

    try:
        from core.settings import get_app_base_dir

        ini = get_app_base_dir() / "snap_config.ini"
        if ini.is_file():
            cp = configparser.ConfigParser()
            cp.read(ini, encoding="utf-8")
            ver = cp.get("Projekt", "version", fallback="").strip()
            if ver:
                return ver
    except Exception:
        pass
    return "4.3+"


def _collect_system_snapshot(ctx) -> dict[str, Any]:
    """Liest Plugins, Befehle, Themes, Vorlagen, Wörterbücher und CSL-Stile live aus."""
    manager = getattr(ctx, "_manager", None) or getattr(ctx.window, "plugin_manager", None)
    plugins = list(getattr(manager, "plugins", []) or [])
    commands = ctx.get_all_commands() if hasattr(ctx, "get_all_commands") else []

    themes_dict = getattr(ctx.window, "themes", None) or {}
    themes: list[tuple[str, str]] = []
    for key, theme_obj in themes_dict.items():
        name = str(getattr(theme_obj, "name", key) or key)
        themes.append((str(key), name))
    themes.sort(key=lambda item: item[1].lower())

    book_templates: list[Path] = []
    letter_templates: list[Path] = []
    csl_files: list[str] = []
    dict_files: list[str] = []
    has_thesaurus = False

    try:
        from core.exporter import CSL_DIR, TEMPLATES_DIR
        from core.settings import get_app_base_dir, get_user_data_dir

        if TEMPLATES_DIR.is_dir():
            for p in sorted(TEMPLATES_DIR.glob("*.typ")):
                if p.name in _HELPER_TYPST_MODULES or p.name.startswith("_"):
                    continue
                if p.name.startswith("brief_"):
                    letter_templates.append(p)
                else:
                    book_templates.append(p)

        seen_csl: set[str] = set()
        for folder in (CSL_DIR, get_user_data_dir() / "csl"):
            if folder.is_dir():
                for p in sorted(folder.glob("*.csl")):
                    if p.name not in seen_csl:
                        seen_csl.add(p.name)
                        csl_files.append(p.name)

        seen_dicts: set[str] = set()
        for folder in (get_app_base_dir() / "assets" / "dicts", get_user_data_dir() / "dicts"):
            if folder.is_dir():
                for p in sorted(folder.glob("*.dic")):
                    if p.stem not in seen_dicts:
                        seen_dicts.add(p.stem)
                        dict_files.append(p.stem)
                if (folder / "openthesaurus.txt").is_file():
                    has_thesaurus = True
    except Exception:
        pass

    active_plugin_ids = {
        str(getattr(p, "plugin_id", ""))
        for p in plugins
        if getattr(p, "enabled", False)
        and not getattr(p, "error", None)
        and not getattr(p, "hidden_reason", "")
    }

    return {
        "version": _detect_app_version(),
        "date_str": date.today().strftime("%d.%m.%Y"),
        "app_mode": getattr(ctx, "app_mode", "publication"),
        "plugins": plugins,
        "active_plugin_ids": active_plugin_ids,
        "commands": commands,
        "themes": themes,
        "book_templates": book_templates,
        "letter_templates": letter_templates,
        "csl_files": sorted(csl_files),
        "dict_files": sorted(dict_files),
        "has_thesaurus": has_thesaurus,
    }


# -----------------------------------------------------------------------------
# Djot-Handbuch-Generator (reine Funktion, leicht testbar)
# -----------------------------------------------------------------------------
def build_handbook_djot(snapshot: dict[str, Any], opts: dict[str, Any]) -> str:
    """Erzeugt das komplette Benutzerhandbuch als sauberen Djot-Text."""
    title = (opts.get("title") or "SchreibmaschinePY — Benutzerhandbuch").strip()
    subtitle = (opts.get("subtitle") or "").strip()
    author = (opts.get("author") or "").strip()
    version = snapshot.get("version", "4.3+")
    date_str = snapshot.get("date_str", date.today().strftime("%d.%m.%Y"))
    active_ids: set[str] = set(snapshot.get("active_plugin_ids") or ())
    only_active = bool(opts.get("only_active_plugins", True))

    sections: list[str] = []

    # Kurze Einleitung (Titel selbst kommt bei PDF über den Artikel-Kopf, sonst hier als Motto)
    intro_meta = f"Stand: {date_str} · Version {version}"
    if author:
        intro_meta += f" · {author}"
    sections.append(
        f"> *{title}*"
        + (f" — _{subtitle}_" if subtitle else "")
        + f"\\\n> {intro_meta}\n\n"
        "Dieses Handbuch wurde direkt aus der laufenden Installation von *SchreibmaschinePY* "
        "erzeugt. Alle Übersichten zu Tastenkürzeln, Befehlen, Plugins, Themes, Vorlagen und "
        "Wörterbüchern entsprechen genau dem aktuell eingerichteten Stand."
    )

    # ------------------------------------------------------------------
    # Kapitel 1: Erste Schritte & Oberfläche
    # ------------------------------------------------------------------
    if opts.get("sec_intro", True):
        sections.append(
            "# Erste Schritte & Oberfläche\n\n"
            "*SchreibmaschinePY* verbindet das ruhige, ablenkungsarme Schreibgefühl einer "
            "mechanischen Schreibmaschine mit einer modernen Buch-, Artikel- und Briefwerkstatt. "
            "Sämtliche Texte, Projektstrukturen und Quellen liegen offen in menschenlesbaren "
            "Plaintext-Dateien (`.dj`, `.yaml`, `.bib`) – ohne proprietäre Datenbank und "
            "langfristig archivierbar.\n\n"
            "## Aufbau des Arbeitsbereichs\n\n"
            "| Bereich | Aufgabe | Ein-/Ausblenden |\n"
            "| :--- | :--- | :--- |\n"
            "| *Linke Seitenleiste* | Projektbaum (Kapitel & Notizen per Drag-and-Drop), YAML-Metadaten, Tags, Projektlexikon und Projekt-Einstellungen | `F10` |\n"
            "| *Mittleres Schreibblatt* | Djot-Editor mit 80-Zeichen-Schreibfläche, optischer Normseiten-/Brieftrennlinie, Typenwerk-Overlay und Fokus-Modus | `F6`–`F9` |\n"
            "| *Rechte Seitenleiste* | Reiter _Schreiben_ (Format, Feinsatz, Glyphen), _Lektorat_ (Änderungen & Notizen) und _Ansicht_ (Themes, Zoom, Mechanik) | `F11` / `F12` |\n"
            "| *Menüleiste & Befehlspalette* | Klassisches Menü oben (ausblendbar) sowie zentrale Schnellsuche über alle Kern- und Plugin-Befehle | `Strg+M` / `Strg+P` |\n\n"
            "## Ruhiges Schreiben & Fokus-Funktionen\n\n"
            "- *Zeilenlineal (`F6`) & Typenwerk (`F7`):* Blendet das Acryl-Zeilenlineal und die animierten Typenhebel nach Wunsch ein oder aus.\n"
            "- *Fokus-Modus (`F8`):* Dimmt umgebende Absätze leicht ab, sodass der Blick am aktuellen Absatz bleibt.\n"
            "- *Walzen- / Schreibmaschinen-Modus (`F9`):* Hält die aktive Schreibzeile ruhig auf einer festen Höhe.\n"
            "- *Tippsound-Variationen & Theme-Ambience:* Mit dem optionalen Rust-Modul `audio_core` werden sechs organische Tasten-Variationen sowie dezente, prozedurale Hintergrund-Ambience passend zum Theme (z. B. Kaminfeuer, Regen, Archiv-Standuhr) erzeugt. Beides lässt sich rechts unter _Ansicht_ schalten und ist an den Ruhe-Schalter *Atmosphäre-Effekte* gekoppelt.\n"
            "- *Ruhige Syntax-Ansicht:* Djot-Marker (`#`, `*`, `_`, `:::`, `` ```=typst ``) werden in inaktiven Zeilen optisch minimiert und klappen beim Hineinklicken automatisch wieder auf. Fußnoten (`[^1]`) und Zitate (`[@key]`) erscheinen dezent hochgestellt.\n"
            "- *Schnellhilfe & Einstellungen:* `F1` öffnet jederzeit den Djot-Spickzettel, `Strg+,` die Programmeinstellungen."
        )

    # ------------------------------------------------------------------
    # Kapitel 2: Djot-Kurzreferenz & Feinsatz
    # ------------------------------------------------------------------
    if opts.get("sec_djot", True):
        djot_text = (
            "# Schreiben mit Djot & Feinsatz\n\n"
            "*Djot* ist eine klare, eindeutige Weiterentwicklung von Markdown. Formatierungen bleiben "
            "direkt im Text lesbar und lassen sich verlustfrei in PDF (Typst), HTML, ePub, ODT, "
            "LaTeX und InDesign (ICML) übersetzen.\n\n"
            "## Grundlegende Auszeichnungen\n\n"
            "| Eingabe in Djot | Wirkung im Satz | Tastenkürzel |\n"
            "| :--- | :--- | :--- |\n"
            "| `# Überschrift` bis `######` | Überschriften der Ebenen 1 bis 6 | `Strg+1` bis `Strg+6` |\n"
            "| `*fett*` / `_kursiv_` | *Fettschrift* und _Kursivschrift_ | `Strg+B` / `Strg+I` |\n"
            "| `^hoch^` / `~tief~` | Hoch- und Tiefstellung (z. B. H~2~O, 18^ten^) | `Strg+Alt+H` / `Strg+Alt+T` |\n"
            "| `` `Code` `` / `` $`E=mc^2` `` | Inline-Code und mathematische Formeln | — |\n"
            "| `[Begriff]{lang=la}` | Sprach-Tag für Rechtschreibung und Silbentrennung | Panel _Schreiben_ |\n"
            "| `[^1]` und `[^1]: Text` | Nummerierte Fuß- oder Endnote[^hb1] | `Strg+Umschalt+F` |\n"
            "| `[@schluessel, S. 12]` | Literaturverweis aus `literatur.bib` (Citeproc) | Quellen-Dialog |\n"
            "| `![Bildtext](bilder/foto.jpg)` | Abbildung mit Bildunterschrift | Bilder-Plugin |\n"
            "| `\\` am Zeilenende | Harter Zeilenumbruch innerhalb desselben Absatzes | — |\n\n"
            "[^hb1]: Fußnoten dürfen auch über mehrere Absätze laufen (Folgeabsätze einfach einrücken) "
            "und werden im Buch- und Artikelsatz sauber mit hängendem Einzug gesetzt.\n\n"
            "## Lektorats-Auszeichnungen\n\n"
            "Über den Reiter *Lektorat* (`F12`) lassen sich alle Lektoratsstellen im Dokument "
            "anspringen, annehmen oder verwerfen:\n\n"
            "- `{+eingefügter Text+}` (`Strg+Umschalt+E`) — Ergänzungsvorschlag\n"
            "- `{-gestrichener Text-}` (`Strg+Umschalt+X`) — Streichvorschlag\n"
            "- `{=markierte Stelle=}` (`Strg+Umschalt+M`) — Textmarker / Hervorhebung\n"
            "- `{% Autorennotiz %}` (`Strg+Umschalt+N`) — Kommentar, bleibt in allen Exporten unsichtbar\n\n"
            "## Blöcke, Zitate & Tabellen\n\n"
            "- *Blockzitat:* Zeilen mit `> ` beginnen.\n"
            "- *Trennlinie / Szenenwechsel:* Eigene Zeile mit `---`.\n"
            "- *Tabellen:* Spalten mit `|` trennen; der eingebaute Tabelleneditor hilft beim bequemen Anlegen.\n"
            "- *Container:* `::: klassenname` … `:::` umschließt besondere Abschnitte (z. B. Briefe, Exkurse, Versblöcke oder Beiträge)."
        )

        if "feinsatz" in active_ids:
            djot_text += (
                "\n\n## Feinsatz & Typografie (aktives Plugin)\n\n"
                "Über den einklappbaren Bereich *Feinsatz & Typografie* im rechten Panel _Schreiben_ "
                "oder per Rechtsklick stehen typografische Feinauszeichnungen direkt in Djot bereit "
                "(ohne Roh-Typst im Text – wirksam in Typst-PDF, HTML und ePub):\n\n"
                "| Djot-Syntax | Wirkung im Satz |\n"
                "| :--- | :--- |\n"
                "| `[Text]{.sperren}` | Klassischer Sperrsatz ohne Ligaturen und mit leicht erhöhtem Wortabstand |\n"
                "| `[DIN]{.versalien}` | Leicht verkleinerte, spationierte Großbuchstaben für Abkürzungen |\n"
                "| `[Name]{.kapitaelchen}` | Spationierte Kapitälchen |\n"
                "| `[Signatur]{.kein-umbruch}` | Verhindert Zeilenumbruch innerhalb der Gruppe |\n"
                "| `[Text]{.eng}` | Unauffälliges Engerlaufenlassen gegen einsame Hurenkind-Zeilen |\n"
                "| `::: kein-einzug` … `:::` | Absatz ohne Erstzeileneinzug (entspricht `\\noindent`) |\n"
                "| `::: zusammenhalten` … `:::` | Verhindert Seitenumbruch innerhalb des Blocks |\n"
                "| `::: vers` … `:::` | Gedicht-/Versblock: Zeilenumbrüche bleiben ohne `\\` erhalten (`::: vers zentriert` möglich) |\n"
                "| `::: links` / `::: zentriert` / `::: rechts` | Manuelle Ausrichtung trotz globalem Blocksatz |\n"
                "| `::: leerzeile` / `::: halbe-leerzeile` | Echter vertikaler Abstand (auch vor und nach Blöcken) |\n"
                "| `::: seitenumbruch` / `::: rechte-seite` | Gezielter Seitenumbruch bzw. Start auf der nächsten ungeraden Seite |\n\n"
                "Zusätzlich lassen sich das *weiche Trennzeichen* (`Strg+Alt+-`, im Panel blau hervorhebbar), "
                "das *feste Leerzeichen* (`Strg+Umschalt+Leertaste`) und das *schmale geschützte Leerzeichen* "
                "direkt einfügen. Über das Zahnrad `⚙` im Feinsatz-Bereich sind alle Abstände global oder "
                "separat pro Buchprojekt (`projekt.yaml`) anpassbar."
            )

        sections.append(djot_text)

    # ------------------------------------------------------------------
    # Kapitel 3: Buchprojekte, Autoren-Werkzeuge & Literatur
    # ------------------------------------------------------------------
    if opts.get("sec_projects", True):
        proj_text = (
            "# Buchprojekte, Werkzeuge & Literatur\n\n"
            "## Projektstruktur & Datensicherheit\n\n"
            "Ein Buchprojekt ist ein normaler Ordner mit einer `projekt.yaml`, einem `manuskript/`-Ordner "
            "für die Kapitel (`.dj`), einem `notizen/`-Ordner, optionalen Unterordnern (`bilder/`, "
            "`literatur.bib`) sowie automatischen Sicherungskopien in `.snapshots/`.\n\n"
            "- *Kapitelreihenfolge:* Im Projektbaum einfach per Drag-and-Drop umsortieren.\n"
            "- *YAML-Kopf:* Jede `.dj`-Datei kann Titel, Status, Tags und optionale Brief-Metadaten tragen.\n"
            "- *Autosave & Meilensteine:* Änderungen werden im eingestellten Intervall automatisch gesichert; "
            "über *Meilenstein* lassen sich dauerhafte Snapshots wichtiger Stände ablegen.\n"
            "- *Suchen & Ersetzen:* `Strg+F` durchsucht das offene Dokument (inkl. Regex), `Strg+Umschalt+H` "
            "das gesamte Buchprojekt.\n\n"
            "## Autoren- & Recherche-Werkzeuge\n\n"
            "- *Projektlexikon:* Verwaltet Figuren, Orte und Fachbegriffe in `lexikon.yaml`, füttert den "
            "Ghostwriter-Vervollständiger (`Tab`) und exportiert auf Wunsch ein fertiges Djot-Glossar.\n"
            "- *Zeitschiene:* Chronologische Ereignisplanung (`zeitschiene.yaml`) mit direktem Kapitelsprung "
            "und Verknüpfung zu Quellen aus `literatur.bib`.\n"
            "- *TaxoLang-Notizkasten (`taxo/`):* Portabler Einzelzettel-Zettelkasten (1 `.taxo`-Datei pro "
            "Person, Ort, Zeit, Glossar oder Quelle inkl. `.profile.toml`) mit dynamischem Profil-Formular "
            "und Rohtext-Umschalter, Kapitel- & Abschnitts-Radar (inkl. unsichtbarer `{% @ID %}`-Anker und "
            "Überschneidungs-Filter *Gemeinsame Auftritte*), Sammlungs-Kopie, 1-Klick-Migration aus "
            "`lexikon.yaml`/`zeitschiene.yaml` sowie optionaler Anbindung an `text_core` (T2/T3/T5).\n"
            "- *Quellen & BibTeX (`literatur.bib`):* Zentrale Literaturverwaltung für Bücher, Aufsätze, "
            "Sammelbände und Internetquellen. Zitate im Text (`[@key]`) werden beim Export über Pandoc "
            "`--citeproc` samt gewähltem CSL-Stil formatiert.\n"
            "- *Import & Bereinigtes Einfügen:* `Strg+Umschalt+I` importiert `.docx`, `.odt`, `.html` und "
            "`.md` ohne Formatierungsballast nach Djot; `Strg+Umschalt+V` fügt Text aus der Zwischenablage "
            "bereinigt ein.\n"
            "- *Glyphen-Picker (`Strg+G`):* Schneller Zugriff auf Sonderzeichen, historische Zeichen, "
            "Pfeile, Brüche und typografische Symbole.\n"
            "- *Mikrotypografie (`Strg+Alt+M`):* Prüft feste/schmale Leerzeichen, Bis- und Gedankenstriche, "
            "Auslassungs-Ellipsen, Anführungszeichen nach Projektprofil sowie Kursiv-Zitate "
            "(`„_Text_“` → `_„Text“_`) samt aufrechten Autoren-Einschüben (`[…]`, `Wortteil[b]`).\n\n"
            "## Formel- & Diagramm-Werkstatt (100 % offline)\n\n"
            "- *Formel-Werkstatt (`Strg+Alt+F`):* 5-Reiter-Baukasten (*Basis*, *Analysis & Matrix*, "
            "*Griechisch & Logik*, *Physik & Chemie*, *Eigene Vorlagen*) mit direkter Offline-Live-Vorschau "
            "(Typst → SVG), Djot-Math (`` $`…` `` / `` $$`…` ``), nummerierten Gleichungen (`::: formel {#eq-...}` "
            "samt `@eq-...`-Querverweisen als `Gl. 1`) und optionalem Typst-Math-Modus.\n"
            "- *Mermaid-Diagramme (`Strg+Alt+D`):* Eingebauter Offline-Python→SVG-Renderer ohne externe "
            "Abhängigkeiten für `flowchart`/`graph`, `sequenceDiagram`, `mindmap` und `timeline` in 3 Buchsatz-Stilen "
            "mit 7 Vorlagen, Live-SVG-Vorschau, `::: diagramm`-Kapseln und optionalem `mmdc`-Sidecar.\n"
            "- *Daten-Diagramme aus CSV, Excel & Tabellen (`Strg+Alt+D` → Tab Daten-Diagramm):* "
            "Säulen-, Balken-, Linien- und Kreis-/Donut-Diagramme direkt aus `.csv`/`.tsv`, `.xlsx` oder "
            "Djot-Tabellen — inkl. 3 Farbstilen, **7 Schwarzweiß-Druck-Schraffuren/Rastern** (pro Balken/Segment "
            "frei wählbar) und faltbaren `::: chart`-Kapseln mit Doppelklick-Bearbeitung."
        )
        if "jahrbuch" in active_ids:
            proj_text += (
                "\n\n## Jahrbuch- & Sammelband-Workflow (aktives Plugin)\n\n"
                "Mit dem aktiven *Jahrbuch*-Plugin werden Sammelbände (z. B. Vereinsmitteilungen) über "
                "saubere Blöcke gesteuert: `::: beitrag` (startet automatisch auf einer rechten Seite, "
                "setzt Fußnoten- und Abbildungszähler zurück und befüllt Inhalts- sowie Autorenverzeichnis), "
                "`::: bildreihe` (2er-/3er-/4er-Abbildungen auf gleicher Höhe) und `::: korrespondenz` "
                "(Anschrift am Beitragsende)."
            )
        sections.append(proj_text)

    # ------------------------------------------------------------------
    # Kapitel 4: Export, Vorlagen & DIN-5008-Briefe
    # ------------------------------------------------------------------
    if opts.get("sec_export", True):
        book_tpls: list[Path] = snapshot.get("book_templates", [])
        letter_tpls: list[Path] = snapshot.get("letter_templates", [])
        csl_files: list[str] = snapshot.get("csl_files", [])

        tpl_rows: list[str] = []
        tpl_hints = {
            "buch_druck.typ": "Klassischer Buchdruck (Titelei, Kapitelumbruch, Fuß-/Endnoten, A5/Taschenbuch/A4)",
            "buch_jahrbuch.typ": "Jahrbuch & Sammelband (170×240 mm oder KOMA-DIV, rechter Start, gruppiertes Inhalts- & Autorenverzeichnis)",
            "buch_artikel_a4.typ": "Schlichter DIN-A4-Artikel im KOMA-Stil (ohne Deckblatt-Ballast, Fließtext-Überschriften, Kopfzeilen-Optionen)",
            "brief_din5008.typ": "Geschäftsbrief nach DIN 5008 Form B (Falzmarken, Fensterfeld, rechte Infospalte)",
        }
        for p in book_templates_sorted(book_tpls):
            desc = tpl_hints.get(p.name, "Benutzerdefinierte Buch-/Dokumentvorlage (Typst)")
            tpl_rows.append(f"| `{_djot_cell(p.name)}` | Buch / Dokument | {_djot_cell(desc)} |")
        for p in sorted(letter_tpls, key=lambda x: x.name.lower()):
            desc = tpl_hints.get(p.name, "Briefvorlage (Typst)")
            tpl_rows.append(f"| `{_djot_cell(p.name)}` | Brief | {_djot_cell(desc)} |")

        tpl_table = (
            "| Vorlage | Kategorie | Beschreibung |\n"
            "| :--- | :--- | :--- |\n"
            + ("\n".join(tpl_rows) if tpl_rows else "| _(Keine Typst-Vorlagen im Vorlagenordner gefunden)_ | — | — |")
        )

        csl_text = (
            ", ".join(f"`{c}`" for c in csl_files)
            if csl_files
            else "_(Keine eigenen .csl-Dateien im CSL-Ordner gefunden – Pandoc-Standardstil aktiv)_"
        )

        sections.append(
            "# Export, Typst-Vorlagen & DIN-5008-Briefe\n\n"
            "Über `Strg+E` öffnet sich der Export-Dialog. Er unterstützt den Export einzelner Dateien "
            "sowie ganzer Buchprojekte (automatisch in der Kapitelreihenfolge des Projektbaums).\n\n"
            "## Unterstützte Zielformate\n\n"
            "- *PDF (Buch, Artikel, Jahrbuch) via Typst:* Hochwertiger Satz mit Blocksatz, Silbentrennung, "
            "Schusterjungen-/Hurenkinder-Schutz, umbrechbaren Fußnoten, optionalen Endnoten (inkl. klickbarer "
            "Sprungmarken) und automatischem Caching von Online-Bildern.\n"
            "- *PDF (DIN-5008-Geschäftsbrief) via Typst:* Fensterumschlag-Adressfeld, Falzmarken, "
            "Logo, rechte Informationsspalte sowie speicherbare Absender- und 1–3-spaltige Fußzeilen-Profile.\n"
            "- *Weitere Formate via Pandoc:* ePub (eBook), einzelne HTML-Datei, mehrseitiges HTML-Mini-CMS, "
            "OpenDocument (`.odt`), LaTeX (`.tex`), InDesign (`.icml`) und Markdown.\n"
            "- *Export-Profile:* Häufig genutzte Kombinationen (z. B. _MVAL Jahrbuch_ oder _Artikel DIN A4_) "
            "lassen sich oben im Export-Dialog unter einem Namen speichern und jederzeit per Klick abrufen.\n\n"
            "## Installierte Typst-Vorlagen\n\n"
            f"{tpl_table}\n\n"
            "## Zitierstile (CSL)\n\n"
            f"Derzeit erkannte CSL-Dateien: {csl_text}."
        )

    # ------------------------------------------------------------------
    # Kapitel 5: Installierte Plugins (Live)
    # ------------------------------------------------------------------
    if opts.get("sec_plugins", True):
        plugins = snapshot.get("plugins", [])
        by_cat: dict[str, list[Any]] = {}
        for info in plugins:
            is_active = (
                getattr(info, "enabled", False)
                and not getattr(info, "error", None)
                and not getattr(info, "hidden_reason", "")
            )
            if only_active and not is_active:
                continue
            cat = str(getattr(info, "category", "Sonstiges") or "Sonstiges")
            by_cat.setdefault(cat, []).append(info)

        plugin_parts: list[str] = [
            "# Installierte Plugins & Erweiterungen\n\n"
            "Erweiterungen liegen als eigenständige `.py`-Dateien im Ordner `plugins/` (Programmordner) "
            "oder im Benutzerverzeichnis (`%APPDATA%\\SchreibmaschinePY\\plugins\\`). Über "
            "*Plugins → Plugins verwalten…* lassen sich Plugins ohne Neustart aktivieren, deaktivieren "
            "oder als Favoriten (`★`) ganz oben im Menü anpinnen."
        ]

        if not by_cat:
            plugin_parts.append("_(Aktuell sind keine aktiven Plugins geladen.)_")
        else:
            cat_order = [
                "Lektorat",
                "Quellen & Medien",
                "Optik & UI",
                "Werkzeuge",
                "Audio & Sprache",
                "Büro & Post",
                "KI",
            ]
            ordered_cats = [c for c in cat_order if c in by_cat]
            ordered_cats += sorted(c for c in by_cat if c not in cat_order and c != "Sonstiges")
            if "Sonstiges" in by_cat:
                ordered_cats.append("Sonstiges")

            for cat in ordered_cats:
                rows = [
                    "| Plugin | Version | Status | Beschreibung |",
                    "| :--- | :--- | :--- | :--- |",
                ]
                for info in sorted(by_cat[cat], key=lambda x: str(getattr(x, "name", "")).lower()):
                    name = _djot_cell(getattr(info, "name", getattr(info, "plugin_id", "")))
                    ver = _djot_cell(getattr(info, "version", "1.0"))
                    desc = _djot_cell(getattr(info, "description", ""))
                    if getattr(info, "error", None):
                        status = "Fehler"
                    elif not getattr(info, "enabled", True):
                        status = "Deaktiviert"
                    elif getattr(info, "hidden_reason", ""):
                        status = _djot_cell(getattr(info, "hidden_reason", ""))
                    else:
                        status = "Aktiv"
                    rows.append(f"| *{name}* | {ver} | {status} | {desc} |")
                plugin_parts.append(f"## {cat}\n\n" + "\n".join(rows))

        sections.append("\n\n".join(plugin_parts))

    # ------------------------------------------------------------------
    # Kapitel 5b: Offline-Diktat & Audio-Transkription (whisper.cpp)
    # ------------------------------------------------------------------
    if opts.get("sec_diktat", True):
        sections.append(
            "# Offline-Diktat & Audio-Transkription (whisper.cpp)\n\n"
            "Das Plugin *Offline-Diktat & Transkription* (`Strg+Alt+T` oder über die Befehlspalette) "
            "wandelt Sprache am Mikrofon sowie fertige Audio-Aufnahmen *100 % lokal und offline* in "
            "sauberen Djot-Text um – ganz ohne Cloud, Abo oder Datenweitergabe.\n\n"
            "## Einrichtung von whisper.cpp & Hardware-Vorabcheck\n\n"
            "Im Diktat-Fenster öffnet ein Klick auf *⚙ Einrichten / Modelle…* den 1-Klick-Downloader. "
            "Alle heruntergeladenen Dateien stehen unter der freien MIT-Lizenz und landen ausschließlich "
            "im Benutzer- bzw. Portable-Ordner (`plugin_data/diktat_transkription/`). Vor jedem Download "
            "und Entpacken wird automatisch geprüft, ob genügend freier Speicherplatz vorhanden ist.\n\n"
            "Der integrierte *Hardware-Vorabcheck* erkennt vorhandene Grafikkarten samt VRAM und markiert "
            "die passende `whisper.cpp`-Variante mit *★ Empfohlen*:\n\n"
            "| Variante | Geeignet für | Hinweis |\n"
            "| :--- | :--- | :--- |\n"
            "| *CPU Standard* | Alle Windows-64-Bit-PCs | Kompakter Download (~12 MB), läuft überall zuverlässig |\n"
            "| *CPU OpenBLAS* | Systeme ohne NVIDIA-GPU | Beschleunigte Matrix-Berechnung auf der CPU |\n"
            "| *NVIDIA CUDA 11.8* | Ältere NVIDIA-GPUs (z. B. GTX 900 / 1000) | Sehr schnelles Live-Diktat & Quality-Pass; größerer Download |\n"
            "| *NVIDIA CUDA 12.4* | Neuere NVIDIA-GPUs (RTX / GTX 1600+) | Maximales GPU-Tempo; Warnung bei zu alter Karte |\n"
            "| *Eigener Vulkan-Build* | AMD-, Intel- & NVIDIA-GPUs ohne CUDA | Eigene Builds mit `ggml-vulkan.dll` werden automatisch erkannt |\n\n"
            "Über das Feld *Rechenart* (*Auto (GPU wenn vorhanden)* / *Nur CPU (-ng)*) lässt sich die "
            "GPU jederzeit deaktivieren. Bei einem VRAM- oder Treiberfehler schaltet das Plugin automatisch "
            "per `-ng` auf die CPU zurück.\n\n"
            "## Empfohlene Sprachmodelle (MIT-Lizenz)\n\n"
            "| Modell | Größe | Empfohlener Einsatz |\n"
            "| :--- | :--- | :--- |\n"
            "| `ggml-base-q5_1.bin` | ~60 MB | Ultrakompaktes Live-Vorschau-Modell für normale CPUs |\n"
            "| `ggml-small.bin` | ~465 MB | Wird mit aktiver GPU (CUDA/Vulkan) automatisch fürs Live-Diktat bevorzugt (saubereres Deutsch) |\n"
            "| `ggml-large-v3-turbo-q5_0.bin` | ~574 MB | *Empfohlen für Deutsch:* sehr hohe Genauigkeit für Quality-Pass & Datei-Import |\n"
            "| `ggml-medium.bin` | ~1,5 GB | Hohe Präzision für lange Vorträge und Fachtexte |\n\n"
            "## Live-Diktat, Untertitel-Overlay & Weiterdiktieren\n\n"
            "- *Zweistufiger Ablauf:* Während des Sprechens liefert ein schnelles Live-Modell sofortigen "
            "Text im großen, barrierearmen Untertitel-Overlay (Schriftgröße per `A−`/`A+` anpassbar, "
            "Pegel-Ampel rechts, Echtzeit-Waveform im Diktat-Fenster). Nach *⏹ Stopp* verfeinert der "
            "optionale *Quality-Pass* die verlustfrei mitgezeichnete Aufnahme mit dem Qualitäts-Modell.\n"
            "- *Direkt am Cursor:* Ist *Am Cursor* aktiviert, erscheint der vorläufige Live-Text sofort "
            "im Manuskript und wird nach Abschluss des Quality-Passes atomar (mit `Strg+Z` rückgängig "
            "machbar) durch die saubere Fassung ersetzt – ohne Dopplung.\n"
            "- *Weiterdiktieren:* Nach dem Stopp bzw. Quality-Pass erscheint im Overlay *🎙 Weiterdiktieren*. "
            "Der bereits fertige Text bleibt oben ausgegraut sichtbar (*✓ Bisher gesichert*), während neue "
            "Sätze darunter erscheinen und den bisherigen Kontext für Eigennamen mitnehmen.\n"
            "- *Eigennamen aus dem Lexikon:* Ein Klick auf *Aus Lexikon* übergibt Personen-, Orts- und "
            "Fachbegriffe als Erkennungshilfe.\n\n"
            "## Datei-Import, Audio-Formate & Speicherverwaltung\n\n"
            "- *Ohne FFmpeg (`audio_core`):* Die patentfreien Formate `.wav`, `.mp3`, `.flac` und `.ogg` "
            "(Vorbis) werden inklusive Sprachfilter (`sanft` / `stark` mit RNNoise) und Pausenerkennung "
            "direkt im RAM verarbeitet – ein externes FFmpeg ist dafür nicht erforderlich.\n"
            "- *Optionaler FFmpeg-Fallback:* Für `.m4a`/`.aac` (z. B. iPhone-Sprachmemos), `.opus` "
            "(WhatsApp-Sprachnachrichten) sowie Videodateien greift automatisch ein installiertes `ffmpeg.exe` "
            "(optional über `Zusatzprogramme_installieren.cmd`).\n"
            "- *Aufräumen & Entfernen:* Im Einrichtungsdialog zeigen die Speicherleiste den belegten und "
            "freien Platz sowie *📂 Ordner öffnen* den Ablageort. Ein Klick auf *🗑* entfernt `whisper.cpp` "
            "oder einzelne Modelle (inkl. älterer lokaler `.bin`-Dateien) restlos; beim Wechsel einer "
            "Engine-Variante werden alte DLL-Fragmente in `bin/` automatisch gelöscht."
        )

    # ------------------------------------------------------------------
    # Kapitel 7: Lokales Text-Analyse-Paket (text_core / Buch-Turbo)
    # ------------------------------------------------------------------
    if opts.get("sec_text_core", True):
        sections.append(
            "# Lokales Text-Analyse-Paket (text_core / „Buch-Turbo“)\n\n"
            "Das optionale Plugin *Text-Analyse-Paket (`text_core`)* (`Strg+Alt+A` oder über "
            "das Notizen-Panel) liefert überprüfbare, lokale Text-Signale komplett auf der CPU — "
            "ohne Cloud-APIs, ohne Ollama-Server und garantiert ohne stilles Umschreiben des "
            "eigenen Schreibstils. Djot-Kopf, Codeblöcke, Attribute und Notizen bleiben dabei "
            "stets geschützt.\n\n"
            "## Modulare Werkzeuge (T0–T6)\n\n"
            "| Modul | Aufgabe | Bedarf / Lizenz | Besonderheit |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| *T6* | Fremdsprachen-Finder (`{lang=...}`) | 0 MB (eingebaut) · MIT | Erkennt DE/EN/FR/LA/IT/ES-Zitate, 1-Klick `[Zitat]{lang=la}` + Kontextmenü |\n"
            "| *T1* | Stummer Komma-Lektor & Diktat-Glättung | ca. 282 MB INT8 ONNX · MIT | Strikter Diff-Filter (0 Wortänderungen); optional im Diktat-Plugin zuschaltbar |\n"
            "| *T4* | Verwechslungs-Radar (*das/dass, seid/seit, …*) | ca. 89 MB INT8 ONNX · Apache-2.0 | Kontextprüfung für deutsche Stolperpaare als Ergänzung zu `spylls` |\n"
            "| *T2* | Begriffs-, Orts- & Namen-Radar (GLiNER) | ca. 350 MB INT8 ONNX · Apache-2.0 | Freie Etiketten-Profile, Abgleich & 1-Klick in `lexikon.yaml` / `woerterbuch.txt` |\n"
            "| *T3* | Zeit- & Epochen-Finder | 0 MB extra (+ optional T2) · MIT | Daten, Jahrhunderte, Epochen & relative Angaben → 1-Klick in `zeitschiene.yaml` |\n"
            "| *T5* | ProjektGedächtnis & Doppelungs-Radar | 0 MB Basis (+ opt. 130 MB ONNX) | Notiz-Echo mit `@key` aus `literatur.bib` + kapitelübergreifendes Doppelungs-Radar |\n\n"
            "## Einrichtung, Speicherplatz & Bereinigung (T0)\n\n"
            "- *Portables Rust-Sidecar:* ONNX-Modelle laufen streng entkoppelt über "
            "`text-core-sidecar.exe` im Ordner `plugin_data\\text_core\\bin\\` (im Tab "
            "_Einrichtung & Speicher_ importier- oder übernehmbar).\n"
            "- *Gezielt laden & entfernen:* Jedes Modell lässt sich einzeln nachladen und "
            "jederzeit wieder rückstandslos von der Festplatte entfernen. Vor jedem Download "
            "prüft der Manager automatisch den freien Speicherplatz.\n"
            "- *Projekt-Cache:* Der T5-Absatzindex liegt unter `plugin_data\\text_core\\cache\\`, "
            "berechnet nur geänderte `.dj`-Dateien neu und lässt sich über _Cache leeren_ "
            "jederzeit zurücksetzen.\n"
        )

    # ------------------------------------------------------------------
    # Kapitel 8: Tastenkürzel & Befehlsreferenz (Live)
    # ------------------------------------------------------------------
    if opts.get("sec_shortcuts", True):
        commands: list[dict[str, str]] = list(snapshot.get("commands") or [])
        plugin_name_map = {
            str(getattr(p, "plugin_id", "")): str(getattr(p, "name", getattr(p, "plugin_id", "")))
            for p in (snapshot.get("plugins") or [])
        }

        core_cmds = [c for c in commands if c.get("source") == "core"]
        plugin_cmds = [c for c in commands if c.get("source") != "core"]

        # Kern-Befehle: erst alle mit Shortcut, dann die übrigen alphabetisch
        core_cmds.sort(key=lambda c: (0 if c.get("shortcut") else 1, str(c.get("title", "")).lower()))

        core_rows = [
            "| Befehl | Tastenkürzel |",
            "| :--- | :--- |",
        ]
        for c in core_cmds:
            t_str = _djot_cell(c.get("title", ""))
            sc_raw = str(c.get("shortcut", "") or "").strip()
            sc_str = f"`{_djot_cell(sc_raw)}`" if sc_raw else "—"
            core_rows.append(f"| {t_str} | {sc_str} |")

        sc_parts = [
            "# Tastenkürzel & Befehlsreferenz\n\n"
            "Alle hier aufgeführten Befehle sind zusätzlich jederzeit über die *Befehlspalette* "
            "(`Strg+P`) durchsuch- und ausführbar.\n\n"
            "## Kern-Befehle\n\n"
            + ("\n".join(core_rows) if len(core_rows) > 2 else "_(Keine Kern-Befehle registriert.)_")
        ]

        if plugin_cmds:
            plugin_cmds.sort(
                key=lambda c: (
                    plugin_name_map.get(c.get("source", ""), c.get("source", "")).lower(),
                    str(c.get("title", "")).lower(),
                )
            )
            p_rows = [
                "| Plugin | Befehl | Tastenkürzel |",
                "| :--- | :--- | :--- |",
            ]
            for c in plugin_cmds:
                src = str(c.get("source", "") or "")
                pname = _djot_cell(plugin_name_map.get(src, src))
                t_str = _djot_cell(c.get("title", ""))
                sc_raw = str(c.get("shortcut", "") or "").strip()
                sc_str = f"`{_djot_cell(sc_raw)}`" if sc_raw else "—"
                p_rows.append(f"| {pname} | {t_str} | {sc_str} |")
            sc_parts.append("## Plugin-Befehle\n\n" + "\n".join(p_rows))

        sections.append("\n\n".join(sc_parts))

    # ------------------------------------------------------------------
    # Kapitel 7: Themes, Wörterbücher & Speicherorte (Live)
    # ------------------------------------------------------------------
    if opts.get("sec_env", True):
        themes: list[tuple[str, str]] = snapshot.get("themes", [])
        dicts: list[str] = snapshot.get("dict_files", [])
        has_thesaurus = bool(snapshot.get("has_thesaurus", False))

        theme_list = (
            "\n".join(f"- *{name}* (`{key}`)" for key, name in themes)
            if themes
            else "- _(Standard-Themes geladen)_"
        )
        dict_str = (
            ", ".join(f"`{d}`" for d in dicts)
            if dicts
            else "_(Keine Hunspell-Wörterbücher gefunden – `.dic`/`.aff`-Dateien können im Ordner `assets/dicts/` ergänzt werden)_"
        )
        thes_str = "vorhanden (`openthesaurus.txt`)" if has_thesaurus else "nicht installiert (optional)"

        sections.append(
            "# Themes, Wörterbücher & Speicherorte\n\n"
            "## Verfügbare Themes\n\n"
            f"{theme_list}\n\n"
            "Eigene Themes lassen sich komfortabel im *Theme-Studio* (`Strg+P` → _Theme-Studio_, inkl. "
            "Farben, Texturen, Tipp-/Klingelsound und Ambience-Preset mit Probehören) bearbeiten oder als "
            "`.json`-Dateien im Benutzerordner ablegen.\n\n"
            "## Rechtschreibung & Synonyme\n\n"
            f"- *Erkannte Hunspell-Wörterbücher:* {dict_str}\n"
            f"- *OpenThesaurus (Synonyme):* {thes_str}\n"
            "- *Mehrsprachigkeit:* Fremdsprachige Fachbegriffe im Text einfach mit `[Begriff]{lang=en}` "
            "oder `{lang=la}` auszeichnen – die Rechtschreibprüfung schaltet pro Abschnitt automatisch um.\n\n"
            "## Speicherorte & Zusatzprogramme\n\n"
            "- *Installierte Version (Windows):* Programmdateien liegen im Programmordner; persönliche "
            "Einstellungen (`settings.json`), Export-Profile, Sound-Caches (`cache\\sounds\\`) und "
            "Plugin-Daten (z. B. Whisper-Engine & Modelle) werden sauber unter "
            "`%APPDATA%\\SchreibmaschinePY\\` gespeichert.\n"
            "- *Portable-Modus:* Existiert eine Datei `portable.flag` neben dem Programm, bleiben alle "
            "Einstellungen und Plugin-Daten direkt im Programmordner (ideal für USB-Sticks).\n"
            "- *Externe Werkzeuge (Pandoc & Typst):* Die Pfade lassen sich unter `Strg+,` → "
            "_Externe Programme_ per Klick auf _Automatisch im System suchen_ prüfen."
        )

    # ------------------------------------------------------------------
    # Optionales Bonus-Kapitel 8: Entwickler-Anhang (Plugin-API v2.1)
    # ------------------------------------------------------------------
    if opts.get("sec_dev_api", False):
        sections.append(
            "# Anhang: Plugin-API v2.1 (Kurzreferenz)\n\n"
            "Jedes Plugin ist eine eigenständige `.py`-Datei im Ordner `plugins/` mit einem "
            "`PLUGIN_META`-Dictionary (`name`, `version`, `category`, `description`, optional "
            "`admin_only` und `modes`) sowie einer Einstiegsfunktion `register(ctx)`.\n\n"
            "| Bereich | Wichtige Schnittstellen an `ctx` |\n"
            "| :--- | :--- |\n"
            "| *Kern & Status* | `window`, `editor`, `project`, `current_doc`, `theme`, `bib_path`, `lexicon`, `timeline`, `is_admin`, `app_mode`, `data_dir` |\n"
            "| *Editor & Markierung* | `get_text()`, `get_selection()`, `insert_text()`, `replace_selection()`, `set_highlights()`, `clear_highlights()`, `add_completer_words()` |\n"
            "| *UI & Befehle* | `add_command()`, `get_all_commands()`, `add_context_menu_hook()`, `add_panel_tab()`, `add_panel_button()`, `add_status_widget()`, `register_view_mode()`, `show_status()` |\n"
            "| *Export, Import & Bib* | `register_export_preprocessor()`, `register_import_postprocessor()`, `register_metadata_schema()`, `add_bib_entry()` |\n"
            "| *Events & Threads* | `on(event, cb)`, `on_unload(cb)`, `run_background(fn, on_done, on_error)` |\n"
            "| *Konfiguration* | `load_config()` / `save_config()` (global) sowie `load_project_config()` / `save_project_config()` (`projekt.yaml`) |"
        )

    return "\n\n".join(sections).strip() + "\n"


def book_templates_sorted(book_tpls: list[Path]) -> list[Path]:
    """Sortiert Buch-/Dokumentvorlagen (A4-Artikel, Buchdruck, Jahrbuch zuerst)."""
    prio = {"buch_artikel_a4.typ": 0, "buch_druck.typ": 1, "buch_jahrbuch.typ": 2}
    return sorted(book_tpls, key=lambda p: (prio.get(p.name, 99), p.name.lower()))


# -----------------------------------------------------------------------------
# Direkter PDF-Export über core/exporter.py (versionssicher über ExportOptions)
# -----------------------------------------------------------------------------
def _build_pdf_export_options(
    output_path: Path,
    template_path: Path | None,
    opts: dict[str, Any],
    snapshot: dict[str, Any],
):
    from core.exporter import ExportOptions

    valid_fields = {f.name for f in dataclass_fields(ExportOptions)}
    title = (opts.get("title") or "SchreibmaschinePY — Benutzerhandbuch").strip()
    subtitle = (opts.get("subtitle") or "").strip()
    author = (opts.get("author") or "").strip()
    version = snapshot.get("version", "4.3+")
    date_str = snapshot.get("date_str", date.today().strftime("%d.%m.%Y"))
    imprint = f"Version {version} · Stand {date_str}"

    typst_inputs: dict[str, str] = {
        "frontmatter": "true",
        "subtitle": subtitle,
        "imprint": imprint,
        "toc": "true",
        "toc_depth": "2",
        "margin_top": "24",
        "margin_bottom": "24",
        "par_style": "halfskip",
        "heading_numbering": "1.1" if opts.get("pdf_numbering", True) else "none",
        "header_mode": "section" if opts.get("pdf_header_footer", True) else "none",
        "header_rule": "true",
        "page_num_pos": "bottom-right" if opts.get("pdf_header_footer", True) else "bottom-center",
        "page_num_style": "of" if opts.get("pdf_header_footer", True) else "1",
        "page_num_first": "false",
    }

    raw_kwargs: dict[str, Any] = {
        "format_key": "pdf_book",
        "output_path": output_path,
        "title": title,
        "subtitle": subtitle,
        "author": author,
        "imprint": imprint,
        "lang": "de",
        "paper": "a4",
        "columns": 1,
        "font_size": 10.5,
        "margin_inside": 25.0,
        "margin_outside": 25.0,
        "margin_top": 24.0,
        "margin_bottom": 24.0,
        "include_toc": True,
        "toc_depth": 2,
        "include_frontmatter": True,
        "template_path": template_path,
        "citeproc": False,
        "typst_extra_inputs": typst_inputs,
    }
    filtered = {k: v for k, v in raw_kwargs.items() if k in valid_fields}
    return ExportOptions(**filtered)


def _export_handbook_pdf(ctx, djot_text: str, opts: dict[str, Any], snapshot: dict[str, Any], parent=None) -> None:
    default_dir = Path.home()
    if ctx.project is not None:
        root = getattr(ctx.project, "root_dir", None) or getattr(ctx.project, "root", None)
        if root:
            default_dir = Path(root)
    elif ctx.current_doc is not None and getattr(ctx.current_doc, "path", None):
        default_dir = Path(ctx.current_doc.path).parent

    out_str, _ = QFileDialog.getSaveFileName(
        parent or ctx.window,
        "Handbuch als PDF speichern",
        str(default_dir / "SchreibmaschinePY_Handbuch.pdf"),
        "PDF-Dokument (*.pdf);;Alle Dateien (*)",
    )
    if not out_str:
        return
    out_path = Path(out_str)
    if out_path.suffix.lower() != ".pdf":
        out_path = out_path.with_suffix(".pdf")

    tpl_path: Path | None = opts.get("template_path")
    if tpl_path is None:
        book_tpls = book_templates_sorted(snapshot.get("book_templates", []))
        if book_tpls:
            tpl_path = book_tpls[0]

    settings = getattr(ctx.window, "settings", None)
    if settings is None:
        from core.settings import AppSettings

        settings = AppSettings.load()

    manager = getattr(ctx, "_manager", None) or getattr(ctx.window, "plugin_manager", None)
    export_opts = _build_pdf_export_options(out_path, tpl_path, opts, snapshot)

    def _run():
        from core.exporter import Exporter

        exp = Exporter(settings, plugin_manager=manager)
        return exp.export_djot(djot_text, export_opts)

    def _on_done(result_path: Path):
        ctx.show_status(f"Handbuch-PDF erzeugt: {result_path.name}", 5000)
        reply = QMessageBox.question(
            parent or ctx.window,
            "Handbuch-PDF erstellt",
            f"Das Programm-Handbuch wurde erfolgreich erstellt:\n{result_path}\n\nJetzt öffnen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(result_path)))

    def _on_error(err: str):
        QMessageBox.critical(
            parent or ctx.window,
            "PDF-Export fehlgeschlagen",
            f"Das Handbuch konnte nicht als PDF exportiert werden:\n\n{err}",
        )

    ctx.show_status("Erzeuge Handbuch-PDF (Pandoc & Typst)…", 6000)
    if hasattr(ctx, "run_background"):
        ctx.run_background(_run, on_done=_on_done, on_error=_on_error)
    else:
        try:
            res = _run()
            _on_done(res)
        except Exception as exc:
            _on_error(str(exc))


# -----------------------------------------------------------------------------
# Dialog: Kapitel wählen, Live-Vorschau prüfen & speichern / exportieren
# -----------------------------------------------------------------------------
class _HandbuchDialog(QDialog):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.snapshot = _collect_system_snapshot(ctx)
        self.setWindowTitle("SchreibmaschinePY — Programm-Handbuch erstellen")
        self.resize(860, 600)

        root_layout = QVBoxLayout(self)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # --- Linke Seite: Einstellungen & Kapitelauswahl ---
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 6, 0)

        meta_box = QGroupBox("Dokument-Kopf")
        meta_form = QFormLayout(meta_box)
        self.ed_title = QLineEdit("SchreibmaschinePY — Benutzerhandbuch")
        self.ed_subtitle = QLineEdit(
            f"Kurzreferenz, Werkzeuge & Erweiterungen (Version {self.snapshot['version']})"
        )
        self.ed_author = QLineEdit("")
        self.ed_author.setPlaceholderText("Optional (z. B. Dein Name / Abteilung)")
        meta_form.addRow("Titel:", self.ed_title)
        meta_form.addRow("Untertitel:", self.ed_subtitle)
        meta_form.addRow("Autor:", self.ed_author)
        left_layout.addWidget(meta_box)

        chap_box = QGroupBox("Kapitel im Handbuch")
        chap_layout = QVBoxLayout(chap_box)
        self.cb_intro = QCheckBox("1. Erste Schritte & Oberfläche")
        self.cb_djot = QCheckBox("2. Djot-Kurzreferenz & Feinsatz")
        self.cb_projects = QCheckBox("3. Buchprojekte, Werkzeuge & Literatur")
        self.cb_export = QCheckBox("4. Export, Typst-Vorlagen & Briefe (Live)")
        self.cb_plugins = QCheckBox("5. Installierte Plugins (Live)")
        self.cb_diktat = QCheckBox("6. Offline-Diktat & Audio-Transkription (whisper.cpp)")
        self.cb_text_core = QCheckBox("7. Lokales Text-Analyse-Paket (text_core / Buch-Turbo)")
        self.cb_shortcuts = QCheckBox("8. Tastenkürzel & Befehlsreferenz (Live)")
        self.cb_env = QCheckBox("9. Themes, Wörterbücher & Speicherorte (Live)")
        self.cb_dev = QCheckBox("Anhang: Plugin-API v2.1 (Entwickler-Kurzreferenz)")

        for cb in (
            self.cb_intro,
            self.cb_djot,
            self.cb_projects,
            self.cb_export,
            self.cb_plugins,
            self.cb_diktat,
            self.cb_text_core,
            self.cb_shortcuts,
            self.cb_env,
        ):
            cb.setChecked(True)
            chap_layout.addWidget(cb)
        self.cb_dev.setChecked(False)
        chap_layout.addWidget(self.cb_dev)
        left_layout.addWidget(chap_box)

        opt_box = QGroupBox("Optionen & Direkt-PDF (DIN A4)")
        opt_layout = QVBoxLayout(opt_box)
        self.cb_only_active = QCheckBox("Nur aktive Plugins auflisten")
        self.cb_only_active.setChecked(True)
        opt_layout.addWidget(self.cb_only_active)

        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("PDF-Vorlage:"))
        self.cmb_template = QComboBox()
        for p in book_templates_sorted(self.snapshot.get("book_templates", [])):
            self.cmb_template.addItem(p.name, userData=p)
        if self.cmb_template.count() == 0:
            self.cmb_template.addItem("(Standard-Buchvorlage)", userData=None)
        tpl_row.addWidget(self.cmb_template, stretch=1)
        opt_layout.addLayout(tpl_row)

        self.cb_pdf_hf = QCheckBox("A4-Artikel: Lebende Kopfzeile & „Seite X von Y“")
        self.cb_pdf_hf.setChecked(True)
        self.cb_pdf_num = QCheckBox("A4-Artikel: Kapitel nummerieren (1.1)")
        self.cb_pdf_num.setChecked(True)
        opt_layout.addWidget(self.cb_pdf_hf)
        opt_layout.addWidget(self.cb_pdf_num)
        left_layout.addWidget(opt_box)

        left_layout.addStretch()
        splitter.addWidget(left)

        # --- Rechte Seite: Live-Vorschau des erzeugten Djot-Texts ---
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(6, 0, 0, 0)

        head_row = QHBoxLayout()
        head_row.addWidget(QLabel("Vorschau (erzeugtes Djot):"))
        head_row.addStretch()
        self.lbl_stats = QLabel("")
        self.lbl_stats.setStyleSheet("color: #6B665C; font-size: 11px;")
        head_row.addWidget(self.lbl_stats)
        right_layout.addLayout(head_row)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        right_layout.addWidget(self.preview, stretch=1)
        splitter.addWidget(right)

        splitter.setSizes([340, 500])
        root_layout.addWidget(splitter, stretch=1)

        # --- Untere Aktionsleiste ---
        btn_row = QHBoxLayout()
        self.btn_insert = QPushButton("In Editor einfügen")
        self.btn_insert.setToolTip("Fügt das Handbuch am Cursor in das aktuell offene Dokument ein")
        self.btn_save_dj = QPushButton("Als .dj speichern & öffnen…")
        self.btn_save_dj.setDefault(True)
        self.btn_export_pdf = QPushButton("Direkt als PDF exportieren…")
        self.btn_close = QPushButton("Schließen")

        btn_row.addWidget(self.btn_insert)
        btn_row.addWidget(self.btn_save_dj)
        btn_row.addWidget(self.btn_export_pdf)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_close)
        root_layout.addLayout(btn_row)

        # Signale verbinden
        for w in (self.ed_title, self.ed_subtitle, self.ed_author):
            w.textChanged.connect(self._refresh_preview)
        for cb in (
            self.cb_intro,
            self.cb_djot,
            self.cb_projects,
            self.cb_export,
            self.cb_plugins,
            self.cb_diktat,
            self.cb_text_core,
            self.cb_shortcuts,
            self.cb_env,
            self.cb_dev,
            self.cb_only_active,
        ):
            cb.toggled.connect(self._refresh_preview)

        self.btn_insert.clicked.connect(self._on_insert)
        self.btn_save_dj.clicked.connect(self._on_save_dj)
        self.btn_export_pdf.clicked.connect(self._on_export_pdf)
        self.btn_close.clicked.connect(self.accept)

        self._refresh_preview()

    def _current_opts(self) -> dict[str, Any]:
        return {
            "title": self.ed_title.text().strip(),
            "subtitle": self.ed_subtitle.text().strip(),
            "author": self.ed_author.text().strip(),
            "sec_intro": self.cb_intro.isChecked(),
            "sec_djot": self.cb_djot.isChecked(),
            "sec_projects": self.cb_projects.isChecked(),
            "sec_export": self.cb_export.isChecked(),
            "sec_plugins": self.cb_plugins.isChecked(),
            "sec_diktat": self.cb_diktat.isChecked(),
            "sec_text_core": self.cb_text_core.isChecked(),
            "sec_shortcuts": self.cb_shortcuts.isChecked(),
            "sec_env": self.cb_env.isChecked(),
            "sec_dev_api": self.cb_dev.isChecked(),
            "only_active_plugins": self.cb_only_active.isChecked(),
            "template_path": self.cmb_template.currentData(),
            "pdf_header_footer": self.cb_pdf_hf.isChecked(),
            "pdf_numbering": self.cb_pdf_num.isChecked(),
        }

    def _refresh_preview(self) -> None:
        djot = build_handbook_djot(self.snapshot, self._current_opts())
        self.preview.setPlainText(djot)
        words = len(djot.split())
        lines = djot.count("\n") + 1
        self.lbl_stats.setText(f"{words} Wörter · {lines} Zeilen")

    def _on_insert(self) -> None:
        djot = self.preview.toPlainText()
        if not djot.strip():
            return
        self.ctx.insert_text(djot)
        self.ctx.show_status("Programm-Handbuch am Cursor eingefügt.")
        self.accept()

    def _on_save_dj(self) -> None:
        djot = self.preview.toPlainText()
        if not djot.strip():
            return

        default_dir = Path.home()
        if self.ctx.project is not None:
            root = getattr(self.ctx.project, "root_dir", None) or getattr(self.ctx.project, "root", None)
            if root:
                default_dir = Path(root)
        elif self.ctx.current_doc is not None and getattr(self.ctx.current_doc, "path", None):
            default_dir = Path(self.ctx.current_doc.path).parent

        out_str, _ = QFileDialog.getSaveFileName(
            self,
            "Handbuch als Djot-Datei speichern",
            str(default_dir / "SchreibmaschinePY_Handbuch.dj"),
            "Djot-Dokument (*.dj);;Alle Dateien (*)",
        )
        if not out_str:
            return
        out_path = Path(out_str)
        if out_path.suffix.lower() != ".dj":
            out_path = out_path.with_suffix(".dj")

        try:
            from core.document import DjotDocument

            opts = self._current_opts()
            meta = {
                "titel": opts["title"] or "SchreibmaschinePY — Benutzerhandbuch",
                "status": "fertig",
                "tags": ["handbuch", "dokumentation"],
            }
            if opts["author"]:
                meta["autor"] = opts["author"]
            doc = DjotDocument(path=out_path, body=djot, metadata=meta)
            doc.save()
        except Exception as exc:
            QMessageBox.critical(self, "Fehler beim Speichern", str(exc))
            return

        if hasattr(self.ctx.window, "load_document"):
            self.ctx.window.load_document(out_path)
        self.ctx.show_status(f"Handbuch gespeichert und geöffnet: {out_path.name}", 4500)
        self.accept()

    def _on_export_pdf(self) -> None:
        opts = self._current_opts()
        djot = self.preview.toPlainText()
        if not djot.strip():
            return
        _export_handbook_pdf(self.ctx, djot, opts, self.snapshot, parent=self)


# -----------------------------------------------------------------------------
# Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def register(ctx) -> None:
    def _open_dialog() -> None:
        dlg = _HandbuchDialog(ctx, parent=ctx.window)
        dlg.exec()

    def _quick_pdf() -> None:
        snap = _collect_system_snapshot(ctx)
        opts = {
            "title": "SchreibmaschinePY — Benutzerhandbuch",
            "subtitle": f"Kurzreferenz, Werkzeuge & Erweiterungen (Version {snap['version']})",
            "author": "",
            "sec_intro": True,
            "sec_djot": True,
            "sec_projects": True,
            "sec_export": True,
            "sec_plugins": True,
            "sec_diktat": True,
            "sec_text_core": True,
            "sec_shortcuts": True,
            "sec_env": True,
            "sec_dev_api": False,
            "only_active_plugins": True,
            "pdf_header_footer": True,
            "pdf_numbering": True,
        }
        djot = build_handbook_djot(snap, opts)
        _export_handbook_pdf(ctx, djot, opts, snap, parent=ctx.window)

    ctx.add_command(
        title="Programm-Handbuch erstellen…",
        callback=_open_dialog,
        keywords="handbuch manual anleitung hilfe dokumentation djot pdf",
        menu_label="Programm-Handbuch erstellen…",
    )
    ctx.add_command(
        title="Programm-Handbuch direkt als DIN-A4-PDF erzeugen…",
        callback=_quick_pdf,
        keywords="handbuch pdf a4 export anleitung manual",
        menu_label="Handbuch direkt als A4-PDF…",
    )
