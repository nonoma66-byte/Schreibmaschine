from __future__ import annotations

import re
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from core.typography import PROFILES, TypographyProfile

PLUGIN_META = {
    "name": "Mikrotypografie (Leerzeichen, Striche, Auslassungen & Zitate)",
    "version": "1.3",
    "description": (
        "Setzt feste/schmale geschützte Leerzeichen, Bis-/Gedankenstriche, "
        "Auslassungs-Ellipsen, prüft Anführungszeichen sowie Kursiv-Zitate "
        "(inkl. aufrechter Autoren-Einschübe […]/[b])."
    ),
}

NBSP = "\u00A0"    # Festes Leerzeichen
NNBSP = "\u202F"   # Schmales geschütztes Leerzeichen
EN_DASH = "–"      # Halbgeviertstrich (U+2013)
EM_DASH = "—"      # Geviertstrich (U+2014)
ELLIPSIS = "…"     # Auslassungspunkte (U+2026)

DEFAULT_CONFIG = {
    "rule_ranges": True,
    "rule_dashes": True,
    "dash_style": "de",         # "de" -> " – " | "en" -> "—"
    "rule_pages": True,
    "rule_abbrevs": True,
    "rule_dates": True,
    "rule_streets": True,
    "rule_units": True,
    "rule_ellipsis": True,
    "ellipsis_style": "plain",  # "plain" -> "…" / "[…]" | "brackets" -> "[…]"
    "rule_quotes": True,
    "quote_profile": "auto",    # "auto" = Projekt-Voreinstellung | deutsch | guillemets_de | schweiz | englisch
    "rule_italic_quotes": True,
    "rule_italic_brackets": True,
}

# Bereiche, die nicht angetastet werden (durch Platzhalter gleicher Länge maskiert)
_MASK_PATTERNS = [
    re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL),  # YAML-Frontmatter
    re.compile(r"```.*?```", re.DOTALL),                   # Codeblöcke
    re.compile(r"\{%.*?%\}", re.DOTALL),                   # Lektorats-Kommentare
    re.compile(r"`[^`\n]+`"),                              # Inline-Code
    re.compile(r"\{[^{}\n]*\}"),                           # Djot-Attribute
    re.compile(r"\]\([^\)\n]+\)"),                         # Djot-/Markdown-Linkziele inkl. "Titel"
    re.compile(r"https?://\S+"),                           # URLs
    re.compile(r"^-{3,}\s*$", re.MULTILINE),               # Szenentrenner ---
]

_MONTHS = (
    "Januar|Jänner|Februar|März|April|Mai|Juni|Juli|August|"
    "September|Oktober|November|Dezember|"
    "Jan\\.|Feb\\.|Mär\\.|Apr\\.|Jun\\.|Jul\\.|Aug\\.|Sep\\.|Sept\\.|Okt\\.|Nov\\.|Dez\\."
)

_STREET_SUFFIXES = (
    "straße|strasse|str\\.|platz|gasse|weg|allee|ring|damm|ufer|"
    "chaussee|promenade|steig|wall|graben|tor|markt|brücke|bruecke|hof|berg|pfad"
)

# Bewusst ASCII-Leerzeichen " " statt \s, damit bereits gesetzte \u00A0 / \u202F nicht erneut gemeldet werden
_RE_RANGE = re.compile(r"(?<![\d-])(\d{1,4}) ?- ?(\d{1,4})(?![\d-])")
_RE_SENTENCE_DASH = re.compile(r"(?<=\S) - (?=\S)")
_RE_PAGE_REF = re.compile(
    r"\b(S\.|Nr\.|Bd\.|Bde\.|Abb\.|Tab\.|Anm\.|Abs\.|Kap\.|Art\.|Jg\.|Sp\.|Vgl\.|Tf\.) (\d+[a-z]?)(?: (ff?\.))?"
)
_RE_PAGE_SUFFIX_ONLY = re.compile(r"\b(\d+) (ff?\.)")
_RE_PARAGRAPH = re.compile(r"(§§?) (\d+)")
_RE_CENTURY = re.compile(r"\b(\d{1,2}\.) (Jh\.|Jhd\.)")
_RE_ABBREV_2 = re.compile(
    r"\b(z\.|u\.|d\.|v\.|n\.|s\.|o\.|m\.|e\.|i\.|k\.|a\.) "
    r"(B\.|a\.|h\.|Chr\.|o\.|u\.|ä\.|Ä\.|E\.|V\.|T\.|Z\.|d\.|w\.|s\.|g\.)"
)
_RE_ABBREV_3 = re.compile(r"\b(i\.|a\.|u\.) (d\.|a\.|s\.) (R\.|O\.|w\.)")
_RE_DATE = re.compile(rf"\b([1-3]?\d\.) ({_MONTHS})\b")
_RE_STREET = re.compile(
    rf"\b([A-ZÄÖÜ][A-Za-zÄÖÜäöüß\-]*(?:{_STREET_SUFFIXES})) (\d+[a-zA-Z]?(?:[–\-]\d+[a-zA-Z]?)?)\b",
    re.IGNORECASE,
)
_RE_UNITS = re.compile(
    r"\b(\d+(?:[.,]\d+)?) (%|‰|€|\$|£|°C|°F|°|km|cm|mm|m|kg|g|mg|l|ml|ha|Uhr|Mio\.|Mrd\.|Tsd\.)(?=$|[\s.,;:!?\)\]„“”»«])"
)
_RE_ELLIPSIS_BRACKETED = re.compile(r"\[\s*(?:\.{3}|…)\s*\]")
_RE_ELLIPSIS_PLAIN = re.compile(r"(?<!\.)\.{3}(?!\.)")
_RE_ELLIPSIS_LOOSE = re.compile(r"(?<!\[)(?:(?<!\.)\.{3}(?!\.)|…)(?!\])")

_RE_PARA_BREAK = re.compile(r"\r?\n[ \t]*\r?\n")
_RE_DOUBLE_QUOTE = re.compile(r'["„“”»«]')
_RE_SINGLE_QUOTE_PAIR = re.compile(
    r"(?:(?<=^)|(?<=[\s(\[_*–—„“”»«]))"
    r"([\'‚‘›‹])"
    r"(?=\S)([^'\n‚‘’›‹]+?)(?<=\S)"
    r"([\'‘’‹›])"
    r"(?=$|[\s.,;:!?)\]_*–—„“”»«])"
)

# Kursiv-Zitate: erkennt falsch innen gesetzte _ (z. B. „_Text_“, "_Text_", „_Text“_, _„Text_“)
# sowie reguläre kursive Spannen (_„Text […] Text“_ oder _Wortteil[b]_) für aufrechte Einschübe.
_OPEN_DQ = r'["„“»«]'
_CLOSE_DQ = r'["“”«»]'
_RE_ITALIC_QUOTE_CANDIDATE = re.compile(
    rf"(?<!\\)(?<!\{{)"
    rf"(?:"
    rf"(?P<both_in>(?P<o1>{_OPEN_DQ})[ \t]*_(?P<b1>[^_\n]+?)_[ \t]*(?P<c1>{_CLOSE_DQ}))"
    rf"|(?P<start_in>(?<!_)(?P<o2>{_OPEN_DQ})[ \t]*_(?P<b2>[^_\n]+?)(?P<c2>{_CLOSE_DQ})_)"
    rf"|(?P<end_in>_(?P<o3>{_OPEN_DQ})(?P<b3>[^_\n]+?)_[ \t]*(?P<c3>{_CLOSE_DQ})(?!_))"
    rf"|(?P<both_out>_(?P<o4>{_OPEN_DQ})(?P<b4>[^_\n]+?)(?P<c4>{_CLOSE_DQ})_)"
    rf")"
)
# Normale kursive Spanne (ohne Anführungszeichen direkt an _), die einen Einschub [...] enthält
_RE_ITALIC_PLAIN_SPAN = re.compile(r"(?<!\\)(?<!\{)(?<!\w)_([^_\n]+?\[[^\]\n]+\][^_\n]*?)_(?!\w)")

# Redaktionelle Einschübe in eckigen Klammern (schließt [^fußnote], [@zitat], [link](url), [span]{attr} aus!)
_RE_EDITORIAL_BRACKET = re.compile(r"(?<!\\)\[(?!\^|@)([^\]\n]+?)\](?![(\[{])")


@dataclass
class TypoSuggestion:
    category: str
    start: int
    end: int
    original: str
    replacement: str
    line: int
    fixable: bool = True
    note: str = ""


def _mask_protected(text: str) -> str:
    """Ersetzt geschützte Bereiche durch '#' gleicher Länge (Offsets bleiben exakt)."""
    chars = list(text)
    for pat in _MASK_PATTERNS:
        for m in pat.finditer(text):
            for i in range(m.start(), m.end()):
                if chars[i] != "\n":
                    chars[i] = "#"
    return "".join(chars)


def _line_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _visualize(s: str) -> str:
    """Macht unsichtbare Leerzeichen in der Vorschau-Liste lesbar."""
    return s.replace(NBSP, "⍽").replace(NNBSP, "·")


def _iter_paragraph_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    pos = 0
    for m in _RE_PARA_BREAK.finditer(text):
        if m.start() > pos:
            spans.append((pos, m.start()))
        pos = m.end()
    if pos < len(text):
        spans.append((pos, len(text)))
    return spans


def _resolve_typography_profile(ctx, profile_key: str) -> TypographyProfile:
    """Ermittelt das Ziel-Profil für Anführungszeichen (explizit oder aus Projekt-Voreinstellung)."""
    if profile_key != "auto" and profile_key in PROFILES and PROFILES[profile_key].enabled:
        return PROFILES[profile_key]

    # 1. Direkt vom Editor (falls live gesetzt)
    editor = getattr(ctx, "editor", None)
    for attr in ("typography", "typo_engine", "typography_engine"):
        eng = getattr(editor, attr, None)
        prof = getattr(eng, "profile", None)
        if isinstance(prof, TypographyProfile) and prof.enabled:
            return prof

    # 2. Aus dem Projekt-Einstellungs-Panel
    win = getattr(ctx, "window", None)
    ps = getattr(win, "project_settings", None)
    if ps is not None and hasattr(ps, "current_values"):
        key = str(ps.current_values().get("typography", "")).strip()
        if key in PROFILES and PROFILES[key].enabled:
            return PROFILES[key]

    return PROFILES["deutsch"]


def _check_quotes(
    text: str,
    masked: str,
    profile: TypographyProfile,
    add_fn,
    add_warning_fn,
) -> None:
    """Prüft doppelte und paarige einfache Anführungszeichen absatzweise gegen das Ziel-Profil."""
    for p_start, p_end in _iter_paragraph_spans(masked):
        para = masked[p_start:p_end]

        # 1. Doppelte Anführungszeichen (paarweise je Absatz)
        dq_positions: list[int] = []
        for m in _RE_DOUBLE_QUOTE.finditer(para):
            abs_pos = p_start + m.start()
            ch = text[abs_pos]
            # Zoll-/Sekundenzeichen (z. B. 27") außerhalb offener Zitate nicht anfassen
            if ch == '"' and abs_pos > p_start and text[abs_pos - 1].isdigit() and (len(dq_positions) % 2 == 0):
                continue
            dq_positions.append(abs_pos)

        if len(dq_positions) % 2 == 0:
            for idx, abs_pos in enumerate(dq_positions):
                expected = profile.double_open if (idx % 2 == 0) else profile.double_close
                add_fn("Anführungszeichen", abs_pos, abs_pos + 1, expected)
        else:
            # Ungerade Anzahl im Absatz -> nicht blind umdrehen, sondern als Hinweis markieren
            warn_pos = dq_positions[-1]
            add_warning_fn(
                "Anführungszeichen",
                warn_pos,
                warn_pos + 1,
                "unpaarig im Absatz (fehlendes Gegenstück prüfen)",
            )

        # 2. Einfache Anführungszeichen (nur saubere Paare; schont Apostrophe wie geht's / Hans')
        for m in _RE_SINGLE_QUOTE_PAIR.finditer(para):
            open_pos = p_start + m.start(1)
            close_pos = p_start + m.start(3)
            add_fn("Einf. Anführungsz.", open_pos, open_pos + 1, profile.single_open)
            add_fn("Einf. Anführungsz.", close_pos, close_pos + 1, profile.single_close)


def _format_italic_with_upright_brackets(inner: str, normalize_ellipsis: bool = True) -> str | None:
    """
    Unterbricht eine kursive Djot-Spanne sauber an redaktionellen Einschüben (`[…]`, `[b]`,
    `Wortteil[b]`), sodass die eckigen Klammern im Satz (Pandoc/Typst) aufrecht bleiben:
    `„Text […] Text“` -> `{_„Text _}\\[…\\]{_ Text“_}`.
    Liefert `None`, wenn kein redaktioneller Einschub enthalten ist.
    """
    matches = list(_RE_EDITORIAL_BRACKET.finditer(inner))
    if not matches:
        return None

    parts: list[str] = []
    pos = 0
    for m in matches:
        before = inner[pos : m.start()]
        if before:
            parts.append(f"{{_{before}_}}")
        content = m.group(1)
        if normalize_ellipsis and content.strip() == "...":
            content = ELLIPSIS
        parts.append(f"\\[{content}\\]")
        pos = m.end()
    after = inner[pos:]
    if after:
        parts.append(f"{{_{after}_}}")
    return "".join(parts)


def _check_italic_quotes_and_brackets(
    text: str,
    masked: str,
    cfg: dict,
    profile: TypographyProfile,
    add_fn,
) -> None:
    """
    Prüft zwei Autoren-Klassiker im Djot-Satz:
    1) `rule_italic_quotes`: Zieht `_` nach außen vor/hinter die Anführungszeichen
       (z. B. `„_Text_“` / `"_Text_"` / `„_Text“_` -> `_„Text“_`).
    2) `rule_italic_brackets`: Setzt Einschübe wie `[…]` oder `Wortteil[b]` innerhalb
       kursiver Zitate/Spannen über `{_…_}\\[…\\]{_…_}` sauber aufrecht.
    """
    fix_iq = bool(cfg.get("rule_italic_quotes", True))
    fix_ib = bool(cfg.get("rule_italic_brackets", True))
    if not (fix_iq or fix_ib):
        return
    norm_quotes = bool(cfg.get("rule_quotes", True))
    norm_ell = bool(cfg.get("rule_ellipsis", True))

    handled_spans: list[tuple[int, int]] = []

    for m in _RE_ITALIC_QUOTE_CANDIDATE.finditer(masked):
        s, e = m.start(), m.end()
        if "#" in masked[s:e]:
            continue
        if m.group("both_in") is not None:
            o_q, body, c_q = text[m.start("o1") : m.end("o1")], text[m.start("b1") : m.end("b1")], text[m.start("c1") : m.end("c1")]
            needs_quote_move = True
        elif m.group("start_in") is not None:
            o_q, body, c_q = text[m.start("o2") : m.end("o2")], text[m.start("b2") : m.end("b2")], text[m.start("c2") : m.end("c2")]
            needs_quote_move = True
        elif m.group("end_in") is not None:
            o_q, body, c_q = text[m.start("o3") : m.end("o3")], text[m.start("b3") : m.end("b3")], text[m.start("c3") : m.end("c3")]
            needs_quote_move = True
        else:
            o_q, body, c_q = text[m.start("o4") : m.end("o4")], text[m.start("b4") : m.end("b4")], text[m.start("c4") : m.end("c4")]
            needs_quote_move = False

        # Versehentliche Leerzeichen direkt an den inneren Anführungszeichen (`_" Text "_`) sanft glätten
        body_clean = body.strip(" \t")
        if not body_clean:
            continue

        target_open = profile.double_open if norm_quotes else o_q
        target_close = profile.double_close if norm_quotes else c_q
        inner_full = f"{target_open}{body_clean}{target_close}"

        bracket_split = (
            _format_italic_with_upright_brackets(inner_full, normalize_ellipsis=norm_ell)
            if fix_ib
            else None
        )

        if needs_quote_move and fix_iq:
            if bracket_split is not None:
                add_fn("Kursiv-Zitat & Einschub", s, e, bracket_split)
            else:
                add_fn("Kursiv-Zitat", s, e, f"_{inner_full}_")
            handled_spans.append((s, e))
        elif (not needs_quote_move) and bracket_split is not None:
            add_fn("Einschub in Kursiv", s, e, bracket_split)
            handled_spans.append((s, e))

    # Auch normale kursive Spannen ohne Anführungszeichen (`_Wortteil[b] Text_`) auf Einschübe prüfen
    if fix_ib:
        for m in _RE_ITALIC_PLAIN_SPAN.finditer(masked):
            s, e = m.start(), m.end()
            if "#" in masked[s:e]:
                continue
            if any(s < he and e > hs for hs, he in handled_spans):
                continue
            inner = text[m.start(1) : m.end(1)]
            bracket_split = _format_italic_with_upright_brackets(inner, normalize_ellipsis=norm_ell)
            if bracket_split is not None:
                add_fn("Einschub in Kursiv", s, e, bracket_split)


def analyze_microtypography(
    text: str,
    cfg: dict,
    quote_profile: TypographyProfile | None = None,
) -> list[TypoSuggestion]:
    masked = _mask_protected(text)
    raw_hits: list[TypoSuggestion] = []

    def _add(cat: str, start: int, end: int, repl: str):
        orig = text[start:end]
        if orig != repl:
            raw_hits.append(
                TypoSuggestion(
                    category=cat,
                    start=start,
                    end=end,
                    original=orig,
                    replacement=repl,
                    line=_line_at(text, start),
                    fixable=True,
                )
            )

    def _add_warning(cat: str, start: int, end: int, note: str):
        orig = text[start:end]
        raw_hits.append(
            TypoSuggestion(
                category=cat,
                start=start,
                end=end,
                original=orig,
                replacement=orig,
                line=_line_at(text, start),
                fixable=False,
                note=note,
            )
        )

    # 1. Zeit- & Zahlenspannen (1800-1950 -> 1800–1950)
    if cfg.get("rule_ranges", True):
        for m in _RE_RANGE.finditer(masked):
            _add("Bis-Strich", m.start(), m.end(), f"{m.group(1)}{EN_DASH}{m.group(2)}")

    # 2. Gedankenstrich im Satz (" - " -> " – " oder "—")
    if cfg.get("rule_dashes", True):
        dash_repl = f" {EN_DASH} " if cfg.get("dash_style", "de") == "de" else EM_DASH
        for m in _RE_SENTENCE_DASH.finditer(masked):
            _add("Gedankenstrich", m.start(), m.end(), dash_repl)

    # 3. Seiten- & Verweisangaben (S. 188 f., § 12, 18. Jh.)
    if cfg.get("rule_pages", True):
        for m in _RE_PAGE_REF.finditer(masked):
            base = f"{m.group(1)}{NNBSP}{m.group(2)}"
            if m.group(3):
                base += f"{NNBSP}{m.group(3)}"
            _add("Verweis (schmal)", m.start(), m.end(), base)
        for m in _RE_PAGE_SUFFIX_ONLY.finditer(masked):
            _add("f./ff. (schmal)", m.start(), m.end(), f"{m.group(1)}{NNBSP}{m.group(2)}")
        for m in _RE_PARAGRAPH.finditer(masked):
            _add("Paragraph (schmal)", m.start(), m.end(), f"{m.group(1)}{NNBSP}{m.group(2)}")
        for m in _RE_CENTURY.finditer(masked):
            _add("Jahrhundert (schmal)", m.start(), m.end(), f"{m.group(1)}{NNBSP}{m.group(2)}")

    # 4. Abkürzungen (z. B., u. a., i. d. R.)
    if cfg.get("rule_abbrevs", True):
        for m in _RE_ABBREV_3.finditer(masked):
            _add(
                "Abkürzung (schmal)",
                m.start(),
                m.end(),
                f"{m.group(1)}{NNBSP}{m.group(2)}{NNBSP}{m.group(3)}",
            )
        for m in _RE_ABBREV_2.finditer(masked):
            _add("Abkürzung (schmal)", m.start(), m.end(), f"{m.group(1)}{NNBSP}{m.group(2)}")

    # 5. Datumsangaben (12. Mai -> 12.\u00A0Mai)
    if cfg.get("rule_dates", True):
        for m in _RE_DATE.finditer(masked):
            _add("Datum (fest)", m.start(), m.end(), f"{m.group(1)}{NBSP}{m.group(2)}")

    # 6. Straßen, Plätze & Gassen + Hausnummer
    if cfg.get("rule_streets", True):
        for m in _RE_STREET.finditer(masked):
            _add("Adresse (fest)", m.start(), m.end(), f"{m.group(1)}{NBSP}{m.group(2)}")

    # 7. Zahlen + Einheiten / Währung (20 %, 15 km, 100 €)
    if cfg.get("rule_units", True):
        for m in _RE_UNITS.finditer(masked):
            _add("Einheit (schmal)", m.start(), m.end(), f"{m.group(1)}{NNBSP}{m.group(2)}")

    # 8. Auslassungen (... -> … oder […])
    if cfg.get("rule_ellipsis", True):
        style = cfg.get("ellipsis_style", "plain")
        for m in _RE_ELLIPSIS_BRACKETED.finditer(masked):
            _add("Auslassung […]", m.start(), m.end(), f"[{ELLIPSIS}]")
        if style == "brackets":
            for m in _RE_ELLIPSIS_LOOSE.finditer(masked):
                _add("Auslassung […]", m.start(), m.end(), f"[{ELLIPSIS}]")
        else:
            for m in _RE_ELLIPSIS_PLAIN.finditer(masked):
                _add("Ellipse (…)", m.start(), m.end(), ELLIPSIS)

    # 9. Anführungszeichen nach Voreinstellung & Kursiv-Zitate / Einschübe
    prof = quote_profile or PROFILES["deutsch"]
    if cfg.get("rule_italic_quotes", True) or cfg.get("rule_italic_brackets", True):
        _check_italic_quotes_and_brackets(text, masked, cfg, prof, _add)
    if cfg.get("rule_quotes", True):
        _check_quotes(text, masked, prof, _add, _add_warning)

    # Überlappungen bereinigen (längere Treffer zuerst bevorzugen)
    raw_hits.sort(key=lambda h: (h.start, -(h.end - h.start)))
    deduped: list[TypoSuggestion] = []
    last_end = -1
    for hit in raw_hits:
        if hit.start >= last_end:
            deduped.append(hit)
            last_end = hit.end
    return deduped


def find_existing_special_spaces(text: str) -> list[tuple[int, int]]:
    return [(m.start(), 1) for m in re.finditer(rf"[{NBSP}{NNBSP}]", text)]


def find_existing_dashes(text: str) -> list[tuple[int, int]]:
    return [(m.start(), 1) for m in re.finditer(rf"[{EN_DASH}{EM_DASH}]", text)]


def find_existing_quotes(text: str) -> list[tuple[int, int]]:
    return [(m.start(), 1) for m in re.finditer(r'["„“”»«‚‘›‹]', text)]


def _get_raw_editor_text(ctx) -> str:
    """Liest den Editor-Text inkl. \\u00A0 (Qt's toPlainText() wandelt NBSP sonst in ' ' um)."""
    editor = ctx.editor
    if hasattr(editor, "document"):
        return editor.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")
    return ctx.get_text()


class MicroTypographyDialog(QDialog):
    """Schwebendes Werkzeugfenster für Mikrotypografie & Sonderzeichen-Anzeige."""

    def __init__(self, ctx):
        super().__init__(ctx.window)
        self.ctx = ctx
        self.cfg = ctx.load_config(DEFAULT_CONFIG)
        self._hits: list[TypoSuggestion] = []

        self.setWindowTitle("Mikrotypografie — Leerzeichen, Striche, Auslassungen & Zitate")
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.resize(540, 650)

        self._build_ui()
        self._load_cfg_to_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Regel-Auswahl
        grid = QGridLayout()
        grid.setSpacing(4)

        self.chk_ranges = QCheckBox("Bis-Strich (1800–1950)")
        self.chk_dashes = QCheckBox("Gedankenstrich im Satz")
        self.chk_pages = QCheckBox("Seiten/Verweise (S.·188·f.)")
        self.chk_abbrevs = QCheckBox("Abkürzungen (z.·B., u.·a.)")
        self.chk_dates = QCheckBox("Datum (12.⍽Mai)")
        self.chk_streets = QCheckBox("Straßen/Plätze + Nr.")
        self.chk_units = QCheckBox("Zahlen + Einheiten (20·%)")
        self.chk_ellipsis = QCheckBox("Auslassungen (… / […])")
        self.chk_quotes = QCheckBox("Anführungszeichen prüfen")
        self.chk_italic_quotes = QCheckBox("Kursiv um Zitat („_Text_“ → _„Text“_)")
        self.chk_italic_brackets = QCheckBox("Einschübe […]/[b] in Kursiv aufrecht")

        self.combo_dash = QComboBox()
        self.combo_dash.addItem("DE: Halbgeviert ( – )", userData="de")
        self.combo_dash.addItem("EN: Geviert (—)", userData="en")

        self.combo_ellipsis = QComboBox()
        self.combo_ellipsis.addItem("Echte Ellipse (… / […])", userData="plain")
        self.combo_ellipsis.addItem("Zitate: immer […]", userData="brackets")

        self.combo_quotes = QComboBox()
        self.combo_quotes.addItem("Wie Projekt-Voreinstellung", userData="auto")
        for key, prof in PROFILES.items():
            if prof.enabled:
                self.combo_quotes.addItem(prof.name, userData=key)

        grid.addWidget(self.chk_ranges, 0, 0)
        grid.addWidget(self.chk_pages, 0, 1)
        grid.addWidget(self.chk_dashes, 1, 0)
        grid.addWidget(self.combo_dash, 1, 1)
        grid.addWidget(self.chk_abbrevs, 2, 0)
        grid.addWidget(self.chk_dates, 2, 1)
        grid.addWidget(self.chk_streets, 3, 0)
        grid.addWidget(self.chk_units, 3, 1)
        grid.addWidget(self.chk_ellipsis, 4, 0)
        grid.addWidget(self.combo_ellipsis, 4, 1)
        grid.addWidget(self.chk_quotes, 5, 0)
        grid.addWidget(self.combo_quotes, 5, 1)
        grid.addWidget(self.chk_italic_quotes, 6, 0)
        grid.addWidget(self.chk_italic_brackets, 6, 1)
        layout.addLayout(grid)

        for w in (
            self.chk_ranges,
            self.chk_dashes,
            self.chk_pages,
            self.chk_abbrevs,
            self.chk_dates,
            self.chk_streets,
            self.chk_units,
            self.chk_ellipsis,
            self.chk_quotes,
            self.chk_italic_quotes,
            self.chk_italic_brackets,
        ):
            w.toggled.connect(self._on_rules_changed)
        self.combo_dash.currentIndexChanged.connect(self._on_rules_changed)
        self.combo_ellipsis.currentIndexChanged.connect(self._on_rules_changed)
        self.combo_quotes.currentIndexChanged.connect(self._on_rules_changed)

        # Hervorhebungs-Modus im Editor
        hl_row = QHBoxLayout()
        hl_row.addWidget(QLabel("Im Text hervorheben:"))
        self.combo_hl = QComboBox()
        self.combo_hl.addItem("Offene Vorschläge (gelb)", userData="hits")
        self.combo_hl.addItem("Gesetzte feste/schmale Leerzeichen (mint)", userData="spaces")
        self.combo_hl.addItem("Gesetzte Bis-/Gedankenstriche (blau)", userData="dashes")
        self.combo_hl.addItem("Alle Anführungszeichen (lila)", userData="quotes")
        self.combo_hl.addItem("Aus", userData="none")
        self.combo_hl.currentIndexChanged.connect(self._update_highlights)
        hl_row.addWidget(self.combo_hl, stretch=1)

        btn_refresh = QPushButton("Neu prüfen")
        btn_refresh.clicked.connect(self.run_analysis)
        hl_row.addWidget(btn_refresh)
        layout.addLayout(hl_row)

        # Legende
        lbl_legend = QLabel("Vorschau-Symbole:  ⍽ = festes Leerzeichen (\\u00A0)   · = schmal geschützt (\\u202F)")
        lbl_legend.setStyleSheet("font-size: 11px;")
        layout.addWidget(lbl_legend)

        # Trefferliste
        self.list_widget = QListWidget()
        self.list_widget.itemClicked.connect(self._jump_to_item)
        self.list_widget.itemDoubleClicked.connect(self._apply_single)
        layout.addWidget(self.list_widget, stretch=1)

        # Aktionsleiste
        act_row = QHBoxLayout()
        self.btn_apply_one = QPushButton("Markierten anwenden")
        self.btn_apply_one.clicked.connect(self._apply_single)

        self.btn_apply_all = QPushButton("Alle anwenden (Strg+Z sicher)")
        self.btn_apply_all.clicked.connect(self._apply_all)

        act_row.addWidget(self.btn_apply_one)
        act_row.addWidget(self.btn_apply_all)
        layout.addLayout(act_row)

        self.lbl_status = QLabel("Bereit.")
        layout.addWidget(self.lbl_status)

    def _load_cfg_to_ui(self):
        self._loading = True
        try:
            self.chk_ranges.setChecked(bool(self.cfg.get("rule_ranges", True)))
            self.chk_dashes.setChecked(bool(self.cfg.get("rule_dashes", True)))
            self.chk_pages.setChecked(bool(self.cfg.get("rule_pages", True)))
            self.chk_abbrevs.setChecked(bool(self.cfg.get("rule_abbrevs", True)))
            self.chk_dates.setChecked(bool(self.cfg.get("rule_dates", True)))
            self.chk_streets.setChecked(bool(self.cfg.get("rule_streets", True)))
            self.chk_units.setChecked(bool(self.cfg.get("rule_units", True)))
            self.chk_ellipsis.setChecked(bool(self.cfg.get("rule_ellipsis", True)))
            self.chk_quotes.setChecked(bool(self.cfg.get("rule_quotes", True)))
            self.chk_italic_quotes.setChecked(bool(self.cfg.get("rule_italic_quotes", True)))
            self.chk_italic_brackets.setChecked(bool(self.cfg.get("rule_italic_brackets", True)))

            dash_idx = self.combo_dash.findData(self.cfg.get("dash_style", "de"))
            self.combo_dash.setCurrentIndex(max(0, dash_idx))

            ell_idx = self.combo_ellipsis.findData(self.cfg.get("ellipsis_style", "plain"))
            self.combo_ellipsis.setCurrentIndex(max(0, ell_idx))

            q_idx = self.combo_quotes.findData(self.cfg.get("quote_profile", "auto"))
            self.combo_quotes.setCurrentIndex(max(0, q_idx))
        finally:
            self._loading = False

    def _on_rules_changed(self):
        if getattr(self, "_loading", False):
            return
        self.cfg = {
            "rule_ranges": self.chk_ranges.isChecked(),
            "rule_dashes": self.chk_dashes.isChecked(),
            "dash_style": self.combo_dash.currentData() or "de",
            "rule_pages": self.chk_pages.isChecked(),
            "rule_abbrevs": self.chk_abbrevs.isChecked(),
            "rule_dates": self.chk_dates.isChecked(),
            "rule_streets": self.chk_streets.isChecked(),
            "rule_units": self.chk_units.isChecked(),
            "rule_ellipsis": self.chk_ellipsis.isChecked(),
            "ellipsis_style": self.combo_ellipsis.currentData() or "plain",
            "rule_quotes": self.chk_quotes.isChecked(),
            "quote_profile": self.combo_quotes.currentData() or "auto",
            "rule_italic_quotes": self.chk_italic_quotes.isChecked(),
            "rule_italic_brackets": self.chk_italic_brackets.isChecked(),
        }
        self.ctx.save_config(self.cfg)
        self.run_analysis()

    def run_analysis(self):
        text = _get_raw_editor_text(self.ctx)
        active_profile = _resolve_typography_profile(self.ctx, str(self.cfg.get("quote_profile", "auto")))
        self._hits = analyze_microtypography(text, self.cfg, quote_profile=active_profile)
        self.list_widget.clear()

        fixable_count = sum(1 for h in self._hits if h.fixable)
        warning_count = len(self._hits) - fixable_count

        if not self._hits:
            empty = QListWidgetItem("Alles typografisch sauber — keine offenen Vorschläge.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(empty)
        else:
            for idx, hit in enumerate(self._hits):
                if hit.fixable:
                    label = (
                        f"Z. {hit.line} [{hit.category}]:  "
                        f"„{hit.original}“  →  „{_visualize(hit.replacement)}“"
                    )
                else:
                    label = f"⚠ Z. {hit.line} [{hit.category}]:  „{hit.original}“ — {hit.note}"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, idx)
                self.list_widget.addItem(item)

        self.btn_apply_one.setEnabled(fixable_count > 0)
        self.btn_apply_all.setEnabled(fixable_count > 0)

        n_spaces = len(find_existing_special_spaces(text))
        n_dashes = len(find_existing_dashes(text))
        warn_txt = f" · {warning_count} Hinweise" if warning_count else ""
        quote_hint = f" · Zitate: {active_profile.double_open}…{active_profile.double_close}" if self.cfg.get("rule_quotes", True) else ""
        summary = (
            f"{fixable_count} Vorschläge{warn_txt}{quote_hint} · "
            f"aktiv: {n_spaces} Leerzeichen, {n_dashes} Striche"
        )
        self.lbl_status.setText(summary)
        self.ctx.show_status(f"Mikrotypografie: {fixable_count} Vorschläge{warn_txt} gefunden.")
        self._update_highlights()

    def _update_highlights(self):
        mode = self.combo_hl.currentData()
        text = _get_raw_editor_text(self.ctx)

        if mode == "hits":
            ranges = [(h.start, h.end - h.start) for h in self._hits]
            self.ctx.set_highlights(ranges, color="#F3E5AB")
        elif mode == "spaces":
            ranges = find_existing_special_spaces(text)
            self.ctx.set_highlights(ranges, color="#CBEAD6")
        elif mode == "dashes":
            ranges = find_existing_dashes(text)
            self.ctx.set_highlights(ranges, color="#CCE0F4")
        elif mode == "quotes":
            ranges = find_existing_quotes(text)
            self.ctx.set_highlights(ranges, color="#E2D4F0")
        else:
            self.ctx.clear_highlights()

    def _jump_to_item(self, item: QListWidgetItem):
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self._hits):
            return
        hit = self._hits[idx]
        editor = self.ctx.editor
        doc_len = len(editor.toPlainText())
        cur = editor.textCursor()
        cur.setPosition(min(hit.start, doc_len))
        cur.setPosition(min(hit.end, doc_len), QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cur)
        editor.setFocus()

    def _apply_single(self, _item=None):
        item = self.list_widget.currentItem()
        if item is None:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self._hits):
            return

        hit = self._hits[idx]
        if not hit.fixable:
            self._jump_to_item(item)
            self.ctx.show_status("Hinweis kann nicht automatisch ersetzt werden — bitte manuell prüfen.")
            return

        editor = self.ctx.editor
        cur = editor.textCursor()
        cur.beginEditBlock()
        cur.setPosition(hit.start)
        cur.setPosition(hit.end, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(hit.replacement)
        cur.endEditBlock()

        self.ctx.show_status(f"Ersetzt: „{hit.original}“ → „{_visualize(hit.replacement)}“")
        self.run_analysis()

    def _apply_all(self):
        fixable_hits = [h for h in self._hits if h.fixable]
        if not fixable_hits:
            return
        editor = self.ctx.editor
        count = len(fixable_hits)
        cur = editor.textCursor()
        cur.beginEditBlock()
        # Rückwärts ersetzen, damit alle vorderen Offsets exakt gültig bleiben
        for hit in reversed(fixable_hits):
            cur.setPosition(hit.start)
            cur.setPosition(hit.end, QTextCursor.MoveMode.KeepAnchor)
            cur.insertText(hit.replacement)
        cur.endEditBlock()

        self.ctx.show_status(f"Mikrotypografie: {count} Stellen angepasst (mit Strg+Z rückgängig machbar).")
        idx_spaces = self.combo_hl.findData("spaces")
        if idx_spaces >= 0:
            self.combo_hl.setCurrentIndex(idx_spaces)
        self.run_analysis()

    def closeEvent(self, event):
        self.ctx.clear_highlights()
        super().closeEvent(event)


def _attach_panel_button(ctx, on_open):
    """Hängt einen dezenten Öffnen-Button unten ins Lektorat-Panel (ohne Duplikate beim Neuladen)."""
    notes_panel = getattr(ctx.window, "notes_panel", None)
    if notes_panel is None or notes_panel.layout() is None:
        return

    btn_name = "pluginBtnMikrotypografie"
    existing = notes_panel.findChild(QPushButton, btn_name)
    if existing is not None:
        try:
            existing.clicked.disconnect()
        except RuntimeError:
            pass
        existing.clicked.connect(on_open)
        return

    btn = QPushButton("Mikrotypografie (Leerzeichen & Striche)…", notes_panel)
    btn.setObjectName(btn_name)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setToolTip(
        "Öffnet das schwebende Fenster für feste/schmale Leerzeichen, "
        "Bis-/Gedankenstriche, Auslassungen und Anführungszeichen (Strg+Alt+M)"
    )
    btn.clicked.connect(on_open)
    notes_panel.layout().addWidget(btn)


def register(ctx):
    state: dict[str, object] = {"dlg": None, "peek_spaces": False}

    def open_dialog():
        dlg = state["dlg"]
        if dlg is None:
            dlg = MicroTypographyDialog(ctx)
            state["dlg"] = dlg
        state["peek_spaces"] = False
        dlg.run_analysis()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def toggle_special_spaces():
        state["peek_spaces"] = not bool(state["peek_spaces"])
        if state["peek_spaces"]:
            ranges = find_existing_special_spaces(_get_raw_editor_text(ctx))
            ctx.set_highlights(ranges, color="#CBEAD6")
            ctx.show_status(f"{len(ranges)} feste/schmale Leerzeichen im Text hervorgehoben.")
        else:
            ctx.clear_highlights()
            ctx.show_status("Sonderzeichen-Markierung ausgeblendet.")

    def on_doc_opened(_doc):
        state["peek_spaces"] = False
        ctx.clear_highlights()
        dlg = state["dlg"]
        if dlg is not None and dlg.isVisible():
            dlg.run_analysis()

    def on_unload():
        ctx.clear_highlights()
        dlg = state["dlg"]
        if dlg is not None:
            dlg.close()
            state["dlg"] = None

    ctx.add_command(
        title="Mikrotypografie: Leerzeichen, Striche & Zitate prüfen…",
        callback=open_dialog,
        shortcut="Ctrl+Alt+M",
        keywords="mikrotypografie leerzeichen nbsp schmal gedankenstrich bisstrich auslassung ellipse anfuehrungszeichen zitat",
    )
    ctx.add_command(
        title="Mikrotypografie: Geschützte Leerzeichen ein-/ausblenden",
        callback=toggle_special_spaces,
        keywords="mikrotypografie leerzeichen sichtbar anzeigen nbsp",
    )
    ctx.on("on_document_opened", on_doc_opened)
    ctx.on_unload(on_unload)
    _attach_panel_button(ctx, open_dialog)