from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from core.document import DjotDocument
from core.project import BookProject
from core.settings import AppSettings, is_tool_available
from core.tables import convert_typst_tables_for_fallback
from core.typst_runner import TypstError, render_typst

try:
    from core.plugins import get_app_base_dir
    _BASE_DIR = get_app_base_dir()
except Exception:
    _BASE_DIR = Path(__file__).resolve().parent.parent

TEMPLATES_DIR = _BASE_DIR / "assets" / "templates"
CSL_DIR = _BASE_DIR / "assets" / "csl"

_DJOT_CITATIONS_LUA = r"""
local function parse_citation(raw)
  local doc = pandoc.read(raw, "markdown+citations")
  if doc and #doc.blocks == 1 then
    local blk = doc.blocks[1]
    if blk.t == "Para" or blk.t == "Plain" then
      local has_cite = false
      for _, el in ipairs(blk.content) do
        if el.t == "Cite" then
          has_cite = true
          for _, cit in ipairs(el.citations) do
            cit.note_num = 0
            cit.hash = 0
          end
        end
      end
      if has_cite then
        return blk.content
      end
    end
  end
  return nil
end

function Inlines(inlines)
  local out = pandoc.List()
  local i = 1
  local n = #inlines

  while i <= n do
    local el = inlines[i]
    if el.t == "Str" then
      local open_pos = el.text:find("%[")
      if open_pos then
        local prefix = el.text:sub(1, open_pos - 1)
        local buf = { el.text:sub(open_pos) }
        local j = i
        local close_pos = buf[1]:find("%]")
        local rest_after = ""

        if close_pos then
          rest_after = buf[1]:sub(close_pos + 1)
          buf[1] = buf[1]:sub(1, close_pos)
        else
          while j < n and not close_pos do
            j = j + 1
            local nxt = inlines[j]
            if nxt.t == "Str" then
              local cp = nxt.text:find("%]")
              if cp then
                table.insert(buf, nxt.text:sub(1, cp))
                rest_after = nxt.text:sub(cp + 1)
                close_pos = cp
              else
                table.insert(buf, nxt.text)
              end
            elseif nxt.t == "Space" or nxt.t == "SoftBreak" then
              table.insert(buf, " ")
            else
              break
            end
          end
        end

        local candidate = table.concat(buf)
        if close_pos and candidate:find("@[A-Za-z0-9_:-]+") then
          local parsed = parse_citation(candidate)
          if parsed then
            if prefix ~= "" then
              out:insert(pandoc.Str(prefix))
            end
            for _, p in ipairs(parsed) do
              out:insert(p)
            end
            if rest_after ~= "" then
              inlines[j] = pandoc.Str(rest_after)
              i = j
            else
              i = j + 1
            end
            goto continue
          end
        end
      end
    end

    out:insert(el)
    i = i + 1
    ::continue::
  end

  return out
end
"""

_DJOT_FIGURES_LUA = r"""
local function split_caption_breaks(inlines)
  local out = pandoc.List()
  for _, inl in ipairs(inlines) do
    if inl.t == "Str" and inl.text:find("\\", 1, true) then
      local pos = 1
      local len = #inl.text
      while pos <= len do
        local s = inl.text:find("\\", pos, true)
        if s then
          local chunk = inl.text:sub(pos, s - 1)
          if chunk ~= "" then
            out:insert(pandoc.Str(chunk))
          end
          out:insert(pandoc.LineBreak())
          pos = s + 1
        else
          local chunk = inl.text:sub(pos)
          if chunk ~= "" then
            out:insert(pandoc.Str(chunk))
          end
          break
        end
      end
    elseif inl.t == "Emph" or inl.t == "Strong" or inl.t == "SmallCaps"
        or inl.t == "Strikeout" or inl.t == "Superscript" or inl.t == "Subscript"
        or inl.t == "Span" or inl.t == "Quoted" or inl.t == "Link" then
      inl.content = split_caption_breaks(inl.content)
      out:insert(inl)
    else
      out:insert(inl)
    end
  end
  return out
end

local function parse_quelle_inlines(raw)
  local fmt = raw:find("%[[^%]]*@[A-Za-z0-9_:-]+") and "markdown+citations" or "djot"
  local doc = pandoc.read(raw, fmt)
  if doc and #doc.blocks > 0 then
    local blk = doc.blocks[1]
    if blk.t == "Para" or blk.t == "Plain" then
      return split_caption_breaks(blk.content)
    end
  end
  return split_caption_breaks(pandoc.List({ pandoc.Str(raw) }))
end

function Para(el)
  local img = nil
  local trailing = pandoc.List()

  for i, inl in ipairs(el.content) do
    if i == 1 and inl.t == "Image" then
      img = inl
    elseif img ~= nil and (inl.t == "Cite" or inl.t == "Note" or inl.t == "Space" or inl.t == "SoftBreak") then
      trailing:insert(inl)
    else
      return nil
    end
  end

  if not img then
    return nil
  end

  local align = nil
  local no_frame = false
  local kept_classes = pandoc.List()
  for _, cls in ipairs(img.classes) do
    if cls == "zentriert" or cls == "center" then
      align = "center"
    elseif cls == "links" or cls == "left" then
      align = "left"
    elseif cls == "rechts" or cls == "right" then
      align = "right"
    elseif cls == "ohne-rahmen" or cls == "no-frame" then
      no_frame = true
    else
      kept_classes:insert(cls)
    end
  end

  local rahmen_attr = img.attributes["rahmen"]
  if rahmen_attr then
    if rahmen_attr:lower():match("^%s*false%s*$") then
      no_frame = true
    end
    img.attributes["rahmen"] = nil
  end

  local quelle_raw = img.attributes["quelle"]
  if quelle_raw then
    quelle_raw = quelle_raw:match("^%s*(.-)%s*$")
    img.attributes["quelle"] = nil
  end

  local cap_inlines = split_caption_breaks(img.caption)

  local has_trailing_cite = false
  for _, inl in ipairs(trailing) do
    if inl.t == "Cite" or inl.t == "Note" then
      has_trailing_cite = true
      break
    end
  end

  if has_trailing_cite then
    if #cap_inlines > 0 and trailing[1].t ~= "Space" then
      cap_inlines:insert(pandoc.Space())
    end
    for _, inl in ipairs(trailing) do
      cap_inlines:insert(inl)
    end
  end

  if quelle_raw and quelle_raw ~= "" then
    local q_inlines = parse_quelle_inlines(quelle_raw)
    if #cap_inlines > 0 then
      cap_inlines:insert(pandoc.LineBreak())
    end
    if FORMAT == "typst" then
      cap_inlines:insert(pandoc.RawInline("typst", '#text(size: 0.88em, style: "normal")['))
      for _, qi in ipairs(q_inlines) do
        cap_inlines:insert(qi)
      end
      cap_inlines:insert(pandoc.RawInline("typst", "]"))
    else
      cap_inlines:insert(pandoc.Span(q_inlines, pandoc.Attr("", { "bild-quelle" }, {})))
    end
  end

  if #cap_inlines == 0 and align == nil and not no_frame then
    return nil
  end

  local fig_attr = pandoc.Attr(img.identifier, img.classes, {})
  img.identifier = ""
  img.classes = kept_classes

  local caption = #cap_inlines > 0
    and pandoc.Caption({ pandoc.Plain(cap_inlines) })
    or pandoc.Caption({})

  local fig = pandoc.Figure({ pandoc.Plain({ img }) }, caption, fig_attr)

  if FORMAT == "typst" then
    local blocks = pandoc.List()
    if no_frame then
      blocks:insert(pandoc.RawBlock("typst", '#state("sm-no-frame", false).update(true)'))
    end
    if align ~= nil then
      blocks:insert(pandoc.RawBlock("typst", "#align(" .. align .. ")["))
      blocks:insert(fig)
      blocks:insert(pandoc.RawBlock("typst", "]"))
    else
      blocks:insert(fig)
    end
    if no_frame then
      blocks:insert(pandoc.RawBlock("typst", '#state("sm-no-frame", false).update(false)'))
    end
    if #blocks == 1 then
      return blocks[1]
    end
    return blocks
  end

  return fig
end

function RawBlock(el)
  if el.format == "html" and el.text:find("<!-- sm-table-fallback -->", 1, true) then
    if FORMAT == "html" or FORMAT == "html5" or FORMAT == "epub" or FORMAT == "epub3" then
      return el
    end
    local doc = pandoc.read(el.text, "html")
    if doc and #doc.blocks > 0 then
      return doc.blocks
    end
  end
  return nil
end
"""

_HTML_TABLE_FALLBACK_CSS = """
table.sm-table { border-collapse: collapse; width: 100%; margin: 1em 0; }
table.sm-table.sm-width-auto { width: auto; }
table.sm-table th, table.sm-table td { padding: 0.35em 0.55em; vertical-align: top; }
table.sm-table.sm-density-compact th, table.sm-table.sm-density-compact td { padding: 0.2em 0.4em; }
table.sm-table.sm-density-airy th, table.sm-table.sm-density-airy td { padding: 0.55em 0.75em; }
table.sm-table thead th { background: var(--sm-tbl-header-bg, #eae6dc); font-weight: bold; }
table.sm-table.sm-caption-bottom caption { caption-side: bottom; }
table.sm-table.sm-border-grid th, table.sm-table.sm-border-grid td { border: var(--sm-tbl-stroke-w, 0.5pt) solid #a0a0a0; }
table.sm-table.sm-border-horizontal th, table.sm-table.sm-border-horizontal td { border-bottom: var(--sm-tbl-stroke-w, 0.4pt) solid #c3c3c3; }
table.sm-table.sm-border-booktabs, table.sm-table:not([class*="sm-border-"]) { border-top: 1pt solid #323232; border-bottom: 1pt solid #323232; }
table.sm-table.sm-border-booktabs thead, table.sm-table:not([class*="sm-border-"]) thead { border-bottom: 0.65pt solid #505050; }
table.sm-table.sm-zebra-rows tbody tr:nth-child(even) { background: var(--sm-tbl-zebra-bg, #f5f3ee); }
table.sm-table.sm-zebra-cols td:nth-child(even), table.sm-table.sm-zebra-cols th:nth-child(even) { background: var(--sm-tbl-zebra-bg, #f5f3ee); }
"""

_DJOT_ENDNOTES_POS_LUA = r"""
function Pandoc(doc)
  if FORMAT ~= "typst" then
    return nil
  end
  local blocks = doc.blocks
  local lang = pandoc.utils.stringify(doc.meta.lang or "de")
  local bib_title = lang:sub(1, 2) == "en" and "References" or "Literaturverzeichnis"

  for i = 1, #blocks do
    local blk = blocks[i]
    if blk.t == "Div" and blk.identifier == "refs" then
      local has_heading = (i > 1 and blocks[i - 1].t == "Header" and blocks[i - 1].level <= 2)
      if has_heading then
        table.insert(blocks, i - 1, pandoc.RawBlock("typst", '#metadata("ENDNOTES_HERE")'))
      else
        table.insert(blocks, i, pandoc.Header(1, { pandoc.Str(bib_title) }))
        table.insert(blocks, i, pandoc.RawBlock("typst", '#metadata("ENDNOTES_HERE")'))
      end
      return doc
    end
  end
  return nil
end
"""

_DJOT_ICML_DIVS_LUA = r"""
local function sanitize_style_name(name)
  return (name or ""):gsub('[<>&"\']', "")
end

function Div(el)
  if FORMAT ~= "icml" then
    return nil
  end
  if el.identifier == "refs" or not el.classes or #el.classes == 0 then
    return nil
  end

  local style_name = sanitize_style_name(el.classes[1])
  if style_name == "" then
    return nil
  end

  local fragment = pandoc.write(pandoc.Pandoc(el.content), "icml")
  if not fragment or fragment == "" then
    return nil
  end

  local target = 'AppliedParagraphStyle="ParagraphStyle/' .. style_name .. '"'
  local replaced, count = fragment:gsub('AppliedParagraphStyle="ParagraphStyle/Paragraph"', target)
  if count == 0 then
    replaced = fragment:gsub('AppliedParagraphStyle="ParagraphStyle/[^"]+"', target)
  end

  return pandoc.RawBlock("icml", replaced)
end
"""

_CLEAN_IMPORT_LUA = r"""
function Div(el)
  local blocks = pandoc.List()
  for _, blk in ipairs(el.content) do
    if blk.t == "Plain" then
      blocks:insert(pandoc.Para(blk.content))
    else
      blocks:insert(blk)
    end
  end
  return blocks
end

function Span(el)
  return el.content
end

local function strip_attr(el)
  el.attr = pandoc.Attr()
  return el
end

Header = strip_attr
Link = strip_attr
Image = strip_attr
Table = strip_attr
Code = strip_attr

function CodeBlock(el)
  el.identifier = ""
  el.attributes = {}
  return el
end

function RawBlock(el)
  if el.format == "html" then
    return {}
  end
end

function RawInline(el)
  if el.format == "html" then
    return {}
  end
end
"""


# Typst-Hilfsmodule, die nicht als eigenständige Hauptvorlage angeboten werden sollen
TYPST_HELPER_EXACT = frozenset({
    "table_style.typ",
    "feinsatz.typ",
    "jahrbuch_bausteine.typ",
    "val_bausteine.typ",
})
TYPST_HELPER_SUFFIXES = ("_style.typ", "_bausteine.typ", "_helper.typ", "_lib.typ")


def is_helper_typst_file(filename: str) -> bool:
    """Prüft, ob eine .typ-Datei ein internes Hilfsmodul statt einer Hauptvorlage ist."""
    low = (filename or "").lower()
    if low in TYPST_HELPER_EXACT:
        return True
    return any(low.endswith(suf) for suf in TYPST_HELPER_SUFFIXES)


def list_available_typst_templates(prefix: str = "") -> list[Path]:
    """Listet alle nutzbaren Typst-Hauptvorlagen aus assets/templates/ (ohne Hilfsmodule)."""
    if not TEMPLATES_DIR.exists():
        return []
    files = [f for f in sorted(TEMPLATES_DIR.glob("*.typ")) if not is_helper_typst_file(f.name)]
    if prefix:
        filtered = [f for f in files if f.name.lower().startswith(prefix.lower())]
        return filtered or files
    return files


def list_available_csl_files(project_root: Path | None = None) -> list[tuple[str, Path]]:
    """Listet verfügbare .csl-Dateien auf (Projektordner vor assets/csl vor assets/templates)."""
    found: list[tuple[str, Path]] = []
    seen_names: set[str] = set()

    if project_root and project_root.exists():
        for csl in sorted(project_root.glob("*.csl")):
            key = csl.name.lower()
            if key not in seen_names:
                seen_names.add(key)
                found.append((f"{csl.stem} (Projekt)", csl))

    for folder in (CSL_DIR, TEMPLATES_DIR):
        if folder.exists():
            for csl in sorted(folder.glob("*.csl")):
                key = csl.name.lower()
                if key not in seen_names:
                    seen_names.add(key)
                    found.append((csl.stem, csl))

    return found


def resolve_csl_path(csl_ref: str, project_root: Path | None = None) -> Path | None:
    """Löst einen CSL-Dateinamen oder Pfad (z. B. aus projekt.yaml) zu einer echten Datei auf."""
    ref = (csl_ref or "").strip()
    if not ref or ref == "__none__":
        return None

    direct = Path(ref)
    if direct.is_absolute() and direct.exists():
        return direct

    candidates: list[Path] = []
    if project_root is not None:
        candidates.append(project_root / ref)
    candidates.append(CSL_DIR / ref)
    candidates.append(TEMPLATES_DIR / ref)

    for cand in candidates:
        if cand.exists():
            return cand
    return None


@dataclass
class ExportOptions:
    """Konfiguration für einen einzelnen Export-Lauf."""

    format_key: str  # "pdf_book" | "pdf_letter" | "epub" | "html" | "html_site" | "odt" | "latex" | "markdown" | "icml"
    output_path: Path
    title: str = ""
    subtitle: str = ""
    author: str = ""
    imprint: str = ""
    lang: str = "de"
    # Buchdruck-Parameter (Typst)
    paper: str = "a5"  # "a5" | "a4" | "taschenbuch" | "jahrbuch"
    columns: int = 1
    font_size: float = 10.5
    margin_inside: float = 20.0
    margin_outside: float = 16.0
    include_frontmatter: bool | None = None
    include_toc: bool = False
    toc_depth: int = 2
    template_path: Path | None = None
    # Brief-Parameter (DIN 5008)
    sender_name: str = ""
    sender_address: str = ""
    sender_contact: str = ""
    recipient: str = ""
    subject: str = ""
    letter_date: str = ""
    reference: str = ""
    footer_text: str = ""
    logo_path: Path | None = None
    fold_marks: bool = True
    # ePub / HTML / Medien / Typst-Extras
    cover_path: Path | None = None
    css_path: Path | None = None
    resource_dir: Path | None = None
    extra_meta: dict[str, str] = field(default_factory=dict)
    typst_extra_inputs: dict[str, str] = field(default_factory=dict)
    # Plugin-API v2.1+ Erweiterungen (Typst-Module, CSS, Lua-Filter)
    extra_typst_files: list[Path] = field(default_factory=list)
    typst_imports: list[str] = field(default_factory=list)
    extra_css: list[str] = field(default_factory=list)
    extra_lua_filters: list[Path] = field(default_factory=list)
    # BibTeX & Citeproc
    bibliography_path: Path | None = None
    csl_path: Path | None = None
    auto_csl: bool = True
    citeproc: bool = True
    include_bibliography: bool = True


@dataclass
class TypstErrorLocation:
    """Strukturierte Ortsangabe für einen Typst-Kompilierungsfehler."""

    source_file: str  # z. B. "content.typ" oder Name der Vorlage
    typst_line: int  # 1-basierte Zeile in source_file
    typst_col: int = 1
    message: str = ""
    is_template_error: bool = False
    typst_snippet: str = ""
    djot_line: int | None = None  # 1-basierte Zeile im Manuskript / Kapitel
    matched_text: str = ""
    chapter_index: int | None = None
    chapter_title: str = ""
    chapter_path: Path | None = None


class ExportError(RuntimeError):
    """Wird geworfen, wenn Pandoc oder Typst einen Fehler meldet."""

    def __init__(self, message: str, *, location: TypstErrorLocation | None = None):
        super().__init__(message)
        self.location = location


_TYPST_ERR_LOC_RE = re.compile(r"(?:┌─|-->)\s+(.+?):(\d+):(\d+)\s*$", re.MULTILINE)
_TYPST_ERR_MSG_RE = re.compile(r"^error:\s*(.+)$", re.MULTILINE)
_TYPST_UNKNOWN_VAR_RE = re.compile(r"unknown variable:\s*([A-Za-z0-9_-]+)", re.IGNORECASE)
_TYPST_IMAGE_CALL_RE = re.compile(r'image\(\s*"([^"]+)"')
_TYPST_CITE_CALL_RE = re.compile(r"cite\(\s*<([^>]+)>")
_TYPST_MACRO_HINTS: tuple[tuple[str, str], ...] = (
    ("#halbe_leerzeile", "halbe-leerzeile"),
    ("#leerzeile", "leerzeile"),
    ("#seitenumbruch", "seitenumbruch"),
    ("#rechte_seite", "rechte-seite"),
    ("#bildreihe", "bildreihe"),
    ("#umfluss", "umfluss"),
    ("#beitrag", "beitrag"),
    ("#korrespondenz", "korrespondenz"),
    ("#impressum", "impressum"),
    ("#nach_autoren", "nach_autoren"),
    ("#vers_zentriert", "vers"),
    ("#vers(", "vers"),
    ("#with-table-style", "=typst"),
    ("#table(", "=typst"),
    ("#sperren", "sperren"),
    ("#versalien", "versalien"),
    ("#kapitaelchen", "kapitaelchen"),
    ("#zusammenhalten", "zusammenhalten"),
    ("#kein_einzug", "kein-einzug"),
)


def parse_typst_error_location(stderr: str) -> tuple[str, int, int, str] | None:
    """Extrahiert (Dateiname, Zeile, Spalte, Kurztext) aus einer Typst-Fehlermeldung."""
    if not stderr:
        return None
    m_loc = _TYPST_ERR_LOC_RE.search(stderr)
    if not m_loc:
        return None
    raw_path = m_loc.group(1).strip()
    filename = raw_path.replace("\\", "/").rsplit("/", 1)[-1]
    line = int(m_loc.group(2))
    col = int(m_loc.group(3))
    m_msg = _TYPST_ERR_MSG_RE.search(stderr)
    summary = m_msg.group(1).strip() if m_msg else ""
    return filename, line, col, summary


def _extract_probe_tokens(typst_line_text: str) -> list[str]:
    """Gewinnt saubere Such-Tokens (Wörter/Pfade/Zitate) aus einer Typst-Codezeile."""
    tokens: list[str] = []
    for m in _TYPST_IMAGE_CALL_RE.finditer(typst_line_text):
        p = m.group(1).strip()
        if p:
            tokens.append(p)
            tokens.append(p.replace("\\", "/").rsplit("/", 1)[-1])
    for m in _TYPST_CITE_CALL_RE.finditer(typst_line_text):
        tokens.append(f"@{m.group(1).strip()}")

    # Typst-Kommandos und Markup-Rauschen entfernen, Textwörter behalten
    cleaned = re.sub(r"#[A-Za-z_][A-Za-z0-9_-]*", " ", typst_line_text)
    cleaned = re.sub(r"\\(.)", r"\1", cleaned)
    for word in re.findall(r"[A-Za-zÄÖÜäöüß0-9_-]{4,}", cleaned):
        if word.lower() not in ("auto", "true", "false", "left", "right", "center", "table", "figure", "columns", "align"):
            tokens.append(word)
    # Duplikate entfernen, Reihenfolge wahren
    seen: set[str] = set()
    uniq: list[str] = []
    for t in tokens:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(t)
    return uniq


def _build_typst_line_hints(err_line: str, summary_msg: str) -> list[str]:
    hints: list[str] = []
    for macro, djot_kw in _TYPST_MACRO_HINTS:
        if macro in err_line:
            hints.append(djot_kw)
    m_var = _TYPST_UNKNOWN_VAR_RE.search(summary_msg or "")
    if m_var:
        var_name = m_var.group(1)
        hints.append(var_name)
        if "_" in var_name:
            hints.append(var_name.replace("_", "-"))
    return hints


def _score_djot_lines(
    djot_lines: list[str],
    *,
    err_line: str,
    neighbor_lines: list[str],
    hints: list[str],
    typst_rel_pos: float,
) -> tuple[int, str] | None:
    if not djot_lines:
        return None
    primary_tokens = _extract_probe_tokens(err_line)
    neighbor_tokens: list[str] = []
    for nl in neighbor_lines:
        neighbor_tokens.extend(_extract_probe_tokens(nl))
    # Duplikate in Nachbar-Tokens kappen
    neighbor_tokens = list(dict.fromkeys(neighbor_tokens))[:14]

    n_dj = len(djot_lines)
    best_idx: int | None = None
    best_score = -1e9
    best_match_strength = 0.0

    lower_lines = [ln.lower() for ln in djot_lines]

    for idx, low in enumerate(lower_lines):
        if not low.strip():
            continue
        strength = 0.0
        for h in hints:
            if h.lower() in low:
                strength += 12.0
        for tok in primary_tokens:
            if tok.lower() in low:
                strength += 4.5
        if neighbor_tokens:
            win_start = max(0, idx - 3)
            win_end = min(n_dj, idx + 4)
            window_text = " ".join(lower_lines[win_start:win_end])
            for ntok in neighbor_tokens:
                if ntok.lower() in window_text:
                    strength += 1.5

        if strength <= 0.0:
            continue

        dj_rel = idx / max(1, n_dj - 1)
        score = strength - 3.5 * abs(dj_rel - typst_rel_pos)
        if score > best_score:
            best_score = score
            best_idx = idx
            best_match_strength = strength

    if best_idx is not None and best_match_strength > 0.0:
        return best_idx + 1, djot_lines[best_idx].strip()

    # Fallback: proportional in den Text springen (auf nächste nicht-leere Zeile)
    approx = max(0, min(n_dj - 1, int(round(typst_rel_pos * max(0, n_dj - 1)))))
    for delta in range(0, min(12, n_dj)):
        for cand in (approx + delta, approx - delta):
            if 0 <= cand < n_dj and djot_lines[cand].strip():
                return cand + 1, djot_lines[cand].strip()
    return approx + 1, djot_lines[approx].strip()


def locate_typst_error_in_djot(
    content_typ_text: str,
    typst_line: int,
    djot_source: str,
    *,
    summary_msg: str = "",
    chapters: list[tuple[str, str]] | None = None,
    chapter_paths: list[Path | None] | None = None,
) -> tuple[int | None, str, int | None, str, Path | None]:
    """Ordnet eine Zeilennummer in content.typ der wahrscheinlichsten Stelle im .dj-Manuskript zu.

    Liefert (djot_line_1based, matched_text, chapter_index, chapter_title, chapter_path).
    """
    typst_lines = content_typ_text.splitlines()
    if not typst_lines:
        return None, "", None, "", None

    # Vorangestellte #import-Zeilen beim relativen Positionsanteil ignorieren
    body_start = 0
    while body_start < len(typst_lines) and (
        typst_lines[body_start].strip() == "" or typst_lines[body_start].lstrip().startswith("#import ")
    ):
        body_start += 1

    eff_idx = max(0, min(len(typst_lines) - 1, typst_line - 1))
    err_line = typst_lines[eff_idx]
    neighbor_lines = [
        typst_lines[i]
        for i in range(max(body_start, eff_idx - 3), min(len(typst_lines), eff_idx + 4))
        if i != eff_idx and typst_lines[i].strip()
    ]
    body_len = max(1, len(typst_lines) - body_start)
    typst_rel_pos = max(0.0, min(1.0, (eff_idx - body_start) / max(1, body_len - 1)))
    hints = _build_typst_line_hints(err_line, summary_msg)

    # Projekt-Export: Kapitelweise zuordnen, damit Kapitel + lokale Zeile exakt stimmen
    if chapters:
        flat_lines: list[str] = []
        line_meta: list[tuple[int, int, str, Path | None]] = []  # (ch_idx, local_line_1b, ch_title, ch_path)
        for ch_idx, (ch_title, ch_body) in enumerate(chapters):
            ch_path = chapter_paths[ch_idx] if (chapter_paths and ch_idx < len(chapter_paths)) else None
            ch_lines = ch_body.splitlines() or [""]
            for l_idx, ln in enumerate(ch_lines, start=1):
                flat_lines.append(ln)
                line_meta.append((ch_idx, l_idx, ch_title, ch_path))
            # Trenn-Leerzeile zwischen Kapiteln (analog merge_chapters_djot)
            flat_lines.append("")
            line_meta.append((ch_idx, len(ch_lines), ch_title, ch_path))

        res = _score_djot_lines(
            flat_lines,
            err_line=err_line,
            neighbor_lines=neighbor_lines,
            hints=hints,
            typst_rel_pos=typst_rel_pos,
        )
        if res is not None:
            flat_1b, matched = res
            ch_idx, local_line, ch_title, ch_path = line_meta[max(0, min(len(line_meta) - 1, flat_1b - 1))]
            return local_line, matched, ch_idx, ch_title, ch_path
        return None, "", None, "", None

    # Einzeldatei-Export
    djot_lines = djot_source.splitlines()
    res = _score_djot_lines(
        djot_lines,
        err_line=err_line,
        neighbor_lines=neighbor_lines,
        hints=hints,
        typst_rel_pos=typst_rel_pos,
    )
    if res is not None:
        line_1b, matched = res
        return line_1b, matched, None, "", None
    return None, "", None, "", None


def _run_cmd(cmd: list[str], cwd: Path | None = None, input_text: str | None = None) -> str:
    """Führt ein externes CLI-Werkzeug sauber (unter Windows ohne Konsolenfenster) aus."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
    except OSError as exc:
        raise ExportError(f"Programm konnte nicht gestartet werden:\n{cmd[0]}\n({exc})") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise ExportError(f"Fehler bei {Path(cmd[0]).name} (Code {proc.returncode}):\n{err}")
    return proc.stdout


_TYPST_REMOTE_IMG_RE = re.compile(
    r'image\(\s*"(https?://[^"]+)"((?:[^")]|"[^"]*")*)\)'
)


def _guess_image_ext(url: str, content_type: str, data: bytes) -> str:
    ct = (content_type or "").split(";", 1)[0].strip().lower()
    ct_map = {
        "image/svg+xml": ".svg",
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/gif": ".gif",
        "image/webp": ".webp",
    }
    if ct in ct_map:
        return ct_map[ct]
    head = data[:64].lstrip()
    if head.startswith((b"<svg", b"<?xml")):
        return ".svg"
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if head.startswith(b"RIFF") and b"WEBP" in head[:16]:
        return ".webp"
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix in (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp"):
        return suffix
    return ""


def _localize_typst_remote_images(content_typ: Path, tmp_dir: Path) -> None:
    """Lädt http(s)-Bilder in content.typ lokal in tmp_dir herunter (Typst blockt Netzwerkzugriff)."""
    text = content_typ.read_text(encoding="utf-8")
    if "http://" not in text and "https://" not in text:
        return

    cache: dict[str, str | None] = {}
    counter = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal counter
        url = match.group(1)
        rest_args = match.group(2)

        if url not in cache:
            local_name: str | None = None
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; SchreibmaschinePY)"},
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    data = resp.read()
                    ct = resp.headers.get("Content-Type", "")
                ext = _guess_image_ext(url, ct, data)
                if ext and data:
                    counter += 1
                    local_name = f"_remote_img_{counter}{ext}"
                    (tmp_dir / local_name).write_bytes(data)
            except Exception:
                local_name = None
            cache[url] = local_name

        local_file = cache[url]
        if local_file:
            return f'image("{local_file}"{rest_args})'

        # Offline-/Fehler-Fallback, damit der PDF-Export nicht abbricht
        m_alt = re.search(r'alt:\s*"([^"]*)"', rest_args)
        label = (
            (m_alt.group(1) if m_alt and m_alt.group(1).strip() else url)
            .replace("\\", "\\\\")
            .replace('"', '\\"')
        )
        return f'text(size: 0.85em, style: "italic", fill: luma(110), "[Bild: {label}]")'

    updated = _TYPST_REMOTE_IMG_RE.sub(_replace, text)
    if updated != text:
        content_typ.write_text(updated, encoding="utf-8")


_TYPST_LOCAL_IMG_RE = re.compile(r'image\(\s*"([^"]+)"([^)]*)\)')


def _localize_typst_local_images(content_typ: Path, tmp_dir: Path, res_dir: Path | None) -> None:
    """Kopiert lokale Bilder außerhalb von tmp_dir (z. B. absolute Pfade oder ../...) in den Typst-Root.

    Verhindert Typst-Fehler vom Typ 'access denied: cannot read outside of root',
    ohne das eigentliche .dj-Manuskript zu verändern.
    """
    text = content_typ.read_text(encoding="utf-8")
    if 'image("' not in text:
        return

    tmp_resolved = tmp_dir.resolve()
    cache: dict[str, str] = {}
    counter = 0

    def _is_inside_tmp(rel_path: str) -> bool:
        try:
            cand = (tmp_dir / rel_path).resolve()
            cand.relative_to(tmp_resolved)
            return cand.is_file()
        except Exception:
            return False

    def _find_local_file(raw_un: str) -> Path | None:
        variants = [raw_un]
        unq = urllib.parse.unquote(raw_un)
        if unq != raw_un:
            variants.append(unq)

        for v in variants:
            p = Path(v)
            if p.is_absolute() and p.is_file():
                return p
            if res_dir is not None:
                cand = (res_dir / v)
                if cand.is_file():
                    return cand
                # Fallback: Dateiname direkt in res_dir/bilder/
                cand_b = res_dir / "bilder" / p.name
                if cand_b.is_file():
                    return cand_b
        return None

    def _replace(match: re.Match) -> str:
        nonlocal counter
        raw_lit = match.group(1)
        rest_args = match.group(2)
        if raw_lit.lower().startswith(("http://", "https://")):
            return match.group(0)

        raw_un = raw_lit.replace("\\\\", "\\").strip()
        if not raw_un:
            return match.group(0)

        # Standardfall (z. B. bilder/foto.jpg liegt bereits im tmp_dir) -> unverändert lassen
        if not Path(raw_un).is_absolute() and _is_inside_tmp(raw_un):
            return match.group(0)

        if raw_lit in cache:
            return f'image("{cache[raw_lit]}"{rest_args})'

        src_file = _find_local_file(raw_un)
        if src_file is None:
            return match.group(0)

        counter += 1
        ext = src_file.suffix.lower() or ".png"
        local_name = f"_local_img_{counter}{ext}"
        try:
            shutil.copy2(src_file, tmp_dir / local_name)
        except OSError:
            return match.group(0)

        cache[raw_lit] = local_name
        return f'image("{local_name}"{rest_args})'

    updated = _TYPST_LOCAL_IMG_RE.sub(_replace, text)
    if updated != text:
        content_typ.write_text(updated, encoding="utf-8")


_DJOT_IMG_LINK_RE = re.compile(r"(!\[[^\]]*\]\()([^)\n]+)(\))")


def _slugify_media_stem(raw: str) -> str:
    repl = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"}
    s = raw
    for k, v in repl.items():
        s = s.replace(k, v)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_").lower()
    return s or "bild"


@dataclass
class ImportMediaResult:
    """Ergebnis eines Dokument-Imports inkl. extrahierter Medien (noch nicht auf Platte geschrieben)."""

    djot_text: str
    media_files: dict[str, bytes] = field(default_factory=dict)  # "bilder/<name>" -> Bytes


def save_imported_media(
    djot_text: str,
    media_files: dict[str, bytes],
    target_base_dir: Path,
) -> tuple[str, int]:
    """Speichert importierte Medien kollisionsfrei nach <target_base_dir>/bilder/ und aktualisiert Pfade im Djot.

    Liefert (aktualisierter_djot_text, anzahl_gespeicherter_oder_wiederverwendeter_bilder).
    """
    if not media_files:
        return djot_text, 0

    bilder_dir = target_base_dir / "bilder"
    bilder_dir.mkdir(parents=True, exist_ok=True)

    updated_djot = djot_text
    saved = 0

    for rel_key, data in media_files.items():
        orig_name = Path(rel_key).name
        stem = Path(orig_name).stem
        ext = Path(orig_name).suffix.lower() or ".png"
        target = bilder_dir / f"{stem}{ext}"

        counter = 1
        while target.exists():
            try:
                if target.read_bytes() == data:
                    break
            except OSError:
                pass
            target = bilder_dir / f"{stem}_{counter}{ext}"
            counter += 1

        if not target.exists():
            target.write_bytes(data)

        final_rel = f"bilder/{target.name}"
        if final_rel != rel_key:
            updated_djot = updated_djot.replace(f"]({rel_key})", f"]({final_rel})")
        saved += 1

    return updated_djot, saved


def _prepend_typst_imports(content_typ: Path, imports: list[str], tmp_dir: Path) -> None:
    """Schreibt angeforderte Typst-Modul-Imports (#import "<modul>.typ": *) an den Kopf von content.typ."""
    text = content_typ.read_text(encoding="utf-8")
    header_lines: list[str] = []
    seen: set[str] = set()

    # Pro-Tabelle-Stil-Wrapper (#with-table-style) bei Bedarf automatisch aus table_style.typ importieren
    if "#with-table-style(" in text and (tmp_dir / "table_style.typ").exists():
        style_import = '#import "table_style.typ": with-table-style'
        if style_import not in text:
            header_lines.append(style_import)

    for raw_mod in imports or []:
        mod_name = Path(str(raw_mod).strip()).name
        if not mod_name:
            continue
        if not mod_name.endswith(".typ"):
            mod_name += ".typ"
        key = mod_name.lower()
        if key in seen:
            continue
        seen.add(key)

        if not (tmp_dir / mod_name).exists():
            continue

        import_stmt = f'#import "{mod_name}": *'
        if import_stmt not in text:
            header_lines.append(import_stmt)

    if header_lines:
        content_typ.write_text("\n".join(header_lines) + "\n\n" + text, encoding="utf-8")


def _register_icml_custom_styles(icml_path: Path) -> None:
    """Trägt eigene Div-Absatzformate (ParagraphStyle/...) sauber in <RootParagraphStyleGroup> der ICML ein."""
    if not icml_path.exists():
        return
    xml = icml_path.read_text(encoding="utf-8")
    used = set(re.findall(r'AppliedParagraphStyle="ParagraphStyle/([^"]+)"', xml))
    if not used:
        return
    declared = set(re.findall(r'<ParagraphStyle\s+[^>]*Self="ParagraphStyle/([^"]+)"', xml))
    missing = sorted(used - declared)
    if not missing:
        return

    insert_block = "\n".join(
        f'    <ParagraphStyle Self="ParagraphStyle/{name}" Name="{name}" />'
        for name in missing
    )
    if "</RootParagraphStyleGroup>" in xml:
        xml = xml.replace("</RootParagraphStyleGroup>", f"{insert_block}\n  </RootParagraphStyleGroup>", 1)
        icml_path.write_text(xml, encoding="utf-8")


_RE_FENCED_CODE = re.compile(r"(^`{3,}.*?^`{3,}\s*$)", re.MULTILINE | re.DOTALL)
_RE_FOOTNOTE_LABEL = re.compile(r"(?<!\\)\[\^([^\]\n]+)\]")


def _prefix_chapter_footnotes(body: str, prefix: str) -> str:
    """Macht Fußnoten-Labels ([^1], [^1]:) pro Kapitel eindeutig, damit sie beim Projekt-Export nicht kollidieren."""
    parts = _RE_FENCED_CODE.split(body)
    for i in range(0, len(parts), 2):
        parts[i] = _RE_FOOTNOTE_LABEL.sub(rf"[^{prefix}\1]", parts[i])
    return "".join(parts)


class Exporter:
    """Zentrale Export- und Import-Engine für Pandoc & Typst."""

    def __init__(self, settings: AppSettings, plugin_manager=None):
        self.settings = settings
        self.plugin_manager = plugin_manager

    def pandoc_exe(self) -> str:
        exe = self.settings.tool_paths.get("pandoc", "").strip()
        if not is_tool_available(exe):
            raise ExportError("Pandoc wurde nicht gefunden. Bitte Pfad unter Programmeinstellungen (Strg+,) prüfen.")
        return exe

    def typst_exe(self) -> str:
        exe = self.settings.tool_paths.get("typst", "").strip()
        if not is_tool_available(exe):
            raise ExportError("Typst wurde nicht gefunden. Bitte Pfad unter Programmeinstellungen (Strg+,) prüfen.")
        return exe

    @staticmethod
    def _resolve_resource_dir(opt: ExportOptions) -> Path | None:
        """Ermittelt das Basisverzeichnis für relative Medienpfade (z. B. bilder/)."""
        if opt.resource_dir and opt.resource_dir.exists():
            return opt.resource_dir
        if opt.bibliography_path and opt.bibliography_path.parent.exists():
            return opt.bibliography_path.parent
        for cand in (opt.output_path.parent, opt.output_path.parent.parent):
            if (cand / "bilder").is_dir():
                return cand
        return None

    def _append_citation_args(self, cmd: list[str], opt: ExportOptions, tmp_dir: Path) -> None:
        """Aktiviert Bildunterschriften/Ausrichtung, Plugin-Lua-Filter sowie [@key]-Zitate (--citeproc)."""
        fig_filter = tmp_dir / "djot_figures.lua"
        fig_filter.write_text(_DJOT_FIGURES_LUA, encoding="utf-8")

        bib_file = None
        if opt.citeproc:
            bib_file = opt.bibliography_path
            if bib_file is None:
                for cand in (
                    opt.output_path.parent / "literatur.bib",
                    opt.output_path.parent.parent / "literatur.bib",
                ):
                    if cand.exists():
                        bib_file = cand
                        break

        if bib_file and bib_file.exists():
            cite_filter = tmp_dir / "djot_citations.lua"
            cite_filter.write_text(_DJOT_CITATIONS_LUA, encoding="utf-8")

            # Reihenfolge: 1. [@key] erkennen -> 2. Bilder + Zitate zu Figure bauen -> 3. --citeproc
            cmd.extend(["--lua-filter", str(cite_filter)])
            cmd.extend(["--lua-filter", str(fig_filter)])
            cmd.extend(["--bibliography", str(bib_file), "--citeproc"])

            if not opt.include_bibliography:
                cmd.extend(["--metadata", "suppress-bibliography=true"])

            csl = opt.csl_path
            if csl is None and opt.auto_csl:
                csl = resolve_csl_path("stadtarchiv.csl", project_root=bib_file.parent)
                if csl is None:
                    proj_csls = sorted(bib_file.parent.glob("*.csl"))
                    if proj_csls:
                        csl = proj_csls[0]

            if csl and csl.exists():
                cmd.extend(["--csl", str(csl)])

            if opt.include_bibliography:
                pos_filter = tmp_dir / "djot_endnotes_pos.lua"
                pos_filter.write_text(_DJOT_ENDNOTES_POS_LUA, encoding="utf-8")
                cmd.extend(["--lua-filter", str(pos_filter)])
        else:
            cmd.extend(["--lua-filter", str(fig_filter)])

        # InDesign-ICML: Eigene Djot-DIVs (::: stil) als benannte Absatzformate durchreichen
        if opt.format_key == "icml":
            icml_filter = tmp_dir / "djot_icml_divs.lua"
            icml_filter.write_text(_DJOT_ICML_DIVS_LUA, encoding="utf-8")
            cmd.extend(["--lua-filter", str(icml_filter)])

        # Zusätzliche Lua-Filter aus Plugins (API v2.1)
        for lua_path in opt.extra_lua_filters or []:
            p = Path(lua_path)
            if p.exists():
                cmd.extend(["--lua-filter", str(p)])

    # ------------------------------------------------------------------
    # Quellen zusammenführen (Einzeldatei oder gesamtes Buchprojekt)
    # ------------------------------------------------------------------
    @staticmethod
    def collect_project_chapters(project: BookProject) -> list[tuple[str, str]]:
        """Liest alle Kapitel eines Projekts als [(Titel, Djot-Text), ...] ein."""
        chapters: list[tuple[str, str]] = []
        proj_root = getattr(project, "root_dir", project.root)
        for rel in project.chapters:
            path = project.manuscript_dir / rel
            if not path.exists():
                path = proj_root / rel
            if not path.exists():
                continue
            doc = DjotDocument.load(path)
            ch_title = str(
                doc.metadata.get("titel")
                or doc.metadata.get("title")
                or path.stem.replace("_", " ").title()
            )
            chapters.append((ch_title, doc.body.strip()))
        return chapters

    @staticmethod
    def collect_project_chapter_paths(project: BookProject) -> list[Path]:
        """Liefert die aufgelösten Dateipfade der Projektkapitel in derselben Reihenfolge wie collect_project_chapters."""
        paths: list[Path] = []
        proj_root = getattr(project, "root_dir", project.root)
        for rel in project.chapters:
            path = project.manuscript_dir / rel
            if not path.exists():
                path = proj_root / rel
            if path.exists():
                paths.append(path)
        return paths

    @staticmethod
    def merge_chapters_djot(chapters: list[tuple[str, str]]) -> str:
        merged: list[str] = []
        for idx, (_title, body) in enumerate(chapters, start=1):
            if body:
                merged.append(_prefix_chapter_footnotes(body, f"k{idx}_"))
        return "\n\n".join(merged)

    # ------------------------------------------------------------------
    # Haupt-Export-Dispatcher (inkl. Plugin-API v2.1 Hooks)
    # ------------------------------------------------------------------
    def export_djot(
        self,
        djot_text: str,
        options: ExportOptions,
        chapters: list[tuple[str, str]] | None = None,
        chapter_paths: list[Path | None] | None = None,
    ) -> Path:
        fmt = options.format_key
        options.output_path.parent.mkdir(parents=True, exist_ok=True)

        # Original-Quelltext vor Preprozessoren für präzise Fehler-Rückzuordnung merken
        raw_djot = djot_text
        raw_chapters = list(chapters) if chapters is not None else None

        pm = self.plugin_manager
        if pm is not None:
            if hasattr(pm, "emit"):
                pm.emit("on_export_options", options)
            if hasattr(pm, "run_export_preprocessors"):
                djot_text = pm.run_export_preprocessors(djot_text, options)
                if chapters is not None:
                    chapters = [
                        (ch_title, pm.run_export_preprocessors(ch_body, options))
                        for ch_title, ch_body in chapters
                    ]

        if fmt not in ("pdf_book", "pdf_letter"):
            djot_text = convert_typst_tables_for_fallback(djot_text)
            if chapters is not None:
                chapters = [
                    (ch_title, convert_typst_tables_for_fallback(ch_body))
                    for ch_title, ch_body in chapters
                ]
            has_tbl_fallback = "<!-- sm-table-fallback -->" in djot_text or (
                chapters is not None and any("<!-- sm-table-fallback -->" in cb for _t, cb in chapters)
            )
            if has_tbl_fallback and fmt in ("html", "html_site", "epub"):
                if _HTML_TABLE_FALLBACK_CSS not in options.extra_css:
                    options.extra_css.append(_HTML_TABLE_FALLBACK_CSS)

        if fmt == "pdf_book":
            result = self._export_typst_pdf(
                djot_text,
                options,
                is_letter=False,
                raw_djot=raw_djot,
                raw_chapters=raw_chapters,
                chapter_paths=chapter_paths,
            )
        elif fmt == "pdf_letter":
            result = self._export_typst_pdf(
                djot_text,
                options,
                is_letter=True,
                raw_djot=raw_djot,
                raw_chapters=raw_chapters,
                chapter_paths=chapter_paths,
            )
        elif fmt == "html_site":
            result = self._export_html_site(djot_text, options, chapters)
        elif fmt in ("epub", "html", "odt", "latex", "markdown", "icml"):
            result = self._export_pandoc_direct(djot_text, options)
        else:
            raise ExportError(f"Unbekanntes Exportformat: {fmt}")

        if pm is not None and hasattr(pm, "emit"):
            pm.emit("on_after_export", result, fmt, options)

        return result

    # ------------------------------------------------------------------
    # PDF via Pandoc (Djot -> Typst) + Typst-Compile
    # ------------------------------------------------------------------
    def _export_typst_pdf(
        self,
        djot_text: str,
        opt: ExportOptions,
        is_letter: bool,
        *,
        raw_djot: str | None = None,
        raw_chapters: list[tuple[str, str]] | None = None,
        chapter_paths: list[Path | None] | None = None,
    ) -> Path:
        pandoc = self.pandoc_exe()
        typst = self.typst_exe()

        default_tpl = TEMPLATES_DIR / ("brief_din5008.typ" if is_letter else "buch_druck.typ")
        template_src = opt.template_path if (opt.template_path and opt.template_path.exists()) else default_tpl
        if not template_src.exists():
            raise ExportError(f"Typst-Vorlage fehlt: {template_src}")

        with tempfile.TemporaryDirectory(prefix="schreibmaschine_typst_") as tmp_str:
            tmp_dir = Path(tmp_str)
            djot_file = tmp_dir / "input.dj"
            content_typ = tmp_dir / "content.typ"
            main_typ = tmp_dir / "main.typ"

            djot_file.write_text(djot_text, encoding="utf-8")
            shutil.copy2(template_src, main_typ)

            # Gemeinsame Typst-Hilfsdateien (*_style.typ) mit in den Temp-Ordner kopieren
            copied_styles: set[str] = set()
            for search_dir in (template_src.parent, TEMPLATES_DIR):
                if search_dir.exists():
                    for style_file in search_dir.glob("*_style.typ"):
                        if style_file.name not in copied_styles:
                            shutil.copy2(style_file, tmp_dir / style_file.name)
                            copied_styles.add(style_file.name)

            # Zusätzliche Typst-Module aus Plugins (extra_typst_files) kopieren
            for extra_file in opt.extra_typst_files or []:
                src = Path(extra_file)
                if src.exists():
                    shutil.copy2(src, tmp_dir / src.name)

            # Angeforderte typst_imports ggf. automatisch aus Vorlagenordner mitkopieren
            for raw_mod in opt.typst_imports or []:
                mod_name = Path(str(raw_mod).strip()).name
                if not mod_name:
                    continue
                if not mod_name.endswith(".typ"):
                    mod_name += ".typ"
                if (tmp_dir / mod_name).exists():
                    continue
                for search_dir in (template_src.parent, TEMPLATES_DIR):
                    cand = search_dir / mod_name
                    if cand.exists():
                        shutil.copy2(cand, tmp_dir / mod_name)
                        break

            # Projekt-Bilderordner (bilder/) für relative Bildpfade mit bereitstellen
            res_dir = self._resolve_resource_dir(opt)
            if res_dir and (res_dir / "bilder").is_dir():
                shutil.copytree(res_dir / "bilder", tmp_dir / "bilder", dirs_exist_ok=True)

            # 1. Pandoc: Djot -> reiner Typst-Inhalt (inkl. [@key]-Zitaten)
            p_cmd = [
                pandoc,
                "-f",
                "djot",
                "-t",
                "typst",
                "--metadata",
                f"lang={opt.lang or 'de'}",
                str(djot_file),
                "-o",
                str(content_typ),
            ]
            self._append_citation_args(p_cmd, opt, tmp_dir)
            _run_cmd(p_cmd, cwd=tmp_dir)
            _localize_typst_remote_images(content_typ, tmp_dir)
            _localize_typst_local_images(content_typ, tmp_dir, res_dir)
            _prepend_typst_imports(content_typ, opt.typst_imports, tmp_dir)

            # 2. Typst-Inputs vorbereiten
            inputs: dict[str, str] = {
                "lang": opt.lang or "de",
                "font_size": f"{opt.font_size:g}",
            }

            if is_letter:
                inputs.update(
                    {
                        "sender_name": opt.sender_name,
                        "sender_address": opt.sender_address,
                        "sender_contact": opt.sender_contact,
                        "recipient": opt.recipient,
                        "subject": opt.subject,
                        "reference": opt.reference,
                        "footer": opt.footer_text,
                        "fold_marks": "true" if opt.fold_marks else "false",
                    }
                )
                if opt.letter_date:
                    inputs["date"] = opt.letter_date
                if opt.logo_path and opt.logo_path.exists():
                    logo_name = f"logo{opt.logo_path.suffix.lower()}"
                    shutil.copy2(opt.logo_path, tmp_dir / logo_name)
                    inputs["logo"] = logo_name
            else:
                inputs.update(
                    {
                        "paper": opt.paper,
                        "columns": str(max(1, opt.columns)),
                        "margin_inside": f"{opt.margin_inside:g}",
                        "margin_outside": f"{opt.margin_outside:g}",
                        "title": opt.title,
                        "subtitle": opt.subtitle,
                        "author": opt.author,
                        "imprint": opt.imprint,
                        "toc": "true" if opt.include_toc else "false",
                        "toc_depth": str(max(1, min(6, opt.toc_depth))),
                    }
                )

            if opt.typst_extra_inputs:
                for raw_key, raw_val in opt.typst_extra_inputs.items():
                    key = str(raw_key).strip()
                    if key and raw_val is not None:
                        inputs[key] = str(raw_val)

            # Expliziter Vorspann-Schalter aus dem Export-Dialog hat immer Vorrang
            if not is_letter and opt.include_frontmatter is not None:
                inputs["frontmatter"] = "true" if opt.include_frontmatter else "false"

            try:
                result = render_typst(
                    template=main_typ,
                    output_pdf=opt.output_path,
                    inputs=inputs,
                    typst_bin=typst,
                    root_dir=tmp_dir,
                    cwd=tmp_dir,
                )
            except TypstError as exc:
                err_text = str(exc)
                loc: TypstErrorLocation | None = None
                parsed_loc = parse_typst_error_location(err_text)
                if parsed_loc is not None:
                    src_name, t_line, t_col, summary = parsed_loc
                    is_content = src_name.lower() == "content.typ"
                    display_file = template_src.name if src_name.lower() == "main.typ" else src_name
                    snippet = ""
                    src_file_path = tmp_dir / src_name
                    if src_file_path.exists():
                        src_lines = src_file_path.read_text(encoding="utf-8", errors="replace").splitlines()
                        if 1 <= t_line <= len(src_lines):
                            snippet = src_lines[t_line - 1].strip()

                    if is_content and content_typ.exists():
                        dj_line, matched, ch_idx, ch_title, ch_path = locate_typst_error_in_djot(
                            content_typ.read_text(encoding="utf-8", errors="replace"),
                            t_line,
                            raw_djot if raw_djot is not None else djot_text,
                            summary_msg=summary,
                            chapters=raw_chapters,
                            chapter_paths=chapter_paths,
                        )
                        loc = TypstErrorLocation(
                            source_file="content.typ",
                            typst_line=t_line,
                            typst_col=t_col,
                            message=summary,
                            is_template_error=False,
                            typst_snippet=snippet,
                            djot_line=dj_line,
                            matched_text=matched,
                            chapter_index=ch_idx,
                            chapter_title=ch_title,
                            chapter_path=ch_path,
                        )
                    else:
                        loc = TypstErrorLocation(
                            source_file=display_file,
                            typst_line=t_line,
                            typst_col=t_col,
                            message=summary,
                            is_template_error=True,
                            typst_snippet=snippet,
                        )
                raise ExportError(err_text, location=loc) from exc

        return result.output_pdf

    # ------------------------------------------------------------------
    # Direkt-Export via Pandoc (ePub, HTML, ODT, LaTeX, Markdown, ICML)
    # ------------------------------------------------------------------
    def _export_pandoc_direct(self, djot_text: str, opt: ExportOptions) -> Path:
        pandoc = self.pandoc_exe()
        target_map = {
            "epub": "epub3",
            "html": "html5",
            "odt": "odt",
            "latex": "latex",
            "markdown": "markdown",
            "icml": "icml",
        }
        to_fmt = target_map[opt.format_key]

        with tempfile.TemporaryDirectory(prefix="schreibmaschine_pandoc_") as tmp_str:
            tmp_dir = Path(tmp_str)
            djot_file = tmp_dir / "input.dj"
            djot_file.write_text(djot_text, encoding="utf-8")

            cmd = [pandoc, "-f", "djot", "-t", to_fmt, str(djot_file), "-o", str(opt.output_path)]

            if opt.format_key in ("epub", "html", "latex", "icml"):
                cmd.append("--standalone")
            if opt.include_toc and opt.format_key in ("epub", "html", "latex", "odt"):
                cmd.extend(["--toc", "--toc-depth", str(max(1, min(6, opt.toc_depth)))])

            if opt.title:
                cmd.extend(["--metadata", f"title={opt.title}"])
            if opt.subtitle:
                cmd.extend(["--metadata", f"subtitle={opt.subtitle}"])
            if opt.author:
                cmd.extend(["--metadata", f"author={opt.author}"])
            if opt.lang:
                cmd.extend(["--metadata", f"lang={opt.lang}"])

            if opt.format_key in ("epub", "html"):
                css = opt.css_path if (opt.css_path and opt.css_path.exists()) else (TEMPLATES_DIR / "ebook.css")
                if opt.extra_css:
                    base_css = css.read_text(encoding="utf-8") if css.exists() else ""
                    merged_css = tmp_dir / "merged_style.css"
                    merged_css.write_text(
                        base_css + "\n\n" + "\n\n".join(opt.extra_css),
                        encoding="utf-8",
                    )
                    cmd.extend(["--css", str(merged_css)])
                elif css.exists():
                    cmd.extend(["--css", str(css)])
                if opt.format_key == "html":
                    cmd.append("--embed-resources")

            if opt.format_key == "epub" and opt.cover_path and opt.cover_path.exists():
                cmd.extend(["--epub-cover-image", str(opt.cover_path)])

            res_dir = self._resolve_resource_dir(opt)
            if res_dir:
                cmd.extend(["--resource-path", os.pathsep.join([str(tmp_dir), str(res_dir)])])

            self._append_citation_args(cmd, opt, tmp_dir)
            _run_cmd(cmd, cwd=tmp_dir)

        if opt.format_key == "icml":
            _register_icml_custom_styles(opt.output_path)

        return opt.output_path

    # ------------------------------------------------------------------
    # HTML-Projekt-Export (Mini-CMS mit automatischer Kapitel-Navigation)
    # ------------------------------------------------------------------
    def _export_html_site(
        self,
        djot_text: str,
        opt: ExportOptions,
        chapters: list[tuple[str, str]] | None,
    ) -> Path:
        pandoc = self.pandoc_exe()
        site_dir = opt.output_path
        if site_dir.suffix.lower() == ".html":
            site_dir = site_dir.parent / site_dir.stem
        site_dir.mkdir(parents=True, exist_ok=True)

        res_dir = self._resolve_resource_dir(opt)
        if res_dir and (res_dir / "bilder").is_dir():
            shutil.copytree(res_dir / "bilder", site_dir / "bilder", dirs_exist_ok=True)

        pages = chapters if chapters else [(opt.title or "Dokument", djot_text)]
        css_src = opt.css_path if (opt.css_path and opt.css_path.exists()) else (TEMPLATES_DIR / "ebook.css")
        css_text = css_src.read_text(encoding="utf-8") if css_src.exists() else ""
        if opt.extra_css:
            css_text = css_text + "\n\n" + "\n\n".join(opt.extra_css)

        nav_entries: list[tuple[str, str]] = []
        for idx, (ch_title, _body) in enumerate(pages, start=1):
            fname = "index.html" if idx == 1 else f"kapitel_{idx:02d}.html"
            nav_entries.append((fname, ch_title))

        site_title = html.escape(opt.title or "SchreibmaschinePY")

        with tempfile.TemporaryDirectory(prefix="schreibmaschine_site_") as tmp_str:
            tmp_dir = Path(tmp_str)
            for idx, ((fname, ch_title), (_t, body)) in enumerate(zip(nav_entries, pages)):
                p_cmd = [
                    pandoc,
                    "-f",
                    "djot",
                    "-t",
                    "html5",
                    "--metadata",
                    f"lang={opt.lang or 'de'}",
                ]
                self._append_citation_args(p_cmd, opt, tmp_dir)
                body_html = _run_cmd(p_cmd, cwd=tmp_dir, input_text=body)

                nav_links = "\n".join(
                    f'<li><a href="{fn}" class="{"active" if fn == fname else ""}">{html.escape(title)}</a></li>'
                    for fn, title in nav_entries
                )
                prev_link = (
                    f'<a href="{nav_entries[idx - 1][0]}">← {html.escape(nav_entries[idx - 1][1])}</a>'
                    if idx > 0
                    else "<span></span>"
                )
                next_link = (
                    f'<a href="{nav_entries[idx + 1][0]}">{html.escape(nav_entries[idx + 1][1])} →</a>'
                    if idx + 1 < len(nav_entries)
                    else "<span></span>"
                )

                full_html = f"""<!DOCTYPE html>
<html lang="{html.escape(opt.lang or 'de')}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(ch_title)} — {site_title}</title>
  <style>
    {css_text}
    body {{ max-width: none; margin: 0; padding: 0; display: flex; min-height: 100vh; background: #faf8f3; }}
    nav.sidebar {{ width: 250px; background: #efece2; border-right: 1px solid #d8d1c2; padding: 1.5rem 1rem; flex-shrink: 0; }}
    nav.sidebar h2 {{ font-size: 1.05rem; margin-top: 0; color: #3b3934; }}
    nav.sidebar ul {{ list-style: none; padding: 0; margin: 0; }}
    nav.sidebar li {{ margin: 0.35rem 0; }}
    nav.sidebar a {{ text-decoration: none; color: #4a4740; display: block; padding: 0.3rem 0.5rem; border-radius: 4px; }}
    nav.sidebar a.active, nav.sidebar a:hover {{ background: #dfd8c6; color: #1a1917; font-weight: 600; }}
    main {{ flex: 1; max-width: 44rem; margin: 0 auto; padding: 2.2rem 2.5rem; }}
    footer.pager {{ display: flex; justify-content: space-between; margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #ddd; }}
    footer.pager a {{ color: #4a4740; text-decoration: none; font-weight: 600; }}
  </style>
</head>
<body>
  <nav class="sidebar">
    <h2>{site_title}</h2>
    <ul>{nav_links}</ul>
  </nav>
  <main>
    {body_html}
    <footer class="pager">{prev_link}{next_link}</footer>
  </main>
</body>
</html>
"""
                (site_dir / fname).write_text(full_html, encoding="utf-8")

        return site_dir / "index.html"

    # ------------------------------------------------------------------
    # Import & Bereinigtes Einfügen via Pandoc
    # ------------------------------------------------------------------
    def import_file_with_media(self, source_path: Path) -> ImportMediaResult:
        """Importiert .docx, .odt, .html oder .md via Pandoc nach Djot und sammelt eingebettete Bilder sauber ein.

        Alle Bildpfade im zurückgegebenen Djot zeigen portabel auf 'bilder/<dateiname>'.
        Die zugehörigen Bilddaten liegen als Bytes in ImportMediaResult.media_files und werden
        erst bei tatsächlicher Übernahme ins Zielverzeichnis geschrieben.
        """
        pandoc = self.pandoc_exe()
        ext = source_path.suffix.lower()
        fmt_map = {
            ".docx": "docx",
            ".odt": "odt",
            ".html": "html",
            ".htm": "html",
            ".md": "markdown",
            ".markdown": "markdown",
            ".txt": "markdown",
        }
        src_fmt = fmt_map.get(ext, "markdown")
        doc_slug = _slugify_media_stem(source_path.stem)[:28]

        media_files: dict[str, bytes] = {}
        with tempfile.TemporaryDirectory(prefix="schreibmaschine_import_") as tmp_str:
            tmp_dir = Path(tmp_str)
            media_stage = tmp_dir / "_media"
            lua_filter = tmp_dir / "clean_import.lua"
            lua_filter.write_text(_CLEAN_IMPORT_LUA, encoding="utf-8")

            cmd = [
                pandoc,
                "-f",
                src_fmt,
                "-t",
                "djot",
                "--wrap=none",
                "--lua-filter",
                str(lua_filter),
            ]
            if src_fmt in ("docx", "odt"):
                cmd.extend(["--extract-media", str(media_stage)])
            cmd.append(str(source_path))

            djot = _run_cmd(cmd, cwd=tmp_dir)

            # Alle Bildverweise im erzeugten Djot auflösen und auf bilder/<sauberer_name> umschreiben
            resolved_cache: dict[str, str] = {}
            used_names: set[str] = set()

            def _resolve_imported_img(raw_target: str) -> Path | None:
                raw_clean = raw_target.strip().strip("<>")
                if not raw_clean or raw_clean.lower().startswith(("http://", "https://", "data:")):
                    return None
                candidates_raw = [raw_clean]
                unq = urllib.parse.unquote(raw_clean)
                if unq != raw_clean:
                    candidates_raw.append(unq)

                for cand_s in candidates_raw:
                    p = Path(cand_s)
                    if p.is_file():
                        return p
                    if (tmp_dir / cand_s).is_file():
                        return tmp_dir / cand_s
                    if (media_stage / cand_s).is_file():
                        return media_stage / cand_s
                    if (source_path.parent / cand_s).is_file():
                        return source_path.parent / cand_s
                    # Letzter Fallback: nach Dateinamen in media_stage suchen (z. B. Pictures/ oder media/)
                    if media_stage.exists():
                        for hit in media_stage.rglob(p.name):
                            if hit.is_file():
                                return hit
                return None

            def _rewrite_img(match: re.Match) -> str:
                prefix, raw_target, suffix = match.group(1), match.group(2), match.group(3)
                if raw_target in resolved_cache:
                    return f"{prefix}{resolved_cache[raw_target]}{suffix}"

                src_img = _resolve_imported_img(raw_target)
                if src_img is None:
                    return match.group(0)

                try:
                    data = src_img.read_bytes()
                except OSError:
                    return match.group(0)

                img_stem = _slugify_media_stem(src_img.stem)
                img_ext = src_img.suffix.lower() or ".png"
                base_name = f"{doc_slug}_{img_stem}" if not img_stem.startswith(doc_slug) else img_stem
                cand_name = f"{base_name}{img_ext}"
                idx = 1
                while cand_name in used_names:
                    cand_name = f"{base_name}_{idx}{img_ext}"
                    idx += 1
                used_names.add(cand_name)

                rel_key = f"bilder/{cand_name}"
                media_files[rel_key] = data
                resolved_cache[raw_target] = rel_key
                return f"{prefix}{rel_key}{suffix}"

            djot = _DJOT_IMG_LINK_RE.sub(_rewrite_img, djot)

        cleaned = re.sub(r"\n{3,}", "\n\n", djot).strip() + "\n"
        if self.plugin_manager is not None and hasattr(self.plugin_manager, "run_import_postprocessors"):
            cleaned = self.plugin_manager.run_import_postprocessors(cleaned, "import")
        return ImportMediaResult(djot_text=cleaned, media_files=media_files)

    def import_file_to_djot(self, source_path: Path, target_media_dir: Path | None = None) -> str:
        """Importiert .docx, .odt, .html oder .md über Pandoc sauber nach Djot (ohne Style-Ballast)."""
        res = self.import_file_with_media(source_path)
        djot = res.djot_text
        if target_media_dir is not None and res.media_files:
            djot, _cnt = save_imported_media(djot, res.media_files, target_media_dir)
        return djot

    def html_to_djot(self, html_snippet: str) -> str:
        """Wandelt HTML aus der Zwischenablage sauber in Djot um (entfernt CSS-, Div- & Span-Ballast)."""
        pandoc = self.pandoc_exe()
        with tempfile.TemporaryDirectory(prefix="schreibmaschine_paste_") as tmp_str:
            lua_filter = Path(tmp_str) / "clean_import.lua"
            lua_filter.write_text(_CLEAN_IMPORT_LUA, encoding="utf-8")
            djot = _run_cmd(
                [
                    pandoc,
                    "-f",
                    "html",
                    "-t",
                    "djot",
                    "--wrap=none",
                    "--lua-filter",
                    str(lua_filter),
                ],
                input_text=html_snippet,
            )
        cleaned = re.sub(r"\n{3,}", "\n\n", djot).strip()
        if self.plugin_manager is not None and hasattr(self.plugin_manager, "run_import_postprocessors"):
            cleaned = self.plugin_manager.run_import_postprocessors(cleaned, "paste")
        return cleaned
