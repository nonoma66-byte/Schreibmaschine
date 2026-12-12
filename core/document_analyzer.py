"""
Zentrale Editor-Analyse-Schicht (`DocumentAnalyzer`) für SchreibmaschinePY.

Koppelt sich als `QObject` an einen `QTextEdit` (z. B. `TypewriterEditor`),
entprellt Textänderungen (120 ms) und stellt exakte `jotdown`-Spans (mit
Qt-kompatiblen UTF-16-Offsets) für Lineal-Buttons, Smart-Toggles,
Syntax-Highlighter, Kapseln sowie Plugin-Hover-/Klick-Handler bereit.
"""

from __future__ import annotations

from bisect import bisect_right
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from core.djot_engine import is_native_available, parse_spans, span_has_class

# Block-Typen, deren Span-Ende bei einem abschließenden '\n' exakt am Anfang
# der Folgezeile liegt (Cursor auf der Folgezeile gehört nicht mehr zum Block).
_BLOCK_KINDS: frozenset[str] = frozenset(
    {
        "document",
        "section",
        "frontmatter",
        "paragraph",
        "heading_1",
        "heading_2",
        "heading_3",
        "heading_4",
        "heading_5",
        "heading_6",
        "blockquote",
        "div",
        "code_block",
        "raw_block",
        "table",
        "table_row",
        "footnote_def",
        "list",
        "list_item",
        "task_list_item",
        "definition_list",
        "definition_term",
        "definition_details",
        "thematic_break",
    }
)


def _utf16_end_char_is_newline(text: str, utf16_end: int, *, char_ends_with_nl_cache: dict[int, bool] | None = None) -> bool:
    """Prüft für ein UTF-16-Endoffset, ob das unmittelbar vorangehende Zeichen '\\n' ist.

    Da '\\n' ein 1-Unit-BMP-Zeichen ist, lässt sich das effizient über eine
    vorberechnete Menge der UTF-16-Positionen direkt nach '\\n' prüfen.
    """
    if char_ends_with_nl_cache is not None:
        return char_ends_with_nl_cache.get(utf16_end, False)
    if utf16_end <= 0:
        return False
    # Fallback ohne Cache (nur für sehr kurze Texte):
    u16 = 0
    for ch in text:
        u16 += 2 if ord(ch) > 0xFFFF else 1
        if u16 == utf16_end:
            return ch == "\n"
        if u16 > utf16_end:
            return False
    return False


def _build_newline_end_positions(text: str) -> set[int]:
    """Sammelt alle UTF-16-Offsets unmittelbar nach einem '\\n'-Zeichen in O(N)."""
    positions: set[int] = set()
    if "\n" not in text:
        return positions
    # Schnellpfad: keine Nicht-BMP-Zeichen (99,9 % aller Buchtexte)
    if text.isascii() or max(ord(ch) for ch in text) <= 0xFFFF:
        idx = text.find("\n")
        while idx != -1:
            positions.add(idx + 1)
            idx = text.find("\n", idx + 1)
        return positions
    # Allgemeiner Pfad mit Nicht-BMP-Zeichen (Emojis etc.)
    u16 = 0
    for ch in text:
        u16 += 2 if ord(ch) > 0xFFFF else 1
        if ch == "\n":
            positions.add(u16)
    return positions


class DocumentAnalyzer(QObject):
    """Entprellter Djot-Span-Analyzer für `QTextEdit` / `TypewriterEditor`."""

    spans_updated = Signal(list)
    context_changed = Signal(list)

    def __init__(
        self,
        editor=None,
        *,
        debounce_ms: int = 120,
        parent: QObject | None = None,
    ):
        super().__init__(parent if parent is not None else editor)
        self._editor = None
        self._debounce_ms: int = max(0, int(debounce_ms))
        self._spans: list[Any] = []
        self._starts: list[int] = []
        self._newline_ends: set[int] = set()
        self._dirty: bool = False
        self._last_text: str = ""

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self._debounce_ms)
        self._timer.timeout.connect(self.reparse_now)

        if editor is not None:
            self.attach(editor)

    # ------------------------------------------------------------------
    # Anbindung an Editor
    # ------------------------------------------------------------------
    def attach(self, editor) -> None:
        """Verbindet den Analyzer mit einem `QTextEdit` (oder trennt den vorigen)."""
        if self._editor is editor:
            return
        self.detach()
        self._editor = editor
        if editor is None:
            return
        if hasattr(editor, "document") and editor.document() is not None and hasattr(editor.document(), "contentsChange"):
            editor.document().contentsChange.connect(self._on_contents_change)
        elif hasattr(editor, "textChanged"):
            editor.textChanged.connect(self._on_text_changed)
        if hasattr(editor, "cursorPositionChanged"):
            editor.cursorPositionChanged.connect(self._on_cursor_moved)
        self.reparse_now()

    def detach(self) -> None:
        """Trennt alle Signalverbindungen vom aktuellen Editor."""
        if self._timer.isActive():
            self._timer.stop()
        if self._editor is not None:
            try:
                doc = self._editor.document() if hasattr(self._editor, "document") else None
                if doc is not None:
                    doc.contentsChange.disconnect(self._on_contents_change)
            except Exception:
                pass
            try:
                self._editor.textChanged.disconnect(self._on_text_changed)
            except Exception:
                pass
            try:
                self._editor.cursorPositionChanged.disconnect(self._on_cursor_moved)
            except Exception:
                pass
        self._editor = None
        self._dirty = False

    # ------------------------------------------------------------------
    # Status-Properties
    # ------------------------------------------------------------------
    @property
    def editor(self):
        return self._editor

    @property
    def is_native(self) -> bool:
        return is_native_available()

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    @property
    def spans(self) -> list[Any]:
        return list(self._spans)

    # ------------------------------------------------------------------
    # Parsing & Events
    # ------------------------------------------------------------------
    def _on_contents_change(self, _pos: int, chars_removed: int, chars_added: int) -> None:
        # Reine Format- oder Highlighter-Änderungen (removed == added == 0) ignorieren!
        if chars_removed == 0 and chars_added == 0:
            return
        self._dirty = True
        self._timer.start(self._debounce_ms)

    def _on_text_changed(self) -> None:
        self._dirty = True
        self._timer.start(self._debounce_ms)

    def _on_cursor_moved(self) -> None:
        # Während eines ausstehenden Debounce-Reparse keine veralteten Spans senden
        if self._dirty:
            return
        self._emit_current_context()

    def reparse_now(self) -> list[Any]:
        """Parst den aktuellen Editor-Text sofort synchron und sendet Signale."""
        if self._timer.isActive():
            self._timer.stop()
        text = self._editor.toPlainText() if self._editor is not None else ""
        return self.analyze_text(text)

    def analyze_text(self, text: str) -> list[Any]:
        """Parst einen beliebigen Text (UTF-16-Offsets für Qt) und aktualisiert den Cache."""
        self._last_text = text or ""
        self._spans = parse_spans(self._last_text, utf16=True)
        self._starts = [s.start for s in self._spans]
        self._newline_ends = _build_newline_end_positions(self._last_text)
        self._dirty = False

        snapshot = list(self._spans)
        self.spans_updated.emit(snapshot)
        self._emit_current_context()
        return snapshot

    def _current_cursor_pos(self) -> int:
        if self._editor is None or not hasattr(self._editor, "textCursor"):
            return 0
        return int(self._editor.textCursor().position())

    def _emit_current_context(self) -> None:
        pos = self._current_cursor_pos()
        ctx = self.spans_at(pos)
        self.context_changed.emit(ctx)

    # ------------------------------------------------------------------
    # Span-Abfragen
    # ------------------------------------------------------------------
    def _contains_pos(self, span: Any, pos: int) -> bool:
        if pos < span.start or pos > span.end:
            return False
        if pos == span.end and span.end > span.start:
            # Block-Spans, die mit '\n' enden, gehören auf der Folgezeile nicht mehr zum Cursor
            if span.kind in _BLOCK_KINDS and span.end in self._newline_ends:
                return False
        return True

    def spans_at(self, pos: int, *, include_document: bool = False) -> list[Any]:
        """Liefert alle aktiven Spans an `pos`, sortiert außen → innen."""
        if not self._spans or pos < 0:
            return []
        limit = bisect_right(self._starts, pos)
        result: list[Any] = []
        for idx in range(limit):
            span = self._spans[idx]
            if not include_document and span.kind == "document":
                continue
            if self._contains_pos(span, pos):
                result.append(span)
        # Bereits primär nach (start asc, end desc) sortiert -> außen nach innen
        return result

    def find_enclosing(
        self,
        pos: int,
        kind: str,
        *,
        css_class: str | None = None,
        raw_format: str | None = None,
    ) -> Any | None:
        """Findet den innersten umschließenden Span an `pos` nach Typ und optionalen Filtern.

        * `kind="heading"` akzeptiert `heading_1` bis `heading_6`.
        * `css_class` prüft Leerzeichen-getrennte Klassen (mit oder ohne führenden Punkt).
        * `raw_format` prüft `attrs["format"]` (Groß-/Kleinschreibung ignoriert).
        """
        target_kind = (kind or "").strip()
        if not target_kind:
            return None
        target_fmt = raw_format.strip().lower() if raw_format is not None else None

        active = self.spans_at(pos, include_document=(target_kind == "document"))
        for span in reversed(active):
            if target_kind == "heading":
                if not span.kind.startswith("heading_"):
                    continue
            elif span.kind != target_kind:
                continue

            if css_class is not None and not span_has_class(span, css_class):
                continue

            if target_fmt is not None:
                fmt_val = str((span.attrs or {}).get("format", "")).strip().lower()
                if fmt_val != target_fmt:
                    continue

            return span
        return None

    def spans_in_range(
        self,
        start: int,
        end: int,
        *,
        include_document: bool = False,
    ) -> list[Any]:
        """Liefert alle Spans, die sich mit `[start, end]` überschneiden (für Highlighter & Kapseln)."""
        if not self._spans:
            return []
        lo = min(start, end)
        hi = max(start, end)
        if lo == hi:
            return self.spans_at(lo, include_document=include_document)

        limit = bisect_right(self._starts, hi)
        result: list[Any] = []
        for idx in range(limit):
            span = self._spans[idx]
            if not include_document and span.kind == "document":
                continue
            if span.end <= lo:
                continue
            if span.start >= hi:
                continue
            result.append(span)
        return result
