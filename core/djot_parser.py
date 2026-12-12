from __future__ import annotations

import re
from dataclasses import dataclass

from core.djot_engine import is_native_available, parse_spans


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

_EXCLUDED_BLOCK_KINDS: frozenset[str] = frozenset(
    {"frontmatter", "code_block", "raw_block", "verbatim", "raw_inline"}
)


def _line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _protected_ranges(text: str) -> list[tuple[int, int]]:
    """Liefert Code-, Raw- und Frontmatter-Bereiche über `djot_core` (leer bei Fallback)."""
    if not text or not is_native_available():
        return []
    return [
        (s.start, s.end)
        for s in parse_spans(text, utf16=False)
        if s.kind in _EXCLUDED_BLOCK_KINDS
    ]


def _in_ranges(pos: int, ranges: list[tuple[int, int]]) -> bool:
    for lo, hi in ranges:
        if lo <= pos < hi:
            return True
    return False


def extract_headings(text: str) -> list[Heading]:
    """Liest alle Djot-Überschriften (# bis ######) inkl. Zeile und Position aus.

    Nutzt `djot_core`, wenn verfügbar (ignoriert dabei `#`-Kommentare in Codeblöcken
    und YAML-Frontmatter), und fällt sonst auf Regex zurück.
    """
    if not text:
        return []

    if is_native_available():
        results: list[Heading] = []
        for sp in parse_spans(text, utf16=False):
            if not sp.kind.startswith("heading_"):
                continue
            try:
                level = int(sp.kind.split("_", 1)[1])
            except ValueError:
                continue
            raw_content = text[sp.content_start : sp.content_end].strip()
            # Eventuelle Zeilenumbrüche mehrzeiliger Überschriften glätten
            clean_title = " ".join(part.strip() for part in raw_content.splitlines() if part.strip())
            results.append(
                Heading(
                    level=level,
                    text=clean_title,
                    line=_line_number_at(text, sp.start),
                    offset=sp.start,
                )
            )
        return results

    results = []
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
    """Liest alle Lektorats-Kommentare ({% ... %}) aus (ohne Treffer in Code-/Raw-Blöcken)."""
    if not text:
        return []
    skip = _protected_ranges(text)
    results: list[EditorialNote] = []
    for match in _NOTE_RE.finditer(text):
        if skip and _in_ranges(match.start(), skip):
            continue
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
    if not text:
        return []
    skip = _protected_ranges(text)
    results: list[EditorialItem] = []
    for match in _EDITORIAL_RE.finditer(text):
        if skip and _in_ranges(match.start(), skip):
            continue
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
    if not text:
        return []

    if is_native_available():
        results: list[FootnoteRef] = []
        for sp in parse_spans(text, utf16=False):
            if sp.kind == "footnote_ref":
                label = str((sp.attrs or {}).get("label", ""))
                results.append(
                    FootnoteRef(
                        label=label,
                        line=_line_number_at(text, sp.start),
                        start=sp.start,
                        end=sp.end,
                        is_definition=False,
                    )
                )
            elif sp.kind == "footnote_def":
                label = str((sp.attrs or {}).get("label", ""))
                marker_end = sp.content_start if sp.content_start > sp.start else sp.end
                results.append(
                    FootnoteRef(
                        label=label,
                        line=_line_number_at(text, sp.start),
                        start=sp.start,
                        end=marker_end,
                        is_definition=True,
                    )
                )
        return results

    results = []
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
