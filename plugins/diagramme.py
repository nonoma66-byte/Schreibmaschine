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

from PySide6.QtCore import QByteArray, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QPainter, QPixmap, QTextCursor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.mermaid_svg import inspect_mermaid, render_mermaid_to_svg

PLUGIN_META = {
    "name": "Diagramm- & Mermaid-Werkstatt",
    "version": "1.0",
    "category": "Quellen & Medien",
    "description": (
        "100 % offline Mermaid-Diagramme (Flussdiagramme, TaxoLang-Stammbäume, "
        "Sequenzdiagramme, Mindmaps, Zeitleisten) als gestochen scharfe SVG-Abbildungen "
        "für PDF (Typst), HTML, ePub & Word – mit Live-Vorschau und optionalem Sidecar (mmdc)."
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

_RE_DIAGRAMM_DIV = re.compile(
    r"^:::\s*diagramm(?:\s*\{([^}]*)\})?\s*\n(.*?)\n:::\s*$",
    re.MULTILINE | re.DOTALL,
)
_RE_MERMAID_FENCE = re.compile(
    r"^`{3,}\s*mermaid[ \t]*\r?\n(.*?)\r?\n`{3,}[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_RE_ANY_FENCE = re.compile(r"(^`{3,}.*?^`{3,}[ \t]*$)", re.MULTILINE | re.DOTALL)
_RE_BARE_SAFE = re.compile(r"^[A-Za-z0-9_:-]+$")
_RE_DIM_NORM = re.compile(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*(%|cm|mm|pt|in|px|em|rem)?\s*$", re.IGNORECASE)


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
        # Defensiver Rückfall auf den eingebauten Offline-Renderer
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
# 2. Parser & Export-Preprocessor (::: diagramm & ```mermaid)
# -----------------------------------------------------------------------------
def parse_diagramm_div(match: re.Match) -> dict[str, Any]:
    attrs_raw = match.group(1) or ""
    body = match.group(2) or ""

    width = "90%"
    align = ".zentriert"
    preset = "print"
    rahmen = False

    m_w = re.search(r'width\s*=\s*"?([0-9]+(?:[.,][0-9]+)?(?:%|cm|mm|pt|px|em))"?', attrs_raw, re.IGNORECASE)
    if m_w:
        width = _normalize_dim(m_w.group(1))
    if re.search(r"\.links\b", attrs_raw):
        align = ".links"
    elif re.search(r"\.rechts\b", attrs_raw):
        align = ".rechts"
    elif re.search(r"\.zentriert\b", attrs_raw):
        align = ".zentriert"

    m_st = re.search(r'(?:stil|theme|preset)\s*=\s*"?([A-Za-z_-]+)"?', attrs_raw, re.IGNORECASE)
    if m_st:
        st_val = m_st.group(1).strip().lower()
        if st_val in ("print", "pastel", "tech"):
            preset = st_val

    if re.search(r"rahmen\s*=\s*true", attrs_raw, re.IGNORECASE):
        rahmen = True
    elif re.search(r"rahmen\s*=\s*false|\.(?:ohne-rahmen|no-frame)\b", attrs_raw, re.IGNORECASE):
        rahmen = False

    m_fence = _RE_MERMAID_FENCE.search(body)
    if m_fence:
        mermaid_src = m_fence.group(1).strip()
        rest_text = (body[: m_fence.start()] + "\n" + body[m_fence.end() :]).strip()
    else:
        # Erlaubt auch direkten Mermaid-Inhalt ohne Code-Fence im ::: diagramm-Block
        paragraphs = re.split(r"\n[ \t]*\n+", body.strip()) if body.strip() else []
        mermaid_src = paragraphs[0].strip() if paragraphs else ""
        rest_text = "\n".join(p.strip() for p in paragraphs[1:] if p.strip())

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

    return {
        "mermaid": mermaid_src,
        "width": width,
        "align": align,
        "preset": preset,
        "rahmen": rahmen,
        "caption": " ".join(cap_lines),
        "quelle": " ".join(quelle_lines),
    }


def _export_cache_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "schreibmaschine_diagrams"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_temp_svg(svg_xml: str, key_seed: str) -> Path:
    digest = hashlib.sha1(key_seed.encode("utf-8")).hexdigest()[:14]
    out_path = _export_cache_dir() / f"sm_diag_{digest}.svg"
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
    """Rendert ::: diagramm und ```mermaid vor Pandoc zu lokalen SVG-Abbildungen."""
    if "diagramm" not in djot_text and "mermaid" not in djot_text:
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
        svg_path = _write_temp_svg(svg_xml, f"{data['preset']}:{data['mermaid']}")
        return "\n\n" + _build_djot_img_from_svg(
            svg_path,
            caption=data["caption"],
            width=data["width"],
            align=data["align"],
            rahmen=data["rahmen"],
            quelle=data["quelle"],
        ) + "\n\n"

    # 1. Zuerst explizite ::: diagramm-Blöcke ersetzen
    text = _RE_DIAGRAMM_DIV.sub(_rep_div, djot_text)

    # 2. Danach alleinstehende ```mermaid-Blöcke (z. B. aus TaxoLang-Import!) ersetzen,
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
        svg_path = _write_temp_svg(svg_xml, f"{default_preset}:{mmd_src}")
        return "\n\n" + _build_djot_img_from_svg(
            svg_path,
            caption="",
            width="95%",
            align=".zentriert",
            rahmen=False,
        ) + "\n\n"

    return _RE_ANY_FENCE.sub(_rep_any_fence, text)


# -----------------------------------------------------------------------------
# 3. Diagramm-Editor-Dialog (Split-Ansicht + Live-SVG-Vorschau)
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


class DiagramEditorDialog(QDialog):
    """Split-Editor für Mermaid-Diagramme mit sofortiger 100 %-Offline-SVG-Vorschau."""

    def __init__(self, ctx: Any, initial_text: str = "", parent=None):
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
            }
        )
        self._loading: bool = False
        self._last_svg: str = ""
        self.result_djot: str = ""

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(150)
        self._preview_timer.timeout.connect(self._render_live_preview)

        self.setWindowTitle("Diagramm- & Mermaid-Werkstatt")
        self.resize(920, 680)

        self._build_ui()
        if initial_text.strip():
            self._prefill_from_text(initial_text.strip())
        else:
            self.code_edit.setPlainText(TEMPLATES[0][1])
        self._render_live_preview()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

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
        root.addLayout(top_bar)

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

        splitter.setSizes([380, 520])
        root.addWidget(splitter, 1)

        # Optionen-Formular
        form = QFormLayout()
        form.setSpacing(6)

        style_row = QHBoxLayout()
        self.preset_combo = QComboBox()
        for label, key in PRESET_OPTIONS:
            self.preset_combo.addItem(label, userData=key)
        p_idx = self.preset_combo.findData(str(self.config.get("preset", "print")))
        self.preset_combo.setCurrentIndex(p_idx if p_idx >= 0 else 0)
        self.preset_combo.currentIndexChanged.connect(self._on_style_changed)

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
        self.caption_edit.setPlaceholderText("Optionale Abbildungsunterschrift (z. B. Ablauf des Lektorats)")
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("Optionale Quelle (z. B. Eigene Darstellung)")
        cap_row.addWidget(self.caption_edit, 2)
        cap_row.addWidget(QLabel("  Quelle:"))
        cap_row.addWidget(self.source_edit, 1)
        form.addRow("Unterschrift:", cap_row)

        sidecar_row = QHBoxLayout()
        self.mmdc_edit = QLineEdit(str(self.config.get("mmdc_path", "")))
        self.mmdc_edit.setPlaceholderText("Optional: Pfad zu mmdc (Mermaid-CLI für Gantt, ER, State, Class)")
        btn_mmdc_browse = QPushButton("…")
        btn_mmdc_browse.setMaximumWidth(32)
        btn_mmdc_browse.clicked.connect(self._browse_mmdc)
        self.prefer_sidecar_check = QCheckBox("mmdc bevorzugen")
        self.prefer_sidecar_check.setChecked(bool(self.config.get("prefer_sidecar", False)))
        self.prefer_sidecar_check.toggled.connect(self._on_style_changed)

        sidecar_row.addWidget(self.mmdc_edit, 1)
        sidecar_row.addWidget(btn_mmdc_browse)
        sidecar_row.addWidget(self.prefer_sidecar_check)
        form.addRow("Sidecar (optional):", sidecar_row)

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

    def _browse_mmdc(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "mmdc-Programm wählen", "", "Ausführbare Dateien (*.exe *.cmd *.bat *);;Alle Dateien (*.*)")
        if p:
            self.mmdc_edit.setText(p)
            self._render_live_preview()

    def _on_code_changed(self) -> None:
        if self._loading:
            return
        self._preview_timer.start()

    def _on_style_changed(self) -> None:
        if self._loading:
            return
        self._render_live_preview()

    def _render_live_preview(self) -> None:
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
            self._last_svg = svg_xml
            max_w = max(440, self.scroll_area.viewport().width() - 24)
            self.svg_widget.set_svg_xml(svg_xml, max_w=max_w)
            self.status_lbl.setText(f"{dtype_lbl} · {desc}")
        else:
            self._last_svg = ""
            self.svg_widget.set_svg_xml(None)
            self.status_lbl.setText(warn or "Vorschau nicht verfügbar.")

    def _prefill_from_text(self, raw: str) -> None:
        self._loading = True
        try:
            m_div = _RE_DIAGRAMM_DIV.match(raw)
            if m_div:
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
            else:
                m_fence = _RE_MERMAID_FENCE.match(raw)
                if m_fence:
                    self.code_edit.setPlainText(m_fence.group(1).strip())
                else:
                    self.code_edit.setPlainText(raw)
        finally:
            self._loading = False

    def build_djot(self) -> str:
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

        lines = [
            f"::: diagramm {{{' '.join(attrs)}}}",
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

    def _export_svg_file(self) -> None:
        if not self._last_svg:
            QMessageBox.information(self, "Kein SVG", "Bitte zuerst ein gültiges Diagramm erstellen.")
            return
        base_dir = _resolve_base_dir(self.ctx)
        start_dir = str((base_dir / "bilder") if base_dir else Path.home())
        if base_dir:
            (base_dir / "bilder").mkdir(parents=True, exist_ok=True)
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Diagramm als SVG speichern",
            str(Path(start_dir) / "diagramm.svg"),
            "SVG-Vektorgrafik (*.svg)",
        )
        if not out_file:
            return
        try:
            Path(out_file).write_text(self._last_svg, encoding="utf-8")
            QMessageBox.information(self, "SVG gespeichert", f"Diagramm gespeichert:\n{out_file}")
        except OSError as exc:
            QMessageBox.critical(self, "Speicherfehler", str(exc))

    def _on_accept(self) -> None:
        djot = self.build_djot()
        if not djot:
            QMessageBox.warning(self, "Leeres Diagramm", "Bitte gib zuerst Mermaid-Code ein.")
            return
        self.result_djot = djot
        self.config["preset"] = str(self.preset_combo.currentData() or "print")
        self.config["width"] = _normalize_dim(self.width_combo.currentText()) or "90%"
        self.config["align"] = str(self.align_combo.currentData() or ".zentriert")
        self.config["frame"] = self.frame_check.isChecked()
        self.config["mmdc_path"] = self.mmdc_edit.text().strip()
        self.config["prefer_sidecar"] = self.prefer_sidecar_check.isChecked()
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


def register(ctx) -> None:
    """Einstiegspunkt der Diagramm- & Mermaid-Werkstatt."""
    open_dialogs: list[DiagramEditorDialog] = []

    def open_diagram_dialog(initial_text: str = "") -> None:
        sel = initial_text or ctx.get_selection().strip()
        dlg = DiagramEditorDialog(ctx, initial_text=sel, parent=ctx.window)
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
        dlg = DiagramEditorDialog(ctx, initial_text=raw_text, parent=ctx.window)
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
    ctx.register_capsule_provider("diagramm", label_fn=_describe_diagramm_capsule, icon="❖")
    ctx.register_element_handler("div:diagramm", _edit_diagramm_element)
    ctx.register_hover_provider("div:diagramm", _hover_diagramm_html)

    ctx.add_command(
        title="Diagramm-Werkstatt (Mermaid) öffnen…",
        callback=open_diagram_dialog,
        shortcut="Ctrl+Alt+D",
        keywords="diagramm mermaid flowchart flussdiagramm sequenz mindmap timeline stammbaum",
    )

    ctx.add_panel_button(
        "tools",
        "❖ Diagramm / Mermaid…",
        open_diagram_dialog,
        tooltip="Mermaid-Diagramme offline erstellen & als SVG einfügen (Strg+Alt+D)",
    )

    def _on_context_menu(menu, _editor) -> None:
        act = QAction("❖ Diagramm / Mermaid einfügen…", menu)
        act.triggered.connect(lambda: open_diagram_dialog())
        menu.addAction(act)

    ctx.add_context_menu_hook(_on_context_menu)

    def _cleanup() -> None:
        for dlg in list(open_dialogs):
            try:
                dlg.close()
            except Exception:
                pass
        open_dialogs.clear()

    ctx.on_unload(_cleanup)
