from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Heading:
    level: int
    text: str
    line: int
    offset: int


@dataclass
class EditorialNote:
    text: str
    line: int
    start: int
    end: int


@dataclass
class EditorialItem:
    kind: str   # "notiz", "marker", "einfuegen", "streichen"
    text: str
    line: int
    start: int
    end: int


@dataclass
class FootnoteRef:
    label: str
    line: int
    start: int
    end: int
    is_definition: bool = False


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
_NOTE_RE = re.compile(r"\{%\s*(.*?)\s*%\}", re.DOTALL)
_EDITORIAL_RE = re.compile(
    r"\{%(?P<notiz>.*?)%\}|"
    r"\{=(?P<marker>.*?)=\}|"
    r"\{\+(?P<einfuegen>.*?)\+\}|"
    r"\{-(?P<streichen>.*?)-\}",
    re.DOTALL,
)
_FOOTNOTE_RE = re.compile(r"\[\^([^\]]+)\](:)?")


def _line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def extract_headings(text: str) -> list[Heading]:
    """Liest alle Djot-Überschriften (# bis ######) inkl. Zeile und Position aus."""
    results: list[Heading] = []
    for match in _HEADING_RE.finditer(text):
        results.append(
            Heading(
                level=len(match.group(1)),
                text=match.group(2).strip(),
                line=_line_number_at(text, match.start()),
                offset=match.start(),
            )
        )
    return results


def extract_notes(text: str) -> list[EditorialNote]:
    """Liest alle Lektorats-Kommentare ({% ... %}) aus."""
    results: list[EditorialNote] = []
    for match in _NOTE_RE.finditer(text):
        results.append(
            EditorialNote(
                text=match.group(1).strip(),
                line=_line_number_at(text, match.start()),
                start=match.start(),
                end=match.end(),
            )
        )
    return results


def extract_editorial_items(text: str) -> list[EditorialItem]:
    """Liest alle Lektorats-Markierungen ({% %}, {= =}, {+ +}, {- -}) chronologisch aus."""
    results: list[EditorialItem] = []
    for match in _EDITORIAL_RE.finditer(text):
        kind = match.lastgroup
        if not kind:
            continue
        results.append(
            EditorialItem(
                kind=kind,
                text=match.group(kind).strip(),
                line=_line_number_at(text, match.start()),
                start=match.start(),
                end=match.end(),
            )
        )
    return results


def extract_footnotes(text: str) -> list[FootnoteRef]:
    """Liest alle Fußnoten-Verweise ([^1]) und Definitionen ([^1]:) aus."""
    results: list[FootnoteRef] = []
    for match in _FOOTNOTE_RE.finditer(text):
        results.append(
            FootnoteRef(
                label=match.group(1),
                line=_line_number_at(text, match.start()),
                start=match.start(),
                end=match.end(),
                is_definition=bool(match.group(2)),
            )
        )
    return results