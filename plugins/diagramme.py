from __future__ import annotations

import hashlib
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap, QTextCursor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.chart_data import (
    ChartTable,
    list_sheets,
    load_spreadsheet_file,
    parse_delimited_text,
    parse_number,
    serialize_chart_csv,
    transpose_table,
)
from core.chart_svg import (
    CHART_TYPE_LABELS,
    DEFAULT_HATCH_ORDER,
    PATTERN_OPTIONS,
    ChartOptions,
    inspect_chart,
    list_pattern_slots,
    normalize_pattern,
    normalize_style,
    render_chart_to_svg,
    render_pattern_swatch_svg,
)
from core.mermaid_svg import inspect_mermaid, render_mermaid_to_svg

PLUGIN_META = {
    "name": "Diagramm- & Daten-Werkstatt",
    "version": "2.0",
    "category": "Quellen & Medien",
    "description": (
        "100 % offline Mermaid-Diagramme (Flussdiagramme, TaxoLang-Stammbäume, Sequenz, "
        "Mindmap, Zeitleiste) sowie Daten-Diagramme aus Zwischenablage, CSV/TSV, Excel (.xlsx) "
        "& Calc (.ods) (Säulen, Balken, Linie, Kreis/Donut, XY, Zeitspannen) als gestochen "
        "scharfe SVG-Abbildungen für PDF (Typst), HTML, ePub & Word."
    ),
}

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

PRESET_OPTIONS: list[tuple[str, str]] = [
    ("Druck / Klassisch (Buchsatz)", "print"),
    ("Dezent Farbig", "pastel"),
    ("Technik / Blueprint", "tech"),
]

ALIGN_OPTIONS: list[tuple[str, str]] = [
    ("Zentriert", ".zentriert"),
    ("Linksbündig", ".links"),
    ("Rechtsbündig", ".rechts"),
]

CHART_TYPE_OPTIONS: list[tuple[str, str]] = [
    ("Säulen (vertikal)", "saeulen"),
    ("Balken (horizontal)", "balken"),
    ("Linie / Fläche", "linie"),
    ("Kreis / Donut", "kreis"),
    ("Streudiagramm (XY)", "streu"),
    ("Zeitspannen / Zeitbalken", "zeitspanne"),
]

TEMPLATES: list[tuple[str, str]] = [
    (
        "Flussdiagramm (oben → unten)",
        "flowchart TD\n"
        "  A([Start]) --> B[Manuskript schreiben]\n"
        "  B --> C{Prüfung bestanden?}\n"
        "  C -->|Ja| D[PDF-Export via Typst]\n"
        "  C -->|Nein| E[Lektorat & Korrektur]\n"
        "  E --> B",
    ),
    (
        "Ablaufplan (links → rechts)",
        "flowchart LR\n"
        "  A[Djot-Text] --> B[Pandoc]\n"
        "  B --> C[Typst-Satz]\n"
        "  C --> D([Druck-PDF])",
    ),
    (
        "TaxoLang-Stammbaum / Hierarchie",
        "flowchart TD\n"
        '  R["Fungi (Pilze)"] --> A["Basidiomycota"]\n'
        '  R --> B["Ascomycota"]\n'
        '  A --> A1["Boletus edulis<br/>Steinpilz"]\n'
        '  A --> A2["Cantharellus cibarius<br/>Pfifferling"]\n'
        '  B --> B1["Morchella esculenta<br/>Speisemorchel"]',
    ),
    (
        "Gruppierter Ablauf (Subgraph)",
        "flowchart TD\n"
        "  subgraph Redaktion [Redaktion & Satz]\n"
        "    A[Entwurf] --> B[Lektorat]\n"
        "    B --> C[Korrekturfahne]\n"
        "  end\n"
        "  C --> D([Druckfreigabe])",
    ),
    (
        "Sequenzdiagramm",
        "sequenceDiagram\n"
        "  participant A as Autor\n"
        "  participant L as Lektorat\n"
        "  participant D as Druckerei\n"
        "  A->>L: Manuskript einreichen\n"
        "  Note over L: Stil- & Satzprüfung\n"
        "  L-->>A: Korrekturhinweise\n"
        "  A->>D: Druck-PDF (PDF/X)",
    ),
    (
        "Mindmap",
        "mindmap\n"
        "  ((Buchprojekt))\n"
        "    Recherche\n"
        "      Archivquellen\n"
        "      Interviews\n"
        "    Manuskript\n"
        "      Kapitelstruktur\n"
        "      Abbildungen\n"
        "    Satz & Druck\n"
        "      Typst-Vorlage\n"
        "      Umschlag",
    ),
    (
        "Zeitleiste (Timeline)",
        "timeline\n"
        "  title Projektmeilensteine\n"
        "  section Vorbereitung\n"
        "    Januar : Stoffsammlung : Gliederung\n"
        "    März : Rohfassung fertig\n"
        "  section Produktion\n"
        "    Mai : Lektorat & Bildauswahl\n"
        "    Juli : Druckfreigabe & Erscheinung",
    ),
]

CHART_TEMPLATES: list[tuple[str, str, dict[str, Any], str]] = [
    (
        "Säulenvergleich (Besucherzahlen)",
        "saeulen",
        {"title": "Besucherzahlen nach Halbjahr", "unit": "Tsd.", "show_minmax": True},
        "Jahr;Frühjahr;Herbst\n2023;11,2;14,5\n2024;12,4;15,8\n2025;14,1;18,2\n2026;16,5;21,0",
    ),
    (
        "Horizontale Balken (Buchbestand)",
        "balken",
        {"title": "Bestand nach Fachgebiet", "unit": "Bände", "show_values": True},
        "Fachgebiet;Bestand\nRegionalgeschichte;4820\nNaturkunde;3410\nLiteratur & Lyrik;2950\nArchiv & Chroniken;2180\nKarten & Atlanten;1120",
    ),
    (
        "Zeitreihe / Linie (Niederschlag)",
        "linie",
        {"title": "Jahresgang Niederschlag", "unit": "mm", "area": True, "show_mean": True},
        "Monat;Langjährig;Aktuell\nJan;52;48\nMär;49;58\nMai;68;74\nJul;79;62\nSep;56;64\nNov;58;55",
    ),
    (
        "Kreis / Donut (Ausgabenanteile)",
        "kreis",
        {"title": "Produktionskosten-Anteile", "donut": True, "show_values": True},
        "Bereich;Anteil\nDruck & Bindung;42\nLektorat & Satz;26\nIllustrationen;18\nVertrieb;14",
    ),
    (
        "Streudiagramm (XY-Messwerte)",
        "streu",
        {"title": "Höhe vs. Jahresmitteltemperatur", "unit": "°C", "show_mean": True},
        "Höhe (m);Temp;Station\n120;10,4;Talstation\n340;9,1;Vorland\n620;7,6;Mittelhang\n910;5,8;Bergdorf\n1240;3,9;Gipfel",
    ),
    (
        "Historische Zeitspannen (Lebensdaten)",
        "zeitspanne",
        {"title": "Lebensspannen ausgewählter Autoren", "show_minmax": True},
        "Name;Start;Ende;Epoche\nJ. W. von Goethe;1749;1832;Klassik\nFriedrich Schiller;1759;1805;Klassik\nBettina von Arnim;1785;1859;Romantik\nHeinrich Heine;1797;1856;Vormärz\nTheodor Fontane;1819;1898;Realismus",
    ),
]

# Natives Djot ({...}\n::: diagramm) UND fehlertoleranter Fallback (::: diagramm {...})
_RE_DIAGRAMM_DIV = re.compile(
    r"^(?:(\{[^\n}]*\})[ \t]*\r?\n)?:::[ \t]*diagramm(?:[ \t]*(\{[^}]*\}))?[ \t]*\r?\n(.*?)\r?\n:::[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_RE_CHART_DIV = re.compile(
    r"^(?:(\{[^\n}]*\})[ \t]*\r?\n)?:::[ \t]*chart(?:[ \t]*(\{[^}]*\}))?[ \t]*\r?\n(.*?)\r?\n:::[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_RE_MERMAID_FENCE = re.compile(
    r"^`{3,}[ \t]*mermaid[ \t]*\r?\n(.*?)\r?\n`{3,}[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_RE_CSV_FENCE = re.compile(
    r"^`{3,}[ \t]*(?:csv|tsv|data)?[ \t]*\r?\n(.*?)\r?\n`{3,}[ \t]*$",
    re.MULTILINE | re.DOTALL | re.IGNORECASE,
)
_RE_ANY_FENCE = re.compile(r"(^`{3,}.*?^`{3,}[ \t]*$)", re.MULTILINE | re.DOTALL)
_RE_BARE_SAFE = re.compile(r"^[A-Za-z0-9_:-]+$")
_RE_DIM_NORM = re.compile(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*(%|cm|mm|pt|in|px|em|rem)?\s*$", re.IGNORECASE)
_RE_ATTR_KV = re.compile(r'([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(?:"((?:\\.|[^"\\])*)"|([^\s}]+))')


def _normalize_dim(val: str) -> str:
    s = val.strip()
    m = _RE_DIM_NORM.match(s)
    if not m:
        return s
    return f"{m.group(1).replace(',', '.')}{(m.group(2) or '').lower()}"


def _format_djot_attr(key: str, val: str) -> str:
    if _RE_BARE_SAFE.match(val):
        return f"{key}={val}"
    esc = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'{key}="{esc}"'


def _parse_bool_attr(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    low = val.strip().lower()
    if low in ("1", "true", "ja", "yes", "on"):
        return True
    if low in ("0", "false", "nein", "no", "off"):
        return False
    return default


def _extract_attr_map(attrs_raw: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _RE_ATTR_KV.finditer(attrs_raw or ""):
        key = m.group(1).strip().lower()
        if m.group(2) is not None:
            val = m.group(2).replace('\\"', '"').replace("\\\\", "\\")
        else:
            val = (m.group(3) or "").strip()
        out[key] = val
    return out


# -----------------------------------------------------------------------------
# 1. Sidecar-Unterstützung (optionales mmdc) & vereinheitlichtes SVG-Rendering
# -----------------------------------------------------------------------------
def _find_mmdc(configured_path: str = "") -> str | None:
    cfg = (configured_path or "").strip()
    if cfg and (Path(cfg).is_file() or shutil.which(cfg)):
        return cfg
    return shutil.which("mmdc") or shutil.which("mmdc.cmd")


def _render_via_mmdc(source: str, mmdc_exe: str) -> tuple[str | None, str | None]:
    """Rendert Mermaid optional über lokales mmdc mit htmlLabels=false für Typst-Kompatibilität."""
    try:
        with tempfile.TemporaryDirectory(prefix="sm_mmdc_") as td:
            td_path = Path(td)
            in_mmd = td_path / "in.mmd"
            out_svg = td_path / "out.svg"
            cfg_json = td_path / "mermaid_cfg.json"
            in_mmd.write_text(source, encoding="utf-8")
            # Typst ignoriert <foreignObject> in SVG -> htmlLabels explizit deaktivieren!
            cfg_json.write_text(
                json.dumps({"flowchart": {"htmlLabels": False}}, ensure_ascii=False),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [mmdc_exe, "-i", str(in_mmd), "-o", str(out_svg), "-c", str(cfg_json), "-b", "transparent"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15.0,
                creationflags=_SUBPROCESS_FLAGS,
            )
            if proc.returncode == 0 and out_svg.is_file():
                return out_svg.read_text(encoding="utf-8"), None
            err = (proc.stderr or proc.stdout or "").strip().splitlines()
            return None, f"mmdc-Fehler: {err[0] if err else proc.returncode}"
    except Exception as exc:
        return None, f"mmdc nicht ausführbar: {exc}"


def render_diagram_svg(
    mermaid_src: str,
    *,
    preset: str = "print",
    mmdc_path: str = "",
    prefer_sidecar: bool = False,
) -> tuple[str | None, str | None]:
    """Rendert Mermaid zu SVG (100 % offline eingebaut, optionaler mmdc-Sidecar)."""
    src = mermaid_src.strip()
    if not src:
        return None, "Kein Mermaid-Quelltext vorhanden."

    mmdc_exe = _find_mmdc(mmdc_path)
    if prefer_sidecar and mmdc_exe:
        svg, err = _render_via_mmdc(src, mmdc_exe)
        if svg:
            return svg, None
        svg_fb, err_fb = render_mermaid_to_svg(src, theme_preset=preset)
        return svg_fb, (err_fb or err)

    svg, warn = render_mermaid_to_svg(src, theme_preset=preset)
    if svg:
        return svg, None

    if mmdc_exe:
        svg_sc, err_sc = _render_via_mmdc(src, mmdc_exe)
        if svg_sc:
            return svg_sc, None
        return None, err_sc or warn

    return None, warn


# -----------------------------------------------------------------------------
# 2. Parser & Export-Preprocessor (::: diagramm, ::: chart & ```mermaid)
# -----------------------------------------------------------------------------
def _split_caption_and_quelle(rest_text: str) -> tuple[str, str]:
    cap_lines: list[str] = []
    quelle_lines: list[str] = []
    for raw_ln in rest_text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if re.match(r"^(Quellen?|Abbildungsnachweis|Bildnachweis)\s*:", ln, re.IGNORECASE):
            quelle_lines.append(ln)
        else:
            cap_lines.append(ln)
    return " ".join(cap_lines), " ".join(quelle_lines)


def parse_diagramm_div(match: re.Match) -> dict[str, Any]:
    attrs_raw = f"{match.group(1) or ''} {match.group(2) or ''}".strip()
    body = match.group(3) or ""
    kv = _extract_attr_map(attrs_raw)

    width = _normalize_dim(kv["width"]) if "width" in kv else "90%"
    align = ".zentriert"
    if re.search(r"\.links\b", attrs_raw):
        align = ".links"
    elif re.search(r"\.rechts\b", attrs_raw):
        align = ".rechts"
    elif re.search(r"\.zentriert\b", attrs_raw):
        align = ".zentriert"

    st_raw = kv.get("stil") or kv.get("theme") or kv.get("preset") or kv.get("style") or "print"
    preset = normalize_style(st_raw)

    rahmen = _parse_bool_attr(kv.get("rahmen"), default=False)
    if re.search(r"\.(?:ohne-rahmen|no-frame)\b", attrs_raw, re.IGNORECASE):
        rahmen = False

    m_fence = _RE_MERMAID_FENCE.search(body)
    if m_fence:
        mermaid_src = m_fence.group(1).strip()
        rest_text = (body[: m_fence.start()] + "\n" + body[m_fence.end() :]).strip()
    else:
        paragraphs = re.split(r"\n[ \t]*\n+", body.strip()) if body.strip() else []
        mermaid_src = paragraphs[0].strip() if paragraphs else ""
        rest_text = "\n".join(p.strip() for p in paragraphs[1:] if p.strip())

    caption, quelle = _split_caption_and_quelle(rest_text)

    return {
        "mermaid": mermaid_src,
        "width": width or "90%",
        "align": align,
        "preset": preset,
        "rahmen": rahmen,
        "caption": caption,
        "quelle": quelle,
    }


def parse_chart_div(match: re.Match) -> dict[str, Any]:
    """Parst einen `::: chart`-Block (natives `{...}\\n::: chart` und Fallback `::: chart {...}`)."""
    attrs_raw = f"{match.group(1) or ''} {match.group(2) or ''}".strip()
    body = match.group(3) or ""
    kv = _extract_attr_map(attrs_raw)

    width = _normalize_dim(kv["width"]) if "width" in kv else "90%"
    align = ".zentriert"
    if re.search(r"\.links\b", attrs_raw):
        align = ".links"
    elif re.search(r"\.rechts\b", attrs_raw):
        align = ".rechts"
    elif re.search(r"\.zentriert\b", attrs_raw):
        align = ".zentriert"

    preset = normalize_style(kv.get("stil") or kv.get("style") or kv.get("preset") or kv.get("theme") or "print")
    rahmen = _parse_bool_attr(kv.get("rahmen"), default=False)
    if re.search(r"\.(?:ohne-rahmen|no-frame)\b", attrs_raw, re.IGNORECASE):
        rahmen = False

    chart_type = (kv.get("typ") or kv.get("type") or "saeulen").strip().lower()
    if chart_type not in CHART_TYPE_LABELS:
        chart_type = "saeulen"

    stacked = _parse_bool_attr(kv.get("gestapelt") or kv.get("stacked"), default=False)
    donut = _parse_bool_attr(kv.get("donut"), default=False)
    area = _parse_bool_attr(kv.get("flaeche") or kv.get("area"), default=False)
    hatch = _parse_bool_attr(kv.get("schraffur") or kv.get("hatch"), default=True)
    raw_pat = kv.get("muster") or kv.get("patterns") or kv.get("raster") or ""
    patterns: list[str] = []
    if raw_pat:
        for tok in re.split(r"[,;\s]+", raw_pat.strip()):
            nk = normalize_pattern(tok)
            if nk:
                patterns.append(nk)
    show_values = _parse_bool_attr(kv.get("werte") or kv.get("values"), default=False)
    show_minmax = _parse_bool_attr(kv.get("minmax"), default=False)
    show_mean = _parse_bool_attr(kv.get("mittelwert") or kv.get("mean"), default=False)
    svg_source = _parse_bool_attr(kv.get("svg_quelle") or kv.get("quelle_im_svg"), default=False)

    ref_raw = kv.get("referenz") or kv.get("ref")
    ref_line = parse_number(ref_raw) if ref_raw is not None else None

    title = kv.get("titel") or kv.get("title") or ""
    unit = kv.get("einheit") or kv.get("unit") or ""
    attr_quelle = kv.get("quelle") or kv.get("source") or ""

    m_fence = _RE_CSV_FENCE.search(body)
    if m_fence:
        csv_src = m_fence.group(1).strip()
        rest_text = (body[: m_fence.start()] + "\n" + body[m_fence.end() :]).strip()
    else:
        paragraphs = re.split(r"\n[ \t]*\n+", body.strip()) if body.strip() else []
        csv_src = paragraphs[0].strip() if paragraphs else ""
        rest_text = "\n".join(p.strip() for p in paragraphs[1:] if p.strip())

    caption, body_quelle = _split_caption_and_quelle(rest_text)
    quelle = body_quelle or attr_quelle
    # Falls quelle als Attribut angegeben wurde (Kurzform aus Spec-Beispiel), ohne doppelten Präfix merken
    if attr_quelle and not body_quelle and "svg_quelle" not in kv and "quelle_im_svg" not in kv:
        svg_source = False

    table = parse_delimited_text(csv_src) if csv_src else ChartTable()
    options = ChartOptions(
        chart_type=chart_type,
        style=preset,
        stacked=stacked,
        donut=donut,
        area=area,
        hatch=hatch,
        patterns=patterns,
        show_values=show_values,
        show_minmax=show_minmax,
        show_mean=show_mean,
        ref_line=ref_line,
        title=title,
        unit=unit,
        source=quelle if svg_source else "",
    )

    return {
        "csv": csv_src,
        "table": table,
        "options": options,
        "width": width or "90%",
        "align": align,
        "preset": preset,
        "rahmen": rahmen,
        "caption": caption,
        "quelle": quelle,
        "svg_source": svg_source,
    }


def _export_cache_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "schreibmaschine_diagrams"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_temp_svg(svg_xml: str, key_seed: str, *, prefix: str = "sm_diag") -> Path:
    digest = hashlib.sha1(key_seed.encode("utf-8")).hexdigest()[:14]
    out_path = _export_cache_dir() / f"{prefix}_{digest}.svg"
    if not out_path.is_file() or out_path.read_text(encoding="utf-8") != svg_xml:
        out_path.write_text(svg_xml, encoding="utf-8")
    return out_path


def _build_djot_img_from_svg(
    svg_path: Path,
    *,
    caption: str = "",
    width: str = "90%",
    align: str = ".zentriert",
    rahmen: bool = False,
    quelle: str = "",
) -> str:
    attrs: list[str] = []
    if align:
        attrs.append(align)
    if not rahmen:
        attrs.append(".ohne-rahmen")
    if width:
        attrs.append(_format_djot_attr("width", _normalize_dim(width)))
    if quelle:
        esc_q = quelle.replace("\\", "\\\\").replace('"', '\\"')
        attrs.append(f'quelle="{esc_q}"')
    attr_str = f"{{{ ' '.join(attrs) }}}" if attrs else ""
    return f"![{caption}]({svg_path.as_posix()}){attr_str}"


def preprocess_diagramme_djot(
    djot_text: str,
    options: Any = None,
    *,
    default_preset: str = "print",
    mmdc_path: str = "",
    prefer_sidecar: bool = False,
) -> str:
    """Rendert `::: diagramm`, `::: chart` und ```` ```mermaid ```` vor Pandoc zu lokalen SVG-Abbildungen."""
    if "diagramm" not in djot_text and "mermaid" not in djot_text and "chart" not in djot_text:
        return djot_text

    def _rep_div(match: re.Match) -> str:
        data = parse_diagramm_div(match)
        if not data["mermaid"]:
            return match.group(0)
        svg_xml, _warn = render_diagram_svg(
            data["mermaid"],
            preset=data["preset"] or default_preset,
            mmdc_path=mmdc_path,
            prefer_sidecar=prefer_sidecar,
        )
        if not svg_xml:
            return match.group(0)
        svg_path = _write_temp_svg(svg_xml, f"{data['preset']}:{data['mermaid']}", prefix="sm_diag")
        return "\n\n" + _build_djot_img_from_svg(
            svg_path,
            caption=data["caption"],
            width=data["width"],
            align=data["align"],
            rahmen=data["rahmen"],
            quelle=data["quelle"],
        ) + "\n\n"

    def _rep_chart(match: re.Match) -> str:
        data = parse_chart_div(match)
        table: ChartTable = data["table"]
        opts: ChartOptions = data["options"]
        if table.is_empty:
            return match.group(0)
        if not opts.style:
            opts.style = default_preset
        svg_xml, _warns = render_chart_to_svg(table, opts)
        if not svg_xml:
            return match.group(0)
        seed = (
            f"{opts.chart_type}|{opts.style}|{opts.stacked}|{opts.donut}|{opts.area}|"
            f"{opts.hatch}|{','.join(opts.patterns)}|{opts.show_values}|{opts.show_minmax}|{opts.show_mean}|"
            f"{opts.ref_line}|{opts.title}|{opts.unit}|{opts.source}|{data['csv']}"
        )
        svg_path = _write_temp_svg(svg_xml, seed, prefix="sm_chart")
        # Wenn Quelle bereits im SVG eingebettet ist, nicht doppelt im Typst-Attribut ausgeben
        djot_quelle = "" if data["svg_source"] else data["quelle"]
        return "\n\n" + _build_djot_img_from_svg(
            svg_path,
            caption=data["caption"],
            width=data["width"],
            align=data["align"],
            rahmen=data["rahmen"],
            quelle=djot_quelle,
        ) + "\n\n"

    # 1. Explizite ::: diagramm-Blöcke ersetzen
    text = _RE_DIAGRAMM_DIV.sub(_rep_div, djot_text)

    # 2. Explizite ::: chart-Blöcke ersetzen
    text = _RE_CHART_DIV.sub(_rep_chart, text)

    # 3. Alleinstehende ```mermaid-Blöcke (z. B. aus TaxoLang-Import) ersetzen,
    #    während andere Codeblöcke unangetastet bleiben
    def _rep_any_fence(match: re.Match) -> str:
        block = match.group(0)
        m_mmd = _RE_MERMAID_FENCE.match(block)
        if not m_mmd:
            return block
        mmd_src = m_mmd.group(1).strip()
        if not mmd_src:
            return block
        svg_xml, _warn = render_diagram_svg(
            mmd_src,
            preset=default_preset,
            mmdc_path=mmdc_path,
            prefer_sidecar=prefer_sidecar,
        )
        if not svg_xml:
            return block
        svg_path = _write_temp_svg(svg_xml, f"{default_preset}:{mmd_src}", prefix="sm_diag")
        return "\n\n" + _build_djot_img_from_svg(
            svg_path,
            caption="",
            width="95%",
            align=".zentriert",
            rahmen=False,
        ) + "\n\n"

    return _RE_ANY_FENCE.sub(_rep_any_fence, text)


# -----------------------------------------------------------------------------
# 3. Diagramm-Editor-Dialog (2 Reiter + gemeinsame Abbildungs-Leiste)
# -----------------------------------------------------------------------------
def _resolve_base_dir(ctx: Any) -> Path | None:
    proj = getattr(ctx, "project", None)
    if proj is not None:
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        if root is not None:
            return Path(root)
    doc = getattr(ctx, "current_doc", None)
    if doc is not None and getattr(doc, "path", None):
        return Path(doc.path).parent
    return None


class _SvgPreviewWidget(QLabel):
    """Nuitka-sichere SVG-Vorschau auf Basis von PySide6.QtSvg.QSvgRenderer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_svg_xml(self, svg_xml: str | None, *, max_w: int = 480) -> None:
        if not svg_xml:
            self.setPixmap(QPixmap())
            self.setFixedSize(120, 80)
            return
        renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
        if not renderer.isValid():
            self.setPixmap(QPixmap())
            return
        sz = renderer.defaultSize()
        if sz.width() <= 0 or sz.height() <= 0:
            self.setPixmap(QPixmap())
            return
        scale = min(1.0, max_w / sz.width())
        w = max(120, int(sz.width() * scale))
        h = max(80, int(sz.height() * scale))
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pix = QPixmap(int(w * dpr), int(h * dpr))
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        renderer.render(painter, QRectF(0, 0, w, h))
        painter.end()
        self.setFixedSize(w, h)
        self.setPixmap(pix)


_PATTERN_ICON_CACHE: dict[str, QIcon] = {}


def _pattern_icon(pattern_key: str) -> QIcon:
    """Rendert ein kleines, gecachtes Muster-Vorschau-Icon für ComboBoxen."""
    nk = normalize_pattern(pattern_key) or "diag"
    cached = _PATTERN_ICON_CACHE.get(nk)
    if cached is not None:
        return cached
    svg = render_pattern_swatch_svg(nk, width=28, height=14)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pix = QPixmap(28, 14)
    pix.fill(Qt.GlobalColor.transparent)
    if renderer.isValid():
        p = QPainter(pix)
        renderer.render(p, QRectF(0, 0, 28, 14))
        p.end()
    icon = QIcon(pix)
    _PATTERN_ICON_CACHE[nk] = icon
    return icon


class _PatternAssignmentDialog(QDialog):
    """Erlaubt dem Benutzer die freie Muster-Zuordnung je Serie, Balken, Slice oder Gruppe."""

    def __init__(self, slots: list[str], current_patterns: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("SW-Raster & Füllungen zuordnen")
        self.resize(430, min(520, max(260, 150 + len(slots) * 34)))
        self._slots = list(slots)
        self._combos: list[QComboBox] = []
        self.selected_patterns: list[str] = list(current_patterns)

        root = QVBoxLayout(self)
        root.setSpacing(8)

        # Schnell-Aktion: Alle auf ein Muster setzen oder Auto
        quick_row = QHBoxLayout()
        quick_row.addWidget(QLabel("Alle setzen auf:"))
        self._all_combo = QComboBox()
        self._all_combo.setIconSize(QSize(28, 14))
        for key, label in PATTERN_OPTIONS:
            self._all_combo.addItem(_pattern_icon(key), label, userData=key)
        quick_row.addWidget(self._all_combo, 1)

        btn_apply_all = QPushButton("Übernehmen")
        btn_apply_all.clicked.connect(self._apply_all)
        quick_row.addWidget(btn_apply_all)

        btn_reset = QPushButton("Auto")
        btn_reset.setToolTip("Standard-Reihenfolge (Schräg /, Schräg \\, Horizontal, Vertikal, …) wiederherstellen")
        btn_reset.clicked.connect(self._reset_auto)
        quick_row.addWidget(btn_reset)
        root.addLayout(quick_row)

        # Scrollbare Zuordnungsliste
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setSpacing(6)

        for idx, slot_name in enumerate(self._slots):
            cb = QComboBox()
            cb.setIconSize(QSize(28, 14))
            for key, label in PATTERN_OPTIONS:
                cb.addItem(_pattern_icon(key), label, userData=key)
            if current_patterns:
                cur_key = current_patterns[idx % len(current_patterns)]
            else:
                cur_key = DEFAULT_HATCH_ORDER[idx % len(DEFAULT_HATCH_ORDER)]
            c_idx = cb.findData(cur_key)
            cb.setCurrentIndex(c_idx if c_idx >= 0 else 0)
            self._combos.append(cb)
            lbl_txt = slot_name if len(slot_name) <= 32 else slot_name[:30] + "…"
            form.addRow(f"{idx + 1}. {lbl_txt}:", cb)

        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Übernehmen")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._on_ok)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _apply_all(self) -> None:
        key = str(self._all_combo.currentData() or "white")
        for cb in self._combos:
            idx = cb.findData(key)
            if idx >= 0:
                cb.setCurrentIndex(idx)

    def _reset_auto(self) -> None:
        for i, cb in enumerate(self._combos):
            key = DEFAULT_HATCH_ORDER[i % len(DEFAULT_HATCH_ORDER)]
            idx = cb.findData(key)
            if idx >= 0:
                cb.setCurrentIndex(idx)

    def _on_ok(self) -> None:
        chosen = [str(cb.currentData() or "diag") for cb in self._combos]
        if not chosen:
            self.selected_patterns = []
        elif len(set(chosen)) == 1:
            # Alle identisch -> kompakt als Einzelwert speichern (z. B. muster=white)
            self.selected_patterns = [chosen[0]]
        elif chosen == [DEFAULT_HATCH_ORDER[i % len(DEFAULT_HATCH_ORDER)] for i in range(len(chosen))]:
            # Exakt Standard-Vorauswahl -> Auto
            self.selected_patterns = []
        else:
            self.selected_patterns = chosen
        self.accept()


class DiagramEditorDialog(QDialog):
    """Zwei-Reiter-Werkstatt für Mermaid- & Daten-Diagramme mit 100 %-Offline-SVG-Vorschau."""

    def __init__(self, ctx: Any, initial_text: str = "", *, initial_tab: int = 0, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.config = ctx.load_config(
            {
                "preset": "print",
                "width": "90%",
                "align": ".zentriert",
                "frame": False,
                "mmdc_path": "",
                "prefer_sidecar": False,
                "chart_hatch": True,
                "chart_svg_source": False,
            }
        )
        self._loading: bool = False
        self._last_mermaid_svg: str = ""
        self._last_chart_svg: str = ""
        self._chart_import_warnings: list[str] = []
        self._custom_patterns: list[str] = []
        self.result_djot: str = ""

        self._mermaid_timer = QTimer(self)
        self._mermaid_timer.setSingleShot(True)
        self._mermaid_timer.setInterval(150)
        self._mermaid_timer.timeout.connect(self._render_mermaid_preview)

        self._chart_timer = QTimer(self)
        self._chart_timer.setSingleShot(True)
        self._chart_timer.setInterval(150)
        self._chart_timer.timeout.connect(self._render_chart_preview)

        self.setWindowTitle("Diagramm- & Daten-Werkstatt")
        self.resize(980, 740)

        self._build_ui()
        # Standard-Vorlagen laden
        self._loading = True
        try:
            self.code_edit.setPlainText(TEMPLATES[0][1])
            self._apply_chart_template_index(0)
            if initial_tab in (0, 1):
                self.tabs.setCurrentIndex(initial_tab)
        finally:
            self._loading = False

        if initial_text.strip():
            self._prefill_from_text(initial_text.strip())

        self._sync_chart_option_visibility()
        self._on_tab_changed(self.tabs.currentIndex())
        self._render_mermaid_preview()
        self._render_chart_preview()

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_mermaid_tab(), "❖ Struktur & Ablauf (Mermaid)")
        self.tabs.addTab(self._build_chart_tab(), "◔ Daten-Diagramm (CSV / Excel)")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

        # Gemeinsame Abbildungs-Einstellungen (synchron für beide Reiter)
        form = QFormLayout()
        form.setSpacing(6)

        style_row = QHBoxLayout()
        self.preset_combo = QComboBox()
        for label, key in PRESET_OPTIONS:
            self.preset_combo.addItem(label, userData=key)
        p_idx = self.preset_combo.findData(normalize_style(str(self.config.get("preset", "print"))))
        self.preset_combo.setCurrentIndex(p_idx if p_idx >= 0 else 0)
        self.preset_combo.currentIndexChanged.connect(self._on_common_style_changed)

        self.width_combo = QComboBox()
        self.width_combo.setEditable(True)
        self.width_combo.addItems(["100%", "90%", "85%", "75%", "60%", "12cm", "10cm", "8cm"])
        self.width_combo.setCurrentText(str(self.config.get("width", "90%")))

        self.align_combo = QComboBox()
        for label, cls_name in ALIGN_OPTIONS:
            self.align_combo.addItem(label, userData=cls_name)
        a_idx = self.align_combo.findData(str(self.config.get("align", ".zentriert")))
        self.align_combo.setCurrentIndex(a_idx if a_idx >= 0 else 0)

        self.frame_check = QCheckBox("Feiner Rahmen (0,4 pt)")
        self.frame_check.setChecked(bool(self.config.get("frame", False)))

        style_row.addWidget(self.preset_combo)
        style_row.addWidget(QLabel("  Breite:"))
        style_row.addWidget(self.width_combo)
        style_row.addWidget(QLabel("  Ausrichtung:"))
        style_row.addWidget(self.align_combo)
        style_row.addSpacing(8)
        style_row.addWidget(self.frame_check)
        style_row.addStretch()
        form.addRow("Stil & Layout:", style_row)

        cap_row = QHBoxLayout()
        self.caption_edit = QLineEdit()
        self.caption_edit.setPlaceholderText("Optionale Abbildungsunterschrift (z. B. Besucherzahlen 2023–2026)")
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("Optionale Quelle (z. B. Stadtarchiv / Eigene Darstellung)")
        self.source_edit.textChanged.connect(self._on_chart_option_changed)
        self.svg_source_check = QCheckBox("im SVG")
        self.svg_source_check.setToolTip(
            "Bindet die Quellenzeile direkt ins SVG ein (statt sie unter der Typst-Bildunterschrift zu setzen)."
        )
        self.svg_source_check.setChecked(bool(self.config.get("chart_svg_source", False)))
        self.svg_source_check.toggled.connect(self._on_chart_option_changed)

        cap_row.addWidget(self.caption_edit, 2)
        cap_row.addWidget(QLabel("  Quelle:"))
        cap_row.addWidget(self.source_edit, 1)
        cap_row.addWidget(self.svg_source_check)
        form.addRow("Unterschrift:", cap_row)

        root.addLayout(form)

        # Untere Button-Leiste
        bottom_row = QHBoxLayout()
        btn_export_svg = QPushButton("Als SVG in bilder/ speichern…")
        btn_export_svg.clicked.connect(self._export_svg_file)
        bottom_row.addWidget(btn_export_svg)
        bottom_row.addStretch()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Einfügen")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        bottom_row.addWidget(buttons)
        root.addLayout(bottom_row)

    def _build_mermaid_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        # Obere Werkzeugzeile: Vorlagen + Schnell-Bausteine
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Vorlage:"))
        self.tpl_combo = QComboBox()
        self.tpl_combo.addItem("— Vorlage wählen —", userData="")
        for name, code in TEMPLATES:
            self.tpl_combo.addItem(name, userData=code)
        self.tpl_combo.currentIndexChanged.connect(self._on_template_selected)
        top_bar.addWidget(self.tpl_combo, 1)

        for lbl, snip in (
            ("[Knoten]", "  K[Beschriftung]\n"),
            ("{Entscheidung}", "  E{Prüfung?}\n"),
            ("--> Pfeil", "  A --> B\n"),
            ("-->|Label|", "  A -->|Text| B\n"),
            ("subgraph", "  subgraph Gruppe [Titel]\n    X[Schritt]\n  end\n"),
        ):
            btn = QPushButton(lbl)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _chk=False, s=snip: self._insert_code(s))
            top_bar.addWidget(btn)
        lay.addLayout(top_bar)

        # Hauptbereich: Links Mermaid-Code, Rechts Live-SVG-Vorschau
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_box = QWidget()
        left_lay = QVBoxLayout(left_box)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.addWidget(QLabel("Mermaid-Quelltext:"))
        self.code_edit = QPlainTextEdit()
        self.code_edit.setStyleSheet("font-family: 'Consolas', 'Courier New', monospace; font-size: 12px;")
        self.code_edit.setPlaceholderText("flowchart TD\n  A[Start] --> B[Ende]")
        self.code_edit.textChanged.connect(self._on_code_changed)
        left_lay.addWidget(self.code_edit, 1)
        splitter.addWidget(left_box)

        right_box = QWidget()
        right_lay = QVBoxLayout(right_box)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.addWidget(QLabel("Live-Vorschau (SVG, 100 % offline):"))

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll_area.setStyleSheet("QScrollArea { background: #FAF8F3; border: 1px solid #C8C1B4; border-radius: 4px; }")
        self.svg_widget = _SvgPreviewWidget()
        self.scroll_area.setWidget(self.svg_widget)
        right_lay.addWidget(self.scroll_area, 1)

        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("color: #666; font-size: 11px;")
        right_lay.addWidget(self.status_lbl)
        splitter.addWidget(right_box)

        splitter.setSizes([380, 560])
        lay.addWidget(splitter, 1)

        # Optionaler Sidecar (nur für Mermaid relevant)
        sidecar_row = QHBoxLayout()
        sidecar_row.addWidget(QLabel("Sidecar (optional):"))
        self.mmdc_edit = QLineEdit(str(self.config.get("mmdc_path", "")))
        self.mmdc_edit.setPlaceholderText("Optional: Pfad zu mmdc (Mermaid-CLI für Gantt, ER, State, Class)")
        btn_mmdc_browse = QPushButton("…")
        btn_mmdc_browse.setMaximumWidth(32)
        btn_mmdc_browse.clicked.connect(self._browse_mmdc)
        self.prefer_sidecar_check = QCheckBox("mmdc bevorzugen")
        self.prefer_sidecar_check.setChecked(bool(self.config.get("prefer_sidecar", False)))
        self.prefer_sidecar_check.toggled.connect(self._on_common_style_changed)

        sidecar_row.addWidget(self.mmdc_edit, 1)
        sidecar_row.addWidget(btn_mmdc_browse)
        sidecar_row.addWidget(self.prefer_sidecar_check)
        lay.addLayout(sidecar_row)

        return page

    def _build_chart_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        # Obere Toolbar: Import, Transponieren, Struktur, Vorlagen
        bar = QHBoxLayout()
        btn_paste = QPushButton("📋 Aus Zwischenablage")
        btn_paste.setToolTip("Fügt markierte Zellen aus Excel, LibreOffice Calc oder CSV/TSV-Text ein.")
        btn_paste.clicked.connect(self._import_chart_clipboard)
        bar.addWidget(btn_paste)

        btn_file = QPushButton("📂 Datei laden…")
        btn_file.setToolTip("Lädt .csv, .tsv, .xlsx (Excel) oder .ods (LibreOffice Calc) — 100 % offline.")
        btn_file.clicked.connect(self._import_chart_file)
        bar.addWidget(btn_file)

        btn_trans = QPushButton("⇄ Transponieren")
        btn_trans.setToolTip("Vertauscht Zeilen und Spalten (inkl. Kopfzeile).")
        btn_trans.clicked.connect(self._transpose_chart_table)
        bar.addWidget(btn_trans)

        for lbl, slot, tip in (
            ("+ Zeile", self._add_chart_row, "Neue Datenzeile anhängen"),
            ("− Zeile", self._del_chart_row, "Markierte oder letzte Datenzeile entfernen"),
            ("+ Spalte", self._add_chart_col, "Neue Spalte anhängen"),
            ("− Spalte", self._del_chart_col, "Markierte oder letzte Spalte entfernen"),
        ):
            b = QPushButton(lbl)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            bar.addWidget(b)

        self.chart_tpl_combo = QComboBox()
        self.chart_tpl_combo.addItem("— Beispiel —", userData=-1)
        for idx, (name, _ctype, _opts, _csv) in enumerate(CHART_TEMPLATES):
            self.chart_tpl_combo.addItem(name, userData=idx)
        self.chart_tpl_combo.currentIndexChanged.connect(self._on_chart_template_selected)
        bar.addWidget(self.chart_tpl_combo, 1)
        lay.addLayout(bar)

        # Split-View: Links Tabelle + Chart-Optionen, Rechts Live-SVG-Vorschau
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_box = QWidget()
        left_lay = QVBoxLayout(left_box)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(6)

        hint_lbl = QLabel("Datenraster (Zeile 1 = Spaltenüberschriften, direkt editierbar):")
        left_lay.addWidget(hint_lbl)

        self.chart_table = QTableWidget(0, 0)
        self.chart_table.setAlternatingRowColors(True)
        self.chart_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.chart_table.horizontalHeader().setStretchLastSection(True)
        self.chart_table.verticalHeader().setDefaultSectionSize(24)
        self.chart_table.itemChanged.connect(self._on_chart_table_changed)
        left_lay.addWidget(self.chart_table, 1)

        # Optionen-Steuerung unter der Tabelle
        opt_row1 = QHBoxLayout()
        opt_row1.addWidget(QLabel("Typ:"))
        self.chart_type_combo = QComboBox()
        for lbl, key in CHART_TYPE_OPTIONS:
            self.chart_type_combo.addItem(lbl, userData=key)
        self.chart_type_combo.currentIndexChanged.connect(self._on_chart_type_changed)
        opt_row1.addWidget(self.chart_type_combo)

        self.chart_stacked_check = QCheckBox("Gestapelt")
        self.chart_stacked_check.toggled.connect(self._on_chart_option_changed)
        self.chart_donut_check = QCheckBox("Donut")
        self.chart_donut_check.toggled.connect(self._on_chart_option_changed)
        self.chart_area_check = QCheckBox("Fläche")
        self.chart_area_check.toggled.connect(self._on_chart_option_changed)
        self.chart_hatch_check = QCheckBox("SW-Raster")
        self.chart_hatch_check.setToolTip("Im Buchsatz-Stil 'Druck / Klassisch' SW-Schraffuren & Füllungen nutzen.")
        self.chart_hatch_check.setChecked(bool(self.config.get("chart_hatch", True)))
        self.chart_hatch_check.toggled.connect(self._on_hatch_toggled)

        opt_row1.addWidget(self.chart_stacked_check)
        opt_row1.addWidget(self.chart_donut_check)
        opt_row1.addWidget(self.chart_area_check)
        opt_row1.addWidget(self.chart_hatch_check)
        opt_row1.addStretch()
        left_lay.addLayout(opt_row1)

        # Raster-Vorauswahl & individuelle Zuweisung pro Serie / Balken / Slice
        pat_row = QHBoxLayout()
        pat_row.addWidget(QLabel("Füllung (SW):"))
        self.chart_pattern_combo = QComboBox()
        self.chart_pattern_combo.setIconSize(QSize(28, 14))
        self.chart_pattern_combo.addItem("Automatisch (Standard-Folge)", userData="")
        for key, label in PATTERN_OPTIONS:
            self.chart_pattern_combo.addItem(_pattern_icon(key), f"Alle: {label}", userData=key)
        self.chart_pattern_combo.addItem("Individuell je Element…", userData="__custom__")
        self.chart_pattern_combo.currentIndexChanged.connect(self._on_pattern_preset_changed)
        pat_row.addWidget(self.chart_pattern_combo, 1)

        self.btn_pattern_picker = QPushButton("⚙ Je Balken / Slice…")
        self.btn_pattern_picker.setToolTip(
            "Legt für jede Serie, jeden Balken, jedes Kreissegment oder jede Gruppe einzeln das SW-Raster fest."
        )
        self.btn_pattern_picker.clicked.connect(self._open_pattern_picker)
        pat_row.addWidget(self.btn_pattern_picker)
        left_lay.addLayout(pat_row)

        opt_row2 = QHBoxLayout()
        self.chart_values_check = QCheckBox("Alle Werte")
        self.chart_values_check.toggled.connect(self._on_chart_option_changed)
        self.chart_minmax_check = QCheckBox("Min / Max")
        self.chart_minmax_check.toggled.connect(self._on_chart_option_changed)
        self.chart_mean_check = QCheckBox("Mittelwert")
        self.chart_mean_check.toggled.connect(self._on_chart_option_changed)
        self.chart_ref_edit = QLineEdit()
        self.chart_ref_edit.setPlaceholderText("z. B. 100")
        self.chart_ref_edit.setMaximumWidth(78)
        self.chart_ref_edit.textChanged.connect(self._on_chart_option_changed)

        opt_row2.addWidget(self.chart_values_check)
        opt_row2.addWidget(self.chart_minmax_check)
        opt_row2.addWidget(self.chart_mean_check)
        opt_row2.addWidget(QLabel("  Ref.-Linie:"))
        opt_row2.addWidget(self.chart_ref_edit)
        opt_row2.addStretch()
        left_lay.addLayout(opt_row2)

        opt_row3 = QHBoxLayout()
        self.chart_title_edit = QLineEdit()
        self.chart_title_edit.setPlaceholderText("Optionaler Titel oben im SVG")
        self.chart_title_edit.textChanged.connect(self._on_chart_option_changed)
        self.chart_unit_edit = QLineEdit()
        self.chart_unit_edit.setPlaceholderText("z. B. Tsd., %, mm")
        self.chart_unit_edit.setMaximumWidth(110)
        self.chart_unit_edit.textChanged.connect(self._on_chart_option_changed)

        opt_row3.addWidget(QLabel("SVG-Titel:"))
        opt_row3.addWidget(self.chart_title_edit, 1)
        opt_row3.addWidget(QLabel("  Einheit:"))
        opt_row3.addWidget(self.chart_unit_edit)
        left_lay.addLayout(opt_row3)

        splitter.addWidget(left_box)

        # Rechts: Live-Vorschau
        right_box = QWidget()
        right_lay = QVBoxLayout(right_box)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.addWidget(QLabel("Live-Vorschau (SVG, 100 % offline):"))

        self.chart_scroll_area = QScrollArea()
        self.chart_scroll_area.setWidgetResizable(False)
        self.chart_scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.chart_scroll_area.setStyleSheet(
            "QScrollArea { background: #FAF8F3; border: 1px solid #C8C1B4; border-radius: 4px; }"
        )
        self.chart_svg_widget = _SvgPreviewWidget()
        self.chart_scroll_area.setWidget(self.chart_svg_widget)
        right_lay.addWidget(self.chart_scroll_area, 1)

        self.chart_status_lbl = QLabel("")
        self.chart_status_lbl.setWordWrap(True)
        self.chart_status_lbl.setStyleSheet("color: #666; font-size: 11px;")
        right_lay.addWidget(self.chart_status_lbl)
        splitter.addWidget(right_box)

        splitter.setSizes([450, 500])
        lay.addWidget(splitter, 1)
        return page

    # ------------------------------------------------------------------
    # Tabellen-Hilfsfunktionen für Reiter 2
    # ------------------------------------------------------------------
    def _style_header_row(self) -> None:
        if self.chart_table.rowCount() <= 0:
            return
        hdr_font = QFont()
        hdr_font.setBold(True)
        hdr_bg = QColor("#EDE8DC")
        for c in range(self.chart_table.columnCount()):
            item = self.chart_table.item(0, c)
            if item is None:
                item = QTableWidgetItem("")
                self.chart_table.setItem(0, c, item)
            item.setFont(hdr_font)
            item.setBackground(hdr_bg)

    def _set_table_data(self, table: ChartTable) -> None:
        self._loading = True
        try:
            all_rows: list[list[str]] = []
            if table.headers:
                all_rows.append(list(table.headers))
            all_rows.extend(list(r) for r in table.rows)

            if not all_rows:
                all_rows = [["Kategorie", "Wert"], ["A", "10"], ["B", "20"]]

            n_rows = len(all_rows)
            n_cols = max(len(r) for r in all_rows)
            self.chart_table.clearContents()
            self.chart_table.setRowCount(n_rows)
            self.chart_table.setColumnCount(n_cols)
            self.chart_table.setHorizontalHeaderLabels([f"Spalte {i + 1}" for i in range(n_cols)])
            self.chart_table.setVerticalHeaderLabels(["Kopf"] + [str(i) for i in range(1, n_rows)])

            for r_idx, row in enumerate(all_rows):
                for c_idx in range(n_cols):
                    txt = row[c_idx] if c_idx < len(row) else ""
                    self.chart_table.setItem(r_idx, c_idx, QTableWidgetItem(txt))
            self._style_header_row()
            self.chart_table.resizeColumnsToContents()
        finally:
            self._loading = False

    def _read_table_data(self) -> ChartTable:
        n_rows = self.chart_table.rowCount()
        n_cols = self.chart_table.columnCount()
        if n_rows <= 0 or n_cols <= 0:
            return ChartTable()

        def _cell(r: int, c: int) -> str:
            it = self.chart_table.item(r, c)
            return it.text().strip() if it is not None else ""

        headers = [_cell(0, c) for c in range(n_cols)]
        rows: list[list[str]] = []
        for r in range(1, n_rows):
            vals = [_cell(r, c) for c in range(n_cols)]
            if any(vals):
                rows.append(vals)

        # Leere Endspalten kappen
        while n_cols > 1 and headers[-1] == "" and all(row[-1] == "" for row in rows):
            headers.pop()
            for row in rows:
                row.pop()
            n_cols -= 1

        return ChartTable(headers=headers, rows=rows, warnings=list(self._chart_import_warnings))

    def _current_chart_options(self) -> ChartOptions:
        ref_txt = self.chart_ref_edit.text().strip()
        ref_val = parse_number(ref_txt) if ref_txt else None
        src_txt = self.source_edit.text().strip()
        return ChartOptions(
            chart_type=str(self.chart_type_combo.currentData() or "saeulen"),
            style=str(self.preset_combo.currentData() or "print"),
            stacked=self.chart_stacked_check.isChecked(),
            donut=self.chart_donut_check.isChecked(),
            area=self.chart_area_check.isChecked(),
            hatch=self.chart_hatch_check.isChecked(),
            patterns=list(self._custom_patterns),
            show_values=self.chart_values_check.isChecked(),
            show_minmax=self.chart_minmax_check.isChecked(),
            show_mean=self.chart_mean_check.isChecked(),
            ref_line=ref_val,
            title=self.chart_title_edit.text().strip(),
            unit=self.chart_unit_edit.text().strip(),
            source=src_txt if self.svg_source_check.isChecked() else "",
        )

    def _apply_chart_template_index(self, idx: int) -> None:
        if idx < 0 or idx >= len(CHART_TEMPLATES):
            return
        _name, ctype, opt_dict, csv_txt = CHART_TEMPLATES[idx]
        tbl = parse_delimited_text(csv_txt)
        self._chart_import_warnings = []
        self._custom_patterns = []
        self._loading = True
        try:
            self._set_table_data(tbl)
            t_idx = self.chart_type_combo.findData(ctype)
            if t_idx >= 0:
                self.chart_type_combo.setCurrentIndex(t_idx)
            self.chart_stacked_check.setChecked(bool(opt_dict.get("stacked", False)))
            self.chart_donut_check.setChecked(bool(opt_dict.get("donut", False)))
            self.chart_area_check.setChecked(bool(opt_dict.get("area", False)))
            self.chart_values_check.setChecked(bool(opt_dict.get("show_values", False)))
            self.chart_minmax_check.setChecked(bool(opt_dict.get("show_minmax", False)))
            self.chart_mean_check.setChecked(bool(opt_dict.get("show_mean", False)))
            self.chart_ref_edit.setText(str(opt_dict.get("ref_line", "")) if opt_dict.get("ref_line") is not None else "")
            self.chart_title_edit.setText(str(opt_dict.get("title", "")))
            self.chart_unit_edit.setText(str(opt_dict.get("unit", "")))
            self._sync_pattern_combo_from_list()
        finally:
            self._loading = False
        self._sync_chart_option_visibility()

    def _sync_pattern_combo_from_list(self) -> None:
        self.chart_pattern_combo.blockSignals(True)
        try:
            if not self._custom_patterns:
                self.chart_pattern_combo.setCurrentIndex(0)
            elif len(self._custom_patterns) == 1:
                idx = self.chart_pattern_combo.findData(self._custom_patterns[0])
                self.chart_pattern_combo.setCurrentIndex(idx if idx >= 0 else 0)
            else:
                idx = self.chart_pattern_combo.findData("__custom__")
                if idx >= 0:
                    self.chart_pattern_combo.setCurrentIndex(idx)
        finally:
            self.chart_pattern_combo.blockSignals(False)

    def _sync_chart_option_visibility(self) -> None:
        ctype = str(self.chart_type_combo.currentData() or "saeulen")
        style = str(self.preset_combo.currentData() or "print")
        is_print = style == "print"
        hatch_active = is_print and self.chart_hatch_check.isChecked() and ctype != "streu"
        self.chart_stacked_check.setVisible(ctype in ("saeulen", "balken"))
        self.chart_donut_check.setVisible(ctype == "kreis")
        self.chart_area_check.setVisible(ctype == "linie")
        self.chart_hatch_check.setEnabled(is_print and ctype != "streu")
        self.chart_pattern_combo.setEnabled(hatch_active)
        self.btn_pattern_picker.setEnabled(hatch_active)
        self.chart_mean_check.setEnabled(ctype != "kreis")
        self.chart_ref_edit.setEnabled(ctype != "kreis")

    def _on_hatch_toggled(self) -> None:
        if self._loading:
            return
        self._sync_chart_option_visibility()
        self._chart_timer.start()

    def _on_pattern_preset_changed(self) -> None:
        if self._loading:
            return
        val = str(self.chart_pattern_combo.currentData() or "")
        if val == "__custom__":
            self._open_pattern_picker()
            return
        self._custom_patterns = [val] if val else []
        self._render_chart_preview()

    def _open_pattern_picker(self) -> None:
        tbl = self._read_table_data()
        opts = self._current_chart_options()
        slots = list_pattern_slots(tbl, opts)
        if not slots:
            QMessageBox.information(
                self,
                "Keine Elemente",
                "Bitte gib zuerst Tabellendaten ein, um Muster je Balken, Serie oder Segment zuzuordnen.",
            )
            self._sync_pattern_combo_from_list()
            return
        dlg = _PatternAssignmentDialog(slots, self._custom_patterns, parent=self)
        if dlg.exec():
            self._custom_patterns = list(dlg.selected_patterns)
            self._sync_pattern_combo_from_list()
            self._render_chart_preview()
        else:
            self._sync_pattern_combo_from_list()

    # ------------------------------------------------------------------
    # Import- & Bearbeitungs-Aktionen (Reiter 2)
    # ------------------------------------------------------------------
    def _import_chart_clipboard(self) -> None:
        cb = QApplication.clipboard()
        raw = cb.text() if cb is not None else ""
        if not raw or not raw.strip():
            QMessageBox.information(
                self,
                "Zwischenablage leer",
                "Die Zwischenablage enthält keinen Text.\nBitte markiere zuerst Zellen in Excel, Calc oder einer CSV-Datei.",
            )
            return
        tbl = parse_delimited_text(raw)
        if tbl.is_empty:
            QMessageBox.warning(
                self,
                "Keine Tabelle erkannt",
                "\n".join(tbl.warnings) or "Die Zwischenablage konnte nicht als Tabelle gelesen werden.",
            )
            return
        self._chart_import_warnings = list(tbl.warnings)
        self._set_table_data(tbl)
        if tbl.detected_unit and not self.chart_unit_edit.text().strip():
            self.chart_unit_edit.setText(tbl.detected_unit)
        self._render_chart_preview()

    def _import_chart_file(self) -> None:
        base_dir = _resolve_base_dir(self.ctx)
        start_dir = str(base_dir) if base_dir else str(Path.home())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Tabellendatei laden",
            start_dir,
            "Tabellen (*.csv *.tsv *.xlsx *.ods);;CSV / TSV (*.csv *.tsv);;Excel (*.xlsx);;LibreOffice Calc (*.ods);;Alle Dateien (*.*)",
        )
        if not file_path:
            return

        p = Path(file_path)
        sheet_idx = 0
        if p.suffix.lower() in (".xlsx", ".ods"):
            sheets = list_sheets(p)
            if len(sheets) > 1:
                chosen, ok = QInputDialog.getItem(
                    self,
                    "Tabellenblatt wählen",
                    f"Die Datei „{p.name}“ enthält {len(sheets)} Blätter. Welches Blatt soll geladen werden?",
                    sheets,
                    0,
                    False,
                )
                if not ok:
                    return
                if chosen in sheets:
                    sheet_idx = sheets.index(chosen)

        tbl = load_spreadsheet_file(p, sheet_index=sheet_idx)
        if tbl.is_empty:
            QMessageBox.warning(
                self,
                "Import fehlgeschlagen",
                "\n".join(tbl.warnings) or f"Keine nutzbaren Daten in „{p.name}“ gefunden.",
            )
            return

        self._chart_import_warnings = list(tbl.warnings)
        self._set_table_data(tbl)
        if tbl.detected_unit and not self.chart_unit_edit.text().strip():
            self.chart_unit_edit.setText(tbl.detected_unit)
        self._render_chart_preview()

    def _transpose_chart_table(self) -> None:
        tbl = self._read_table_data()
        if not tbl.headers and not tbl.rows:
            return
        transposed = transpose_table(tbl)
        self._chart_import_warnings = list(transposed.warnings)
        self._set_table_data(transposed)
        self._render_chart_preview()

    def _add_chart_row(self) -> None:
        self._loading = True
        try:
            r = self.chart_table.rowCount()
            self.chart_table.insertRow(r)
            self.chart_table.setVerticalHeaderLabels(["Kopf"] + [str(i) for i in range(1, r + 1)])
            for c in range(self.chart_table.columnCount()):
                self.chart_table.setItem(r, c, QTableWidgetItem(""))
        finally:
            self._loading = False
        self._chart_timer.start()

    def _del_chart_row(self) -> None:
        if self.chart_table.rowCount() <= 2:
            return
        cur = self.chart_table.currentRow()
        target = cur if cur >= 1 else self.chart_table.rowCount() - 1
        self._loading = True
        try:
            self.chart_table.removeRow(target)
            n = self.chart_table.rowCount()
            self.chart_table.setVerticalHeaderLabels(["Kopf"] + [str(i) for i in range(1, n)])
        finally:
            self._loading = False
        self._chart_timer.start()

    def _add_chart_col(self) -> None:
        self._loading = True
        try:
            c = self.chart_table.columnCount()
            self.chart_table.insertColumn(c)
            self.chart_table.setHorizontalHeaderLabels([f"Spalte {i + 1}" for i in range(c + 1)])
            self.chart_table.setItem(0, c, QTableWidgetItem(f"Serie {c}"))
            for r in range(1, self.chart_table.rowCount()):
                self.chart_table.setItem(r, c, QTableWidgetItem(""))
            self._style_header_row()
        finally:
            self._loading = False
        self._chart_timer.start()

    def _del_chart_col(self) -> None:
        if self.chart_table.columnCount() <= 2:
            return
        cur = self.chart_table.currentColumn()
        target = cur if cur >= 1 else self.chart_table.columnCount() - 1
        self._loading = True
        try:
            self.chart_table.removeColumn(target)
            n = self.chart_table.columnCount()
            self.chart_table.setHorizontalHeaderLabels([f"Spalte {i + 1}" for i in range(n)])
        finally:
            self._loading = False
        self._chart_timer.start()

    # ------------------------------------------------------------------
    # Signal-Handler & Live-Vorschau
    # ------------------------------------------------------------------
    def _on_tab_changed(self, idx: int) -> None:
        is_chart = idx == 1
        self.svg_source_check.setVisible(is_chart)
        if is_chart:
            self._render_chart_preview()
        else:
            self._render_mermaid_preview()

    def _insert_code(self, snippet: str) -> None:
        cur = self.code_edit.textCursor()
        cur.insertText(snippet)
        self.code_edit.setFocus()

    def _on_template_selected(self, index: int) -> None:
        code = str(self.tpl_combo.itemData(index) or "")
        if not code:
            return
        self.code_edit.setPlainText(code)
        self.tpl_combo.blockSignals(True)
        self.tpl_combo.setCurrentIndex(0)
        self.tpl_combo.blockSignals(False)

    def _on_chart_template_selected(self, index: int) -> None:
        tpl_idx = self.chart_tpl_combo.itemData(index)
        if not isinstance(tpl_idx, int) or tpl_idx < 0:
            return
        self._apply_chart_template_index(tpl_idx)
        self.chart_tpl_combo.blockSignals(True)
        self.chart_tpl_combo.setCurrentIndex(0)
        self.chart_tpl_combo.blockSignals(False)
        self._render_chart_preview()

    def _browse_mmdc(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self,
            "mmdc-Programm wählen",
            "",
            "Ausführbare Dateien (*.exe *.cmd *.bat *);;Alle Dateien (*.*)",
        )
        if p:
            self.mmdc_edit.setText(p)
            self._render_mermaid_preview()

    def _on_code_changed(self) -> None:
        if self._loading:
            return
        self._mermaid_timer.start()

    def _on_chart_table_changed(self, item: QTableWidgetItem) -> None:
        if self._loading:
            return
        if item.row() == 0:
            self._loading = True
            try:
                self._style_header_row()
            finally:
                self._loading = False
        self._chart_import_warnings = []
        self._chart_timer.start()

    def _on_chart_type_changed(self) -> None:
        if self._loading:
            return
        self._sync_chart_option_visibility()
        self._render_chart_preview()

    def _on_chart_option_changed(self) -> None:
        if self._loading:
            return
        self._chart_timer.start()

    def _on_common_style_changed(self) -> None:
        if self._loading:
            return
        self._sync_chart_option_visibility()
        if self.tabs.currentIndex() == 1:
            self._render_chart_preview()
        else:
            self._render_mermaid_preview()

    def _render_mermaid_preview(self) -> None:
        src = self.code_edit.toPlainText().strip()
        preset = str(self.preset_combo.currentData() or "print")
        svg_xml, warn = render_diagram_svg(
            src,
            preset=preset,
            mmdc_path=self.mmdc_edit.text().strip(),
            prefer_sidecar=self.prefer_sidecar_check.isChecked(),
        )
        dtype_lbl, _cnt, desc = inspect_mermaid(src)
        if svg_xml:
            self._last_mermaid_svg = svg_xml
            max_w = max(440, self.scroll_area.viewport().width() - 24)
            self.svg_widget.set_svg_xml(svg_xml, max_w=max_w)
            self.status_lbl.setText(f"{dtype_lbl} · {desc}")
        else:
            self._last_mermaid_svg = ""
            self.svg_widget.set_svg_xml(None)
            self.status_lbl.setText(warn or "Vorschau nicht verfügbar.")

    def _render_chart_preview(self) -> None:
        tbl = self._read_table_data()
        opts = self._current_chart_options()
        svg_xml, warns = render_chart_to_svg(tbl, opts)
        ctype_lbl, desc = inspect_chart(tbl, opts)
        if svg_xml:
            self._last_chart_svg = svg_xml
            max_w = max(440, self.chart_scroll_area.viewport().width() - 24)
            self.chart_svg_widget.set_svg_xml(svg_xml, max_w=max_w)
            warn_txt = f" · ⚠ {warns[0]}" if warns else ""
            self.chart_status_lbl.setText(f"{ctype_lbl} · {desc}{warn_txt}")
        else:
            self._last_chart_svg = ""
            self.chart_svg_widget.set_svg_xml(None)
            self.chart_status_lbl.setText(warns[-1] if warns else "Vorschau nicht verfügbar.")

    # ------------------------------------------------------------------
    # Round-Trip: Laden & Serialisieren (natives Djot!)
    # ------------------------------------------------------------------
    def _prefill_from_text(self, raw: str) -> None:
        self._loading = True
        try:
            m_chart = _RE_CHART_DIV.match(raw)
            if m_chart:
                data = parse_chart_div(m_chart)
                opts: ChartOptions = data["options"]
                self.tabs.setCurrentIndex(1)
                self._chart_import_warnings = list(data["table"].warnings)
                self._set_table_data(data["table"])

                t_idx = self.chart_type_combo.findData(opts.normalized_type())
                if t_idx >= 0:
                    self.chart_type_combo.setCurrentIndex(t_idx)
                self.chart_stacked_check.setChecked(opts.stacked)
                self.chart_donut_check.setChecked(opts.donut)
                self.chart_area_check.setChecked(opts.area)
                self.chart_hatch_check.setChecked(opts.hatch)
                self._custom_patterns = list(opts.patterns)
                self._sync_pattern_combo_from_list()
                self.chart_values_check.setChecked(opts.show_values)
                self.chart_minmax_check.setChecked(opts.show_minmax)
                self.chart_mean_check.setChecked(opts.show_mean)
                self.chart_ref_edit.setText(
                    str(opts.ref_line).replace(".", ",") if opts.ref_line is not None else ""
                )
                self.chart_title_edit.setText(opts.title)
                self.chart_unit_edit.setText(opts.unit)
                self.svg_source_check.setChecked(bool(data["svg_source"]))

                self.width_combo.setCurrentText(data["width"])
                p_idx = self.preset_combo.findData(data["preset"])
                if p_idx >= 0:
                    self.preset_combo.setCurrentIndex(p_idx)
                a_idx = self.align_combo.findData(data["align"])
                if a_idx >= 0:
                    self.align_combo.setCurrentIndex(a_idx)
                self.frame_check.setChecked(bool(data["rahmen"]))
                self.caption_edit.setText(data["caption"])
                self.source_edit.setText(data["quelle"])
                return

            m_div = _RE_DIAGRAMM_DIV.match(raw)
            if m_div:
                self.tabs.setCurrentIndex(0)
                data = parse_diagramm_div(m_div)
                self.code_edit.setPlainText(data["mermaid"])
                self.width_combo.setCurrentText(data["width"])
                p_idx = self.preset_combo.findData(data["preset"])
                if p_idx >= 0:
                    self.preset_combo.setCurrentIndex(p_idx)
                a_idx = self.align_combo.findData(data["align"])
                if a_idx >= 0:
                    self.align_combo.setCurrentIndex(a_idx)
                self.frame_check.setChecked(bool(data["rahmen"]))
                self.caption_edit.setText(data["caption"])
                self.source_edit.setText(data["quelle"])
                return

            m_fence = _RE_MERMAID_FENCE.match(raw)
            if m_fence:
                self.tabs.setCurrentIndex(0)
                self.code_edit.setPlainText(m_fence.group(1).strip())
            else:
                self.tabs.setCurrentIndex(0)
                self.code_edit.setPlainText(raw)
        finally:
            self._loading = False

    def _build_mermaid_djot(self) -> str:
        code = self.code_edit.toPlainText().strip()
        if not code:
            return ""
        preset = str(self.preset_combo.currentData() or "print")
        width = _normalize_dim(self.width_combo.currentText()) or "90%"
        align = str(self.align_combo.currentData() or ".zentriert")
        rahmen = self.frame_check.isChecked()

        attrs: list[str] = []
        if align:
            attrs.append(align)
        attrs.append(_format_djot_attr("width", width))
        if preset != "print":
            attrs.append(f"stil={preset}")
        if rahmen:
            attrs.append("rahmen=true")

        # Natives Djot: Attributzeile direkt VOR ::: diagramm (100 % jotdown- & Kapsel-konform)
        lines = [
            f"{{{ ' '.join(attrs) }}}",
            "::: diagramm",
            "```mermaid",
            code,
            "```",
        ]
        cap = self.caption_edit.text().strip()
        src = self.source_edit.text().strip()
        if cap or src:
            lines.append("")
            if cap:
                lines.append(cap)
            if src:
                if not re.match(r"^(Quellen?|Abbildungsnachweis|Bildnachweis)\s*:", src, re.IGNORECASE):
                    src = f"Quelle: {src}"
                lines.append(src)
        lines.append(":::")
        return "\n".join(lines)

    def _build_chart_djot(self) -> str:
        tbl = self._read_table_data()
        if tbl.is_empty:
            return ""
        opts = self._current_chart_options()
        csv_body = serialize_chart_csv(tbl)
        if not csv_body:
            return ""

        preset = opts.normalized_style()
        width = _normalize_dim(self.width_combo.currentText()) or "90%"
        align = str(self.align_combo.currentData() or ".zentriert")
        rahmen = self.frame_check.isChecked()

        attrs: list[str] = [f"typ={opts.normalized_type()}"]
        if preset != "print":
            attrs.append(f"stil={preset}")
        if align:
            attrs.append(align)
        attrs.append(_format_djot_attr("width", width))
        if rahmen:
            attrs.append("rahmen=true")
        if opts.stacked and opts.normalized_type() in ("saeulen", "balken"):
            attrs.append("gestapelt=ja")
        if opts.donut and opts.normalized_type() == "kreis":
            attrs.append("donut=ja")
        if opts.area and opts.normalized_type() == "linie":
            attrs.append("flaeche=ja")
        if not opts.hatch:
            attrs.append("schraffur=nein")
        if opts.patterns:
            attrs.append(_format_djot_attr("muster", ",".join(opts.patterns)))
        if opts.show_values:
            attrs.append("werte=ja")
        if opts.show_minmax:
            attrs.append("minmax=ja")
        if opts.show_mean:
            attrs.append("mittelwert=ja")
        if opts.ref_line is not None:
            attrs.append(_format_djot_attr("referenz", f"{opts.ref_line:g}"))
        if opts.title:
            attrs.append(_format_djot_attr("titel", opts.title))
        if opts.unit:
            attrs.append(_format_djot_attr("einheit", opts.unit))
        if self.svg_source_check.isChecked():
            attrs.append("svg_quelle=ja")

        # Natives Djot + ```csv-Codeblock (100 % jotdown-, Kapsel- & Lektorat-konform)
        lines = [
            f"{{{ ' '.join(attrs) }}}",
            "::: chart",
            "```csv",
            csv_body,
            "```",
        ]
        cap = self.caption_edit.text().strip()
        src = self.source_edit.text().strip()
        if cap or src:
            lines.append("")
            if cap:
                lines.append(cap)
            if src:
                if not re.match(r"^(Quellen?|Abbildungsnachweis|Bildnachweis)\s*:", src, re.IGNORECASE):
                    src = f"Quelle: {src}"
                lines.append(src)
        lines.append(":::")
        return "\n".join(lines)

    def build_djot(self) -> str:
        if self.tabs.currentIndex() == 1:
            return self._build_chart_djot()
        return self._build_mermaid_djot()

    def _export_svg_file(self) -> None:
        is_chart = self.tabs.currentIndex() == 1
        svg_xml = self._last_chart_svg if is_chart else self._last_mermaid_svg
        if not svg_xml:
            QMessageBox.information(self, "Kein SVG", "Bitte zuerst ein gültiges Diagramm erstellen.")
            return
        base_dir = _resolve_base_dir(self.ctx)
        start_dir = str((base_dir / "bilder") if base_dir else Path.home())
        if base_dir:
            (base_dir / "bilder").mkdir(parents=True, exist_ok=True)
        default_name = "daten_diagramm.svg" if is_chart else "diagramm.svg"
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Diagramm als SVG speichern",
            str(Path(start_dir) / default_name),
            "SVG-Vektorgrafik (*.svg)",
        )
        if not out_file:
            return
        try:
            Path(out_file).write_text(svg_xml, encoding="utf-8")
            QMessageBox.information(self, "SVG gespeichert", f"Diagramm gespeichert:\n{out_file}")
        except OSError as exc:
            QMessageBox.critical(self, "Speicherfehler", str(exc))

    def _on_accept(self) -> None:
        djot = self.build_djot()
        if not djot:
            msg = (
                "Bitte gib zuerst Tabellendaten ein oder lade eine Datei."
                if self.tabs.currentIndex() == 1
                else "Bitte gib zuerst Mermaid-Code ein."
            )
            QMessageBox.warning(self, "Leeres Diagramm", msg)
            return
        self.result_djot = djot
        self.config["preset"] = str(self.preset_combo.currentData() or "print")
        self.config["width"] = _normalize_dim(self.width_combo.currentText()) or "90%"
        self.config["align"] = str(self.align_combo.currentData() or ".zentriert")
        self.config["frame"] = self.frame_check.isChecked()
        self.config["mmdc_path"] = self.mmdc_edit.text().strip()
        self.config["prefer_sidecar"] = self.prefer_sidecar_check.isChecked()
        self.config["chart_hatch"] = self.chart_hatch_check.isChecked()
        self.config["chart_svg_source"] = self.svg_source_check.isChecked()
        self.ctx.save_config(self.config)
        self.accept()


# -----------------------------------------------------------------------------
# 4. Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def _describe_diagramm_capsule(raw_text: str, _span: Any) -> tuple[str, str]:
    m = _RE_DIAGRAMM_DIV.match(raw_text.strip())
    if not m:
        return "❖ Diagramm", "Doppelklick zum Bearbeiten"
    data = parse_diagramm_div(m)
    dtype_lbl, _cnt, desc = inspect_mermaid(data["mermaid"])
    cap = f" · {data['caption'][:36]}" if data["caption"] else ""
    return f"❖ {dtype_lbl}", f"{desc}{cap}"


def _hover_diagramm_html(info: Any) -> str | None:
    if not isinstance(info, dict):
        return None
    raw = str(info.get("text", "")).strip()
    m = _RE_DIAGRAMM_DIV.match(raw)
    if not m:
        return None
    data = parse_diagramm_div(m)
    dtype_lbl, _cnt, desc = inspect_mermaid(data["mermaid"])
    cap = f"<br><i>{html_lib.escape(data['caption'])}</i>" if data["caption"] else ""
    return (
        f"<b>❖ {html_lib.escape(dtype_lbl)}</b><br>"
        f"{html_lib.escape(desc)} · Breite {html_lib.escape(data['width'])}{cap}<br>"
        "<span style='color:#777; font-size:11px;'>Doppelklick / Strg+Klick: In Diagramm-Werkstatt bearbeiten</span>"
    )


def _describe_chart_capsule(raw_text: str, _span: Any) -> tuple[str, str]:
    m = _RE_CHART_DIV.match(raw_text.strip())
    if not m:
        return "◔ Daten-Diagramm", "Doppelklick zum Bearbeiten"
    data = parse_chart_div(m)
    ctype_lbl, desc = inspect_chart(data["table"], data["options"])
    title_hint = data["options"].title or data["caption"]
    extra = f" · {title_hint[:34]}" if title_hint else ""
    return f"◔ {ctype_lbl}{extra}", desc


def _hover_chart_html(info: Any) -> str | None:
    if not isinstance(info, dict):
        return None
    raw = str(info.get("text", "")).strip()
    m = _RE_CHART_DIV.match(raw)
    if not m:
        return None
    data = parse_chart_div(m)
    opts: ChartOptions = data["options"]
    ctype_lbl, desc = inspect_chart(data["table"], opts)
    title_txt = opts.title or data["caption"]
    cap = f"<br><i>{html_lib.escape(title_txt)}</i>" if title_txt else ""
    return (
        f"<b>◔ {html_lib.escape(ctype_lbl)}</b><br>"
        f"{html_lib.escape(desc)} · Breite {html_lib.escape(data['width'])}{cap}<br>"
        "<span style='color:#777; font-size:11px;'>Doppelklick / Strg+Klick: In Daten-Werkstatt bearbeiten</span>"
    )


def register(ctx) -> None:
    """Einstiegspunkt der Diagramm- & Daten-Werkstatt."""
    open_dialogs: list[DiagramEditorDialog] = []

    def open_diagram_dialog(initial_text: str = "", *, initial_tab: int = 0) -> None:
        sel = initial_text or ctx.get_selection().strip()
        dlg = DiagramEditorDialog(ctx, initial_text=sel, initial_tab=initial_tab, parent=ctx.window)
        open_dialogs.append(dlg)
        try:
            if dlg.exec() and dlg.result_djot:
                snippet = f"\n\n{dlg.result_djot}\n\n"
                if sel:
                    ctx.replace_selection(snippet)
                else:
                    ctx.insert_text(snippet)
                ctx.show_status("Diagramm eingefügt.", 3000)
        finally:
            if dlg in open_dialogs:
                open_dialogs.remove(dlg)

    def _edit_diagramm_element(info: Any) -> bool:
        if not isinstance(info, dict):
            return False
        raw_text = str(info.get("text", "")).strip()
        start = info.get("start")
        end = info.get("end")
        tab = 1 if _RE_CHART_DIV.match(raw_text) else 0
        dlg = DiagramEditorDialog(ctx, initial_text=raw_text, initial_tab=tab, parent=ctx.window)
        open_dialogs.append(dlg)
        try:
            if dlg.exec() and dlg.result_djot:
                editor = ctx.editor
                if isinstance(start, int) and isinstance(end, int) and end >= start:
                    cur = editor.textCursor()
                    doc_max = max(0, editor.document().characterCount() - 1)
                    lo = max(0, min(start, doc_max))
                    hi = max(lo, min(end, doc_max))
                    raw_slice = editor.toPlainText()
                    had_nl = hi > lo and hi <= len(raw_slice) and raw_slice[lo:hi].endswith("\n")
                    replacement = dlg.result_djot.strip() + ("\n" if had_nl else "")
                    cur.beginEditBlock()
                    cur.setPosition(lo)
                    cur.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
                    cur.insertText(replacement)
                    cur.endEditBlock()
                    editor.setTextCursor(cur)
                    analyzer = getattr(ctx, "analyzer", None)
                    if analyzer is not None:
                        analyzer.reparse_now()
                else:
                    ctx.replace_selection(f"\n{dlg.result_djot}\n")
                ctx.show_status("Diagramm aktualisiert.", 3000)
        finally:
            if dlg in open_dialogs:
                open_dialogs.remove(dlg)
        return True

    def _export_preprocess(djot_text: str, options: Any = None) -> str:
        cfg = ctx.load_config({"preset": "print", "mmdc_path": "", "prefer_sidecar": False})
        return preprocess_diagramme_djot(
            djot_text,
            options,
            default_preset=str(cfg.get("preset", "print")),
            mmdc_path=str(cfg.get("mmdc_path", "")),
            prefer_sidecar=bool(cfg.get("prefer_sidecar", False)),
        )

    ctx.register_export_preprocessor(_export_preprocess, priority=30)

    # Mermaid-Hooks (::: diagramm)
    ctx.register_capsule_provider("diagramm", label_fn=_describe_diagramm_capsule, icon="❖")
    ctx.register_element_handler("div:diagramm", _edit_diagramm_element)
    ctx.register_hover_provider("div:diagramm", _hover_diagramm_html)

    # Daten-Diagramm-Hooks (::: chart)
    ctx.register_capsule_provider("chart", label_fn=_describe_chart_capsule, icon="◔")
    ctx.register_element_handler("div:chart", _edit_diagramm_element)
    ctx.register_hover_provider("div:chart", _hover_chart_html)

    ctx.add_command(
        title="Diagramm- & Daten-Werkstatt öffnen…",
        callback=open_diagram_dialog,
        shortcut="Ctrl+Alt+D",
        keywords=(
            "diagramm mermaid chart daten csv tsv excel calc xlsx ods "
            "saeulen balken linie kreis donut streu zeitspanne flowchart sequenz mindmap timeline stammbaum"
        ),
    )

    ctx.add_panel_button(
        "tools",
        "❖ Diagramm / Daten…",
        open_diagram_dialog,
        tooltip="Mermaid- & Daten-Diagramme (CSV/Excel/Calc) offline erstellen & als SVG einfügen (Strg+Alt+D)",
    )

    def _on_context_menu(menu, _editor) -> None:
        act_mmd = QAction("❖ Diagramm / Mermaid einfügen…", menu)
        act_mmd.triggered.connect(lambda: open_diagram_dialog(initial_tab=0))
        menu.addAction(act_mmd)
        act_chart = QAction("◔ Daten-Diagramm (CSV / Excel) einfügen…", menu)
        act_chart.triggered.connect(lambda: open_diagram_dialog(initial_tab=1))
        menu.addAction(act_chart)

    ctx.add_context_menu_hook(_on_context_menu)

    def _cleanup() -> None:
        for dlg in list(open_dialogs):
            try:
                dlg.close()
            except Exception:
                pass
        open_dialogs.clear()

    ctx.on_unload(_cleanup)
