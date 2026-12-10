from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


ALIGN_DEFAULT = "default"
ALIGN_LEFT = "left"
ALIGN_CENTER = "center"
ALIGN_RIGHT = "right"

ALIGN_SYMBOLS = {
    ALIGN_DEFAULT: "",
    ALIGN_LEFT: " ←",
    ALIGN_CENTER: " ↔",
    ALIGN_RIGHT: " →",
}

_SEP_CELL_RE = re.compile(r"^:?-+:?$")
_TYPST_WIDTH_RE = re.compile(r"^\d+(?:\.\d+)?(?:mm|cm|pt|in|em|%|fr)$")


@dataclass
class DjotTableData:
    """Repräsentiert eine Djot- oder erweiterte Typst-Tabelle (inkl. verbundener Zellen & Mehrzeilenkopf)."""

    rows: list[list[str]] = field(
        default_factory=lambda: [["Spalte 1", "Spalte 2", "Spalte 3"], ["", "", ""], ["", "", ""]]
    )
    alignments: list[str] = field(default_factory=lambda: [ALIGN_DEFAULT, ALIGN_DEFAULT, ALIGN_DEFAULT])
    col_widths: list[str] = field(default_factory=lambda: ["", "", ""])
    header_rows: int = 1
    has_footer: bool = False
    caption: str = ""
    # Liste aus (row, col, rowspan, colspan) für verbundene Zellen (rowspan > 1 oder colspan > 1)
    spans: list[tuple[int, int, int, int]] = field(default_factory=list)
    force_typst: bool = False

    @property
    def has_header(self) -> bool:
        return self.header_rows > 0


# ----------------------------------------------------------------------
# Hilfsfunktionen für Spans & Format-Entscheidung
# ----------------------------------------------------------------------
def _normalize_spans(
    spans: list[tuple[int, int, int, int]], row_count: int, col_count: int
) -> list[tuple[int, int, int, int]]:
    cleaned: list[tuple[int, int, int, int]] = []
    occupied: set[tuple[int, int]] = set()
    for r, c, rs, cs in sorted(spans):
        if r < 0 or c < 0 or r >= row_count or c >= col_count:
            continue
        rs = min(max(1, rs), row_count - r)
        cs = min(max(1, cs), col_count - c)
        if rs == 1 and cs == 1:
            continue
        coords = [(rr, cc) for rr in range(r, r + rs) for cc in range(c, c + cs)]
        if any(pt in occupied for pt in coords):
            continue
        occupied.update(coords)
        cleaned.append((r, c, rs, cs))
    return cleaned


def _cell_has_linebreak(text: str) -> bool:
    if "\n" in text:
        return True
    # Einzelner Backslash (nicht "\\" als Literal)
    return bool(re.search(r"(?<!\\)\\(?!\\)", text))


def needs_typst_table(data: DjotTableData) -> bool:
    """Prüft, ob die Tabelle erweiterte Typst-Funktionen benötigt."""
    if data.force_typst:
        return True
    if data.spans:
        return True
    if data.header_rows >= 2:
        return True
    if any((w or "").strip() for w in data.col_widths):
        return True
    for row in data.rows:
        for cell in row:
            if _cell_has_linebreak(cell):
                return True
    return False


# ----------------------------------------------------------------------
# Djot-Tabellen-Parser & -Renderer (einfache Tabellen)
# ----------------------------------------------------------------------
def _split_djot_row(line: str) -> list[str]:
    """Zerlegt eine Djot-Tabellenzeile sauber an unescapten '|'-Zeichen."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]

    cells: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in s:
        if escaped:
            if ch == "|":
                buf.append("|")
            else:
                buf.append("\\" + ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if escaped:
        buf.append("\\")
    cells.append("".join(buf).strip())
    return cells


def _escape_cell(text: str) -> str:
    """Maskiert '|' und entfernt Zeilenumbrüche innerhalb einer Djot-Zelle."""
    clean = " ".join(text.splitlines()).strip()
    return clean.replace("|", r"\|")


def _is_separator_row(cells: list[str]) -> bool:
    return bool(cells) and all(bool(_SEP_CELL_RE.match(c.strip())) for c in cells)


def _parse_alignment(sep_cell: str) -> str:
    c = sep_cell.strip()
    left = c.startswith(":")
    right = c.endswith(":")
    if left and right:
        return ALIGN_CENTER
    if left:
        return ALIGN_LEFT
    if right:
        return ALIGN_RIGHT
    return ALIGN_DEFAULT


def _is_bold_cell(text: str) -> bool:
    t = text.strip()
    return len(t) >= 3 and t.startswith("*") and t.endswith("*") and not t.startswith("**")


def parse_djot_table(block_text: str) -> DjotTableData | None:
    """Parst einen klassischen Djot-Tabellenblock (inkl. optionaler '^ Beschriftung')."""
    raw_lines = [ln.rstrip() for ln in block_text.splitlines()]
    pipe_lines: list[str] = []
    caption = ""

    for ln in raw_lines:
        stripped = ln.strip()
        if not stripped:
            continue
        if stripped.startswith("^ "):
            caption = stripped[2:].strip()
        elif stripped.startswith("|") and stripped.endswith("|"):
            pipe_lines.append(stripped)
        else:
            return None

    if not pipe_lines:
        return None

    parsed_rows = [_split_djot_row(ln) for ln in pipe_lines]
    header_rows = 0
    alignments: list[str] = []

    if len(parsed_rows) >= 2 and _is_separator_row(parsed_rows[1]):
        header_rows = 1
        alignments = [_parse_alignment(c) for c in parsed_rows[1]]
        data_rows = [parsed_rows[0]] + parsed_rows[2:]
    else:
        data_rows = parsed_rows

    if not data_rows:
        return None

    col_count = max(len(r) for r in data_rows)
    if col_count == 0:
        return None

    norm_rows = [r + [""] * (col_count - len(r)) for r in data_rows]
    if len(alignments) < col_count:
        alignments.extend([ALIGN_DEFAULT] * (col_count - len(alignments)))
    else:
        alignments = alignments[:col_count]

    has_footer = False
    min_rows_for_footer = header_rows + 1
    if len(norm_rows) >= min_rows_for_footer:
        last_non_empty = [c for c in norm_rows[-1] if c.strip()]
        if last_non_empty and all(_is_bold_cell(c) for c in last_non_empty):
            has_footer = True
            norm_rows[-1] = [c.strip()[1:-1] if _is_bold_cell(c) else c for c in norm_rows[-1]]

    return DjotTableData(
        rows=norm_rows,
        alignments=alignments,
        col_widths=[""] * col_count,
        header_rows=header_rows,
        has_footer=has_footer,
        caption=caption,
        spans=[],
        force_typst=False,
    )


def _render_simple_djot_table(data: DjotTableData) -> str:
    """Erzeugt eine spaltenbündige Djot-Tabelle."""
    if not data.rows or not data.rows[0]:
        return ""

    col_count = max(len(r) for r in data.rows)
    alignments = list(data.alignments[:col_count])
    while len(alignments) < col_count:
        alignments.append(ALIGN_DEFAULT)

    has_header = data.header_rows > 0
    formatted_rows: list[list[str]] = []
    min_rows_for_footer = 2 if has_header else 1
    for r_idx, row in enumerate(data.rows):
        padded = list(row) + [""] * (col_count - len(row))
        is_footer_row = data.has_footer and len(data.rows) >= min_rows_for_footer and (r_idx == len(data.rows) - 1)
        out_row: list[str] = []
        for cell in padded:
            txt = _escape_cell(cell)
            if is_footer_row and txt and not _is_bold_cell(txt):
                txt = f"*{txt}*"
            out_row.append(txt)
        formatted_rows.append(out_row)

    widths = [3] * col_count
    for row in formatted_rows:
        for c_idx, cell in enumerate(row):
            widths[c_idx] = max(widths[c_idx], len(cell))

    def fmt_cell(text: str, width: int, align: str) -> str:
        if align == ALIGN_RIGHT:
            return text.rjust(width)
        if align == ALIGN_CENTER:
            return text.center(width)
        return text.ljust(width)

    def fmt_sep(width: int, align: str) -> str:
        total = width + 2
        if align == ALIGN_LEFT:
            return ":" + "-" * max(2, total - 1)
        if align == ALIGN_RIGHT:
            return "-" * max(2, total - 1) + ":"
        if align == ALIGN_CENTER:
            return ":" + "-" * max(1, total - 2) + ":"
        return "-" * total

    lines: list[str] = []
    for r_idx, row in enumerate(formatted_rows):
        cells_str = " | ".join(fmt_cell(row[c], widths[c], alignments[c]) for c in range(col_count))
        lines.append(f"| {cells_str} |")
        if r_idx == 0 and has_header:
            sep_str = "|".join(fmt_sep(widths[c], alignments[c]) for c in range(col_count))
            lines.append(f"|{sep_str}|")

    if data.caption.strip():
        lines.append(f"^ {data.caption.strip()}")

    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------
# Typst-Tabellen-Renderer & -Parser (verbundene Zellen / Mehrzeilenkopf)
# ----------------------------------------------------------------------
def _escape_typst_line(line: str) -> str:
    """Escaped problematische Typst-Sonderzeichen, erhält aber *fett* und _kursiv_."""
    out: list[str] = []
    for ch in line:
        if ch in "#$@<>[]":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _format_typst_content(text: str, force_bold: bool = False) -> str:
    """Wandelt Zelltext inkl. '\\'-Umbruch sauber in Typst-Markup [...] um."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return "[]"

    # Literal "\\" schützen, einzelne "\" und "\n" in Zeilenumbrüche splitten
    placeholder = "\x00BS\x00"
    raw = raw.replace("\\\\", placeholder)
    parts = re.split(r"\n|\\[ \t]*", raw)
    cleaned_parts = [_escape_typst_line(p.strip().replace(placeholder, "\\\\")) for p in parts]
    # Leere Randteile nur entfernen, wenn alles drumherum leer wäre
    joined = "\\ ".join(cleaned_parts)

    if force_bold and joined and not _is_bold_cell(joined):
        joined = f"*{joined}*"
    return f"[{joined}]"


def _unformat_typst_content(inner: str) -> str:
    """Wandelt Typst-Zellinhalt wieder lesbar für das Editor-Raster um."""
    s = inner.strip()
    if not s:
        return ""
    # Typst-Zeilenumbrüche ("\ " oder "\" am Zeilenende) in kompaktes "\ " wandeln
    s = re.sub(r"(?<!\\)\\[ \t]*\n[ \t]*", r"\\ ", s)
    s = re.sub(r"(?<!\\)\\[ \t]+", r"\\ ", s)
    # Escaped Typst-Sonderzeichen zurückwandeln
    s = re.sub(r"\\([#$@<>\[\]])", r"\1", s)
    # Normalen Whitespace glätten
    s = re.sub(r"[ \t]*\n[ \t]*", " ", s)
    return s.strip()


def _format_typst_width(raw: str) -> str:
    w = (raw or "").strip().lower()
    if not w:
        return "1fr"
    if w == "auto":
        return "auto"
    if _TYPST_WIDTH_RE.match(w):
        return w
    if re.match(r"^\d+(?:\.\d+)?$", w):
        return f"{w}cm"
    return "1fr"


def render_typst_table(data: DjotTableData) -> str:
    """Erzeugt einen sauberen ```=typst-Block mit table.header, colspan & rowspan."""
    if not data.rows or not data.rows[0]:
        return ""

    row_count = len(data.rows)
    col_count = max(len(r) for r in data.rows)
    rows = [list(r) + [""] * (col_count - len(r)) for r in data.rows]

    alignments = list(data.alignments[:col_count])
    while len(alignments) < col_count:
        alignments.append(ALIGN_DEFAULT)

    col_widths = list(data.col_widths[:col_count])
    while len(col_widths) < col_count:
        col_widths.append("")

    header_rows = max(0, min(data.header_rows, row_count))
    spans = _normalize_spans(data.spans, row_count, col_count)
    span_map: dict[tuple[int, int], tuple[int, int]] = {(r, c): (rs, cs) for r, c, rs, cs in spans}

    covered: set[tuple[int, int]] = set()
    for r, c, rs, cs in spans:
        for rr in range(r, r + rs):
            for cc in range(c, c + cs):
                if (rr, cc) != (r, c):
                    covered.add((rr, cc))

    align_typst_map = {
        ALIGN_DEFAULT: "auto",
        ALIGN_LEFT: "left",
        ALIGN_CENTER: "center",
        ALIGN_RIGHT: "right",
    }

    min_rows_for_footer = header_rows + 1
    use_footer_bold = data.has_footer and row_count >= min_rows_for_footer

    def build_cell(r: int, c: int, is_header: bool) -> str | None:
        if (r, c) in covered:
            return None
        rs, cs = span_map.get((r, c), (1, 1))
        is_footer_cell = use_footer_bold and (r == row_count - 1) and not is_header
        content = _format_typst_content(rows[r][c], force_bold=is_footer_cell)
        if rs == 1 and cs == 1:
            return content

        opts: list[str] = []
        if cs > 1:
            opts.append(f"colspan: {cs}")
        if rs > 1:
            opts.append(f"rowspan: {rs}")

        col_al = align_typst_map.get(alignments[c], "auto")
        if is_header and rs > 1:
            opts.append(f"align: {col_al} + horizon" if col_al != "auto" else "align: horizon")
        elif is_header and cs > 1 and col_al == "auto":
            opts.append("align: center")

        return f"table.cell({', '.join(opts)}){content}"

    has_caption = bool(data.caption.strip())
    ind = "    " if has_caption else "  "

    cols_expr = "(" + ", ".join(_format_typst_width(w) for w in col_widths) + ("," if col_count == 1 else "") + ")"
    tbl_lines: list[str] = [f"{ind}columns: {cols_expr},"]

    if any(a != ALIGN_DEFAULT for a in alignments):
        al_expr = "(" + ", ".join(align_typst_map[a] for a in alignments) + ("," if col_count == 1 else "") + ")"
        tbl_lines.append(f"{ind}align: {al_expr},")

    # Kopfzeilen (wiederholen sich auf Folgeseiten automatisch)
    if header_rows > 0:
        tbl_lines.append(f"{ind}table.header(")
        for r in range(header_rows):
            row_items = [item for c in range(col_count) if (item := build_cell(r, c, True)) is not None]
            if row_items:
                tbl_lines.append(f"{ind}  " + ", ".join(row_items) + ",")
        tbl_lines.append(f"{ind}),")

    # Datenzeilen
    for r in range(header_rows, row_count):
        row_items = [item for c in range(col_count) if (item := build_cell(r, c, False)) is not None]
        if row_items:
            tbl_lines.append(f"{ind}" + ", ".join(row_items) + ",")

    out: list[str] = ["```=typst"]
    if has_caption:
        out.append("#figure(")
        out.append("  kind: table,")
        out.append(f"  caption: {_format_typst_content(data.caption.strip())},")
        out.append("  table(")
        out.extend(tbl_lines)
        out.append("  ),")
        out.append(")")
    else:
        out.append("#table(")
        out.extend(tbl_lines)
        out.append(")")
    out.append("```")
    return "\n".join(out) + "\n"


def render_djot_table(data: DjotTableData) -> str:
    """Rendert einfache Tabellen als Djot, komplexe Tabellen als Typst-Block."""
    if needs_typst_table(data):
        return render_typst_table(data)
    return _render_simple_djot_table(data)


# --- Typst-Scanner für Roundtrip-Parsing ---
def _find_matching(text: str, open_pos: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    in_str = False
    i = open_pos
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == '"' and open_ch != "[":
            in_str = True
            i += 1
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _split_top_level_args(src: str) -> list[str]:
    args: list[str] = []
    buf: list[str] = []
    depth_p = 0
    depth_b = 0
    in_str = False
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(src[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if depth_b == 0 and ch == "/" and i + 1 < n and src[i + 1] == "/":
            nl = src.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "\\" and i + 1 < n:
            buf.append(ch)
            buf.append(src[i + 1])
            i += 2
            continue
        if ch == '"' and depth_b == 0:
            in_str = True
            buf.append(ch)
            i += 1
            continue
        if ch == "(":
            depth_p += 1
        elif ch == ")" and depth_p > 0:
            depth_p -= 1
        elif ch == "[":
            depth_b += 1
        elif ch == "]" and depth_b > 0:
            depth_b -= 1
        elif ch == "," and depth_p == 0 and depth_b == 0:
            item = "".join(buf).strip()
            if item:
                args.append(item)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        args.append(tail)
    return args


def _parse_typst_cell_expr(expr: str) -> tuple[str, int, int] | None:
    s = expr.strip()
    if not s:
        return None
    if s.startswith(("table.hline", "table.vline")):
        return None
    if s.startswith("[") and s.endswith("]"):
        return _unformat_typst_content(s[1:-1]), 1, 1
    if s.startswith("table.cell"):
        p_open = s.find("(")
        if p_open == -1:
            return None
        p_close = _find_matching(s, p_open, "(", ")")
        if p_close == -1:
            return None
        opt_str = s[p_open + 1 : p_close]
        rest = s[p_close + 1 :].strip()
        colspan = 1
        rowspan = 1
        content = ""
        for opt in _split_top_level_args(opt_str):
            if ":" in opt:
                k, v = opt.split(":", 1)
                k = k.strip()
                v = v.strip()
                if k == "colspan" and v.isdigit():
                    colspan = max(1, int(v))
                elif k == "rowspan" and v.isdigit():
                    rowspan = max(1, int(v))
            elif opt.startswith("[") and opt.endswith("]"):
                content = _unformat_typst_content(opt[1:-1])
        if rest.startswith("[") and rest.endswith("]"):
            content = _unformat_typst_content(rest[1:-1])
        return content, rowspan, colspan
    return None


def _parse_typst_align_token(tok: str) -> str:
    low = tok.strip().lower()
    if "left" in low:
        return ALIGN_LEFT
    if "right" in low:
        return ALIGN_RIGHT
    if "center" in low:
        return ALIGN_CENTER
    return ALIGN_DEFAULT


def parse_typst_table(block_text: str) -> DjotTableData | None:
    """Parst einen ```=typst-Tabellenblock (inkl. #figure, table.header, colspan, rowspan)."""
    lines = block_text.strip().splitlines()
    if len(lines) < 3:
        return None
    if not re.match(r"^`{3,}\s*=typst\s*$", lines[0].strip()):
        return None
    if not re.match(r"^`{3,}\s*$", lines[-1].strip()):
        return None

    body = "\n".join(lines[1:-1]).strip()

    # Optionale Caption aus #figure(...) extrahieren
    caption = ""
    m_cap = re.search(r"\bcaption\s*:\s*\[", body)
    if m_cap:
        b_open = m_cap.end() - 1
        b_close = _find_matching(body, b_open, "[", "]")
        if b_close != -1:
            caption = _unformat_typst_content(body[b_open + 1 : b_close])

    # table(...) finden (nicht table.header / table.cell)
    m_tbl = re.search(r"(?<![A-Za-z0-9_.])#?table\s*\(", body)
    if not m_tbl:
        return None
    p_open = m_tbl.end() - 1
    p_close = _find_matching(body, p_open, "(", ")")
    if p_close == -1:
        return None

    args = _split_top_level_args(body[p_open + 1 : p_close])
    col_count = 0
    col_widths: list[str] = []
    alignments: list[str] = []
    header_cells: list[tuple[str, int, int]] = []
    body_cells: list[tuple[str, int, int]] = []
    has_explicit_footer = False

    for arg in args:
        if re.match(r"^[a-zA-Z_-]+\s*:", arg):
            k, v = arg.split(":", 1)
            k = k.strip()
            v = v.strip()
            if k == "columns":
                if v.isdigit():
                    col_count = max(1, int(v))
                    col_widths = [""] * col_count
                elif v.startswith("(") and v.endswith(")"):
                    items = [x.strip() for x in _split_top_level_args(v[1:-1])]
                    col_count = len(items)
                    col_widths = ["" if x in ("1fr", "auto") else x for x in items]
                else:
                    col_count = 1
                    col_widths = ["" if v in ("1fr", "auto") else v]
            elif k == "align":
                if v.startswith("(") and v.endswith(")"):
                    alignments = [_parse_typst_align_token(x) for x in _split_top_level_args(v[1:-1])]
                else:
                    alignments = [_parse_typst_align_token(v)]
            continue

        if arg.startswith("table.header"):
            hp = arg.find("(")
            hc = _find_matching(arg, hp, "(", ")") if hp != -1 else -1
            if hc != -1:
                for sub in _split_top_level_args(arg[hp + 1 : hc]):
                    if re.match(r"^[a-zA-Z_-]+\s*:", sub):
                        continue
                    parsed_c = _parse_typst_cell_expr(sub)
                    if parsed_c is not None:
                        header_cells.append(parsed_c)
            continue

        if arg.startswith("table.footer"):
            fp = arg.find("(")
            fc = _find_matching(arg, fp, "(", ")") if fp != -1 else -1
            if fc != -1:
                has_explicit_footer = True
                for sub in _split_top_level_args(arg[fp + 1 : fc]):
                    if re.match(r"^[a-zA-Z_-]+\s*:", sub):
                        continue
                    parsed_c = _parse_typst_cell_expr(sub)
                    if parsed_c is not None:
                        body_cells.append(parsed_c)
            continue

        parsed_c = _parse_typst_cell_expr(arg)
        if parsed_c is not None:
            body_cells.append(parsed_c)

    if col_count <= 0:
        col_count = max(1, len(alignments))

    if not header_cells and not body_cells:
        return None

    # Raster mit Belegungsmatrix rekonstruieren
    grid: list[list[str]] = []
    occupied: set[tuple[int, int]] = set()
    spans: list[tuple[int, int, int, int]] = []

    def ensure_row(r_idx: int):
        while len(grid) <= r_idx:
            grid.append([""] * col_count)

    def place_cells(cells: list[tuple[str, int, int]], start_row: int) -> int:
        r = start_row
        c = 0
        max_row_used = start_row - 1
        for text, rs, cs in cells:
            cs = min(cs, col_count)
            while True:
                if c >= col_count:
                    c = 0
                    r += 1
                if (r, c) not in occupied:
                    break
                c += 1
            for rr in range(r, r + rs):
                ensure_row(rr)
                for cc in range(c, min(col_count, c + cs)):
                    occupied.add((rr, cc))
            grid[r][c] = text
            if rs > 1 or cs > 1:
                spans.append((r, c, rs, min(cs, col_count - c)))
            max_row_used = max(max_row_used, r + rs - 1)
            c += cs
        return max_row_used + 1

    header_rows = 0
    next_row = 0
    if header_cells:
        next_row = place_cells(header_cells, 0)
        header_rows = next_row
    if body_cells:
        place_cells(body_cells, next_row)

    if not grid:
        return None

    if len(alignments) == 1 and col_count > 1:
        alignments = alignments * col_count
    while len(alignments) < col_count:
        alignments.append(ALIGN_DEFAULT)
    alignments = alignments[:col_count]

    while len(col_widths) < col_count:
        col_widths.append("")
    col_widths = col_widths[:col_count]

    has_footer = has_explicit_footer
    if not has_footer and len(grid) >= header_rows + 1:
        last_non_empty = [cell for cell in grid[-1] if cell.strip()]
        if last_non_empty and all(_is_bold_cell(cell) for cell in last_non_empty):
            has_footer = True
            grid[-1] = [cell.strip()[1:-1] if _is_bold_cell(cell) else cell for cell in grid[-1]]

    return DjotTableData(
        rows=grid,
        alignments=alignments,
        col_widths=col_widths,
        header_rows=header_rows,
        has_footer=has_footer,
        caption=caption,
        spans=_normalize_spans(spans, len(grid), col_count),
        force_typst=True,
    )


def find_djot_table_at_cursor(full_text: str, cursor_pos: int) -> tuple[int, int, DjotTableData] | None:
    """Sucht eine Djot- oder ```=typst-Tabelle am Cursor und liefert (start, end, DjotTableData)."""
    lines = full_text.splitlines(keepends=True)
    if not lines:
        return None

    offsets: list[tuple[int, int]] = []
    pos = 0
    for ln in lines:
        offsets.append((pos, pos + len(ln)))
        pos += len(ln)

    cur_idx = len(lines) - 1
    for i, (s, e) in enumerate(offsets):
        if s <= cursor_pos < e or (i == len(lines) - 1 and cursor_pos == e):
            cur_idx = i
            break

    # 1. Zuerst klassische Djot-Pipe-Tabelle prüfen
    def is_pipe_line(idx: int) -> bool:
        st = lines[idx].strip()
        return st.startswith("|") and st.endswith("|") and len(st) >= 2

    def is_caption_line(idx: int) -> bool:
        return lines[idx].strip().startswith("^ ")

    anchor = cur_idx
    if is_caption_line(anchor) and anchor > 0 and is_pipe_line(anchor - 1):
        anchor -= 1

    if is_pipe_line(anchor):
        start_idx = anchor
        while start_idx > 0 and is_pipe_line(start_idx - 1):
            start_idx -= 1
        end_idx = anchor
        while end_idx + 1 < len(lines) and is_pipe_line(end_idx + 1):
            end_idx += 1
        if end_idx + 1 < len(lines) and is_caption_line(end_idx + 1):
            end_idx += 1

        block_start = offsets[start_idx][0]
        block_end = offsets[end_idx][1]
        parsed = parse_djot_table(full_text[block_start:block_end])
        if parsed is not None:
            return block_start, block_end, parsed

    # 2. Sonst prüfen, ob Cursor in einem ```=typst-Tabellenblock steht
    open_idx = None
    for i in range(cur_idx, -1, -1):
        st = lines[i].strip()
        if re.match(r"^`{3,}\s*=typst\s*$", st):
            open_idx = i
            break
        if i < cur_idx and re.match(r"^`{3,}\s*$", st):
            break

    if open_idx is not None:
        close_idx = None
        for i in range(max(cur_idx, open_idx + 1), len(lines)):
            if re.match(r"^`{3,}\s*$", lines[i].strip()):
                close_idx = i
                break
        if close_idx is not None:
            block_start = offsets[open_idx][0]
            block_end = offsets[close_idx][1]
            parsed_typst = parse_typst_table(full_text[block_start:block_end])
            if parsed_typst is not None:
                return block_start, block_end, parsed_typst

    return None


# ----------------------------------------------------------------------
# Import aus HTML-Zwischenablage (Word, Writer, Excel, Calc, Browser)
# ----------------------------------------------------------------------
class _HtmlTableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_table = False
        self.table_depth = 0
        self.done = False
        self.in_thead = False
        self.in_caption = False
        self.caption_buf: list[str] = []

        self.in_row = False
        self.cur_row: list[dict] = []
        self.cur_row_in_thead = False
        self.rows: list[tuple[bool, list[dict]]] = []

        self.in_cell = False
        self.cur_cell: dict | None = None
        self.cell_parts: list[str] = []
        self.bold_depth = 0
        self.italic_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        if self.done:
            return
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "table":
            self.table_depth += 1
            if self.table_depth == 1:
                self.in_table = True
            return

        if not self.in_table or self.table_depth != 1:
            return

        if t == "thead":
            self.in_thead = True
        elif t == "caption" and not self.in_cell:
            self.in_caption = True
        elif t == "tr":
            self.in_row = True
            self.cur_row = []
            self.cur_row_in_thead = self.in_thead
        elif t in ("td", "th") and self.in_row:
            self.in_cell = True
            self.cell_parts = []
            self.bold_depth = 0
            self.italic_depth = 0
            cs = max(1, int(attr_map["colspan"])) if attr_map.get("colspan", "").isdigit() else 1
            rs = max(1, int(attr_map["rowspan"])) if attr_map.get("rowspan", "").isdigit() else 1
            al = ALIGN_DEFAULT
            align_val = (attr_map.get("align") or "").lower()
            style_val = (attr_map.get("style") or "").lower()
            if "center" in align_val or "text-align:center" in style_val.replace(" ", ""):
                al = ALIGN_CENTER
            elif "right" in align_val or "text-align:right" in style_val.replace(" ", ""):
                al = ALIGN_RIGHT
            elif "left" in align_val or "text-align:left" in style_val.replace(" ", ""):
                al = ALIGN_LEFT
            self.cur_cell = {"is_th": t == "th", "colspan": cs, "rowspan": rs, "align": al, "text": ""}
        elif self.in_cell:
            if t == "br":
                self.cell_parts.append("\n")
            elif t in ("p", "div") and self.cell_parts and not self.cell_parts[-1].endswith("\n"):
                self.cell_parts.append("\n")
            elif t in ("b", "strong"):
                self.bold_depth += 1
                if self.bold_depth == 1:
                    self.cell_parts.append("*")
            elif t in ("i", "em"):
                self.italic_depth += 1
                if self.italic_depth == 1:
                    self.cell_parts.append("_")

    def handle_endtag(self, tag: str):
        if self.done:
            return
        t = tag.lower()
        if t == "table" and self.table_depth > 0:
            self.table_depth -= 1
            if self.table_depth == 0:
                self.in_table = False
                self.done = True
            return

        if not self.in_table or self.table_depth != 1:
            return

        if t == "thead":
            self.in_thead = False
        elif t == "caption":
            self.in_caption = False
        elif t in ("td", "th") and self.in_cell and self.cur_cell is not None:
            if self.italic_depth > 0:
                self.cell_parts.append("_")
                self.italic_depth = 0
            if self.bold_depth > 0:
                self.cell_parts.append("*")
                self.bold_depth = 0
            raw = "".join(self.cell_parts)
            # Leere Marker bereinigen & Zeilenumbrüche als "\ " darstellen
            raw = re.sub(r"\*\s*\*", "", raw)
            raw = re.sub(r"_\s*_", "", raw)
            lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
            lines = [ln for ln in lines if ln]
            self.cur_cell["text"] = r"\ ".join(lines)
            self.cur_row.append(self.cur_cell)
            self.cur_cell = None
            self.in_cell = False
        elif t == "tr" and self.in_row:
            if self.cur_row:
                self.rows.append((self.cur_row_in_thead, self.cur_row))
            self.cur_row = []
            self.in_row = False
        elif self.in_cell:
            if t in ("b", "strong") and self.bold_depth > 0:
                self.bold_depth -= 1
                if self.bold_depth == 0:
                    self.cell_parts.append("*")
            elif t in ("i", "em") and self.italic_depth > 0:
                self.italic_depth -= 1
                if self.italic_depth == 0:
                    self.cell_parts.append("_")

    def handle_data(self, data: str):
        if self.done:
            return
        if self.in_caption:
            self.caption_buf.append(data)
        elif self.in_cell:
            self.cell_parts.append(data.replace("\xa0", " "))


def parse_html_table(html_text: str) -> DjotTableData | None:
    """Extrahiert die erste HTML-Tabelle aus der Zwischenablage inkl. colspan/rowspan."""
    if "<table" not in html_text.lower():
        return None
    parser = _HtmlTableParser()
    parser.feed(html_text)
    if not parser.rows:
        return None

    grid: list[list[str]] = []
    occupied: set[tuple[int, int]] = set()
    spans: list[tuple[int, int, int, int]] = []
    col_aligns: dict[int, list[str]] = {}
    max_cols = 0
    header_rows = 0
    in_leading_header = True

    def ensure_size(r_end: int, c_end: int):
        nonlocal max_cols
        if c_end > max_cols:
            for row in grid:
                row.extend([""] * (c_end - len(row)))
            max_cols = c_end
        while len(grid) < r_end:
            grid.append([""] * max_cols)

    for r_idx, (in_thead, cells) in enumerate(parser.rows):
        all_th = bool(cells) and all(c["is_th"] for c in cells)
        if in_leading_header and (in_thead or all_th):
            header_rows = r_idx + 1
        else:
            in_leading_header = False

        c_idx = 0
        for cell in cells:
            while (r_idx, c_idx) in occupied:
                c_idx += 1
            rs = cell["rowspan"]
            cs = cell["colspan"]
            ensure_size(r_idx + rs, c_idx + cs)
            for rr in range(r_idx, r_idx + rs):
                for cc in range(c_idx, c_idx + cs):
                    occupied.add((rr, cc))
            grid[r_idx][c_idx] = cell["text"]
            if rs > 1 or cs > 1:
                spans.append((r_idx, c_idx, rs, cs))
            if cell["align"] != ALIGN_DEFAULT and cs == 1:
                col_aligns.setdefault(c_idx, []).append(cell["align"])
            c_idx += cs

    if not grid or max_cols == 0:
        return None

    # Falls keine <thead>/<th>-Markierung da war, aber Row-0-Span bis Zeile 2 reicht, Kopfzeilen sinnvoll vorbelegen
    if header_rows == 0:
        header_rows = 1
    for r, _c, rs, _cs in spans:
        if r == 0 and rs > header_rows:
            header_rows = min(4, rs)

    alignments = []
    for c in range(max_cols):
        votes = col_aligns.get(c, [])
        alignments.append(max(set(votes), key=votes.count) if votes else ALIGN_DEFAULT)

    caption = re.sub(r"\s+", " ", "".join(parser.caption_buf)).strip()
    norm_spans = _normalize_spans(spans, len(grid), max_cols)
    return DjotTableData(
        rows=grid,
        alignments=alignments,
        col_widths=[""] * max_cols,
        header_rows=min(header_rows, len(grid)),
        has_footer=False,
        caption=caption,
        spans=norm_spans,
        force_typst=bool(norm_spans) or header_rows >= 2,
    )


# ----------------------------------------------------------------------
# Direkt-Import von Tabellen aus .docx und .odt (nur Standardbibliothek)
# ----------------------------------------------------------------------
def _extract_docx_cell_text(tc: ET.Element, ns: dict[str, str]) -> str:
    para_texts: list[str] = []
    for p in tc.findall("w:p", ns):
        segments: list[tuple[bool, bool, str]] = []
        for child in p:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "r":
                rpr = child.find("w:rPr", ns)
                bold = False
                italic = False
                if rpr is not None:
                    b_el = rpr.find("w:b", ns)
                    if b_el is not None:
                        val = b_el.attrib.get(f"{{{ns['w']}}}val", "true").lower()
                        bold = val not in ("0", "false")
                    i_el = rpr.find("w:i", ns)
                    if i_el is not None:
                        val = i_el.attrib.get(f"{{{ns['w']}}}val", "true").lower()
                        italic = val not in ("0", "false")

                run_buf: list[str] = []
                for sub in child:
                    stag = sub.tag.rsplit("}", 1)[-1]
                    if stag == "t" and sub.text:
                        run_buf.append(sub.text)
                    elif stag == "tab":
                        run_buf.append(" ")
                    elif stag in ("br", "cr"):
                        run_buf.append("\n")
                txt = "".join(run_buf)
                if txt:
                    if segments and segments[-1][0] == bold and segments[-1][1] == italic:
                        prev_b, prev_i, prev_t = segments[-1]
                        segments[-1] = (prev_b, prev_i, prev_t + txt)
                    else:
                        segments.append((bold, italic, txt))
            elif tag == "hyperlink":
                htxt = "".join(t.text or "" for t in child.findall(".//w:t", ns))
                if htxt:
                    segments.append((False, False, htxt))

        rendered: list[str] = []
        for b, it, seg in segments:
            # Zeilenumbrüche innerhalb eines Runs separat halten
            lines = seg.split("\n")
            fmt_lines = []
            for ln in lines:
                core = ln.strip()
                if not core:
                    fmt_lines.append("")
                    continue
                lead = " " if ln.startswith(" ") else ""
                trail = " " if ln.endswith(" ") else ""
                if b and it:
                    core = f"*_{core}_*"
                elif b:
                    core = f"*{core}*"
                elif it:
                    core = f"_{core}_"
                fmt_lines.append(f"{lead}{core}{trail}")
            rendered.append("\n".join(fmt_lines))

        p_str = "".join(rendered)
        for ln in p_str.splitlines():
            clean = re.sub(r"[ \t]+", " ", ln).strip()
            if clean:
                para_texts.append(clean)
    return r"\ ".join(para_texts)


def extract_docx_tables(path: Path) -> list[DjotTableData]:
    """Extrahiert alle Tabellen aus einer .docx-Datei inkl. gridSpan, vMerge und tblHeader."""
    ns = {"w": "[http://schemas.openxmlformats.org/wordprocessingml/2006/main](http://schemas.openxmlformats.org/wordprocessingml/2006/main)"}
    w_ns = f"{{{ns['w']}}}"

    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return []
        root = ET.fromstring(zf.read("word/document.xml"))

    tables: list[DjotTableData] = []
    for tbl in root.findall(".//w:tbl", ns):
        tr_elems = tbl.findall("w:tr", ns)
        if not tr_elems:
            continue

        grid: list[list[str]] = []
        spans_dict: dict[tuple[int, int], list[int]] = {}  # (r, c) -> [rs, cs]
        active_vmerge: dict[int, tuple[int, int]] = {}  # col -> (start_r, start_c)
        col_aligns: dict[int, list[str]] = {}
        header_rows = 0
        in_leading_header = True
        max_cols = 0

        for r_idx, tr in enumerate(tr_elems):
            trpr = tr.find("w:trPr", ns)
            is_tbl_hdr = trpr is not None and trpr.find("w:tblHeader", ns) is not None
            if in_leading_header and is_tbl_hdr:
                header_rows = r_idx + 1
            else:
                in_leading_header = False

            row_vals: list[str] = []
            c_idx = 0
            bumped_this_row: set[tuple[int, int]] = set()

            for tc in tr.findall("w:tc", ns):
                tcpr = tc.find("w:tcPr", ns)
                cs = 1
                vmerge_state: str | None = None
                if tcpr is not None:
                    gs = tcpr.find("w:gridSpan", ns)
                    if gs is not None:
                        val = gs.attrib.get(f"{w_ns}val", "1")
                        if val.isdigit():
                            cs = max(1, int(val))
                    vm = tcpr.find("w:vMerge", ns)
                    if vm is not None:
                        vmerge_state = vm.attrib.get(f"{w_ns}val", "continue").lower()

                while len(row_vals) < c_idx + cs:
                    row_vals.append("")

                if vmerge_state == "continue":
                    origin = active_vmerge.get(c_idx)
                    if origin is not None and origin not in bumped_this_row:
                        spans_dict[origin][0] += 1
                        bumped_this_row.add(origin)
                else:
                    txt = _extract_docx_cell_text(tc, ns)
                    row_vals[c_idx] = txt
                    if vmerge_state == "restart":
                        spans_dict[(r_idx, c_idx)] = [1, cs]
                        for cc in range(c_idx, c_idx + cs):
                            active_vmerge[cc] = (r_idx, c_idx)
                    else:
                        for cc in range(c_idx, c_idx + cs):
                            active_vmerge.pop(cc, None)
                        if cs > 1:
                            spans_dict[(r_idx, c_idx)] = [1, cs]

                    # Spaltenausrichtung aus erstem Absatz lesen
                    if cs == 1:
                        p0 = tc.find("w:p", ns)
                        jc = p0.find("w:pPr/w:jc", ns) if p0 is not None else None
                        if jc is not None:
                            jv = jc.attrib.get(f"{w_ns}val", "").lower()
                            if jv == "center":
                                col_aligns.setdefault(c_idx, []).append(ALIGN_CENTER)
                            elif jv in ("right", "end"):
                                col_aligns.setdefault(c_idx, []).append(ALIGN_RIGHT)
                            elif jv in ("left", "start"):
                                col_aligns.setdefault(c_idx, []).append(ALIGN_LEFT)

                c_idx += cs

            max_cols = max(max_cols, len(row_vals))
            grid.append(row_vals)

        if not grid or max_cols == 0:
            continue

        grid = [r + [""] * (max_cols - len(r)) for r in grid]
        spans = _normalize_spans(
            [(r, c, rs, cs) for (r, c), (rs, cs) in spans_dict.items() if rs > 1 or cs > 1],
            len(grid),
            max_cols,
        )

        if header_rows == 0:
            header_rows = 1
        for r, _c, rs, _cs in spans:
            if r == 0 and rs > header_rows:
                header_rows = min(4, rs)

        alignments = []
        for c in range(max_cols):
            votes = col_aligns.get(c, [])
            alignments.append(max(set(votes), key=votes.count) if votes else ALIGN_DEFAULT)

        tables.append(
            DjotTableData(
                rows=grid,
                alignments=alignments,
                col_widths=[""] * max_cols,
                header_rows=min(header_rows, len(grid)),
                has_footer=False,
                caption="",
                spans=spans,
                force_typst=bool(spans) or header_rows >= 2,
            )
        )

    return tables


def _extract_odt_cell_text(cell: ET.Element, ns_text: str) -> str:
    def _collect(elem: ET.Element) -> str:
        parts: list[str] = []
        if elem.text:
            parts.append(elem.text)
        for ch in elem:
            tag = ch.tag.rsplit("}", 1)[-1]
            if tag == "s":
                cnt = int(ch.attrib.get(f"{{{ns_text}}}c", "1"))
                parts.append(" " * cnt)
            elif tag == "tab":
                parts.append(" ")
            elif tag == "line-break":
                parts.append("\n")
            else:
                parts.append(_collect(ch))
            if ch.tail:
                parts.append(ch.tail)
        return "".join(parts)

    lines: list[str] = []
    for p in cell.findall(f"{{{ns_text}}}p"):
        for ln in _collect(p).splitlines():
            clean = re.sub(r"[ \t]+", " ", ln).strip()
            if clean:
                lines.append(clean)
    return r"\ ".join(lines)


def extract_odt_tables(path: Path) -> list[DjotTableData]:
    """Extrahiert alle Tabellen aus einer .odt-Datei inkl. verbundener Zellen & Kopfzeilen."""
    ns_table = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    ns_text = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"

    with zipfile.ZipFile(path, "r") as zf:
        if "content.xml" not in zf.namelist():
            return []
        root = ET.fromstring(zf.read("content.xml"))

    tables: list[DjotTableData] = []
    for tbl in root.findall(f".//{{{ns_table}}}table"):
        raw_rows: list[tuple[bool, ET.Element]] = []

        def collect_rows(container: ET.Element, is_hdr: bool):
            for ch in container:
                tag = ch.tag.rsplit("}", 1)[-1]
                if tag == "table-header-rows":
                    collect_rows(ch, True)
                elif tag == "table-row-group":
                    collect_rows(ch, is_hdr)
                elif tag == "table-row":
                    rep = int(ch.attrib.get(f"{{{ns_table}}}number-rows-repeated", "1"))
                    # Riesige leere Wiederholungsblöcke begrenzen
                    rep = min(rep, 10)
                    for _ in range(rep):
                        raw_rows.append((is_hdr, ch))

        collect_rows(tbl, False)
        if not raw_rows:
            continue

        grid: list[list[str]] = []
        spans: list[tuple[int, int, int, int]] = []
        header_rows = 0
        in_leading_header = True
        max_cols = 0

        for r_idx, (is_hdr, tr) in enumerate(raw_rows):
            if in_leading_header and is_hdr:
                header_rows = r_idx + 1
            else:
                in_leading_header = False

            row_vals: list[str] = []
            c_idx = 0
            for ch in tr:
                tag = ch.tag.rsplit("}", 1)[-1]
                if tag == "covered-table-cell":
                    rep = min(int(ch.attrib.get(f"{{{ns_table}}}number-columns-repeated", "1")), 30)
                    row_vals.extend([""] * rep)
                    c_idx += rep
                elif tag == "table-cell":
                    rep = min(int(ch.attrib.get(f"{{{ns_table}}}number-columns-repeated", "1")), 30)
                    cs = max(1, int(ch.attrib.get(f"{{{ns_table}}}number-columns-spanned", "1")))
                    rs = max(1, int(ch.attrib.get(f"{{{ns_table}}}number-rows-spanned", "1")))
                    txt = _extract_odt_cell_text(ch, ns_text)
                    for _ in range(rep):
                        if rs > 1 or cs > 1:
                            spans.append((r_idx, c_idx, rs, cs))
                        row_vals.append(txt)
                        c_idx += 1

            max_cols = max(max_cols, len(row_vals))
            grid.append(row_vals)

        if not grid or max_cols == 0:
            continue

        grid = [r + [""] * (max_cols - len(r)) for r in grid]

        # Leere Schlusszeilen entfernen
        while len(grid) > 1 and all(not c.strip() for c in grid[-1]):
            grid.pop()

        spans = _normalize_spans(spans, len(grid), max_cols)
        if header_rows == 0:
            header_rows = 1
        for r, _c, rs, _cs in spans:
            if r == 0 and rs > header_rows:
                header_rows = min(4, rs)

        tables.append(
            DjotTableData(
                rows=grid,
                alignments=[ALIGN_DEFAULT] * max_cols,
                col_widths=[""] * max_cols,
                header_rows=min(header_rows, len(grid)),
                has_footer=False,
                caption="",
                spans=spans,
                force_typst=bool(spans) or header_rows >= 2,
            )
        )

    return tables


# ----------------------------------------------------------------------
# Tabellen-Widget mit Tab-Zeilenanhang & Strg+Enter
# ----------------------------------------------------------------------
class TableGridWidget(QTableWidget):
    """QTableWidget, das bei Tab in der letzten Zelle automatisch eine Zeile anhängt."""

    appendRowRequested = Signal()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mods = event.modifiers()

        if (mods & Qt.KeyboardModifier.ControlModifier) and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.appendRowRequested.emit()
            return

        if key == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ShiftModifier):
            if self.currentRow() == self.rowCount() - 1 and self.currentColumn() == self.columnCount() - 1:
                self.appendRowRequested.emit()
                self.setCurrentCell(self.rowCount() - 1, 0)
                return

        super().keyPressEvent(event)


# ----------------------------------------------------------------------
# Hauptdialog: Tabelleneditor
# ----------------------------------------------------------------------
class TableEditorDialog(QDialog):
    """Tabelleneditor für einfache Djot-Tabellen und erweiterte Typst-Tabellen (colspan/rowspan)."""

    def __init__(self, initial_data: DjotTableData | None = None, parent=None):
        super().__init__(parent)
        self._is_edit_mode = initial_data is not None
        self._data = initial_data or DjotTableData()
        self._alignments: list[str] = list(self._data.alignments)
        self._col_widths: list[str] = list(self._data.col_widths)
        self._spans: list[tuple[int, int, int, int]] = list(self._data.spans)
        self._updating = False

        self.setWindowTitle("Tabelle bearbeiten" if self._is_edit_mode else "Tabelle einfügen")
        self.resize(840, 620)

        self._build_ui()
        self._load_data_into_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(9)

        # --- Obere Steuerleiste: Größe + Import ---
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Zeilen:"))
        self.spin_rows = QSpinBox()
        self.spin_rows.setRange(1, 200)
        self.spin_rows.valueChanged.connect(self._on_dimensions_changed)
        top_row.addWidget(self.spin_rows)

        top_row.addWidget(QLabel("Spalten:"))
        self.spin_cols = QSpinBox()
        self.spin_cols.setRange(1, 30)
        self.spin_cols.valueChanged.connect(self._on_dimensions_changed)
        top_row.addWidget(self.spin_cols)

        btn_add_row = QPushButton("+ Zeile")
        btn_add_row.setToolTip("Neue Zeile anhängen (auch per Tab in letzter Zelle oder Strg+Enter)")
        btn_add_row.clicked.connect(self._append_row)
        btn_del_row = QPushButton("− Zeile")
        btn_del_row.setToolTip("Aktuelle Zeile entfernen")
        btn_del_row.clicked.connect(self._remove_current_row)

        btn_add_col = QPushButton("+ Spalte")
        btn_add_col.clicked.connect(self._append_col)
        btn_del_col = QPushButton("− Spalte")
        btn_del_col.setToolTip("Aktuelle Spalte entfernen")
        btn_del_col.clicked.connect(self._remove_current_col)

        btn_paste = QPushButton("Zwischenablage")
        btn_paste.setToolTip("Tabellen aus Word, Writer, Excel, Calc oder HTML (inkl. verbundener Zellen) einfügen")
        btn_paste.clicked.connect(self._paste_from_clipboard)

        btn_office = QPushButton("Aus .docx/.odt…")
        btn_office.setToolTip("Tabelle direkt aus einer Word- (.docx) oder LibreOffice-Datei (.odt) importieren")
        btn_office.clicked.connect(self._import_from_office_file)

        top_row.addSpacing(6)
        top_row.addWidget(btn_add_row)
        top_row.addWidget(btn_del_row)
        top_row.addWidget(btn_add_col)
        top_row.addWidget(btn_del_col)
        top_row.addStretch()
        top_row.addWidget(btn_paste)
        top_row.addWidget(btn_office)
        root.addLayout(top_row)

        # --- Spaltenausrichtung, Spaltenbreite & Zellen verbinden ---
        align_row = QHBoxLayout()
        self.lbl_align_col = QLabel("Spalte 1:")
        align_row.addWidget(self.lbl_align_col)

        self.btn_align_default = QPushButton("Std")
        self.btn_align_default.setToolTip("Standard-Ausrichtung")
        self.btn_align_left = QPushButton("←")
        self.btn_align_left.setToolTip("Linksbündig")
        self.btn_align_center = QPushButton("↔")
        self.btn_align_center.setToolTip("Zentriert")
        self.btn_align_right = QPushButton("→")
        self.btn_align_right.setToolTip("Rechtsbündig")

        for btn, mode in (
            (self.btn_align_default, ALIGN_DEFAULT),
            (self.btn_align_left, ALIGN_LEFT),
            (self.btn_align_center, ALIGN_CENTER),
            (self.btn_align_right, ALIGN_RIGHT),
        ):
            btn.setCheckable(True)
            btn.setMaximumWidth(44)
            btn.clicked.connect(lambda _chk, m=mode: self._set_current_col_alignment(m))
            align_row.addWidget(btn)

        align_row.addSpacing(8)
        align_row.addWidget(QLabel("Breite:"))
        self.width_edit = QLineEdit()
        self.width_edit.setPlaceholderText("auto / 2.2cm")
        self.width_edit.setToolTip("Optionale Typst-Spaltenbreite (z. B. 2.2cm, 30mm, 25% oder leer für flexibel)")
        self.width_edit.setMaximumWidth(95)
        self.width_edit.textEdited.connect(self._on_width_edited)
        align_row.addWidget(self.width_edit)

        align_row.addSpacing(12)
        self.btn_merge = QPushButton("Zellen verbinden")
        self.btn_merge.setToolTip("Markierte Zellen zu einer gemeinsamen Zelle (colspan/rowspan) verbinden")
        self.btn_merge.clicked.connect(self._merge_selected_cells)
        align_row.addWidget(self.btn_merge)

        self.btn_unmerge = QPushButton("Verbindung lösen")
        self.btn_unmerge.setToolTip("Zellverbindung an der aktuellen Auswahl wieder auflösen")
        self.btn_unmerge.clicked.connect(self._unmerge_selected_cells)
        align_row.addWidget(self.btn_unmerge)

        align_row.addStretch()
        root.addLayout(align_row)

        # --- Tabellen-Raster ---
        self.table = TableGridWidget()
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setAlternatingRowColors(True)
        self.table.itemChanged.connect(self._update_preview)
        self.table.currentCellChanged.connect(self._on_current_cell_changed)
        self.table.appendRowRequested.connect(self._append_row)
        root.addWidget(self.table, stretch=3)

        # --- Optionen: Kopfzeilen, Fußzeile, Format ---
        opt_row = QHBoxLayout()
        opt_row.addWidget(QLabel("Kopfzeilen:"))
        self.spin_header_rows = QSpinBox()
        self.spin_header_rows.setRange(0, 4)
        self.spin_header_rows.setToolTip("Anzahl der Kopfzeilen (≥ 2 erzeugt automatisch einen wiederholbaren Typst-Kopf)")
        self.spin_header_rows.valueChanged.connect(self._on_options_changed)
        opt_row.addWidget(self.spin_header_rows)

        opt_row.addSpacing(10)
        self.chk_footer = QCheckBox("Fuß-/Summenzeile (letzte Zeile fett)")
        self.chk_footer.toggled.connect(self._on_options_changed)
        opt_row.addWidget(self.chk_footer)

        opt_row.addSpacing(10)
        self.chk_force_typst = QCheckBox("Als Typst-Block ausgeben")
        self.chk_force_typst.setToolTip("Erzwingt Typst-Ausgabe (wird bei verbundenen Zellen / Mehrzeilenkopf automatisch aktiv)")
        self.chk_force_typst.toggled.connect(self._on_options_changed)
        opt_row.addWidget(self.chk_force_typst)

        opt_row.addStretch()
        self.lbl_mode = QLabel("Format: Djot")
        self.lbl_mode.setStyleSheet("color: #6B665C; font-size: 11px; font-weight: bold;")
        opt_row.addWidget(self.lbl_mode)
        root.addLayout(opt_row)

        cap_row = QHBoxLayout()
        cap_row.addWidget(QLabel("Beschriftung:"))
        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("Optionale Tabellenbeschriftung (z. B. Entwicklung der Betriebsarten)")
        self.caption_edit.textChanged.connect(self._update_preview)
        cap_row.addWidget(self.caption_edit, stretch=1)
        root.addLayout(cap_row)

        # --- Live-Vorschau ---
        prev_header = QHBoxLayout()
        lbl_prev = QLabel("Vorschau:")
        lbl_prev.setStyleSheet("font-weight: bold; color: #5C5850;")
        prev_header.addWidget(lbl_prev)
        prev_header.addStretch()
        hint = QLabel(r"Tipp: Markieren → Verbinden · \ = Zeilenumbruch in Zelle · Tab in letzter Zelle = neue Zeile")
        hint.setStyleSheet("color: #6B665C; font-size: 11px;")
        prev_header.addWidget(hint)
        root.addLayout(prev_header)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(125)
        mono = QFont("Consolas", 9)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.preview.setFont(mono)
        root.addWidget(self.preview, stretch=1)

        # --- Buttons unten ---
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Abbrechen")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Änderungen übernehmen" if self._is_edit_mode else "Tabelle einfügen")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        root.addLayout(btn_row)

    # ------------------------------------------------------------------
    # Daten laden & synchronisieren
    # ------------------------------------------------------------------
    def _load_data_into_ui(self):
        self._updating = True
        rows = self._data.rows or [["", ""]]
        row_count = len(rows)
        col_count = max(len(r) for r in rows)

        self._alignments = list(self._data.alignments[:col_count])
        while len(self._alignments) < col_count:
            self._alignments.append(ALIGN_DEFAULT)

        self._col_widths = list(self._data.col_widths[:col_count])
        while len(self._col_widths) < col_count:
            self._col_widths.append("")

        self._spans = _normalize_spans(self._data.spans, row_count, col_count)

        self.spin_rows.setValue(row_count)
        self.spin_cols.setValue(col_count)
        self.spin_header_rows.setValue(max(0, min(4, self._data.header_rows)))
        self.chk_footer.setChecked(self._data.has_footer)
        self.chk_force_typst.setChecked(self._data.force_typst)
        self.caption_edit.setText(self._data.caption)

        self.table.clearSpans()
        self.table.setRowCount(row_count)
        self.table.setColumnCount(col_count)
        for r in range(row_count):
            for c in range(col_count):
                val = rows[r][c] if c < len(rows[r]) else ""
                self.table.setItem(r, c, QTableWidgetItem(val))

        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self.table.setCurrentCell(0, 0)
        self._sync_col_controls(0)
        self._update_preview()

    def _apply_spans_to_widget(self):
        self.table.clearSpans()
        self._spans = _normalize_spans(self._spans, self.table.rowCount(), self.table.columnCount())
        for r, c, rs, cs in self._spans:
            self.table.setSpan(r, c, rs, cs)

    def _on_dimensions_changed(self):
        if self._updating:
            return
        new_rows = self.spin_rows.value()
        new_cols = self.spin_cols.value()

        self._updating = True
        self.table.setRowCount(new_rows)
        self.table.setColumnCount(new_cols)
        while len(self._alignments) < new_cols:
            self._alignments.append(ALIGN_DEFAULT)
        self._alignments = self._alignments[:new_cols]

        while len(self._col_widths) < new_cols:
            self._col_widths.append("")
        self._col_widths = self._col_widths[:new_cols]

        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._sync_col_controls(max(0, self.table.currentColumn()))
        self._update_preview()

    def _append_row(self):
        self.spin_rows.setValue(self.spin_rows.value() + 1)

    def _remove_current_row(self):
        if self.table.rowCount() <= 1:
            return
        row = self.table.currentRow()
        if row < 0:
            row = self.table.rowCount() - 1

        self._updating = True
        new_spans: list[tuple[int, int, int, int]] = []
        for r, c, rs, cs in self._spans:
            if r + rs <= row:
                new_spans.append((r, c, rs, cs))
            elif r > row:
                new_spans.append((r - 1, c, rs, cs))
            else:
                # Span schneidet die gelöschte Zeile
                if r == row and rs > 1:
                    src = self.table.item(r, c)
                    if src and src.text():
                        self.table.setItem(r + 1, c, QTableWidgetItem(src.text()))
                if rs - 1 > 1 or cs > 1:
                    new_spans.append((r, c, max(1, rs - 1), cs))

        self.table.clearSpans()
        self.table.removeRow(row)
        self._spans = new_spans
        self.spin_rows.setValue(self.table.rowCount())
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._update_preview()

    def _append_col(self):
        self.spin_cols.setValue(self.spin_cols.value() + 1)

    def _remove_current_col(self):
        if self.table.columnCount() <= 1:
            return
        col = self.table.currentColumn()
        if col < 0:
            col = self.table.columnCount() - 1

        self._updating = True
        new_spans: list[tuple[int, int, int, int]] = []
        for r, c, rs, cs in self._spans:
            if c + cs <= col:
                new_spans.append((r, c, rs, cs))
            elif c > col:
                new_spans.append((r, c - 1, rs, cs))
            else:
                if c == col and cs > 1:
                    src = self.table.item(r, c)
                    if src and src.text():
                        self.table.setItem(r, c + 1, QTableWidgetItem(src.text()))
                if rs > 1 or cs - 1 > 1:
                    new_spans.append((r, c, rs, max(1, cs - 1)))

        self.table.clearSpans()
        self.table.removeColumn(col)
        if 0 <= col < len(self._alignments):
            self._alignments.pop(col)
        if 0 <= col < len(self._col_widths):
            self._col_widths.pop(col)
        self._spans = new_spans
        self.spin_cols.setValue(self.table.columnCount())
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._sync_col_controls(max(0, self.table.currentColumn()))
        self._update_preview()

    # ------------------------------------------------------------------
    # Zellen verbinden & Verbindung lösen
    # ------------------------------------------------------------------
    def _merge_selected_cells(self):
        ranges = self.table.selectedRanges()
        if not ranges:
            QMessageBox.information(self, "Zellen verbinden", "Bitte markiere mindestens zwei Zellen im Raster.")
            return

        top = min(rg.topRow() for rg in ranges)
        bottom = max(rg.bottomRow() for rg in ranges)
        left = min(rg.leftColumn() for rg in ranges)
        right = max(rg.rightColumn() for rg in ranges)

        # Bestehende Spans einbeziehen, falls die Markierung sie berührt
        changed = True
        while changed:
            changed = False
            for r, c, rs, cs in self._spans:
                r2, c2 = r + rs - 1, c + cs - 1
                if not (r2 < top or r > bottom or c2 < left or c > right):
                    if r < top:
                        top = r
                        changed = True
                    if r2 > bottom:
                        bottom = r2
                        changed = True
                    if c < left:
                        left = c
                        changed = True
                    if c2 > right:
                        right = c2
                        changed = True

        rs = bottom - top + 1
        cs = right - left + 1
        if rs == 1 and cs == 1:
            QMessageBox.information(
                self, "Zellen verbinden", "Bitte markiere mindestens zwei benachbarte Zellen (Maus oder Umschalt+Pfeiltasten)."
            )
            return

        self._updating = True
        # Inhalte nicht-leerer Zellen im Bereich zusammenführen, damit nichts verloren geht
        parts: list[str] = []
        for rr in range(top, bottom + 1):
            for cc in range(left, right + 1):
                it = self.table.item(rr, cc)
                txt = it.text().strip() if it else ""
                if txt:
                    parts.append(txt)
                if (rr, cc) != (top, left) and it is not None:
                    it.setText("")

        merged_text = " ".join(parts)
        top_item = self.table.item(top, left)
        if top_item is None:
            top_item = QTableWidgetItem(merged_text)
            self.table.setItem(top, left, top_item)
        else:
            top_item.setText(merged_text)

        # Alle überlappenden alten Spans entfernen und neuen Span setzen
        self._spans = [
            (r, c, r_s, c_s)
            for r, c, r_s, c_s in self._spans
            if (r + r_s - 1 < top or r > bottom or c + c_s - 1 < left or c > right)
        ]
        self._spans.append((top, left, rs, cs))
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._update_preview()

    def _unmerge_selected_cells(self):
        ranges = self.table.selectedRanges()
        if ranges:
            top = min(rg.topRow() for rg in ranges)
            bottom = max(rg.bottomRow() for rg in ranges)
            left = min(rg.leftColumn() for rg in ranges)
            right = max(rg.rightColumn() for rg in ranges)
        else:
            r, c = self.table.currentRow(), self.table.currentColumn()
            if r < 0 or c < 0:
                return
            top = bottom = r
            left = right = c

        before = len(self._spans)
        self._spans = [
            (r, c, rs, cs)
            for r, c, rs, cs in self._spans
            if (r + rs - 1 < top or r > bottom or c + cs - 1 < left or c > right)
        ]
        if len(self._spans) == before:
            return

        self._updating = True
        self._apply_spans_to_widget()
        self._updating = False

        self._refresh_headers_and_styles()
        self._update_preview()

    # ------------------------------------------------------------------
    # Zwischenablage & .docx / .odt Import
    # ------------------------------------------------------------------
    def _paste_from_clipboard(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()

        # 1. HTML-Tabelle aus Word, LibreOffice Writer, Excel, Calc oder Browser bevorzugen
        if mime is not None and mime.hasHtml():
            parsed_html = parse_html_table(mime.html())
            if parsed_html is not None:
                self._data = parsed_html
                self._load_data_into_ui()
                return

        # 2. Fallback: Tab- oder Semikolon-getrennter Klartext
        raw = clipboard.text().strip()
        if not raw:
            QMessageBox.information(self, "Zwischenablage", "Die Zwischenablage enthält keine Tabellendaten.")
            return

        lines = [ln for ln in raw.splitlines() if ln.strip()]
        sep = "\t" if any("\t" in ln for ln in lines) else (";" if any(";" in ln for ln in lines) else None)
        if sep is None:
            parsed = [[ln.strip()] for ln in lines]
        else:
            parsed = [[cell.strip() for cell in ln.split(sep)] for ln in lines]

        col_count = max(len(r) for r in parsed)
        self._data = DjotTableData(
            rows=[r + [""] * (col_count - len(r)) for r in parsed],
            alignments=[ALIGN_DEFAULT] * col_count,
            col_widths=[""] * col_count,
            header_rows=1,
            has_footer=False,
            caption=self.caption_edit.text().strip(),
            spans=[],
            force_typst=False,
        )
        self._load_data_into_ui()

    def _import_from_office_file(self):
        file_str, _ = QFileDialog.getOpenFileName(
            self,
            "Tabelle aus Word oder LibreOffice importieren",
            "",
            "Word / LibreOffice (*.docx *.odt);;Word-Dokument (*.docx);;LibreOffice Writer (*.odt)",
        )
        if not file_str:
            return

        path = Path(file_str)
        try:
            ext = path.suffix.lower()
            if ext == ".docx":
                tables = extract_docx_tables(path)
            elif ext == ".odt":
                tables = extract_odt_tables(path)
            else:
                tables = []
        except Exception as exc:
            QMessageBox.warning(self, "Importfehler", f"Die Datei konnte nicht gelesen werden:\n{exc}")
            return

        if not tables:
            QMessageBox.information(self, "Keine Tabelle gefunden", f"In „{path.name}“ wurden keine Tabellen gefunden.")
            return

        chosen = tables[0]
        if len(tables) > 1:
            labels: list[str] = []
            for idx, tbl in enumerate(tables, start=1):
                r_cnt = len(tbl.rows)
                c_cnt = len(tbl.rows[0]) if tbl.rows else 0
                sample = " | ".join(c for c in tbl.rows[0] if c.strip())[:55]
                span_hint = f", {len(tbl.spans)} verbunden" if tbl.spans else ""
                labels.append(f"Tabelle {idx} ({r_cnt}×{c_cnt}{span_hint}): {sample or '…'}")

            pick, ok = QInputDialog.getItem(
                self, "Tabelle auswählen", f"Welche Tabelle aus „{path.name}“ soll geladen werden?", labels, 0, False
            )
            if not ok:
                return
            chosen = tables[labels.index(pick)]

        self._data = chosen
        self._load_data_into_ui()

    # ------------------------------------------------------------------
    # Spaltenausrichtung, Breite & visuelle Hervorhebung
    # ------------------------------------------------------------------
    def _on_current_cell_changed(self, _row: int, col: int, _prev_r: int, _prev_c: int):
        if col >= 0:
            self._sync_col_controls(col)

    def _sync_col_controls(self, col: int):
        if col < 0 or col >= len(self._alignments):
            return
        self.lbl_align_col.setText(f"Spalte {col + 1}:")
        cur = self._alignments[col]
        self.btn_align_default.setChecked(cur == ALIGN_DEFAULT)
        self.btn_align_left.setChecked(cur == ALIGN_LEFT)
        self.btn_align_center.setChecked(cur == ALIGN_CENTER)
        self.btn_align_right.setChecked(cur == ALIGN_RIGHT)

        self.width_edit.blockSignals(True)
        self.width_edit.setText(self._col_widths[col] if col < len(self._col_widths) else "")
        self.width_edit.blockSignals(False)

    def _set_current_col_alignment(self, mode: str):
        col = max(0, self.table.currentColumn())
        if col < len(self._alignments):
            self._alignments[col] = mode
        self._sync_col_controls(col)
        self._refresh_headers_and_styles()
        self._update_preview()

    def _on_width_edited(self, text: str):
        col = max(0, self.table.currentColumn())
        if col < len(self._col_widths):
            self._col_widths[col] = text.strip()
        self._refresh_headers_and_styles()
        self._update_preview()

    def _on_options_changed(self):
        if self._updating:
            return
        self._refresh_headers_and_styles()
        self._update_preview()

    def _refresh_headers_and_styles(self):
        self._updating = True
        cols = self.table.columnCount()
        rows = self.table.rowCount()
        header_rows = min(self.spin_header_rows.value(), rows)

        headers: list[str] = []
        for c in range(cols):
            w_txt = f" [{self._col_widths[c]}]" if c < len(self._col_widths) and self._col_widths[c] else ""
            headers.append(f"Spalte {c + 1}{ALIGN_SYMBOLS.get(self._alignments[c], '')}{w_txt}")
        self.table.setHorizontalHeaderLabels(headers)

        min_footer = header_rows + 1
        v_labels: list[str] = []
        for r in range(rows):
            if r < header_rows:
                v_labels.append("Kopf" if header_rows == 1 else f"Kopf {r + 1}")
            elif r == rows - 1 and self.chk_footer.isChecked() and rows >= min_footer:
                v_labels.append("Fuß")
            else:
                v_labels.append(str(r + 1))
        self.table.setVerticalHeaderLabels(v_labels)

        bold_font = QFont(self.table.font())
        bold_font.setBold(True)
        normal_font = QFont(self.table.font())
        normal_font.setBold(False)

        qt_align_map = {
            ALIGN_DEFAULT: Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            ALIGN_LEFT: Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            ALIGN_CENTER: Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            ALIGN_RIGHT: Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        }

        for r in range(rows):
            is_bold = (r < header_rows) or (r == rows - 1 and self.chk_footer.isChecked() and rows >= min_footer)
            for c in range(cols):
                item = self.table.item(r, c)
                if item is None:
                    item = QTableWidgetItem("")
                    self.table.setItem(r, c, item)
                item.setFont(bold_font if is_bold else normal_font)
                item.setTextAlignment(qt_align_map.get(self._alignments[c], qt_align_map[ALIGN_DEFAULT]))

        self._updating = False

    def collect_data(self) -> DjotTableData:
        rows: list[list[str]] = []
        for r in range(self.table.rowCount()):
            row_vals: list[str] = []
            for c in range(self.table.columnCount()):
                item = self.table.item(r, c)
                row_vals.append(item.text() if item else "")
            rows.append(row_vals)

        return DjotTableData(
            rows=rows,
            alignments=list(self._alignments),
            col_widths=list(self._col_widths),
            header_rows=self.spin_header_rows.value(),
            has_footer=self.chk_footer.isChecked(),
            caption=self.caption_edit.text().strip(),
            spans=_normalize_spans(self._spans, self.table.rowCount(), self.table.columnCount()),
            force_typst=self.chk_force_typst.isChecked(),
        )

    def get_djot(self) -> str:
        return render_djot_table(self.collect_data())

    def _update_preview(self):
        if self._updating:
            return
        data = self.collect_data()
        is_typst = needs_typst_table(data)

        # Ausrichtung bei Typst immer freischalten, bei reinem Djot nur mit Kopfzeile
        can_align = is_typst or data.header_rows > 0
        for btn in (self.btn_align_default, self.btn_align_left, self.btn_align_center, self.btn_align_right):
            btn.setEnabled(can_align)

        if is_typst:
            reasons: list[str] = []
            if data.spans:
                reasons.append("verbundene Zellen")
            if data.header_rows >= 2:
                reasons.append(f"{data.header_rows}-zeiliger Kopf")
            if any((w or "").strip() for w in data.col_widths):
                reasons.append("Spaltenbreiten")
            if not reasons and any(_cell_has_linebreak(c) for r in data.rows for c in r):
                reasons.append("Zell-Umbruch")
            detail = f" ({', '.join(reasons)})" if reasons else ""
            self.lbl_mode.setText(f"Format: Typst{detail}")
        else:
            self.lbl_mode.setText("Format: Djot")

        self.preview.setPlainText(render_djot_table(data))


if __name__ == "__main__":
    import sys

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    dlg = TableEditorDialog()
    if dlg.exec():
        print(dlg.get_djot())
