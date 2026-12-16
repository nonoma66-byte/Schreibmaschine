"""
Offline-SVG-Renderer für Daten-Diagramme (`core/chart_svg.py`, 100 % Python-Standardbibliothek).

Erzeugt reines SVG 1.1 ohne `<foreignObject>` — dadurch 100 % kompatibel mit:
- Typst (`usvg`-Renderer im PDF-Export),
- QtSvg (`PySide6.QtSvg.QSvgRenderer` für die Live-Vorschau im Dialog),
- HTML5 / ePub / DOCX / ODT.

Unterstützte Diagrammtypen:
- `saeulen` (vertikale Säulen, gruppiert & gestapelt)
- `balken` (horizontale Balken, gruppiert & gestapelt)
- `linie` (Linien- & optional Flächendiagramm)
- `kreis` (Kreis- & Donut-Diagramm)
- `streu` (numerisches XY-Streudiagramm)
- `zeitspanne` (horizontale Zeitbalken inkl. negativer Jahreszahlen & Gruppierung)

Importiert bewusst weder `PySide6` noch `plugins/*` (Verfassung Artikel 3 & 5).
"""

from __future__ import annotations

import hashlib
import html as html_lib
import math
from dataclasses import dataclass, field
from typing import Any

from core.chart_data import ChartTable, parse_column_numbers, parse_number

# -----------------------------------------------------------------------------
# 1. Konfiguration, Stil-Paletten & SW-Schraffuren
# -----------------------------------------------------------------------------
CHART_TYPE_LABELS: dict[str, str] = {
    "saeulen": "Säulen",
    "balken": "Balken",
    "linie": "Linie / Fläche",
    "kreis": "Kreis / Donut",
    "streu": "Streudiagramm (XY)",
    "zeitspanne": "Zeitspannen",
}

STYLE_ALIASES: dict[str, str] = {
    "print": "print",
    "druck": "print",
    "klassisch": "print",
    "sw": "print",
    "pastel": "pastel",
    "farbig": "pastel",
    "dezent": "pastel",
    "tech": "tech",
    "technik": "tech",
    "blueprint": "tech",
}

PATTERN_OPTIONS: tuple[tuple[str, str], ...] = (
    ("diag", "Schräg /"),
    ("rdiag", "Schräg \\"),
    ("horiz", "Horizontal —"),
    ("vert", "Vertikal |"),
    ("cross", "Kreuzschraffur ×"),
    ("dots", "Punktraster ·"),
    ("white", "Weiß (nur Kontur)"),
    ("gray", "Grau (flächig)"),
    ("black", "Schwarz (voll)"),
)

DEFAULT_HATCH_ORDER: tuple[str, ...] = (
    "diag",
    "rdiag",
    "horiz",
    "vert",
    "cross",
    "dots",
    "gray",
    "white",
    "black",
)

PATTERN_ALIASES: dict[str, str] = {
    "diag": "diag",
    "schraeg": "diag",
    "rdiag": "rdiag",
    "gegen": "rdiag",
    "horiz": "horiz",
    "horizontal": "horiz",
    "vert": "vert",
    "vertikal": "vert",
    "cross": "cross",
    "kreuz": "cross",
    "dots": "dots",
    "punkte": "dots",
    "punkt": "dots",
    "white": "white",
    "weiss": "white",
    "weiß": "white",
    "leer": "white",
    "gray": "gray",
    "grey": "gray",
    "grau": "gray",
    "black": "black",
    "schwarz": "black",
    "voll": "black",
    "solid": "black",
}


def normalize_pattern(key: str) -> str | None:
    return PATTERN_ALIASES.get((key or "").strip().lower())

CHART_STYLES: dict[str, dict[str, Any]] = {
    "print": {
        "bg": "#FFFFFF",
        "text": "#1A1A1A",
        "muted": "#555555",
        "axis": "#222222",
        "grid": "#DEDEDE",
        "zero_line": "#111111",
        "border": "#CCCCCC",
        "ref_line": "#2B2B2B",
        "minmax_max": "#111111",
        "minmax_min": "#444444",
        "minmax_bg": "#FFFFFF",
        "series_fills": ["#2E2E2E", "#707070", "#A6A6A6", "#4D4D4D", "#C8C8C8", "#8A8A8A"],
        "series_strokes": ["#111111", "#111111", "#111111", "#111111", "#111111", "#111111"],
        "line_dashes": ["", "7,3", "2,2", "8,3,2,3", "11,3", "4,2,1,2"],
        "font": "'Segoe UI', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif",
    },
    "pastel": {
        "bg": "#FAF8F3",
        "text": "#1E2D3B",
        "muted": "#5E5447",
        "axis": "#4A6073",
        "grid": "#E6E0D4",
        "zero_line": "#3D5A73",
        "border": "#D5CDBE",
        "ref_line": "#8C4A32",
        "minmax_max": "#2D5A3D",
        "minmax_min": "#9E3B33",
        "minmax_bg": "#FAF8F3",
        "series_fills": ["#4A6E8C", "#6B8E6E", "#C47D59", "#B89D5A", "#7E6B8F", "#8C7B6B"],
        "series_strokes": ["#334E66", "#4B694E", "#965838", "#8A733B", "#5B4A6B", "#665749"],
        "line_dashes": ["", "", "", "", "", ""],
        "font": "'Segoe UI', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif",
    },
    "tech": {
        "bg": "#F4F7FA",
        "text": "#102A43",
        "muted": "#486581",
        "axis": "#1F4E79",
        "grid": "#D9E2EC",
        "zero_line": "#102A43",
        "border": "#BCCCDC",
        "ref_line": "#B83227",
        "minmax_max": "#0B6E4F",
        "minmax_min": "#B83227",
        "minmax_bg": "#F4F7FA",
        "series_fills": ["#1F4E79", "#2F80A8", "#4EA8DE", "#3E6B89", "#6C8EAD", "#0F3D5E"],
        "series_strokes": ["#102A43", "#1D5B7A", "#2C73A1", "#284B63", "#496885", "#09253A"],
        "line_dashes": ["", "", "", "", "", ""],
        "font": "'Segoe UI', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif",
    },
}


def normalize_style(style: str) -> str:
    return STYLE_ALIASES.get((style or "").strip().lower(), "print")


@dataclass
class ChartOptions:
    """Einstellungen für den Offline-SVG-Chart-Renderer."""

    chart_type: str = "saeulen"
    style: str = "print"
    stacked: bool = False
    donut: bool = False
    area: bool = False
    hatch: bool = True
    patterns: list[str] = field(default_factory=list)
    show_values: bool = False
    show_minmax: bool = False
    show_mean: bool = False
    ref_line: float | None = None
    title: str = ""
    unit: str = ""
    source: str = ""
    width: int = 720
    height: int = 420

    def normalized_style(self) -> str:
        return normalize_style(self.style)

    def normalized_type(self) -> str:
        t = (self.chart_type or "saeulen").strip().lower()
        return t if t in CHART_TYPE_LABELS else "saeulen"


# -----------------------------------------------------------------------------
# 2. Helfer: Zahlenformatierung, Textbreiten, Achsen-Ticks & SW-Schraffuren
# -----------------------------------------------------------------------------
def _esc(text: object) -> str:
    return html_lib.escape(str(text), quote=True)


def _estimate_text_width(text: str, font_size: float = 11.5) -> float:
    scale = font_size / 12.0
    total = 0.0
    for ch in text:
        if ch in "ilI1.,:;|!'` ":
            total += 4.0
        elif ch in "MWmwÖÄÜ@#%&":
            total += 9.8
        elif ch.isupper():
            total += 8.0
        else:
            total += 6.7
    return total * scale


def _truncate_text(text: str, max_px: float, font_size: float = 11.5) -> str:
    if _estimate_text_width(text, font_size) <= max_px:
        return text
    out = text
    while len(out) > 2 and _estimate_text_width(out + "…", font_size) > max_px:
        out = out[:-1]
    return out.rstrip() + "…"


def _fmt_num(val: float, *, unit: str = "", max_decimals: int = 2) -> str:
    if abs(val) < 1e-12:
        val = 0.0
    if abs(val - round(val)) < 1e-9:
        iv = int(round(val))
        if abs(iv) >= 10000:
            s = f"{iv:,}".replace(",", ".")
        else:
            s = str(iv)
    else:
        s = f"{val:.{max_decimals}f}".rstrip("0").rstrip(".")
        if "." in s:
            int_part, dec_part = s.split(".", 1)
            sign = "-" if int_part.startswith("-") else ""
            digits = int_part.lstrip("-")
            if len(digits) >= 5:
                digits = f"{int(digits):,}".replace(",", ".")
            s = f"{sign}{digits},{dec_part}"
    if unit:
        if unit in ("%", "‰"):
            return f"{s}\u202f{unit}"
        return f"{s} {unit}"
    return s


def _fmt_year(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        iv = int(round(val))
        if iv < 0:
            return f"{abs(iv)} v. Chr."
        return str(iv)
    if val < 0:
        return f"{_fmt_num(abs(val))} v. Chr."
    return _fmt_num(val)


def nice_ticks(vmin: float, vmax: float, count: int = 5) -> list[float]:
    """Berechnet „schöne“ Achsenteilungen mit Schrittweiten `1 / 2 / 5 × 10ⁿ`."""
    count = max(2, int(count))
    if not (math.isfinite(vmin) and math.isfinite(vmax)):
        return [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    if vmin > vmax:
        vmin, vmax = vmax, vmin

    if abs(vmax - vmin) < 1e-12:
        if abs(vmin) < 1e-12:
            vmin, vmax = 0.0, 5.0
        elif vmin > 0:
            vmin, vmax = 0.0, vmax * 1.25
        else:
            vmin, vmax = vmin * 1.25, 0.0

    span = vmax - vmin
    raw_step = span / max(1, count - 1)
    mag = 10.0 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    if norm <= 1.0:
        nice_step = 1.0 * mag
    elif norm <= 2.0:
        nice_step = 2.0 * mag
    elif norm <= 5.0:
        nice_step = 5.0 * mag
    else:
        nice_step = 10.0 * mag

    tick_min = math.floor(vmin / nice_step + 1e-10) * nice_step
    tick_max = math.ceil(vmax / nice_step - 1e-10) * nice_step

    ticks: list[float] = []
    cur = tick_min
    guard = 0
    while cur <= tick_max + nice_step * 0.5 and guard < 40:
        val = 0.0 if abs(cur) < nice_step * 1e-9 else round(cur, 10)
        ticks.append(val)
        cur += nice_step
        guard += 1

    if len(ticks) < 2:
        ticks = [tick_min, tick_max if tick_max > tick_min else tick_min + nice_step]
    return ticks


def _build_hatch_defs(prefix: str) -> tuple[str, dict[str, str]]:
    """Erzeugt nahtlos periodische, QtSvg- & Typst-sichere SW-Muster (`patternUnits="userSpaceOnUse"`).

    Jede Kachel erfüllt mathematisch `f(x+W, y) = f(x, y)` und `f(x, y+H) = f(x, y)` ohne Versatz.
    """
    p_diag = f"ch_{prefix}_diag"
    p_rdiag = f"ch_{prefix}_rdiag"
    p_horiz = f"ch_{prefix}_horiz"
    p_vert = f"ch_{prefix}_vert"
    p_cross = f"ch_{prefix}_cross"
    p_dots = f"ch_{prefix}_dots"

    defs = f"""  <defs>
    <pattern id="{p_diag}" width="8" height="8" patternUnits="userSpaceOnUse">
      <rect width="8" height="8" fill="#FFFFFF"/>
      <path d="M-2,2 L2,-2 M-2,10 L10,-2 M6,10 L10,6" stroke="#1A1A1A" stroke-width="1.15" stroke-linecap="square"/>
    </pattern>
    <pattern id="{p_rdiag}" width="8" height="8" patternUnits="userSpaceOnUse">
      <rect width="8" height="8" fill="#FFFFFF"/>
      <path d="M-2,-2 L10,10 M-2,6 L2,10 M6,-2 L10,2" stroke="#1A1A1A" stroke-width="1.15" stroke-linecap="square"/>
    </pattern>
    <pattern id="{p_horiz}" width="8" height="5" patternUnits="userSpaceOnUse">
      <rect width="8" height="5" fill="#FFFFFF"/>
      <line x1="0" y1="2.5" x2="8" y2="2.5" stroke="#1A1A1A" stroke-width="1.05"/>
    </pattern>
    <pattern id="{p_vert}" width="5" height="8" patternUnits="userSpaceOnUse">
      <rect width="5" height="8" fill="#FFFFFF"/>
      <line x1="2.5" y1="0" x2="2.5" y2="8" stroke="#1A1A1A" stroke-width="1.05"/>
    </pattern>
    <pattern id="{p_cross}" width="8" height="8" patternUnits="userSpaceOnUse">
      <rect width="8" height="8" fill="#FFFFFF"/>
      <path d="M-2,2 L2,-2 M-2,10 L10,-2 M6,10 L10,6 M-2,-2 L10,10 M-2,6 L2,10 M6,-2 L10,2" stroke="#1A1A1A" stroke-width="0.95" stroke-linecap="square"/>
    </pattern>
    <pattern id="{p_dots}" width="6" height="6" patternUnits="userSpaceOnUse">
      <rect width="6" height="6" fill="#FFFFFF"/>
      <circle cx="1.5" cy="1.5" r="1.0" fill="#1A1A1A"/>
      <circle cx="4.5" cy="4.5" r="1.0" fill="#1A1A1A"/>
    </pattern>
  </defs>"""

    fill_map: dict[str, str] = {
        "diag": f"url(#{p_diag})",
        "rdiag": f"url(#{p_rdiag})",
        "horiz": f"url(#{p_horiz})",
        "vert": f"url(#{p_vert})",
        "cross": f"url(#{p_cross})",
        "dots": f"url(#{p_dots})",
        "white": "#FFFFFF",
        "gray": "#BDBDBD",
        "black": "#1A1A1A",
    }
    return defs, fill_map


def _resolve_hatch_fills(options: ChartOptions, fill_map: dict[str, str]) -> list[str]:
    """Löst `options.patterns` (oder die Standard-Vorauswahl) in SVG-`fill`-Werte auf."""
    resolved: list[str] = []
    for raw_k in options.patterns:
        nk = normalize_pattern(raw_k)
        if nk and nk in fill_map:
            resolved.append(fill_map[nk])
    if resolved:
        return resolved
    return [fill_map[k] for k in DEFAULT_HATCH_ORDER]


def render_pattern_swatch_svg(pattern_key: str, *, width: int = 36, height: int = 16) -> str:
    """Erzeugt eine kleine SVG-Vorschaukachel für ein SW-Muster (z. B. für Dialog-Icons)."""
    nk = normalize_pattern(pattern_key) or "diag"
    defs_xml, fill_map = _build_hatch_defs(f"sw_{nk}")
    fill = fill_map[nk]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        f"{defs_xml}\n"
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="1.5" '
        f'fill="{fill}" stroke="#1A1A1A" stroke-width="1.2"/>\n'
        f"</svg>"
    )


def _series_fill(idx: int, pal: dict[str, Any], *, use_hatch: bool, hatch_ids: list[str]) -> str:
    if use_hatch and hatch_ids:
        return hatch_ids[idx % len(hatch_ids)]
    fills = pal["series_fills"]
    return fills[idx % len(fills)]


def _series_stroke(idx: int, pal: dict[str, Any]) -> str:
    strokes = pal["series_strokes"]
    return strokes[idx % len(strokes)]


def _line_color(idx: int, pal: dict[str, Any], style_key: str) -> str:
    if style_key == "print":
        shades = ("#141414", "#444444", "#222222", "#666666", "#1A1A1A", "#525252")
        return shades[idx % len(shades)]
    return pal["series_fills"][idx % len(pal["series_fills"])]


def _draw_point_marker(
    cx: float,
    cy: float,
    idx: int,
    fill: str,
    stroke: str,
    *,
    radius: float = 4.0,
    style_key: str = "print",
) -> str:
    """Zeichnet im Druck-Stil unterscheidbare Punktformen (Kreis, Quadrat, Raute, Dreieck)."""
    shape = idx % 4 if style_key == "print" else 0
    if shape == 0:
        return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
    if shape == 1:
        r = radius * 0.92
        return (
            f'<rect x="{cx - r:.1f}" y="{cy - r:.1f}" width="{2 * r:.1f}" height="{2 * r:.1f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
        )
    if shape == 2:
        r = radius * 1.15
        pts = f"{cx:.1f},{cy - r:.1f} {cx + r:.1f},{cy:.1f} {cx:.1f},{cy + r:.1f} {cx - r:.1f},{cy:.1f}"
        return f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
    r = radius * 1.15
    pts = f"{cx:.1f},{cy - r:.1f} {cx + r:.1f},{cy + r * 0.85:.1f} {cx - r:.1f},{cy + r * 0.85:.1f}"
    return f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'


def _build_legend_svg(
    labels: list[str],
    x_start: float,
    y_top: float,
    max_width: float,
    pal: dict[str, Any],
    *,
    use_hatch: bool,
    hatch_ids: list[str],
    as_lines: bool = False,
    style_key: str = "print",
) -> tuple[str, float]:
    """Rendert eine mehrzeilige horizontale Legende und liefert `(svg_fragment, verbrauchte_hoehe)`."""
    if not labels:
        return "", 0.0

    parts: list[str] = []
    cx = x_start
    cy = y_top
    row_h = 18.0
    rows_used = 1
    font = pal["font"]

    for idx, raw_lbl in enumerate(labels):
        lbl = _truncate_text(raw_lbl or f"Serie {idx + 1}", 170.0, 11.0)
        item_w = 22.0 + _estimate_text_width(lbl, 11.0) + 14.0
        if cx > x_start and (cx + item_w) > (x_start + max_width):
            cx = x_start
            cy += row_h
            rows_used += 1

        if as_lines:
            col = _line_color(idx, pal, style_key)
            dash = pal["line_dashes"][idx % len(pal["line_dashes"])]
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
            parts.append(
                f'<line x1="{cx:.1f}" y1="{cy + 6:.1f}" x2="{cx + 16:.1f}" y2="{cy + 6:.1f}" '
                f'stroke="{col}" stroke-width="2.2"{dash_attr}/>'
            )
            parts.append(
                _draw_point_marker(cx + 8.0, cy + 6.0, idx, "#FFFFFF", col, radius=3.0, style_key=style_key)
            )
        else:
            fill = _series_fill(idx, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
            stroke = _series_stroke(idx, pal)
            parts.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="13" height="11" rx="1.5" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
            )

        parts.append(
            f'<text x="{cx + 18:.1f}" y="{cy + 9.5:.1f}" fill="{pal["text"]}" '
            f'font-family="{font}" font-size="11">{_esc(lbl)}</text>'
        )
        cx += item_w

    return "\n  ".join(parts), rows_used * row_h + 6.0


def _svg_wrapper(
    width: int,
    height: int,
    pal: dict[str, Any],
    defs_xml: str,
    body_parts: list[str],
) -> str:
    inner = "\n  ".join(p for p in body_parts if p)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        f"{defs_xml}\n"
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="3" '
        f'fill="{pal["bg"]}" stroke="{pal["border"]}" stroke-width="0.8"/>\n'
        f"  {inner}\n"
        f"</svg>"
    )


def _draw_header_and_footer(
    width: int,
    height: int,
    options: ChartOptions,
    pal: dict[str, Any],
    *,
    left_pad: float,
) -> tuple[list[str], float, float]:
    """Zeichnet optionalen Titel oben und optionale Quellenzeile unten."""
    parts: list[str] = []
    font = pal["font"]
    top_y = 20.0
    if options.title.strip():
        parts.append(
            f'<text x="{left_pad:.1f}" y="{top_y + 12:.1f}" fill="{pal["text"]}" '
            f'font-family="{font}" font-size="14.5" font-weight="600">{_esc(options.title.strip())}</text>'
        )
        top_y += 24.0

    bottom_reserved = 16.0
    if options.source.strip():
        src = options.source.strip()
        parts.append(
            f'<text x="{width - 18:.1f}" y="{height - 10:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="9.5" font-style="italic">'
            f"{_esc(src)}</text>"
        )
        bottom_reserved = 26.0
    return parts, top_y, bottom_reserved


def _draw_minmax_badge(
    x: float,
    y: float,
    label: str,
    color: str,
    pal: dict[str, Any],
    *,
    anchor: str = "middle",
    above: bool = True,
) -> str:
    """Zeichnet ein kompaktes, gut lesbares Min-/Max-Schildchen mit weißem Hintergrund."""
    font = pal["font"]
    tw = _estimate_text_width(label, 9.5) + 8.0
    bh = 15.0
    if anchor == "start":
        bx = x
        tx = x + 4.0
    elif anchor == "end":
        bx = x - tw
        tx = x - 4.0
    else:
        bx = x - tw / 2.0
        tx = x
    by = (y - bh - 5.0) if above else (y + 5.0)
    ty = by + 11.0
    return (
        f'<g>'
        f'<rect x="{bx:.1f}" y="{by:.1f}" width="{tw:.1f}" height="{bh:.1f}" rx="2.5" '
        f'fill="{pal["minmax_bg"]}" stroke="{color}" stroke-width="1.1"/>'
        f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" fill="{color}" '
        f'font-family="{font}" font-size="9.5" font-weight="700">{_esc(label)}</text>'
        f"</g>"
    )


# -----------------------------------------------------------------------------
# 3. Extraktion & Inspektion
# -----------------------------------------------------------------------------
def _extract_category_series(table: ChartTable) -> tuple[list[str], list[str], list[list[float | None]]]:
    """Liest `(kategorien, seriennamen, werte_pro_serie)` aus einer Standardtabelle."""
    if table.is_empty or table.col_count < 2:
        return [], [], []
    categories = [r[0] if r else "" for r in table.rows]
    series_names: list[str] = []
    series_values: list[list[float | None]] = []
    for c_idx in range(1, table.col_count):
        hdr = table.headers[c_idx] if c_idx < len(table.headers) else f"Serie {c_idx}"
        col_vals = parse_column_numbers(table.column_values(c_idx))
        if any(v is not None for v in col_vals):
            series_names.append(hdr or f"Serie {c_idx}")
            series_values.append(col_vals)
    return categories, series_names, series_values


def list_pattern_slots(table: ChartTable, options: ChartOptions) -> list[str]:
    """Liefert die sprechenden Namen aller Muster-Slots (Serien, Balken, Slices oder Gruppen)."""
    if table is None or table.is_empty:
        return []
    ctype = options.normalized_type()
    if ctype == "kreis":
        cats, _s_names, s_vals = _extract_category_series(table)
        if not cats or not s_vals:
            return []
        slots: list[str] = []
        for cat, val in zip(cats, s_vals[0]):
            if val is not None and val > 0:
                slots.append(cat or f"Segment {len(slots) + 1}")
        return slots
    if ctype == "zeitspanne":
        if table.col_count < 3:
            return []
        if table.col_count >= 4:
            groups: list[str] = []
            for g in table.column_values(3):
                gs = g.strip()
                if gs and gs not in groups:
                    groups.append(gs)
            if groups:
                return groups
        return [r[0].strip() or f"Eintrag {i + 1}" for i, r in enumerate(table.rows)]
    if ctype in ("saeulen", "balken"):
        cats, s_names, _s_vals = _extract_category_series(table)
        if len(s_names) > 1:
            return s_names
        # Bei genau 1 Serie darf jeder einzelne Balken ein eigenes Muster erhalten
        return [c or f"Balken {i + 1}" for i, c in enumerate(cats)]
    if ctype == "linie":
        _cats, s_names, _s_vals = _extract_category_series(table)
        return s_names
    return []


def inspect_chart(table: ChartTable, options: ChartOptions) -> tuple[str, str]:
    """Liefert `(Typ-Titel, Kurzbeschreibung)` für Kapseln, Hover-Tooltips und Dialog-Status."""
    ctype = options.normalized_type()
    label = CHART_TYPE_LABELS.get(ctype, "Daten-Diagramm")
    if table.is_empty:
        return label, "Keine Daten"

    if ctype == "zeitspanne":
        return label, f"{table.row_count} Einträge"
    if ctype == "streu":
        return label, f"{table.row_count} Punkte"
    if ctype == "kreis":
        sub = "Donut" if options.donut else "Kreis"
        return sub, f"{table.row_count} Kategorien"

    _cats, s_names, _s_vals = _extract_category_series(table)
    s_cnt = len(s_names)
    mode = ""
    if ctype in ("saeulen", "balken") and options.stacked and s_cnt > 1:
        mode = " · gestapelt"
    elif ctype == "linie" and options.area:
        mode = " · Fläche"
    return label, f"{table.row_count} Zeilen × {s_cnt} {'Serie' if s_cnt == 1 else 'Serien'}{mode}"


# -----------------------------------------------------------------------------
# 4. Einzelne Diagramm-Renderer
# -----------------------------------------------------------------------------
def _render_saeulen(
    table: ChartTable,
    options: ChartOptions,
    pal: dict[str, Any],
    style_key: str,
    use_hatch: bool,
    hatch_ids: list[str],
    defs_xml: str,
) -> tuple[str | None, list[str]]:
    warnings = list(table.warnings)
    cats, s_names, s_vals = _extract_category_series(table)
    if not cats or not s_vals:
        return None, warnings + ["Keine numerischen Datenspalten für das Säulendiagramm gefunden."]

    n_cats = len(cats)
    n_series = len(s_vals)
    stacked = options.stacked and n_series > 1
    unit = options.unit.strip() or table.detected_unit

    all_nums: list[float] = []
    if stacked:
        pos_totals: list[float] = []
        neg_totals: list[float] = []
        for i in range(n_cats):
            ps = sum(s_vals[s][i] for s in range(n_series) if s_vals[s][i] is not None and s_vals[s][i] > 0)
            ns = sum(s_vals[s][i] for s in range(n_series) if s_vals[s][i] is not None and s_vals[s][i] < 0)
            pos_totals.append(ps)
            neg_totals.append(ns)
            all_nums.extend(v for s in range(n_series) if (v := s_vals[s][i]) is not None)
        vmin = min(0.0, min(neg_totals))
        vmax = max(0.0, max(pos_totals))
    else:
        for sv in s_vals:
            all_nums.extend(v for v in sv if v is not None)
        vmin = min(0.0, min(all_nums))
        vmax = max(0.0, max(all_nums))

    if options.ref_line is not None:
        vmin = min(vmin, options.ref_line)
        vmax = max(vmax, options.ref_line)

    ticks = nice_ticks(vmin, vmax, count=5)
    y_min, y_max = ticks[0], ticks[-1]
    if y_max <= y_min:
        y_max = y_min + 1.0

    # Dynamische Ränder
    max_y_lbl_w = max(_estimate_text_width(_fmt_num(t), 10.5) for t in ticks)
    left_pad = max(56.0, min(110.0, max_y_lbl_w + 22.0))
    right_pad = 24.0
    if options.show_mean or options.ref_line is not None:
        right_pad = 62.0

    width = max(520, int(options.width))
    height = max(320, int(options.height))

    parts, top_y, bottom_reserved = _draw_header_and_footer(width, height, options, pal, left_pad=left_pad)
    if unit:
        parts.append(
            f'<text x="{left_pad - 6:.1f}" y="{top_y + 8:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{pal["font"]}" font-size="10">{_esc(unit)}</text>'
        )

    legend_h = 0.0
    if n_series > 1:
        leg_svg, legend_h = _build_legend_svg(
            s_names, left_pad, top_y, width - left_pad - right_pad, pal, use_hatch=use_hatch, hatch_ids=hatch_ids
        )
        parts.append(leg_svg)
        top_y += legend_h + 4.0
    else:
        top_y += 12.0

    if options.show_minmax or options.show_values:
        top_y += 14.0

    plot_w = max(140.0, width - left_pad - right_pad)
    slot_w = plot_w / max(1, n_cats)
    max_cat_w = max(_estimate_text_width(c, 10.5) for c in cats)
    rotate_x = max_cat_w > (slot_w - 6.0)
    x_label_space = 58.0 if rotate_x else 28.0
    bottom_y = height - bottom_reserved - x_label_space
    plot_h = max(100.0, bottom_y - top_y)

    def y_to_px(v: float) -> float:
        return top_y + (y_max - v) / (y_max - y_min) * plot_h

    zero_y = y_to_px(0.0)
    font = pal["font"]

    # Gitter & Y-Achse
    for t in ticks:
        ty = y_to_px(t)
        is_zero = abs(t) < 1e-9
        stroke = pal["zero_line"] if is_zero else pal["grid"]
        sw = "1.3" if is_zero else "0.8"
        parts.append(f'<line x1="{left_pad:.1f}" y1="{ty:.1f}" x2="{left_pad + plot_w:.1f}" y2="{ty:.1f}" stroke="{stroke}" stroke-width="{sw}"/>')
        parts.append(
            f'<text x="{left_pad - 8:.1f}" y="{ty + 3.8:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5">{_esc(_fmt_num(t))}</text>'
        )

    parts.append(f'<line x1="{left_pad:.1f}" y1="{top_y:.1f}" x2="{left_pad:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left_pad:.1f}" y1="{bottom_y:.1f}" x2="{left_pad + plot_w:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

    # Globales Min/Max (bei gestapelt: auf Kategorie-Summen; sonst auf Einzelwerten)
    min_target: tuple[int, int, float, float, float] | None = None
    max_target: tuple[int, int, float, float, float] | None = None
    g_min = min(all_nums)
    g_max = max(all_nums)

    # Säulen zeichnen
    group_w = slot_w * 0.72
    bar_gap = 2.0 if not stacked and n_series > 1 else 0.0
    bar_w = group_w if stacked else max(4.0, (group_w - bar_gap * (n_series - 1)) / n_series)
    label_parts: list[str] = []

    for i, cat in enumerate(cats):
        slot_x = left_pad + i * slot_w
        group_x = slot_x + (slot_w - group_w) / 2.0

        if stacked:
            pos_base = 0.0
            neg_base = 0.0
            for s in range(n_series):
                val = s_vals[s][i]
                if val is None or abs(val) < 1e-12:
                    continue
                if val >= 0:
                    y1 = y_to_px(pos_base + val)
                    y2 = y_to_px(pos_base)
                    pos_base += val
                else:
                    y1 = y_to_px(neg_base)
                    y2 = y_to_px(neg_base + val)
                    neg_base += val
                bh = max(1.0, abs(y2 - y1))
                fill = _series_fill(s, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
                stroke = _series_stroke(s, pal)
                parts.append(
                    f'<rect x="{group_x:.1f}" y="{min(y1, y2):.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
                )
            total_val = sum(v for s in range(n_series) if (v := s_vals[s][i]) is not None)
            top_px = y_to_px(pos_base if total_val >= 0 else neg_base)
            if options.show_values:
                ly = top_px - 4.0 if total_val >= 0 else top_px + 11.0
                label_parts.append(
                    f'<text x="{group_x + bar_w / 2:.1f}" y="{ly:.1f}" text-anchor="middle" '
                    f'fill="{pal["text"]}" font-family="{font}" font-size="9.5">{_esc(_fmt_num(total_val))}</text>'
                )
            if options.show_minmax:
                if min_target is None or total_val < min_target[2]:
                    min_target = (i, 0, total_val, group_x + bar_w / 2, top_px)
                if max_target is None or total_val > max_target[2]:
                    max_target = (i, 0, total_val, group_x + bar_w / 2, top_px)
        else:
            for s in range(n_series):
                val = s_vals[s][i]
                if val is None:
                    continue
                bx = group_x + s * (bar_w + bar_gap)
                vy = y_to_px(val)
                top_bar = min(vy, zero_y)
                bh = max(1.0, abs(zero_y - vy))
                fill_idx = i if (n_series == 1 and len(options.patterns) > 1) else s
                fill = _series_fill(fill_idx, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
                stroke = _series_stroke(s, pal)
                is_ext = options.show_minmax and (abs(val - g_max) < 1e-9 or abs(val - g_min) < 1e-9)
                sw = "2.1" if is_ext else "1"
                parts.append(
                    f'<rect x="{bx:.1f}" y="{top_bar:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
                )
                cx = bx + bar_w / 2.0
                if options.show_minmax:
                    if min_target is None and abs(val - g_min) < 1e-9:
                        min_target = (i, s, val, cx, vy)
                    if max_target is None and abs(val - g_max) < 1e-9:
                        max_target = (i, s, val, cx, vy)
                if options.show_values and not is_ext:
                    ly = vy - 4.0 if val >= 0 else vy + 11.0
                    label_parts.append(
                        f'<text x="{cx:.1f}" y="{ly:.1f}" text-anchor="middle" '
                        f'fill="{pal["text"]}" font-family="{font}" font-size="9.5">{_esc(_fmt_num(val))}</text>'
                    )

        # X-Achsen-Beschriftung
        lx = slot_x + slot_w / 2.0
        cat_txt = _truncate_text(cat, 95.0 if rotate_x else max(42.0, slot_w - 4.0), 10.5)
        if rotate_x:
            parts.append(
                f'<text x="{lx:.1f}" y="{bottom_y + 13:.1f}" text-anchor="end" '
                f'transform="rotate(-28 {lx:.1f} {bottom_y + 13:.1f})" '
                f'fill="{pal["text"]}" font-family="{font}" font-size="10">{_esc(cat_txt)}</text>'
            )
        else:
            parts.append(
                f'<text x="{lx:.1f}" y="{bottom_y + 16:.1f}" text-anchor="middle" '
                f'fill="{pal["text"]}" font-family="{font}" font-size="10.5">{_esc(cat_txt)}</text>'
            )

    # Mittelwert- & Referenzlinie
    ref_lines: list[tuple[float, str]] = []
    if options.show_mean and all_nums:
        mean_val = sum(all_nums) / len(all_nums)
        ref_lines.append((mean_val, f"Ø {_fmt_num(mean_val)}"))
    if options.ref_line is not None:
        ref_lines.append((options.ref_line, f"Ref: {_fmt_num(options.ref_line)}"))
    for rval, rlbl in ref_lines:
        if y_min <= rval <= y_max:
            ry = y_to_px(rval)
            parts.append(
                f'<line x1="{left_pad:.1f}" y1="{ry:.1f}" x2="{left_pad + plot_w:.1f}" y2="{ry:.1f}" '
                f'stroke="{pal["ref_line"]}" stroke-width="1.4" stroke-dasharray="5,3"/>'
            )
            parts.append(
                f'<text x="{left_pad + plot_w + 4:.1f}" y="{ry + 3.5:.1f}" fill="{pal["ref_line"]}" '
                f'font-family="{font}" font-size="9.5" font-weight="600">{_esc(rlbl)}</text>'
            )

    parts.extend(label_parts)

    # Min-/Max-Badges
    if options.show_minmax:
        if max_target is not None:
            _i, _s, val, cx, vy = max_target
            parts.append(f'<circle cx="{cx:.1f}" cy="{vy:.1f}" r="3.2" fill="{pal["minmax_max"]}"/>')
            parts.append(_draw_minmax_badge(cx, vy, f"Max: {_fmt_num(val)}", pal["minmax_max"], pal, above=val >= 0))
        if min_target is not None and (max_target is None or abs(min_target[2] - max_target[2]) > 1e-9):
            _i, _s, val, cx, vy = min_target
            parts.append(f'<circle cx="{cx:.1f}" cy="{vy:.1f}" r="3.2" fill="{pal["minmax_min"]}"/>')
            parts.append(_draw_minmax_badge(cx, vy, f"Min: {_fmt_num(val)}", pal["minmax_min"], pal, above=val >= 0))

    return _svg_wrapper(width, height, pal, defs_xml, parts), warnings


def _render_balken(
    table: ChartTable,
    options: ChartOptions,
    pal: dict[str, Any],
    style_key: str,
    use_hatch: bool,
    hatch_ids: list[str],
    defs_xml: str,
) -> tuple[str | None, list[str]]:
    warnings = list(table.warnings)
    cats, s_names, s_vals = _extract_category_series(table)
    if not cats or not s_vals:
        return None, warnings + ["Keine numerischen Datenspalten für das Balkendiagramm gefunden."]

    n_cats = len(cats)
    n_series = len(s_vals)
    stacked = options.stacked and n_series > 1
    unit = options.unit.strip() or table.detected_unit

    all_nums: list[float] = []
    if stacked:
        pos_totals: list[float] = []
        neg_totals: list[float] = []
        for i in range(n_cats):
            ps = sum(s_vals[s][i] for s in range(n_series) if s_vals[s][i] is not None and s_vals[s][i] > 0)
            ns = sum(s_vals[s][i] for s in range(n_series) if s_vals[s][i] is not None and s_vals[s][i] < 0)
            pos_totals.append(ps)
            neg_totals.append(ns)
            all_nums.extend(v for s in range(n_series) if (v := s_vals[s][i]) is not None)
        vmin = min(0.0, min(neg_totals))
        vmax = max(0.0, max(pos_totals))
    else:
        for sv in s_vals:
            all_nums.extend(v for v in sv if v is not None)
        vmin = min(0.0, min(all_nums))
        vmax = max(0.0, max(all_nums))

    if options.ref_line is not None:
        vmin = min(vmin, options.ref_line)
        vmax = max(vmax, options.ref_line)

    ticks = nice_ticks(vmin, vmax, count=5)
    x_min, x_max = ticks[0], ticks[-1]
    if x_max <= x_min:
        x_max = x_min + 1.0

    # Dynamische Höhe & linker Rand für lange Kategorien
    per_cat_h = 34 if stacked else max(30, 14 * n_series + 14)
    min_h = 110 + n_cats * per_cat_h
    width = max(540, int(options.width))
    height = max(int(options.height), min(1400, min_h))

    max_cat_px = max(_estimate_text_width(c, 11.0) for c in cats)
    left_pad = max(84.0, min(210.0, max_cat_px + 20.0))
    right_pad = 72.0 if (options.show_values or options.show_minmax) else 28.0

    parts, top_y, bottom_reserved = _draw_header_and_footer(width, height, options, pal, left_pad=18.0)

    if n_series > 1:
        leg_svg, legend_h = _build_legend_svg(
            s_names, left_pad, top_y, width - left_pad - right_pad, pal, use_hatch=use_hatch, hatch_ids=hatch_ids
        )
        parts.append(leg_svg)
        top_y += legend_h + 6.0
    else:
        top_y += 10.0

    bottom_y = height - bottom_reserved - 28.0
    plot_w = max(140.0, width - left_pad - right_pad)
    plot_h = max(80.0, bottom_y - top_y)
    font = pal["font"]

    def x_to_px(v: float) -> float:
        return left_pad + (v - x_min) / (x_max - x_min) * plot_w

    zero_x = x_to_px(0.0)

    # Vertikales Gitter & X-Achse
    for t in ticks:
        tx = x_to_px(t)
        is_zero = abs(t) < 1e-9
        stroke = pal["zero_line"] if is_zero else pal["grid"]
        sw = "1.3" if is_zero else "0.8"
        parts.append(f'<line x1="{tx:.1f}" y1="{top_y:.1f}" x2="{tx:.1f}" y2="{bottom_y:.1f}" stroke="{stroke}" stroke-width="{sw}"/>')
        parts.append(
            f'<text x="{tx:.1f}" y="{bottom_y + 15:.1f}" text-anchor="middle" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5">{_esc(_fmt_num(t))}</text>'
        )
    if unit:
        parts.append(
            f'<text x="{left_pad + plot_w:.1f}" y="{bottom_y + 15:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="9.5">{_esc(unit)}</text>'
        )

    parts.append(f'<line x1="{left_pad:.1f}" y1="{top_y:.1f}" x2="{left_pad:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left_pad:.1f}" y1="{bottom_y:.1f}" x2="{left_pad + plot_w:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

    slot_h = plot_h / max(1, n_cats)
    group_h = slot_h * 0.72
    bar_gap = 2.0 if not stacked and n_series > 1 else 0.0
    bar_h = group_h if stacked else max(5.0, (group_h - bar_gap * (n_series - 1)) / n_series)

    g_min, g_max = min(all_nums), max(all_nums)
    min_target: tuple[float, float, float] | None = None
    max_target: tuple[float, float, float] | None = None
    label_parts: list[str] = []

    for i, cat in enumerate(cats):
        slot_y = top_y + i * slot_h
        group_y = slot_y + (slot_h - group_h) / 2.0

        cat_txt = _truncate_text(cat, left_pad - 16.0, 11.0)
        parts.append(
            f'<text x="{left_pad - 8:.1f}" y="{slot_y + slot_h / 2 + 4:.1f}" text-anchor="end" '
            f'fill="{pal["text"]}" font-family="{font}" font-size="11">{_esc(cat_txt)}</text>'
        )

        if stacked:
            pos_base = 0.0
            neg_base = 0.0
            for s in range(n_series):
                val = s_vals[s][i]
                if val is None or abs(val) < 1e-12:
                    continue
                if val >= 0:
                    x1 = x_to_px(pos_base)
                    x2 = x_to_px(pos_base + val)
                    pos_base += val
                else:
                    x1 = x_to_px(neg_base + val)
                    x2 = x_to_px(neg_base)
                    neg_base += val
                bw = max(1.0, abs(x2 - x1))
                fill = _series_fill(s, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
                stroke = _series_stroke(s, pal)
                parts.append(
                    f'<rect x="{min(x1, x2):.1f}" y="{group_y:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
                )
            total_val = sum(v for s in range(n_series) if (v := s_vals[s][i]) is not None)
            end_x = x_to_px(pos_base if total_val >= 0 else neg_base)
            mid_y = group_y + bar_h / 2.0
            if options.show_values:
                label_parts.append(
                    f'<text x="{end_x + 5:.1f}" y="{mid_y + 3.5:.1f}" fill="{pal["text"]}" '
                    f'font-family="{font}" font-size="9.5">{_esc(_fmt_num(total_val))}</text>'
                )
            if options.show_minmax:
                if min_target is None or total_val < min_target[0]:
                    min_target = (total_val, end_x, mid_y)
                if max_target is None or total_val > max_target[0]:
                    max_target = (total_val, end_x, mid_y)
        else:
            for s in range(n_series):
                val = s_vals[s][i]
                if val is None:
                    continue
                by = group_y + s * (bar_h + bar_gap)
                vx = x_to_px(val)
                left_bar = min(vx, zero_x)
                bw = max(1.0, abs(vx - zero_x))
                fill_idx = i if (n_series == 1 and len(options.patterns) > 1) else s
                fill = _series_fill(fill_idx, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
                stroke = _series_stroke(s, pal)
                is_ext = options.show_minmax and (abs(val - g_max) < 1e-9 or abs(val - g_min) < 1e-9)
                parts.append(
                    f'<rect x="{left_bar:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="{"2.0" if is_ext else "1"}"/>'
                )
                mid_y = by + bar_h / 2.0
                if options.show_minmax:
                    if min_target is None and abs(val - g_min) < 1e-9:
                        min_target = (val, vx, mid_y)
                    if max_target is None and abs(val - g_max) < 1e-9:
                        max_target = (val, vx, mid_y)
                if options.show_values and not is_ext:
                    lx = vx + 5.0 if val >= 0 else vx - 5.0
                    anc = "start" if val >= 0 else "end"
                    label_parts.append(
                        f'<text x="{lx:.1f}" y="{mid_y + 3.5:.1f}" text-anchor="{anc}" '
                        f'fill="{pal["text"]}" font-family="{font}" font-size="9.5">{_esc(_fmt_num(val))}</text>'
                    )

    # Vertikale Mittelwert- / Referenzlinie
    ref_lines: list[tuple[float, str]] = []
    if options.show_mean and all_nums:
        mv = sum(all_nums) / len(all_nums)
        ref_lines.append((mv, f"Ø {_fmt_num(mv)}"))
    if options.ref_line is not None:
        ref_lines.append((options.ref_line, f"Ref: {_fmt_num(options.ref_line)}"))
    for rval, rlbl in ref_lines:
        if x_min <= rval <= x_max:
            rx = x_to_px(rval)
            parts.append(
                f'<line x1="{rx:.1f}" y1="{top_y:.1f}" x2="{rx:.1f}" y2="{bottom_y:.1f}" '
                f'stroke="{pal["ref_line"]}" stroke-width="1.4" stroke-dasharray="5,3"/>'
            )
            parts.append(
                f'<text x="{rx:.1f}" y="{top_y - 4:.1f}" text-anchor="middle" fill="{pal["ref_line"]}" '
                f'font-family="{font}" font-size="9.5" font-weight="600">{_esc(rlbl)}</text>'
            )

    parts.extend(label_parts)

    if options.show_minmax:
        if max_target is not None:
            val, vx, my = max_target
            parts.append(
                f'<text x="{vx + 5:.1f}" y="{my + 3.5:.1f}" fill="{pal["minmax_max"]}" '
                f'font-family="{font}" font-size="9.5" font-weight="700">Max: {_esc(_fmt_num(val))}</text>'
            )
        if min_target is not None and (max_target is None or abs(min_target[0] - max_target[0]) > 1e-9):
            val, vx, my = min_target
            parts.append(
                f'<text x="{vx + 5:.1f}" y="{my + 3.5:.1f}" fill="{pal["minmax_min"]}" '
                f'font-family="{font}" font-size="9.5" font-weight="700">Min: {_esc(_fmt_num(val))}</text>'
            )

    return _svg_wrapper(width, height, pal, defs_xml, parts), warnings


def _render_linie(
    table: ChartTable,
    options: ChartOptions,
    pal: dict[str, Any],
    style_key: str,
    use_hatch: bool,
    hatch_ids: list[str],
    defs_xml: str,
) -> tuple[str | None, list[str]]:
    warnings = list(table.warnings)
    cats, s_names, s_vals = _extract_category_series(table)
    if not cats or not s_vals:
        return None, warnings + ["Keine numerischen Datenspalten für das Liniendiagramm gefunden."]

    n_pts = len(cats)
    n_series = len(s_vals)
    unit = options.unit.strip() or table.detected_unit
    all_nums = [v for sv in s_vals for v in sv if v is not None]
    if not all_nums:
        return None, warnings + ["Keine gültigen Zahlenwerte für das Liniendiagramm vorhanden."]

    vmin = min(all_nums)
    vmax = max(all_nums)
    if options.area:
        vmin = min(0.0, vmin)
        vmax = max(0.0, vmax)
    if options.ref_line is not None:
        vmin = min(vmin, options.ref_line)
        vmax = max(vmax, options.ref_line)

    ticks = nice_ticks(vmin, vmax, count=5)
    y_min, y_max = ticks[0], ticks[-1]
    if y_max <= y_min:
        y_max = y_min + 1.0

    max_y_lbl_w = max(_estimate_text_width(_fmt_num(t), 10.5) for t in ticks)
    left_pad = max(56.0, min(110.0, max_y_lbl_w + 22.0))
    right_pad = 64.0 if (options.show_mean or options.ref_line is not None) else 26.0

    width = max(520, int(options.width))
    height = max(320, int(options.height))
    parts, top_y, bottom_reserved = _draw_header_and_footer(width, height, options, pal, left_pad=left_pad)
    if unit:
        parts.append(
            f'<text x="{left_pad - 6:.1f}" y="{top_y + 8:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{pal["font"]}" font-size="10">{_esc(unit)}</text>'
        )

    if n_series > 1:
        leg_svg, leg_h = _build_legend_svg(
            s_names,
            left_pad,
            top_y,
            width - left_pad - right_pad,
            pal,
            use_hatch=False,
            hatch_ids=[],
            as_lines=True,
            style_key=style_key,
        )
        parts.append(leg_svg)
        top_y += leg_h + 6.0
    else:
        top_y += 14.0

    if options.show_minmax:
        top_y += 14.0

    plot_w = max(140.0, width - left_pad - right_pad)
    step_x = plot_w / max(1, n_pts - 1) if n_pts > 1 else plot_w
    max_cat_w = max(_estimate_text_width(c, 10.5) for c in cats)
    rotate_x = n_pts > 1 and max_cat_w > (step_x - 6.0)
    x_label_space = 56.0 if rotate_x else 28.0
    bottom_y = height - bottom_reserved - x_label_space
    plot_h = max(100.0, bottom_y - top_y)
    font = pal["font"]

    def x_to_px(idx: int) -> float:
        if n_pts <= 1:
            return left_pad + plot_w / 2.0
        return left_pad + idx * step_x

    def y_to_px(v: float) -> float:
        return top_y + (y_max - v) / (y_max - y_min) * plot_h

    # Gitter & Achsen
    for t in ticks:
        ty = y_to_px(t)
        is_zero = abs(t) < 1e-9
        parts.append(
            f'<line x1="{left_pad:.1f}" y1="{ty:.1f}" x2="{left_pad + plot_w:.1f}" y2="{ty:.1f}" '
            f'stroke="{pal["zero_line"] if is_zero else pal["grid"]}" stroke-width="{"1.3" if is_zero else "0.8"}"/>'
        )
        parts.append(
            f'<text x="{left_pad - 8:.1f}" y="{ty + 3.8:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5">{_esc(_fmt_num(t))}</text>'
        )

    parts.append(f'<line x1="{left_pad:.1f}" y1="{top_y:.1f}" x2="{left_pad:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left_pad:.1f}" y1="{bottom_y:.1f}" x2="{left_pad + plot_w:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

    # X-Beschriftungen (bei sehr vielen Punkten sinnvoll ausdünnen)
    label_stride = max(1, int(math.ceil(n_pts / 16.0)))
    for i, cat in enumerate(cats):
        if i % label_stride != 0 and i != n_pts - 1:
            continue
        lx = x_to_px(i)
        parts.append(f'<line x1="{lx:.1f}" y1="{bottom_y:.1f}" x2="{lx:.1f}" y2="{bottom_y + 4:.1f}" stroke="{pal["axis"]}" stroke-width="1"/>')
        cat_txt = _truncate_text(cat, 90.0 if rotate_x else max(44.0, step_x * label_stride - 4.0), 10.5)
        if rotate_x:
            parts.append(
                f'<text x="{lx:.1f}" y="{bottom_y + 13:.1f}" text-anchor="end" '
                f'transform="rotate(-28 {lx:.1f} {bottom_y + 13:.1f})" '
                f'fill="{pal["text"]}" font-family="{font}" font-size="10">{_esc(cat_txt)}</text>'
            )
        else:
            parts.append(
                f'<text x="{lx:.1f}" y="{bottom_y + 16:.1f}" text-anchor="middle" '
                f'fill="{pal["text"]}" font-family="{font}" font-size="10.5">{_esc(cat_txt)}</text>'
            )

    base_y = y_to_px(0.0) if y_min <= 0.0 <= y_max else bottom_y
    g_min, g_max = min(all_nums), max(all_nums)
    min_pt: tuple[float, float, float] | None = None
    max_pt: tuple[float, float, float] | None = None

    for s in range(n_series):
        col = _line_color(s, pal, style_key)
        dash = pal["line_dashes"][s % len(pal["line_dashes"])]
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""

        # Zusammenhängende Segmente (Lücken bei None trennen)
        segments: list[list[tuple[float, float, float]]] = []
        cur_seg: list[tuple[float, float, float]] = []
        for i in range(n_pts):
            val = s_vals[s][i]
            if val is None:
                if cur_seg:
                    segments.append(cur_seg)
                    cur_seg = []
            else:
                cur_seg.append((x_to_px(i), y_to_px(val), val))
        if cur_seg:
            segments.append(cur_seg)

        for seg in segments:
            if options.area and len(seg) >= 2:
                area_pts = [f"{seg[0][0]:.1f},{base_y:.1f}"]
                area_pts.extend(f"{px:.1f},{py:.1f}" for px, py, _ in seg)
                area_pts.append(f"{seg[-1][0]:.1f},{base_y:.1f}")
                area_fill = _series_fill(s, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
                opacity = "0.35" if use_hatch else "0.20"
                parts.append(f'<polygon points="{" ".join(area_pts)}" fill="{area_fill}" fill-opacity="{opacity}" stroke="none"/>')

            if len(seg) >= 2:
                d_str = "M " + " L ".join(f"{px:.1f},{py:.1f}" for px, py, _ in seg)
                parts.append(f'<path d="{d_str}" fill="none" stroke="{col}" stroke-width="2.2"{dash_attr}/>')

            for px, py, val in seg:
                is_ext = options.show_minmax and (abs(val - g_max) < 1e-9 or abs(val - g_min) < 1e-9)
                parts.append(
                    _draw_point_marker(
                        px,
                        py,
                        s,
                        col if is_ext else pal["bg"],
                        col,
                        radius=4.6 if is_ext else 3.6,
                        style_key=style_key,
                    )
                )
                if options.show_minmax:
                    if min_pt is None and abs(val - g_min) < 1e-9:
                        min_pt = (val, px, py)
                    if max_pt is None and abs(val - g_max) < 1e-9:
                        max_pt = (val, px, py)
                if options.show_values and not is_ext:
                    parts.append(
                        f'<text x="{px:.1f}" y="{py - 8:.1f}" text-anchor="middle" '
                        f'fill="{pal["text"]}" font-family="{font}" font-size="9.5">{_esc(_fmt_num(val))}</text>'
                    )

    # Mittelwert- / Referenzlinie
    ref_lines: list[tuple[float, str]] = []
    if options.show_mean:
        mv = sum(all_nums) / len(all_nums)
        ref_lines.append((mv, f"Ø {_fmt_num(mv)}"))
    if options.ref_line is not None:
        ref_lines.append((options.ref_line, f"Ref: {_fmt_num(options.ref_line)}"))
    for rval, rlbl in ref_lines:
        if y_min <= rval <= y_max:
            ry = y_to_px(rval)
            parts.append(
                f'<line x1="{left_pad:.1f}" y1="{ry:.1f}" x2="{left_pad + plot_w:.1f}" y2="{ry:.1f}" '
                f'stroke="{pal["ref_line"]}" stroke-width="1.3" stroke-dasharray="5,3"/>'
            )
            parts.append(
                f'<text x="{left_pad + plot_w + 4:.1f}" y="{ry + 3.5:.1f}" fill="{pal["ref_line"]}" '
                f'font-family="{font}" font-size="9.5" font-weight="600">{_esc(rlbl)}</text>'
            )

    if options.show_minmax:
        if max_pt is not None:
            val, px, py = max_pt
            parts.append(_draw_minmax_badge(px, py, f"Max: {_fmt_num(val)}", pal["minmax_max"], pal, above=True))
        if min_pt is not None and (max_pt is None or abs(min_pt[0] - max_pt[0]) > 1e-9):
            val, px, py = min_pt
            parts.append(_draw_minmax_badge(px, py, f"Min: {_fmt_num(val)}", pal["minmax_min"], pal, above=False))

    return _svg_wrapper(width, height, pal, defs_xml, parts), warnings


def _render_kreis(
    table: ChartTable,
    options: ChartOptions,
    pal: dict[str, Any],
    style_key: str,
    use_hatch: bool,
    hatch_ids: list[str],
    defs_xml: str,
) -> tuple[str | None, list[str]]:
    warnings = list(table.warnings)
    cats, _s_names, s_vals = _extract_category_series(table)
    if not cats or not s_vals:
        return None, warnings + ["Keine numerischen Werte für das Kreis-/Donut-Diagramm gefunden."]

    raw_vals = s_vals[0]
    items: list[tuple[str, float]] = []
    skipped_neg = 0
    for cat, val in zip(cats, raw_vals):
        if val is None or abs(val) < 1e-12:
            continue
        if val < 0:
            skipped_neg += 1
            continue
        items.append((cat or f"Teil {len(items) + 1}", val))

    if skipped_neg:
        warnings.append(f"{skipped_neg} negative Werte wurden im Kreisdiagramm ignoriert.")
    if not items:
        return None, warnings + ["Für ein Kreis-/Donut-Diagramm werden positive Zahlenwerte benötigt."]

    total = sum(v for _, v in items)
    unit = options.unit.strip() or table.detected_unit
    width = max(520, int(options.width))
    height = max(340, int(options.height), 90 + len(items) * 22)

    parts, top_y, bottom_reserved = _draw_header_and_footer(width, height, options, pal, left_pad=22.0)
    avail_h = max(140.0, height - top_y - bottom_reserved - 12.0)

    # Kreis links, Legende rechts
    cx = width * 0.34
    cy = top_y + avail_h / 2.0
    radius = min(avail_h * 0.44, width * 0.25)
    inner_r = radius * 0.54 if options.donut else 0.0
    font = pal["font"]

    v_min = min(v for _, v in items)
    v_max = max(v for _, v in items)

    angle = -math.pi / 2.0
    for idx, (cat, val) in enumerate(items):
        frac = val / total
        sweep = frac * 2.0 * math.pi
        fill = _series_fill(idx, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
        stroke = _series_stroke(idx, pal)
        is_ext = options.show_minmax and (abs(val - v_max) < 1e-9 or abs(val - v_min) < 1e-9)
        sw = "2.2" if is_ext else "1.1"

        if len(items) == 1 or frac >= 0.999999:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
            if options.donut:
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{inner_r:.1f}" fill="{pal["bg"]}" stroke="{stroke}" stroke-width="1"/>')
        else:
            a1 = angle
            a2 = angle + sweep
            large = 1 if sweep > math.pi else 0
            x1 = cx + radius * math.cos(a1)
            y1 = cy + radius * math.sin(a1)
            x2 = cx + radius * math.cos(a2)
            y2 = cy + radius * math.sin(a2)
            if options.donut:
                ix2 = cx + inner_r * math.cos(a2)
                iy2 = cy + inner_r * math.sin(a2)
                ix1 = cx + inner_r * math.cos(a1)
                iy1 = cy + inner_r * math.sin(a1)
                d = (
                    f"M {x1:.2f},{y1:.2f} "
                    f"A {radius:.2f},{radius:.2f} 0 {large} 1 {x2:.2f},{y2:.2f} "
                    f"L {ix2:.2f},{iy2:.2f} "
                    f"A {inner_r:.2f},{inner_r:.2f} 0 {large} 0 {ix1:.2f},{iy1:.2f} Z"
                )
            else:
                d = (
                    f"M {cx:.2f},{cy:.2f} L {x1:.2f},{y1:.2f} "
                    f"A {radius:.2f},{radius:.2f} 0 {large} 1 {x2:.2f},{y2:.2f} Z"
                )
            parts.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

        # Prozent-Label außen am Segment bei show_values (für Segmente >= 5 %)
        mid_a = angle + sweep / 2.0
        if (options.show_values and frac >= 0.05) or is_ext:
            lbl_r = radius + 14.0
            lx = cx + lbl_r * math.cos(mid_a)
            ly = cy + lbl_r * math.sin(mid_a)
            anc = "start" if math.cos(mid_a) >= 0 else "end"
            pct_str = f"{_fmt_num(frac * 100.0, max_decimals=1)} %"
            if is_ext:
                tag = "Max" if abs(val - v_max) < 1e-9 else "Min"
                lbl_txt = f"{tag}: {pct_str}"
                col = pal["minmax_max"] if tag == "Max" else pal["minmax_min"]
                parts.append(
                    f'<text x="{lx:.1f}" y="{ly + 3.5:.1f}" text-anchor="{anc}" '
                    f'fill="{col}" font-family="{font}" font-size="9.5" font-weight="700">{_esc(lbl_txt)}</text>'
                )
            else:
                parts.append(
                    f'<text x="{lx:.1f}" y="{ly + 3.5:.1f}" text-anchor="{anc}" '
                    f'fill="{pal["text"]}" font-family="{font}" font-size="9.5">{_esc(pct_str)}</text>'
                )

        angle += sweep

    if options.donut:
        parts.append(
            f'<text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle" fill="{pal["muted"]}" '
            f'font-family="{font}" font-size="10">Gesamt</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{cy + 14:.1f}" text-anchor="middle" fill="{pal["text"]}" '
            f'font-family="{font}" font-size="13.5" font-weight="700">{_esc(_fmt_num(total, unit=unit))}</text>'
        )

    # Legende rechts
    leg_x = width * 0.64
    leg_max_w = max(130.0, width - leg_x - 20.0)
    row_h = 22.0
    leg_y = max(top_y + 8.0, cy - (len(items) * row_h) / 2.0)
    for idx, (cat, val) in enumerate(items):
        ry = leg_y + idx * row_h
        fill = _series_fill(idx, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
        stroke = _series_stroke(idx, pal)
        pct = f"{_fmt_num(val / total * 100.0, max_decimals=1)} %"
        detail = f"{_fmt_num(val, unit=unit)} ({pct})" if options.show_values else pct
        cat_short = _truncate_text(cat, leg_max_w - _estimate_text_width(detail, 10.0) - 28.0, 11.0)
        parts.append(
            f'<rect x="{leg_x:.1f}" y="{ry:.1f}" width="13" height="12" rx="1.5" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{leg_x + 19:.1f}" y="{ry + 10:.1f}" fill="{pal["text"]}" '
            f'font-family="{font}" font-size="11">{_esc(cat_short)}</text>'
        )
        parts.append(
            f'<text x="{width - 20:.1f}" y="{ry + 10:.1f}" text-anchor="end" fill="{pal["muted"]}" '
            f'font-family="{font}" font-size="10">{_esc(detail)}</text>'
        )

    return _svg_wrapper(width, height, pal, defs_xml, parts), warnings


def _render_streu(
    table: ChartTable,
    options: ChartOptions,
    pal: dict[str, Any],
    style_key: str,
    defs_xml: str,
) -> tuple[str | None, list[str]]:
    warnings = list(table.warnings)
    if table.is_empty or table.col_count < 2:
        return None, warnings + ["Für ein Streudiagramm werden mindestens zwei Spalten (X; Y) benötigt."]

    xs = parse_column_numbers(table.column_values(0))
    ys = parse_column_numbers(table.column_values(1))
    labels = table.column_values(2) if table.col_count >= 3 else [""] * len(xs)

    pts: list[tuple[float, float, str]] = []
    for x, y, lbl in zip(xs, ys, labels):
        if x is not None and y is not None:
            pts.append((x, y, lbl.strip()))

    if not pts:
        return None, warnings + ["Keine gültigen numerischen X/Y-Paare gefunden."]

    x_vals = [p[0] for p in pts]
    y_vals = [p[1] for p in pts]
    y_min_raw, y_max_raw = min(y_vals), max(y_vals)
    if options.ref_line is not None:
        y_min_raw = min(y_min_raw, options.ref_line)
        y_max_raw = max(y_max_raw, options.ref_line)

    x_ticks = nice_ticks(min(x_vals), max(x_vals), count=5)
    y_ticks = nice_ticks(y_min_raw, y_max_raw, count=5)
    x_min, x_max = x_ticks[0], x_ticks[-1]
    y_min, y_max = y_ticks[0], y_ticks[-1]

    max_y_w = max(_estimate_text_width(_fmt_num(t), 10.5) for t in y_ticks)
    left_pad = max(58.0, min(110.0, max_y_w + 22.0))
    right_pad = 62.0 if (options.show_mean or options.ref_line is not None) else 28.0
    width = max(520, int(options.width))
    height = max(340, int(options.height))

    parts, top_y, bottom_reserved = _draw_header_and_footer(width, height, options, pal, left_pad=left_pad)
    top_y += 18.0 if options.show_minmax else 10.0
    bottom_y = height - bottom_reserved - 42.0
    plot_w = max(140.0, width - left_pad - right_pad)
    plot_h = max(100.0, bottom_y - top_y)
    font = pal["font"]

    def x_to_px(v: float) -> float:
        return left_pad + (v - x_min) / max(1e-9, x_max - x_min) * plot_w

    def y_to_px(v: float) -> float:
        return top_y + (y_max - v) / max(1e-9, y_max - y_min) * plot_h

    # Gitter & Achsen
    for t in y_ticks:
        ty = y_to_px(t)
        is_zero = abs(t) < 1e-9
        parts.append(
            f'<line x1="{left_pad:.1f}" y1="{ty:.1f}" x2="{left_pad + plot_w:.1f}" y2="{ty:.1f}" '
            f'stroke="{pal["zero_line"] if is_zero else pal["grid"]}" stroke-width="{"1.2" if is_zero else "0.8"}"/>'
        )
        parts.append(
            f'<text x="{left_pad - 8:.1f}" y="{ty + 3.8:.1f}" text-anchor="end" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5">{_esc(_fmt_num(t))}</text>'
        )

    for t in x_ticks:
        tx = x_to_px(t)
        is_zero = abs(t) < 1e-9
        parts.append(
            f'<line x1="{tx:.1f}" y1="{top_y:.1f}" x2="{tx:.1f}" y2="{bottom_y:.1f}" '
            f'stroke="{pal["zero_line"] if is_zero else pal["grid"]}" stroke-width="{"1.2" if is_zero else "0.8"}"/>'
        )
        parts.append(
            f'<text x="{tx:.1f}" y="{bottom_y + 15:.1f}" text-anchor="middle" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5">{_esc(_fmt_num(t))}</text>'
        )

    parts.append(f'<line x1="{left_pad:.1f}" y1="{top_y:.1f}" x2="{left_pad:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left_pad:.1f}" y1="{bottom_y:.1f}" x2="{left_pad + plot_w:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

    # Achsentitel aus Spaltenköpfen
    x_title = table.headers[0] if len(table.headers) > 0 and table.headers[0] else "X"
    y_title = table.headers[1] if len(table.headers) > 1 and table.headers[1] else "Y"
    if options.unit.strip():
        y_title = f"{y_title} ({options.unit.strip()})"
    parts.append(
        f'<text x="{left_pad + plot_w / 2:.1f}" y="{bottom_y + 32:.1f}" text-anchor="middle" '
        f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5" font-weight="600">{_esc(x_title)}</text>'
    )
    parts.append(
        f'<text x="{left_pad - 6:.1f}" y="{top_y - 6:.1f}" text-anchor="end" '
        f'fill="{pal["muted"]}" font-family="{font}" font-size="10" font-weight="600">{_esc(y_title)}</text>'
    )

    # Referenz- & Mittelwertlinie (Y)
    ref_lines: list[tuple[float, str]] = []
    if options.show_mean:
        mv = sum(y_vals) / len(y_vals)
        ref_lines.append((mv, f"Ø {_fmt_num(mv)}"))
    if options.ref_line is not None:
        ref_lines.append((options.ref_line, f"Ref: {_fmt_num(options.ref_line)}"))
    for rval, rlbl in ref_lines:
        if y_min <= rval <= y_max:
            ry = y_to_px(rval)
            parts.append(
                f'<line x1="{left_pad:.1f}" y1="{ry:.1f}" x2="{left_pad + plot_w:.1f}" y2="{ry:.1f}" '
                f'stroke="{pal["ref_line"]}" stroke-width="1.3" stroke-dasharray="5,3"/>'
            )
            parts.append(
                f'<text x="{left_pad + plot_w + 4:.1f}" y="{ry + 3.5:.1f}" fill="{pal["ref_line"]}" '
                f'font-family="{font}" font-size="9.5" font-weight="600">{_esc(rlbl)}</text>'
            )

    pt_fill = pal["series_fills"][0]
    pt_stroke = pal["series_strokes"][0]
    y_min_val, y_max_val = min(y_vals), max(y_vals)
    min_pt: tuple[float, float, float] | None = None
    max_pt: tuple[float, float, float] | None = None

    for xv, yv, lbl in pts:
        px, py = x_to_px(xv), y_to_px(yv)
        is_ext = options.show_minmax and (abs(yv - y_max_val) < 1e-9 or abs(yv - y_min_val) < 1e-9)
        parts.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{"5.5" if is_ext else "4.3"}" '
            f'fill="{pt_fill}" fill-opacity="0.82" stroke="{pt_stroke}" stroke-width="{"1.8" if is_ext else "1.1"}"/>'
        )
        if options.show_minmax:
            if min_pt is None and abs(yv - y_min_val) < 1e-9:
                min_pt = (yv, px, py)
            if max_pt is None and abs(yv - y_max_val) < 1e-9:
                max_pt = (yv, px, py)
        if lbl and (options.show_values or len(pts) <= 25) and not is_ext:
            parts.append(
                f'<text x="{px + 7:.1f}" y="{py + 3.5:.1f}" fill="{pal["text"]}" '
                f'font-family="{font}" font-size="9.5">{_esc(_truncate_text(lbl, 95.0, 9.5))}</text>'
            )
        elif options.show_values and not is_ext:
            parts.append(
                f'<text x="{px + 6:.1f}" y="{py - 5:.1f}" fill="{pal["muted"]}" '
                f'font-family="{font}" font-size="9">{_esc(_fmt_num(xv))}/{_esc(_fmt_num(yv))}</text>'
            )

    if options.show_minmax:
        if max_pt is not None:
            val, px, py = max_pt
            parts.append(_draw_minmax_badge(px, py, f"Max: {_fmt_num(val)}", pal["minmax_max"], pal, above=True))
        if min_pt is not None and (max_pt is None or abs(min_pt[0] - max_pt[0]) > 1e-9):
            val, px, py = min_pt
            parts.append(_draw_minmax_badge(px, py, f"Min: {_fmt_num(val)}", pal["minmax_min"], pal, above=False))

    return _svg_wrapper(width, height, pal, defs_xml, parts), warnings


def _render_zeitspanne(
    table: ChartTable,
    options: ChartOptions,
    pal: dict[str, Any],
    style_key: str,
    use_hatch: bool,
    hatch_ids: list[str],
    defs_xml: str,
) -> tuple[str | None, list[str]]:
    warnings = list(table.warnings)
    if table.is_empty or table.col_count < 3:
        return None, warnings + ["Für Zeitspannen werden mindestens 3 Spalten benötigt: Name; Start; Ende [; Gruppe]."]

    names = table.column_values(0)
    starts = [parse_number(v, prefer_decimal=",") for v in table.column_values(1)]
    ends = [parse_number(v, prefer_decimal=",") for v in table.column_values(2)]
    groups = table.column_values(3) if table.col_count >= 4 else [""] * len(names)

    items: list[tuple[str, float, float, str]] = []
    swapped = 0
    for name, st, en, grp in zip(names, starts, ends, groups):
        if st is None or en is None:
            continue
        if st > en:
            st, en = en, st
            swapped += 1
        items.append((name.strip() or f"Eintrag {len(items) + 1}", st, en, grp.strip()))

    if swapped:
        warnings.append(f"Bei {swapped} Einträgen war Start > Ende — automatisch getauscht.")
    if not items:
        return None, warnings + ["Keine gültigen Start-/Endwerte für die Zeitspannen gefunden."]

    # Gruppenreihenfolge ermitteln
    group_order: list[str] = []
    for _, _, _, g in items:
        if g and g not in group_order:
            group_order.append(g)

    min_t = min(st for _, st, _, _ in items)
    max_t = max(en for _, _, en, _ in items)
    if options.ref_line is not None:
        min_t = min(min_t, options.ref_line)
        max_t = max(max_t, options.ref_line)

    ticks = nice_ticks(min_t, max_t, count=6)
    x_min, x_max = ticks[0], ticks[-1]
    if x_max <= x_min:
        x_max = x_min + 10.0

    width = max(560, int(options.width))
    min_h = 115 + len(items) * 32 + (24 if group_order else 0)
    height = max(int(options.height), min(1500, min_h))

    max_name_px = max(_estimate_text_width(it[0], 11.0) for it in items)
    left_pad = max(92.0, min(215.0, max_name_px + 20.0))
    right_pad = 96.0

    parts, top_y, bottom_reserved = _draw_header_and_footer(width, height, options, pal, left_pad=18.0)

    if group_order:
        leg_svg, leg_h = _build_legend_svg(
            group_order, left_pad, top_y, width - left_pad - 24.0, pal, use_hatch=use_hatch, hatch_ids=hatch_ids
        )
        parts.append(leg_svg)
        top_y += leg_h + 6.0
    else:
        top_y += 10.0

    bottom_y = height - bottom_reserved - 30.0
    plot_w = max(160.0, width - left_pad - right_pad)
    plot_h = max(80.0, bottom_y - top_y)
    font = pal["font"]

    def x_to_px(v: float) -> float:
        return left_pad + (v - x_min) / (x_max - x_min) * plot_w

    # Vertikales Zeitgitter & Zeitskala
    for t in ticks:
        tx = x_to_px(t)
        is_zero = abs(t) < 1e-9
        parts.append(
            f'<line x1="{tx:.1f}" y1="{top_y:.1f}" x2="{tx:.1f}" y2="{bottom_y:.1f}" '
            f'stroke="{pal["zero_line"] if is_zero else pal["grid"]}" stroke-width="{"1.2" if is_zero else "0.8"}"/>'
        )
        parts.append(
            f'<text x="{tx:.1f}" y="{bottom_y + 16:.1f}" text-anchor="middle" '
            f'fill="{pal["muted"]}" font-family="{font}" font-size="10.5">{_esc(_fmt_year(t))}</text>'
        )

    parts.append(f'<line x1="{left_pad:.1f}" y1="{top_y:.1f}" x2="{left_pad:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left_pad:.1f}" y1="{bottom_y:.1f}" x2="{left_pad + plot_w:.1f}" y2="{bottom_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

    # Optionale Mittelwert-/Referenzjahr-Linie
    if options.show_mean:
        avg_mid = sum((st + en) / 2.0 for _, st, en, _ in items) / len(items)
        rx = x_to_px(avg_mid)
        parts.append(
            f'<line x1="{rx:.1f}" y1="{top_y:.1f}" x2="{rx:.1f}" y2="{bottom_y:.1f}" '
            f'stroke="{pal["ref_line"]}" stroke-width="1.3" stroke-dasharray="5,3"/>'
        )
        parts.append(
            f'<text x="{rx:.1f}" y="{top_y - 4:.1f}" text-anchor="middle" fill="{pal["ref_line"]}" '
            f'font-family="{font}" font-size="9.5" font-weight="600">Ø {_esc(_fmt_year(avg_mid))}</text>'
        )
    if options.ref_line is not None and x_min <= options.ref_line <= x_max:
        rx = x_to_px(options.ref_line)
        parts.append(
            f'<line x1="{rx:.1f}" y1="{top_y:.1f}" x2="{rx:.1f}" y2="{bottom_y:.1f}" '
            f'stroke="{pal["ref_line"]}" stroke-width="1.5" stroke-dasharray="4,3"/>'
        )
        parts.append(
            f'<text x="{rx:.1f}" y="{top_y - 4:.1f}" text-anchor="middle" fill="{pal["ref_line"]}" '
            f'font-family="{font}" font-size="9.5" font-weight="600">{_esc(_fmt_year(options.ref_line))}</text>'
        )

    durations = [en - st for _, st, en, _ in items]
    min_dur, max_dur = min(durations), max(durations)
    slot_h = plot_h / max(1, len(items))
    bar_h = min(20.0, max(10.0, slot_h * 0.56))

    for idx, (name, st, en, grp) in enumerate(items):
        cy = top_y + idx * slot_h + slot_h / 2.0
        by = cy - bar_h / 2.0

        # Dezente Zebra-Hilfslinie
        if idx % 2 == 1:
            parts.append(
                f'<rect x="{left_pad + 0.5:.1f}" y="{top_y + idx * slot_h:.1f}" width="{plot_w - 1:.1f}" '
                f'height="{slot_h:.1f}" fill="{pal["grid"]}" fill-opacity="0.22"/>'
            )

        name_txt = _truncate_text(name, left_pad - 16.0, 11.0)
        parts.append(
            f'<text x="{left_pad - 8:.1f}" y="{cy + 4:.1f}" text-anchor="end" '
            f'fill="{pal["text"]}" font-family="{font}" font-size="11">{_esc(name_txt)}</text>'
        )

        if grp in group_order:
            g_idx = group_order.index(grp)
        elif not group_order and len(options.patterns) > 1:
            g_idx = idx
        else:
            g_idx = 0
        fill = _series_fill(g_idx, pal, use_hatch=use_hatch, hatch_ids=hatch_ids)
        stroke = _series_stroke(g_idx, pal)
        dur = en - st
        is_max_d = options.show_minmax and abs(dur - max_dur) < 1e-9 and len(items) > 1
        is_min_d = options.show_minmax and abs(dur - min_dur) < 1e-9 and len(items) > 1 and not is_max_d

        x1 = x_to_px(st)
        x2 = x_to_px(en)
        if abs(x2 - x1) < 3.0:
            # Punktereignis als Raute
            r = bar_h * 0.48
            pts_str = f"{x1:.1f},{cy - r:.1f} {x1 + r:.1f},{cy:.1f} {x1:.1f},{cy + r:.1f} {x1 - r:.1f},{cy:.1f}"
            parts.append(f'<polygon points="{pts_str}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
            end_x = x1 + r
        else:
            parts.append(
                f'<rect x="{x1:.1f}" y="{by:.1f}" width="{x2 - x1:.1f}" height="{bar_h:.1f}" rx="2.5" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="{"2.1" if (is_max_d or is_min_d) else "1.1"}"/>'
            )
            end_x = x2

        span_lbl = _fmt_year(st) if abs(dur) < 1e-9 else f"{_fmt_year(st)}–{_fmt_year(en)}"
        if options.show_values or is_max_d or is_min_d or True:
            suffix = ""
            lbl_col = pal["muted"]
            weight = "normal"
            if is_max_d:
                suffix = f" (Max: {_fmt_num(dur)})"
                lbl_col = pal["minmax_max"]
                weight = "700"
            elif is_min_d:
                suffix = f" (Min: {_fmt_num(dur)})"
                lbl_col = pal["minmax_min"]
                weight = "700"
            elif options.show_values and dur > 0:
                suffix = f" ({_fmt_num(dur)})"
                lbl_col = pal["text"]
            parts.append(
                f'<text x="{end_x + 6:.1f}" y="{cy + 3.5:.1f}" fill="{lbl_col}" '
                f'font-family="{font}" font-size="9.5" font-weight="{weight}">{_esc(span_lbl + suffix)}</text>'
            )

    return _svg_wrapper(width, height, pal, defs_xml, parts), warnings


# -----------------------------------------------------------------------------
# 5. Öffentlicher Einstiegspunkt
# -----------------------------------------------------------------------------
def render_chart_to_svg(table: ChartTable, options: ChartOptions | None = None) -> tuple[str | None, list[str]]:
    """Rendert eine `ChartTable` mit `ChartOptions` offline als reines SVG 1.1 (ohne `<foreignObject>`)."""
    opts = options or ChartOptions()
    if table is None or table.is_empty:
        return None, (list(table.warnings) if table else []) + ["Keine Tabellendaten vorhanden."]

    style_key = opts.normalized_style()
    pal = CHART_STYLES.get(style_key, CHART_STYLES["print"])
    ctype = opts.normalized_type()
    use_hatch = bool(opts.hatch) and style_key == "print"

    # Eindeutiger Hash-Präfix für kollisionssichere <pattern>-IDs (HTML/ePub mit mehreren Charts)
    seed = f"{ctype}|{style_key}|{opts.title}|{opts.patterns}|{table.headers}|{table.rows[:4]}"
    prefix = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:8]
    if use_hatch:
        defs_xml, fill_map = _build_hatch_defs(prefix)
        hatch_ids = _resolve_hatch_fills(opts, fill_map)
    else:
        defs_xml, hatch_ids = "", []

    if ctype == "saeulen":
        return _render_saeulen(table, opts, pal, style_key, use_hatch, hatch_ids, defs_xml)
    if ctype == "balken":
        return _render_balken(table, opts, pal, style_key, use_hatch, hatch_ids, defs_xml)
    if ctype == "linie":
        return _render_linie(table, opts, pal, style_key, use_hatch, hatch_ids, defs_xml)
    if ctype == "kreis":
        return _render_kreis(table, opts, pal, style_key, use_hatch, hatch_ids, defs_xml)
    if ctype == "streu":
        return _render_streu(table, opts, pal, style_key, defs_xml)
    if ctype == "zeitspanne":
        return _render_zeitspanne(table, opts, pal, style_key, use_hatch, hatch_ids, defs_xml)
    return _render_saeulen(table, opts, pal, style_key, use_hatch, hatch_ids, defs_xml)
