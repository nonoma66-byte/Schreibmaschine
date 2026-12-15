"""
Offline-Mermaid-zu-SVG-Renderer (`core/mermaid_svg.py`, reine Python-Standardbibliothek).

Erzeugt reines SVG 1.1 ohne `<foreignObject>` — dadurch 100 % kompatibel mit:
- Typst (`usvg`-SVG-Renderer im PDF-Export),
- QtSvg (`QSvgWidget` für die Live-Vorschau im Dialog),
- HTML5 / ePub / DOCX / ODT.

Unterstützte Mermaid-Diagrammtypen (100 % offline, ohne Node.js/Browser):
- `flowchart` / `graph` (`TD`, `TB`, `BT`, `LR`, `RL`) inkl. Subgraphs, Knotenformen,
  Kantenlabels und TaxoLang-Stammbäumen
- `sequenceDiagram` (Akteure, Lebenslinien, Nachrichtenpfeile, Notizen)
- `mindmap` (eingerückte Baumstruktur)
- `timeline` (Abschnitte, Zeitpunkte & Ereignisse)
"""

from __future__ import annotations

import html as html_lib
import math
import re
from dataclasses import dataclass, field


# -----------------------------------------------------------------------------
# 1. Design-Presets (Buchsatz-optimiert)
# -----------------------------------------------------------------------------
THEME_PRESETS: dict[str, dict[str, str]] = {
    "print": {
        "bg": "#FFFFFF",
        "node_fill": "#F7F6F2",
        "node_stroke": "#222222",
        "node_text": "#1A1A1A",
        "decision_fill": "#EFECE4",
        "root_fill": "#EAE6DC",
        "edge": "#333333",
        "edge_label_bg": "#FFFFFF",
        "edge_label_text": "#2B2B2B",
        "subgraph_fill": "#FBFBF9",
        "subgraph_stroke": "#8A857C",
        "subgraph_text": "#4A463F",
        "note_fill": "#F4F1E8",
        "note_stroke": "#8A857C",
        "accent": "#2C2C2C",
        "font": "'Segoe UI', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif",
    },
    "pastel": {
        "bg": "#FAF8F3",
        "node_fill": "#E8F0F8",
        "node_stroke": "#3D5A73",
        "node_text": "#1E2D3B",
        "decision_fill": "#F6E7D4",
        "root_fill": "#D9E8D6",
        "edge": "#4A6073",
        "edge_label_bg": "#FAF8F3",
        "edge_label_text": "#364959",
        "subgraph_fill": "#F3EFE6",
        "subgraph_stroke": "#A69B8A",
        "subgraph_text": "#5E5447",
        "note_fill": "#FCF3D9",
        "note_stroke": "#B89D5A",
        "accent": "#3D5A73",
        "font": "'Segoe UI', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif",
    },
    "tech": {
        "bg": "#F4F7FA",
        "node_fill": "#DCE8F4",
        "node_stroke": "#1F4E79",
        "node_text": "#102A43",
        "decision_fill": "#E6F0FA",
        "root_fill": "#1F4E79",
        "root_text": "#FFFFFF",
        "edge": "#1F4E79",
        "edge_label_bg": "#F4F7FA",
        "edge_label_text": "#163A59",
        "subgraph_fill": "#EBF2F9",
        "subgraph_stroke": "#5B84B1",
        "subgraph_text": "#1F4E79",
        "note_fill": "#E3EDF7",
        "note_stroke": "#3A6EA5",
        "accent": "#1F4E79",
        "font": "'Segoe UI', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif",
    },
}


# -----------------------------------------------------------------------------
# 2. Text- & SVG-Helfer (ohne <foreignObject>)
# -----------------------------------------------------------------------------
def _clean_label_text(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1]
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = s.replace("\\n", "\n")
    return s.strip()


def _split_lines(label: str) -> list[str]:
    lines = [ln.strip() for ln in _clean_label_text(label).splitlines()]
    return [ln for ln in lines if ln] or [""]


def _estimate_line_width(line: str, font_size: float = 12.5) -> float:
    scale = font_size / 12.5
    total = 0.0
    for ch in line:
        if ch in "ilI1.,:;|!'` ":
            total += 4.2
        elif ch in "MWmwÖÄÜ@#%&":
            total += 10.2
        elif ch.isupper():
            total += 8.4
        else:
            total += 7.0
    return total * scale


def _measure_label(label: str, font_size: float = 12.5, line_h: float = 16.5) -> tuple[float, float, list[str]]:
    lines = _split_lines(label)
    w = max((_estimate_line_width(ln, font_size) for ln in lines), default=24.0)
    h = max(line_h, len(lines) * line_h)
    return w, h, lines


def _svg_multiline_text(
    cx: float,
    cy: float,
    lines: list[str],
    *,
    fill: str,
    font_size: float = 12.5,
    line_h: float = 16.5,
    weight: str = "normal",
    anchor: str = "middle",
) -> str:
    n = len(lines)
    first_y = cy - ((n - 1) * line_h) / 2.0 + font_size * 0.35
    parts = [
        f'<text x="{cx:.1f}" y="{first_y:.1f}" text-anchor="{anchor}" '
        f'font-size="{font_size:.1f}" font-weight="{weight}" fill="{fill}">'
    ]
    for idx, ln in enumerate(lines):
        esc = html_lib.escape(ln)
        if idx == 0:
            parts.append(f'<tspan x="{cx:.1f}">{esc}</tspan>')
        else:
            parts.append(f'<tspan x="{cx:.1f}" dy="{line_h:.1f}">{esc}</tspan>')
    parts.append("</text>")
    return "".join(parts)


def _wrap_svg(width: float, height: float, body: str, pal: dict[str, str], defs: str = "") -> str:
    w = max(120.0, math.ceil(width))
    h = max(80.0, math.ceil(height))
    font = html_lib.escape(pal["font"], quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" style="font-family:{font};">\n'
        f"  <defs>\n"
        f'    <marker id="sm-arrow" viewBox="0 0 10 10" refX="9" refY="5" '
        f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">\n'
        f'      <path d="M 0 1.2 L 10 5 L 0 8.8 z" fill="{pal["edge"]}" />\n'
        f"    </marker>\n"
        f'    <marker id="sm-arrow-open" viewBox="0 0 10 10" refX="9" refY="5" '
        f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">\n'
        f'      <path d="M 1 1.5 L 9 5 L 1 8.5" fill="none" stroke="{pal["edge"]}" stroke-width="1.5" />\n'
        f"    </marker>\n"
        f"{defs}"
        f"  </defs>\n"
        f'  <rect x="0" y="0" width="{w}" height="{h}" fill="{pal["bg"]}" rx="4" />\n'
        f"{body}\n"
        f"</svg>"
    )


# -----------------------------------------------------------------------------
# 3. Diagrammtyp erkennen & inspizieren
# -----------------------------------------------------------------------------
def _strip_comments_and_blank(source: str) -> list[str]:
    out: list[str] = []
    for raw in source.replace("\r\n", "\n").splitlines():
        s = raw.strip()
        if not s or s.startswith("%%"):
            continue
        out.append(raw.rstrip())
    return out


def detect_diagram_type(source: str) -> str:
    lines = _strip_comments_and_blank(source)
    if not lines:
        return "empty"
    first = lines[0].strip()
    low = first.lower()
    if low.startswith(("flowchart", "graph")):
        return "flowchart"
    if low.startswith("sequencediagram"):
        return "sequence"
    if low.startswith("mindmap"):
        return "mindmap"
    if low.startswith("timeline"):
        return "timeline"
    return first.split()[0] if first.split() else "unknown"


def inspect_mermaid(source: str) -> tuple[str, int, str]:
    """Liefert (Typ-Bezeichnung, Elementanzahl, Kurzbeschreibung) für Kapseln & Tooltips."""
    dtype = detect_diagram_type(source)
    if dtype == "flowchart":
        nodes, edges, _dir, _sgs = _parse_flowchart(source)
        return "Flussdiagramm", len(nodes), f"{len(nodes)} Knoten · {len(edges)} Verbindungen"
    if dtype == "sequence":
        parts, events = _parse_sequence(source)
        return "Sequenzdiagramm", len(events), f"{len(parts)} Akteure · {len(events)} Schritte"
    if dtype == "mindmap":
        nodes = _parse_mindmap(source)
        return "Mindmap", len(nodes), f"{len(nodes)} Einträge"
    if dtype == "timeline":
        title, items = _parse_timeline(source)
        extra = f" · {title}" if title else ""
        return "Zeitleiste", len(items), f"{len(items)} Stationen{extra}"
    if dtype == "empty":
        return "Diagramm", 0, "leer"
    return f"Mermaid ({dtype})", 0, "Sidecar-Renderer empfohlen"


# -----------------------------------------------------------------------------
# 4. Flowchart / Graph Engine (TD, TB, BT, LR, RL + Subgraphs + TaxoLang)
# -----------------------------------------------------------------------------
@dataclass
class _FlowNode:
    node_id: str
    label: str
    shape: str = "rect"  # rect | round | stadium | diamond | circle | hex | cyl
    subgraph: str = ""
    order: int = 0
    x: float = 0.0
    y: float = 0.0
    w: float = 96.0
    h: float = 42.0


@dataclass
class _FlowEdge:
    src: str
    dst: str
    label: str = ""
    style: str = "solid"  # solid | dashed | thick
    arrow: bool = True
    bidir: bool = False


@dataclass
class _Subgraph:
    sg_id: str
    title: str
    nodes: list[str] = field(default_factory=list)


# Knoten-Token: ID gefolgt von optionaler Form-Klammerung
_NODE_SHAPES: list[tuple[str, str, str]] = [
    ("stadium", "([", "])"),
    ("cyl", "[(", ")]"),
    ("circle", "((", "))"),
    ("hex", "{{", "}}"),
    ("round", "(", ")"),
    ("rect", "[", "]"),
    ("diamond", "{", "}"),
]

_RE_EDGE_OP = re.compile(
    r"""
    (?P<bidir><-->|<==>|<-.->)
    | (?P<labeled_solid>--\s+(?P<ls_txt>[^-\n]+?)\s+-->)
    | (?P<labeled_dashed>-\.\s*(?P<ld_txt>[^.\n]+?)\s*\.->)
    | (?P<labeled_thick>==\s+(?P<lt_txt>[^=\n]+?)\s+==>)
    | (?P<dashed_arrow>-\.+->)
    | (?P<thick_arrow>==+>)
    | (?P<solid_arrow>--+>)
    | (?P<dashed_line>-\.+-)
    | (?P<thick_line>===+)
    | (?P<solid_line>---+)
    """,
    re.VERBOSE,
)


def _read_node_token(s: str, pos: int) -> tuple[str, str | None, str | None, int] | None:
    n = len(s)
    while pos < n and s[pos].isspace():
        pos += 1
    m_id = re.match(r"[A-Za-z0-9_.-]+", s[pos:])
    if not m_id:
        return None
    node_id = m_id.group(0)
    cur = pos + len(node_id)

    for shape, opener, closer in _NODE_SHAPES:
        if s.startswith(opener, cur):
            body_start = cur + len(opener)
            # Anführungszeichen respektieren, falls Klammern im Text vorkommen (z. B. A["Text (1)"])
            in_q = False
            q_ch = ""
            i = body_start
            while i < n:
                ch = s[i]
                if in_q:
                    if ch == q_ch and (i == body_start or s[i - 1] != "\\"):
                        in_q = False
                    i += 1
                    continue
                if ch in ('"', "'"):
                    in_q = True
                    q_ch = ch
                    i += 1
                    continue
                if s.startswith(closer, i):
                    raw_lbl = s[body_start:i]
                    return node_id, _clean_label_text(raw_lbl), shape, i + len(closer)
                i += 1
            # Fallback falls nicht geschlossen
            break

    return node_id, None, None, cur


def _parse_flowchart(source: str) -> tuple[dict[str, _FlowNode], list[_FlowEdge], str, list[_Subgraph]]:
    lines = _strip_comments_and_blank(source)
    direction = "TD"
    if lines:
        m_dir = re.match(r"(?:flowchart|graph)\s+(TD|TB|BT|LR|RL)\b", lines[0].strip(), re.IGNORECASE)
        if m_dir:
            direction = m_dir.group(1).upper()
            if direction == "TB":
                direction = "TD"

    nodes: dict[str, _FlowNode] = {}
    edges: list[_FlowEdge] = []
    subgraphs: list[_Subgraph] = []
    sg_stack: list[_Subgraph] = []
    order_counter = 0

    def _ensure_node(nid: str, lbl: str | None, shp: str | None) -> _FlowNode:
        nonlocal order_counter
        if nid not in nodes:
            nodes[nid] = _FlowNode(
                node_id=nid,
                label=lbl if lbl is not None else nid,
                shape=shp or "rect",
                subgraph=sg_stack[-1].sg_id if sg_stack else "",
                order=order_counter,
            )
            order_counter += 1
            if sg_stack:
                sg_stack[-1].nodes.append(nid)
        else:
            nd = nodes[nid]
            if lbl is not None:
                nd.label = lbl
            if shp is not None:
                nd.shape = shp
            if sg_stack and not nd.subgraph:
                nd.subgraph = sg_stack[-1].sg_id
                if nid not in sg_stack[-1].nodes:
                    sg_stack[-1].nodes.append(nid)
        return nodes[nid]

    for raw_line in lines[1:]:
        line = raw_line.strip().rstrip(";")
        if not line:
            continue
        low = line.lower()
        if low.startswith(("classdef ", "class ", "style ", "linkstyle ", "click ", "direction ")):
            continue
        if low.startswith("subgraph"):
            rest = line[8:].strip()
            m_sg = re.match(r"([A-Za-z0-9_-]+)\s*\[(.*)\]\s*$", rest)
            if m_sg:
                sg_id = m_sg.group(1)
                sg_title = _clean_label_text(m_sg.group(2))
            else:
                sg_title = _clean_label_text(rest) or f"Gruppe {len(subgraphs) + 1}"
                sg_id = f"sg_{len(subgraphs) + 1}"
            sg = _Subgraph(sg_id=sg_id, title=sg_title)
            subgraphs.append(sg)
            sg_stack.append(sg)
            continue
        if low == "end":
            if sg_stack:
                sg_stack.pop()
            continue

        # Mehrere gekettete Knoten/Kanten in einer Zeile parsen: A[x] --> B{y} -->|ja| C
        pos = 0
        tok = _read_node_token(line, pos)
        if tok is None:
            continue
        cur_id, cur_lbl, cur_shp, pos = tok
        _ensure_node(cur_id, cur_lbl, cur_shp)

        while pos < len(line):
            while pos < len(line) and line[pos].isspace():
                pos += 1
            if pos >= len(line):
                break
            m_op = _RE_EDGE_OP.match(line, pos)
            if not m_op:
                break
            pos = m_op.end()

            edge_label = ""
            style = "solid"
            arrow = True
            bidir = False

            if m_op.group("bidir"):
                bidir = True
                if "." in m_op.group("bidir"):
                    style = "dashed"
                elif "=" in m_op.group("bidir"):
                    style = "thick"
            elif m_op.group("labeled_solid"):
                edge_label = _clean_label_text(m_op.group("ls_txt") or "")
            elif m_op.group("labeled_dashed"):
                style = "dashed"
                edge_label = _clean_label_text(m_op.group("ld_txt") or "")
            elif m_op.group("labeled_thick"):
                style = "thick"
                edge_label = _clean_label_text(m_op.group("lt_txt") or "")
            elif m_op.group("dashed_arrow"):
                style = "dashed"
            elif m_op.group("thick_arrow"):
                style = "thick"
            elif m_op.group("dashed_line"):
                style = "dashed"
                arrow = False
            elif m_op.group("thick_line"):
                style = "thick"
                arrow = False
            elif m_op.group("solid_line"):
                arrow = False

            # Optionales Pipe-Label direkt nach dem Pfeil: -->|Text|
            while pos < len(line) and line[pos].isspace():
                pos += 1
            if pos < len(line) and line[pos] == "|":
                end_pipe = line.find("|", pos + 1)
                if end_pipe > pos:
                    edge_label = _clean_label_text(line[pos + 1 : end_pipe])
                    pos = end_pipe + 1

            nxt = _read_node_token(line, pos)
            if nxt is None:
                break
            nxt_id, nxt_lbl, nxt_shp, pos = nxt
            _ensure_node(nxt_id, nxt_lbl, nxt_shp)
            edges.append(
                _FlowEdge(
                    src=cur_id,
                    dst=nxt_id,
                    label=edge_label,
                    style=style,
                    arrow=arrow,
                    bidir=bidir,
                )
            )
            cur_id = nxt_id

    return nodes, edges, direction, subgraphs


def _render_flowchart_svg(source: str, pal: dict[str, str]) -> str:
    nodes, edges, direction, subgraphs = _parse_flowchart(source)
    if not nodes:
        return _wrap_svg(
            320,
            90,
            _svg_multiline_text(160, 45, ["Leeres Flussdiagramm"], fill=pal["subgraph_text"]),
            pal,
        )

    # 1. Knotenmaße berechnen
    for nd in nodes.values():
        tw, th, _lines = _measure_label(nd.label, font_size=12.5, line_h=16.5)
        if nd.shape == "diamond":
            nd.w = max(92.0, tw * 1.48 + 34.0)
            nd.h = max(58.0, th * 1.48 + 26.0)
        elif nd.shape == "circle":
            d = max(58.0, math.hypot(tw + 20.0, th + 16.0))
            nd.w = d
            nd.h = d
        elif nd.shape == "hex":
            nd.w = max(96.0, tw + 44.0)
            nd.h = max(42.0, th + 20.0)
        else:
            nd.w = max(86.0, tw + 30.0)
            nd.h = max(40.0, th + 20.0)

    # 2. Ebenen-Zuweisung (zyklensichere längste Pfadlänge von Quellen)
    adj: dict[str, list[str]] = {nid: [] for nid in nodes}
    indeg: dict[str, int] = {nid: 0 for nid in nodes}
    for e in edges:
        if e.src != e.dst:
            adj[e.src].append(e.dst)
            indeg[e.dst] += 1

    ranks: dict[str, int] = {nid: 0 for nid in nodes}
    ordered_ids = sorted(nodes.keys(), key=lambda k: nodes[k].order)
    # Kahn-ähnliche Reihenfolge + entspannte Relaxation mit Obergrenze gegen Zyklen
    queue = [nid for nid in ordered_ids if indeg[nid] == 0]
    if not queue:
        queue = [ordered_ids[0]]

    visited_order: list[str] = []
    seen = set(queue)
    idx = 0
    while idx < len(queue):
        u = queue[idx]
        idx += 1
        visited_order.append(u)
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                queue.append(v)
    for nid in ordered_ids:
        if nid not in seen:
            visited_order.append(nid)

    max_allowed_rank = max(1, len(nodes))
    for _ in range(len(nodes)):
        changed = False
        for e in edges:
            if e.src == e.dst:
                continue
            # Rückwärtskanten in Zyklen nicht endlos nach unten schieben
            if ranks[e.dst] <= ranks[e.src] and ranks[e.src] + 1 < max_allowed_rank:
                # Nur relaxieren, wenn dst nicht Vorfahr von src im aktuellen Baum ist
                if visited_order.index(e.src) < visited_order.index(e.dst):
                    ranks[e.dst] = ranks[e.src] + 1
                    changed = True
        if not changed:
            break

    max_rank = max(ranks.values(), default=0)
    layers: list[list[str]] = [[] for _ in range(max_rank + 1)]
    for nid in ordered_ids:
        layers[ranks[nid]].append(nid)

    # 3. Einfache Barycenter-Sortierung (2 Durchläufe) gegen Kantenkreuzungen
    parents_map: dict[str, list[str]] = {nid: [] for nid in nodes}
    for e in edges:
        if e.src != e.dst:
            parents_map[e.dst].append(e.src)

    for _ in range(2):
        pos_in_layer: dict[str, int] = {}
        for r_idx, layer in enumerate(layers):
            if r_idx > 0:
                def _bary(nid: str) -> tuple[float, int]:
                    ps = [pos_in_layer[p] for p in parents_map[nid] if p in pos_in_layer]
                    avg = sum(ps) / len(ps) if ps else float(nodes[nid].order)
                    return (avg, nodes[nid].order)

                layer.sort(key=_bary)
            for p_i, nid in enumerate(layer):
                pos_in_layer[nid] = p_i

    if direction in ("BT", "RL"):
        layers.reverse()

    # 4. Koordinaten berechnen (TD/BT vertikal, LR/RL horizontal)
    is_horizontal = direction in ("LR", "RL")
    pad_x = 34.0
    pad_y = 34.0
    gap_sibling = 34.0
    gap_rank = 58.0

    # Extra Platz für Kantenlabels
    if any(e.label for e in edges):
        gap_rank = 70.0

    if not is_horizontal:
        layer_widths = [
            sum(nodes[nid].w for nid in layer) + gap_sibling * max(0, len(layer) - 1)
            for layer in layers
        ]
        layer_heights = [max((nodes[nid].h for nid in layer), default=40.0) for layer in layers]
        content_w = max(layer_widths, default=120.0)
        cur_y = pad_y + (22.0 if subgraphs else 0.0)
        for layer, lw, lh in zip(layers, layer_widths, layer_heights):
            cur_x = pad_x + (content_w - lw) / 2.0
            for nid in layer:
                nd = nodes[nid]
                nd.x = cur_x + nd.w / 2.0
                nd.y = cur_y + lh / 2.0
                cur_x += nd.w + gap_sibling
            cur_y += lh + gap_rank
        total_w = content_w + 2 * pad_x
        total_h = cur_y - gap_rank + pad_y
    else:
        layer_heights = [
            sum(nodes[nid].h for nid in layer) + gap_sibling * max(0, len(layer) - 1)
            for layer in layers
        ]
        layer_widths = [max((nodes[nid].w for nid in layer), default=90.0) for layer in layers]
        content_h = max(layer_heights, default=80.0)
        cur_x = pad_x
        top_offset = pad_y + (22.0 if subgraphs else 0.0)
        for layer, lw, lh in zip(layers, layer_widths, layer_heights):
            cur_y = top_offset + (content_h - lh) / 2.0
            for nid in layer:
                nd = nodes[nid]
                nd.x = cur_x + lw / 2.0
                nd.y = cur_y + nd.h / 2.0
                cur_y += nd.h + gap_sibling
            cur_x += lw + gap_rank
        total_w = cur_x - gap_rank + pad_x
        total_h = content_h + top_offset + pad_y

    # 5. Subgraphs & Schleifen-Bounding-Box absichern (keine abgeschnittenen Ränder)
    extra_left = 0.0
    extra_top = 0.0
    max_right = total_w
    max_bottom = total_h
    for sg in subgraphs:
        sg_nodes = [nodes[nid] for nid in sg.nodes if nid in nodes]
        if not sg_nodes:
            continue
        sg_min_x = min(nd.x - nd.w / 2.0 for nd in sg_nodes) - 18.0
        sg_max_x = max(nd.x + nd.w / 2.0 for nd in sg_nodes) + 18.0
        sg_min_y = min(nd.y - nd.h / 2.0 for nd in sg_nodes) - 30.0
        sg_max_y = max(nd.y + nd.h / 2.0 for nd in sg_nodes) + 18.0
        extra_left = max(extra_left, 16.0 - sg_min_x)
        extra_top = max(extra_top, 16.0 - sg_min_y)
        max_right = max(max_right, sg_max_x + 16.0)
        max_bottom = max(max_bottom, sg_max_y + 16.0)

    # Rückkanten / Selbstschleifen rechts einplanen
    for e in edges:
        s_nd, d_nd = nodes[e.src], nodes[e.dst]
        if e.src == e.dst:
            max_right = max(max_right, s_nd.x + s_nd.w / 2.0 + 48.0)
        elif not is_horizontal and d_nd.y < s_nd.y:
            side = 1.0 if s_nd.x >= d_nd.x else -1.0
            if side > 0:
                max_right = max(max_right, max(s_nd.x + s_nd.w / 2.0, d_nd.x + d_nd.w / 2.0) + 46.0)
            else:
                extra_left = max(extra_left, 46.0 - min(s_nd.x - s_nd.w / 2.0, d_nd.x - d_nd.w / 2.0))

    if extra_left > 0.0 or extra_top > 0.0:
        for nd in nodes.values():
            nd.x += extra_left
            nd.y += extra_top
        max_right += extra_left
        max_bottom += extra_top
    total_w = max(total_w, max_right)
    total_h = max(total_h, max_bottom)

    svg_parts: list[str] = []

    # Subgraphs zeichnen (Hintergrund)
    for sg in subgraphs:
        sg_nodes = [nodes[nid] for nid in sg.nodes if nid in nodes]
        if not sg_nodes:
            continue
        min_x = min(nd.x - nd.w / 2.0 for nd in sg_nodes) - 18.0
        max_x = max(nd.x + nd.w / 2.0 for nd in sg_nodes) + 18.0
        min_y = min(nd.y - nd.h / 2.0 for nd in sg_nodes) - 30.0
        max_y = max(nd.y + nd.h / 2.0 for nd in sg_nodes) + 18.0
        svg_parts.append(
            f'  <rect x="{min_x:.1f}" y="{min_y:.1f}" width="{max_x - min_x:.1f}" '
            f'height="{max_y - min_y:.1f}" rx="8" fill="{pal["subgraph_fill"]}" '
            f'stroke="{pal["subgraph_stroke"]}" stroke-width="1.2" stroke-dasharray="5,3" />'
        )
        svg_parts.append(
            f'  <text x="{min_x + 10:.1f}" y="{min_y + 18:.1f}" font-size="11.5" '
            f'font-weight="bold" fill="{pal["subgraph_text"]}">{html_lib.escape(sg.title)}</text>'
        )

    # 6. Kanten zeichnen
    for e in edges:
        s_nd = nodes[e.src]
        d_nd = nodes[e.dst]
        stroke_w = "2.2" if e.style == "thick" else "1.4"
        dash = ' stroke-dasharray="5,4"' if e.style == "dashed" else ""
        m_end = ' marker-end="url(#sm-arrow)"' if e.arrow else ""
        m_start = ' marker-start="url(#sm-arrow)"' if e.bidir else ""

        if e.src == e.dst:
            # Selbstschleife rechts neben dem Knoten
            x1 = s_nd.x + s_nd.w / 2.0
            y1 = s_nd.y - 8.0
            y2 = s_nd.y + 8.0
            d_path = f"M {x1:.1f} {y1:.1f} C {x1 + 36:.1f} {y1 - 18:.1f}, {x1 + 36:.1f} {y2 + 18:.1f}, {x1:.1f} {y2:.1f}"
            lx, ly = x1 + 34.0, s_nd.y
        elif not is_horizontal:
            going_down = d_nd.y >= s_nd.y
            if abs(d_nd.y - s_nd.y) < 4.0:
                # Gleiche Ebene -> Bogen über dem Knoten
                x1, y1 = s_nd.x, s_nd.y - s_nd.h / 2.0
                x2, y2 = d_nd.x, d_nd.y - d_nd.h / 2.0
                cy = min(y1, y2) - 26.0
                d_path = f"M {x1:.1f} {y1:.1f} Q {(x1 + x2) / 2.0:.1f} {cy:.1f}, {x2:.1f} {y2:.1f}"
                lx, ly = (x1 + x2) / 2.0, cy + 8.0
            elif going_down:
                x1, y1 = s_nd.x, s_nd.y + s_nd.h / 2.0
                x2, y2 = d_nd.x, d_nd.y - d_nd.h / 2.0
                my = (y1 + y2) / 2.0
                d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {my:.1f}, {x2:.1f} {my:.1f}, {x2:.1f} {y2:.1f}"
                lx, ly = (x1 + x2) / 2.0, my
            else:
                # Rückkante (Zyklus) seitlich herumführen
                side = 1.0 if s_nd.x >= d_nd.x else -1.0
                x1 = s_nd.x + side * (s_nd.w / 2.0)
                y1 = s_nd.y
                x2 = d_nd.x + side * (d_nd.w / 2.0)
                y2 = d_nd.y
                cx = max(x1, x2) + 32.0 if side > 0 else min(x1, x2) - 32.0
                d_path = f"M {x1:.1f} {y1:.1f} C {cx:.1f} {y1:.1f}, {cx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
                lx, ly = cx, (y1 + y2) / 2.0
        else:
            going_right = d_nd.x >= s_nd.x
            if abs(d_nd.x - s_nd.x) < 4.0:
                x1, y1 = s_nd.x + s_nd.w / 2.0, s_nd.y
                x2, y2 = d_nd.x + d_nd.w / 2.0, d_nd.y
                cx = max(x1, x2) + 26.0
                d_path = f"M {x1:.1f} {y1:.1f} Q {cx:.1f} {(y1 + y2) / 2.0:.1f}, {x2:.1f} {y2:.1f}"
                lx, ly = cx - 4.0, (y1 + y2) / 2.0
            elif going_right:
                x1, y1 = s_nd.x + s_nd.w / 2.0, s_nd.y
                x2, y2 = d_nd.x - d_nd.w / 2.0, d_nd.y
                mx = (x1 + x2) / 2.0
                d_path = f"M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
                lx, ly = mx, (y1 + y2) / 2.0
            else:
                x1, y1 = s_nd.x, s_nd.y + s_nd.h / 2.0
                x2, y2 = d_nd.x, d_nd.y + d_nd.h / 2.0
                cy = max(y1, y2) + 30.0
                d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {cy:.1f}, {x2:.1f} {cy:.1f}, {x2:.1f} {y2:.1f}"
                lx, ly = (x1 + x2) / 2.0, cy

        svg_parts.append(
            f'  <path d="{d_path}" fill="none" stroke="{pal["edge"]}" '
            f'stroke-width="{stroke_w}"{dash}{m_start}{m_end} />'
        )
        if e.label:
            ew, eh, elines = _measure_label(e.label, font_size=11.0, line_h=14.0)
            bw, bh = ew + 12.0, eh + 6.0
            svg_parts.append(
                f'  <rect x="{lx - bw / 2.0:.1f}" y="{ly - bh / 2.0:.1f}" '
                f'width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{pal["edge_label_bg"]}" '
                f'stroke="none" opacity="0.95" />'
            )
            svg_parts.append(
                "  "
                + _svg_multiline_text(
                    lx, ly, elines, fill=pal["edge_label_text"], font_size=11.0, line_h=14.0
                )
            )

    # 7. Knoten zeichnen
    for nd in nodes.values():
        x0 = nd.x - nd.w / 2.0
        y0 = nd.y - nd.h / 2.0
        fill = pal["decision_fill"] if nd.shape == "diamond" else pal["node_fill"]
        stroke = pal["node_stroke"]
        if nd.shape == "diamond":
            pts = (
                f"{nd.x:.1f},{y0:.1f} "
                f"{x0 + nd.w:.1f},{nd.y:.1f} "
                f"{nd.x:.1f},{y0 + nd.h:.1f} "
                f"{x0:.1f},{nd.y:.1f}"
            )
            svg_parts.append(
                f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
        elif nd.shape == "circle":
            r = nd.w / 2.0
            svg_parts.append(
                f'  <circle cx="{nd.x:.1f}" cy="{nd.y:.1f}" r="{r:.1f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
        elif nd.shape == "hex":
            dx = 14.0
            pts = (
                f"{x0 + dx:.1f},{y0:.1f} "
                f"{x0 + nd.w - dx:.1f},{y0:.1f} "
                f"{x0 + nd.w:.1f},{nd.y:.1f} "
                f"{x0 + nd.w - dx:.1f},{y0 + nd.h:.1f} "
                f"{x0 + dx:.1f},{y0 + nd.h:.1f} "
                f"{x0:.1f},{nd.y:.1f}"
            )
            svg_parts.append(
                f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
        elif nd.shape == "stadium":
            rx = nd.h / 2.0
            svg_parts.append(
                f'  <rect x="{x0:.1f}" y="{y0:.1f}" width="{nd.w:.1f}" height="{nd.h:.1f}" '
                f'rx="{rx:.1f}" ry="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
        elif nd.shape == "cyl":
            ry = 6.5
            svg_parts.append(
                f'  <rect x="{x0:.1f}" y="{y0 + ry:.1f}" width="{nd.w:.1f}" '
                f'height="{nd.h - 2 * ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
            svg_parts.append(
                f'  <ellipse cx="{nd.x:.1f}" cy="{y0 + nd.h - ry:.1f}" rx="{nd.w / 2.0:.1f}" '
                f'ry="{ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
            svg_parts.append(
                f'  <ellipse cx="{nd.x:.1f}" cy="{y0 + ry:.1f}" rx="{nd.w / 2.0:.1f}" '
                f'ry="{ry:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )
        else:
            rx = 10.0 if nd.shape == "round" else 4.0
            svg_parts.append(
                f'  <rect x="{x0:.1f}" y="{y0:.1f}" width="{nd.w:.1f}" height="{nd.h:.1f}" '
                f'rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
            )

        _tw, _th, lines_txt = _measure_label(nd.label, font_size=12.5, line_h=16.5)
        svg_parts.append(
            "  "
            + _svg_multiline_text(
                nd.x, nd.y, lines_txt, fill=pal["node_text"], font_size=12.5, line_h=16.5
            )
        )

    return _wrap_svg(total_w, total_h, "\n".join(svg_parts), pal)


# -----------------------------------------------------------------------------
# 5. Sequence Diagram Engine (`sequenceDiagram`)
# -----------------------------------------------------------------------------
@dataclass
class _SeqParticipant:
    pid: str
    label: str
    is_actor: bool = False


@dataclass
class _SeqEvent:
    kind: str  # msg | note
    src: str = ""
    dst: str = ""
    text: str = ""
    dashed: bool = False
    open_arrow: bool = False
    note_pos: str = "over"  # over | left | right


_RE_SEQ_PART = re.compile(r"^(participant|actor)\s+([^\s:]+)(?:\s+as\s+(.+))?$", re.IGNORECASE)
_RE_SEQ_MSG = re.compile(r"^([^\s:-]+)\s*(-->>|->>|-->|->|--x|-x)\s*([^\s:]+)\s*:\s*(.*)$")
_RE_SEQ_NOTE = re.compile(
    r"^Note\s+(over|left of|right of)\s+([^:]+)\s*:\s*(.*)$",
    re.IGNORECASE,
)


def _parse_sequence(source: str) -> tuple[list[_SeqParticipant], list[_SeqEvent]]:
    lines = _strip_comments_and_blank(source)
    part_map: dict[str, _SeqParticipant] = {}
    part_order: list[str] = []
    events: list[_SeqEvent] = []

    def _ensure_part(pid: str, label: str | None = None, is_actor: bool = False) -> None:
        if pid not in part_map:
            part_map[pid] = _SeqParticipant(pid=pid, label=_clean_label_text(label or pid), is_actor=is_actor)
            part_order.append(pid)
        elif label:
            part_map[pid].label = _clean_label_text(label)
            if is_actor:
                part_map[pid].is_actor = True

    for raw in lines[1:]:
        line = raw.strip()
        if not line:
            continue
        m_p = _RE_SEQ_PART.match(line)
        if m_p:
            _ensure_part(m_p.group(2), m_p.group(3), m_p.group(1).lower() == "actor")
            continue
        m_n = _RE_SEQ_NOTE.match(line)
        if m_n:
            pos_raw = m_n.group(1).lower()
            targets = [t.strip() for t in m_n.group(2).split(",") if t.strip()]
            for t in targets:
                _ensure_part(t)
            events.append(
                _SeqEvent(
                    kind="note",
                    src=targets[0] if targets else "",
                    dst=targets[-1] if targets else "",
                    text=_clean_label_text(m_n.group(3)),
                    note_pos="left" if "left" in pos_raw else ("right" if "right" in pos_raw else "over"),
                )
            )
            continue
        m_m = _RE_SEQ_MSG.match(line)
        if m_m:
            src, op, dst, msg = m_m.group(1), m_m.group(2), m_m.group(3), m_m.group(4)
            _ensure_part(src)
            _ensure_part(dst)
            events.append(
                _SeqEvent(
                    kind="msg",
                    src=src,
                    dst=dst,
                    text=_clean_label_text(msg),
                    dashed=op.startswith("--"),
                    open_arrow=op in ("->", "-->"),
                )
            )

    return [part_map[k] for k in part_order], events


def _render_sequence_svg(source: str, pal: dict[str, str]) -> str:
    parts, events = _parse_sequence(source)
    if not parts:
        return _wrap_svg(
            320,
            90,
            _svg_multiline_text(160, 45, ["Leeres Sequenzdiagramm"], fill=pal["subgraph_text"]),
            pal,
        )

    box_h = 38.0
    box_ws = [max(96.0, _measure_label(p.label, 12.5)[0] + 28.0) for p in parts]
    min_gap = 46.0

    # Spaltenabstand bei langen Nachrichten dynamisch aufweiten
    max_msg_w = max((_measure_label(ev.text, 11.5)[0] + 34.0 for ev in events if ev.kind == "msg"), default=120.0)
    col_step = max(max(box_ws) + min_gap, min(max_msg_w, 230.0))

    pad_x = 34.0
    top_y = 26.0
    xs: dict[str, float] = {}
    for i, p in enumerate(parts):
        xs[p.pid] = pad_x + box_ws[0] / 2.0 + i * col_step

    cur_y = top_y + box_h + 34.0
    event_ys: list[tuple[_SeqEvent, float, float]] = []
    for ev in events:
        _tw, th, _lines = _measure_label(ev.text, 11.5, 14.5)
        if ev.kind == "note":
            step_h = max(36.0, th + 18.0)
            event_ys.append((ev, cur_y, step_h))
            cur_y += step_h + 18.0
        elif ev.src == ev.dst:
            step_h = max(40.0, th + 22.0)
            event_ys.append((ev, cur_y, step_h))
            cur_y += step_h + 16.0
        else:
            step_h = max(28.0, th + 14.0)
            event_ys.append((ev, cur_y, step_h))
            cur_y += step_h + 16.0

    bot_y = cur_y + 10.0
    total_w = xs[parts[-1].pid] + box_ws[-1] / 2.0 + pad_x + 28.0
    total_h = bot_y + box_h + 24.0

    svg_parts: list[str] = []

    # 1. Lebenslinien
    for p in parts:
        px = xs[p.pid]
        svg_parts.append(
            f'  <line x1="{px:.1f}" y1="{top_y + box_h:.1f}" x2="{px:.1f}" y2="{bot_y:.1f}" '
            f'stroke="{pal["subgraph_stroke"]}" stroke-width="1.2" stroke-dasharray="5,4" />'
        )

    # 2. Akteur-Boxen oben & unten
    for i, p in enumerate(parts):
        px = xs[p.pid]
        bw = box_ws[i]
        _, _, plines = _measure_label(p.label, 12.5, 15.5)
        for by in (top_y, bot_y):
            svg_parts.append(
                f'  <rect x="{px - bw / 2.0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{box_h:.1f}" '
                f'rx="5" fill="{pal["node_fill"]}" stroke="{pal["node_stroke"]}" stroke-width="1.35" />'
            )
            svg_parts.append(
                "  "
                + _svg_multiline_text(
                    px, by + box_h / 2.0, plines, fill=pal["node_text"], font_size=12.5, weight="bold"
                )
            )

    # 3. Nachrichten & Notizen
    for ev, ey, sh in event_ys:
        if ev.kind == "note":
            tw, th, nlines = _measure_label(ev.text, 11.5, 14.5)
            nw = max(90.0, tw + 22.0)
            nh = max(28.0, th + 14.0)
            x_a = xs.get(ev.src, pad_x + 60.0)
            x_b = xs.get(ev.dst, x_a)
            if ev.note_pos == "left":
                nx = max(12.0, x_a - nw - 12.0)
            elif ev.note_pos == "right":
                nx = x_a + 12.0
            else:
                nx = (x_a + x_b) / 2.0 - nw / 2.0
            svg_parts.append(
                f'  <rect x="{nx:.1f}" y="{ey - 6.0:.1f}" width="{nw:.1f}" height="{nh:.1f}" '
                f'rx="3" fill="{pal["note_fill"]}" stroke="{pal["note_stroke"]}" stroke-width="1.1" />'
            )
            svg_parts.append(
                "  "
                + _svg_multiline_text(
                    nx + nw / 2.0, ey - 6.0 + nh / 2.0, nlines, fill=pal["node_text"], font_size=11.5, line_h=14.5
                )
            )
            continue

        x1 = xs[ev.src]
        x2 = xs[ev.dst]
        dash = ' stroke-dasharray="5,4"' if ev.dashed else ""
        marker = "url(#sm-arrow-open)" if ev.open_arrow else "url(#sm-arrow)"
        _tw, _th, mlines = _measure_label(ev.text, 11.5, 14.5)

        if ev.src == ev.dst:
            y_bot = ey + 24.0
            d_path = f"M {x1:.1f} {ey:.1f} L {x1 + 38.0:.1f} {ey:.1f} L {x1 + 38.0:.1f} {y_bot:.1f} L {x1 + 2.0:.1f} {y_bot:.1f}"
            svg_parts.append(
                f'  <path d="{d_path}" fill="none" stroke="{pal["edge"]}" '
                f'stroke-width="1.35"{dash} marker-end="{marker}" />'
            )
            if ev.text:
                svg_parts.append(
                    "  "
                    + _svg_multiline_text(
                        x1 + 44.0, (ey + y_bot) / 2.0, mlines, fill=pal["edge_label_text"], font_size=11.5, anchor="start"
                    )
                )
        else:
            svg_parts.append(
                f'  <line x1="{x1:.1f}" y1="{ey + 6.0:.1f}" x2="{x2:.1f}" y2="{ey + 6.0:.1f}" '
                f'stroke="{pal["edge"]}" stroke-width="1.35"{dash} marker-end="{marker}" />'
            )
            if ev.text:
                svg_parts.append(
                    "  "
                    + _svg_multiline_text(
                        (x1 + x2) / 2.0, ey - 4.0, mlines, fill=pal["edge_label_text"], font_size=11.5, line_h=14.0
                    )
                )

    return _wrap_svg(total_w, total_h, "\n".join(svg_parts), pal)


# -----------------------------------------------------------------------------
# 6. Mindmap Engine (`mindmap`)
# -----------------------------------------------------------------------------
@dataclass
class _MindNode:
    label: str
    depth: int
    children: list[_MindNode] = field(default_factory=list)
    x: float = 0.0
    y: float = 0.0
    w: float = 90.0
    h: float = 34.0


def _strip_mindmap_shape(raw: str) -> str:
    s = raw.strip()
    for op, cl in (("((", "))"), ("([", "])"), ("{{", "}}"), ("(", ")"), ("[", "]")):
        if s.startswith(op) and s.endswith(cl) and len(s) > len(op) + len(cl):
            return _clean_label_text(s[len(op) : -len(cl)])
    return _clean_label_text(s)


def _parse_mindmap(source: str) -> list[_MindNode]:
    lines = _strip_comments_and_blank(source)
    entries: list[tuple[int, _MindNode]] = []
    for raw in lines[1:]:
        expanded = raw.replace("\t", "  ")
        stripped = expanded.lstrip(" ")
        if not stripped:
            continue
        indent = len(expanded) - len(stripped)
        entries.append((indent, _MindNode(label=_strip_mindmap_shape(stripped), depth=0)))

    if not entries:
        return []

    stack: list[tuple[int, _MindNode]] = []
    roots: list[_MindNode] = []
    all_nodes: list[_MindNode] = []
    for indent, nd in entries:
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if stack:
            nd.depth = stack[-1][1].depth + 1
            stack[-1][1].children.append(nd)
        else:
            nd.depth = 0
            roots.append(nd)
        stack.append((indent, nd))
        all_nodes.append(nd)
    return all_nodes


def _render_mindmap_svg(source: str, pal: dict[str, str]) -> str:
    all_nodes = _parse_mindmap(source)
    if not all_nodes:
        return _wrap_svg(
            320,
            90,
            _svg_multiline_text(160, 45, ["Leere Mindmap"], fill=pal["subgraph_text"]),
            pal,
        )

    roots = [n for n in all_nodes if n.depth == 0]
    for nd in all_nodes:
        fsize = 13.5 if nd.depth == 0 else 12.0
        tw, th, _ = _measure_label(nd.label, font_size=fsize, line_h=15.5)
        nd.w = max(84.0, tw + (34.0 if nd.depth == 0 else 24.0))
        nd.h = max(36.0 if nd.depth == 0 else 30.0, th + 16.0)

    gap_x = 42.0
    gap_y = 14.0
    pad = 28.0

    # Spaltenbreite pro Tiefe
    max_depth = max(n.depth for n in all_nodes)
    col_w = [max((n.w for n in all_nodes if n.depth == d), default=90.0) for d in range(max_depth + 1)]
    col_x: list[float] = []
    cx = pad
    for w in col_w:
        col_x.append(cx)
        cx += w + gap_x

    cur_y = pad

    def _layout(nd: _MindNode) -> float:
        nonlocal cur_y
        nd.x = col_x[nd.depth] + nd.w / 2.0
        if not nd.children:
            nd.y = cur_y + nd.h / 2.0
            cur_y += nd.h + gap_y
            return nd.y
        child_ys = [_layout(ch) for ch in nd.children]
        nd.y = (child_ys[0] + child_ys[-1]) / 2.0
        return nd.y

    for r in roots:
        _layout(r)
        cur_y += 10.0

    total_w = cx - gap_x + pad
    total_h = cur_y + pad - 10.0

    svg_parts: list[str] = []

    def _draw_edges(nd: _MindNode) -> None:
        x1 = nd.x + nd.w / 2.0
        y1 = nd.y
        for ch in nd.children:
            x2 = ch.x - ch.w / 2.0
            y2 = ch.y
            mx = (x1 + x2) / 2.0
            svg_parts.append(
                f'  <path d="M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}" '
                f'fill="none" stroke="{pal["edge"]}" stroke-width="1.4" />'
            )
            _draw_edges(ch)

    for r in roots:
        _draw_edges(r)

    for nd in all_nodes:
        x0 = nd.x - nd.w / 2.0
        y0 = nd.y - nd.h / 2.0
        is_root = nd.depth == 0
        fill = pal["root_fill"] if is_root else pal["node_fill"]
        txt_fill = pal.get("root_text", pal["node_text"]) if is_root else pal["node_text"]
        rx = nd.h / 2.0 if is_root else 6.0
        fsize = 13.5 if is_root else 12.0
        weight = "bold" if is_root else "normal"
        svg_parts.append(
            f'  <rect x="{x0:.1f}" y="{y0:.1f}" width="{nd.w:.1f}" height="{nd.h:.1f}" '
            f'rx="{rx:.1f}" fill="{fill}" stroke="{pal["node_stroke"]}" stroke-width="{1.6 if is_root else 1.2}" />'
        )
        _, _, lines_txt = _measure_label(nd.label, font_size=fsize, line_h=15.5)
        svg_parts.append(
            "  " + _svg_multiline_text(nd.x, nd.y, lines_txt, fill=txt_fill, font_size=fsize, weight=weight)
        )

    return _wrap_svg(total_w, total_h, "\n".join(svg_parts), pal)


# -----------------------------------------------------------------------------
# 7. Timeline Engine (`timeline`)
# -----------------------------------------------------------------------------
def _parse_timeline(source: str) -> tuple[str, list[tuple[str, str, list[str]]]]:
    lines = _strip_comments_and_blank(source)
    title = ""
    section = ""
    items: list[tuple[str, str, list[str]]] = []  # (section, period, [events])

    for raw in lines[1:]:
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("title "):
            title = line[6:].strip()
        elif low.startswith("section "):
            section = line[8:].strip()
        elif line.startswith(":") and items:
            extra = [e.strip() for e in line.lstrip(":").split(":") if e.strip()]
            items[-1][2].extend(extra)
        elif ":" in line:
            parts = [p.strip() for p in line.split(":")]
            period = parts[0]
            evs = [p for p in parts[1:] if p]
            items.append((section, period, evs))
        else:
            items.append((section, line, []))

    return title, items


def _render_timeline_svg(source: str, pal: dict[str, str]) -> str:
    title, items = _parse_timeline(source)
    if not items:
        return _wrap_svg(
            320,
            90,
            _svg_multiline_text(160, 45, ["Leere Zeitleiste"], fill=pal["subgraph_text"]),
            pal,
        )

    pad_x = 30.0
    cur_y = 26.0
    svg_parts: list[str] = []

    max_period_w = max((_measure_label(p, 12.0)[0] for _s, p, _e in items), default=80.0)
    axis_x = pad_x + max(84.0, max_period_w + 18.0) + 14.0
    card_x = axis_x + 22.0

    # Kartenbreite abschätzen
    max_ev_w = 180.0
    for _s, _p, evs in items:
        for ev in evs:
            max_ev_w = max(max_ev_w, _measure_label(ev, 12.0)[0] + 28.0)
    card_w = min(420.0, max(200.0, max_ev_w))
    total_w = card_x + card_w + pad_x

    if title:
        svg_parts.append(
            f'  <text x="{total_w / 2.0:.1f}" y="{cur_y + 12.0:.1f}" text-anchor="middle" '
            f'font-size="14.5" font-weight="bold" fill="{pal["node_text"]}">{html_lib.escape(title)}</text>'
        )
        cur_y += 32.0

    first_dot_y: float | None = None
    last_dot_y = cur_y + 14.0
    prev_sec = ""
    rows_to_draw: list[tuple[str, str, list[str], float, float]] = []

    for sec, period, evs in items:
        if sec and sec != prev_sec:
            cur_y += 6.0
            rows_to_draw.append((sec, "", [], cur_y, 22.0))
            cur_y += 24.0
            prev_sec = sec
        ev_text = "\n".join(f"• {e}" for e in evs) if evs else ""
        _tw, th, _ = _measure_label(ev_text or period, 12.0, 16.5)
        row_h = max(34.0, th + 16.0)
        rows_to_draw.append(("", period, evs, cur_y, row_h))
        dot_y = cur_y + row_h / 2.0
        if first_dot_y is None:
            first_dot_y = dot_y
        last_dot_y = dot_y
        cur_y += row_h + 14.0

    # Senkrechte Zeitachse (exakt vom ersten bis zum letzten Meilenstein-Punkt)
    axis_start_y = first_dot_y if first_dot_y is not None else last_dot_y
    svg_parts.append(
        f'  <line x1="{axis_x:.1f}" y1="{axis_start_y:.1f}" x2="{axis_x:.1f}" y2="{last_dot_y:.1f}" '
        f'stroke="{pal["accent"]}" stroke-width="2.0" />'
    )

    for sec, period, evs, ry, rh in rows_to_draw:
        if sec:
            svg_parts.append(
                f'  <text x="{card_x:.1f}" y="{ry + 14.0:.1f}" font-size="11.5" '
                f'font-weight="bold" fill="{pal["subgraph_text"]}">{html_lib.escape(sec.upper())}</text>'
            )
            continue
        cy = ry + rh / 2.0
        # Punkt auf der Achse
        svg_parts.append(
            f'  <circle cx="{axis_x:.1f}" cy="{cy:.1f}" r="5.2" '
            f'fill="{pal["bg"]}" stroke="{pal["accent"]}" stroke-width="2.2" />'
        )
        # Zeitraum links
        _, _, plines = _measure_label(period, 12.0, 15.0)
        svg_parts.append(
            "  "
            + _svg_multiline_text(
                axis_x - 16.0, cy, plines, fill=pal["node_text"], font_size=12.0, weight="bold", anchor="end"
            )
        )
        # Ereignis-Karte rechts
        if evs:
            ev_lines = [f"• {e}" for e in evs]
            svg_parts.append(
                f'  <rect x="{card_x:.1f}" y="{ry:.1f}" width="{card_w:.1f}" height="{rh:.1f}" '
                f'rx="5" fill="{pal["node_fill"]}" stroke="{pal["node_stroke"]}" stroke-width="1.2" />'
            )
            svg_parts.append(
                "  "
                + _svg_multiline_text(
                    card_x + 12.0, cy, ev_lines, fill=pal["node_text"], font_size=12.0, line_h=16.5, anchor="start"
                )
            )

    return _wrap_svg(total_w, cur_y + 16.0, "\n".join(svg_parts), pal)


# -----------------------------------------------------------------------------
# 8. Öffentliche Hauptschnittstelle
# -----------------------------------------------------------------------------
def render_mermaid_to_svg(
    source: str,
    *,
    theme_preset: str = "print",
) -> tuple[str | None, str | None]:
    """Rendert Mermaid-Quelltext 100 % offline in reines SVG 1.1 (ohne <foreignObject>).

    Returns:
        ``(svg_xml, warning)`` — bei nicht eingebautem Diagrammtyp wird ``(None, hinweis)``
        zurückgegeben, damit das Plugin optional auf einen Sidecar (z. B. ``mmdc``)
        ausweichen oder einen sauberen Fallback anzeigen kann.
    """
    pal = THEME_PRESETS.get((theme_preset or "print").strip().lower(), THEME_PRESETS["print"])
    dtype = detect_diagram_type(source)
    if dtype == "empty":
        return None, "Kein Mermaid-Quelltext vorhanden."
    if dtype == "flowchart":
        return _render_flowchart_svg(source, pal), None
    if dtype == "sequence":
        return _render_sequence_svg(source, pal), None
    if dtype == "mindmap":
        return _render_mindmap_svg(source, pal), None
    if dtype == "timeline":
        return _render_timeline_svg(source, pal), None
    return (
        None,
        f"Diagrammtyp '{dtype}' wird vom eingebauten Offline-Renderer nicht direkt unterstützt "
        "(optional über Mermaid-CLI 'mmdc' in den Plugin-Einstellungen nutzbar).",
    )
