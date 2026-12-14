from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Feinsatz & Typografie",
    "version": "1.2",
    "category": "Lektorat",
    "description": (
        "Feintypografie direkt im Schreiben-Panel & per Djot-Syntax: Sperrsatz, Versalien, "
        "Kapitälchen, Umbruchschutz, kein Einzug, Ausrichtung (links/zentriert/rechts), "
        "Vers-/Gedichtblöcke, Leerzeilen, Seitenumbruch, geschützte Leerzeichen, weiches "
        "Trennzeichen und Umschalter für den ruhigen Highlighter."
    ),
}

DEFAULT_CONFIG: dict[str, float | int] = {
    "sperren_tracking": 0.12,   # em
    "sperren_spacing": 140,     # %
    "versalien_scale": 0.92,    # em
    "versalien_tracking": 0.06, # em
    "kap_tracking": 0.05,       # em
    "eng_tracking": -0.015,     # em
    "leerzeile_em": 1.0,        # em
    "block_gap_em": 0.9,        # em
}

SOFT_HYPHEN = "\u00AD"
NBSP = "\u00A0"
NNBSP = "\u202F"

_FEINSATZ_LUA = r"""
local INLINE_MAP = {
  ["sperren"] = "sperren",
  ["versalien"] = "versalien",
  ["kapitaelchen"] = "kapitaelchen",
  ["kein-umbruch"] = "kein_umbruch",
  ["eng"] = "eng",
  ["unterstrichen"] = "unterstrichen",
}

local BLOCK_MAP = {
  ["zusammenhalten"] = "zusammenhalten",
  ["kein-einzug"] = "kein_einzug",
  ["noindent"] = "kein_einzug",
  ["rechts"] = "ausrichten_rechts",
  ["zentriert"] = "ausrichten_zentriert",
  ["links"] = "ausrichten_links",
  ["vers"] = "vers",
  ["gedicht"] = "vers",
  ["eng"] = "eng",
}

local EMPTY_BLOCKS_TYPST = {
  ["leerzeile"] = "#leerzeile()",
  ["abstand"] = "#leerzeile()",
  ["halbe-leerzeile"] = "#halbe_leerzeile()",
  ["seitenumbruch"] = "#seitenumbruch()",
  ["rechte-seite"] = "#rechte_seite()",
}

local EMPTY_BLOCKS_HTML = {
  ["leerzeile"] = '<div class="leerzeile" aria-hidden="true"></div>',
  ["abstand"] = '<div class="leerzeile" aria-hidden="true"></div>',
  ["halbe-leerzeile"] = '<div class="halbe-leerzeile" aria-hidden="true"></div>',
  ["seitenumbruch"] = '<div class="seitenumbruch"></div>',
  ["rechte-seite"] = '<div class="seitenumbruch"></div>',
}

local function has_class(el, name)
  for _, cls in ipairs(el.classes or {}) do
    if cls == name then
      return true
    end
  end
  return false
end

local function is_html_format()
  return FORMAT == "html" or FORMAT == "html5" or FORMAT == "epub" or FORMAT == "epub3"
end

-- Wandelt einfache Zeilenumbrüche (SoftBreak) in einem Vers-/Gedichtblock
-- für ALLE Exportformate in harte Zeilenumbrüche (LineBreak) um.
local function preserve_linebreaks(blocks)
  return pandoc.walk_block(pandoc.Div(blocks), {
    SoftBreak = function()
      return pandoc.LineBreak()
    end,
  }).content
end

function Span(el)
  if FORMAT ~= "typst" then
    return nil
  end
  local matched = {}
  for _, cls in ipairs(el.classes) do
    local fn = INLINE_MAP[cls]
    if fn then
      table.insert(matched, fn)
    end
  end
  if #matched == 0 then
    return nil
  end

  local out = pandoc.List()
  for _, fn in ipairs(matched) do
    out:insert(pandoc.RawInline("typst", "#" .. fn .. "["))
  end
  for _, inl in ipairs(el.content) do
    out:insert(inl)
  end
  for _ = 1, #matched do
    out:insert(pandoc.RawInline("typst", "]"))
  end
  return out
end

function Div(el)
  if el.identifier == "refs" then
    return nil
  end

  -- 1. Struktur-/Abstands-Blöcke ohne Inhalt (::: leerzeile, ::: seitenumbruch ...)
  for _, cls in ipairs(el.classes) do
    if FORMAT == "typst" and EMPTY_BLOCKS_TYPST[cls] then
      return pandoc.RawBlock("typst", EMPTY_BLOCKS_TYPST[cls])
    elseif is_html_format() and EMPTY_BLOCKS_HTML[cls] then
      return pandoc.RawBlock("html", EMPTY_BLOCKS_HTML[cls])
    end
  end

  -- 2. Gedicht-/Versblöcke: Zeilenumbrüche formatübergreifend erhalten
  local is_verse = has_class(el, "vers") or has_class(el, "gedicht")
  if is_verse then
    el.content = preserve_linebreaks(el.content)
    if FORMAT ~= "typst" then
      return el
    end
    local fn = has_class(el, "zentriert") and "vers_zentriert" or "vers"
    local out = pandoc.List()
    out:insert(pandoc.RawBlock("typst", "#" .. fn .. "["))
    for _, blk in ipairs(el.content) do
      out:insert(blk)
    end
    out:insert(pandoc.RawBlock("typst", "]"))
    return out
  end

  if FORMAT ~= "typst" then
    return nil
  end

  -- 3. Übrige Feinsatz-Container für Typst
  local matched = {}
  for _, cls in ipairs(el.classes) do
    local fn = BLOCK_MAP[cls]
    if fn then
      table.insert(matched, fn)
    end
  end
  if #matched == 0 then
    return nil
  end

  local out = pandoc.List()
  for _, fn in ipairs(matched) do
    out:insert(pandoc.RawBlock("typst", "#" .. fn .. "["))
  end
  for _, blk in ipairs(el.content) do
    out:insert(blk)
  end
  for _ = 1, #matched do
    out:insert(pandoc.RawBlock("typst", "]"))
  end
  return out
end
"""

# Eingebetteter Fallback, falls assets/templates/feinsatz.typ noch nicht kopiert wurde
_FALLBACK_FEINSATZ_TYP = r"""
#let _fs_sperren_tracking = float(sys.inputs.at("feinsatz_sperren_tracking", default: "0.12")) * 1em
#let _fs_sperren_spacing = float(sys.inputs.at("feinsatz_sperren_spacing", default: "140")) * 1%
#let _fs_versalien_scale = float(sys.inputs.at("feinsatz_versalien_scale", default: "0.92")) * 1em
#let _fs_versalien_tracking = float(sys.inputs.at("feinsatz_versalien_tracking", default: "0.06")) * 1em
#let _fs_kap_tracking = float(sys.inputs.at("feinsatz_kap_tracking", default: "0.05")) * 1em
#let _fs_eng_tracking = float(sys.inputs.at("feinsatz_eng_tracking", default: "-0.015")) * 1em
#let _fs_leerzeile = float(sys.inputs.at("feinsatz_leerzeile", default: "1.0")) * 1em
#let _fs_block_gap = float(sys.inputs.at("feinsatz_block_gap", default: "0.9")) * 1em

#let sperren(body) = text(tracking: _fs_sperren_tracking, spacing: _fs_sperren_spacing, ligatures: false, body)
#let versalien(body) = text(size: _fs_versalien_scale, tracking: _fs_versalien_tracking, upper(body))
#let kapitaelchen(body) = text(tracking: _fs_kap_tracking, smallcaps(body))
#let kein_umbruch(body) = box(body)
#let eng(body) = { set text(tracking: _fs_eng_tracking); body }
#let unterstrichen(body) = underline(body)
#let zusammenhalten(body) = block(breakable: false, width: 100%, above: 0.62em, below: 0.62em, body)
#let kein_einzug(body) = { set par(first-line-indent: 0pt); body }
#let ausrichten_rechts(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[#align(right)[#set par(justify: false, first-line-indent: 0pt); #body]]
#let ausrichten_zentriert(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[#align(center)[#set par(justify: false, first-line-indent: 0pt); #body]]
#let ausrichten_links(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[#align(left)[#set par(justify: false, first-line-indent: 0pt); #body]]
#let vers(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap, inset: (left: 1.4em))[#set par(justify: false, first-line-indent: 0pt, leading: 0.58em, spacing: 0.9em); #body]
#let vers_zentriert(body) = block(width: 100%, above: _fs_block_gap, below: _fs_block_gap)[#align(center)[#set par(justify: false, first-line-indent: 0pt, leading: 0.58em, spacing: 0.9em); #body]]
#let leerzeile(hoehe: auto) = { v(if hoehe == auto { _fs_leerzeile } else { hoehe }) }
#let halbe_leerzeile() = { v(_fs_leerzeile * 0.5) }
#let seitenumbruch() = { pagebreak(weak: true) }
#let rechte_seite() = { [#metadata("before") <jb-before-rechts>]; pagebreak(to: "odd", weak: true); [#metadata("after") <jb-after-rechts>] }
"""


def _get_plugin_data_dir(ctx) -> Path:
    data_dir = getattr(ctx, "data_dir", None)
    if data_dir is not None:
        p = Path(data_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p
    from core.settings import get_user_data_dir

    p = get_user_data_dir() / "plugin_data" / "feinsatz"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _ensure_file(path: Path, content: str) -> Path:
    if not path.exists() or path.read_text(encoding="utf-8", errors="replace") != content:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return path


def _load_effective_config(ctx) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    global_cfg = ctx.load_config(DEFAULT_CONFIG) or {}
    if isinstance(global_cfg, dict):
        cfg.update(global_cfg)
    if ctx.project is not None:
        proj_cfg = ctx.load_project_config() or {}
        if isinstance(proj_cfg, dict) and proj_cfg:
            cfg.update(proj_cfg)
    return cfg


def _build_feinsatz_css(cfg: dict[str, Any]) -> str:
    sp_track = float(cfg.get("sperren_tracking", DEFAULT_CONFIG["sperren_tracking"]))
    sp_word = max(0.0, (float(cfg.get("sperren_spacing", DEFAULT_CONFIG["sperren_spacing"])) - 100.0) / 250.0)
    v_scale = float(cfg.get("versalien_scale", DEFAULT_CONFIG["versalien_scale"]))
    v_track = float(cfg.get("versalien_tracking", DEFAULT_CONFIG["versalien_tracking"]))
    k_track = float(cfg.get("kap_tracking", DEFAULT_CONFIG["kap_tracking"]))
    e_track = float(cfg.get("eng_tracking", DEFAULT_CONFIG["eng_tracking"]))
    lz_em = float(cfg.get("leerzeile_em", DEFAULT_CONFIG["leerzeile_em"]))
    gap_em = float(cfg.get("block_gap_em", DEFAULT_CONFIG["block_gap_em"]))

    return (
        "/* SchreibmaschinePY — Feinsatz & Typografie */\n"
        f".sperren {{ letter-spacing: {sp_track:g}em; word-spacing: {sp_word:g}em; font-variant-ligatures: none; }}\n"
        f".versalien {{ font-size: {v_scale:g}em; letter-spacing: {v_track:g}em; text-transform: uppercase; }}\n"
        f".kapitaelchen {{ font-variant-caps: small-caps; letter-spacing: {k_track:g}em; }}\n"
        ".kein-umbruch { white-space: nowrap; }\n"
        f".eng {{ letter-spacing: {e_track:g}em; }}\n"
        ".unterstrichen { text-decoration: underline; text-underline-offset: 0.14em; }\n"
        ".zusammenhalten { break-inside: avoid; page-break-inside: avoid; }\n"
        ".kein-einzug, .kein-einzug p, .noindent, .noindent p { text-indent: 0 !important; }\n"
        f".rechts, .rechts p {{ text-align: right !important; text-indent: 0 !important; }}\n"
        f".rechts, .zentriert, .links {{ margin: {gap_em:g}em 0; }}\n"
        ".zentriert, .zentriert p { text-align: center !important; text-indent: 0 !important; }\n"
        ".links, .links p { text-align: left !important; text-indent: 0 !important; }\n"
        f".vers, .gedicht {{ margin: {gap_em:g}em 0 {gap_em:g}em 1.4em; text-align: left; }}\n"
        ".vers p, .gedicht p { text-indent: 0 !important; margin: 0 0 0.9em 0; }\n"
        ".vers.zentriert, .gedicht.zentriert { margin-left: 0; text-align: center; }\n"
        f".leerzeile, .abstand {{ height: {lz_em:g}em; }}\n"
        f".halbe-leerzeile {{ height: {lz_em * 0.5:g}em; }}\n"
        ".seitenumbruch, .rechte-seite { break-before: page; page-break-before: always; }\n"
    )


# -----------------------------------------------------------------------------
# Editor-Operationen: Inline-Toggle, Block-Toggle & Struktur-Blöcke
# -----------------------------------------------------------------------------
def toggle_inline_class_in_text(
    full_text: str, sel_start: int, sel_end: int, css_class: str
) -> tuple[int, int, str, int, int]:
    """
    Reine Logik zum Ein-/Auswickeln von [...]{.<css_class>}.
    Liefert (replace_start, replace_end, new_text, new_cursor_start, new_cursor_end).
    """
    suffix = f"]{{.{css_class}}}"
    selected = full_text[sel_start:sel_end]

    if selected.startswith("[") and selected.endswith(suffix):
        inner = selected[1 : -len(suffix)]
        return sel_start, sel_end, inner, sel_start, sel_start + len(inner)

    if (
        sel_start >= 1
        and full_text[sel_start - 1] == "["
        and full_text[sel_end : sel_end + len(suffix)] == suffix
    ):
        return sel_start - 1, sel_end + len(suffix), selected, sel_start - 1, sel_start - 1 + len(selected)

    if sel_start == sel_end:
        snippet = f"[]{{.{css_class}}}"
        return sel_start, sel_end, snippet, sel_start + 1, sel_start + 1

    wrapped = f"[{selected}]{{.{css_class}}}"
    return sel_start, sel_end, wrapped, sel_start + 1, sel_start + 1 + len(selected)


def _toggle_span(ctx, css_class: str, label: str) -> None:
    editor = ctx.editor
    cursor = editor.textCursor()
    full_text = editor.toPlainText()
    sel_start = cursor.selectionStart()
    sel_end = cursor.selectionEnd()

    r_start, r_end, new_text, c_start, c_end = toggle_inline_class_in_text(
        full_text, sel_start, sel_end, css_class
    )

    cursor.beginEditBlock()
    cursor.setPosition(r_start)
    cursor.setPosition(r_end, QTextCursor.MoveMode.KeepAnchor)
    cursor.insertText(new_text)
    cursor.endEditBlock()

    cursor.setPosition(c_start)
    if c_end != c_start:
        cursor.setPosition(c_end, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)
    editor.setFocus()
    analyzer = getattr(ctx, "analyzer", None)
    if analyzer is not None:
        analyzer.reparse_now()
    ctx.show_status(f"Feinsatz: {label} ({{.{css_class}}})")


_ALIGN_DIV_CLASSES: tuple[str, ...] = ("links", "zentriert", "rechts")


def _toggle_div(ctx, css_class: str, label: str) -> None:
    editor = ctx.editor
    cursor = editor.textCursor()

    # Smart-Toggle über DocumentAnalyzer:
    # 1) Gleiche Klasse -> sauber entpacken (auch ohne Vollmarkierung)
    # 2) Andere Ausrichtung (links/zentriert/rechts) -> sauber wechseln statt verschachteln
    analyzer = getattr(ctx, "analyzer", None)
    if analyzer is not None and getattr(analyzer, "is_native", False) and hasattr(editor, "smart_toggle_div"):
        analyzer.reparse_now()
        probe_pos = cursor.selectionStart() if cursor.hasSelection() else cursor.position()
        if analyzer.find_enclosing(probe_pos, "div", css_class=css_class) is not None:
            editor.smart_toggle_div(css_class, wrap_current_line=True)
            ctx.show_status(f"Feinsatz: Block-Auszeichnung ::: {css_class} entfernt.")
            return

        if css_class in _ALIGN_DIV_CLASSES:
            for other_cls in _ALIGN_DIV_CLASSES:
                if other_cls == css_class:
                    continue
                other_span = analyzer.find_enclosing(probe_pos, "div", css_class=other_cls)
                if other_span is not None:
                    raw_cur = editor.textCursor()
                    raw_cur.setPosition(other_span.start)
                    raw_cur.setPosition(other_span.end, QTextCursor.MoveMode.KeepAnchor)
                    raw_text = raw_cur.selectedText().replace("\u2029", "\n")

                    inner_cur = editor.textCursor()
                    inner_cur.setPosition(other_span.content_start)
                    inner_cur.setPosition(other_span.content_end, QTextCursor.MoveMode.KeepAnchor)
                    inner_text = inner_cur.selectedText().replace("\u2029", "\n").strip("\n")

                    trailing = "\n" if raw_text.endswith("\n") else ""
                    replacement = f"::: {css_class}\n{inner_text}\n:::{trailing}"

                    cursor.beginEditBlock()
                    cursor.setPosition(other_span.start)
                    cursor.setPosition(other_span.end, QTextCursor.MoveMode.KeepAnchor)
                    cursor.insertText(replacement)
                    cursor.endEditBlock()

                    cursor.setPosition(other_span.start + len(f"::: {css_class}\n"))
                    editor.setTextCursor(cursor)
                    editor.setFocus()
                    analyzer.reparse_now()
                    ctx.show_status(f"Feinsatz: Ausrichtung auf ::: {css_class} gewechselt.")
                    return

    full_text = editor.toPlainText()

    if cursor.hasSelection():
        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        selected = full_text[start:end]

        m = re.match(
            rf"^\s*:::\s*{re.escape(css_class)}\s*\n(.*?)\n:::\s*$",
            selected,
            flags=re.DOTALL,
        )
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        if m:
            inner = m.group(1)
            cursor.insertText(inner)
            cursor.endEditBlock()
            cursor.setPosition(start)
            editor.setTextCursor(cursor)
            editor.setFocus()
            if analyzer is not None:
                analyzer.reparse_now()
            ctx.show_status(f"Feinsatz: Block-Auszeichnung ::: {css_class} entfernt.")
            return

        prefix = "" if (start == 0 or full_text[:start].endswith("\n")) else "\n"
        suffix = "" if (end >= len(full_text) or full_text[end:].startswith("\n")) else "\n"
        wrapped = f"{prefix}::: {css_class}\n{selected.strip()}\n:::{suffix}"
        cursor.insertText(wrapped)
        cursor.endEditBlock()
        cursor.setPosition(start + len(f"{prefix}::: {css_class}\n"))
        editor.setTextCursor(cursor)
        editor.setFocus()
        if analyzer is not None:
            analyzer.reparse_now()
        ctx.show_status(f"Feinsatz: {label} (::: {css_class})")
        return

    block = cursor.block()
    line_text = block.text()
    b_start = block.position()
    b_end = b_start + len(line_text)

    cursor.beginEditBlock()
    if line_text.strip():
        cursor.setPosition(b_start)
        cursor.setPosition(b_end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(f"::: {css_class}\n{line_text}\n:::")
        cursor.endEditBlock()
        cursor.setPosition(b_start + len(f"::: {css_class}\n"))
    else:
        snippet = f"::: {css_class}\n\n:::"
        cursor.insertText(snippet)
        cursor.endEditBlock()
        cursor.setPosition(b_start + len(f"::: {css_class}\n"))
    editor.setTextCursor(cursor)
    editor.setFocus()
    if analyzer is not None:
        analyzer.reparse_now()
    ctx.show_status(f"Feinsatz: {label} (::: {css_class})")


def _insert_empty_div(ctx, css_class: str, label: str) -> None:
    """Fügt einen freistehenden Struktur-Div (z. B. ::: leerzeile) sauber zwischen Absätzen ein.

    Ist Text markiert, wird er nicht überschrieben — der Block rutscht stattdessen
    DAU-sicher direkt unter den markierten Absatz.
    """
    editor = ctx.editor
    cursor = editor.textCursor()
    if cursor.hasSelection():
        cursor.setPosition(cursor.selectionEnd())
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    full_text = editor.toPlainText()
    pos = cursor.position()

    before = full_text[:pos]
    after = full_text[pos:]

    if pos == 0 or before.endswith("\n\n"):
        prefix = ""
    elif before.endswith("\n"):
        prefix = "\n"
    else:
        prefix = "\n\n"

    if after.startswith("\n\n"):
        suffix = ""
    elif after.startswith("\n"):
        suffix = "\n"
    else:
        suffix = "\n\n"

    snippet = f"{prefix}::: {css_class}\n:::{suffix}"
    cursor.beginEditBlock()
    cursor.insertText(snippet)
    cursor.endEditBlock()
    editor.setTextCursor(cursor)
    editor.setFocus()
    ctx.show_status(f"Feinsatz: {label} (::: {css_class}) eingefügt.")


# -----------------------------------------------------------------------------
# Kompakter, einklappbarer Bereich direkt im rechten "Schreiben"-Panel
# -----------------------------------------------------------------------------
def _attach_tools_panel_section(
    ctx,
    on_insert_shy,
    on_insert_nbsp,
    on_insert_nnbsp,
    on_toggle_shy,
    on_toggle_quiet,
    on_open_settings,
):
    """Hängt einen einklappbaren Feinsatz-Block direkt in ui/tools_panel.py ein."""
    tools_panel = getattr(ctx.window, "tools_panel", None)
    if tools_panel is None:
        return None, None, None, None

    scroll = tools_panel.findChild(QScrollArea)
    target_widget = scroll.widget() if scroll is not None else tools_panel
    target_layout = target_widget.layout() if target_widget is not None else None
    if not isinstance(target_layout, QVBoxLayout):
        return None, None, None, None

    old = target_widget.findChild(QWidget, "feinsatz_tools_section")
    if old is not None:
        target_layout.removeWidget(old)
        old.setParent(None)
        old.deleteLater()

    container = QWidget(target_widget)
    container.setObjectName("feinsatz_tools_section")
    vbox = QVBoxLayout(container)
    vbox.setContentsMargins(0, 2, 0, 0)
    vbox.setSpacing(5)

    divider = QFrame()
    divider.setFrameShape(QFrame.Shape.HLine)
    divider.setObjectName("dividerLine")
    vbox.addWidget(divider)

    header_btn = QPushButton("▾ Feinsatz & Typografie")
    header_btn.setCheckable(True)
    header_btn.setChecked(True)
    header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    header_btn.setToolTip("Feinsatz-Werkzeuge ein- oder ausklappen")
    header_btn.setStyleSheet(
        "QPushButton { text-align: left; font-weight: bold; border: none; "
        "background: transparent; padding: 2px 0; font-size: 11px; }"
    )
    vbox.addWidget(header_btn)

    body = QWidget()
    body_layout = QVBoxLayout(body)
    body_layout.setContentsMargins(0, 0, 0, 0)
    body_layout.setSpacing(5)

    def _btn(text: str, tooltip: str, cb, checkable: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setCheckable(checkable)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tooltip)
        b.clicked.connect(cb)
        return b

    # 1. Hauptgitter (Inline + Block)
    span_buttons: dict[str, QPushButton] = {}
    div_buttons: dict[str, QPushButton] = {}

    grid = QGridLayout()
    grid.setSpacing(5)

    span_buttons["sperren"] = _btn("Sperren", "Sperrsatz umschalten ([…]{.sperren})", lambda: _toggle_span(ctx, "sperren", "Sperrsatz"), checkable=True)
    span_buttons["versalien"] = _btn("Versalien", "Verkleinerte Versalien ([…]{.versalien})", lambda: _toggle_span(ctx, "versalien", "Versalien"), checkable=True)
    span_buttons["kapitaelchen"] = _btn("Kapitälchen", "Spationierte Kapitälchen ([…]{.kapitaelchen})", lambda: _toggle_span(ctx, "kapitaelchen", "Kapitälchen"), checkable=True)
    span_buttons["kein-umbruch"] = _btn("Kein Umbr.", "Nicht umbrechen ([…]{.kein-umbruch})", lambda: _toggle_span(ctx, "kein-umbruch", "Nicht umbrechen"), checkable=True)
    div_buttons["kein-einzug"] = _btn("Kein Einzug", "Absatz ohne Einzug (::: kein-einzug)", lambda: _toggle_div(ctx, "kein-einzug", "Ohne Einzug"), checkable=True)
    div_buttons["zusammenhalten"] = _btn("Zusammen", "Block zusammenhalten (::: zusammenhalten)", lambda: _toggle_div(ctx, "zusammenhalten", "Zusammenhalten"), checkable=True)
    span_buttons["eng"] = _btn("Enger Lauf", "Minimal enger gegen Hurenkinder ([…]{.eng})", lambda: _toggle_span(ctx, "eng", "Enger Lauf"), checkable=True)
    div_buttons["vers"] = _btn("Vers / Gedicht", "Gedichtblock: Zeilenumbrüche bleiben ohne \\ erhalten (::: vers)", lambda: _toggle_div(ctx, "vers", "Versblock"), checkable=True)
    span_buttons["unterstrichen"] = _btn("Unterstrichen", "Unterstrichener Text ([…]{.unterstrichen})", lambda: _toggle_span(ctx, "unterstrichen", "Unterstrichen"), checkable=True)

    grid.addWidget(span_buttons["sperren"], 0, 0)
    grid.addWidget(span_buttons["versalien"], 0, 1)
    grid.addWidget(span_buttons["kapitaelchen"], 1, 0)
    grid.addWidget(span_buttons["kein-umbruch"], 1, 1)
    grid.addWidget(div_buttons["kein-einzug"], 2, 0)
    grid.addWidget(div_buttons["zusammenhalten"], 2, 1)
    grid.addWidget(span_buttons["eng"], 3, 0)
    grid.addWidget(div_buttons["vers"], 3, 1)
    grid.addWidget(span_buttons["unterstrichen"], 4, 0, 1, 2)
    body_layout.addLayout(grid)

    # 2. Ausrichtungs-Zeile
    align_row = QHBoxLayout()
    align_row.setSpacing(4)
    div_buttons["links"] = _btn("Links", "Linksbündig / Flattersatz (::: links)", lambda: _toggle_div(ctx, "links", "Linksbündig"), checkable=True)
    div_buttons["zentriert"] = _btn("Zentriert", "Zentriert ausrichten (::: zentriert)", lambda: _toggle_div(ctx, "zentriert", "Zentriert"), checkable=True)
    div_buttons["rechts"] = _btn("Rechts", "Rechtsbündig ausrichten (::: rechts)", lambda: _toggle_div(ctx, "rechts", "Rechtsbündig"), checkable=True)
    align_row.addWidget(div_buttons["links"])
    align_row.addWidget(div_buttons["zentriert"])
    align_row.addWidget(div_buttons["rechts"])
    body_layout.addLayout(align_row)

    # 3. Abstand & Umbruch
    space_row = QHBoxLayout()
    space_row.setSpacing(4)
    space_row.addWidget(
        _btn("Leerzeile", "Ganze Leerzeile einfügen (::: leerzeile)", lambda: _insert_empty_div(ctx, "leerzeile", "Leerzeile"))
    )
    space_row.addWidget(
        _btn("½ Zeile", "Halbe Leerzeile einfügen (::: halbe-leerzeile)", lambda: _insert_empty_div(ctx, "halbe-leerzeile", "Halbe Leerzeile"))
    )
    space_row.addWidget(
        _btn("Seitenumbr.", "Seitenumbruch einfügen (::: seitenumbruch)", lambda: _insert_empty_div(ctx, "seitenumbruch", "Seitenumbruch"))
    )
    body_layout.addLayout(space_row)

    # 4. Unsichtbare Typo-Zeichen (SHY, NBSP, NNBSP)
    char_row = QHBoxLayout()
    char_row.setSpacing(4)
    char_row.addWidget(
        _btn("Trenn- (SHY)", "Weiches Trennzeichen \\u00AD (Strg+Alt+-)", on_insert_shy)
    )
    char_row.addWidget(
        _btn("Fest (⍽)", "Festes Leerzeichen \\u00A0 (Strg+Umschalt+Leertaste)", on_insert_nbsp)
    )
    char_row.addWidget(
        _btn("Schmal (·)", "Schmales geschütztes Leerzeichen \\u202F", on_insert_nnbsp)
    )
    body_layout.addLayout(char_row)

    # 5. Ansicht & Einstellungen
    util_row = QHBoxLayout()
    util_row.setSpacing(4)
    btn_show_shy = _btn(
        "SHY",
        "Weiche Trennzeichen im Text blau hervorheben",
        on_toggle_shy,
        checkable=True,
    )
    hl = getattr(ctx.editor, "highlighter", None)
    quiet_initial = bool(getattr(hl, "quiet_mode", True)) if hl is not None else False
    btn_quiet = _btn(
        "Ruhig",
        "Djot-Marker, Divs & Typst-Blöcke in inaktiven Zeilen optisch beruhigen",
        on_toggle_quiet,
        checkable=True,
    )
    btn_quiet.setChecked(quiet_initial)
    if hl is None or not hasattr(hl, "set_quiet_mode"):
        btn_quiet.setEnabled(False)

    btn_cfg = _btn("⚙", "Feinsatz-Einstellungen (Sperrweite, Leerzeile, Tracking…)", on_open_settings)
    btn_cfg.setFixedWidth(30)
    util_row.addWidget(btn_show_shy, stretch=1)
    util_row.addWidget(btn_quiet, stretch=1)
    util_row.addWidget(btn_cfg)
    body_layout.addLayout(util_row)

    vbox.addWidget(body)

    def _toggle_collapse(checked: bool):
        body.setVisible(checked)
        header_btn.setText("▾ Feinsatz & Typografie" if checked else "▸ Feinsatz & Typografie")

    header_btn.toggled.connect(_toggle_collapse)

    insert_pos = target_layout.count()
    if insert_pos > 0:
        last_item = target_layout.itemAt(insert_pos - 1)
        if last_item is not None and last_item.spacerItem() is not None:
            insert_pos -= 1
    target_layout.insertWidget(insert_pos, container)

    def _update_context(spans: list) -> None:
        active_span_classes: set[str] = set()
        active_div_classes: set[str] = set()
        for sp in spans or []:
            kind = getattr(sp, "kind", "")
            cls_raw = str((getattr(sp, "attrs", None) or {}).get("class", ""))
            tokens = {t.lstrip(".") for t in cls_raw.split() if t.strip()}
            if kind == "span":
                active_span_classes.update(tokens)
            elif kind == "div":
                active_div_classes.update(tokens)

        for cls_name, btn in span_buttons.items():
            want = cls_name in active_span_classes
            if btn.isChecked() != want:
                prev = btn.blockSignals(True)
                try:
                    btn.setChecked(want)
                finally:
                    btn.blockSignals(prev)
        for cls_name, btn in div_buttons.items():
            want = cls_name in active_div_classes
            if btn.isChecked() != want:
                prev = btn.blockSignals(True)
                try:
                    btn.setChecked(want)
                finally:
                    btn.blockSignals(prev)

    def _cleanup():
        if container is not None:
            target_layout.removeWidget(container)
            container.setParent(None)
            container.deleteLater()

    return _cleanup, btn_show_shy, btn_quiet, _update_context


# -----------------------------------------------------------------------------
# Einstellungs-Dialog (Global & Projekt-Überschreibung in projekt.yaml)
# -----------------------------------------------------------------------------
class _FeinsatzConfigDialog(QDialog):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Feinsatz & Typografie — Einstellungen")
        self.setMinimumWidth(460)

        self._global_cfg = dict(DEFAULT_CONFIG)
        self._global_cfg.update(ctx.load_config(DEFAULT_CONFIG) or {})
        self._proj_cfg = (ctx.load_project_config() or {}) if ctx.project is not None else {}

        layout = QVBoxLayout(self)

        scope_box = QGroupBox("Geltungsbereich")
        scope_row = QHBoxLayout(scope_box)
        self.rb_global = QRadioButton("Global (alle Dokumente)")
        self.rb_project = QRadioButton("Aktuelles Buchprojekt (projekt.yaml)")
        if ctx.project is None:
            self.rb_global.setChecked(True)
            self.rb_project.setEnabled(False)
            self.rb_project.setToolTip("Kein Buchprojekt geöffnet.")
        else:
            if self._proj_cfg:
                self.rb_project.setChecked(True)
            else:
                self.rb_global.setChecked(True)
        self.rb_global.toggled.connect(self._load_scope_values)
        scope_row.addWidget(self.rb_global)
        scope_row.addWidget(self.rb_project)
        layout.addWidget(scope_box)

        form = QFormLayout()

        self.sp_sperren_track = QDoubleSpinBox()
        self.sp_sperren_track.setRange(0.0, 0.60)
        self.sp_sperren_track.setSingleStep(0.01)
        self.sp_sperren_track.setDecimals(3)
        self.sp_sperren_track.setSuffix(" em")

        self.sp_sperren_space = QSpinBox()
        self.sp_sperren_space.setRange(100, 250)
        self.sp_sperren_space.setSingleStep(5)
        self.sp_sperren_space.setSuffix(" %")

        self.sp_versalien_scale = QDoubleSpinBox()
        self.sp_versalien_scale.setRange(0.75, 1.05)
        self.sp_versalien_scale.setSingleStep(0.01)
        self.sp_versalien_scale.setDecimals(2)
        self.sp_versalien_scale.setSuffix(" em")

        self.sp_versalien_track = QDoubleSpinBox()
        self.sp_versalien_track.setRange(0.0, 0.30)
        self.sp_versalien_track.setSingleStep(0.01)
        self.sp_versalien_track.setDecimals(3)
        self.sp_versalien_track.setSuffix(" em")

        self.sp_kap_track = QDoubleSpinBox()
        self.sp_kap_track.setRange(0.0, 0.30)
        self.sp_kap_track.setSingleStep(0.01)
        self.sp_kap_track.setDecimals(3)
        self.sp_kap_track.setSuffix(" em")

        self.sp_eng_track = QDoubleSpinBox()
        self.sp_eng_track.setRange(-0.050, 0.0)
        self.sp_eng_track.setSingleStep(0.005)
        self.sp_eng_track.setDecimals(3)
        self.sp_eng_track.setSuffix(" em")

        self.sp_leerzeile = QDoubleSpinBox()
        self.sp_leerzeile.setRange(0.2, 4.0)
        self.sp_leerzeile.setSingleStep(0.1)
        self.sp_leerzeile.setDecimals(2)
        self.sp_leerzeile.setSuffix(" em")

        self.sp_block_gap = QDoubleSpinBox()
        self.sp_block_gap.setRange(0.0, 3.0)
        self.sp_block_gap.setSingleStep(0.1)
        self.sp_block_gap.setDecimals(2)
        self.sp_block_gap.setSuffix(" em")

        form.addRow("Sperrsatz — Laufweite:", self.sp_sperren_track)
        form.addRow("Sperrsatz — Wortabstand:", self.sp_sperren_space)
        form.addRow("Versalien — Skalierung:", self.sp_versalien_scale)
        form.addRow("Versalien — Laufweite:", self.sp_versalien_track)
        form.addRow("Kapitälchen — Laufweite:", self.sp_kap_track)
        form.addRow("Enger Lauf (.eng) — Tracking:", self.sp_eng_track)
        form.addRow("Leerzeile (::: leerzeile):", self.sp_leerzeile)
        form.addRow("Abstand um Blöcke (Vers / Ausrichtung):", self.sp_block_gap)
        layout.addLayout(form)

        hint = QLabel(
            "Hinweis: Projektwerte überschreiben die globalen Standardwerte beim "
            "Typst-, HTML- und ePub-Export dieses Projekts."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6B665C; font-size: 11px;")
        layout.addWidget(hint)

        bottom = QHBoxLayout()
        btn_reset = QPushButton("Standardwerte")
        btn_reset.clicked.connect(self._reset_defaults)
        bottom.addWidget(btn_reset)
        bottom.addStretch()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        bottom.addWidget(buttons)
        layout.addLayout(bottom)

        self._load_scope_values()

    def _apply_dict(self, data: dict[str, Any]) -> None:
        self.sp_sperren_track.setValue(float(data.get("sperren_tracking", DEFAULT_CONFIG["sperren_tracking"])))
        self.sp_sperren_space.setValue(int(data.get("sperren_spacing", DEFAULT_CONFIG["sperren_spacing"])))
        self.sp_versalien_scale.setValue(float(data.get("versalien_scale", DEFAULT_CONFIG["versalien_scale"])))
        self.sp_versalien_track.setValue(float(data.get("versalien_tracking", DEFAULT_CONFIG["versalien_tracking"])))
        self.sp_kap_track.setValue(float(data.get("kap_tracking", DEFAULT_CONFIG["kap_tracking"])))
        self.sp_eng_track.setValue(float(data.get("eng_tracking", DEFAULT_CONFIG["eng_tracking"])))
        self.sp_leerzeile.setValue(float(data.get("leerzeile_em", DEFAULT_CONFIG["leerzeile_em"])))
        self.sp_block_gap.setValue(float(data.get("block_gap_em", DEFAULT_CONFIG["block_gap_em"])))

    def _load_scope_values(self) -> None:
        if self.rb_project.isChecked() and self.ctx.project is not None:
            merged = dict(self._global_cfg)
            merged.update(self._proj_cfg)
            self._apply_dict(merged)
        else:
            self._apply_dict(self._global_cfg)

    def _reset_defaults(self) -> None:
        self._apply_dict(DEFAULT_CONFIG)

    def _current_values(self) -> dict[str, float | int]:
        return {
            "sperren_tracking": round(self.sp_sperren_track.value(), 4),
            "sperren_spacing": int(self.sp_sperren_space.value()),
            "versalien_scale": round(self.sp_versalien_scale.value(), 3),
            "versalien_tracking": round(self.sp_versalien_track.value(), 4),
            "kap_tracking": round(self.sp_kap_track.value(), 4),
            "eng_tracking": round(self.sp_eng_track.value(), 4),
            "leerzeile_em": round(self.sp_leerzeile.value(), 2),
            "block_gap_em": round(self.sp_block_gap.value(), 2),
        }

    def _save(self) -> None:
        vals = self._current_values()
        if self.rb_project.isChecked() and self.ctx.project is not None:
            ok = self.ctx.save_project_config(vals)
            if not ok:
                QMessageBox.warning(self, "Feinsatz", "Projekt-Einstellungen konnten nicht gespeichert werden.")
                return
            self.ctx.show_status("Feinsatz-Einstellungen in projekt.yaml gespeichert.")
        else:
            self.ctx.save_config(vals)
            self.ctx.show_status("Globale Feinsatz-Einstellungen gespeichert.")
        self.accept()


# -----------------------------------------------------------------------------
# Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def register(ctx) -> None:
    state: dict[str, Any] = {"show_shy": False, "btn_show_shy": None, "btn_quiet": None}

    def _refresh_shy_highlights() -> None:
        if not state["show_shy"]:
            ctx.clear_highlights()
            return
        text = ctx.get_text()
        ranges: list[tuple[int, int]] = []
        for idx, ch in enumerate(text):
            if ch == SOFT_HYPHEN:
                start = max(0, idx - 1) if idx > 0 else idx
                length = (idx - start) + 1
                ranges.append((start, length))
        ctx.set_highlights(ranges, color="#BFDDF7")

    def _insert_soft_hyphen() -> None:
        ctx.insert_text(SOFT_HYPHEN)
        if state["show_shy"]:
            _refresh_shy_highlights()
        ctx.show_status("Weiches Trennzeichen (\\u00AD) eingefügt.")

    def _insert_nbsp() -> None:
        ctx.insert_text(NBSP)
        ctx.show_status("Festes geschütztes Leerzeichen (\\u00A0) eingefügt.")

    def _insert_nnbsp() -> None:
        ctx.insert_text(NNBSP)
        ctx.show_status("Schmales geschütztes Leerzeichen (\\u202F) eingefügt.")

    def _sync_buttons() -> None:
        btn_s = state.get("btn_show_shy")
        if btn_s is not None:
            btn_s.blockSignals(True)
            btn_s.setChecked(bool(state["show_shy"]))
            btn_s.blockSignals(False)
        btn_q = state.get("btn_quiet")
        hl = getattr(ctx.editor, "highlighter", None)
        if btn_q is not None and hl is not None and hasattr(hl, "quiet_mode"):
            btn_q.blockSignals(True)
            btn_q.setChecked(bool(hl.quiet_mode))
            btn_q.blockSignals(False)

    def _toggle_show_shy() -> None:
        state["show_shy"] = not state["show_shy"]
        _sync_buttons()
        _refresh_shy_highlights()
        if state["show_shy"]:
            count = ctx.get_text().count(SOFT_HYPHEN)
            ctx.show_status(f"Weiche Trennzeichen hervorgehoben ({count} im Dokument).")
        else:
            ctx.show_status("Hervorhebung weicher Trennzeichen ausgeblendet.")

    def _toggle_quiet_mode() -> None:
        hl = getattr(ctx.editor, "highlighter", None)
        if hl is None or not hasattr(hl, "set_quiet_mode"):
            ctx.show_status("Ruhiger Highlighter ist in dieser Version nicht verfügbar.")
            return
        new_val = not bool(getattr(hl, "quiet_mode", True))
        hl.set_quiet_mode(new_val)
        _sync_buttons()
        ctx.show_status(
            "Ruhige Syntax-Ansicht aktiviert (Marker minimiert)."
            if new_val
            else "Rohe Djot-Syntax-Ansicht aktiviert (alle Marker voll sichtbar)."
        )

    def _open_settings() -> None:
        _FeinsatzConfigDialog(ctx, ctx.window).exec()

    # Export-Brücke: Typst (feinsatz.typ + feinsatz.lua + sys.inputs) & HTML/ePub/ODT/LaTeX
    def _on_export_options(options: Any) -> None:
        fmt = str(getattr(options, "format_key", "") or "").lower()
        cfg = _load_effective_config(ctx)

        # Lua-Filter für Typst, HTML, ePub, ODT & LaTeX (erhält u. a. Vers-Umbrüche & Leerzeilen)
        if fmt in ("pdf_book", "pdf_letter", "html", "html_site", "epub", "odt", "latex"):
            data_dir = _get_plugin_data_dir(ctx)
            lua_path = _ensure_file(data_dir / "feinsatz.lua", _FEINSATZ_LUA)
            if hasattr(options, "extra_lua_filters") and lua_path not in options.extra_lua_filters:
                options.extra_lua_filters.append(lua_path)

        if fmt in ("pdf_book", "pdf_letter"):
            data_dir = _get_plugin_data_dir(ctx)
            from core.exporter import TEMPLATES_DIR

            tpl_mod = TEMPLATES_DIR / "feinsatz.typ"
            if not tpl_mod.exists():
                fallback_mod = _ensure_file(data_dir / "feinsatz.typ", _FALLBACK_FEINSATZ_TYP)
                if hasattr(options, "extra_typst_files") and fallback_mod not in options.extra_typst_files:
                    options.extra_typst_files.append(fallback_mod)

            if hasattr(options, "typst_imports") and "feinsatz.typ" not in options.typst_imports:
                options.typst_imports.append("feinsatz.typ")

            extra = getattr(options, "typst_extra_inputs", None)
            if isinstance(extra, dict):
                extra["feinsatz_sperren_tracking"] = f"{float(cfg['sperren_tracking']):g}"
                extra["feinsatz_sperren_spacing"] = f"{int(cfg['sperren_spacing'])}"
                extra["feinsatz_versalien_scale"] = f"{float(cfg['versalien_scale']):g}"
                extra["feinsatz_versalien_tracking"] = f"{float(cfg['versalien_tracking']):g}"
                extra["feinsatz_kap_tracking"] = f"{float(cfg['kap_tracking']):g}"
                extra["feinsatz_eng_tracking"] = f"{float(cfg['eng_tracking']):g}"
                extra["feinsatz_leerzeile"] = f"{float(cfg['leerzeile_em']):g}"
                extra["feinsatz_block_gap"] = f"{float(cfg['block_gap_em']):g}"

        elif fmt in ("html", "html_site", "epub"):
            if hasattr(options, "extra_css"):
                options.extra_css.append(_build_feinsatz_css(cfg))

    ctx.on("on_export_options", _on_export_options)
    ctx.on("on_document_opened", lambda _doc: _refresh_shy_highlights())
    ctx.on("on_text_changed_debounced", lambda _txt: _refresh_shy_highlights() if state["show_shy"] else None)

    cleanup_panel, btn_show_shy, btn_quiet, update_feinsatz_context = _attach_tools_panel_section(
        ctx,
        on_insert_shy=_insert_soft_hyphen,
        on_insert_nbsp=_insert_nbsp,
        on_insert_nnbsp=_insert_nnbsp,
        on_toggle_shy=_toggle_show_shy,
        on_toggle_quiet=_toggle_quiet_mode,
        on_open_settings=_open_settings,
    )
    state["btn_show_shy"] = btn_show_shy
    state["btn_quiet"] = btn_quiet
    if callable(update_feinsatz_context):
        ctx.on("on_cursor_context_changed", update_feinsatz_context)
        analyzer = getattr(ctx, "analyzer", None)
        if analyzer is not None:
            update_feinsatz_context(analyzer.spans_at(ctx.editor.textCursor().position()))

    def _on_unload() -> None:
        ctx.clear_highlights()
        if callable(cleanup_panel):
            cleanup_panel()

    ctx.on_unload(_on_unload)

    # Rechtsklick-Untermenü im Editor
    def _on_context_menu(menu, _editor) -> None:
        menu.addSeparator()
        sub = menu.addMenu("Feinsatz")

        inline_items = [
            ("Sperrsatz ([…]{.sperren})", "sperren", "Sperrsatz"),
            ("Versalien ([…]{.versalien})", "versalien", "Versalien"),
            ("Kapitälchen ([…]{.kapitaelchen})", "kapitaelchen", "Kapitälchen"),
            ("Unterstrichen ([…]{.unterstrichen})", "unterstrichen", "Unterstrichen"),
            ("Nicht umbrechen ([…]{.kein-umbruch})", "kein-umbruch", "Nicht umbrechen"),
            ("Minimal enger ([…]{.eng})", "eng", "Enger Lauf"),
        ]
        for title, cls_name, lbl in inline_items:
            act = QAction(title, sub)
            act.triggered.connect(lambda checked=False, c=cls_name, l=lbl: _toggle_span(ctx, c, l))
            sub.addAction(act)

        sub.addSeparator()

        block_items = [
            ("Absatz ohne Einzug (::: kein-einzug)", "kein-einzug", "Ohne Einzug"),
            ("Block zusammenhalten (::: zusammenhalten)", "zusammenhalten", "Zusammenhalten"),
            ("Vers- / Gedichtblock (::: vers)", "vers", "Versblock"),
            ("Linksbündig (::: links)", "links", "Linksbündig"),
            ("Zentriert (::: zentriert)", "zentriert", "Zentriert"),
            ("Rechtsbündig (::: rechts)", "rechts", "Rechtsbündig"),
        ]
        for title, cls_name, lbl in block_items:
            act = QAction(title, sub)
            act.triggered.connect(lambda checked=False, c=cls_name, l=lbl: _toggle_div(ctx, c, l))
            sub.addAction(act)

        sub.addSeparator()

        empty_items = [
            ("Leerzeile einfügen (::: leerzeile)", "leerzeile", "Leerzeile"),
            ("Halbe Leerzeile einfügen (::: halbe-leerzeile)", "halbe-leerzeile", "Halbe Leerzeile"),
            ("Seitenumbruch einfügen (::: seitenumbruch)", "seitenumbruch", "Seitenumbruch"),
            ("Neue rechte Seite (::: rechte-seite)", "rechte-seite", "Neue rechte Seite"),
        ]
        for title, cls_name, lbl in empty_items:
            act = QAction(title, sub)
            act.triggered.connect(lambda checked=False, c=cls_name, l=lbl: _insert_empty_div(ctx, c, l))
            sub.addAction(act)

        sub.addSeparator()
        for title, fn in (
            ("Weiches Trennzeichen (\\u00AD)", _insert_soft_hyphen),
            ("Festes Leerzeichen (\\u00A0)", _insert_nbsp),
            ("Schmales geschütztes Leerzeichen (\\u202F)", _insert_nnbsp),
        ):
            act = QAction(title, sub)
            act.triggered.connect(fn)
            sub.addAction(act)

    ctx.add_context_menu_hook(_on_context_menu)

    # Befehle für Plugins-Menü & Befehlspalette (Strg+P)
    ctx.add_command(
        title="Feinsatz: Sperrsatz umschalten ([…]{.sperren})",
        callback=lambda: _toggle_span(ctx, "sperren", "Sperrsatz"),
        keywords="feinsatz sperren sperrsatz tracking laufweite",
    )
    ctx.add_command(
        title="Feinsatz: Versalien umschalten ([…]{.versalien})",
        callback=lambda: _toggle_span(ctx, "versalien", "Versalien"),
        keywords="feinsatz versalien grossbuchstaben abkuerzung",
    )
    ctx.add_command(
        title="Feinsatz: Kapitälchen umschalten ([…]{.kapitaelchen})",
        callback=lambda: _toggle_span(ctx, "kapitaelchen", "Kapitälchen"),
        keywords="feinsatz kapitaelchen smallcaps namen",
    )
    ctx.add_command(
        title="Feinsatz: Unterstrichen umschalten ([…]{.unterstrichen})",
        callback=lambda: _toggle_span(ctx, "unterstrichen", "Unterstrichen"),
        keywords="feinsatz unterstrichen underline text",
    )
    ctx.add_command(
        title="Feinsatz: Nicht umbrechen ([…]{.kein-umbruch})",
        callback=lambda: _toggle_span(ctx, "kein-umbruch", "Nicht umbrechen"),
        keywords="feinsatz umbruch nowrap signatur zusammen",
    )
    ctx.add_command(
        title="Feinsatz: Minimal enger laufen lassen ([…]{.eng})",
        callback=lambda: _toggle_span(ctx, "eng", "Enger Lauf"),
        keywords="feinsatz eng hurenkind schusterjunge fussnote tracking",
    )
    ctx.add_command(
        title="Feinsatz: Absatz ohne Einzug (::: kein-einzug)",
        callback=lambda: _toggle_div(ctx, "kein-einzug", "Ohne Einzug"),
        keywords="feinsatz noindent kein einzug absatz",
    )
    ctx.add_command(
        title="Feinsatz: Block zusammenhalten (::: zusammenhalten)",
        callback=lambda: _toggle_div(ctx, "zusammenhalten", "Zusammenhalten"),
        keywords="feinsatz zusammenhalten seitenumbruch breakable",
    )
    ctx.add_command(
        title="Feinsatz: Vers- / Gedichtblock (::: vers)",
        callback=lambda: _toggle_div(ctx, "vers", "Versblock"),
        keywords="feinsatz vers gedicht lyrik strophe zeilenumbruch",
    )
    ctx.add_command(
        title="Feinsatz: Rechtsbündig ausrichten (::: rechts)",
        callback=lambda: _toggle_div(ctx, "rechts", "Rechtsbündig"),
        keywords="feinsatz rechts ausrichten align unterschrift",
    )
    ctx.add_command(
        title="Feinsatz: Zentriert ausrichten (::: zentriert)",
        callback=lambda: _toggle_div(ctx, "zentriert", "Zentriert"),
        keywords="feinsatz zentriert mitte ausrichten align gedicht",
    )
    ctx.add_command(
        title="Feinsatz: Linksbündig / Flattersatz (::: links)",
        callback=lambda: _toggle_div(ctx, "links", "Linksbündig"),
        keywords="feinsatz links flattersatz ausrichten align",
    )
    ctx.add_command(
        title="Feinsatz: Leerzeile einfügen (::: leerzeile)",
        callback=lambda: _insert_empty_div(ctx, "leerzeile", "Leerzeile"),
        keywords="feinsatz leerzeile abstand vspace gedankensprung",
    )
    ctx.add_command(
        title="Feinsatz: Halbe Leerzeile einfügen (::: halbe-leerzeile)",
        callback=lambda: _insert_empty_div(ctx, "halbe-leerzeile", "Halbe Leerzeile"),
        keywords="feinsatz halbe leerzeile abstand vspace",
    )
    ctx.add_command(
        title="Feinsatz: Seitenumbruch einfügen (::: seitenumbruch)",
        callback=lambda: _insert_empty_div(ctx, "seitenumbruch", "Seitenumbruch"),
        keywords="feinsatz seitenumbruch pagebreak neue seite",
    )
    ctx.add_command(
        title="Feinsatz: Neue rechte Seite beginnen (::: rechte-seite)",
        callback=lambda: _insert_empty_div(ctx, "rechte-seite", "Neue rechte Seite"),
        keywords="feinsatz rechte seite vakat ungerade seitenumbruch",
    )
    ctx.add_command(
        title="Feinsatz: Weiches Trennzeichen (\\u00AD) einfügen",
        callback=_insert_soft_hyphen,
        shortcut="Ctrl+Alt+-",
        keywords="feinsatz trennung trennzeichen shy silbentrennung hurenkind",
    )
    ctx.add_command(
        title="Feinsatz: Festes Leerzeichen (\\u00A0) einfügen",
        callback=_insert_nbsp,
        shortcut="Ctrl+Shift+Space",
        keywords="feinsatz nbsp festes leerzeichen geschuetzt",
    )
    ctx.add_command(
        title="Feinsatz: Schmales geschütztes Leerzeichen (\\u202F) einfügen",
        callback=_insert_nnbsp,
        keywords="feinsatz nnbsp schmales leerzeichen geschuetzt abkuerzung",
    )
    ctx.add_command(
        title="Feinsatz: Weiche Trennzeichen hervorheben (ein/aus)",
        callback=_toggle_show_shy,
        keywords="feinsatz trennzeichen shy anzeigen hervorheben",
    )
    ctx.add_command(
        title="Feinsatz: Ruhige Syntax-Ansicht umschalten (Marker minimieren)",
        callback=_toggle_quiet_mode,
        keywords="feinsatz ruhig highlighter marker minimieren fokus ablenkungsarm",
    )
    ctx.add_command(
        title="Feinsatz: Einstellungen (global & Projekt)…",
        callback=_open_settings,
        keywords="feinsatz typografie einstellungen sperrweite tracking leerzeile",
    )

    # Lineal-Endknopf-Aktionen für den frei belegbaren Katalog (Spec 007)
    if hasattr(ctx, "register_ruler_action"):
        def _is_span_active(cls_name: str) -> bool:
            analyzer = getattr(ctx, "analyzer", None)
            ed = ctx.editor
            if analyzer is not None and getattr(analyzer, "is_native", False):
                cur = ed.textCursor()
                pos = cur.selectionStart() if cur.hasSelection() else cur.position()
                return analyzer.find_enclosing(pos, "span", css_class=cls_name) is not None
            # Fallback über aktuelle Zeile
            cur = ed.textCursor()
            line = cur.block().text()
            col = cur.positionInBlock()
            pattern = re.compile(r"\[[^\]]*\]\{\." + re.escape(cls_name) + r"\}")
            return any(m.start() <= col <= m.end() for m in pattern.finditer(line))

        ruler_items = (
            ("feinsatz.sperren", "S", "Gesperrt", "Sperrsatz ([…]{.sperren})", "sperren"),
            ("feinsatz.kapitaelchen", "K", "Kapitälchen", "Kapitälchen ([…]{.kapitaelchen})", "kapitaelchen"),
            ("feinsatz.versalien", "V", "Versalien", "Versalien ([…]{.versalien})", "versalien"),
            ("feinsatz.unterstrichen", "U", "Unterstrichen", "Unterstrichen ([…]{.unterstrichen})", "unterstrichen"),
        )
        for aid, lbl, title, tip, cls_name in ruler_items:
            ctx.register_ruler_action(
                action_id=aid,
                label=lbl,
                title=title,
                tooltip=tip,
                callback=lambda c=cls_name, t=title: _toggle_span(ctx, c, t),
                is_active=lambda c=cls_name: _is_span_active(c),
                category="Feinsatz & Typografie",
            )
