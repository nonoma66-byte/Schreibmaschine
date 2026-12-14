"""
Import-Formatprüfung & Fußnoten-Bereinigung mit BibTeX-Überführung (Spec 014).

Lektorats-Plugin (Kategorie: Lektorat, Plugin-API v2.1):
- Reiter 1: Spürt typische .docx/.odt/OCR-Import-Altlasten auf (Mehrfach-Leerzeichen,
  3+ Leerzeilen, Leerzeichen vor Satzzeichen, Trennstrich-Umbrüche mit Bindestrich-Schutz,
  überflüssige Pandoc-Escapes, Überschriften-Ebenensprünge, verwaiste Fußnoten).
- Reiter 2: Nummeriert Fußnoten lückenlos neu (1, 2, 3, …) und überführt Literatur-Fußnoten
  halbautomatisch in literatur.bib + [@key, S. …]-Zitate.
- Strikt Artikel-6-konform: längentreue Maskierung geschützter Djot-Bereiche, keine stillen
  Eingriffe, 1 Undo-Schritt pro Aktion, sauberes Aufräumen über on_unload.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.text_layout_utils import join_two_lines_smart

PLUGIN_META = {
    "name": "Import-Formatprüfung & Fußnoten",
    "version": "1.0",
    "category": "Lektorat",
    "description": (
        "Prüft Manuskripte nach .docx/.odt-Import auf Format-Altlasten, "
        "nummeriert Fußnoten lückenlos neu (1, 2, 3, …) und überführt "
        "Literatur-Fußnoten halbautomatisch nach literatur.bib + [@key]."
    ),
}

DEFAULT_RULES: dict[str, bool] = {
    "multi_space": True,
    "blank_lines": True,
    "space_before_punct": True,
    "hyphen_break": True,
    "import_escapes": True,
    "heading_jump": True,
    "footnote_orphan": True,
}


@dataclass
class FormatIssue:
    rule_id: str
    category: str
    start: int
    end: int
    line: int
    original: str
    replacement: str | None  # None = reiner Hinweis (⚠), keine automatische Korrektur
    detail: str = ""

    @property
    def is_warning(self) -> bool:
        return self.replacement is None


@dataclass
class FootnoteRef:
    label: str
    start: int
    end: int
    line: int


@dataclass
class FootnoteDef:
    label: str
    start: int
    end: int
    label_start: int
    label_end: int
    line: int
    body: str


@dataclass
class ParsedBibCandidate:
    entry_type: str
    key: str
    author: str
    title: str
    year: str
    address: str
    publisher: str
    prefix: str
    locator: str


# ---------------------------------------------------------------------------
# Längentreue Maskierung geschützter Djot-Bereiche (Verfassung Artikel 6)
# ---------------------------------------------------------------------------
_MASK_PATTERNS: tuple[re.Pattern[str], ...] = (
    # YAML-Frontmatter am Dokumentanfang
    re.compile(r"\A---[ \t]*\r?\n.*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.DOTALL),
    # Gefencte Code-/Raw-Blöcke (``` oder ~~~)
    re.compile(r"(?m)^([`~]{3,})[^\r\n]*\r?\n.*?\r?\n\1[ \t]*$", re.DOTALL),
    # Inline-Code
    re.compile(r"`+[^`\r\n]+`+"),
    # Lektoratsnotizen {% ... %}
    re.compile(r"\{%.*?%\}", re.DOTALL),
    # Djot-Attribute {...} (außer Einfügen/Streichen/Marker {+ / {- / {=)
    re.compile(r"\{(?![+\-=])[^}\r\n]+\}"),
    # Tabellenzeilen (Pipe-Tabellen)
    re.compile(r"(?m)^[ \t]*\|.*\|[ \t]*$"),
    # URLs (http/https)
    re.compile(r"https?://\S+"),
)


def _mask_protected(text: str) -> str:
    """Ersetzt geschützte Bereiche längentreu durch '#' (Zeilenumbrüche bleiben erhalten)."""
    chars = list(text)
    for pat in _MASK_PATTERNS:
        for m in pat.finditer(text):
            for idx in range(m.start(), m.end()):
                if chars[idx] not in ("\n", "\r"):
                    chars[idx] = "#"
    return "".join(chars)


def _line_of_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, max(0, offset)) + 1


# ---------------------------------------------------------------------------
# Reiter 1: Import-Formatprüfung
# ---------------------------------------------------------------------------
_RE_MULTI_SPACE = re.compile(r"(?<=\S)(?:[ \t]{2,}|\t)(?=\S)")
_RE_BLANK_LINES = re.compile(r"(?:\r?\n){3,}")
_RE_SPACE_BEFORE_PUNCT = re.compile(r"(?<=[^\s\n#.])[ \t]+([,.;:!?])(?!\.)")
_RE_HYPHEN_BREAK = re.compile(
    r"([A-Za-zÄÖÜäöüß]{2,})-([ \t]*\r?\n[ \t]*)([A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß]*)"
)
_RE_PANDOC_ESCAPE = re.compile(r"\\([*_])")
_RE_TRAILING_BACKSLASH = re.compile(r"(?m)(?<=[^\s\\])\\[ \t]*$")
_RE_HEADING = re.compile(r"(?m)^(#{1,6})[ \t]+(.+?)[ \t]*$")


def scan_format_issues(text: str, enabled_rules: dict[str, bool] | None = None) -> list[FormatIssue]:
    """Prüft Djot-Text außerhalb geschützter Bereiche auf Import-Altlasten & Strukturhinweise."""
    rules = dict(DEFAULT_RULES)
    if enabled_rules:
        rules.update(enabled_rules)

    masked = _mask_protected(text)
    issues: list[FormatIssue] = []

    # 1. Mehrfach-Leerzeichen & Tabs mitten in der Zeile
    if rules.get("multi_space", True):
        for m in _RE_MULTI_SPACE.finditer(masked):
            orig = text[m.start() : m.end()]
            issues.append(
                FormatIssue(
                    rule_id="multi_space",
                    category="Leerzeichen",
                    start=m.start(),
                    end=m.end(),
                    line=_line_of_offset(text, m.start()),
                    original=repr(orig),
                    replacement=" ",
                    detail="Mehrfache Leerzeichen oder Tabulator im Fließtext",
                )
            )

    # 2. 3+ aufeinanderfolgende Leerzeilen
    if rules.get("blank_lines", True):
        for m in _RE_BLANK_LINES.finditer(masked):
            # Prüfen, ob nicht mitten in einem geschützten Block (z. B. Codeblock mit Leerzeilen)
            if m.start() > 0 and masked[m.start() - 1] == "#" and m.end() < len(masked) and masked[m.end()] == "#":
                continue
            nl = "\r\n" if "\r\n" in text[m.start() : m.end()] else "\n"
            issues.append(
                FormatIssue(
                    rule_id="blank_lines",
                    category="Leerzeilen",
                    start=m.start(),
                    end=m.end(),
                    line=_line_of_offset(text, m.start()),
                    original=f"{text[m.start():m.end()].count(chr(10))} Zeilenumbrüche",
                    replacement=nl + nl,
                    detail="Überzählige Leerzeilen auf eine Leerzeile reduzieren",
                )
            )

    # 3. Leerzeichen vor Satzzeichen (, . ; : ! ?)
    if rules.get("space_before_punct", True):
        for m in _RE_SPACE_BEFORE_PUNCT.finditer(masked):
            punct = m.group(1)
            # Kein Treffer direkt nach Überschriften-Hash oder Gedankenstrich
            before = text[max(0, m.start() - 2) : m.start()]
            if before.endswith("--") or before.endswith("–") or before.endswith("—"):
                continue
            issues.append(
                FormatIssue(
                    rule_id="space_before_punct",
                    category="Satzzeichen",
                    start=m.start(),
                    end=m.end(),
                    line=_line_of_offset(text, m.start()),
                    original=text[m.start() : m.end()],
                    replacement=punct,
                    detail=f"Überflüssiges Leerzeichen vor „{punct}“ entfernen",
                )
            )

    # 4. Harte Trennstrich-Umbrüche (Schreib-\nmaschine -> Schreibmaschine; Nord-\nOst bleibt!)
    if rules.get("hyphen_break", True):
        for m in _RE_HYPHEN_BREAK.finditer(masked):
            left_w = text[m.start(1) : m.end(1)] + "-"
            right_w = text[m.start(3) : m.end(3)]
            joined = join_two_lines_smart(left_w, right_w)
            # Nur melden, wenn der Bindestrich tatsächlich als Silbentrennung entfällt
            if joined == text[m.start(1) : m.end(1)] + right_w:
                issues.append(
                    FormatIssue(
                        rule_id="hyphen_break",
                        category="Trennstrich-Umbruch",
                        start=m.start(),
                        end=m.end(),
                        line=_line_of_offset(text, m.start()),
                        original=f"{left_w}↵{right_w}",
                        replacement=joined,
                        detail=f"Getrenntes Wort zusammenführen: {joined}",
                    )
                )

    # 5. Import-Escape-Reste (\*, \_, hängender Backslash am Zeilenende)
    if rules.get("import_escapes", True):
        for m in _RE_PANDOC_ESCAPE.finditer(masked):
            ch = text[m.start(1) : m.end(1)]
            issues.append(
                FormatIssue(
                    rule_id="import_escapes",
                    category="Import-Escape",
                    start=m.start(),
                    end=m.end(),
                    line=_line_of_offset(text, m.start()),
                    original=f"\\{ch}",
                    replacement=ch,
                    detail=f"Überflüssigen Import-Backslash vor „{ch}“ entfernen",
                )
            )
        for m in _RE_TRAILING_BACKSLASH.finditer(masked):
            issues.append(
                FormatIssue(
                    rule_id="import_escapes",
                    category="Import-Escape",
                    start=m.start(),
                    end=m.end(),
                    line=_line_of_offset(text, m.start()),
                    original="\\",
                    replacement="",
                    detail="Hängenden Zeilenumbruch-Backslash (\\) entfernen",
                )
            )

    # 6. Überschriften-Hierarchie-Sprünge (reiner Warnhinweis)
    if rules.get("heading_jump", True):
        prev_level = 0
        for m in _RE_HEADING.finditer(masked):
            # Maskierte Zeilen (#) ausschließen: echte Überschriften enthalten im Original '#'
            if not text[m.start() : m.end()].startswith("#"):
                continue
            lvl = len(m.group(1))
            if prev_level > 0 and lvl > prev_level + 1:
                heading_txt = text[m.start(2) : m.end(2)].strip()
                issues.append(
                    FormatIssue(
                        rule_id="heading_jump",
                        category="⚠ Überschrift",
                        start=m.start(),
                        end=m.end(),
                        line=_line_of_offset(text, m.start()),
                        original=f"H{prev_level} → H{lvl}: {heading_txt[:40]}",
                        replacement=None,
                        detail=f"Übersprungene Überschriftenebene (von H{prev_level} direkt auf H{lvl})",
                    )
                )
            prev_level = lvl

    # 7. Verwaiste Fußnoten-Referenzen oder -Definitionen (reiner Warnhinweis)
    if rules.get("footnote_orphan", True):
        refs, defs = scan_footnotes(text)
        def_labels = {d.label for d in defs}
        ref_labels = {r.label for r in refs}
        for r in refs:
            if r.label not in def_labels:
                issues.append(
                    FormatIssue(
                        rule_id="footnote_orphan",
                        category="⚠ Fußnote",
                        start=r.start,
                        end=r.end,
                        line=r.line,
                        original=f"[^{r.label}]",
                        replacement=None,
                        detail=f"Fußnoten-Verweis [^{r.label}] hat keine passende Definition [^{r.label}]:",
                    )
                )
        for d in defs:
            if d.label not in ref_labels:
                issues.append(
                    FormatIssue(
                        rule_id="footnote_orphan",
                        category="⚠ Fußnote",
                        start=d.start,
                        end=d.label_end,
                        line=d.line,
                        original=f"[^{d.label}]:",
                        replacement=None,
                        detail=f"Fußnoten-Definition [^{d.label}]: wird im Text nicht referenziert",
                    )
                )

    issues.sort(key=lambda it: (it.start, it.end))
    return issues


def apply_safe_issues_to_text(text: str, issues: list[FormatIssue]) -> tuple[str, int]:
    """Wendet nicht-überlappende, sichere Korrekturen (replacement != None) auf Text an."""
    fixable = sorted(
        (it for it in issues if it.replacement is not None),
        key=lambda it: (it.start, it.end),
    )
    non_overlapping: list[FormatIssue] = []
    last_end = -1
    for it in fixable:
        if it.start >= last_end:
            non_overlapping.append(it)
            last_end = it.end

    out = text
    for it in reversed(non_overlapping):
        out = out[: it.start] + str(it.replacement) + out[it.end :]
    return out, len(non_overlapping)


# ---------------------------------------------------------------------------
# Reiter 2: Fußnoten-Scanner, Neunummerierung & BibTeX-Heuristik
# ---------------------------------------------------------------------------
_RE_FN_DEF_LINE = re.compile(r"^\[\^([^\s\]]+)\]:[ \t]*(.*)$")
_RE_FN_REF = re.compile(r"\[\^([^\s\]]+)\](?!:)")


def scan_footnotes(text: str) -> tuple[list[FootnoteRef], list[FootnoteDef]]:
    """Findet alle Djot-Fußnotenverweise und (auch mehrzeilige) Fußnotendefinitionen."""
    masked = _mask_protected(text)
    lines = text.splitlines(keepends=True)
    masked_lines = masked.splitlines(keepends=True)

    defs: list[FootnoteDef] = []
    def_ranges: list[tuple[int, int]] = []
    offset = 0
    i = 0
    n = len(lines)
    while i < n:
        ln = lines[i]
        mln = masked_lines[i] if i < len(masked_lines) else ln
        m = _RE_FN_DEF_LINE.match(mln.rstrip("\r\n"))
        if m:
            raw_m = _RE_FN_DEF_LINE.match(ln.rstrip("\r\n"))
            label = raw_m.group(1) if raw_m else m.group(1)
            first_body = raw_m.group(2) if raw_m else m.group(2)
            start_off = offset
            label_start = offset + 2
            label_end = label_start + len(label)
            line_no = i + 1

            body_parts = [first_body.strip()] if first_body.strip() else []
            end_off = offset + len(ln)
            j = i + 1
            while j < n:
                nxt = lines[j]
                if nxt.startswith("  ") or nxt.startswith("\t"):
                    body_parts.append(nxt.strip())
                    end_off += len(nxt)
                    j += 1
                else:
                    break
            defs.append(
                FootnoteDef(
                    label=label,
                    start=start_off,
                    end=end_off,
                    label_start=label_start,
                    label_end=label_end,
                    line=line_no,
                    body=" ".join(body_parts).strip(),
                )
            )
            def_ranges.append((start_off, end_off))
            offset = end_off
            i = j
            continue
        offset += len(ln)
        i += 1

    def _in_def_header(pos: int) -> bool:
        return any(s <= pos < s + 4 for s, _e in def_ranges)

    refs: list[FootnoteRef] = []
    for m in _RE_FN_REF.finditer(masked):
        if _in_def_header(m.start()):
            continue
        lbl = text[m.start(1) : m.end(1)]
        refs.append(
            FootnoteRef(
                label=lbl,
                start=m.start(),
                end=m.end(),
                line=_line_of_offset(text, m.start()),
            )
        )

    return refs, defs


def renumber_footnotes_text(text: str) -> tuple[str, list[tuple[str, str]]]:
    """
    Nummeriert alle Fußnoten in Lesereihenfolge lückenlos auf '1', '2', '3', ... um.
    Liefert (neuer_text, [(alt_label, neu_label), ...]).
    """
    refs, defs = scan_footnotes(text)
    if not refs and not defs:
        return text, []

    order: list[str] = []
    seen: set[str] = set()
    for r in refs:
        if r.label not in seen:
            seen.add(r.label)
            order.append(r.label)
    for d in defs:
        if d.label not in seen:
            seen.add(d.label)
            order.append(d.label)

    mapping: dict[str, str] = {old: str(idx) for idx, old in enumerate(order, start=1)}
    changes = [(old, new) for old, new in mapping.items() if old != new]
    if not changes:
        return text, []

    # Alle Label-Spans (Verweise + Definitions-Köpfe) sammeln und rückwärts ersetzen
    spans: list[tuple[int, int, str]] = []
    for r in refs:
        spans.append((r.start, r.end, f"[^{mapping[r.label]}]"))
    for d in defs:
        spans.append((d.label_start, d.label_end, mapping[d.label]))

    spans.sort(key=lambda s: s[0], reverse=True)
    out = text
    for s, e, rep in spans:
        out = out[:s] + rep + out[e:]
    return out, changes


def classify_footnote_as_literature(body: str) -> tuple[bool, str]:
    """Offline-Heuristik: unterscheidet Literatur-Fußnoten von reinen Inhalts-Anmerkungen."""
    txt = (body or "").strip()
    if not txt:
        return False, "leer"
    score = 0
    reasons: list[str] = []
    if re.search(r"\b(1[6-9]\d{2}|20\d{2})\b", txt):
        score += 2
        reasons.append("Jahr")
    if re.search(r"\b(?:S\.|Sp\.|pp?\.|f+\.)\s*\d+", txt):
        score += 2
        reasons.append("Seitenangabe")
    if re.search(r"\b(?:Vgl\.|vgl\.|Siehe|siehe|Ebd\.|ebd\.|Ders\.|Dies\.|Hrsg\.|Hg\.|Bd\.|Jg\.|Verlag)\b", txt):
        score += 2
        reasons.append("Zitier-/Bibliografie-Begriff")
    if ":" in txt and len(txt.split(":", 1)[0].split()) <= 5:
        score += 1
        reasons.append("Autor: Titel")
    if re.search(r"\bISBN\b|\bDOI\b|https?://", txt, re.IGNORECASE):
        score += 2
        reasons.append("ISBN/DOI/URL")
    return score >= 3, (", ".join(reasons) if reasons else "Inhalts-Anmerkung")


def _ascii_key_part(name: str) -> str:
    s = (name or "").strip().lower()
    for src, rep in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(src, rep)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s or "quelle"


def parse_literature_footnote(
    body: str,
    existing_keys: set[str] | None = None,
) -> ParsedBibCandidate:
    """Zerlegt eine deutsche/internationale Literatur-Fußnote heuristisch in BibTeX-Felder."""
    txt = (body or "").strip().rstrip(".")
    prefix = ""
    locator = ""
    author = ""
    title = ""
    year = ""
    address = ""
    publisher = ""
    entry_type = "book"

    # 1. Zitier-Präfix am Anfang (Vgl., Siehe, s., Nach ...)
    pm = re.match(r"^(Vgl\.|vgl\.|Siehe\s+auch|siehe\s+auch|Siehe|siehe|s\.)\s+", txt)
    if pm:
        prefix = pm.group(1).strip()
        txt = txt[pm.end() :].strip()

    # 2. Seitenangabe / Locator am Ende (z. B. ", S. 42–45" oder ", pp. 12-19")
    lm = re.search(r"[,;]\s*((?:S\.|Sp\.|pp?\.|Bd\.\s*\d+,?\s*S\.)\s*[\d\s–\-f.,]+)\s*$", txt)
    if lm:
        locator = lm.group(1).strip().rstrip(".,;")
        txt = txt[: lm.start()].strip()

    # 3. Erscheinungsjahr (bevorzugt letztes 4-stelliges Jahr 1600–2099)
    ym_all = list(re.finditer(r"\b(1[6-9]\d{2}|20\d{2})\b", txt))
    if ym_all:
        ym = ym_all[-1]
        year = ym.group(1)
        # Ort direkt vor dem Jahr? z. B. "München 2024" oder ", Berlin 2019"
        before_y = txt[: ym.start()].rstrip(" (,;")
        after_y = txt[ym.end() :].lstrip(" ),;.")
        # Versuche Ort nach dem letzten Komma vor dem Jahr zu trennen
        if "," in before_y:
            head, tail = before_y.rsplit(",", 1)
            tail_clean = tail.strip()
            if 2 <= len(tail_clean) <= 40 and len(tail_clean.split()) <= 3:
                address = tail_clean
                txt_core = head.strip()
            else:
                txt_core = before_y
        else:
            txt_core = before_y
        if after_y and not publisher and len(after_y) <= 50:
            publisher = after_y.strip(" .;,")
    else:
        txt_core = txt

    # 4. Typ-Heuristik
    if re.search(r"\bIn:\s+", txt_core, re.IGNORECASE):
        entry_type = "incollection"
    elif re.search(r"\bJg\.|\bNr\.|\bZeitschrift\b|\bJournal\b", body, re.IGNORECASE):
        entry_type = "article"

    # 5. Autor : Titel (häufigstes deutsches Muster: "Hans Müller: Geschichte der Buchkunst")
    if ":" in txt_core:
        left, right = txt_core.split(":", 1)
        left_c = left.strip(" ,")
        right_c = right.strip(" ,.")
        if left_c and right_c and len(left_c.split()) <= 8:
            author = left_c
            title = right_c
        else:
            title = txt_core
    elif "," in txt_core:
        left, right = txt_core.split(",", 1)
        author = left.strip()
        title = right.strip(" .")
    else:
        title = txt_core

    # 6. Kollisionsfreien ASCII-Key bauen (z. B. mueller2024)
    surname = ""
    if author:
        first_author = re.split(r"\s+und\s+|\s+and\s+|/|;", author, maxsplit=1)[0].strip()
        if "," in first_author:
            surname = first_author.split(",", 1)[0].strip()
        else:
            parts = first_author.split()
            surname = parts[-1] if parts else first_author
    key_base = _ascii_key_part(surname or (title.split()[0] if title.split() else "quelle"))
    base_key = f"{key_base}{year}" if year else key_base

    taken = {k.lower() for k in (existing_keys or set())}
    key = base_key
    if key.lower() in taken:
        for ch in "abcdefghijklmnopqrstuvwxyz":
            cand = f"{base_key}{ch}"
            if cand.lower() not in taken:
                key = cand
                break
        else:
            idx = 2
            while f"{base_key}_{idx}".lower() in taken:
                idx += 1
            key = f"{base_key}_{idx}"

    return ParsedBibCandidate(
        entry_type=entry_type,
        key=key,
        author=author,
        title=title,
        year=year,
        address=address,
        publisher=publisher,
        prefix=prefix,
        locator=locator,
    )


def format_djot_citation(key: str, prefix: str = "", locator: str = "") -> str:
    parts: list[str] = []
    p = (prefix or "").strip()
    l = (locator or "").strip()
    core = f"@{key.strip()}"
    if p:
        core = f"{p} {core}"
    if l:
        core = f"{core}, {l}"
    parts.append(core)
    return "[" + "".join(parts) + "]"


def replace_footnote_with_citation(
    text: str,
    label: str,
    citation_str: str,
    *,
    remove_definition: bool = True,
) -> str:
    """Ersetzt [^label] durch citation_str und entfernt auf Wunsch die Definition [^label]: ... sauber."""
    refs, defs = scan_footnotes(text)
    edits: list[tuple[int, int, str]] = []
    for r in refs:
        if r.label == label:
            edits.append((r.start, r.end, citation_str))
    if remove_definition:
        for d in defs:
            if d.label == label:
                end = d.end
                # Eine einzelne direkt folgende Leerzeile mit abräumen, damit kein Doppelloch bleibt
                if end < len(text) and text[end : end + 2] == "\r\n":
                    end += 2
                elif end < len(text) and text[end : end + 1] == "\n":
                    end += 1
                edits.append((d.start, end, ""))

    edits.sort(key=lambda e: e[0], reverse=True)
    out = text
    for s, e, rep in edits:
        out = out[:s] + rep + out[e:]
    return out


# ---------------------------------------------------------------------------
# Editor-Helfer: 1 einziger Undo-Schritt für ganze Text-Ersetzung
# ---------------------------------------------------------------------------
def _apply_full_text_single_undo(editor: Any, new_text: str) -> None:
    """Ersetzt den gesamten Editor-Text atomar in einem einzigen Undo-Schritt."""
    cur = editor.textCursor()
    old_pos = cur.position()
    cur.beginEditBlock()
    try:
        cur.select(QTextCursor.SelectionType.Document)
        cur.insertText(new_text)
    finally:
        cur.endEditBlock()
    max_pos = max(0, editor.document().characterCount() - 1)
    cur.setPosition(min(old_pos, max_pos))
    editor.setTextCursor(cur)


# ---------------------------------------------------------------------------
# Nicht-modaler 2-Reiter-Dialog
# ---------------------------------------------------------------------------
class FormatCheckDialog(QDialog):
    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self._issues: list[FormatIssue] = []
        self._fn_refs: list[FootnoteRef] = []
        self._fn_defs: list[FootnoteDef] = []
        self._selected_fn_label: str = ""

        self.setWindowTitle("Import-Formatprüfung & Fußnoten-Bereinigung")
        self.resize(780, 620)
        self.setMinimumSize(640, 480)

        self._build_ui()
        self.apply_theme(getattr(ctx, "theme", None))
        self.run_format_scan()
        self.refresh_footnotes()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_format_tab(), "1. Import-Formatprüfung")
        self.tabs.addTab(self._build_footnotes_tab(), "2. Fußnoten & BibTeX")
        root.addWidget(self.tabs, stretch=1)

        bottom = QHBoxLayout()
        self.status_lbl = QLabel("Bereit.")
        bottom.addWidget(self.status_lbl, stretch=1)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    # --- Tab 1: Import-Formatprüfung ---
    def _build_format_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setSpacing(8)

        grp = QGroupBox("Prüfregeln (YAML, Code, Tabellen, Attribute & Notizen sind geschützt)")
        g_lay = QVBoxLayout(grp)
        row1 = QHBoxLayout()
        row2 = QHBoxLayout()
        self._rule_checks: dict[str, QCheckBox] = {}
        rule_defs = [
            ("multi_space", "Mehrfach-Leerzeichen / Tabs", row1),
            ("blank_lines", "3+ Leerzeilen", row1),
            ("space_before_punct", "Leerzeichen vor Satzzeichen", row1),
            ("hyphen_break", "Trennstrich-Umbrüche", row2),
            ("import_escapes", "Import-Escapes (\\*, \\_)", row2),
            ("heading_jump", "⚠ Überschriften-Sprünge", row2),
            ("footnote_orphan", "⚠ Verwaiste Fußnoten", row2),
        ]
        for rid, lbl, target_row in rule_defs:
            cb = QCheckBox(lbl)
            cb.setChecked(True)
            cb.toggled.connect(self.run_format_scan)
            self._rule_checks[rid] = cb
            target_row.addWidget(cb)
        row1.addStretch()
        row2.addStretch()
        g_lay.addLayout(row1)
        g_lay.addLayout(row2)
        v.addWidget(grp)

        self.issue_table = QTableWidget(0, 4)
        self.issue_table.setHorizontalHeaderLabels(["Zeile", "Kategorie", "Fundstelle", "Vorschlag / Hinweis"])
        self.issue_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.issue_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.issue_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.issue_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.issue_table.verticalHeader().setVisible(False)
        self.issue_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.issue_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.issue_table.itemSelectionChanged.connect(self._on_issue_selected)
        v.addWidget(self.issue_table, stretch=1)

        btn_row = QHBoxLayout()
        btn_scan = QPushButton("Neu prüfen")
        btn_scan.clicked.connect(self.run_format_scan)
        self.btn_apply_one = QPushButton("Ausgewählten korrigieren")
        self.btn_apply_one.setEnabled(False)
        self.btn_apply_one.clicked.connect(self._apply_selected_issue)
        self.btn_apply_all = QPushButton("Alle sicheren Korrekturen anwenden")
        self.btn_apply_all.clicked.connect(self._apply_all_safe_issues)
        btn_row.addWidget(btn_scan)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_apply_one)
        btn_row.addWidget(self.btn_apply_all)
        v.addLayout(btn_row)
        return w

    def _enabled_rules(self) -> dict[str, bool]:
        return {rid: cb.isChecked() for rid, cb in self._rule_checks.items()}

    def run_format_scan(self) -> None:
        text = self.ctx.get_text() or ""
        self._issues = scan_format_issues(text, self._enabled_rules())
        self.issue_table.setRowCount(len(self._issues))
        for r, it in enumerate(self._issues):
            self.issue_table.setItem(r, 0, QTableWidgetItem(str(it.line)))
            self.issue_table.setItem(r, 1, QTableWidgetItem(it.category))
            self.issue_table.setItem(r, 2, QTableWidgetItem(it.original))
            prop = (
                f"→ {repr(it.replacement) if it.replacement == ' ' else (it.replacement or '(entfernen)')}"
                if it.replacement is not None
                else it.detail
            )
            self.issue_table.setItem(r, 3, QTableWidgetItem(prop))

        safe_count = sum(1 for it in self._issues if not it.is_warning)
        warn_count = len(self._issues) - safe_count
        self.btn_apply_all.setEnabled(safe_count > 0)
        self.btn_apply_one.setEnabled(False)
        self.status_lbl.setText(f"Formatprüfung: {safe_count} sichere Korrektur(en), {warn_count} Hinweis(e).")
        if self._issues:
            self.ctx.set_highlights([(it.start, it.end) for it in self._issues], color="#F6DFB8")
        else:
            self.ctx.clear_highlights()

    def _on_issue_selected(self) -> None:
        row = self.issue_table.currentRow()
        if row < 0 or row >= len(self._issues):
            self.btn_apply_one.setEnabled(False)
            return
        it = self._issues[row]
        self.btn_apply_one.setEnabled(not it.is_warning)
        ed = getattr(self.ctx, "editor", None)
        if ed is not None and hasattr(ed, "textCursor"):
            cur = ed.textCursor()
            cur.setPosition(it.start)
            cur.setPosition(it.end, QTextCursor.MoveMode.KeepAnchor)
            ed.setTextCursor(cur)
            if hasattr(ed, "_align_cursor_to_platen"):
                ed._align_cursor_to_platen()

    def _apply_selected_issue(self) -> None:
        row = self.issue_table.currentRow()
        if row < 0 or row >= len(self._issues):
            return
        it = self._issues[row]
        if it.is_warning:
            return
        ed = getattr(self.ctx, "editor", None)
        if ed is None:
            return
        cur = ed.textCursor()
        cur.beginEditBlock()
        cur.setPosition(it.start)
        cur.setPosition(it.end, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(str(it.replacement))
        cur.endEditBlock()
        ed.setTextCursor(cur)
        self.run_format_scan()
        self.refresh_footnotes()

    def _apply_all_safe_issues(self) -> None:
        text = self.ctx.get_text() or ""
        new_text, count = apply_safe_issues_to_text(text, self._issues)
        if count <= 0 or new_text == text:
            return
        ed = getattr(self.ctx, "editor", None)
        if ed is None:
            return
        _apply_full_text_single_undo(ed, new_text)
        self.run_format_scan()
        self.refresh_footnotes()
        self.status_lbl.setText(f"✓ {count} Format-Korrektur(en) angewendet (1 Undo-Schritt).")

    # --- Tab 2: Fußnoten & BibTeX ---
    def _build_footnotes_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setSpacing(8)

        top_row = QHBoxLayout()
        btn_rescan_fn = QPushButton("Fußnoten neu einlesen")
        btn_rescan_fn.clicked.connect(self.refresh_footnotes)
        self.btn_renumber = QPushButton("Lückenlos neu nummerieren (1, 2, 3…)")
        self.btn_renumber.clicked.connect(self._renumber_footnotes)
        top_row.addWidget(btn_rescan_fn)
        top_row.addStretch()
        top_row.addWidget(self.btn_renumber)
        v.addLayout(top_row)

        self.fn_table = QTableWidget(0, 4)
        self.fn_table.setHorizontalHeaderLabels(["Label", "Zeile", "Typ", "Fußnotentext"])
        self.fn_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.fn_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.fn_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.fn_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.fn_table.verticalHeader().setVisible(False)
        self.fn_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.fn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.fn_table.itemSelectionChanged.connect(self._on_footnote_selected)
        v.addWidget(self.fn_table, stretch=1)

        # BibTeX-Überführungsmaske
        grp_bib = QGroupBox("Ausgewählte Fußnote nach literatur.bib überführen (halbautomatisch)")
        form = QFormLayout(grp_bib)
        form.setSpacing(6)

        row_tk = QHBoxLayout()
        self.bib_type_combo = QComboBox()
        for t in ("book", "article", "incollection", "misc"):
            self.bib_type_combo.addItem(t, userData=t)
        self.bib_key_edit = QLineEdit()
        self.bib_key_edit.setPlaceholderText("z. B. mueller2024")
        row_tk.addWidget(QLabel("Typ:"))
        row_tk.addWidget(self.bib_type_combo)
        row_tk.addSpacing(8)
        row_tk.addWidget(QLabel("Key:"))
        row_tk.addWidget(self.bib_key_edit, stretch=1)
        form.addRow("BibTeX:", row_tk)

        self.bib_author_edit = QLineEdit()
        self.bib_title_edit = QLineEdit()
        form.addRow("Autor / Hrsg.:", self.bib_author_edit)
        form.addRow("Titel:", self.bib_title_edit)

        row_yp = QHBoxLayout()
        self.bib_year_edit = QLineEdit()
        self.bib_year_edit.setMaximumWidth(90)
        self.bib_addr_edit = QLineEdit()
        self.bib_addr_edit.setPlaceholderText("Ort")
        self.bib_pub_edit = QLineEdit()
        self.bib_pub_edit.setPlaceholderText("Verlag")
        row_yp.addWidget(QLabel("Jahr:"))
        row_yp.addWidget(self.bib_year_edit)
        row_yp.addWidget(QLabel("Ort:"))
        row_yp.addWidget(self.bib_addr_edit, stretch=1)
        row_yp.addWidget(QLabel("Verlag:"))
        row_yp.addWidget(self.bib_pub_edit, stretch=1)
        form.addRow("Erscheinung:", row_yp)

        row_cit = QHBoxLayout()
        self.bib_prefix_edit = QLineEdit()
        self.bib_prefix_edit.setMaximumWidth(120)
        self.bib_prefix_edit.setPlaceholderText("z. B. Vgl.")
        self.bib_locator_edit = QLineEdit()
        self.bib_locator_edit.setPlaceholderText("z. B. S. 42–45")
        self.chk_replace_fn = QCheckBox("Fußnote im Text durch Zitat ersetzen")
        self.chk_replace_fn.setChecked(True)
        row_cit.addWidget(QLabel("Präfix:"))
        row_cit.addWidget(self.bib_prefix_edit)
        row_cit.addWidget(QLabel("Seiten:"))
        row_cit.addWidget(self.bib_locator_edit, stretch=1)
        row_cit.addWidget(self.chk_replace_fn)
        form.addRow("Zitat:", row_cit)

        act_row = QHBoxLayout()
        self.bib_preview_lbl = QLabel("")
        self.btn_convert_bib = QPushButton("In literatur.bib übernehmen & ersetzen")
        self.btn_convert_bib.setEnabled(False)
        self.btn_convert_bib.clicked.connect(self._convert_selected_to_bib)
        act_row.addWidget(self.bib_preview_lbl, stretch=1)
        act_row.addWidget(self.btn_convert_bib)
        form.addRow("", act_row)
        v.addWidget(grp_bib)

        for ed_w in (self.bib_key_edit, self.bib_prefix_edit, self.bib_locator_edit):
            ed_w.textChanged.connect(self._update_citation_preview)
        return w

    def _existing_bib_keys(self) -> set[str]:
        bp = getattr(self.ctx, "bib_path", None)
        if bp is None or not Path(bp).is_file():
            return set()
        try:
            from ui.bib_dialog import parse_bib_entries

            return {str(e.get("key") or "").strip() for e in parse_bib_entries(Path(bp)) if e.get("key")}
        except Exception:
            return set()

    def refresh_footnotes(self) -> None:
        text = self.ctx.get_text() or ""
        self._fn_refs, self._fn_defs = scan_footnotes(text)
        self.fn_table.setRowCount(len(self._fn_defs))
        lit_count = 0
        for r, d in enumerate(self._fn_defs):
            is_lit, reason = classify_footnote_as_literature(d.body)
            if is_lit:
                lit_count += 1
            badge = "📚 Literatur" if is_lit else "📝 Inhalt"
            self.fn_table.setItem(r, 0, QTableWidgetItem(f"[^{d.label}]"))
            self.fn_table.setItem(r, 1, QTableWidgetItem(str(d.line)))
            type_item = QTableWidgetItem(badge)
            type_item.setToolTip(reason)
            self.fn_table.setItem(r, 2, type_item)
            self.fn_table.setItem(r, 3, QTableWidgetItem(d.body[:140]))

        self.btn_renumber.setEnabled(bool(self._fn_refs or self._fn_defs))
        self.btn_convert_bib.setEnabled(False)
        self._selected_fn_label = ""
        if self.tabs.currentIndex() == 1:
            self.status_lbl.setText(
                f"Fußnoten: {len(self._fn_defs)} Definition(en), davon {lit_count} Literatur-Kandidat(en)."
            )

    def _on_footnote_selected(self) -> None:
        row = self.fn_table.currentRow()
        if row < 0 or row >= len(self._fn_defs):
            self.btn_convert_bib.setEnabled(False)
            self._selected_fn_label = ""
            return
        d = self._fn_defs[row]
        self._selected_fn_label = d.label
        cand = parse_literature_footnote(d.body, existing_keys=self._existing_bib_keys())
        idx = self.bib_type_combo.findData(cand.entry_type)
        if idx >= 0:
            self.bib_type_combo.setCurrentIndex(idx)
        self.bib_key_edit.setText(cand.key)
        self.bib_author_edit.setText(cand.author)
        self.bib_title_edit.setText(cand.title)
        self.bib_year_edit.setText(cand.year)
        self.bib_addr_edit.setText(cand.address)
        self.bib_pub_edit.setText(cand.publisher)
        self.bib_prefix_edit.setText(cand.prefix)
        self.bib_locator_edit.setText(cand.locator)
        self.btn_convert_bib.setEnabled(True)
        self._update_citation_preview()

    def _update_citation_preview(self) -> None:
        key = self.bib_key_edit.text().strip()
        if not key:
            self.bib_preview_lbl.setText("")
            return
        cit = format_djot_citation(key, self.bib_prefix_edit.text(), self.bib_locator_edit.text())
        self.bib_preview_lbl.setText(f"Zitat-Vorschau: {cit}")

    def _renumber_footnotes(self) -> None:
        text = self.ctx.get_text() or ""
        new_text, changes = renumber_footnotes_text(text)
        if not changes:
            QMessageBox.information(self, "Fußnoten", "Alle Fußnoten sind bereits lückenlos (1, 2, 3…) nummeriert.")
            return
        ed = getattr(self.ctx, "editor", None)
        if ed is None:
            return
        _apply_full_text_single_undo(ed, new_text)
        self.refresh_footnotes()
        self.run_format_scan()
        self.status_lbl.setText(f"✓ {len(changes)} Fußnote(n) neu nummeriert (1 Undo-Schritt).")

    def _convert_selected_to_bib(self) -> None:
        if not self._selected_fn_label:
            return
        key = self.bib_key_edit.text().strip()
        if not key:
            QMessageBox.warning(self, "BibTeX-Überführung", "Bitte einen gültigen Citation-Key angeben.")
            return

        fields = {
            "author": self.bib_author_edit.text().strip(),
            "title": self.bib_title_edit.text().strip(),
            "year": self.bib_year_edit.text().strip(),
            "address": self.bib_addr_edit.text().strip(),
            "publisher": self.bib_pub_edit.text().strip(),
        }
        fields = {k: v for k, v in fields.items() if v}
        if not fields:
            QMessageBox.warning(self, "BibTeX-Überführung", "Bitte mindestens Autor oder Titel ausfüllen.")
            return

        etype = str(self.bib_type_combo.currentData() or "book")
        ok, msg = self.ctx.add_bib_entry(etype, key, fields)
        if not ok:
            if "existiert bereits" in msg.lower():
                ans = QMessageBox.question(
                    self,
                    "Citation-Key existiert bereits",
                    f"{msg}\n\nBestehenden Eintrag „@{key}“ trotzdem für das Zitat verwenden?",
                )
                if ans != QMessageBox.StandardButton.Yes:
                    return
            else:
                QMessageBox.warning(self, "literatur.bib nicht verfügbar", msg)
                return

        if self.chk_replace_fn.isChecked():
            cit = format_djot_citation(key, self.bib_prefix_edit.text(), self.bib_locator_edit.text())
            text = self.ctx.get_text() or ""
            new_text = replace_footnote_with_citation(
                text,
                self._selected_fn_label,
                cit,
                remove_definition=True,
            )
            ed = getattr(self.ctx, "editor", None)
            if ed is not None and new_text != text:
                _apply_full_text_single_undo(ed, new_text)

        self.refresh_footnotes()
        self.run_format_scan()
        self.status_lbl.setText(f"✓ Eintrag @{key} in literatur.bib übernommen.")

    def apply_theme(self, theme: Any) -> None:
        if theme is None:
            return
        btn_bg = getattr(theme, "button_bg", theme.paper_bg)
        inp_bg = getattr(theme, "input_bg", theme.paper_bg)
        inp_fg = getattr(theme, "input_fg", theme.text_fg)
        self.setStyleSheet(
            f"""
            QDialog, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: {theme.toolbar_fg};
            }}
            QLineEdit, QComboBox, QTableWidget {{
                background-color: {inp_bg};
                color: {inp_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
                selection-background-color: {theme.button_checked};
                selection-color: {theme.toolbar_fg};
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )

    def closeEvent(self, event) -> None:
        self.ctx.clear_highlights()
        super().closeEvent(event)


def register(ctx) -> None:
    state: dict[str, Any] = {"dialog": None}

    def _open_dialog() -> FormatCheckDialog:
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg.run_format_scan()
                dlg.refresh_footnotes()
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                return dlg
            except RuntimeError:
                state["dialog"] = None
        parent_w = ctx.window if isinstance(ctx.window, QWidget) else None
        dlg = FormatCheckDialog(ctx, parent=parent_w)
        state["dialog"] = dlg
        dlg.show()
        return dlg

    def _on_theme_changed(theme: Any) -> None:
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg.apply_theme(theme)
            except RuntimeError:
                state["dialog"] = None

    def _on_unload() -> None:
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg.close()
                dlg.deleteLater()
            except RuntimeError:
                pass
            state["dialog"] = None
        ctx.clear_highlights()

    ctx.add_command(
        title="Import-Formatprüfung & Fußnoten-Bereinigung…",
        callback=_open_dialog,
        keywords="import format pruefung fussnoten bibtex nummerieren lektorat bereinigen",
        category="Lektorat",
    )
    ctx.add_panel_button(
        "notes",
        "Formatprüfung & Fußnoten…",
        _open_dialog,
        tooltip="Import-Altlasten prüfen, Fußnoten neu nummerieren & nach BibTeX überführen",
    )
    ctx.on("on_theme_changed", _on_theme_changed)
    ctx.on_unload(_on_unload)
