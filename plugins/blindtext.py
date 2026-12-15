from __future__ import annotations

import random
import re
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QAction, QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Blindtext-Generator",
    "version": "1.0.0",
    "description": (
        "Erzeugt mehrsprachigen Blindtext (Deutsch, Englisch, Pseudo-Latein) "
        "inkl. Djot-Format-Mix, export-sicherem Platzhalterbild und BibTeX-Zitaten."
    ),
}

DEFAULT_CONFIG = {
    "language": "de",
    "style": "frech",
    "unit": "paragraphs",  # paragraphs | words | chars
    "amount": 3,
    "add_lang_tag": True,
    "djot_mix": False,
    "opt_headings": True,
    "opt_inline": True,
    "opt_blocks": True,
    "opt_lists": True,
    "opt_table": True,
    "opt_footnote": True,
    "opt_editorial": False,
    "opt_image": False,
    "opt_bib": False,
    "image_mode": "generate",  # generate | existing
    "create_demo_bib": False,
}

# ---------------------------------------------------------------------------
# Eigene, frisch getextete Satzbausteine (kein Copy-Paste-Standardtext)
# ---------------------------------------------------------------------------

TEXT_BANKS: dict[str, dict[str, list[str]]] = {
    "de": {
        "formell": [
            "Die vorliegende Entwurfsfassung dient der strukturellen Prüfung von Satzspiegel, Zeilenfall und Absatzausgleich im laufenden Dokument.",
            "Sämtliche Angaben in diesem Abschnitt sind Platzhalter und werden vor der endgültigen Freigabe durch die geprüften Fachdaten ersetzt.",
            "Bei der typografischen Abstimmung ist besonders auf ein ruhiges Graubild sowie auf konsistente Abstände vor Überschriften zu achten.",
            "Durch die Trennung von Inhalt und Layout lassen sich umfangreiche Manuskripte ohne manuellen Nachformatierungsaufwand in verschiedene Zielformate überführen.",
            "Für die abschließende Qualitätskontrolle empfiehlt sich ein Probedruck im Zielformat, um Seitenumbrüche und Marginalien realistisch zu beurteilen.",
            "Die Dokumentation der einzelnen Arbeitsschritte gewährleistet eine nachvollziehbare Versionierung über sämtliche Projektphasen hinweg.",
            "Abweichungen in der Spaltenbreite oder Schriftgröße wirken sich unmittelbar auf die Lesbarkeit längerer Textpassagen aus.",
            "Mit Abschluss der gestalterischen Prüfung wird dieser Musterabschnitt vollständig aus dem produktiven Bestand entfernt.",
            "Eine klare Gliederung in Haupt- und Unterabschnitte erleichtert sowohl das Lektorat als auch die spätere Orientierung der Leserschaft.",
            "Die folgenden Zeilen simulieren einen fortlaufenden Sachtext mit durchschnittlicher deutscher Wortlänge und ausgewogenem Satzbau.",
        ],
        "persoenlich": [
            "Manchmal reicht ein halbvoller Becher Kaffee auf dem Schreibtisch, um einem noch leeren Blatt Papier seinen Schrecken zu nehmen.",
            "Während draußen der Regen leise gegen die Fensterscheibe klopft, füllt sich diese Seite vorerst mit ein paar freundlichen Platzhaltern.",
            "Es ist ein merkwürdig beruhigendes Gefühl, wenn Zeilen entstehen, die noch gar nichts beweisen müssen und einfach nur den Raum testen.",
            "Später stehen hier einmal echte Gedanken, vielleicht eine Geschichte vom letzten Herbst oder eine Notiz, die dir mitten in der Nacht eingefallen ist.",
            "Bis dahin halten diese Sätze dir einfach den Platz warm, rücken die Ränder zurecht und prüfen, ob die Schriftart heute gute Laune hat.",
            "Zwischen zwei Absätzen liegt oft mehr Atem, als man beim schnellen Korrekturlesen vermutet.",
            "Wenn du beim Durchblättern merkst, dass dein Auge entspannt über die Zeilen gleitet, hat dieser kleine Probelauf seinen Zweck schon erfüllt.",
            "Gute Texte entstehen selten auf Anhieb perfekt; meistens beginnen sie mit einem ehrlichen Entwurf und einer ordentlichen Portion Geduld.",
            "Vielleicht streichst du diesen Absatz in fünf Minuten wieder weg, und genau dafür ist er gemacht.",
            "Bis die richtigen Worte anklopfen, darf dieser Text hier ganz entspannt die Stellung halten.",
        ],
        "frech": [
            "Achtung, dies ist offiziell geprüfter Blindtext – falls der Chef gerade über die Schulter schaut: Nein, das hat nichts mit geheimen Wortbergen zu tun, es prüft nur das Layout.",
            "Hier steht noch kein echter Inhalt, sondern nur hochkonzentrierte Platzhalter-Energie, damit die Seite im Meeting schon mal nach fertiger Arbeit aussieht.",
            "Wer diesen Absatz bis zum letzten Punkt liest, hat entweder zu viel Kaffee getrunken oder misstraut der Formatierung grundsätzlich.",
            "Statt kryptischem Latein, bei dem alle nur höflich nicken und heimlich googeln, sagen diese Zeilen ganz offen: Ich bin nur hier, um die Seitenränder zu testen.",
            "Bitte nicht erschrecken – dieser Text verfolgt keine versteckte Firmenstrategie und enthält exakt null Prozent Buzzwords aus dem letzten Quartalsbericht.",
            "Wenn jemand fragt, was dieser Abschnitt inhaltlich bedeutet, lautet die einzig seriöse Antwort: Er verhindert, dass die Überschrift einsam im weißen Nichts verhungert.",
            "Man könnte hier natürlich tiefsinnige Weisheiten über Synergien notieren, aber ehrlicher Platzhaltertext spart allen Beteiligten wertvolle Lebenszeit.",
            "Sollte dieser Satz versehentlich im fertigen PDF landen, spendiert die Person am Export-Knopf eine Runde Kuchen für das gesamte Büro.",
            "Die Schriftgröße stimmt, der Zeilenabstand atmet, und der Drucker hat endlich etwas Sinnvolles zu tun, ohne dass jemand vorab ein Konzeptpapier schreiben musste.",
            "Kurz gesagt: Alles nur Kulisse für den Satzspiegel – der richtige Text zieht ein, sobald die nächste Kaffeemaschine durchgelaufen ist.",
        ],
    },
    "en": {
        "formell": [
            "This provisional passage is designed to evaluate typography, line measure, and vertical rhythm across the current document template.",
            "All statements within this section serve strictly as structural placeholders and will be replaced prior to final publication.",
            "Consistent margins and balanced paragraph spacing contribute significantly to the overall legibility of multi-page layouts.",
            "Separating semantic markup from visual styling ensures reliable exports across print, web, and electronic book formats.",
            "Before approving the final layout, a full proof render is recommended to verify page breaks, headers, and table alignment.",
            "Clear hierarchical headings allow both editors and readers to navigate complex documents without unnecessary friction.",
            "Adjustments to font size or column width immediately influence hyphenation patterns and visual density on the page.",
            "Once design verification is complete, this sample copy should be removed from the production manuscript.",
        ],
        "persoenlich": [
            "Every good draft starts with a quiet page and a few temporary lines just to see how the room feels.",
            "While the real story is still brewing alongside a fresh mug of coffee, these sentences happily hold the margins in place.",
            "There is something oddly comforting about watching paragraphs settle onto the page before the pressure of the final wording arrives.",
            "Soon enough, these lines will make way for actual chapters, sharp observations, and notes scribbled late in the evening.",
            "For now, they simply stretch out, test the line height, and make sure the layout treats your future words kindly.",
            "If your eyes glide comfortably from one line to the next, this modest rehearsal has already done its job.",
            "Feel free to delete every single word here the moment inspiration shows up at the door.",
            "Until then, consider this paragraph a friendly bookmark for the real text to come.",
        ],
        "frech": [
            "Relax—this is pure, unapologetic placeholder text, and no, it does not contain a secret code from upper management.",
            "Instead of pretending to be an ancient Roman treatise, this paragraph openly admits it is only here to keep the margins busy.",
            "If someone leans over your desk and asks what this section means, tell them it is a live stress test for your font choices.",
            "Zero corporate buzzwords were harmed in the making of this dummy text, though several coffee mugs were emptied.",
            "Should this sentence ever survive into the final printed brochure, somebody owes the entire team pastries on Monday morning.",
            "Reading this far proves two things: the typography is pleasantly readable, and you really should get back to the actual draft.",
            "Think of these lines as stunt doubles—they take the hits from page breaks so your real prose does not have to.",
            "Everything here is temporary scaffolding, proudly filling white space until the real words clock in.",
        ],
    },
}

# Eigener Pseudo-Latein-Wortbaukasten (erzeugt frische Sätze ohne Standard-Copy-Paste)
_LATIN_WORDS = [
    "scriba", "codex", "folium", "pagina", "littera", "verbum", "mensura", "ordo",
    "forma", "linea", "margo", "tabula", "nota", "capitulum", "textus", "volumen",
    "charta", "calamus", "atramentum", "typum", "signum", "clavis", "modus", "ratio",
    "spatium", "tempus", "locus", "opus", "finis", "initium", "numerus", "series",
    "brevis", "longus", "clarus", "rectus", "plenus", "novus", "vetus", "firmus",
    "levis", "gravis", "simplex", "duplex", "aequus", "aptus", "certus", "verus",
    "legit", "scribit", "ponit", "tenet", "ducit", "format", "servat", "monstrat",
    "manet", "crescit", "fluit", "transit", "iacet", "stat", "currit", "valet",
    "cum", "per", "sub", "inter", "sine", "pro", "ante", "post", "super", "circa",
    "etiam", "tamen", "igitur", "ergo", "semper", "nunc", "olim", "item", "simul",
]

_BIB_KEY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")


# ---------------------------------------------------------------------------
# Hilfsfunktionen: Projektordner, Bild-Generator, BibTeX-Erkennung
# ---------------------------------------------------------------------------

def _resolve_base_dir(ctx) -> Path | None:
    """Ermittelt den Projektordner oder Ordner der aktuellen Datei."""
    proj = getattr(ctx, "project", None)
    if proj is not None:
        for attr in ("root_dir", "root", "path"):
            val = getattr(proj, attr, None)
            if val and Path(val).exists():
                return Path(val)
    doc = getattr(ctx, "current_doc", None)
    if doc is not None and getattr(doc, "path", None):
        p = Path(doc.path)
        if p.parent.exists():
            return p.parent
    return None


def _resolve_bib_path(ctx, base_dir: Path | None) -> Path | None:
    """Ermittelt den Pfad zur literatur.bib, falls bekannt oder im Projekt vorhanden."""
    bib_val = getattr(ctx, "bib_path", None)
    if bib_val:
        return Path(bib_val)
    if base_dir is not None:
        cand = base_dir / "literatur.bib"
        if cand.exists():
            return cand
        # Auch eine Ebene höher prüfen (falls base_dir = manuskript/)
        parent_cand = base_dir.parent / "literatur.bib"
        if parent_cand.exists():
            return parent_cand
        return cand
    return None


def _read_bib_keys(bib_path: Path | None) -> list[str]:
    if bib_path is None or not bib_path.exists():
        return []
    try:
        content = bib_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    keys: list[str] = []
    for m in _BIB_KEY_RE.finditer(content):
        k = m.group(1).strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def _ensure_demo_bib_entry(bib_path: Path) -> str:
    """Legt bei Bedarf einen sauberen Demo-Eintrag @blindtext2026 an."""
    demo_key = "blindtext2026"
    existing = _read_bib_keys(bib_path)
    if demo_key in existing:
        return demo_key
    entry = (
        "\n@book{blindtext2026,\n"
        "  author    = {Muster, Erika},\n"
        "  title     = {Handbuch der gepflegten Platzhalter},\n"
        "  publisher = {Werkstatt-Verlag},\n"
        "  year      = {2026},\n"
        "  address   = {Dessau}\n"
        "}\n"
    )
    bib_path.parent.mkdir(parents=True, exist_ok=True)
    if bib_path.exists():
        old = bib_path.read_text(encoding="utf-8", errors="ignore")
        bib_path.write_text(old.rstrip() + "\n" + entry, encoding="utf-8")
    else:
        bib_path.write_text(entry.lstrip(), encoding="utf-8")
    return demo_key


def _find_existing_project_images(base_dir: Path | None) -> list[Path]:
    if base_dir is None:
        return []
    img_dir = base_dir / "bilder"
    if not img_dir.is_dir():
        return []
    exts = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
    return sorted(p for p in img_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)


def _generate_placeholder_image(base_dir: Path, filename: str = "blindtext_platzhalter.png") -> Path:
    """Erzeugt eine dezente 800x450-Platzhaltergrafik im warmen Papier-Look."""
    img_dir = base_dir / "bilder"
    img_dir.mkdir(parents=True, exist_ok=True)
    out_path = img_dir / filename

    w, h = 800, 450
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor("#F4EFE6"))

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Dezenter Rahmen & Diagonalen
    painter.setPen(QPen(QColor("#C8BFA8"), 3))
    painter.drawRect(14, 14, w - 28, h - 28)

    painter.setPen(QPen(QColor("#DFD7C5"), 1.5, Qt.PenStyle.DashLine))
    painter.drawLine(14, 14, w - 14, h - 14)
    painter.drawLine(w - 14, 14, 14, h - 14)

    # Mittige Karte
    card = QRectF(w * 0.22, h * 0.34, w * 0.56, h * 0.32)
    painter.setBrush(QColor("#FAF7F1"))
    painter.setPen(QPen(QColor("#B8AE98"), 1.5))
    painter.drawRoundedRect(card, 10, 10)

    painter.setPen(QColor("#3E3A32"))
    title_font = QFont("Georgia", 20, QFont.Weight.Bold)
    painter.setFont(title_font)
    painter.drawText(
        QRectF(card.left(), card.top() + 18, card.width(), 44),
        Qt.AlignmentFlag.AlignCenter,
        "Platzhalter-Abbildung",
    )

    painter.setPen(QColor("#756E60"))
    sub_font = QFont("Segoe UI", 12)
    painter.setFont(sub_font)
    painter.drawText(
        QRectF(card.left(), card.top() + 66, card.width(), 34),
        Qt.AlignmentFlag.AlignCenter,
        "800 × 450 px  •  SchreibmaschinePY",
    )

    painter.end()
    img.save(str(out_path), "PNG")
    return out_path


# ---------------------------------------------------------------------------
# Text- & Djot-Generator
# ---------------------------------------------------------------------------

def _make_latin_sentence(rng: random.Random) -> str:
    n_words = rng.randint(8, 16)
    words = [rng.choice(_LATIN_WORDS) for _ in range(n_words)]
    if n_words >= 11:
        comma_pos = rng.randint(3, n_words - 4)
        words[comma_pos] = words[comma_pos] + ","
    words[0] = words[0].capitalize()
    return " ".join(words) + "."


def _sentence_stream(lang: str, style: str, seed: int | None = None):
    rng = random.Random(seed)
    if lang == "la":
        while True:
            yield _make_latin_sentence(rng)
    bank = TEXT_BANKS.get(lang, TEXT_BANKS["de"])
    pool = list(bank.get(style, next(iter(bank.values()))))
    while True:
        shuffled = pool[:]
        rng.shuffle(shuffled)
        for s in shuffled:
            yield s


def _build_paragraphs(
    lang: str,
    style: str,
    unit: str,
    amount: int,
    seed: int = 42,
) -> list[str]:
    amount = max(1, int(amount))
    rng = random.Random(seed)
    stream = _sentence_stream(lang, style, seed=seed + 7)

    if unit == "paragraphs":
        paragraphs: list[str] = []
        for _ in range(amount):
            n_sent = rng.randint(3, 5)
            paragraphs.append(" ".join(next(stream) for _ in range(n_sent)))
        return paragraphs

    # Wörter oder Zeichen: sauber am Satzende abrunden und in Absätze gliedern
    collected: list[str] = []
    total = 0
    while total < amount:
        s = next(stream)
        collected.append(s)
        if unit == "words":
            total += len(s.split())
        else:
            total += len(s) + 1

    # In lesbare Absätze (ca. 3–4 Sätze) gruppieren
    paragraphs = []
    idx = 0
    while idx < len(collected):
        step = rng.randint(3, 4)
        paragraphs.append(" ".join(collected[idx : idx + step]))
        idx += step
    return paragraphs


def _decorate_inline(paragraph: str, lang: str) -> str:
    """Streut Djot-Inline-Formatierungen sauber in einen Absatz ein."""
    words = paragraph.split(" ")
    if len(words) < 12:
        return paragraph
    words[2] = f"*{words[2]}*"
    words[5] = f"_{words[5]}_"
    words[8] = f"{{={words[8]}=}}"
    if len(words) > 14:
        words[11] = f"`{words[11].strip('.,;:!?')}`"
    if lang == "de":
        return " ".join(words) + " (vgl. H~2~O und 10^3^ Einheiten)."
    if lang == "en":
        return " ".join(words) + " (cf. H~2~O and 10^3^ units)."
    return " ".join(words) + " (H~2~O, 10^3^)."


def generate_blindtext(
    cfg: dict,
    *,
    bib_key: str | None = None,
    image_rel_path: str | None = None,
    seed: int = 42,
) -> str:
    lang = cfg.get("language", "de")
    style = cfg.get("style", "frech")
    unit = cfg.get("unit", "paragraphs")
    amount = int(cfg.get("amount", 3))
    add_lang_tag = bool(cfg.get("add_lang_tag", True))
    djot_mix = bool(cfg.get("djot_mix", False))

    paragraphs = _build_paragraphs(lang, style, unit, amount, seed=seed)
    blocks: list[str] = []

    if not djot_mix:
        blocks.extend(paragraphs)
    else:
        is_en = lang == "en"
        is_la = lang == "la"

        # 1. Überschriften
        if cfg.get("opt_headings", True):
            if is_en:
                blocks.append("# Sample Chapter: Layout & Typesetting")
                blocks.append("## First Section")
            elif is_la:
                blocks.append("# Capitulum Primum: Forma et Ordo")
                blocks.append("## Sectio Prima")
            else:
                blocks.append("# Musterkapitel: Satzspiegel & Layout")
                blocks.append("## Erster Abschnitt")

        # 2. Erster Absatz (ggf. mit Inline-Auszeichnungen, Fußnote & Zitat)
        first_p = paragraphs[0] if paragraphs else ""
        if cfg.get("opt_inline", True) and first_p:
            first_p = _decorate_inline(first_p, lang)
        if cfg.get("opt_footnote", True) and first_p:
            first_p = first_p.rstrip(".") + "[^bt1]."
        if cfg.get("opt_bib", False) and bib_key and first_p:
            page_lbl = "p. 12" if is_en else "S. 12"
            first_p = first_p.rstrip(".") + f" [@{bib_key}, {page_lbl}]."
        if first_p:
            blocks.append(first_p)

        # 3. Blockzitat, Hinweis-Box, Codeblock
        if cfg.get("opt_blocks", True):
            if is_en:
                blocks.append(
                    "> Good typography is invisible until someone forgets to test the margins."
                )
                blocks.append(
                    "::: hinweis\n"
                    "*Note:* This Djot container tests shaded callout boxes across PDF and HTML exports.\n"
                    ":::"
                )
            elif is_la:
                blocks.append("> Ordo clarus et mensura recta paginam servant.")
                blocks.append(
                    "::: hinweis\n"
                    "*Nota:* Capsa typographica pro probatione formae.\n"
                    ":::"
                )
            else:
                blocks.append(
                    "> Ein guter Satzspiegel fällt nicht laut auf – er lässt den Text einfach atmen."
                )
                blocks.append(
                    "::: hinweis\n"
                    "*Hinweis:* Dieser Djot-Container prüft abgesetzte Infoboxen im Typst-, HTML- und ePub-Export.\n"
                    ":::"
                )
            blocks.append(
                "```python\n"
                "def satzspiegel_pruefen(zeilen: int = 30) -> str:\n"
                '    return f"Normseite bereit ({zeilen} Zeilen)"\n'
                "```"
            )

        # 4. Mittlere Absätze + Szenentrenner
        if len(paragraphs) > 1:
            if cfg.get("opt_headings", True):
                blocks.append("---")
                blocks.append("### Details & Beispiele" if lang == "de" else "### Details & Examples")
            blocks.append(paragraphs[1])

        # 5. Bild (nur wenn export-sicherer Pfad vorhanden)
        if cfg.get("opt_image", False) and image_rel_path:
            caption = "Placeholder figure for layout testing" if is_en else "Platzhalter-Abbildung für den Satztest"
            if cfg.get("opt_bib", False) and bib_key:
                caption += f" [@{bib_key}]"
            blocks.append(f'![{caption}]({image_rel_path}){{.zentriert width="70%"}}')

        # 6. Listen (Aufzählung, nummeriert, Definitionsliste)
        if cfg.get("opt_lists", True):
            if is_en:
                blocks.append(
                    "- Clean line breaks and balanced hyphenation\n"
                    "- Consistent spacing before headings\n"
                    "- Reliable export without missing assets"
                )
                blocks.append(
                    "1. Insert sample text\n"
                    "2. Check margins and page breaks\n"
                    "3. Replace with real manuscript content"
                )
                blocks.append(
                    ": Djot\n\n"
                    "  A lightweight, unambiguous markup syntax for prose and structured documents."
                )
            else:
                blocks.append(
                    "- Ruhiges Graubild und sauberer Zeilenfall\n"
                    "- Einheitliche Abstände vor Überschriften\n"
                    "- Absturzsicherer Export ohne fehlende Medien"
                )
                blocks.append(
                    "1. Blindtext an der Cursorposition einfügen\n"
                    "2. Satzspiegel und Seitenumbrüche im Export prüfen\n"
                    "3. Platzhalter durch das echte Manuskript ersetzen"
                )
                blocks.append(
                    ": Djot\n\n"
                    "  Eine klare, eindeutige Auszeichnungssprache für Romane, Sachtexte und Briefe."
                )

        # 7. Sauber spaltenbündige Tabelle mit Beschriftung
        if cfg.get("opt_table", True):
            if is_en:
                blocks.append(
                    "| Element       | Target Format | Status |\n"
                    "|---------------|---------------|--------|\n"
                    "| Typography    | Typst PDF     | Ready  |\n"
                    "| E-Book Layout | ePub 3        | Ready  |\n"
                    "| Web Preview   | HTML5         | Ready  |\n"
                    "^ Sample table for column alignment and caption testing"
                )
            else:
                blocks.append(
                    "| Element       | Zielformat | Status |\n"
                    "|---------------|------------|--------|\n"
                    "| Satzspiegel   | Typst PDF  | Bereit |\n"
                    "| E-Book-Satz   | ePub 3     | Bereit |\n"
                    "| Web-Vorschau  | HTML5      | Bereit |\n"
                    "^ Mustertabelle zur Prüfung von Spaltenbreite und Beschriftung"
                )

        # 8. Lektorats-Beispiele
        if cfg.get("opt_editorial", False):
            if is_en:
                blocks.append(
                    "This line demonstrates {-removed-} {+inserted+} phrasing "
                    "and a highlighted {=review note=} {% Check wording before print %}."
                )
            else:
                blocks.append(
                    "Diese Zeile zeigt {-gestrichene-} {+eingefügte+} Formulierungen "
                    "sowie einen {=farbigen Marker=} {% Vor dem Druck noch einmal prüfen %}."
                )

        # Restliche Absätze anhängen
        if len(paragraphs) > 2:
            blocks.extend(paragraphs[2:])

        # 9. Fußnoten-Definition am Ende
        if cfg.get("opt_footnote", True):
            if is_en:
                blocks.append(
                    "[^bt1]: Sample footnote generated by the Blindtext plugin to verify note layout."
                )
            else:
                blocks.append(
                    "[^bt1]: Musterfußnote aus dem Blindtext-Plugin zur Prüfung des Fußnoten- oder Endnotensatzes."
                )

    result = "\n\n".join(b for b in blocks if b.strip())

    # Optionales Djot-Sprach-Tag für die Rechtschreibprüfung (spylls)
    if add_lang_tag and lang in ("en", "la"):
        result = f"{{lang={lang}}}\n:::\n{result}\n:::"

    return result + "\n"


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------

class BlindtextDialog(QDialog):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Blindtext-Generator (Djot)")
        self.resize(940, 660)

        self.base_dir = _resolve_base_dir(ctx)
        self.bib_path = _resolve_bib_path(ctx, self.base_dir)
        self.bib_keys = _read_bib_keys(self.bib_path)
        self.existing_images = _find_existing_project_images(self.base_dir)
        self._seed = random.randint(1, 99999)

        self.cfg = dict(DEFAULT_CONFIG)
        if hasattr(ctx, "load_config"):
            try:
                loaded = ctx.load_config(DEFAULT_CONFIG)
                if isinstance(loaded, dict):
                    self.cfg.update(loaded)
            except Exception:
                pass

        self._build_ui()
        self._load_cfg_to_ui()
        self._update_preview()

    def _build_ui(self):
        root = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # ---- Linke Seite: Einstellungen ----
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 6, 0)

        # 1. Sprache & Tonlage
        grp_lang = QGroupBox("Sprache & Stil")
        form_lang = QFormLayout(grp_lang)

        self.combo_lang = QComboBox()
        self.combo_lang.addItem("Deutsch", "de")
        self.combo_lang.addItem("Englisch", "en")
        self.combo_lang.addItem("Pseudo-Latein (Lorem-Stil)", "la")
        form_lang.addRow("Sprache:", self.combo_lang)

        self.combo_style = QComboBox()
        self.combo_style.addItem("Formell / Sachlich", "formell")
        self.combo_style.addItem("Persönlich / Erzählend", "persoenlich")
        self.combo_style.addItem("Witzig / Frech (Chef-sicher)", "frech")
        form_lang.addRow("Tonlage:", self.combo_style)

        self.chk_lang_tag = QCheckBox("Djot-Sprach-Tag setzen ({lang=en} / {lang=la})")
        self.chk_lang_tag.setToolTip(
            "Schützt englische oder lateinische Blindtexte vor roten Wellenlinien in der Rechtschreibprüfung."
        )
        form_lang.addRow("", self.chk_lang_tag)
        left_lay.addWidget(grp_lang)

        # 2. Umfang & Presets
        grp_len = QGroupBox("Umfang")
        len_lay = QVBoxLayout(grp_len)

        row_amt = QHBoxLayout()
        self.spin_amount = QSpinBox()
        self.spin_amount.setRange(1, 50000)
        self.spin_amount.setValue(3)
        self.combo_unit = QComboBox()
        self.combo_unit.addItem("Absätze", "paragraphs")
        self.combo_unit.addItem("Wörter (ca.)", "words")
        self.combo_unit.addItem("Zeichen (ca.)", "chars")
        row_amt.addWidget(self.spin_amount, stretch=1)
        row_amt.addWidget(self.combo_unit, stretch=1)
        len_lay.addLayout(row_amt)

        row_presets = QHBoxLayout()
        for label, unit, val in (
            ("3 Absätze", "paragraphs", 3),
            ("DIN-Brief (900 Z.)", "chars", 900),
            ("1 Normseite (1.800 Z.)", "chars", 1800),
            ("Kapitel (500 W.)", "words", 500),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, u=unit, v=val: self._apply_preset(u, v))
            row_presets.addWidget(btn)
        len_lay.addLayout(row_presets)
        left_lay.addWidget(grp_len)

        # 3. Djot-Format-Mix
        self.grp_djot = QGroupBox("Djot-Format-Mix (Export- & Satztest)")
        self.grp_djot.setCheckable(True)
        grid = QGridLayout(self.grp_djot)

        self.chk_headings = QCheckBox("Überschriften (#–###) & Trenner")
        self.chk_inline = QCheckBox("Inline (*fett*, _kursiv_, Marker, Code)")
        self.chk_blocks = QCheckBox("Zitat (>), Hinweis-Box, Codeblock")
        self.chk_lists = QCheckBox("Listen & Definitionsliste")
        self.chk_table = QCheckBox("Tabelle mit Beschriftung")
        self.chk_footnote = QCheckBox("Fußnote ([^bt1])")
        self.chk_editorial = QCheckBox("Lektorat ({+…+}, {-…-}, {%…%})")

        grid.addWidget(self.chk_headings, 0, 0)
        grid.addWidget(self.chk_inline, 0, 1)
        grid.addWidget(self.chk_blocks, 1, 0)
        grid.addWidget(self.chk_lists, 1, 1)
        grid.addWidget(self.chk_table, 2, 0)
        grid.addWidget(self.chk_footnote, 2, 1)
        grid.addWidget(self.chk_editorial, 3, 0, 1, 2)

        # Bild-Option (export-sicher)
        self.chk_image = QCheckBox("Bild einfügen (export-sicher)")
        self.combo_img_mode = QComboBox()
        self.combo_img_mode.addItem("Platzhalter-PNG in bilder/ erzeugen", "generate")
        if self.existing_images:
            self.combo_img_mode.addItem(
                f"Vorhandenes Bild ({self.existing_images[0].name})", "existing"
            )
        if self.base_dir is None:
            self.chk_image.setEnabled(False)
            self.combo_img_mode.setEnabled(False)
            self.chk_image.setToolTip(
                "Erst verfügbar, wenn das Dokument gespeichert oder ein Projekt geöffnet ist."
            )
        grid.addWidget(self.chk_image, 4, 0)
        grid.addWidget(self.combo_img_mode, 4, 1)

        # BibTeX-Option (export-sicher)
        self.chk_bib = QCheckBox("BibTeX-Zitat ([@key])")
        self.chk_demo_bib = QCheckBox("Demo @blindtext2026 anlegen")
        if self.bib_keys:
            self.chk_bib.setText(f"BibTeX-Zitat ([@{self.bib_keys[0]}])")
            self.chk_demo_bib.setVisible(False)
        else:
            self.chk_demo_bib.setToolTip(
                "Legt einen sauberen Demo-Eintrag in literatur.bib an, damit --citeproc ohne Fehler läuft."
            )
            if self.bib_path is None:
                self.chk_bib.setEnabled(False)
                self.chk_demo_bib.setEnabled(False)
                self.chk_bib.setToolTip("Keine literatur.bib und kein Projektordner gefunden.")

        grid.addWidget(self.chk_bib, 5, 0)
        grid.addWidget(self.chk_demo_bib, 5, 1)

        left_lay.addWidget(self.grp_djot)
        left_lay.addStretch(1)

        # ---- Rechte Seite: Live-Vorschau ----
        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(6, 0, 0, 0)

        head_row = QHBoxLayout()
        self.lbl_stats = QLabel("Vorschau")
        self.lbl_stats.setStyleSheet("font-weight: bold;")
        btn_shuffle = QPushButton("Neu würfeln")
        btn_shuffle.clicked.connect(self._reshuffle)
        head_row.addWidget(self.lbl_stats, stretch=1)
        head_row.addWidget(btn_shuffle)
        right_lay.addLayout(head_row)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFont("Consolas", 10))
        right_lay.addWidget(self.preview, stretch=1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([430, 500])
        root.addWidget(splitter, stretch=1)

        # ---- Fußzeile ----
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        btn_insert = QPushButton("Am Cursor einfügen")
        btn_insert.setDefault(True)
        btn_insert.clicked.connect(self._on_insert)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_insert)
        root.addLayout(btn_row)

        # Signale verbinden
        for w in (
            self.combo_lang,
            self.combo_style,
            self.combo_unit,
            self.combo_img_mode,
        ):
            w.currentIndexChanged.connect(self._update_preview)
        self.spin_amount.valueChanged.connect(self._update_preview)
        self.grp_djot.toggled.connect(self._update_preview)
        for chk in (
            self.chk_lang_tag,
            self.chk_headings,
            self.chk_inline,
            self.chk_blocks,
            self.chk_lists,
            self.chk_table,
            self.chk_footnote,
            self.chk_editorial,
            self.chk_image,
            self.chk_bib,
            self.chk_demo_bib,
        ):
            chk.toggled.connect(self._update_preview)

    def _load_cfg_to_ui(self):
        self.combo_lang.setCurrentIndex(
            max(0, self.combo_lang.findData(self.cfg.get("language", "de")))
        )
        self.combo_style.setCurrentIndex(
            max(0, self.combo_style.findData(self.cfg.get("style", "frech")))
        )
        self.combo_unit.setCurrentIndex(
            max(0, self.combo_unit.findData(self.cfg.get("unit", "paragraphs")))
        )
        self.spin_amount.setValue(int(self.cfg.get("amount", 3)))
        self.chk_lang_tag.setChecked(bool(self.cfg.get("add_lang_tag", True)))
        self.grp_djot.setChecked(bool(self.cfg.get("djot_mix", False)))

        self.chk_headings.setChecked(bool(self.cfg.get("opt_headings", True)))
        self.chk_inline.setChecked(bool(self.cfg.get("opt_inline", True)))
        self.chk_blocks.setChecked(bool(self.cfg.get("opt_blocks", True)))
        self.chk_lists.setChecked(bool(self.cfg.get("opt_lists", True)))
        self.chk_table.setChecked(bool(self.cfg.get("opt_table", True)))
        self.chk_footnote.setChecked(bool(self.cfg.get("opt_footnote", True)))
        self.chk_editorial.setChecked(bool(self.cfg.get("opt_editorial", False)))

        if self.chk_image.isEnabled():
            self.chk_image.setChecked(bool(self.cfg.get("opt_image", False)))
        idx_img = self.combo_img_mode.findData(self.cfg.get("image_mode", "generate"))
        if idx_img >= 0:
            self.combo_img_mode.setCurrentIndex(idx_img)

        if self.chk_bib.isEnabled():
            self.chk_bib.setChecked(bool(self.cfg.get("opt_bib", False)))
        self.chk_demo_bib.setChecked(bool(self.cfg.get("create_demo_bib", False)))

    def _collect_cfg(self) -> dict:
        return {
            "language": self.combo_lang.currentData() or "de",
            "style": self.combo_style.currentData() or "frech",
            "unit": self.combo_unit.currentData() or "paragraphs",
            "amount": self.spin_amount.value(),
            "add_lang_tag": self.chk_lang_tag.isChecked(),
            "djot_mix": self.grp_djot.isChecked(),
            "opt_headings": self.chk_headings.isChecked(),
            "opt_inline": self.chk_inline.isChecked(),
            "opt_blocks": self.chk_blocks.isChecked(),
            "opt_lists": self.chk_lists.isChecked(),
            "opt_table": self.chk_table.isChecked(),
            "opt_footnote": self.chk_footnote.isChecked(),
            "opt_editorial": self.chk_editorial.isChecked(),
            "opt_image": self.chk_image.isEnabled() and self.chk_image.isChecked(),
            "image_mode": self.combo_img_mode.currentData() or "generate",
            "opt_bib": self.chk_bib.isEnabled() and self.chk_bib.isChecked(),
            "create_demo_bib": self.chk_demo_bib.isChecked(),
        }

    def _apply_preset(self, unit: str, amount: int):
        idx = self.combo_unit.findData(unit)
        if idx >= 0:
            self.combo_unit.setCurrentIndex(idx)
        self.spin_amount.setValue(amount)

    def _reshuffle(self):
        self._seed = random.randint(1, 999999)
        self._update_preview()

    def _preview_bib_key(self, cfg: dict) -> str | None:
        if not cfg.get("opt_bib"):
            return None
        if self.bib_keys:
            return self.bib_keys[0]
        if cfg.get("create_demo_bib") and self.bib_path is not None:
            return "blindtext2026"
        return None

    def _preview_image_path(self, cfg: dict) -> str | None:
        if not cfg.get("opt_image") or self.base_dir is None:
            return None
        if cfg.get("image_mode") == "existing" and self.existing_images:
            return f"bilder/{self.existing_images[0].name}"
        return "bilder/blindtext_platzhalter.png"

    def _update_preview(self):
        cfg = self._collect_cfg()
        is_latin = cfg["language"] == "la"
        self.combo_style.setEnabled(not is_latin)
        self.chk_lang_tag.setEnabled(cfg["language"] in ("en", "la"))

        text = generate_blindtext(
            cfg,
            bib_key=self._preview_bib_key(cfg),
            image_rel_path=self._preview_image_path(cfg),
            seed=self._seed,
        )
        self.preview.setPlainText(text)
        n_words = len(text.split())
        n_chars = len(text)
        self.lbl_stats.setText(f"Vorschau  ({n_words} Wörter • {n_chars} Zeichen)")

    def _on_insert(self):
        cfg = self._collect_cfg()

        # 1. Bild-Datei ggf. jetzt erst real erzeugen
        image_rel: str | None = None
        if cfg["djot_mix"] and cfg["opt_image"] and self.base_dir is not None:
            if cfg["image_mode"] == "existing" and self.existing_images:
                image_rel = f"bilder/{self.existing_images[0].name}"
            else:
                try:
                    out = _generate_placeholder_image(self.base_dir)
                    image_rel = f"bilder/{out.name}"
                except Exception as exc:
                    QMessageBox.warning(
                        self,
                        "Platzhalterbild",
                        f"Das Platzhalterbild konnte nicht erzeugt werden:\n{exc}",
                    )

        # 2. BibTeX-Key ggf. anlegen
        bib_key: str | None = None
        if cfg["djot_mix"] and cfg["opt_bib"]:
            if self.bib_keys:
                bib_key = self.bib_keys[0]
            elif cfg["create_demo_bib"] and self.bib_path is not None:
                try:
                    bib_key = _ensure_demo_bib_entry(self.bib_path)
                except Exception as exc:
                    QMessageBox.warning(
                        self,
                        "BibTeX-Eintrag",
                        f"Demo-Eintrag konnte nicht in literatur.bib geschrieben werden:\n{exc}",
                    )

        text = generate_blindtext(
            cfg,
            bib_key=bib_key,
            image_rel_path=image_rel,
            seed=self._seed,
        )

        # Einstellungen speichern
        if hasattr(self.ctx, "save_config"):
            try:
                self.ctx.save_config(cfg)
            except Exception:
                pass

        # In den Editor einfügen
        if hasattr(self.ctx, "insert_text"):
            self.ctx.insert_text(text)
        elif getattr(self.ctx, "editor", None) is not None:
            self.ctx.editor.insertPlainText(text)

        self.accept()


# ---------------------------------------------------------------------------
# Plugin-Registrierung
# ---------------------------------------------------------------------------

def _register_action_safe(ctx, label: str, callback: Callable[[], None], shortcut: str = ""):
    """Bindet das Plugin robust an die vorhandene PluginContext-API."""
    for method_name in ("add_menu_action", "register_action", "add_action"):
        fn = getattr(ctx, method_name, None)
        if callable(fn):
            try:
                fn(label, callback, shortcut=shortcut)
                return
            except TypeError:
                try:
                    fn(label, callback)
                    return
                except TypeError:
                    pass


# ---------------------------------------------------------------------------
# Plugin-Registrierung
# ---------------------------------------------------------------------------

def register(ctx):
    def open_dialog():
        dlg = BlindtextDialog(ctx, parent=ctx.window)
        dlg.exec()

    ctx.add_command(
        title="Blindtext einfügen…",
        callback=open_dialog,
        shortcut="Ctrl+Alt+L",
        keywords="blindtext lorem ipsum platzhalter djot test",
        menu_label="Blindtext einfügen…",
    )

    def on_context_menu(menu, _editor):
        act = QAction("Blindtext einfügen…", menu)
        act.triggered.connect(open_dialog)
        menu.addAction(act)

    ctx.add_context_menu_hook(on_context_menu)