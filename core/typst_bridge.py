"""
Typst-zu-HTML-Brücke (`core/typst_bridge.py`) für Pandoc-Exporte (DOCX, ODT, ePub, HTML, ICML).

Lokalisiert alle ```` ```=typst ````-Raw-Blöcke über `djot_core.parse_spans()`
(mit Regex-Fallback, falls `djot_core` nicht geladen ist), ersetzt sie von
hinten nach vorne (`reverse=True`) via `typst compile --features html --format html - -`
in ```` ```=html ````-Blöcke (markiert mit `<!-- sm-typst-html -->`), sodass:
- HTML & ePub sauberes HTML5 erhalten,
- DOCX, ODT, ICML, LaTeX & Markdown über `assets/lua/djot_figures.lua` echte
  native, weiterbearbeitbare Tabellen/Blöcke erhalten,
- Fußnoten (`[^1]`) und BibTeX/CSL-Zitate (`[@key]`) im restlichen Djot-Text
  vollständig intakt bleiben.

Bei fehlendem `typst` oder einem Compile-Fehler greift defensiv der bestehende
Offline-Fallback aus `core/tables.py` (`convert_typst_tables_for_fallback`).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from core.djot_engine import is_native_available, parse_spans
from core.tables import convert_typst_tables_for_fallback

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_RE_HTML_BODY = re.compile(r"<body[^>]*>(.*?)</body>", flags=re.IGNORECASE | re.DOTALL)
_RE_RAW_TYPST_FALLBACK = re.compile(
    r"(^`{3,}\s*=typst[ \t]*\r?\n)(.*?)(^`{3,}[ \t]*(?:\r?\n|$))",
    flags=re.MULTILINE | re.DOTALL,
)

# Leichtgewichtiger HTML-Shim für projektspezifische Typst-Tabellen-Wrapper,
# die im PDF-Modus aus table_style.typ geladen werden.
_HTML_COMPAT_SHIM = (
    "#let with-table-style(..args, body) = body\n"
    "#let no-frame(body) = body\n"
    "#let frame-box(body, ..args) = body\n"
)


class TypstBridgeError(RuntimeError):
    """Wird geworfen, wenn ein einzelner Typst-Block nicht nach HTML kompiliert werden konnte."""


def extract_html_body(full_html: str) -> str:
    """Extrahiert den inneren `<body>`-Inhalt aus der Typst-HTML-Ausgabe."""
    m = _RE_HTML_BODY.search(full_html or "")
    return (m.group(1) if m else (full_html or "")).strip()


def compile_typst_snippet_to_html(
    snippet: str,
    *,
    typst_exe: str | None = None,
    root_dir: Path | None = None,
    timeout: int = 15,
) -> str:
    """Kompiliert einen einzelnen Typst-Quellblock per `typst compile --features html --format html - -` zu HTML."""
    exe = typst_exe or shutil.which("typst")
    if not exe:
        raise TypstBridgeError("Typst ist nicht installiert oder nicht im PATH.")

    body = (snippet or "").strip()
    if not body:
        return ""

    source = _HTML_COMPAT_SHIM + "\n" + body + "\n"
    cmd = [str(exe), "compile", "--features", "html", "--format", "html"]
    if root_dir is not None and Path(root_dir).is_dir():
        cmd.extend(["--root", str(Path(root_dir).resolve())])
    cmd.extend(["-", "-"])

    try:
        proc = subprocess.run(
            cmd,
            input=source,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_SUBPROCESS_FLAGS,
        )
    except FileNotFoundError as exc:
        raise TypstBridgeError(f"Typst-Executable nicht gefunden: {exe}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TypstBridgeError("Typst-HTML-Kompilierung hat das Zeitlimit überschritten.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        raise TypstBridgeError(err or f"Typst-HTML-Kompilierung fehlgeschlagen (Exit {proc.returncode}).")

    return extract_html_body(proc.stdout)


def _find_typst_raw_blocks(djot_text: str) -> list[tuple[int, int, str]]:
    """Findet alle `(start, end, inner_typst)`-Blöcke mit Python-Zeichen-Offsets."""
    blocks: list[tuple[int, int, str]] = []

    if is_native_available():
        for sp in parse_spans(djot_text, utf16=False):
            if sp.kind != "raw_block":
                continue
            fmt = str((sp.attrs or {}).get("format", "")).strip().lower()
            if fmt != "typst":
                continue
            inner = djot_text[sp.content_start : sp.content_end]
            blocks.append((sp.start, sp.end, inner))
        return blocks

    # Fallback ohne djot_core
    for m in _RE_RAW_TYPST_FALLBACK.finditer(djot_text):
        blocks.append((m.start(), m.end(), m.group(2)))
    return blocks


def preprocess_typst_blocks_to_html(
    djot_text: str,
    *,
    typst_exe: str | None = None,
    root_dir: Path | None = None,
    use_table_fallback: bool = True,
) -> str:
    """Ersetzt ```` ```=typst ````-Blöcke rückwärts durch ```` ```=html ```` für Pandoc-Exporte.

    * Verwendet `djot_core.parse_spans()` und ersetzt von hinten nach vorne (`reverse=True`),
      sodass alle Offsets stabil bleiben und Zitate/Fußnoten im Text unberührt bleiben.
    * Scheitert die Typst-Kompilierung (oder fehlt `typst`), bleibt der Block unberührt und
      kann anschließend durch `convert_typst_tables_for_fallback()` aufgefangen werden.
    """
    if not djot_text or "=typst" not in djot_text.lower():
        return djot_text

    blocks = _find_typst_raw_blocks(djot_text)
    if not blocks:
        return djot_text

    resolved_exe = typst_exe or shutil.which("typst")
    result = djot_text

    if resolved_exe:
        # Von hinten nach vorne ersetzen, damit alle Start-/End-Offsets stabil bleiben!
        for start, end, inner in sorted(blocks, key=lambda b: b[0], reverse=True):
            try:
                html_body = compile_typst_snippet_to_html(
                    inner,
                    typst_exe=resolved_exe,
                    root_dir=root_dir,
                )
            except TypstBridgeError:
                continue

            if not html_body:
                continue

            orig_slice = result[start:end]
            trailing = "\n" if orig_slice.endswith("\n") else ""
            # Zaunlänge mindestens 3 Backticks (mehr, falls HTML selbst Backticks enthält)
            fence = "```"
            while fence in html_body:
                fence += "`"
            replacement = f"{fence}=html\n<!-- sm-typst-html -->\n{html_body}\n{fence}{trailing}"
            result = result[:start] + replacement + result[end:]

    # Sicherheitsnetz: Verbliebene Typst-Tabellen (z. B. ohne installiertes typst) klassisch umwandeln
    if use_table_fallback and "=typst" in result.lower():
        result = convert_typst_tables_for_fallback(result)

    return result
