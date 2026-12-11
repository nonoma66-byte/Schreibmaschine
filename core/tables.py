"""
Reine Daten-, Parser-, Renderer- und Office/HTML-Importer-Schicht für Tabellen
in SchreibmaschinePY (ohne Qt-Abhängigkeiten).

Unterstützt:
- Einfache Djot-Tabellen (Pipe-Syntax + '^ Beschriftung')
- Erweiterte Typst-Tabellen (colspan, rowspan, mehrzeilige table.header,
  Spaltenbreiten, Zell-Umbrüche, optionale Pro-Tabelle-Stilüberschreibungen)
- Import aus HTML-Zwischenablage (Word, Writer, Excel, Calc, Browser)
- Direkt-Import aus .docx und .odt (reine Python-Standardbibliothek)
"""

from __future__ import annotations

import csv
import html as html_lib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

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
_TYPST_STROKE_W_RE = re.compile(r"^\d+(?:\.\d+)?(?:pt|mm|cm|em)$")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?$")

VALID_TABLE_BORDERS = ("booktabs", "horizontal", "grid", "none")
VALID_TABLE_ZEBRAS = ("none", "rows", "cols")
VALID_TABLE_DENSITIES = ("compact", "normal", "airy")
VALID_CAPTION_POSITIONS = ("top", "bottom")


@dataclass
class TableStyleOptions:
    """Optionale Pro-Tabelle-Überschreibungen für table_style.typ.

    Leere Strings / None bedeuten: Dokument-Standard aus Export-Dialog übernehmen.
    """

    border: str = ""  # "" | "booktabs" | "horizontal" | "grid" | "none"
    zebra: str = ""  # "" | "none" | "rows" | "cols"
    header_bg: str = ""  # "" | "none" | "#RRGGBB"
    zebra_bg: str = ""  # "" | "none" | "#RRGGBB"
    density: str = ""  # "" | "compact" | "normal" | "airy"
    stroke_width: str = ""  # "" | z. B. "0.5pt", "0.8pt"
    caption_pos: str = ""  # "" | "top" | "bottom"
    full_width: bool | None = None  # None | True | False

    def has_overrides(self) -> bool:
        return any(
            [
                self.border in VALID_TABLE_BORDERS,
                self.zebra in VALID_TABLE_ZEBRAS,
                bool(self.header_bg.strip()),
                bool(self.zebra_bg.strip()),
                self.density in VALID_TABLE_DENSITIES,
                bool(self.stroke_width.strip()),
                self.caption_pos in VALID_CAPTION_POSITIONS,
                self.full_width is not None,
            ]
        )

    def to_typst_args(self) -> list[str]:
        """Liefert bereinigte Typst-Schlüsselwortargumente für #with-table-style(...)."""
        args: list[str] = []
        if self.border in VALID_TABLE_BORDERS:
            args.append(f'border: "{self.border}"')
        if self.zebra in VALID_TABLE_ZEBRAS:
            args.append(f'zebra: "{self.zebra}"')
        hbg = self.header_bg.strip()
        if hbg == "none" or _HEX_COLOR_RE.match(hbg):
            args.append(f'header_bg: "{hbg}"')
        zbg = self.zebra_bg.strip()
        if zbg == "none" or _HEX_COLOR_RE.match(zbg):
            args.append(f'zebra_bg: "{zbg}"')
        if self.density in VALID_TABLE_DENSITIES:
            args.append(f'density: "{self.density}"')
        sw = self.stroke_width.strip().lower()
        if _TYPST_STROKE_W_RE.match(sw):
            args.append(f"stroke_width: {sw}")
        if self.caption_pos in VALID_CAPTION_POSITIONS:
            args.append(f'caption_pos: "{self.caption_pos}"')
        if self.full_width is not None:
            args.append(f"full_width: {'true' if self.full_width else 'false'}")
        return args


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
    style: TableStyleOptions = field(default_factory=TableStyleOptions)

    @property
    def has_header(self) -> bool:
        return self.header_rows > 0


# ----------------------------------------------------------------------
# Hilfsfunktionen für Spans, Breiten & Format-Entscheidung
# ----------------------------------------------------------------------
def normalize_spans(
    spans: list[tuple[int, int, int, int]], row_count: int, col_count: int
) -> list[tuple[int, int, int, int]]:
    """Bereinigt Spans auf gültige, nicht-überlappende Bereiche innerhalb des Rasters."""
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


def sanitize_spans_for_header(
    spans: list[tuple[int, int, int, int]], header_rows: int
) -> list[tuple[int, int, int, int]]:
    """Stellt sicher, dass kein Span in table.header über die Kopfzeilen-Grenze hinausragt.

    Typst bricht mit Fehler ab, wenn eine Zelle innerhalb von table.header(...) einen
    rowspan hat, der in die Datenzeilen hineinragt. Solche Spans werden sicher auf
    header_rows gekürzt (bzw. bei rs=1, cs=1 entfernt).
    """
    if header_rows <= 0:
        return list(spans)
    safe: list[tuple[int, int, int, int]] = []
    for r, c, rs, cs in spans:
        if r < header_rows < r + rs:
            rs = header_rows - r
        if rs > 1 or cs > 1:
            safe.append((r, c, rs, cs))
    return safe


def span_crosses_header_boundary(
    spans: list[tuple[int, int, int, int]], header_rows: int
) -> bool:
    """Prüft, ob mindestens ein Span die Grenze zwischen Kopf- und Datenzeilen kreuzt."""
    if header_rows <= 0:
        return False
    return any(r < header_rows < r + rs for r, _c, rs, _cs in spans)


def infer_safe_header_rows(
    header_rows: int, spans: list[tuple[int, int, int, int]], row_count: int, max_header: int = 4
) -> int:
    """Berechnet eine konsistente Kopfzeilen-Anzahl ohne Grenzüberschreitungen durch Spans."""
    if row_count <= 0:
        return 0
    hr = max(0, min(header_rows, row_count))
    if hr == 0:
        return 0
    # Solange ein Span im Kopfbereich über hr hinausragt, hr nachziehen (bis max_header)
    changed = True
    while changed:
        changed = False
        for r, _c, rs, _cs in spans:
            if r < hr < r + rs:
                target = r + rs
                if target <= min(max_header, row_count):
                    hr = target
                    changed = True
                else:
                    # Span ist größer als sinnvoller Kopf -> Kopf nicht erzwingen,
                    # render_typst_table kappt im Zweifel defensiv
                    break
    return hr


def is_valid_typst_width(raw: str) -> bool:
    """Prüft, ob eine Spaltenbreiten-Angabe gültiges Typst-Format besitzt."""
    w = (raw or "").strip().lower()
    if not w:
        return False
    if w == "auto":
        return True
    if _TYPST_WIDTH_RE.match(w):
        return True
    if re.match(r"^\d+(?:\.\d+)?$", w):
        return True
    return False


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
    if any(is_valid_typst_width(w) for w in data.col_widths):
        return True
    if data.style.has_overrides():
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
# Erlaubte gepaarte Inline-Auszeichnungen *fett* und _kursiv_ (ohne Leerzeichen direkt am Marker)
_PAIRED_STRONG_RE = re.compile(r"(?<!\\)(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")
_PAIRED_EMPH_RE = re.compile(r"(?<!\\)(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)")


def _escape_typst_line(line: str) -> str:
    """Escaped problematische Typst-Sonderzeichen defensiv, erhält aber echtes *fett* und _kursiv_.

    Schützt insbesondere:
    - #, $, @, <, >, [, ], `
    - // und /* (Typst-Kommentare, z. B. in URLs https://... oder Aktenzeichen)
    - ungepaarte * oder _ (z. B. Geburtsstern *1892, 5 * 3, datei_name_1)
    - Zeilenanfangs-Syntax (- , + , = )
    """
    if not line:
        return ""

    # 1. Gepaarte *...* und _..._ vorübergehend schützen, damit nur ungepaarte Marker escaped werden
    tokens: list[tuple[str, str]] = []

    def _stash_strong(m: re.Match) -> str:
        idx = len(tokens)
        tokens.append(("*", m.group(1)))
        return f"\x01ST{idx}\x01"

    def _stash_emph(m: re.Match) -> str:
        idx = len(tokens)
        tokens.append(("_", m.group(1)))
        return f"\x01EM{idx}\x01"

    masked = _PAIRED_STRONG_RE.sub(_stash_strong, line)
    masked = _PAIRED_EMPH_RE.sub(_stash_emph, masked)

    def _esc_plain(seg: str, at_line_start: bool) -> str:
        out: list[str] = []
        n = len(seg)
        i = 0
        while i < n:
            ch = seg[i]
            # Bereits escapte Backslash-Paare ("\\") unverändert übernehmen
            if ch == "\\" and i + 1 < n and seg[i + 1] == "\\":
                out.append("\\\\")
                i += 2
                continue
            # Typst-Kommentare // und /* entschärfen
            if ch == "/" and i + 1 < n and seg[i + 1] in ("/", "*"):
                out.append("\\/")
                i += 1
                continue
            if ch in "#$@<>[]`*_":
                out.append("\\" + ch)
            else:
                out.append(ch)
            i += 1

        res = "".join(out)
        # Zeilenanfangs-Syntax (- , + , = ) in Typst-Zellen entschärfen
        if at_line_start and re.match(r"^(?:[-+=](?:\s|$))", res):
            res = "\\" + res
        return res

    # Stashed-Blöcke wieder einsetzen und deren Innenleben ebenfalls sicher escapen
    # (inkl. Verschachtelung wie *_fett-kursiv_*)
    parts = re.split(r"(\x01(?:ST|EM)\d+\x01)", masked)
    rebuilt: list[str] = []
    first_nonempty = True
    for part in parts:
        if not part:
            continue
        m_tok = re.match(r"^\x01(?:ST|EM)(\d+)\x01$", part)
        if m_tok:
            marker, inner = tokens[int(m_tok.group(1))]
            inner_escaped = _escape_typst_line(inner) if marker == "*" else _esc_plain(inner, False)
            rebuilt.append(f"{marker}{inner_escaped}{marker}")
            first_nonempty = False
        else:
            rebuilt.append(_esc_plain(part, first_nonempty))
            first_nonempty = False

    return "".join(rebuilt)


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
    joined = "\\ ".join(cleaned_parts)

    if force_bold and joined and not _is_bold_cell(joined):
        joined = f"*{joined}*"
    return f"[{joined}]"


def _unformat_typst_content(inner: str) -> str:
    """Wandelt Typst-Zellinhalt wieder lesbar für das Editor-Raster um."""
    s = inner.strip()
    if not s:
        return ""
    # Literal-Backslashes schützen
    bs_ph = "\x00BS\x00"
    s = s.replace("\\\\", bs_ph)
    # Typst-Zeilenumbrüche ("\ " oder "\" am Zeilenende) in kompaktes "\ " wandeln
    s = re.sub(r"\\[ \t]*\n[ \t]*", r"\\ ", s)
    s = re.sub(r"\\[ \t]+", r"\\ ", s)
    # Escaped Typst-Sonderzeichen zurückwandeln (inkl. \/, \*, \_, \`, \-, \+, \=)
    s = re.sub(r"\\([#$@<>\[\]/`*_\-+=])", r"\1", s)
    # Normalen Whitespace glätten
    s = re.sub(r"[ \t]*\n[ \t]*", " ", s)
    s = s.replace(bs_ph, "\\\\")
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
    spans = normalize_spans(data.spans, row_count, col_count)
    # Typst-Schutz: kein Span in table.header darf über header_rows hinausragen
    spans = sanitize_spans_for_header(spans, header_rows)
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
    style_args = data.style.to_typst_args()
    has_style_wrap = bool(style_args)

    base_ind = "  " if has_style_wrap else ""
    ind = base_ind + ("    " if has_caption else "  ")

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
    if has_style_wrap:
        out.append(f"#with-table-style({', '.join(style_args)})[")
    if has_caption:
        out.append(f"{base_ind}#figure(")
        out.append(f"{base_ind}  kind: table,")
        out.append(f"{base_ind}  caption: {_format_typst_content(data.caption.strip())},")
        out.append(f"{base_ind}  table(")
        out.extend(tbl_lines)
        out.append(f"{base_ind}  ),")
        out.append(f"{base_ind})")
    else:
        out.append(f"{base_ind}#table(")
        out.extend(tbl_lines)
        out.append(f"{base_ind})")
    if has_style_wrap:
        out.append("]")
    out.append("```")
    return "\n".join(out) + "\n"


def render_djot_table(data: DjotTableData) -> str:
    """Rendert einfache Tabellen als Djot, komplexe Tabellen als Typst-Block."""
    if needs_typst_table(data):
        return render_typst_table(data)
    return _render_simple_djot_table(data)


# ----------------------------------------------------------------------
# HTML-Fallback-Renderer für Nicht-Typst-Exporte (HTML, ePub, ODT, LaTeX, ICML)
# ----------------------------------------------------------------------
_TYPST_FENCE_BLOCK_RE = re.compile(
    r"(^`{3,}\s*=typst\s*\n.*?\n`{3,}[ \t]*$)",
    re.MULTILINE | re.DOTALL,
)


def _format_html_cell_text(text: str, force_bold: bool = False) -> str:
    """Wandelt Zelltext (*fett*, _kursiv_, '\\'-Umbrüche) sicher in HTML-Inline-Markup um."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return ""

    bs_ph = "\x00BS\x00"
    raw = raw.replace("\\\\", bs_ph)
    parts = re.split(r"\n|\\[ \t]*", raw)

    def _fmt_inline(line: str) -> str:
        s = html_lib.escape(line.strip().replace(bs_ph, "\\"), quote=False)
        s = _PAIRED_STRONG_RE.sub(r"<strong>\1</strong>", s)
        s = _PAIRED_EMPH_RE.sub(r"<em>\1</em>", s)
        return s

    rendered = "<br>".join(_fmt_inline(p) for p in parts)
    if force_bold and rendered and not (rendered.startswith("<strong>") and rendered.endswith("</strong>")):
        rendered = f"<strong>{rendered}</strong>"
    return rendered


def render_html_table(data: DjotTableData) -> str:
    """Rendert eine DjotTableData als semantische HTML-Tabelle (inkl. colspan, rowspan, thead, tfoot)."""
    if not data.rows or not data.rows[0]:
        return ""

    row_count = len(data.rows)
    col_count = max(len(r) for r in data.rows)
    rows = [list(r) + [""] * (col_count - len(r)) for r in data.rows]

    alignments = list(data.alignments[:col_count])
    while len(alignments) < col_count:
        alignments.append(ALIGN_DEFAULT)

    header_rows = max(0, min(data.header_rows, row_count))
    spans = normalize_spans(data.spans, row_count, col_count)
    spans = sanitize_spans_for_header(spans, header_rows)
    span_map: dict[tuple[int, int], tuple[int, int]] = {(r, c): (rs, cs) for r, c, rs, cs in spans}

    covered: set[tuple[int, int]] = set()
    for r, c, rs, cs in spans:
        for rr in range(r, r + rs):
            for cc in range(c, c + cs):
                if (rr, cc) != (r, c):
                    covered.add((rr, cc))

    classes = ["sm-table"]
    if data.style.border in VALID_TABLE_BORDERS:
        classes.append(f"sm-border-{data.style.border}")
    if data.style.zebra in VALID_TABLE_ZEBRAS:
        classes.append(f"sm-zebra-{data.style.zebra}")
    if data.style.density in VALID_TABLE_DENSITIES:
        classes.append(f"sm-density-{data.style.density}")
    if data.style.caption_pos in VALID_CAPTION_POSITIONS:
        classes.append(f"sm-caption-{data.style.caption_pos}")
    if data.style.full_width is False:
        classes.append("sm-width-auto")

    table_styles: list[str] = []
    if data.style.header_bg.strip() and _HEX_COLOR_RE.match(data.style.header_bg.strip()):
        table_styles.append(f"--sm-tbl-header-bg:{data.style.header_bg.strip()}")
    if data.style.zebra_bg.strip() and _HEX_COLOR_RE.match(data.style.zebra_bg.strip()):
        table_styles.append(f"--sm-tbl-zebra-bg:{data.style.zebra_bg.strip()}")
    if data.style.stroke_width.strip() and _TYPST_STROKE_W_RE.match(data.style.stroke_width.strip().lower()):
        table_styles.append(f"--sm-tbl-stroke-w:{data.style.stroke_width.strip().lower()}")

    style_attr = f' style="{";".join(table_styles)}"' if table_styles else ""
    out: list[str] = [f'<table class="{" ".join(classes)}"{style_attr}>']

    if data.caption.strip():
        out.append(f"  <caption>{_format_html_cell_text(data.caption.strip())}</caption>")

    min_rows_for_footer = header_rows + 1
    use_footer = data.has_footer and row_count >= min_rows_for_footer

    def render_row(r: int, tag: str, force_bold: bool = False) -> str:
        cells: list[str] = []
        for c in range(col_count):
            if (r, c) in covered:
                continue
            rs, cs = span_map.get((r, c), (1, 1))
            attrs: list[str] = []
            if cs > 1:
                attrs.append(f'colspan="{cs}"')
            if rs > 1:
                attrs.append(f'rowspan="{rs}"')
            al = alignments[c]
            if al in (ALIGN_LEFT, ALIGN_CENTER, ALIGN_RIGHT):
                attrs.append(f'style="text-align:{al}"')
            attr_s = (" " + " ".join(attrs)) if attrs else ""
            cells.append(f"<{tag}{attr_s}>{_format_html_cell_text(rows[r][c], force_bold=force_bold)}</{tag}>")
        return "    <tr>" + "".join(cells) + "</tr>"

    if header_rows > 0:
        out.append("  <thead>")
        for r in range(header_rows):
            out.append(render_row(r, "th"))
        out.append("  </thead>")

    body_end = row_count - 1 if use_footer else row_count
    if body_end > header_rows:
        out.append("  <tbody>")
        for r in range(header_rows, body_end):
            out.append(render_row(r, "td"))
        out.append("  </tbody>")

    if use_footer:
        out.append("  <tfoot>")
        out.append(render_row(row_count - 1, "td", force_bold=True))
        out.append("  </tfoot>")

    out.append("</table>")
    return "\n".join(out)


def convert_typst_tables_for_fallback(djot_text: str) -> str:
    """Wandelt ```=typst-Tabellenblöcke für Nicht-Typst-Exporte in HTML-Fallback-Blöcke um.

    Nicht-Tabellen-Typst-Blöcke (z. B. #beitrag, #bildreihe, #umfluss) bleiben unverändert.
    """
    if "=typst" not in djot_text:
        return djot_text

    def _replace(match: re.Match) -> str:
        block = match.group(1)
        parsed = parse_typst_table(block)
        if parsed is None:
            return block
        html_tbl = render_html_table(parsed)
        if not html_tbl:
            return block
        return f"```=html\n<!-- sm-table-fallback -->\n{html_tbl}\n```"

    return _TYPST_FENCE_BLOCK_RE.sub(_replace, djot_text)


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
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end_c = text.find("*/", i + 2)
            i = n if end_c == -1 else end_c + 2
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
        if ch == "\\" and i + 1 < n:
            buf.append(ch)
            buf.append(src[i + 1])
            i += 2
            continue
        if depth_b == 0 and ch == "/" and i + 1 < n and src[i + 1] == "/":
            nl = src.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if depth_b == 0 and ch == "/" and i + 1 < n and src[i + 1] == "*":
            end_c = src.find("*/", i + 2)
            i = n if end_c == -1 else end_c + 2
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


def _strip_typst_quotes(val: str) -> str:
    v = val.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1].strip()
    return v


def _parse_with_table_style(body: str) -> TableStyleOptions:
    """Extrahiert optionale Pro-Tabelle-Stiloptionen aus #with-table-style(...)[...]."""
    style = TableStyleOptions()
    m = re.search(r"#?with-table-style\s*\(", body)
    if not m:
        return style
    p_open = m.end() - 1
    p_close = _find_matching(body, p_open, "(", ")")
    if p_close == -1:
        return style

    for arg in _split_top_level_args(body[p_open + 1 : p_close]):
        if ":" not in arg:
            continue
        k, v = arg.split(":", 1)
        k = k.strip()
        v_raw = v.strip()
        v_str = _strip_typst_quotes(v_raw)
        if k == "border" and v_str in VALID_TABLE_BORDERS:
            style.border = v_str
        elif k == "zebra" and v_str in VALID_TABLE_ZEBRAS:
            style.zebra = v_str
        elif k == "header_bg" and (v_str == "none" or _HEX_COLOR_RE.match(v_str)):
            style.header_bg = v_str
        elif k == "zebra_bg" and (v_str == "none" or _HEX_COLOR_RE.match(v_str)):
            style.zebra_bg = v_str
        elif k == "density" and v_str in VALID_TABLE_DENSITIES:
            style.density = v_str
        elif k == "stroke_width" and _TYPST_STROKE_W_RE.match(v_str.lower()):
            style.stroke_width = v_str.lower()
        elif k == "caption_pos" and v_str in VALID_CAPTION_POSITIONS:
            style.caption_pos = v_str
        elif k == "full_width":
            if v_str.lower() == "true":
                style.full_width = True
            elif v_str.lower() == "false":
                style.full_width = False
    return style


def parse_typst_table(block_text: str) -> DjotTableData | None:
    """Parst einen ```=typst-Tabellenblock (inkl. #with-table-style, #figure, table.header, colspan, rowspan)."""
    lines = block_text.strip().splitlines()
    if len(lines) < 3:
        return None
    if not re.match(r"^`{3,}\s*=typst\s*$", lines[0].strip()):
        return None
    if not re.match(r"^`{3,}\s*$", lines[-1].strip()):
        return None

    body = "\n".join(lines[1:-1]).strip()
    style = _parse_with_table_style(body)

    # Optionale Caption aus #figure(...) extrahieren
    caption = ""
    m_cap = re.search(r"\bcaption\s*:\s*\[", body)
    if m_cap:
        b_open = m_cap.end() - 1
        b_close = _find_matching(body, b_open, "[", "]")
        if b_close != -1:
            caption = _unformat_typst_content(body[b_open + 1 : b_close])

    # table(...) finden (nicht table.header / table.cell / with-table-style)
    m_tbl = re.search(r"(?<![A-Za-z0-9_.-])#?table\s*\(", body)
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
                    # "1fr" ist Standard-Breite (leer), explizites "auto" bleibt beim Roundtrip erhalten
                    col_widths = ["" if x == "1fr" else x for x in items]
                else:
                    col_count = 1
                    col_widths = ["" if v == "1fr" else v]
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
        spans=normalize_spans(spans, len(grid), col_count),
        force_typst=True,
        style=style,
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
# Import aus HTML- & Klartext-Zwischenablage (Word, Writer, Excel, Calc, Browser)
# ----------------------------------------------------------------------
_HTML_BR_SENTINEL = "\x02BR\x02"


def _css_has_bold(style_val: str) -> bool:
    s = style_val.lower().replace(" ", "")
    return "font-weight:bold" in s or bool(re.search(r"font-weight:[6-9]00", s))


def _css_has_italic(style_val: str) -> bool:
    s = style_val.lower().replace(" ", "")
    return "font-style:italic" in s or "font-style:oblique" in s


class _HtmlTableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_table = False
        self.table_depth = 0
        self.done = False
        self.in_thead = False
        self.in_tfoot = False
        self.in_caption = False
        self.skip_depth = 0
        self.caption_buf: list[str] = []

        self.in_row = False
        self.cur_row: list[dict] = []
        self.cur_row_in_thead = False
        self.cur_row_in_tfoot = False
        self.rows: list[tuple[bool, bool, list[dict]]] = []

        self.in_cell = False
        self.cur_cell: dict | None = None
        self.cell_parts: list[str] = []
        self.bold_depth = 0
        self.italic_depth = 0
        # Stack für Tags mit CSS-Fett/Kursiv (span, p, div, font)
        self._style_stack: list[tuple[str, bool, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        if self.done:
            return
        t = tag.lower()
        if t in ("style", "script"):
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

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
        elif t == "tfoot":
            self.in_tfoot = True
        elif t == "caption" and not self.in_cell:
            self.in_caption = True
        elif t == "tr":
            self.in_row = True
            self.cur_row = []
            self.cur_row_in_thead = self.in_thead
            self.cur_row_in_tfoot = self.in_tfoot
        elif t in ("td", "th") and self.in_row:
            self.in_cell = True
            self.cell_parts = []
            self.bold_depth = 0
            self.italic_depth = 0
            self._style_stack = []
            cs = max(1, int(attr_map["colspan"])) if attr_map.get("colspan", "").isdigit() else 1
            rs = max(1, int(attr_map["rowspan"])) if attr_map.get("rowspan", "").isdigit() else 1
            al = ALIGN_DEFAULT
            align_val = (attr_map.get("align") or "").lower()
            style_val = (attr_map.get("style") or "").lower()
            compact_style = style_val.replace(" ", "")
            if "center" in align_val or "text-align:center" in compact_style:
                al = ALIGN_CENTER
            elif "right" in align_val or "text-align:right" in compact_style:
                al = ALIGN_RIGHT
            elif "left" in align_val or "text-align:left" in compact_style:
                al = ALIGN_LEFT
            self.cur_cell = {"is_th": t == "th", "colspan": cs, "rowspan": rs, "align": al, "text": ""}
            # CSS-Fett/Kursiv direkt auf <td>
            if t == "td" and _css_has_bold(style_val):
                self.bold_depth += 1
                if self.bold_depth == 1:
                    self.cell_parts.append("*")
            if _css_has_italic(style_val):
                self.italic_depth += 1
                if self.italic_depth == 1:
                    self.cell_parts.append("_")
        elif self.in_cell:
            style_val = attr_map.get("style") or ""
            if t == "br":
                self.cell_parts.append(_HTML_BR_SENTINEL)
            elif t in ("p", "div"):
                if self.cell_parts and self.cell_parts[-1] != _HTML_BR_SENTINEL:
                    self.cell_parts.append(_HTML_BR_SENTINEL)
                cb = _css_has_bold(style_val)
                ci = _css_has_italic(style_val)
                self._style_stack.append((t, cb, ci))
                if cb:
                    self.bold_depth += 1
                    if self.bold_depth == 1:
                        self.cell_parts.append("*")
                if ci:
                    self.italic_depth += 1
                    if self.italic_depth == 1:
                        self.cell_parts.append("_")
            elif t in ("b", "strong"):
                self.bold_depth += 1
                if self.bold_depth == 1:
                    self.cell_parts.append("*")
            elif t in ("i", "em"):
                self.italic_depth += 1
                if self.italic_depth == 1:
                    self.cell_parts.append("_")
            elif t in ("span", "font"):
                cb = _css_has_bold(style_val)
                ci = _css_has_italic(style_val)
                self._style_stack.append((t, cb, ci))
                if cb:
                    self.bold_depth += 1
                    if self.bold_depth == 1:
                        self.cell_parts.append("*")
                if ci:
                    self.italic_depth += 1
                    if self.italic_depth == 1:
                        self.cell_parts.append("_")

    def handle_endtag(self, tag: str):
        if self.done:
            return
        t = tag.lower()
        if t in ("style", "script"):
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if self.skip_depth > 0:
            return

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
        elif t == "tfoot":
            self.in_tfoot = False
        elif t == "caption":
            self.in_caption = False
        elif t in ("td", "th") and self.in_cell and self.cur_cell is not None:
            if self.italic_depth > 0:
                self.cell_parts.append("_")
                self.italic_depth = 0
            if self.bold_depth > 0:
                self.cell_parts.append("*")
                self.bold_depth = 0
            self._style_stack.clear()
            raw = "".join(self.cell_parts)
            # Leere Marker bereinigen & NUR echte <br>/<p>-Umbrüche als "\ " darstellen
            raw = re.sub(r"\*\s*\*", "", raw)
            raw = re.sub(r"_\s*_", "", raw)
            lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.split(_HTML_BR_SENTINEL)]
            lines = [ln for ln in lines if ln]
            self.cur_cell["text"] = r"\ ".join(lines)
            self.cur_row.append(self.cur_cell)
            self.cur_cell = None
            self.in_cell = False
        elif t == "tr" and self.in_row:
            if self.cur_row:
                self.rows.append((self.cur_row_in_thead, self.cur_row_in_tfoot, self.cur_row))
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
            elif t in ("span", "font", "p", "div") and self._style_stack:
                # Passenden Eintrag vom Stack lösen
                for idx in range(len(self._style_stack) - 1, -1, -1):
                    st_tag, cb, ci = self._style_stack[idx]
                    if st_tag == t:
                        self._style_stack.pop(idx)
                        if ci and self.italic_depth > 0:
                            self.italic_depth -= 1
                            if self.italic_depth == 0:
                                self.cell_parts.append("_")
                        if cb and self.bold_depth > 0:
                            self.bold_depth -= 1
                            if self.bold_depth == 0:
                                self.cell_parts.append("*")
                        break

    def handle_data(self, data: str):
        if self.done or self.skip_depth > 0:
            return
        # In HTML sind rohe Zeilenumbrüche im Quelltext nur Leerzeichen, KEINE <br>-Umbrüche
        normalized = re.sub(r"[\r\n\t]+", " ", data.replace("\xa0", " "))
        if self.in_caption:
            self.caption_buf.append(normalized)
        elif self.in_cell:
            self.cell_parts.append(normalized)


def parse_html_table(html_text: str) -> DjotTableData | None:
    """Extrahiert die erste HTML-Tabelle aus der Zwischenablage inkl. colspan/rowspan."""
    if "<table" not in html_text.lower():
        return None
    parser = _HtmlTableParser()
    parser.feed(html_text)
    if not parser.rows:
        return None

    # Falls <tfoot> im HTML vor <tbody> stand, ans Tabellenende verschieben
    body_rows = [r for r in parser.rows if not r[1]]
    foot_rows = [r for r in parser.rows if r[1]]
    ordered_rows = body_rows + foot_rows
    has_tfoot = bool(foot_rows)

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

    for r_idx, (in_thead, _in_tfoot, cells) in enumerate(ordered_rows):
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

    norm_spans = normalize_spans(spans, len(grid), max_cols)
    if header_rows == 0:
        header_rows = 1
    header_rows = infer_safe_header_rows(header_rows, norm_spans, len(grid))

    alignments = []
    for c in range(max_cols):
        votes = col_aligns.get(c, [])
        alignments.append(max(set(votes), key=votes.count) if votes else ALIGN_DEFAULT)

    caption = re.sub(r"\s+", " ", "".join(parser.caption_buf)).strip()
    return DjotTableData(
        rows=grid,
        alignments=alignments,
        col_widths=[""] * max_cols,
        header_rows=min(header_rows, len(grid)),
        has_footer=has_tfoot,
        caption=caption,
        spans=norm_spans,
        force_typst=bool(norm_spans) or header_rows >= 2,
    )


def parse_delimited_table(raw_text: str, caption: str = "") -> DjotTableData | None:
    """Parst Tab- oder Semikolon-getrennten Klartext (inkl. CSV-Anführungszeichen)."""
    raw = raw_text.strip()
    if not raw:
        return None
    non_empty_lines = [ln for ln in raw.splitlines() if ln.strip()]
    if not non_empty_lines:
        return None

    sep = "\t" if any("\t" in ln for ln in non_empty_lines) else (";" if any(";" in ln for ln in non_empty_lines) else None)
    if sep is None:
        parsed = [[ln.strip()] for ln in non_empty_lines]
    else:
        reader = csv.reader(io.StringIO(raw), delimiter=sep)
        parsed = []
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            parsed.append([r"\ ".join(p.strip() for p in cell.splitlines() if p.strip()) for cell in row])
        if not parsed:
            return None

    col_count = max(len(r) for r in parsed)
    if col_count == 0:
        return None
    return DjotTableData(
        rows=[r + [""] * (col_count - len(r)) for r in parsed],
        alignments=[ALIGN_DEFAULT] * col_count,
        col_widths=[""] * col_count,
        header_rows=1,
        has_footer=False,
        caption=caption,
        spans=[],
        force_typst=False,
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
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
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
            seen_cols: set[int] = set()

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
                for cc in range(c_idx, c_idx + cs):
                    seen_cols.add(cc)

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

            # Nicht mehr vorhandene Spalten aus active_vmerge entfernen
            for stale_col in [cc for cc in active_vmerge if cc not in seen_cols]:
                active_vmerge.pop(stale_col, None)

            max_cols = max(max_cols, len(row_vals))
            grid.append(row_vals)

        if not grid or max_cols == 0:
            continue

        grid = [r + [""] * (max_cols - len(r)) for r in grid]
        spans = normalize_spans(
            [(r, c, rs, cs) for (r, c), (rs, cs) in spans_dict.items() if rs > 1 or cs > 1],
            len(grid),
            max_cols,
        )

        if header_rows == 0:
            header_rows = 1
        header_rows = infer_safe_header_rows(header_rows, spans, len(grid))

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
    # Sowohl <text:p> als auch <text:h> innerhalb von Tabellenzellen lesen
    for ch in cell:
        tag = ch.tag.rsplit("}", 1)[-1]
        if tag in ("p", "h"):
            for ln in _collect(ch).splitlines():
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
            row_children = [
                ch for ch in tr if ch.tag.rsplit("}", 1)[-1] in ("covered-table-cell", "table-cell")
            ]
            for pos_in_row, ch in enumerate(row_children):
                tag = ch.tag.rsplit("}", 1)[-1]
                is_last_in_row = pos_in_row == len(row_children) - 1
                raw_rep = int(ch.attrib.get(f"{{{ns_table}}}number-columns-repeated", "1"))
                if tag == "covered-table-cell":
                    rep = min(raw_rep, 30)
                    row_vals.extend([""] * rep)
                    c_idx += rep
                elif tag == "table-cell":
                    cs = max(1, int(ch.attrib.get(f"{{{ns_table}}}number-columns-spanned", "1")))
                    rs = max(1, int(ch.attrib.get(f"{{{ns_table}}}number-rows-spanned", "1")))
                    txt = _extract_odt_cell_text(ch, ns_text)
                    # Leere Wiederholungs-Füllzellen am Zeilenende (typisch für Calc/Writer) nicht aufblähen
                    if is_last_in_row and not txt and rs == 1 and cs == 1 and raw_rep > 1:
                        continue
                    rep = min(raw_rep, 30)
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

        # Span-Belegung berücksichtigen, damit belegte Zeilen/Spalten nicht abgeschnitten werden
        max_span_row = max((r + rs - 1 for r, _c, rs, _cs in spans), default=0)
        max_span_col = max((c + cs - 1 for _r, c, _rs, cs in spans), default=0)

        # Leere Schlusszeilen nur entfernen, wenn kein Span hineinragt
        while len(grid) > max(1, max_span_row + 1) and all(not c.strip() for c in grid[-1]):
            grid.pop()

        # Leere Schlussspalten nur entfernen, wenn kein Span hineinragt
        while max_cols > max(1, max_span_col + 1) and all(not row[-1].strip() for row in grid):
            for row in grid:
                row.pop()
            max_cols -= 1

        spans = normalize_spans(spans, len(grid), max_cols)
        if header_rows == 0:
            header_rows = 1
        header_rows = infer_safe_header_rows(header_rows, spans, len(grid))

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
