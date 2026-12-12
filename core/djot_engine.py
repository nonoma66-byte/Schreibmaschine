"""
Zentrale Python-Brücke zum nativen Rust/PyO3-Djot-Parser (`djot_core` auf Basis von `jotdown`).

Stellt einen 100 % sicheren Graceful Fallback bereit: Fehlt die kompilierte
Erweiterung `djot_core`, liefert `is_native_available()` False und
`parse_spans(...)` eine leere Liste, sodass Editor und Highlighter ohne
Absturz im klassischen Modus weiterlaufen.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

try:
    import djot_core as _djot_core  # type: ignore[import-not-found]
except ImportError:
    _djot_core = None

djot_core = _djot_core


@runtime_checkable
class DjotSpanLike(Protocol):
    """Struktur-Protokoll für einen geparsten Djot-Span (nativ oder Mock)."""

    @property
    def kind(self) -> str: ...

    @property
    def start(self) -> int: ...

    @property
    def end(self) -> int: ...

    @property
    def content_start(self) -> int: ...

    @property
    def content_end(self) -> int: ...

    @property
    def attrs(self) -> dict[str, str]: ...


def is_native_available() -> bool:
    """Gibt True zurück, wenn das kompilierte Rust-Modul `djot_core` geladen ist."""
    return djot_core is not None


def parse_spans(text: str, *, utf16: bool = False) -> list[Any]:
    """Parst Djot-Text über `djot_core` und liefert deterministisch sortierte Spans.

    * `utf16=False` (Standard): Unicode-Zeichen-Indizes (exakt für `text[s.start:s.end]`).
    * `utf16=True`: UTF-16-Code-Unit-Indizes (exakt für Qt `QTextCursor.position()`).
    * Fehlt `djot_core` oder ist `text` leer, wird eine leere Liste zurückgegeben.
    """
    if not text or djot_core is None:
        return []
    return list(djot_core.parse_spans(text, utf16))


def span_classes(span: Any) -> tuple[str, ...]:
    """Liefert alle CSS-Klassen eines Spans als Tupel (ohne führenden Punkt)."""
    raw = (getattr(span, "attrs", None) or {}).get("class", "")
    if not raw:
        return ()
    return tuple(tok.lstrip(".") for tok in str(raw).split() if tok.strip())


def span_has_class(span: Any, class_name: str) -> bool:
    """Prüft, ob der Span die angegebene Klasse besitzt (mit oder ohne führenden Punkt)."""
    target = (class_name or "").strip().lstrip(".")
    if not target:
        return False
    return target in span_classes(span)


def slice_span(text: str, span: Any) -> str:
    """Extrahiert den vollständigen Djot-Quelltext eines Spans (nur für `utf16=False`)."""
    return text[span.start : span.end]


def slice_span_content(text: str, span: Any) -> str:
    """Extrahiert den inneren Inhalt eines Spans ohne äußere Marker (nur für `utf16=False`)."""
    return text[span.content_start : span.content_end]
