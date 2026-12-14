"""
Umschaltbare Papier-Lesevorschau für SchreibmaschinePY (Spec 013 / Issue #2 F3).

- Nutzt das native Rust-Modul `djot_core` (`jotdown::html::render_to_string`) mit
  sicherem Python-Fallback (`core/djot_engine.render_html`) — kein QtWebEngine!
- Registriert sich vollständig entkoppelt über `ctx.register_view_mode("papier_vorschau", ..., shortcut="F5")`
  und fügt einen Schnell-Button im Ansicht-Panel hinzu.
- Unterstützt Theme-Look, Buch-Serif vs. Schreibmaschine, Blocksatz, Zoom,
  Lektorat-Umschalter (Reinfassung vs. Änderungen sichtbar), YAML-Titelkopf,
  Ausrichtungen (`zentriert`/`rechts`/`hinweis`), Feinsatz-Klassen, lokale Bilder,
  klickbare Fußnoten, BibTeX-Kurzbelege und Offline-`=typst`-Tabellen.
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from core.djot_engine import render_html as djot_render_html

PLUGIN_META = {
    "name": "Papier-Lesevorschau",
    "version": "1.0",
    "category": "Optik & UI",
    "description": (
        "Blitzschnelle, umschaltbare Papier-Lesevorschau (F5) im aktuellen Theme — "
        "powered by jotdown (djot_core), mit Reinfassung-/Lektorats-Umschalter, "
        "Buch-Serif/Schreibmaschine, Blocksatz, Zoom, Bildern, Tabellen, Fußnoten & BibTeX."
    ),
}

DEFAULT_CONFIG: dict[str, Any] = {
    "font_mode": "serif",      # "serif" | "mono"
    "justify": True,
    "editorial_mode": "clean", # "clean" (Reinfassung) | "tracked" (Änderungen sichtbar)
    "zoom_pct": 100,
    "resolve_citations": True,
}

_COMMENT_RE = re.compile(r"\{%(.*?)%\}", re.DOTALL)
_DELETE_RE = re.compile(r"\{-(.*?)-\}", re.DOTALL)
_INSERT_RE = re.compile(r"\{\+(.*?)\+\}", re.DOTALL)
_TYPST_BLOCK_RE = re.compile(
    r"(?m)^(?P<fence>`{3,})\s*=typst[ \t]*\r?\n(?P<body>.*?)\r?\n(?P=fence)[ \t]*$",
    re.DOTALL,
)
_CITE_RE = re.compile(r"\[([^\[\]]*@[A-Za-z0-9_.:-]+[^\[\]]*)\]")
_CITE_KEY_RE = re.compile(r"@([A-Za-z0-9_.:-]+)")


def extract_yaml_and_body(text: str) -> tuple[dict[str, Any], str]:
    """Trennt optionales YAML-Frontmatter sauber vom Djot-Fließtext."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            raw_yaml = "".join(lines[1:idx])
            body = "".join(lines[idx + 1 :])
            try:
                parsed = yaml.safe_load(raw_yaml)
                meta = parsed if isinstance(parsed, dict) else {}
            except Exception:
                meta = {}
            return meta, body
    return {}, text


def load_bib_short_map(bib_path: Path | None) -> dict[str, str]:
    """Erzeugt eine leichte Map key -> 'Nachname, Jahr' aus literatur.bib."""
    if bib_path is None or not bib_path.is_file():
        return {}
    try:
        from ui.bib_dialog import parse_bib_entries

        entries = parse_bib_entries(bib_path)
    except Exception:
        return {}

    out: dict[str, str] = {}
    for entry in entries:
        key = str(entry.get("key") or "").strip()
        if not key:
            continue
        author = str(entry.get("author") or entry.get("editor") or "").strip()
        year = str(entry.get("year") or entry.get("date") or "").strip()
        short_author = ""
        if author:
            first = re.split(r"\s+and\s+|;", author, maxsplit=1)[0].strip()
            if "," in first:
                short_author = first.split(",", 1)[0].strip()
            else:
                parts = first.split()
                short_author = parts[-1] if parts else first
        if short_author and year:
            out[key] = f"{short_author}, {year}"
        elif short_author:
            out[key] = short_author
        elif entry.get("title"):
            out[key] = str(entry["title"])[:36]
    return out


def _render_typst_table_to_html(body: str) -> str:
    """Wandelt einen =typst-Tabellenblock offline über core/tables.py in ein lesbares HTML-<table> um."""
    try:
        from core.tables import parse_typst_table_block

        tbl = parse_typst_table_block(body)
        if tbl is not None and tbl.rows:
            rows_html: list[str] = []
            h_count = max(0, int(getattr(tbl, "header_rows", 1)))
            for r_idx, row in enumerate(tbl.rows):
                tag = "th" if r_idx < h_count else "td"
                cells = []
                for cell in row:
                    if getattr(cell, "covered", False):
                        continue
                    attrs = []
                    cs = int(getattr(cell, "colspan", 1) or 1)
                    rs = int(getattr(cell, "rowspan", 1) or 1)
                    if cs > 1:
                        attrs.append(f'colspan="{cs}"')
                    if rs > 1:
                        attrs.append(f'rowspan="{rs}"')
                    attr_s = (" " + " ".join(attrs)) if attrs else ""
                    txt = html.escape(str(getattr(cell, "text", "") or ""))
                    cells.append(f"<{tag}{attr_s}>{txt}</{tag}>")
                rows_html.append("<tr>" + "".join(cells) + "</tr>")
            cap = str(getattr(tbl, "caption", "") or "").strip()
            cap_html = f'<p class="tbl-cap"><em>{html.escape(cap)}</em></p>' if cap else ""
            return f'{cap_html}<table class="sm-table">{"".join(rows_html)}</table>'
    except Exception:
        pass
    return (
        '<div class="typst-placeholder">'
        "<em>[Typst-Satzblock — wird im PDF-Export exakt gesetzt]</em>"
        "</div>"
    )


def prepare_djot_for_preview(
    djot_text: str,
    *,
    editorial_mode: str = "clean",
    bib_map: dict[str, str] | None = None,
) -> tuple[dict[str, Any], str]:
    """
    Bereitet Djot für die schnelle HTML-Lesevorschau auf (ohne das Manuskript zu verändern):
    - YAML-Frontmatter extrahieren
    - =typst-Blöcke (Tabellen -> HTML-Table, sonstige -> dezenter Hinweis)
    - Lektorats-Modus: 'clean' (Reinfassung) vs. 'tracked' (Änderungen & Notizen sichtbar)
    - Optionale BibTeX-Kurzbelege für [@key]
    """
    meta, body = extract_yaml_and_body(djot_text)

    # 1. =typst-Blöcke über =html-Raw-Block in der Vorschau sauber anzeigen
    def _repl_typst(m: re.Match) -> str:
        rendered = _render_typst_table_to_html(m.group("body"))
        return f"\n``` =html\n{rendered}\n```\n"

    body = _TYPST_BLOCK_RE.sub(_repl_typst, body)

    # 2. Lektorats-Markierungen je nach Modus
    if editorial_mode == "clean":
        body = _COMMENT_RE.sub("", body)
        body = _DELETE_RE.sub("", body)
        body = _INSERT_RE.sub(lambda m: m.group(1), body)
    else:
        def _repl_comment(m: re.Match) -> str:
            txt = html.escape(m.group(1).strip())
            if not txt:
                return ""
            return f'`<span class="ed-note">💬 {txt}</span>`{{=html}}'

        body = _COMMENT_RE.sub(_repl_comment, body)

    # 3. Optionale BibTeX-Kurzbelege ([@key] -> (Müller, 2024))
    if bib_map:
        def _repl_cite(m: re.Match) -> str:
            inner = m.group(1)
            replaced_any = False

            def _sub_key(km: re.Match) -> str:
                nonlocal replaced_any
                k = km.group(1)
                if k in bib_map:
                    replaced_any = True
                    return bib_map[k]
                return km.group(0)

            resolved = _CITE_KEY_RE.sub(_sub_key, inner)
            if not replaced_any:
                return m.group(0)
            return f'`<span class="bib-cite">({html.escape(resolved)})</span>`{{=html}}'

        body = _CITE_RE.sub(_repl_cite, body)

    return meta, body


def postprocess_preview_html(raw_html: str, *, theme: Any, max_img_width: int = 560) -> str:
    """Passt jotdown-HTML an QTextBrowsers CSS-Subset an (Ausrichtungen, Feinsatz, Bildbreiten)."""
    out = raw_html

    # QTextBrowser versteht `text-align` auf <div align="..."> zuverlässiger als verschachteltes CSS
    out = re.sub(
        r'<div\s+class="([^"]*\bzentriert\b[^"]*)"\s*>',
        r'<div class="\1" align="center" style="text-align:center;">',
        out,
    )
    out = re.sub(
        r'<div\s+class="([^"]*\brechts\b[^"]*)"\s*>',
        r'<div class="\1" align="right" style="text-align:right;">',
        out,
    )
    out = re.sub(
        r'<div\s+class="([^"]*\blinks\b[^"]*)"\s*>',
        r'<div class="\1" align="left" style="text-align:left;">',
        out,
    )

    # Feinsatz-Spans QTextBrowser-freundlich hervorheben
    out = re.sub(
        r'<span\s+class="([^"]*\bunterstrichen\b[^"]*)"\s*>',
        r'<span class="\1" style="text-decoration:underline;">',
        out,
    )
    out = re.sub(
        r'<span\s+class="([^"]*\bkapitaelchen\b[^"]*)"\s*>',
        r'<span class="\1" style="font-variant:small-caps; letter-spacing:0.6px;">',
        out,
    )
    out = re.sub(
        r'<span\s+class="([^"]*\bversalien\b[^"]*)"\s*>',
        r'<span class="\1" style="text-transform:uppercase; letter-spacing:0.8px;">',
        out,
    )
    out = re.sub(
        r'<span\s+class="([^"]*\bsperren\b[^"]*)"\s*>',
        r'<span class="\1" style="letter-spacing:2px;">',
        out,
    )

    # Bilder auf Lese-Blattbreite begrenzen (QTextBrowser ignoriert teils max-width in CSS)
    def _cap_img(m: re.Match) -> str:
        tag = m.group(0)
        if re.search(r'\bwidth\s*=', tag, re.IGNORECASE):
            return tag
        return tag[:-1] + f' width="{max_img_width}">'

    out = re.sub(r"<img\b[^>]*>", _cap_img, out, flags=re.IGNORECASE)
    return out


def build_preview_html(
    djot_text: str,
    *,
    theme: Any,
    font_mode: str = "serif",
    justify: bool = True,
    editorial_mode: str = "clean",
    zoom_pct: int = 100,
    bib_map: dict[str, str] | None = None,
    editor_font_family: str = "Courier Prime",
) -> str:
    """Erzeugt das fertige, Theme-gestylte HTML-Dokument für die Papier-Lesevorschau."""
    paper_bg = str(getattr(theme, "paper_bg", "#F7F4EC"))
    paper_border = str(getattr(theme, "paper_border", "#C8C1B4"))
    text_fg = str(getattr(theme, "text_fg", "#2B2A27"))
    heading_fg = str(getattr(theme, "heading_fg", "#6B3E26"))
    footnote_fg = str(getattr(theme, "footnote_fg", "#2A6F97"))
    comment_fg = str(getattr(theme, "comment_fg", "#7A746B"))
    highlight_bg = str(getattr(theme, "highlight_bg", "#F3E5AB"))
    code_bg = str(getattr(theme, "code_bg", "#EAE5D9"))
    code_fg = str(getattr(theme, "code_fg", "#3D5A80"))
    insert_fg = str(getattr(theme, "insert_fg", "#2E7D32"))
    delete_fg = str(getattr(theme, "delete_fg", "#B23B3B"))
    accent = str(getattr(theme, "ribbon_accent", heading_fg))

    if not djot_text.strip():
        body_html = (
            f'<p style="color:{comment_fg}; font-style:italic; text-align:center; margin-top:48px;">'
            "Das Blatt ist noch leer — tippe im Editor (F5), um die Lesevorschau zu füllen."
            "</p>"
        )
        banner_html = ""
    else:
        meta, prepped = prepare_djot_for_preview(
            djot_text,
            editorial_mode=editorial_mode,
            bib_map=bib_map,
        )
        raw_html = djot_render_html(prepped)
        body_html = postprocess_preview_html(raw_html, theme=theme)

        title = str(meta.get("title") or meta.get("titel") or "").strip()
        subtitle = str(meta.get("subtitle") or meta.get("untertitel") or "").strip()
        author = str(meta.get("author") or meta.get("autor") or "").strip()
        banner_parts: list[str] = []
        if title:
            banner_parts.append(f'<div class="doc-title">{html.escape(title)}</div>')
        if subtitle:
            banner_parts.append(f'<div class="doc-subtitle">{html.escape(subtitle)}</div>')
        if author:
            banner_parts.append(f'<div class="doc-author">{html.escape(author)}</div>')
        banner_html = (
            f'<div class="doc-banner">{"".join(banner_parts)}</div><hr class="banner-rule">'
            if banner_parts
            else ""
        )

    base_pt = max(9.0, min(26.0, 12.5 * (float(zoom_pct) / 100.0)))
    font_family = (
        "'Georgia', 'Libertinus Serif', 'Times New Roman', serif"
        if font_mode == "serif"
        else f"'{editor_font_family}', 'Consolas', 'Courier New', monospace"
    )
    align_css = "justify" if justify else "left"

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{
    background-color: {paper_bg};
    color: {text_fg};
    font-family: {font_family};
    font-size: {base_pt:.1f}pt;
    line-height: 155%;
    margin: 0;
    padding: 0;
  }}
  .doc-banner {{
    text-align: center;
    margin-bottom: 14px;
  }}
  .doc-title {{
    font-size: {base_pt * 1.65:.1f}pt;
    font-weight: bold;
    color: {heading_fg};
    margin-bottom: 4px;
  }}
  .doc-subtitle {{
    font-size: {base_pt * 1.15:.1f}pt;
    font-style: italic;
    color: {comment_fg};
    margin-bottom: 4px;
  }}
  .doc-author {{
    font-size: {base_pt * 0.95:.1f}pt;
    color: {comment_fg};
  }}
  hr, hr.banner-rule {{
    border: none;
    border-top: 1px solid {paper_border};
    margin: 16px 0;
  }}
  h1 {{ font-size: {base_pt * 1.55:.1f}pt; color: {heading_fg}; margin-top: 20px; margin-bottom: 10px; }}
  h2 {{ font-size: {base_pt * 1.32:.1f}pt; color: {heading_fg}; margin-top: 18px; margin-bottom: 8px; }}
  h3 {{ font-size: {base_pt * 1.15:.1f}pt; color: {heading_fg}; margin-top: 14px; margin-bottom: 6px; }}
  h4, h5, h6 {{ font-size: {base_pt * 1.05:.1f}pt; color: {heading_fg}; margin-top: 12px; margin-bottom: 4px; }}
  p {{
    text-align: {align_css};
    margin-top: 0;
    margin-bottom: 10px;
  }}
  blockquote {{
    margin: 12px 18px;
    padding: 6px 12px;
    border-left: 3px solid {accent};
    color: {comment_fg};
    font-style: italic;
  }}
  code {{
    font-family: 'Consolas', 'Courier New', monospace;
    background-color: {code_bg};
    color: {code_fg};
    padding: 1px 3px;
  }}
  pre {{
    font-family: 'Consolas', 'Courier New', monospace;
    background-color: {code_bg};
    color: {code_fg};
    padding: 10px 12px;
    border: 1px solid {paper_border};
    margin: 10px 0;
  }}
  a {{ color: {footnote_fg}; text-decoration: underline; }}
  mark {{ background-color: {highlight_bg}; color: {text_fg}; }}
  ins {{ color: {insert_fg}; text-decoration: underline; font-weight: bold; }}
  del {{ color: {delete_fg}; text-decoration: line-through; }}
  .ed-note {{
    background-color: {highlight_bg};
    color: {comment_fg};
    font-size: {base_pt * 0.88:.1f}pt;
    font-style: italic;
  }}
  .bib-cite {{
    color: {footnote_fg};
  }}
  .hinweis {{
    background-color: {code_bg};
    border-left: 3px solid {accent};
    padding: 8px 12px;
    margin: 10px 0;
  }}
  .typst-placeholder {{
    background-color: {code_bg};
    color: {comment_fg};
    padding: 8px 12px;
    border: 1px dashed {paper_border};
    margin: 10px 0;
  }}
  table {{
    border-collapse: collapse;
    margin: 12px 0;
    width: 100%;
  }}
  th, td {{
    border: 1px solid {paper_border};
    padding: 5px 8px;
    text-align: left;
  }}
  th {{
    background-color: {code_bg};
    color: {heading_fg};
    font-weight: bold;
  }}
  .tbl-cap {{
    color: {comment_fg};
    font-size: {base_pt * 0.9:.1f}pt;
    margin-bottom: 4px;
  }}
  sup {{ color: {footnote_fg}; }}
</style>
</head>
<body>
{banner_html}
{body_html}
</body>
</html>"""


class _PaperBrowser(QTextBrowser):
    """QTextBrowser mit sicherer Link-Behandlung (externe URLs im Systembrowser) und Doppelklick-Rücksprung."""

    def __init__(self, on_jump_back, parent=None):
        super().__init__(parent)
        self._on_jump_back = on_jump_back
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._handle_anchor)

    def _handle_anchor(self, url: QUrl) -> None:
        scheme = url.scheme().lower()
        if scheme in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return
        frag = url.fragment()
        if frag:
            self.scrollToAnchor(frag)

    def mouseDoubleClickEvent(self, event) -> None:
        if callable(self._on_jump_back):
            self._on_jump_back()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class PaperPreviewWidget(QWidget):
    """Mittlere Papier-Leseansicht (registriert über ctx.register_view_mode)."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._cfg = dict(DEFAULT_CONFIG)
        raw_cfg = ctx.load_config(DEFAULT_CONFIG)
        if isinstance(raw_cfg, dict):
            self._cfg.update(raw_cfg)
        self._bib_cache_key: tuple[str, float] | None = None
        self._bib_cache: dict[str, str] = {}

        self._build_ui()
        self.apply_theme(getattr(ctx, "theme", None))

        # Esc kehrt direkt aus der Lesevorschau in den Editor zurück
        sc_esc = QShortcut(QKeySequence("Escape"), self)
        sc_esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_esc.activated.connect(self._return_to_editor)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Schlanke Kopfleiste
        self.top_bar = QFrame()
        self.top_bar.setObjectName("previewTopBar")
        tb = QHBoxLayout(self.top_bar)
        tb.setContentsMargins(10, 6, 10, 6)
        tb.setSpacing(8)

        self.btn_back = QPushButton("← Editor (F5)")
        self.btn_back.clicked.connect(self._return_to_editor)
        tb.addWidget(self.btn_back)

        self.font_combo = QComboBox()
        self.font_combo.addItem("Buch-Serif", userData="serif")
        self.font_combo.addItem("Schreibmaschine", userData="mono")
        idx_f = self.font_combo.findData(self._cfg.get("font_mode", "serif"))
        if idx_f >= 0:
            self.font_combo.setCurrentIndex(idx_f)
        self.font_combo.currentIndexChanged.connect(self._on_option_changed)
        tb.addWidget(self.font_combo)

        self.ed_combo = QComboBox()
        self.ed_combo.addItem("Reinfassung", userData="clean")
        self.ed_combo.addItem("Lektorat sichtbar", userData="tracked")
        idx_e = self.ed_combo.findData(self._cfg.get("editorial_mode", "clean"))
        if idx_e >= 0:
            self.ed_combo.setCurrentIndex(idx_e)
        self.ed_combo.currentIndexChanged.connect(self._on_option_changed)
        tb.addWidget(self.ed_combo)

        self.chk_justify = QCheckBox("Blocksatz")
        self.chk_justify.setChecked(bool(self._cfg.get("justify", True)))
        self.chk_justify.toggled.connect(self._on_option_changed)
        tb.addWidget(self.chk_justify)

        btn_zm = QPushButton("A−")
        btn_zm.setFixedWidth(34)
        btn_zm.clicked.connect(lambda: self._adjust_zoom(-10))
        self.lbl_zoom = QLabel(f"{int(self._cfg.get('zoom_pct', 100))} %")
        self.lbl_zoom.setMinimumWidth(42)
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_zp = QPushButton("A+")
        btn_zp.setFixedWidth(34)
        btn_zp.clicked.connect(lambda: self._adjust_zoom(10))
        tb.addWidget(btn_zm)
        tb.addWidget(self.lbl_zoom)
        tb.addWidget(btn_zp)

        tb.addStretch()

        self.stats_lbl = QLabel("")
        self.stats_lbl.setObjectName("previewStats")
        tb.addWidget(self.stats_lbl)
        root.addWidget(self.top_bar)

        # Schreibtisch-Rahmen mit zentriertem Papierblatt
        self.desk_frame = QFrame()
        self.desk_frame.setObjectName("previewDesk")
        desk_h = QHBoxLayout(self.desk_frame)
        desk_h.setContentsMargins(24, 18, 24, 18)
        desk_h.setSpacing(0)

        self.browser = _PaperBrowser(on_jump_back=self._jump_back_to_editor)
        self.browser.setObjectName("previewPaper")
        self.browser.setMaximumWidth(780)
        self.browser.setMinimumWidth(360)
        self.browser.setFrameShape(QFrame.Shape.NoFrame)
        desk_h.addStretch(1)
        desk_h.addWidget(self.browser, stretch=6)
        desk_h.addStretch(1)
        root.addWidget(self.desk_frame, stretch=1)

    def _adjust_zoom(self, delta: int) -> None:
        cur = int(self._cfg.get("zoom_pct", 100))
        nxt = max(70, min(180, cur + delta))
        self._cfg["zoom_pct"] = nxt
        self.lbl_zoom.setText(f"{nxt} %")
        self.ctx.save_config(self._cfg)
        self.refresh(preserve_scroll=True)

    def _on_option_changed(self, *_args) -> None:
        self._cfg["font_mode"] = str(self.font_combo.currentData() or "serif")
        self._cfg["editorial_mode"] = str(self.ed_combo.currentData() or "clean")
        self._cfg["justify"] = self.chk_justify.isChecked()
        self.ctx.save_config(self._cfg)
        self.refresh(preserve_scroll=True)

    def _return_to_editor(self) -> None:
        self.ctx.switch_view_mode("editor")

    def _jump_back_to_editor(self) -> None:
        """Springt per Doppelklick ungefähr an die gelesene Textstelle im Editor zurück."""
        sb = self.browser.verticalScrollBar()
        ratio = (sb.value() / float(sb.maximum())) if sb.maximum() > 0 else 0.0
        self.ctx.switch_view_mode("editor")
        editor = getattr(self.ctx, "editor", None)
        if editor is not None and hasattr(editor, "document"):
            total_chars = max(0, editor.document().characterCount() - 1)
            target_pos = int(round(total_chars * ratio))
            cur = editor.textCursor()
            cur.setPosition(min(total_chars, max(0, target_pos)))
            editor.setTextCursor(cur)
            if hasattr(editor, "_align_cursor_to_platen"):
                editor._align_cursor_to_platen()
            editor.setFocus()

    def _current_bib_map(self) -> dict[str, str]:
        if not bool(self._cfg.get("resolve_citations", True)):
            return {}
        bp = getattr(self.ctx, "bib_path", None)
        if bp is None or not Path(bp).is_file():
            return {}
        try:
            key = (str(bp), Path(bp).stat().st_mtime)
        except OSError:
            return {}
        if self._bib_cache_key != key:
            self._bib_cache = load_bib_short_map(Path(bp))
            self._bib_cache_key = key
        return self._bib_cache

    def _resolve_base_url(self) -> QUrl:
        doc = getattr(self.ctx, "current_doc", None)
        if doc is not None and getattr(doc, "path", None):
            return QUrl.fromLocalFile(str(Path(doc.path).parent.resolve()) + "/")
        proj = getattr(self.ctx, "project", None)
        if proj is not None:
            root = getattr(proj, "root_dir", getattr(proj, "root", None))
            if root:
                return QUrl.fromLocalFile(str(Path(root).resolve()) + "/")
        return QUrl()

    def refresh(self, preserve_scroll: bool = True) -> None:
        sb = self.browser.verticalScrollBar()
        old_ratio = (sb.value() / float(sb.maximum())) if (preserve_scroll and sb.maximum() > 0) else 0.0

        text = self.ctx.get_text() or ""
        theme = getattr(self.ctx, "theme", None)
        ed = getattr(self.ctx, "editor", None)
        ed_font = ed.font().family() if (ed is not None and hasattr(ed, "font")) else "Courier Prime"

        base_url = self._resolve_base_url()
        if base_url.isValid():
            self.browser.document().setBaseUrl(base_url)

        html_doc = build_preview_html(
            text,
            theme=theme,
            font_mode=str(self._cfg.get("font_mode", "serif")),
            justify=bool(self._cfg.get("justify", True)),
            editorial_mode=str(self._cfg.get("editorial_mode", "clean")),
            zoom_pct=int(self._cfg.get("zoom_pct", 100)),
            bib_map=self._current_bib_map(),
            editor_font_family=ed_font,
        )
        self.browser.setHtml(html_doc)

        # Wortzahl & Lesezeit (~220 Wörter/Min.)
        _m, body_clean = extract_yaml_and_body(text)
        words = len(body_clean.split())
        mins = max(1, int(round(words / 220.0))) if words else 0
        self.stats_lbl.setText(f"{words:,} Wörter · ~{mins} Min. Lesezeit".replace(",", ".") if words else "Leeres Blatt")

        if preserve_scroll and old_ratio > 0.0 and sb.maximum() > 0:
            sb.setValue(int(round(sb.maximum() * old_ratio)))

    def apply_theme(self, theme: Any) -> None:
        if theme is None:
            return
        btn_bg = getattr(theme, "button_bg", theme.paper_bg)
        inp_bg = getattr(theme, "input_bg", theme.paper_bg)
        inp_fg = getattr(theme, "input_fg", theme.text_fg)
        self.setStyleSheet(
            f"""
            QFrame#previewTopBar {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
                border-bottom: 1px solid {theme.toolbar_border};
            }}
            QFrame#previewTopBar QLabel, QFrame#previewTopBar QCheckBox {{
                color: {theme.toolbar_fg};
                background: transparent;
            }}
            QLabel#previewStats {{
                color: {theme.comment_fg};
                font-size: 11px;
            }}
            QFrame#previewTopBar QPushButton {{
                background-color: {btn_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px 9px;
            }}
            QFrame#previewTopBar QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            QFrame#previewTopBar QComboBox {{
                background-color: {inp_bg};
                color: {inp_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
            QFrame#previewDesk {{
                background-color: {theme.desk_bg};
            }}
            QTextBrowser#previewPaper {{
                background-color: {theme.paper_bg};
                color: {theme.text_fg};
                border: 1px solid {theme.paper_border};
                border-radius: 3px;
                padding: 28px 40px;
            }}
            """
        )
        if self.isVisible():
            self.refresh(preserve_scroll=True)


def register(ctx) -> None:
    widget = PaperPreviewWidget(ctx)

    def _on_activate() -> None:
        widget.refresh(preserve_scroll=False)
        widget.browser.setFocus()

    ctx.register_view_mode(
        mode_id="papier_vorschau",
        label="Papier-Vorschau",
        widget=widget,
        shortcut="F5",
        on_activate=_on_activate,
    )

    def _toggle_preview() -> None:
        win = getattr(ctx, "window", None)
        if win is not None and hasattr(win, "toggle_view_mode"):
            win.toggle_view_mode("papier_vorschau")

    ctx.add_panel_button(
        "view",
        "Papier-Vorschau (F5)",
        _toggle_preview,
        tooltip="Zwischen Djot-Editor und ruhiger Papier-Lesevorschau umschalten (F5)",
    )

    def _refresh_if_visible(*_args) -> None:
        if widget.isVisible():
            widget.refresh(preserve_scroll=True)

    ctx.on("on_theme_changed", widget.apply_theme)
    ctx.on("on_document_opened", _refresh_if_visible)
    ctx.on("on_text_changed_debounced", _refresh_if_visible)
