from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QIcon, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Bilder & Bildlayouts",
    "version": "2.1",
    "category": "Quellen & Medien",
    "description": (
        "Einzelbilder, 2er–6er-Bildreihen & Bildraster (::: bildreihe mit Proportional-, "
        "Einpassen-, Kachel- und Klassik-Modus) sowie textumflossene Bilder (::: umfluss) "
        "mit Vorschau, automatischer Kopie in bilder/ und Schnellzugriff im Schreiben-Panel."
    ),
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp", ".tif", ".tiff"}
FILE_FILTER = "Bilder (*.png *.jpg *.jpeg *.webp *.gif *.svg *.bmp *.tif *.tiff);;Alle Dateien (*.*)"
SECTION_OBJ_NAME = "pluginBilderToolsSection"

ALIGN_OPTIONS: list[tuple[str, str]] = [
    ("Zentriert", ".zentriert"),
    ("Linksbündig", ".links"),
    ("Rechtsbündig", ".rechts"),
    ("Standard (ohne Klasse)", ""),
]

ROW_MODE_OPTIONS: list[tuple[str, str]] = [
    ("Proportional (gleiche Höhe)", "proportional"),
    ("Einpassen (gleiche Spalten)", "einpassen"),
    ("Zuschneiden (Kacheln)", "kacheln"),
    ("Feste Höhe (klassisch)", "klassisch"),
]

ROW_VALIGN_OPTIONS: list[tuple[str, str]] = [
    ("Unten bündig", "unten"),
    ("Vertikal mittig", "mitte"),
    ("Oben bündig", "oben"),
]

ROW_COLS_OPTIONS: list[tuple[str, str]] = [
    ("Alle in 1 Zeile", ""),
    ("2 Spalten", "2"),
    ("3 Spalten", "3"),
    ("4 Spalten", "4"),
]

_HTML_BILDLAYOUT_CSS = """
.bildreihe {
  display: flex;
  flex-wrap: wrap;
  gap: 0.9em;
  align-items: flex-start;
  justify-content: center;
  margin: 1em 0 0.4em 0;
}
.bildreihe > figure,
.bildreihe > p {
  flex: 1 1 0;
  min-width: 140px;
  margin: 0;
  text-align: center;
}
.bildreihe img {
  max-width: 100%;
  height: auto;
}
.bildreihe-align-unten {
  align-items: flex-end;
}
.bildreihe-align-mitte {
  align-items: center;
}
.bildreihe-align-oben {
  align-items: flex-start;
}
.bildreihe-kacheln img {
  width: 100%;
  height: 220px;
  object-fit: cover;
}
.bildreihe-cols-2,
.bildreihe-cols-3,
.bildreihe-cols-4 {
  display: grid;
  align-items: start;
}
.bildreihe-cols-2 { grid-template-columns: repeat(2, 1fr); }
.bildreihe-cols-3 { grid-template-columns: repeat(3, 1fr); }
.bildreihe-cols-4 { grid-template-columns: repeat(4, 1fr); }
.bildreihe-cols-2.bildreihe-align-unten,
.bildreihe-cols-3.bildreihe-align-unten,
.bildreihe-cols-4.bildreihe-align-unten { align-items: end; }
.bildreihe-cols-2.bildreihe-align-mitte,
.bildreihe-cols-3.bildreihe-align-mitte,
.bildreihe-cols-4.bildreihe-align-mitte { align-items: center; }
.umfluss-links::after,
.umfluss-rechts::after {
  content: "";
  display: table;
  clear: both;
}
.umfluss-links > figure:first-child,
.umfluss-links > p:first-child {
  float: left;
  margin: 0.2em 1.1em 0.6em 0;
  max-width: 45%;
}
.umfluss-rechts > figure:first-child,
.umfluss-rechts > p:first-child {
  float: right;
  margin: 0.2em 0 0.6em 1.1em;
  max-width: 45%;
}
.bild-quelle {
  font-size: 0.85em;
  font-style: normal;
  color: #555;
}
"""


# -----------------------------------------------------------------------------
# 1. Export-Preprocessor: ::: bildreihe & ::: umfluss (global für alle Vorlagen)
# -----------------------------------------------------------------------------
# Natives Djot ({...}\n::: bildreihe) UND fehlertoleranter Fallback (::: bildreihe {...})
_RE_BILDREIHE = re.compile(
    r"^(?:(\{[^\n}]*\})[ \t]*\r?\n)?:::[ \t]*bildreihe(?:[ \t]*(\{[^}]*\}))?[ \t]*\r?\n(.*?)\r?\n:::[ \t]*$",
    re.MULTILINE | re.DOTALL,
)

_RE_UMFLUSS = re.compile(
    r"^(?:(\{[^\n}]*\})[ \t]*\r?\n)?:::[ \t]*umfluss(?:[ \t]*(\{[^}]*\}))?[ \t]*\r?\n(.*?)\r?\n:::[ \t]*$",
    re.MULTILINE | re.DOTALL,
)

_RE_IMG_LINE = re.compile(r"^!\[(.*?)\]\(([^)]+)\)(?:\s*\{[^}]*\})?\s*$")

_RE_ATTR_TOKEN = re.compile(
    r'([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'|([^\s}]+))'
    r"|([#.][A-Za-z0-9_:-]+)"
)


def _unescape_djot_attr(val: str) -> str:
    return re.sub(r'\\(["\'\\])', r"\1", val)


def _parse_djot_attrs(attr_str: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Zerlegt einen Djot-Attributblock (ohne äußere `{}`) in `(id_und_klassen, key_values)`."""
    tokens: list[str] = []
    kv_list: list[tuple[str, str]] = []
    for m in _RE_ATTR_TOKEN.finditer(attr_str or ""):
        if m.group(5) is not None:
            tokens.append(m.group(5))
        else:
            key = m.group(1)
            raw_val = (
                _unescape_djot_attr(m.group(2))
                if m.group(2) is not None
                else (
                    _unescape_djot_attr(m.group(3))
                    if m.group(3) is not None
                    else (m.group(4) or "")
                )
            )
            kv_list.append((key, raw_val))
    return tokens, kv_list


def _parse_single_image(text: str) -> dict[str, Any] | None:
    """Parst eine einzelne Djot-Bildzeile `![Alt](pfad){...}` in strukturierte Felder.

    Unterstützt verschachtelte `[...]` im Alt-Text (z. B. `[@key]`), `<pfad mit leerzeichen>`,
    optionale vorangestellte `{...}`-Blockattribute sowie nachfolgende `{...}`-Inlineattribute.
    """
    s = (text or "").strip()
    if not s:
        return None

    pre_attr_str = ""
    if s.startswith("{"):
        nl_idx = s.find("\n")
        if nl_idx > 0:
            first_line = s[:nl_idx].strip()
            if first_line.endswith("}"):
                pre_attr_str = first_line[1:-1]
                s = s[nl_idx + 1 :].strip()

    if not s.startswith("!["):
        return None

    # 1. Alt-Text bis zum passenden ']' (mit verschachtelten [...] und Escapes)
    i = 2
    depth = 0
    n = len(s)
    alt_end = -1
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            if depth == 0:
                alt_end = i
                break
            depth -= 1
        i += 1
    if alt_end < 0 or alt_end + 1 >= n or s[alt_end + 1] != "(":
        return None

    alt_text = s[2:alt_end].strip()

    # 2. Bildpfad innerhalb von (...) — inkl. <...> oder geschachtelter Klammern
    j = alt_end + 2
    while j < n and s[j] in " \t":
        j += 1
    if j >= n:
        return None

    if s[j] == "<":
        j += 1
        path_start = j
        while j < n:
            if s[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if s[j] == ">":
                break
            j += 1
        if j >= n or s[j] != ">":
            return None
        raw_path = s[path_start:j].strip()
        j += 1
        while j < n and s[j] in " \t":
            j += 1
        if j >= n or s[j] != ")":
            return None
        path_end = j
    else:
        path_start = j
        p_depth = 0
        path_end = -1
        while j < n:
            ch = s[j]
            if ch == "\\" and j + 1 < n:
                j += 2
                continue
            if ch == "(":
                p_depth += 1
            elif ch == ")":
                if p_depth == 0:
                    path_end = j
                    break
                p_depth -= 1
            j += 1
        if path_end < 0:
            return None
        raw_path = s[path_start:path_end].strip()

    if not raw_path:
        return None

    # 3. Optionale Inline-Attribute {...} nach ')'
    rest = s[path_end + 1 :].strip()
    inline_attr_str = ""
    if rest:
        if not (rest.startswith("{") and rest.endswith("}")):
            return None
        # Sicherstellen, dass es ein einzelner sauber geschlossener Attributblock ist
        in_quote: str | None = None
        k = 1
        rlen = len(rest)
        while k < rlen:
            ch = rest[k]
            if ch == "\\" and in_quote and k + 1 < rlen:
                k += 2
                continue
            if in_quote:
                if ch == in_quote:
                    in_quote = None
            else:
                if ch in ('"', "'"):
                    in_quote = ch
                elif ch == "}":
                    if k != rlen - 1:
                        return None
                    break
            k += 1
        if in_quote is not None:
            return None
        inline_attr_str = rest[1:-1]

    combined_attrs = " ".join(p for p in (pre_attr_str, inline_attr_str) if p.strip())
    tokens, kv_list = _parse_djot_attrs(combined_attrs)

    align = ""
    frame = True
    extra_tokens: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in (".zentriert", ".center"):
            align = ".zentriert"
        elif low in (".links", ".left"):
            align = ".links"
        elif low in (".rechts", ".right"):
            align = ".rechts"
        elif low in (".ohne-rahmen", ".no-frame"):
            frame = False
        else:
            extra_tokens.append(tok)

    width = ""
    source = ""
    extra_kv: list[tuple[str, str]] = []
    for key, val in kv_list:
        klow = key.lower()
        if klow == "width":
            width = _normalize_dim_value(val)
        elif klow == "quelle":
            source = val.strip()
        elif klow == "rahmen":
            if val.strip().lower() == "false":
                frame = False
        else:
            extra_kv.append((key, val))

    return {
        "alt": alt_text,
        "path": raw_path,
        "align": align,
        "frame": frame,
        "width": width,
        "source": source,
        "extra_tokens": extra_tokens,
        "extra_kv": extra_kv,
    }


def _typst_str(val: str) -> str:
    """Escaped einen Python-String sicher für Typst-Anführungszeichen."""
    return (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\n")
        .strip()
    )


def _typst_markup(val: str) -> str:
    """Bereitet Text (inkl. '\\'-Zeilenumbrüchen) für Typst-Markup-Blöcke [...] vor."""
    txt = val.strip().replace("\r\n", "\n")
    if not txt:
        return ""
    parts = re.split(r"[ \t]*(?:\\+[ \t]*\n?|\n)[ \t]*", txt)
    cleaned = [p.strip() for p in parts if p.strip()]
    return " \\\n  ".join(cleaned)


def _is_typst_export(options: Any) -> bool:
    if options is None:
        return True
    fmt = str(getattr(options, "format_key", "") or "").lower()
    return fmt in ("", "pdf_book", "pdf_letter")


_RE_DJOT_BARE_SAFE = re.compile(r"^[A-Za-z0-9_:-]+$")
_RE_DIM_NORM = re.compile(r"^\s*(-?[0-9]+(?:[.,][0-9]+)?)\s*(%|cm|mm|pt|in|px|em|rem)?\s*$", re.IGNORECASE)


def _normalize_dim_value(val: str) -> str:
    """Normalisiert deutsche Dezimalkommas und Leerzeichen in Maßangaben (z. B. '5,5 cm' -> '5.5cm')."""
    s = val.strip()
    m = _RE_DIM_NORM.match(s)
    if not m:
        return s
    num = m.group(1).replace(",", ".")
    unit = (m.group(2) or "").lower()
    return f"{num}{unit}"


def _format_djot_attr(key: str, val: str) -> str:
    """Formatiert ein Djot-Attribut spezifikationskonform (quotiert bei '.', '%', Leerzeichen usw.)."""
    if _RE_DJOT_BARE_SAFE.match(val):
        return f"{key}={val}"
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'{key}="{escaped}"'


def _normalize_row_mode(raw: str) -> str:
    val = raw.strip().lower()
    if val == "proportional":
        return "proportional"
    if val in ("einpassen", "contain", "skalieren"):
        return "einpassen"
    if val in ("kacheln", "zuschneiden", "cover"):
        return "kacheln"
    return "klassisch"


def _normalize_row_valign(raw: str) -> str:
    val = raw.strip().lower()
    if val in ("oben", "top"):
        return "oben"
    if val in ("mitte", "center", "horizon"):
        return "mitte"
    return "unten"


def _parse_bildreihe(match: re.Match) -> dict[str, Any]:
    attrs_raw = " ".join(
        part.strip().strip("{}")
        for part in (match.group(1), match.group(2))
        if part
    )
    body = match.group(3)

    hoehe = "4.5cm"
    abstand = "3.5mm"
    buchstaben = "true"
    rahmen = "true"
    modus = "klassisch"
    ausrichtung = "unten"
    spalten: int | None = None

    m_h = re.search(r'hoehe\s*=\s*"?([0-9]+(?:[.,][0-9]+)?(?:cm|mm|pt))"?', attrs_raw, re.IGNORECASE)
    if m_h:
        hoehe = _normalize_dim_value(m_h.group(1))
    m_gap = re.search(r'abstand\s*=\s*"?([0-9]+(?:[.,][0-9]+)?(?:cm|mm|pt|em|%))"?', attrs_raw, re.IGNORECASE)
    if m_gap:
        abstand = _normalize_dim_value(m_gap.group(1))
    m_mode = re.search(r'modus\s*=\s*"?([A-Za-z_-]+)"?', attrs_raw, re.IGNORECASE)
    if m_mode:
        modus = _normalize_row_mode(m_mode.group(1))
    m_valign = re.search(r'ausrichtung\s*=\s*"?([A-Za-z_-]+)"?', attrs_raw, re.IGNORECASE)
    if m_valign:
        ausrichtung = _normalize_row_valign(m_valign.group(1))
    m_cols = re.search(r'spalten\s*=\s*"?(\d+)"?', attrs_raw, re.IGNORECASE)
    if m_cols:
        val_cols = int(m_cols.group(1))
        if val_cols >= 1:
            spalten = val_cols
    if re.search(r'buchstaben\s*=\s*"?false"?', attrs_raw, re.IGNORECASE):
        buchstaben = "false"
    if re.search(r'rahmen\s*=\s*"?false"?', attrs_raw, re.IGNORECASE) or re.search(
        r"\.(?:ohne-rahmen|no-frame)\b", attrs_raw, re.IGNORECASE
    ):
        rahmen = "false"

    images: list[tuple[str, str]] = []
    text_lines: list[str] = []
    quelle_lines: list[str] = []

    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parsed_img = _parse_single_image(line)
        if parsed_img is not None:
            images.append((parsed_img["path"], parsed_img["alt"]))
        elif re.match(r"^(Quellen?|Fotos?|Abbildungsnachweis)\s*:", line, re.IGNORECASE):
            quelle_lines.append(line)
        else:
            text_lines.append(line)

    return {
        "images": images,
        "text_lines": text_lines,
        "quelle_lines": quelle_lines,
        "hoehe": hoehe,
        "abstand": abstand,
        "buchstaben": buchstaben,
        "rahmen": rahmen,
        "modus": modus,
        "ausrichtung": ausrichtung,
        "spalten": spalten,
    }


def _convert_bildreihe_typst(match: re.Match) -> str:
    data = _parse_bildreihe(match)
    images = data["images"]
    if not images:
        return match.group(0)

    eintraege = "\n".join(
        f'    ("{_typst_str(p)}", "{_typst_str(s)}"),'
        for p, s in images
    )
    cap_txt = _typst_markup("\n".join(data["text_lines"]))
    quelle_txt = _typst_markup("\n".join(data["quelle_lines"]))

    extra_args: list[str] = []
    if quelle_txt:
        extra_args.append(f"  quelle: [{quelle_txt}],")
    extra_args.append(f"  hoehe: {data['hoehe']},")
    if data["abstand"] != "3.5mm":
        extra_args.append(f"  abstand: {data['abstand']},")
    extra_args.append(f"  buchstaben: {data['buchstaben']},")
    extra_args.append(f"  rahmen: {data['rahmen']},")
    if data["modus"] != "klassisch":
        extra_args.append(f'  modus: "{data["modus"]}",')
    if data["modus"] == "einpassen" and data["ausrichtung"] != "unten":
        valign_map = {"oben": "top", "mitte": "horizon", "unten": "bottom"}
        extra_args.append(f"  ausrichtung: {valign_map.get(data['ausrichtung'], 'bottom')},")
    if data["spalten"] is not None:
        extra_args.append(f"  spalten: {data['spalten']},")

    args_block = "\n".join(extra_args)
    return (
        "```=typst\n"
        "#bildreihe(\n"
        "  (\n"
        f"{eintraege}\n"
        "  ),\n"
        f"  [{cap_txt}],\n"
        f"{args_block}\n"
        ")\n"
        "```"
    )


def _convert_bildreihe_fallback(match: re.Match) -> str:
    data = _parse_bildreihe(match)
    images = data["images"]
    if not images:
        return match.group(0)

    classes = [".bildreihe"]
    if data["modus"] == "kacheln":
        classes.append(".bildreihe-kacheln")
    elif data["modus"] == "einpassen":
        classes.append(f".bildreihe-align-{data['ausrichtung']}")
    if data["spalten"] in (2, 3, 4):
        classes.append(f".bildreihe-cols-{data['spalten']}")

    opener = "::: bildreihe" if len(classes) == 1 else f"::: {{{' '.join(classes)}}}"
    img_blocks = "\n\n".join(f"![{sub}]({path})" for path, sub in images)
    out = [f"{opener}\n{img_blocks}\n:::"]
    if data["text_lines"]:
        out.append("_" + " ".join(data["text_lines"]) + "_")
    if data["quelle_lines"]:
        out.append(" ".join(data["quelle_lines"]))
    return "\n\n".join(out)


def _parse_umfluss(match: re.Match):
    attrs_raw = " ".join(
        part.strip().strip("{}")
        for part in (match.group(1), match.group(2))
        if part
    )
    body = match.group(3)

    breite = "3.8cm"
    seite = "left"
    rahmen = "true"
    versatz = "0.22em"

    m_v = re.search(r'versatz\s*=\s*"?(-?[0-9]+(?:[.,][0-9]+)?(?:em|pt|mm|cm))"?', attrs_raw, re.IGNORECASE)
    if m_v:
        versatz = _normalize_dim_value(m_v.group(1))
    m_b = re.search(r'breite\s*=\s*"?([0-9]+(?:[.,][0-9]+)?(?:cm|mm|pt|%))"?', attrs_raw, re.IGNORECASE)
    if m_b:
        breite = _normalize_dim_value(m_b.group(1))
    if re.search(r'seite\s*=\s*"?(?:rechts|right)"?', attrs_raw, re.IGNORECASE):
        seite = "right"
    if re.search(r'rahmen\s*=\s*"?false"?', attrs_raw, re.IGNORECASE):
        rahmen = "false"

    img_path = ""
    img_alt = ""
    rest_lines: list[str] = []
    for line in body.splitlines():
        if not img_path:
            parsed_img = _parse_single_image(line.strip())
            if parsed_img is not None:
                img_alt = parsed_img["alt"]
                img_path = parsed_img["path"]
                continue
        rest_lines.append(line)

    text_body = "\n".join(rest_lines).strip()
    return img_path, img_alt, text_body, breite, seite, rahmen, versatz


def _convert_umfluss_typst(match: re.Match) -> str:
    img_path, _alt, text_body, breite, seite, rahmen, versatz = _parse_umfluss(match)
    if not img_path:
        return match.group(0)
    return (
        "\n\n```=typst\n"
        f'#umfluss("{_typst_str(img_path)}", breite: {breite}, seite: {seite}, rahmen: {rahmen}, versatz: {versatz})[\n'
        "```\n\n"
        f"{text_body}\n\n"
        "```=typst\n"
        "]\n"
        "```\n\n"
    )


def _convert_umfluss_fallback(match: re.Match) -> str:
    img_path, img_alt, text_body, breite, seite, _rahmen, _versatz = _parse_umfluss(match)
    if not img_path:
        return match.group(0)
    div_cls = "umfluss-rechts" if seite == "right" else "umfluss-links"
    img_cls = ".rechts" if seite == "right" else ".links"
    w_attr = _format_djot_attr("width", _normalize_dim_value(breite))
    return f"::: {div_cls}\n![{img_alt}]({img_path}){{{img_cls} {w_attr}}}\n\n{text_body}\n:::"


def preprocess_bilder_djot(djot_text: str, options: Any = None) -> str:
    """Wandelt ::: bildreihe und ::: umfluss vor Pandoc in Typst (PDF) oder HTML/ePub-Djot um."""
    if _is_typst_export(options):
        text = _RE_BILDREIHE.sub(_convert_bildreihe_typst, djot_text)
        text = _RE_UMFLUSS.sub(_convert_umfluss_typst, text)
        return text
    text = _RE_BILDREIHE.sub(_convert_bildreihe_fallback, djot_text)
    text = _RE_UMFLUSS.sub(_convert_umfluss_fallback, text)
    return text


# -----------------------------------------------------------------------------
# 2. Datei- & Pfad-Helfer
# -----------------------------------------------------------------------------
def _slugify_filename(name: str) -> str:
    """Bereinigt Dateinamen für problemlose Djot-/Pandoc-/Typst-Pfade."""
    stem = Path(name).stem
    suffix = Path(name).suffix.lower()
    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
        "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
    }
    for src, dst in replacements.items():
        stem = stem.replace(src, dst)
    normalized = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", normalized).strip("_").lower()
    return f"{cleaned or 'bild'}{suffix}"


def _format_file_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _resolve_base_dir(ctx) -> tuple[Path | None, str]:
    """Ermittelt das Projektverzeichnis (oder den Ordner der aktuellen Datei)."""
    proj = ctx.project
    if proj is not None:
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        if root is not None:
            return Path(root), "Projektordner"

    doc = ctx.current_doc
    if doc is not None and getattr(doc, "path", None):
        doc_dir = Path(doc.path).parent
        if not (doc_dir / "bilder").is_dir() and (doc_dir.parent / "bilder").is_dir():
            return doc_dir.parent, "Projektordner"
        return doc_dir, "Dokumentordner"

    return None, ""


def _resolve_search_dirs(ctx) -> list[Path]:
    """Liefert alle relevanten Basisverzeichnisse zur Auflösung lokaler Bildpfade."""
    candidates: list[Path] = []
    proj = ctx.project
    if proj is not None:
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        if root is not None:
            candidates.append(Path(root))

    doc = ctx.current_doc
    if doc is not None and getattr(doc, "path", None):
        doc_dir = Path(doc.path).parent
        candidates.append(doc_dir)
        if doc_dir.parent != doc_dir:
            candidates.append(doc_dir.parent)

    out: list[Path] = []
    seen: set[str] = set()
    for d in candidates:
        try:
            key = str(d.resolve()).lower()
        except OSError:
            key = str(d).lower()
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def _resolve_image_path(raw_path: str, search_dirs: list[Path]) -> Path | None:
    """Löst einen relativen, URL-kodierten oder absoluten Bildpfad sicher lokal auf."""
    cleaned = (raw_path or "").strip().strip("<>").strip()
    if not cleaned or cleaned.lower().startswith(("http://", "https://", "data:")):
        return None

    variants = [cleaned]
    if "%" in cleaned:
        decoded = unquote(cleaned)
        if decoded and decoded not in variants:
            variants.append(decoded)

    for cand_str in variants:
        p = Path(cand_str)
        if p.is_absolute() and p.is_file():
            return p
        for base in search_dirs:
            if not base:
                continue
            try:
                cand = (base / p).resolve()
                if cand.is_file():
                    return cand
                cand2 = (base / "bilder" / p.name).resolve()
                if cand2.is_file():
                    return cand2
            except OSError:
                continue
    return None


def _list_project_images(images_dir: Path | None) -> list[tuple[str, Path]]:
    """Listet alle Bilder in bilder/ inkl. Unterordnern als (Anzeigepfad, Path)."""
    if not images_dir or not images_dir.exists():
        return []
    found: list[tuple[str, Path]] = []
    for p in sorted(images_dir.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
            try:
                rel = p.relative_to(images_dir).as_posix()
            except ValueError:
                rel = p.name
            found.append((rel, p))
    return found


# -----------------------------------------------------------------------------
# 3. Erweiterter 3-Reiter-Dialog: Einzelbild | Bildreihe | Textumfluss
# -----------------------------------------------------------------------------
class ImageInsertDialog(QDialog):
    """Komfortabler Dialog für Einzelbilder, Bildreihen (::: bildreihe) und Textumfluss (::: umfluss)."""

    def __init__(self, ctx, initial_text: str = "", initial_tab: int = 0, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.config = ctx.load_config(
            {
                "default_width": "80%",
                "default_align": ".zentriert",
                "single_frame": True,
                "copy_to_project": True,
                "last_dir": "",
                "row_height": "4.5cm",
                "row_mode": "proportional",
                "row_valign": "unten",
                "row_gap": "3.5mm",
                "row_cols": "",
                "row_letters": True,
                "row_frame": True,
                "wrap_width": "3.8cm",
                "wrap_side": "links",
                "wrap_frame": True,
                "wrap_offset": "0.22em",
            }
        )
        self._loading: bool = False
        self._single_extra_kv: list[tuple[str, str]] = []
        self.base_dir, self.base_label = _resolve_base_dir(ctx)
        self.search_dirs: list[Path] = _resolve_search_dirs(ctx)
        self.images_dir: Path | None = (self.base_dir / "bilder") if self.base_dir else None
        self.project_images: list[tuple[str, Path]] = _list_project_images(self.images_dir)
        self.result_djot: str = ""
        self.used_tab: int = initial_tab

        stripped_initial = initial_text.strip() if initial_text else ""
        row_match = _RE_BILDREIHE.match(stripped_initial) if stripped_initial else None
        wrap_match = _RE_UMFLUSS.match(stripped_initial) if (stripped_initial and row_match is None) else None
        single_data = (
            _parse_single_image(stripped_initial)
            if (stripped_initial and row_match is None and wrap_match is None)
            else None
        )
        is_editing = bool(row_match or wrap_match or single_data)
        self._is_editing = is_editing

        if is_editing:
            edit_titles = ("Bild bearbeiten", "Bildreihe bearbeiten", "Textumfluss bearbeiten")
            auto_tab = 1 if row_match is not None else (2 if wrap_match is not None else 0)
            self.setWindowTitle(edit_titles[auto_tab])
        else:
            self.setWindowTitle("Bilder & Bildlayouts einfügen")
        self.resize(720, 690)

        plain_initial = "" if is_editing else initial_text

        self._build_ui(plain_initial)
        if single_data is not None:
            self._prefill_from_single_image(single_data)
        elif row_match is not None:
            self._prefill_from_row_match(row_match)
        elif wrap_match is not None:
            self._prefill_from_wrap_match(wrap_match)

        target_tab = (
            1 if row_match is not None
            else (2 if wrap_match is not None else (0 if single_data is not None else initial_tab))
        )
        self.tabs.setCurrentIndex(max(0, min(2, target_tab)))
        self._update_preview_djot()

    def _build_ui(self, initial_text: str) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setSpacing(9)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_single_tab(initial_text), "Einzelbild")
        self.tabs.addTab(self._build_row_tab(initial_text), "Bildreihe (2–6)")
        self.tabs.addTab(self._build_wrap_tab(initial_text), "Textumfluss")
        self.tabs.currentChanged.connect(self._update_preview_djot)
        root_layout.addWidget(self.tabs, stretch=1)

        # Gemeinsame Kopier-Option
        self.copy_check = QCheckBox(
            f"Neue Bilder automatisch in {self.base_label}/bilder/ kopieren"
            if self.base_dir
            else "Bilder in bilder/ kopieren (erst nach Speichern/Projektöffnen verfügbar)"
        )
        self.copy_check.setChecked(bool(self.config.get("copy_to_project", True)) and self.base_dir is not None)
        self.copy_check.setEnabled(self.base_dir is not None)
        self.copy_check.toggled.connect(self._update_preview_djot)
        root_layout.addWidget(self.copy_check)

        # Gemeinsame Djot-Vorschau
        root_layout.addWidget(QLabel("Djot-Vorschau:"))
        self.djot_preview = QTextEdit()
        self.djot_preview.setReadOnly(True)
        self.djot_preview.setFixedHeight(92)
        self.djot_preview.setStyleSheet("font-family: 'Consolas', 'Courier New', monospace; font-size: 11.5px;")
        root_layout.addWidget(self.djot_preview)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            "Übernehmen" if self._is_editing else "Einfügen"
        )
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root_layout.addWidget(buttons)

    # --- Reiter 1: Einzelbild ---
    def _build_single_tab(self, initial_text: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        src_row = QHBoxLayout()
        self.single_path_edit = QLineEdit()
        self.single_path_edit.setPlaceholderText("Bilddatei auswählen oder Pfad eingeben…")
        self.single_path_edit.textChanged.connect(self._on_single_path_changed)
        btn_browse = QPushButton("Durchsuchen…")
        btn_browse.clicked.connect(self._browse_single_file)
        src_row.addWidget(self.single_path_edit, 1)
        src_row.addWidget(btn_browse)
        layout.addLayout(src_row)

        existing_row = QHBoxLayout()
        existing_row.addWidget(QLabel("Vorhandene Bilder (bilder/):"))
        self.single_existing_combo = QComboBox()
        self._fill_existing_combo(self.single_existing_combo, "— neues Bild von Festplatte wählen —")
        self.single_existing_combo.currentIndexChanged.connect(self._on_single_existing_selected)
        existing_row.addWidget(self.single_existing_combo, 1)
        layout.addLayout(existing_row)

        self.single_preview_label = QLabel("Noch kein Bild ausgewählt")
        self.single_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.single_preview_label.setMinimumHeight(145)
        self.single_preview_label.setMaximumHeight(200)
        self.single_preview_label.setStyleSheet(
            "QLabel { background: #ECE8DE; border: 1px solid #C8C1B4; border-radius: 4px; color: #6E6A62; }"
        )
        layout.addWidget(self.single_preview_label)

        self.single_info_label = QLabel("")
        self.single_info_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self.single_info_label)

        form = QFormLayout()
        form.setSpacing(7)

        self.single_alt_edit = QLineEdit(initial_text.strip() if "\n" not in initial_text else "")
        self.single_alt_edit.setPlaceholderText(r"z. B. Historische Karte (1878)\Quelle: Archiv [@key]")
        self.single_alt_edit.setToolTip(r"Tipp: \ erzeugt einen manuellen Zeilenumbruch in der Bildunterschrift")
        self.single_alt_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("Bildunterschrift / Alt-Text:", self.single_alt_edit)
        
        self.single_source_edit = QLineEdit()
        self.single_source_edit.setPlaceholderText("Optional, z. B. Quelle: Meyers Reiseführer Harz, 1903")
        self.single_source_edit.setToolTip(
            "Wird kleiner und aufrecht in einer eigenen Zeile unter der Bildunterschrift gesetzt"
        )
        self.single_source_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("Quellenzeile:", self.single_source_edit)

        size_align_row = QHBoxLayout()
        self.single_width_combo = QComboBox()
        self.single_width_combo.setEditable(True)
        self.single_width_combo.addItems(
            ["Originalgröße", "100%", "80%", "70%", "60%", "50%", "40%", "6cm", "8cm", "10cm", "12cm"]
        )
        saved_width = str(self.config.get("default_width", "80%"))
        idx = self.single_width_combo.findText(saved_width)
        if idx >= 0:
            self.single_width_combo.setCurrentIndex(idx)
        else:
            self.single_width_combo.setCurrentText(saved_width)
        self.single_width_combo.currentTextChanged.connect(self._update_preview_djot)

        self.single_align_combo = QComboBox()
        for label, cls_name in ALIGN_OPTIONS:
            self.single_align_combo.addItem(label, userData=cls_name)
        saved_align = str(self.config.get("default_align", ".zentriert"))
        a_idx = self.single_align_combo.findData(saved_align)
        self.single_align_combo.setCurrentIndex(a_idx if a_idx >= 0 else 0)
        self.single_align_combo.currentIndexChanged.connect(self._update_preview_djot)

        size_align_row.addWidget(self.single_width_combo, 1)
        size_align_row.addWidget(QLabel("  Ausrichtung:"))
        size_align_row.addWidget(self.single_align_combo, 1)
        form.addRow("Breite:", size_align_row)

        self.single_id_edit = QLineEdit()
        self.single_id_edit.setPlaceholderText("optional, z. B. fig-karte oder .ohne-rahmen")
        self.single_id_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("ID / Zusatzklasse:", self.single_id_edit)

        self.single_frame_check = QCheckBox("Feiner Rahmen (0,4 pt)")
        self.single_frame_check.setChecked(bool(self.config.get("single_frame", True)))
        self.single_frame_check.setToolTip("Deaktivieren setzt .ohne-rahmen für dieses Einzelbild")
        self.single_frame_check.toggled.connect(self._update_preview_djot)
        form.addRow("", self.single_frame_check)

        layout.addLayout(form)
        layout.addStretch()
        return page

    # --- Reiter 2: Bildreihe (::: bildreihe) ---
    def _build_row_tab(self, initial_text: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        ctrl_row = QHBoxLayout()
        btn_add_files = QPushButton("+ Bild(er) wählen…")
        btn_add_files.setToolTip("Ein oder mehrere Bilder von der Festplatte zur Bildreihe hinzufügen")
        btn_add_files.clicked.connect(self._add_row_files)
        ctrl_row.addWidget(btn_add_files)

        self.row_existing_combo = QComboBox()
        self._fill_existing_combo(self.row_existing_combo, "+ aus bilder/ hinzufügen…")
        self.row_existing_combo.currentIndexChanged.connect(self._on_row_existing_selected)
        ctrl_row.addWidget(self.row_existing_combo, 1)

        btn_up = QPushButton("▲")
        btn_up.setMaximumWidth(32)
        btn_up.setToolTip("Bild nach oben (weiter links)")
        btn_up.clicked.connect(lambda: self._move_row_image(-1))
        btn_down = QPushButton("▼")
        btn_down.setMaximumWidth(32)
        btn_down.setToolTip("Bild nach unten (weiter rechts)")
        btn_down.clicked.connect(lambda: self._move_row_image(1))
        btn_del = QPushButton("Entfernen")
        btn_del.clicked.connect(self._remove_row_image)

        ctrl_row.addWidget(btn_up)
        ctrl_row.addWidget(btn_down)
        ctrl_row.addWidget(btn_del)
        layout.addLayout(ctrl_row)

        self.row_table = QTableWidget(0, 2)
        self.row_table.setHorizontalHeaderLabels(["Bild", r"Teil-Untertitel (a)/(b)… (\ = Umbruch)"])
        self.row_table.setIconSize(QSize(56, 42))
        self.row_table.verticalHeader().setDefaultSectionSize(48)
        self.row_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.row_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.row_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.row_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.row_table.itemChanged.connect(self._update_preview_djot)
        layout.addWidget(self.row_table, stretch=1)

        form = QFormLayout()
        form.setSpacing(7)

        mode_row = QHBoxLayout()
        self.row_mode_combo = QComboBox()
        for label, mode_key in ROW_MODE_OPTIONS:
            self.row_mode_combo.addItem(label, userData=mode_key)
        saved_mode = _normalize_row_mode(str(self.config.get("row_mode", "proportional")))
        m_idx = self.row_mode_combo.findData(saved_mode)
        self.row_mode_combo.setCurrentIndex(m_idx if m_idx >= 0 else 0)
        self.row_mode_combo.setToolTip(
            "Proportional: gleiche Bildhöhe, Spaltenbreite nach Seitenverhältnis (kein Abschneiden)\n"
            "Einpassen: gleiche Spaltenbreite, Querformate werden ohne Beschnitt skaliert\n"
            "Zuschneiden (Kacheln): gleiche Breite & Höhe, zentriert beschnitten\n"
            "Feste Höhe (klassisch): bisheriges Standardverhalten (1fr + feste Höhe)"
        )
        self.row_mode_combo.currentIndexChanged.connect(self._on_row_mode_changed)

        self.row_valign_label = QLabel("  Ausrichtung:")
        self.row_valign_combo = QComboBox()
        for label, valign_key in ROW_VALIGN_OPTIONS:
            self.row_valign_combo.addItem(label, userData=valign_key)
        saved_valign = _normalize_row_valign(str(self.config.get("row_valign", "unten")))
        v_idx = self.row_valign_combo.findData(saved_valign)
        self.row_valign_combo.setCurrentIndex(v_idx if v_idx >= 0 else 0)
        self.row_valign_combo.setToolTip(
            "Vertikale Ausrichtung kleinerer Querformate innerhalb der Zeile (aktiv bei 'Einpassen')"
        )
        self.row_valign_combo.currentIndexChanged.connect(self._update_preview_djot)

        mode_row.addWidget(self.row_mode_combo, 1)
        mode_row.addWidget(self.row_valign_label)
        mode_row.addWidget(self.row_valign_combo)
        form.addRow("Anpassung:", mode_row)

        geom_row = QHBoxLayout()
        self.row_height_combo = QComboBox()
        self.row_height_combo.setEditable(True)
        self.row_height_combo.addItems(["3.5cm", "4.0cm", "4.5cm", "5.0cm", "5.5cm", "6.0cm"])
        self.row_height_combo.setCurrentText(str(self.config.get("row_height", "4.5cm")))
        self.row_height_combo.setToolTip("Ziel- bzw. Maximalhöhe der Bildreihe")
        self.row_height_combo.currentTextChanged.connect(self._update_preview_djot)

        self.row_gap_combo = QComboBox()
        self.row_gap_combo.setEditable(True)
        self.row_gap_combo.addItems(["2mm", "3.5mm", "5mm", "6mm", "8mm"])
        self.row_gap_combo.setCurrentText(str(self.config.get("row_gap", "3.5mm")))
        self.row_gap_combo.setToolTip("Horizontaler Spaltenabstand zwischen den Bildern (Standard: 3.5mm)")
        self.row_gap_combo.currentTextChanged.connect(self._update_preview_djot)

        self.row_cols_combo = QComboBox()
        for label, cols_val in ROW_COLS_OPTIONS:
            self.row_cols_combo.addItem(label, userData=cols_val)
        saved_cols = str(self.config.get("row_cols", ""))
        c_idx = self.row_cols_combo.findData(saved_cols)
        self.row_cols_combo.setCurrentIndex(c_idx if c_idx >= 0 else 0)
        self.row_cols_combo.setToolTip("Optionaler Umbruch in ein Raster (z. B. 2 Spalten für 2×2 bei 4 Bildern)")
        self.row_cols_combo.currentIndexChanged.connect(self._update_preview_djot)

        geom_row.addWidget(self.row_height_combo)
        geom_row.addWidget(QLabel("  Abstand:"))
        geom_row.addWidget(self.row_gap_combo)
        geom_row.addWidget(QLabel("  Spalten:"))
        geom_row.addWidget(self.row_cols_combo)
        geom_row.addStretch()
        form.addRow("Höhe & Raster:", geom_row)

        opt_row = QHBoxLayout()
        self.row_letters_check = QCheckBox("Teilbuchstaben (a), (b), (c)…")
        self.row_letters_check.setChecked(bool(self.config.get("row_letters", True)))
        self.row_letters_check.toggled.connect(self._update_preview_djot)

        self.row_frame_check = QCheckBox("Feiner Rahmen (0,4 pt)")
        self.row_frame_check.setChecked(bool(self.config.get("row_frame", True)))
        self.row_frame_check.setToolTip("Deaktivieren setzt rahmen=false für diese Bildreihe")
        self.row_frame_check.toggled.connect(self._update_preview_djot)

        opt_row.addWidget(self.row_letters_check)
        opt_row.addSpacing(12)
        opt_row.addWidget(self.row_frame_check)
        opt_row.addStretch()
        form.addRow("Optionen:", opt_row)

        self._sync_row_valign_enabled()

        self.row_caption_edit = QLineEdit(initial_text.strip() if "\n" not in initial_text else "")
        self.row_caption_edit.setPlaceholderText("Gemeinsame Abbildungsunterschrift über die volle Breite")
        self.row_caption_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("Gesamtunterschrift:", self.row_caption_edit)

        self.row_source_edit = QLineEdit()
        self.row_source_edit.setPlaceholderText("Optional, z. B. Quelle: Stadtarchiv Dessau")
        self.row_source_edit.textChanged.connect(self._update_preview_djot)
        form.addRow("Quellenzeile:", self.row_source_edit)

        layout.addLayout(form)
        return page

    def _sync_row_valign_enabled(self) -> None:
        is_fit = str(self.row_mode_combo.currentData() or "") == "einpassen"
        self.row_valign_label.setEnabled(is_fit)
        self.row_valign_combo.setEnabled(is_fit)

    def _on_row_mode_changed(self, _index: int = 0) -> None:
        self._sync_row_valign_enabled()
        self._update_preview_djot()

    def _select_existing_combo_for_path(self, combo: QComboBox, resolved: Path | None) -> None:
        combo.blockSignals(True)
        try:
            matched_idx = 0
            if resolved is not None:
                try:
                    target_key = str(resolved.resolve()).lower()
                except OSError:
                    target_key = str(resolved).lower()
                for i in range(1, combo.count()):
                    data = combo.itemData(i)
                    if not data:
                        continue
                    try:
                        cand_key = str(Path(str(data)).resolve()).lower()
                    except OSError:
                        cand_key = str(data).lower()
                    if cand_key == target_key:
                        matched_idx = i
                        break
            combo.setCurrentIndex(matched_idx)
        finally:
            combo.blockSignals(False)

    def _prefill_from_single_image(self, data: dict[str, Any]) -> None:
        """Lädt ein bestehendes Einzelbild `![Alt](pfad){...}` vollständig in den Dialog."""
        self._loading = True
        try:
            raw_path = str(data.get("path", "")).strip()
            resolved = _resolve_image_path(raw_path, self.search_dirs)
            self._single_extra_kv = list(data.get("extra_kv") or [])

            self.single_alt_edit.setText(str(data.get("alt", "")))
            self.single_source_edit.setText(str(data.get("source", "")))

            width = str(data.get("width", "")).strip()
            if width:
                w_idx = self.single_width_combo.findText(width)
                if w_idx >= 0:
                    self.single_width_combo.setCurrentIndex(w_idx)
                else:
                    self.single_width_combo.setCurrentText(width)
            else:
                orig_idx = self.single_width_combo.findText("Originalgröße")
                self.single_width_combo.setCurrentIndex(orig_idx if orig_idx >= 0 else 0)

            align = str(data.get("align", "")).strip()
            a_idx = self.single_align_combo.findData(align)
            if a_idx >= 0:
                self.single_align_combo.setCurrentIndex(a_idx)

            extra_tokens = list(data.get("extra_tokens") or [])
            self.single_id_edit.setText(" ".join(extra_tokens))
            self.single_frame_check.setChecked(bool(data.get("frame", True)))

            self._select_existing_combo_for_path(self.single_existing_combo, resolved)
            display_path = str(resolved) if resolved is not None else raw_path
            self.single_path_edit.setText(display_path)
            if resolved is not None:
                self._set_preview_pixmap(self.single_preview_label, resolved, 560, 185, self.single_info_label)
            else:
                self.single_preview_label.setPixmap(QPixmap())
                self.single_preview_label.setText(
                    f"Bilddatei nicht gefunden:\n{raw_path}" if raw_path else "Noch kein Bild ausgewählt"
                )
                self.single_info_label.setText("")
        finally:
            self._loading = False

    def _prefill_from_row_match(self, match: re.Match) -> None:
        """Lädt eine bestehende ::: bildreihe vollständig zum Bearbeiten in den Dialog."""
        data = _parse_bildreihe(match)
        self._loading = True
        try:
            self.row_table.setRowCount(0)
            for raw_path, sub in data["images"]:
                resolved = _resolve_image_path(raw_path, self.search_dirs)
                self._append_row_image(resolved if resolved is not None else Path(raw_path), sub)

            self.row_height_combo.setCurrentText(data["hoehe"])
            self.row_gap_combo.setCurrentText(data["abstand"])

            m_idx = self.row_mode_combo.findData(data["modus"])
            self.row_mode_combo.setCurrentIndex(m_idx if m_idx >= 0 else 0)

            v_idx = self.row_valign_combo.findData(data["ausrichtung"])
            self.row_valign_combo.setCurrentIndex(v_idx if v_idx >= 0 else 0)

            cols_key = str(data["spalten"]) if data["spalten"] is not None else ""
            c_idx = self.row_cols_combo.findData(cols_key)
            if c_idx >= 0:
                self.row_cols_combo.setCurrentIndex(c_idx)
            elif cols_key:
                self.row_cols_combo.addItem(f"{cols_key} Spalten", userData=cols_key)
                self.row_cols_combo.setCurrentIndex(self.row_cols_combo.count() - 1)

            self.row_letters_check.setChecked(data["buchstaben"] != "false")
            self.row_frame_check.setChecked(data["rahmen"] != "false")
            self.row_caption_edit.setText(" ".join(data["text_lines"]))
            self.row_source_edit.setText(" ".join(data["quelle_lines"]))
            self._sync_row_valign_enabled()
        finally:
            self._loading = False

    def _prefill_from_wrap_match(self, match: re.Match) -> None:
        """Lädt einen bestehenden ::: umfluss-Block vollständig zum Bearbeiten in den Dialog."""
        img_path, _img_alt, text_body, breite, seite, rahmen, versatz = _parse_umfluss(match)
        self._loading = True
        try:
            resolved = _resolve_image_path(img_path, self.search_dirs)
            self._select_existing_combo_for_path(self.wrap_existing_combo, resolved)
            self.wrap_path_edit.setText(str(resolved) if resolved is not None else img_path)
            if resolved is not None:
                self._set_preview_pixmap(self.wrap_preview_label, resolved, 136, 136)
            else:
                self.wrap_preview_label.setPixmap(QPixmap())
                self.wrap_preview_label.setText("Bild nicht gefunden" if img_path else "Vorschau")

            self.wrap_width_combo.setCurrentText(breite)
            side_key = "rechts" if seite == "right" else "links"
            s_idx = self.wrap_side_combo.findData(side_key)
            if s_idx >= 0:
                self.wrap_side_combo.setCurrentIndex(s_idx)
            self.wrap_offset_combo.setCurrentText(versatz)
            self.wrap_frame_check.setChecked(rahmen != "false")
            self.wrap_body_edit.setPlainText(text_body)
        finally:
            self._loading = False

    # --- Reiter 3: Textumfluss (::: umfluss) ---
    def _build_wrap_tab(self, initial_text: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        src_row = QHBoxLayout()
        self.wrap_path_edit = QLineEdit()
        self.wrap_path_edit.setPlaceholderText("Bilddatei für den Textumfluss wählen…")
        self.wrap_path_edit.textChanged.connect(self._on_wrap_path_changed)
        btn_browse = QPushButton("Durchsuchen…")
        btn_browse.clicked.connect(self._browse_wrap_file)
        src_row.addWidget(self.wrap_path_edit, 1)
        src_row.addWidget(btn_browse)
        layout.addLayout(src_row)

        existing_row = QHBoxLayout()
        existing_row.addWidget(QLabel("Vorhandene Bilder (bilder/):"))
        self.wrap_existing_combo = QComboBox()
        self._fill_existing_combo(self.wrap_existing_combo, "— neues Bild von Festplatte wählen —")
        self.wrap_existing_combo.currentIndexChanged.connect(self._on_wrap_existing_selected)
        existing_row.addWidget(self.wrap_existing_combo, 1)
        layout.addLayout(existing_row)

        mid_row = QHBoxLayout()
        self.wrap_preview_label = QLabel("Vorschau")
        self.wrap_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wrap_preview_label.setFixedSize(145, 145)
        self.wrap_preview_label.setStyleSheet(
            "QLabel { background: #ECE8DE; border: 1px solid #C8C1B4; border-radius: 4px; color: #6E6A62; }"
        )
        mid_row.addWidget(self.wrap_preview_label)

        form = QFormLayout()
        form.setSpacing(7)

        self.wrap_width_combo = QComboBox()
        self.wrap_width_combo.setEditable(True)
        self.wrap_width_combo.addItems(["3.0cm", "3.5cm", "3.8cm", "4.5cm", "5.0cm", "6.0cm", "30%", "35%", "40%"])
        self.wrap_width_combo.setCurrentText(str(self.config.get("wrap_width", "3.8cm")))
        self.wrap_width_combo.currentTextChanged.connect(self._update_preview_djot)
        form.addRow("Bildbreite:", self.wrap_width_combo)

        self.wrap_side_combo = QComboBox()
        self.wrap_side_combo.addItem("Links (Text fließt rechts)", userData="links")
        self.wrap_side_combo.addItem("Rechts (Text fließt links)", userData="rechts")
        s_idx = self.wrap_side_combo.findData(str(self.config.get("wrap_side", "links")))
        self.wrap_side_combo.setCurrentIndex(s_idx if s_idx >= 0 else 0)
        self.wrap_side_combo.currentIndexChanged.connect(self._update_preview_djot)
        form.addRow("Bild-Position:", self.wrap_side_combo)

        self.wrap_offset_combo = QComboBox()
        self.wrap_offset_combo.setEditable(True)
        self.wrap_offset_combo.addItems(["0.22em", "0em", "0.15em", "0.3em"])
        self.wrap_offset_combo.setCurrentText(str(self.config.get("wrap_offset", "0.22em")))
        self.wrap_offset_combo.setToolTip("Feinjustierung zur oberen Textkante (Standard: 0.22em)")
        self.wrap_offset_combo.currentTextChanged.connect(self._update_preview_djot)
        form.addRow("Oberkanten-Versatz:", self.wrap_offset_combo)

        self.wrap_frame_check = QCheckBox("Feiner Rahmen (0,4 pt)")
        self.wrap_frame_check.setChecked(bool(self.config.get("wrap_frame", True)))
        self.wrap_frame_check.toggled.connect(self._update_preview_djot)
        form.addRow("", self.wrap_frame_check)

        mid_row.addLayout(form, 1)
        layout.addLayout(mid_row)

        layout.addWidget(QLabel("Umfließender Text (optional direkt aus Markierung übernommen):"))
        self.wrap_body_edit = QPlainTextEdit(initial_text.strip())
        self.wrap_body_edit.setPlaceholderText("Hier den Text eingeben, der das Bild umfließen soll…")
        self.wrap_body_edit.textChanged.connect(self._update_preview_djot)
        layout.addWidget(self.wrap_body_edit, stretch=1)
        return page

    # ------------------------------------------------------------------
    # Hilfsmethoden für Dateiauswahl, Vorschau & Kopieren
    # ------------------------------------------------------------------
    def _fill_existing_combo(self, combo: QComboBox, placeholder: str) -> None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(placeholder, None)
        for rel_label, path in self.project_images:
            combo.addItem(rel_label, str(path))
        combo.blockSignals(False)

    def _start_dir(self) -> str:
        return self.config.get("last_dir") or (
            str(self.images_dir) if self.images_dir and self.images_dir.exists() else str(Path.home())
        )

    def _browse_single_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Bild auswählen", self._start_dir(), FILE_FILTER)
        if not file_path:
            return
        self.config["last_dir"] = str(Path(file_path).parent)
        self.single_existing_combo.blockSignals(True)
        self.single_existing_combo.setCurrentIndex(0)
        self.single_existing_combo.blockSignals(False)
        self.single_path_edit.setText(file_path)

    def _on_single_existing_selected(self, index: int) -> None:
        data = self.single_existing_combo.itemData(index)
        if data:
            self.single_path_edit.setText(str(data))

    def _on_single_path_changed(self, text: str) -> None:
        raw = text.strip()
        p = _resolve_image_path(raw, self.search_dirs) if raw else None
        if p is not None and p.is_file():
            self._set_preview_pixmap(self.single_preview_label, p, 560, 185, self.single_info_label)
            if not self._loading and not self.single_alt_edit.text().strip():
                self.single_alt_edit.setText(p.stem.replace("_", " ").replace("-", " ").strip())
        else:
            self.single_preview_label.setPixmap(QPixmap())
            self.single_preview_label.setText(
                f"Vorschau nicht verfügbar ({raw})" if raw else "Noch kein Bild ausgewählt"
            )
            self.single_info_label.setText("")
        self._update_preview_djot()

    def _browse_wrap_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Bild für Textumfluss wählen", self._start_dir(), FILE_FILTER)
        if not file_path:
            return
        self.config["last_dir"] = str(Path(file_path).parent)
        self.wrap_existing_combo.blockSignals(True)
        self.wrap_existing_combo.setCurrentIndex(0)
        self.wrap_existing_combo.blockSignals(False)
        self.wrap_path_edit.setText(file_path)

    def _on_wrap_existing_selected(self, index: int) -> None:
        data = self.wrap_existing_combo.itemData(index)
        if data:
            self.wrap_path_edit.setText(str(data))

    def _on_wrap_path_changed(self, text: str) -> None:
        raw = text.strip()
        p = _resolve_image_path(raw, self.search_dirs) if raw else None
        if p is not None and p.is_file():
            self._set_preview_pixmap(self.wrap_preview_label, p, 136, 136)
        else:
            self.wrap_preview_label.setPixmap(QPixmap())
            self.wrap_preview_label.setText("Vorschau")
        self._update_preview_djot()

    def _set_preview_pixmap(
        self,
        label: QLabel,
        path: Path,
        max_w: int,
        max_h: int,
        info_label: QLabel | None = None,
    ) -> None:
        pix = QPixmap(str(path))
        if pix.isNull():
            label.setPixmap(QPixmap())
            label.setText(f"Keine Vorschau ({path.suffix.upper()})")
            if info_label is not None:
                info_label.setText(f"{path.name} · {_format_file_size(path.stat().st_size)}")
            return
        scaled = pix.scaled(
            max_w,
            max_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        label.setPixmap(scaled)
        if info_label is not None:
            info_label.setText(
                f"{path.name} · {pix.width()} × {pix.height()} px · {_format_file_size(path.stat().st_size)}"
            )

    # --- Bildreihe-Tabelle verwalten ---
    def _add_row_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Bilder für Bildreihe wählen", self._start_dir(), FILE_FILTER)
        if not paths:
            return
        self.config["last_dir"] = str(Path(paths[0]).parent)
        for p in paths:
            self._append_row_image(Path(p))
        self._update_preview_djot()

    def _on_row_existing_selected(self, index: int) -> None:
        data = self.row_existing_combo.itemData(index)
        if not data:
            return
        self._append_row_image(Path(str(data)))
        self.row_existing_combo.blockSignals(True)
        self.row_existing_combo.setCurrentIndex(0)
        self.row_existing_combo.blockSignals(False)
        self._update_preview_djot()

    def _append_row_image(self, path: Path, caption: str = "") -> None:
        self.row_table.blockSignals(True)
        r = self.row_table.rowCount()
        self.row_table.insertRow(r)

        name_item = QTableWidgetItem(path.name)
        name_item.setData(Qt.ItemDataRole.UserRole, str(path))
        name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        name_item.setToolTip(str(path))
        pix = QPixmap(str(path))
        if not pix.isNull():
            thumb = pix.scaled(56, 42, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            name_item.setIcon(QIcon(thumb))

        cap_item = QTableWidgetItem(caption)
        self.row_table.setItem(r, 0, name_item)
        self.row_table.setItem(r, 1, cap_item)
        self.row_table.blockSignals(False)

    def _move_row_image(self, delta: int) -> None:
        r = self.row_table.currentRow()
        target = r + delta
        if r < 0 or target < 0 or target >= self.row_table.rowCount():
            return
        self.row_table.blockSignals(True)
        for col in range(2):
            a = self.row_table.takeItem(r, col)
            b = self.row_table.takeItem(target, col)
            self.row_table.setItem(target, col, a)
            self.row_table.setItem(r, col, b)
        self.row_table.selectRow(target)
        self.row_table.blockSignals(False)
        self._update_preview_djot()

    def _remove_row_image(self) -> None:
        r = self.row_table.currentRow()
        if r >= 0:
            self.row_table.removeRow(r)
            self._update_preview_djot()

    def _target_relative_path(self, raw: str) -> str:
        raw = raw.strip()
        if not raw:
            return "bilder/beispiel.png"
        if raw.lower().startswith(("http://", "https://", "data:")):
            return raw
        src = _resolve_image_path(raw, self.search_dirs) or Path(raw)
        if self.base_dir and self.images_dir and src.is_file():
            try:
                rel_to_base = src.resolve().relative_to(self.base_dir.resolve())
                return rel_to_base.as_posix()
            except ValueError:
                pass
            if self.copy_check.isChecked():
                return f"bilder/{_slugify_filename(src.name)}"
        return src.as_posix() if src.is_file() else raw.replace("\\", "/")

    def _copy_image_if_needed(self, raw: str) -> str:
        raw = raw.strip()
        if raw.lower().startswith(("http://", "https://", "data:")):
            return raw
        src = _resolve_image_path(raw, self.search_dirs) or Path(raw)
        if not src.is_file():
            return raw.replace("\\", "/")

        if not self.base_dir or not self.images_dir:
            return src.as_posix()

        try:
            rel = src.resolve().relative_to(self.base_dir.resolve())
            return rel.as_posix()
        except ValueError:
            pass

        if not self.copy_check.isChecked():
            return src.as_posix()

        self.images_dir.mkdir(parents=True, exist_ok=True)
        clean_name = _slugify_filename(src.name)
        target = self.images_dir / clean_name

        counter = 1
        while target.exists():
            if target.stat().st_size == src.stat().st_size:
                break
            target = self.images_dir / f"{Path(clean_name).stem}_{counter}{Path(clean_name).suffix}"
            counter += 1

        if not target.exists():
            shutil.copy2(src, target)

        return f"bilder/{target.name}"

    # ------------------------------------------------------------------
    # Djot-Code für den jeweils aktiven Reiter bauen
    # ------------------------------------------------------------------
    def _build_single_djot(self, img_path: str) -> str:
        alt = self.single_alt_edit.text().strip()
        width = self.single_width_combo.currentText().strip()
        align_cls = str(self.single_align_combo.currentData() or "").strip()
        extra_raw = self.single_id_edit.text().strip()

        attrs: list[str] = []
        if align_cls:
            attrs.append(align_cls)
        if extra_raw:
            for token in extra_raw.split():
                if token in (".zentriert", ".links", ".rechts"):
                    if token not in attrs:
                        attrs.append(token)
                elif token.startswith(("#", ".")):
                    attrs.append(token)
                else:
                    attrs.append(f"#{token}")
        if not self.single_frame_check.isChecked():
            if ".ohne-rahmen" not in attrs and ".no-frame" not in attrs:
                attrs.append(".ohne-rahmen")
        if width and width.lower() != "originalgröße":
            attrs.append(_format_djot_attr("width", _normalize_dim_value(width)))
        for extra_k, extra_v in self._single_extra_kv:
            attrs.append(_format_djot_attr(extra_k, extra_v))

        source = self.single_source_edit.text().strip()
        if source:
            if not re.match(r"^(Quellen?|Fotos?|Abbildungsnachweis|Bildnachweis)\s*:", source, re.IGNORECASE):
                source = f"Quelle: {source}"
            escaped_src = source.replace('"', '\\"')
            attrs.append(f'quelle="{escaped_src}"')
        attr_str = f"{{{ ' '.join(attrs) }}}" if attrs else ""
        dest = f"<{img_path}>" if (" " in img_path and not img_path.startswith("<")) else img_path
        return f"![{alt}]({dest}){attr_str}"

    def _build_row_djot(self, entries: list[tuple[str, str]]) -> str:
        hoehe = _normalize_dim_value(self.row_height_combo.currentText()) or "4.5cm"
        mode = str(self.row_mode_combo.currentData() or "klassisch").strip()
        valign = str(self.row_valign_combo.currentData() or "unten").strip()
        gap = _normalize_dim_value(self.row_gap_combo.currentText()) or "3.5mm"
        cols = str(self.row_cols_combo.currentData() or "").strip()

        attrs = [_format_djot_attr("hoehe", hoehe)]
        if mode and mode != "klassisch":
            attrs.append(_format_djot_attr("modus", mode))
        if mode == "einpassen" and valign and valign != "unten":
            attrs.append(_format_djot_attr("ausrichtung", valign))
        if gap and gap != "3.5mm":
            attrs.append(_format_djot_attr("abstand", gap))
        if cols:
            attrs.append(_format_djot_attr("spalten", cols))
        if not self.row_letters_check.isChecked():
            attrs.append("buchstaben=false")
        if not self.row_frame_check.isChecked():
            attrs.append("rahmen=false")

        # Natives Djot: Attributzeile direkt VOR ::: bildreihe (100 % jotdown- & Kapsel-konform)
        lines = [f"{{{ ' '.join(attrs) }}}", "::: bildreihe"]
        if entries:
            for path_str, sub in entries:
                dest = f"<{path_str}>" if (" " in path_str and not path_str.startswith("<")) else path_str
                lines.append(f"![{sub}]({dest})")
        else:
            lines.append("![Bildunterschrift a](bilder/bild1.jpg)")
            lines.append("![Bildunterschrift b](bilder/bild2.jpg)")

        cap = self.row_caption_edit.text().strip()
        src = self.row_source_edit.text().strip()
        if cap or src:
            lines.append("")
            if cap:
                lines.append(cap)
            if src:
                if not re.match(r"^(Quellen?|Fotos?|Abbildungsnachweis)\s*:", src, re.IGNORECASE):
                    src = f"Quelle: {src}"
                lines.append(src)
        lines.append(":::")
        return "\n".join(lines)

    def _build_wrap_djot(self, img_path: str) -> str:
        breite = _normalize_dim_value(self.wrap_width_combo.currentText()) or "3.8cm"
        seite = str(self.wrap_side_combo.currentData() or "links")
        versatz = _normalize_dim_value(self.wrap_offset_combo.currentText())
        rahmen = self.wrap_frame_check.isChecked()

        attrs = [_format_djot_attr("breite", breite)]
        if seite == "rechts":
            attrs.append("seite=rechts")
        if not rahmen:
            attrs.append("rahmen=false")
        if versatz and versatz != "0.22em":
            attrs.append(_format_djot_attr("versatz", versatz))

        body = self.wrap_body_edit.toPlainText().strip() or "Hier den Text einfügen, der das Bild umfließen soll."
        dest = f"<{img_path}>" if (" " in img_path and not img_path.startswith("<")) else img_path
        return f"{{{ ' '.join(attrs) }}}\n::: umfluss\n![]({dest})\n\n{body}\n:::"

    def _update_preview_djot(self) -> None:
        if self._loading:
            return
        tab = self.tabs.currentIndex()
        if tab == 0:
            snippet = self._build_single_djot(self._target_relative_path(self.single_path_edit.text()))
        elif tab == 1:
            entries: list[tuple[str, str]] = []
            for r in range(self.row_table.rowCount()):
                p_item = self.row_table.item(r, 0)
                c_item = self.row_table.item(r, 1)
                raw_p = str(p_item.data(Qt.ItemDataRole.UserRole) or "") if p_item else ""
                sub = c_item.text().strip() if c_item else ""
                entries.append((self._target_relative_path(raw_p), sub))
            snippet = self._build_row_djot(entries)
        else:
            snippet = self._build_wrap_djot(self._target_relative_path(self.wrap_path_edit.text()))

        self.djot_preview.setPlainText(snippet)

    def _on_accept(self) -> None:
        tab = self.tabs.currentIndex()
        self.used_tab = tab

        try:
            if tab == 0:
                raw = self.single_path_edit.text().strip()
                if not raw:
                    QMessageBox.warning(self, "Kein Bild gewählt", "Bitte wähle zuerst eine Bilddatei aus.")
                    return
                final_path = self._copy_image_if_needed(raw)
                self.result_djot = self._build_single_djot(final_path)

            elif tab == 1:
                if self.row_table.rowCount() < 1:
                    QMessageBox.warning(self, "Keine Bilder gewählt", "Bitte füge mindestens ein Bild zur Bildreihe hinzu.")
                    return
                entries: list[tuple[str, str]] = []
                for r in range(self.row_table.rowCount()):
                    p_item = self.row_table.item(r, 0)
                    c_item = self.row_table.item(r, 1)
                    raw_p = str(p_item.data(Qt.ItemDataRole.UserRole) or "") if p_item else ""
                    sub = c_item.text().strip() if c_item else ""
                    entries.append((self._copy_image_if_needed(raw_p), sub))
                self.result_djot = self._build_row_djot(entries)

            else:
                raw = self.wrap_path_edit.text().strip()
                if not raw:
                    QMessageBox.warning(self, "Kein Bild gewählt", "Bitte wähle zuerst ein Bild für den Textumfluss aus.")
                    return
                final_path = self._copy_image_if_needed(raw)
                self.result_djot = self._build_wrap_djot(final_path)
        except OSError as exc:
            QMessageBox.critical(self, "Kopierfehler", f"Das Bild konnte nicht kopiert werden:\n{exc}")
            return

        # Einstellungen merken
        self.config["default_width"] = self.single_width_combo.currentText().strip() or "80%"
        self.config["default_align"] = str(self.single_align_combo.currentData() or "")
        self.config["single_frame"] = self.single_frame_check.isChecked()
        self.config["copy_to_project"] = self.copy_check.isChecked()
        self.config["row_height"] = self.row_height_combo.currentText().strip() or "4.5cm"
        self.config["row_mode"] = str(self.row_mode_combo.currentData() or "proportional")
        self.config["row_valign"] = str(self.row_valign_combo.currentData() or "unten")
        self.config["row_gap"] = self.row_gap_combo.currentText().strip() or "3.5mm"
        self.config["row_cols"] = str(self.row_cols_combo.currentData() or "")
        self.config["row_letters"] = self.row_letters_check.isChecked()
        self.config["row_frame"] = self.row_frame_check.isChecked()
        self.config["wrap_width"] = self.wrap_width_combo.currentText().strip() or "3.8cm"
        self.config["wrap_side"] = str(self.wrap_side_combo.currentData() or "links")
        self.config["wrap_frame"] = self.wrap_frame_check.isChecked()
        self.config["wrap_offset"] = self.wrap_offset_combo.currentText().strip() or "0.22em"
        self.ctx.save_config(self.config)

        self.accept()


# -----------------------------------------------------------------------------
# 4. Plugin-Registrierung (inkl. Schreiben-Panel-Buttons & Export-Hooks)
# -----------------------------------------------------------------------------
def _mount_tools_panel_section(ctx, open_cb) -> QWidget | None:
    """Hängt einen sauberen 'Bilder'-Abschnitt (3 Buttons) direkt unter 'Tabelle…' im Schreiben-Panel ein."""
    tp = getattr(ctx.window, "tools_panel", None)
    if tp is None:
        return None

    # Vorherige Instanz bei Live-Reload entfernen
    old = tp.findChild(QWidget, SECTION_OBJ_NAME)
    if old is not None:
        old.setParent(None)
        old.deleteLater()

    anchor = getattr(tp, "btn_table", None) or getattr(tp, "btn_glyphs", None)
    content_widget = anchor.parentWidget() if anchor is not None else None
    parent_layout = content_widget.layout() if content_widget is not None else None
    if content_widget is None or parent_layout is None:
        return None

    section = QWidget(content_widget)
    section.setObjectName(SECTION_OBJ_NAME)
    sec_layout = QVBoxLayout(section)
    sec_layout.setContentsMargins(0, 0, 0, 0)
    sec_layout.setSpacing(7)

    divider = QFrame(section)
    divider.setFrameShape(QFrame.Shape.HLine)
    divider.setObjectName("dividerLine")
    sec_layout.addWidget(divider)

    lbl = QLabel("Bilder", section)
    lbl.setObjectName("sectionLabel")
    sec_layout.addWidget(lbl)

    grid = QGridLayout()
    grid.setSpacing(5)

    def _mk(text: str, tip: str, tab_idx: int) -> QPushButton:
        btn = QPushButton(text, section)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tip)
        btn.clicked.connect(lambda _chk=False, idx=tab_idx: open_cb(idx))
        return btn

    btn_single = _mk("🖼 Bild einfügen…", "Einzelbild mit Vorschau & Ausrichtung einfügen (Strg+Alt+B)", 0)
    btn_row = _mk("▦ Bildreihe…", "2–6 Bilder nebeneinander auf gleicher Höhe (::: bildreihe)", 1)
    btn_wrap = _mk("◧ Umfluss…", "Textumflossenes Bild links oder rechts (::: umfluss)", 2)

    grid.addWidget(btn_single, 0, 0, 1, 2)
    grid.addWidget(btn_row, 1, 0)
    grid.addWidget(btn_wrap, 1, 1)
    sec_layout.addLayout(grid)

    # Exakt nach dem 'Blöcke & Struktur'-Grid (direkt unter '⊞ Tabelle…') einfügen
    insert_idx = -1
    btn_table = getattr(tp, "btn_table", None)
    if btn_table is not None:
        for i in range(parent_layout.count()):
            sub = parent_layout.itemAt(i).layout()
            if sub is not None and sub.indexOf(btn_table) >= 0:
                insert_idx = i + 1
                break

    if insert_idx >= 0:
        parent_layout.insertWidget(insert_idx, section)
    elif parent_layout.count() > 0:
        parent_layout.insertWidget(parent_layout.count() - 1, section)
    else:
        parent_layout.addWidget(section)

    return section


def register(ctx):
    """Einstiegspunkt des erweiterten Bild-Plugins."""

    def _detect_image_element_at_cursor() -> tuple[str, dict[str, Any]] | None:
        """Prüft, ob der Cursor (oder eine Teilmarkierung) auf einem bestehenden Bild-/Layout-Element steht."""
        editor = getattr(ctx, "editor", None)
        if editor is None:
            return None
        cur = editor.textCursor()
        cap_mgr = getattr(editor, "capsule_manager", None)
        cap = None
        if cap_mgr is not None and getattr(cap_mgr, "enabled", False):
            cand = cap_mgr.capsule_at_block(cur.blockNumber())
            if cand is not None and cand.kind in ("image", "image_row"):
                cap = cand
        try:
            from ui.hover_preview import detect_element_at

            hit = detect_element_at(editor, cur.position(), capsule=cap)
        except Exception:
            return None
        if hit is None:
            return None
        etype, info = hit
        if etype not in ("image", "image_row", "div:umfluss"):
            return None
        if cur.hasSelection():
            sel_lo = min(cur.selectionStart(), cur.selectionEnd())
            sel_hi = max(cur.selectionStart(), cur.selectionEnd())
            if sel_lo < info.get("start", 0) or sel_hi > info.get("end", -1):
                return None
        return etype, info

    def open_image_dialog(tab_idx: int = 0):
        # Steht der Cursor bereits auf einem bestehenden Bild / einer Bildreihe / einem Umfluss,
        # dieses direkt zum Bearbeiten & Ersetzen öffnen (verhindert doppeltes Einfügen, analog Tabelle).
        hit = _detect_image_element_at_cursor()
        if hit is not None:
            etype, info = hit
            detected_tab = 1 if etype == "image_row" else (2 if etype == "div:umfluss" else 0)
            if tab_idx == 0 or tab_idx == detected_tab:
                _edit_image_element(info, detected_tab)
                return

        selected_text = ctx.get_selection().strip()
        dlg = ImageInsertDialog(ctx, initial_text=selected_text, initial_tab=tab_idx, parent=ctx.window)
        if dlg.exec() and dlg.result_djot:
            snippet = f"\n{dlg.result_djot}\n"
            if selected_text:
                ctx.replace_selection(snippet)
            else:
                ctx.insert_text(snippet)
            labels = ("Einzelbild", "Bildreihe", "Umflossenes Bild")
            ctx.show_status(f"{labels[dlg.used_tab]} eingefügt.", 3000)

    # Export-Hooks: Typst-Bausteine für ALLE Typst-Vorlagen (Buch, Jahrbuch, Artikel, Briefe) + HTML/ePub-CSS
    def _on_export_options(options: Any) -> None:
        fmt = str(getattr(options, "format_key", "") or "").lower()
        if fmt in ("", "pdf_book", "pdf_letter"):
            if hasattr(options, "typst_imports") and "jahrbuch_bausteine.typ" not in options.typst_imports:
                options.typst_imports.append("jahrbuch_bausteine.typ")
        elif fmt in ("epub", "html", "html_site"):
            if hasattr(options, "extra_css") and _HTML_BILDLAYOUT_CSS not in options.extra_css:
                options.extra_css.append(_HTML_BILDLAYOUT_CSS)

    ctx.on("on_export_options", _on_export_options)
    ctx.register_export_preprocessor(preprocess_bilder_djot, priority=35)

    # Interaktives Papier: Doppelklick auf Kapsel / Strg+Klick öffnet Bild-/Bildreihen-Dialog (API v2.1)
    def _edit_image_element(info: Any, tab_idx: int) -> bool:
        if not isinstance(info, dict):
            return False
        raw_text = str(info.get("text", "")).strip()
        start = info.get("start")
        end = info.get("end")
        dlg = ImageInsertDialog(ctx, initial_text=raw_text, initial_tab=tab_idx, parent=ctx.window)
        if dlg.exec() and dlg.result_djot:
            editor = ctx.editor
            if isinstance(start, int) and isinstance(end, int) and end >= start:
                doc = editor.document()
                cap = info.get("capsule")
                cap_mgr = getattr(editor, "capsule_manager", None)
                if cap is not None and getattr(cap, "is_multiline", False) and getattr(cap, "folded", False):
                    if cap_mgr is not None:
                        cap_mgr._applying_visibility = True
                    try:
                        for bnum in range(cap.start_block + 1, cap.end_block + 1):
                            blk = doc.findBlockByNumber(bnum)
                            if blk.isValid():
                                blk.setVisible(True)
                    finally:
                        if cap_mgr is not None:
                            cap_mgr._applying_visibility = False

                cur = editor.textCursor()
                doc_max = max(0, doc.characterCount() - 1)
                lo = max(0, min(start, doc_max))
                hi = max(lo, min(end, doc_max))
                probe = QTextCursor(doc)
                probe.setPosition(lo)
                probe.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
                had_trailing_nl = probe.selectedText().endswith("\u2029")
                replacement = dlg.result_djot.strip() + ("\n" if had_trailing_nl else "")
                cur.beginEditBlock()
                cur.setPosition(lo)
                cur.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
                cur.insertText(replacement)
                cur.setPosition(lo)
                cur.endEditBlock()
                editor.setTextCursor(cur)
                analyzer = getattr(ctx, "analyzer", None)
                if analyzer is not None:
                    analyzer.reparse_now()
            else:
                ctx.replace_selection(f"\n{dlg.result_djot}\n")
            labels = ("Einzelbild", "Bildreihe", "Umflossenes Bild")
            ctx.show_status(f"{labels[dlg.used_tab]} aktualisiert.", 3000)
        return True

    ctx.register_element_handler("image", lambda info: _edit_image_element(info, 0))
    ctx.register_element_handler("image_row", lambda info: _edit_image_element(info, 1))
    ctx.register_element_handler("div:umfluss", lambda info: _edit_image_element(info, 2))

    # 3 Befehle für Menü & Befehlspalette (Strg+P)
    ctx.add_command(
        title="Bild einfügen…",
        callback=lambda: open_image_dialog(0),
        shortcut="Ctrl+Alt+B",
        keywords="bild grafik foto abbildung image figure",
    )
    ctx.add_command(
        title="Bildreihe (2–6 Bilder) einfügen…",
        callback=lambda: open_image_dialog(1),
        keywords="bildreihe galerie bilder nebeneinander figure",
    )
    ctx.add_command(
        title="Umflossenes Bild einfügen…",
        callback=lambda: open_image_dialog(2),
        keywords="bild umfluss wrap textumfluss cover rezension links rechts",
    )

    # Kontextmenü im Editor (kompaktes Untermenü)
    def on_context_menu(menu, _editor):
        sub = QMenu("Bilder einfügen", menu)
        a_single = QAction("Einzelbild…", sub)
        a_single.triggered.connect(lambda: open_image_dialog(0))
        a_row = QAction("Bildreihe (2–6 Bilder)…", sub)
        a_row.triggered.connect(lambda: open_image_dialog(1))
        a_wrap = QAction("Umflossenes Bild…", sub)
        a_wrap.triggered.connect(lambda: open_image_dialog(2))
        sub.addAction(a_single)
        sub.addAction(a_row)
        sub.addAction(a_wrap)
        menu.addMenu(sub)

    ctx.add_context_menu_hook(on_context_menu)

    # 3 Direkt-Buttons im Schreiben-Panel (Variante B) + sauberes Abräumen bei on_unload
    section_widget = _mount_tools_panel_section(ctx, open_image_dialog)

    def _cleanup() -> None:
        nonlocal section_widget
        if section_widget is not None:
            section_widget.setParent(None)
            section_widget.deleteLater()
            section_widget = None

    ctx.on_unload(_cleanup)
