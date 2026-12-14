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


def _strip_yaml_frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return text
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            return "".join(lines[idx + 1 :])
    return text


def _fallback_inline_html(text: str) -> str:
    import html
    import re

    out = html.escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*([^*\n]+)\*", r"<strong>\1</strong>", out)
    out = re.sub(r"_([^_\n]+)_", r"<em>\1</em>", out)
    out = re.sub(r"\{\+([^}]+)\+\}", r"<ins>\1</ins>", out)
    out = re.sub(r"\{-([^}]+)-\}", r"<del>\1</del>", out)
    out = re.sub(r"\{=([^}]+)=\}", r"<mark>\1</mark>", out)
    out = re.sub(r"\^([^^\s]+)\^", r"<sup>\1</sup>", out)
    out = re.sub(r"~([^~\s]+)~", r"<sub>\1</sub>", out)
    out = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1">', out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', out)
    return out


def _fallback_render_html(text: str) -> str:
    """Leichtgewichtiger Pure-Python-Fallback für Djot -> HTML, falls djot_core.render_html fehlt."""
    import html
    import re

    body = _strip_yaml_frontmatter(text)
    lines = body.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        # Überschrift
        hm = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if hm:
            lvl = len(hm.group(1))
            out.append(f"<h{lvl}>{_fallback_inline_html(hm.group(2))}</h{lvl}>")
            i += 1
            continue
        # Trennlinie
        if re.match(r"^(-{3,}|\*{3,})$", stripped):
            out.append("<hr>")
            i += 1
            continue
        # Codeblock
        if stripped.startswith("```"):
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
            continue
        # Blockquote
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote><p>" + _fallback_inline_html(" ".join(q_lines)) + "</p></blockquote>")
            continue
        # Einfache Liste
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*+]\s+", lines[i].strip()):
                items.append("<li>" + _fallback_inline_html(re.sub(r"^[-*+]\s+", "", lines[i].strip())) + "</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        # Normaler Absatz
        p_lines: list[str] = []
        while i < n and lines[i].strip() and not re.match(r"^(#{1,6}\s+|```|>|[-*+]\s+)", lines[i].strip()):
            p_lines.append(lines[i].strip())
            i += 1
        out.append("<p>" + _fallback_inline_html(" ".join(p_lines)) + "</p>")
    return "\n".join(out)


def render_html(text: str) -> str:
    """Rendert Djot-Text zu HTML (bevorzugt nativ via `djot_core`/`jotdown`, sonst Python-Fallback)."""
    if not text:
        return ""
    if djot_core is not None and hasattr(djot_core, "render_html"):
        try:
            return str(djot_core.render_html(text))
        except Exception:
            pass
    return _fallback_render_html(text)
