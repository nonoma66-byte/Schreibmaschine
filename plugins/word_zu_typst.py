"""Plugin: Word-Briefvorlagen-Extraktor (.dotx/.docx -> Typst).

Eigenständiges, rückstandslos entfernbares Migrations-Plugin (Spec 015 / Issue #5):
Extrahiert Seitenmaße, Ränder, Schriftart, Farben, eingebettete Logos,
Kopf-/Fußzeilen (inkl. mehrspaltiger Tabellen) sowie schwebende Textfelder
per Python-Standardbibliothek (zipfile + xml.etree.ElementTree) und erzeugt
saubere, DIN-5008- oder freiformatige Typst-Briefvorlagen für SchreibmaschinePY.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

import yaml
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.exporter import TEMPLATES_DIR, get_user_typst_templates_dir
from core.plugins import AppContext

PLUGIN_META = {
    "name": "Word-Briefvorlagen-Extraktor",
    "version": "1.0.0",
    "description": (
        "Extrahiert Maße, Schrift, Farben, Logos, Kopf-/Fußzeilen und Textfelder "
        "aus Word-Vorlagen (.dotx/.docx) und erzeugt saubere Typst-Briefvorlagen."
    ),
    "category": "Büro & Post",
}

# XML-Namensräume (OOXML)
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_MAX_MEDIA_BYTES = 20 * 1024 * 1024  # 20 MB pro eingebettetem Bild
_TYPST_SUPPORTED_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".svg", ".gif"})
_HEX_COLOR_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")
_SAFE_STEM_RE = re.compile(r"[^A-Za-z0-9_-]+")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class WordExtractError(ValueError):
    """Benutzerfreundlicher Fehler beim Lesen einer Word-Vorlage."""


@dataclass
class ExtractedImage:
    """Ein aus word/media/ extrahiertes Bild."""

    archive_path: str
    filename: str
    ext: str
    size_bytes: int
    data: bytes
    typst_supported: bool = True
    warning: str = ""


@dataclass
class WordTemplateData:
    """Strukturiertes Analyseergebnis einer .dotx/.docx-Datei."""

    source_path: Path
    page_width_mm: float = 210.0
    page_height_mm: float = 297.0
    paper_name: str = "a4"
    orientation: str = "portrait"
    margin_top_mm: float = 20.0
    margin_right_mm: float = 20.0
    margin_bottom_mm: float = 25.0
    margin_left_mm: float = 25.0
    header_dist_mm: float = 12.5
    footer_dist_mm: float = 12.5
    font_family: str = "Calibri"
    font_size_pt: float = 10.5
    line_spacing: float = 1.15
    accent_color: str = "#2C4A6E"
    detected_colors: list[str] = field(default_factory=list)
    header_lines: list[str] = field(default_factory=list)
    footer_columns: list[str] = field(default_factory=list)
    textboxes: list[str] = field(default_factory=list)
    images: list[ExtractedImage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class TemplateBuildConfig:
    """Editierbare Konfiguration zur Erzeugung einer Typst-Briefvorlage."""

    layout_mode: str = "din5008"  # "din5008" | "free"
    template_stem: str = "brief_vorlage"
    paper_name: str = "a4"  # "a4" | "a5" | "us-letter" | "custom"
    page_width_mm: float = 210.0
    page_height_mm: float = 297.0
    margin_top_mm: float = 20.0
    margin_right_mm: float = 20.0
    margin_bottom_mm: float = 30.0
    margin_left_mm: float = 25.0
    font_family: str = "Calibri"
    font_size_pt: float = 10.5
    line_spacing: float = 1.15
    accent_color: str = "#2C4A6E"
    logo_image: ExtractedImage | None = None
    logo_width_mm: float = 38.0
    logo_position: str = "info_column"  # "info_column" | "header_left" | "header_right"
    header_text: str = ""
    footer_cols: int = 1
    footer_1: str = ""
    footer_2: str = ""
    footer_3: str = ""
    sender_name: str = "Musterorganisation"
    sender_address: str = "Musterstraße 1"
    sender_city: str = "06844 Dessau-Roßlau"
    sender_contact: str = "Tel.: 0340 123456\nE-Mail: post@beispiel.de"
    fold_marks: bool = True


# ---------------------------------------------------------------------------
# Hilfsfunktionen & OOXML-Extraktor (UI-frei, reine Standardbibliothek)
# ---------------------------------------------------------------------------


def twips_to_mm(twips: int | float) -> float:
    """Wandelt OOXML-Twips (1/20 pt = 1/1440 Zoll) in Millimeter um."""
    return round(float(twips) / 1440.0 * 25.4, 1)


def normalize_hex_color(value: str | None) -> str | None:
    """Bereinigt einen 6-stelligen Hex-Farbwert zu '#RRGGBB' oder None."""
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.lower() in ("auto", "none", ""):
        return None
    if not _HEX_COLOR_RE.match(cleaned):
        return None
    if not cleaned.startswith("#"):
        cleaned = "#" + cleaned
    return cleaned.upper()


def sanitize_template_stem(raw_name: str, *, ensure_brief_prefix: bool = True) -> str:
    """Erzeugt einen sicheren Dateinamen-Stamm (ohne .typ)."""
    name = (raw_name or "").strip()
    if name.lower().endswith(".typ"):
        name = name[:-4]
    name = name.lower()
    replacements = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
    for src, dst in replacements.items():
        name = name.replace(src, dst)
    name = _SAFE_STEM_RE.sub("_", name).strip("_")
    if not name:
        name = "vorlage"
    if ensure_brief_prefix and not name.startswith("brief_"):
        name = f"brief_{name}"
    return name


def sanitize_asset_filename(raw_name: str) -> str:
    """Bereinigt einen Medien-Dateinamen auf einen sicheren Basisnamen."""
    base = Path(raw_name.replace("\\", "/")).name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        return "logo.png"
    return cleaned


def _detect_paper_name(width_mm: float, height_mm: float) -> str:
    """Ordnet erkannte Seitenmaße einem Typst-Standardformat zu."""
    w, h = sorted((width_mm, height_mm))
    if abs(w - 210.0) <= 2.5 and abs(h - 297.0) <= 2.5:
        return "a4"
    if abs(w - 148.0) <= 2.5 and abs(h - 210.0) <= 2.5:
        return "a5"
    if abs(w - 215.9) <= 2.5 and abs(h - 279.4) <= 2.5:
        return "us-letter"
    return "custom"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _w_attr(elem: ET.Element, name: str) -> str | None:
    return elem.get(f"{{{W_NS}}}{name}") or elem.get(name)


def _parse_int(val: str | None) -> int | None:
    if val is None:
        return None
    try:
        return int(str(val).strip())
    except ValueError:
        return None


def _parse_xml_member(
    zf: zipfile.ZipFile,
    member: str,
    warnings: list[str],
) -> ET.Element | None:
    try:
        raw = zf.read(member)
    except KeyError:
        return None
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        warnings.append(f"XML-Teil '{member}' konnte nicht vollständig gelesen werden ({exc}).")
        return None


def _parse_theme(root: ET.Element | None) -> tuple[str | None, str | None, list[str]]:
    """Liest Major-/Minor-Latin-Font und Akzentfarben aus word/theme/theme1.xml."""
    if root is None:
        return None, None, []

    major_font: str | None = None
    minor_font: str | None = None
    colors: list[str] = []

    major_el = root.find(f".//{{{A_NS}}}fontScheme/{{{A_NS}}}majorFont/{{{A_NS}}}latin")
    if major_el is not None:
        tf = (major_el.get("typeface") or "").strip()
        if tf:
            major_font = tf

    minor_el = root.find(f".//{{{A_NS}}}fontScheme/{{{A_NS}}}minorFont/{{{A_NS}}}latin")
    if minor_el is not None:
        tf = (minor_el.get("typeface") or "").strip()
        if tf:
            minor_font = tf

    clr_scheme = root.find(f".//{{{A_NS}}}clrScheme")
    if clr_scheme is not None:
        for slot in ("accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "dk2"):
            slot_el = clr_scheme.find(f"{{{A_NS}}}{slot}")
            if slot_el is None:
                continue
            srgb = slot_el.find(f"{{{A_NS}}}srgbClr")
            val = srgb.get("val") if srgb is not None else None
            if not val:
                sys_clr = slot_el.find(f"{{{A_NS}}}sysClr")
                val = sys_clr.get("lastClr") if sys_clr is not None else None
            hex_c = normalize_hex_color(val)
            if hex_c and hex_c not in colors:
                colors.append(hex_c)

    return major_font, minor_font, colors


def _resolve_rfonts(
    rfonts: ET.Element | None,
    major_font: str | None,
    minor_font: str | None,
) -> str | None:
    if rfonts is None:
        return None
    for attr in ("ascii", "hAnsi", "cs"):
        val = (_w_attr(rfonts, attr) or "").strip()
        if val:
            if val.startswith("+mj"):
                return major_font or "Calibri"
            if val.startswith("+mn"):
                return minor_font or "Calibri"
            return val
    for attr in ("asciiTheme", "hAnsiTheme"):
        val = (_w_attr(rfonts, attr) or "").strip().lower()
        if "major" in val and major_font:
            return major_font
        if "minor" in val and minor_font:
            return minor_font
    return None


def _extract_paragraph_text(p_elem: ET.Element, *, skip_textboxes: bool = True) -> str:
    """Liest den reinen Text eines w:p-Elements ohne schwebende Textfelder und mc:Fallback."""
    parts: list[str] = []

    def _walk(node: ET.Element) -> None:
        lname = _local_name(node.tag)
        if lname == "Fallback":
            return
        if skip_textboxes and lname == "txbxContent":
            return
        if lname == "t":
            if node.text:
                parts.append(node.text)
            return
        if lname == "tab":
            parts.append("\t")
            return
        if lname in ("br", "cr"):
            parts.append("\n")
            return
        for child in node:
            _walk(child)

    _walk(p_elem)
    raw = "".join(parts)
    # Einzelzeilen säubern, explizite Zeilenumbrüche erhalten
    lines = [re.sub(r"[ \f\v]+", " ", ln).strip() for ln in raw.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def _extract_textboxes_from_root(root: ET.Element | None) -> list[str]:
    """Sammelt alle <w:txbxContent>-Textblöcke ohne mc:Fallback-Duplikate."""
    if root is None:
        return []
    found: list[str] = []

    def _walk(node: ET.Element) -> None:
        lname = _local_name(node.tag)
        if lname == "Fallback":
            return
        if lname == "txbxContent":
            paras: list[str] = []
            for p in node.findall(f".//{{{W_NS}}}p"):
                txt = _extract_paragraph_text(p, skip_textboxes=False)
                if txt:
                    paras.append(txt)
            block = "\n".join(paras).strip()
            if block:
                found.append(block)
            return
        for child in node:
            _walk(child)

    _walk(root)
    return found


def _extract_footer_columns(root: ET.Element) -> list[str]:
    """Extrahiert 1–3 Spalten aus einer Word-Fußzeile (Tabellen bevorzugt)."""
    tables = [el for el in root.findall(f"./{{{W_NS}}}tbl")]
    if not tables:
        tables = [el for el in root.findall(f".//{{{W_NS}}}tbl")]

    if tables:
        tbl = tables[0]
        col_buckets: list[list[str]] = []
        for tr in tbl.findall(f"./{{{W_NS}}}tr"):
            cells = tr.findall(f"./{{{W_NS}}}tc")
            while len(col_buckets) < len(cells):
                col_buckets.append([])
            for idx, tc in enumerate(cells):
                cell_lines: list[str] = []
                for p in tc.findall(f"./{{{W_NS}}}p"):
                    txt = _extract_paragraph_text(p, skip_textboxes=True)
                    if txt:
                        cell_lines.append(txt)
                if cell_lines:
                    col_buckets[idx].append("\n".join(cell_lines))

        cols = ["\n".join(b).strip() for b in col_buckets]
        non_empty = [c for c in cols if c]
        if non_empty:
            if len(non_empty) <= 3:
                return non_empty
            return [non_empty[0], non_empty[1], "\n".join(non_empty[2:])]

    # Fallback: Absätze (optional mit Tab-Spalten)
    paras: list[str] = []
    for p in root.findall(f"./{{{W_NS}}}p"):
        txt = _extract_paragraph_text(p, skip_textboxes=True)
        if txt:
            paras.append(txt)

    if len(paras) == 1 and "\t" in paras[0]:
        tab_parts = [part.strip() for part in paras[0].split("\t") if part.strip()]
        if 1 <= len(tab_parts) <= 3:
            return tab_parts
        if len(tab_parts) > 3:
            return [tab_parts[0], tab_parts[1], " · ".join(tab_parts[2:])]

    joined = "\n".join(p.replace("\t", "  ") for p in paras).strip()
    return [joined] if joined else []


def _extract_header_lines(root: ET.Element) -> list[str]:
    """Liest sichtbare Kopfzeilen-Absätze (auch aus Kopfzeilen-Tabellen)."""
    lines: list[str] = []
    for child in root:
        lname = _local_name(child.tag)
        if lname == "p":
            txt = _extract_paragraph_text(child, skip_textboxes=True).replace("\t", "  ").strip()
            if txt:
                lines.append(txt)
        elif lname == "tbl":
            for tr in child.findall(f"./{{{W_NS}}}tr"):
                row_cells: list[str] = []
                for tc in tr.findall(f"./{{{W_NS}}}tc"):
                    cell_parts = [
                        _extract_paragraph_text(p, skip_textboxes=True).replace("\t", "  ").strip()
                        for p in tc.findall(f"./{{{W_NS}}}p")
                    ]
                    cell_txt = "\n".join(c for c in cell_parts if c)
                    if cell_txt:
                        row_cells.append(cell_txt)
                if row_cells:
                    lines.append(" · ".join(row_cells))
    return lines


def _is_unsafe_archive_member(name: str) -> bool:
    """Prüft auf Zip-Slip (.., führende Slashes, Windows-Laufwerke)."""
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return True
    parts = PurePosixPath(norm).parts
    return any(p in ("..", "") for p in parts)


def extract_word_template(path: str | Path) -> WordTemplateData:
    """Analysiert eine .dotx- oder .docx-Datei vollständig per Python-Stdlib."""
    src = Path(path)
    if not src.exists() or not src.is_file():
        raise WordExtractError(f"Datei nicht gefunden: {src}")

    with src.open("rb") as fh:
        header_bytes = fh.read(8)
    if header_bytes.startswith(_OLE2_MAGIC):
        raise WordExtractError(
            "Altes binäres Word-Format (.doc/.dot) wird nicht direkt unterstützt.\n"
            "Bitte die Vorlage in Word oder LibreOffice als .docx oder .dotx speichern."
        )

    if not zipfile.is_zipfile(src):
        raise WordExtractError(
            f"'{src.name}' ist kein gültiges OOXML-Archiv (.dotx/.docx)."
        )

    data = WordTemplateData(source_path=src)
    warnings = data.warnings

    with zipfile.ZipFile(src, "r") as zf:
        names = zf.namelist()
        if "word/document.xml" not in names:
            raise WordExtractError(
                f"'{src.name}' enthält kein 'word/document.xml' und ist keine gültige Word-Vorlage."
            )

        # 1. Theme (Schriften & Akzentfarben)
        theme_root = _parse_xml_member(zf, "word/theme/theme1.xml", warnings)
        major_font, minor_font, theme_colors = _parse_theme(theme_root)
        for col in theme_colors:
            if col not in data.detected_colors:
                data.detected_colors.append(col)

        # 2. Seitenmaße & Ränder aus word/document.xml
        doc_root = _parse_xml_member(zf, "word/document.xml", warnings)
        if doc_root is not None:
            body = doc_root.find(f"{{{W_NS}}}body")
            sect_pr = body.find(f"{{{W_NS}}}sectPr") if body is not None else None
            if sect_pr is None:
                all_sects = doc_root.findall(f".//{{{W_NS}}}sectPr")
                sect_pr = all_sects[-1] if all_sects else None

            if sect_pr is not None:
                pg_sz = sect_pr.find(f"{{{W_NS}}}pgSz")
                if pg_sz is not None:
                    w_tw = _parse_int(_w_attr(pg_sz, "w"))
                    h_tw = _parse_int(_w_attr(pg_sz, "h"))
                    if w_tw and w_tw > 0:
                        data.page_width_mm = twips_to_mm(w_tw)
                    if h_tw and h_tw > 0:
                        data.page_height_mm = twips_to_mm(h_tw)
                    orient = (_w_attr(pg_sz, "orient") or "").strip().lower()
                    if orient == "landscape" or data.page_width_mm > data.page_height_mm:
                        data.orientation = "landscape"
                    else:
                        data.orientation = "portrait"
                    data.paper_name = _detect_paper_name(data.page_width_mm, data.page_height_mm)

                pg_mar = sect_pr.find(f"{{{W_NS}}}pgMar")
                if pg_mar is not None:
                    for attr, target in (
                        ("top", "margin_top_mm"),
                        ("right", "margin_right_mm"),
                        ("bottom", "margin_bottom_mm"),
                        ("left", "margin_left_mm"),
                        ("header", "header_dist_mm"),
                        ("footer", "footer_dist_mm"),
                    ):
                        tw = _parse_int(_w_attr(pg_mar, attr))
                        if tw is not None and tw >= 0:
                            setattr(data, target, twips_to_mm(tw))

        # 3. Typografie & Überschriftenfarben aus word/styles.xml
        styles_root = _parse_xml_member(zf, "word/styles.xml", warnings)
        heading_colors: list[str] = []
        found_font: str | None = None
        found_size_pt: float | None = None
        found_spacing: float | None = None

        if styles_root is not None:
            rpr_def = styles_root.find(f".//{{{W_NS}}}docDefaults/{{{W_NS}}}rPrDefault/{{{W_NS}}}rPr")
            if rpr_def is not None:
                found_font = _resolve_rfonts(rpr_def.find(f"{{{W_NS}}}rFonts"), major_font, minor_font)
                sz_el = rpr_def.find(f"{{{W_NS}}}sz")
                sz_val = _parse_int(_w_attr(sz_el, "val")) if sz_el is not None else None
                if sz_val and sz_val > 0:
                    found_size_pt = round(sz_val / 2.0, 1)

            ppr_def = styles_root.find(f".//{{{W_NS}}}docDefaults/{{{W_NS}}}pPrDefault/{{{W_NS}}}pPr")
            if ppr_def is not None:
                sp_el = ppr_def.find(f"{{{W_NS}}}spacing")
                if sp_el is not None:
                    line_val = _parse_int(_w_attr(sp_el, "line"))
                    line_rule = (_w_attr(sp_el, "lineRule") or "auto").lower()
                    if line_val and line_val > 0 and line_rule == "auto":
                        found_spacing = round(max(1.0, min(2.0, line_val / 240.0)), 2)

            for style_el in styles_root.findall(f"{{{W_NS}}}style"):
                stype = (_w_attr(style_el, "type") or "").lower()
                if stype != "paragraph":
                    continue
                style_id = (_w_attr(style_el, "styleId") or "").lower()
                is_default = _w_attr(style_el, "default") == "1"
                name_el = style_el.find(f"{{{W_NS}}}name")
                style_name = (_w_attr(name_el, "val") or "").lower() if name_el is not None else ""

                rpr = style_el.find(f"{{{W_NS}}}rPr")
                ppr = style_el.find(f"{{{W_NS}}}pPr")

                if is_default or style_id in ("normal", "standard") or style_name in ("normal", "standard"):
                    if rpr is not None:
                        f_norm = _resolve_rfonts(rpr.find(f"{{{W_NS}}}rFonts"), major_font, minor_font)
                        if f_norm:
                            found_font = f_norm
                        sz_el = rpr.find(f"{{{W_NS}}}sz")
                        sz_val = _parse_int(_w_attr(sz_el, "val")) if sz_el is not None else None
                        if sz_val and sz_val > 0:
                            found_size_pt = round(sz_val / 2.0, 1)
                    if ppr is not None and found_spacing is None:
                        sp_el = ppr.find(f"{{{W_NS}}}spacing")
                        if sp_el is not None:
                            line_val = _parse_int(_w_attr(sp_el, "line"))
                            line_rule = (_w_attr(sp_el, "lineRule") or "auto").lower()
                            if line_val and line_val > 0 and line_rule == "auto":
                                found_spacing = round(max(1.0, min(2.0, line_val / 240.0)), 2)

                is_heading = (
                    style_id.startswith("heading")
                    or style_id.startswith("berschrift")
                    or style_id.startswith("ueberschrift")
                    or style_name.startswith("heading")
                    or style_name.startswith("überschrift")
                    or style_id in ("title", "titel")
                    or style_name in ("title", "titel")
                )
                if is_heading and rpr is not None:
                    clr_el = rpr.find(f"{{{W_NS}}}color")
                    hex_c = normalize_hex_color(_w_attr(clr_el, "val")) if clr_el is not None else None
                    if hex_c and hex_c not in heading_colors:
                        heading_colors.append(hex_c)

        if found_font:
            data.font_family = found_font
        elif minor_font:
            data.font_family = minor_font
        if found_size_pt is not None:
            data.font_size_pt = max(6.0, min(24.0, found_size_pt))
        if found_spacing is not None:
            data.line_spacing = found_spacing

        # Farben zusammenführen (Überschriftenfarben vor Theme-Akzentfarben)
        merged_colors: list[str] = []
        for col in heading_colors + data.detected_colors:
            if col not in merged_colors:
                merged_colors.append(col)
        data.detected_colors = merged_colors
        non_neutral = [c for c in merged_colors if c not in ("#000000", "#FFFFFF")]
        if non_neutral:
            data.accent_color = non_neutral[0]

        # 4. Kopf- und Fußzeilen sowie schwebende Textfelder
        all_textboxes: list[str] = []
        all_textboxes.extend(_extract_textboxes_from_root(doc_root))

        header_members = sorted(
            n for n in names if re.match(r"^word/header\d*\.xml$", n, re.IGNORECASE)
        )
        for hm in header_members:
            h_root = _parse_xml_member(zf, hm, warnings)
            if h_root is None:
                continue
            all_textboxes.extend(_extract_textboxes_from_root(h_root))
            lines = _extract_header_lines(h_root)
            for ln in lines:
                if ln not in data.header_lines:
                    data.header_lines.append(ln)

        footer_members = sorted(
            n for n in names if re.match(r"^word/footer\d*\.xml$", n, re.IGNORECASE)
        )
        best_footer_cols: list[str] = []
        for fm in footer_members:
            f_root = _parse_xml_member(zf, fm, warnings)
            if f_root is None:
                continue
            all_textboxes.extend(_extract_textboxes_from_root(f_root))
            cols = _extract_footer_columns(f_root)
            if len(cols) > len(best_footer_cols) or (
                len(cols) == len(best_footer_cols) and sum(len(c) for c in cols) > sum(len(c) for c in best_footer_cols)
            ):
                best_footer_cols = cols
        data.footer_columns = best_footer_cols

        # Textfelder deduplizieren (Reihenfolge beibehalten)
        seen_tb: set[str] = set()
        for tb in all_textboxes:
            key = re.sub(r"\s+", " ", tb).strip().lower()
            if key and key not in seen_tb:
                seen_tb.add(key)
                data.textboxes.append(tb)

        # 5. Eingebettete Bilder / Logos aus word/media/ (mit Zip-Slip-Schutz)
        used_filenames: set[str] = set()
        for info in sorted(zf.infolist(), key=lambda i: i.filename):
            raw_member = info.filename
            norm_member = raw_member.replace("\\", "/")
            if info.is_dir():
                continue
            if _is_unsafe_archive_member(raw_member):
                if "media" in norm_member.lower() or ".." in norm_member:
                    warnings.append(
                        f"Sicherheitswarnung: Verdächtiger Archivpfad '{raw_member}' wurde übersprungen."
                    )
                continue
            if not norm_member.lower().startswith("word/media/"):
                continue
            if info.file_size > _MAX_MEDIA_BYTES:
                warnings.append(
                    f"Bild '{norm_member}' ist größer als 20 MB und wurde übersprungen."
                )
                continue

            img_bytes = zf.read(info)
            safe_name = sanitize_asset_filename(norm_member)
            # Bei Namenskonflikten eindeutig machen
            if safe_name.lower() in used_filenames:
                stem = Path(safe_name).stem
                ext = Path(safe_name).suffix
                counter = 2
                while f"{stem}_{counter}{ext}".lower() in used_filenames:
                    counter += 1
                safe_name = f"{stem}_{counter}{ext}"
            used_filenames.add(safe_name.lower())

            ext = Path(safe_name).suffix.lower()
            supported = ext in _TYPST_SUPPORTED_IMAGE_EXTS
            img_warn = ""
            if not supported:
                img_warn = (
                    f"Format '{ext or '?'}' wird von Typst nicht direkt unterstützt "
                    f"(bitte ggf. als PNG oder SVG umwandeln)."
                )
                warnings.append(f"Bild '{safe_name}': {img_warn}")

            data.images.append(
                ExtractedImage(
                    archive_path=norm_member,
                    filename=safe_name,
                    ext=ext,
                    size_bytes=len(img_bytes),
                    data=img_bytes,
                    typst_supported=supported,
                    warning=img_warn,
                )
            )

    return data


def config_from_word_data(data: WordTemplateData) -> TemplateBuildConfig:
    """Erstellt eine sinnvolle Start-Konfiguration aus den extrahierten Word-Daten."""
    stem = sanitize_template_stem(data.source_path.stem, ensure_brief_prefix=True)
    first_supported_img = next((img for img in data.images if img.typst_supported), None)

    footer_cols = max(1, min(3, len(data.footer_columns))) if data.footer_columns else 1
    f1 = data.footer_columns[0] if len(data.footer_columns) >= 1 else ""
    f2 = data.footer_columns[1] if len(data.footer_columns) >= 2 else ""
    f3 = data.footer_columns[2] if len(data.footer_columns) >= 3 else ""

    return TemplateBuildConfig(
        layout_mode="din5008",
        template_stem=stem,
        paper_name=data.paper_name,
        page_width_mm=data.page_width_mm,
        page_height_mm=data.page_height_mm,
        margin_top_mm=data.margin_top_mm,
        margin_right_mm=data.margin_right_mm,
        margin_bottom_mm=max(data.margin_bottom_mm, 24.0),
        margin_left_mm=data.margin_left_mm,
        font_family=data.font_family or "Calibri",
        font_size_pt=data.font_size_pt,
        line_spacing=data.line_spacing,
        accent_color=data.accent_color,
        logo_image=first_supported_img,
        logo_width_mm=38.0,
        logo_position="info_column",
        header_text="\n".join(data.header_lines),
        footer_cols=footer_cols,
        footer_1=f1,
        footer_2=f2,
        footer_3=f3,
        fold_marks=True,
    )


# ---------------------------------------------------------------------------
# Typst-Generator, YAML-Skelett & Blindtext-Sicht-Test (UI-frei)
# ---------------------------------------------------------------------------


def _typst_str(text: str) -> str:
    """Escaped einen Python-String sicher als Typst-String-Literal."""
    s = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    s = (
        s.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{s}"'


def _font_tuple_literal(primary_font: str) -> str:
    """Erzeugt eine sichere Typst-Font-Fallback-Liste."""
    candidates = [primary_font.strip()] if primary_font and primary_font.strip() else []
    for fb in ("Libertinus Sans", "Calibri", "Arial", "Segoe UI Symbol"):
        if fb.lower() not in {c.lower() for c in candidates}:
            candidates.append(fb)
    return "(" + ", ".join(_typst_str(c) for c in candidates) + ")"


def _safe_accent_hex(hex_color: str) -> str:
    return normalize_hex_color(hex_color) or "#2C4A6E"


def _leading_em(line_spacing: float) -> str:
    # Typst par.leading ist der Zusatzabstand zwischen Zeilen (~0.55–0.85em)
    val = max(0.45, min(1.4, round((line_spacing - 1.0) + 0.50, 2)))
    return f"{val:.2f}em"


def generate_typst_template(cfg: TemplateBuildConfig) -> str:
    """Erzeugt eine saubere, kommentierte Typst-Briefvorlage für SchreibmaschinePY."""
    stem = sanitize_template_stem(cfg.template_stem, ensure_brief_prefix=False)
    accent = _safe_accent_hex(cfg.accent_color)
    fonts_lit = _font_tuple_literal(cfg.font_family)
    leading = _leading_em(cfg.line_spacing)

    logo_rel = ""
    if cfg.logo_image is not None and cfg.logo_image.typst_supported:
        logo_rel = f"{stem}_assets/{sanitize_asset_filename(cfg.logo_image.filename)}"

    footer_cols = max(1, min(3, int(cfg.footer_cols)))
    logo_w = max(10.0, min(120.0, float(cfg.logo_width_mm)))

    common_header = f"""// SchreibmaschinePY — Aus Word extrahierte Briefvorlage ({stem})
// Erzeugt vom Plugin "Word-Briefvorlagen-Extraktor" (Spec 015)

#let render_multiline(s) = {{
  if s == "" {{ [] }} else {{ s.split("\\n").join(linebreak()) }}
}}

#let accent_color = rgb({_typst_str(accent)})

#let sender_name = sys.inputs.at("sender_name", default: {_typst_str(cfg.sender_name)})
#let sender_address = sys.inputs.at("sender_address", default: {_typst_str(cfg.sender_address)})
#let sender_city = sys.inputs.at("sender_city", default: {_typst_str(cfg.sender_city)})
#let sender_country = sys.inputs.at("sender_country", default: "")
#let sender_contact = sys.inputs.at("sender_contact", default: {_typst_str(cfg.sender_contact)})

#let rec_name = sys.inputs.at("recipient_name", default: "")
#let rec_street = sys.inputs.at("recipient_street", default: "")
#let rec_city = sys.inputs.at("recipient_city", default: "")
#let rec_country = sys.inputs.at("recipient_country", default: "")
#let rec_fallback = sys.inputs.at("recipient", default: "")

#let subject = sys.inputs.at("subject", default: "Betreff")
#let letter_date = sys.inputs.at("date", default: datetime.today().display("[day].[month].[year]"))
#let reference = sys.inputs.at("reference", default: "")
#let default_logo = {_typst_str(logo_rel)}
#let input_logo = sys.inputs.at("logo", default: "")
#let logo_file = if input_logo != "" {{ input_logo }} else {{ default_logo }}

#let header_text = sys.inputs.at("header_text", default: {_typst_str(cfg.header_text)})
#let footer_cols = int(sys.inputs.at("footer_cols", default: "{footer_cols}"))
#let footer_1 = sys.inputs.at("footer_1", default: sys.inputs.at("footer", default: {_typst_str(cfg.footer_1)}))
#let footer_2 = sys.inputs.at("footer_2", default: {_typst_str(cfg.footer_2)})
#let footer_3 = sys.inputs.at("footer_3", default: {_typst_str(cfg.footer_3)})

#let font_size = float(sys.inputs.at("font_size", default: "{cfg.font_size_pt:g}")) * 1pt
#let doc_lang = sys.inputs.at("lang", default: "de")
#let show_marks = sys.inputs.at("fold_marks", default: "{"true" if cfg.fold_marks else "false"}") == "true"

#let sender_line = (sender_name, sender_address, sender_city, sender_country).filter(s => s != "").join(" · ")

#import "table_style.typ": apply-table-style
#show: apply-table-style
#import "image_style.typ": apply-image-style, no-frame
#show: doc => apply-image-style(doc, default_frame: true)
"""

    if cfg.layout_mode == "free":
        if cfg.paper_name in ("a4", "a5", "us-letter"):
            paper_block = f'  paper: {_typst_str(cfg.paper_name)},'
        else:
            paper_block = (
                f"  width: {cfg.page_width_mm:.1f}mm,\n"
                f"  height: {cfg.page_height_mm:.1f}mm,"
            )

        logo_align = "right" if cfg.logo_position == "header_right" else "left"
        header_block = f"""  header: context {{
    let page_num = counter(page).get().first()
    if page_num == 1 {{
      set text(size: 8.5pt, fill: luma(70))
      grid(
        columns: (1fr, auto),
        align: (left + bottom, right + bottom),
        if {"logo_file != \"\"" if logo_align == "left" else "false"} {{
          no-frame(image(logo_file, width: {logo_w:.1f}mm, fit: "contain"))
        }} else {{
          render_multiline(header_text)
        }},
        if {"logo_file != \"\"" if logo_align == "right" else "false"} {{
          no-frame(image(logo_file, width: {logo_w:.1f}mm, fit: "contain"))
        }} else if {"logo_file != \"\"" if logo_align == "left" else "false"} {{
          render_multiline(header_text)
        }} else {{
          []
        }},
      )
      v(2pt)
      line(length: 100%, stroke: 0.7pt + accent_color)
    }}
  }},"""

        body = f"""
#set page(
{paper_block}
  margin: (
    left: {cfg.margin_left_mm:.1f}mm,
    right: {cfg.margin_right_mm:.1f}mm,
    top: {max(cfg.margin_top_mm, 18.0):.1f}mm,
    bottom: {max(cfg.margin_bottom_mm, 22.0):.1f}mm,
  ),
{header_block}
  footer: context {{
    let page_num = counter(page).get().first()
    let page_total = counter(page).final().first()
    set text(size: 7.5pt, fill: luma(90))
    line(length: 100%, stroke: 0.5pt + accent_color)
    v(2.5pt)
    if footer_cols == 3 [
      #grid(columns: (1fr, 1fr, 1fr), column-gutter: 6mm, render_multiline(footer_1), render_multiline(footer_2), render_multiline(footer_3))
    ] else if footer_cols == 2 [
      #grid(columns: (1fr, 1fr), column-gutter: 8mm, render_multiline(footer_1), render_multiline(footer_2))
    ] else [
      #grid(
        columns: (1fr, auto),
        align: (left, right),
        render_multiline(footer_1),
        if page_total > 1 [Seite #page_num von #page_total] else [],
      )
    ]
  }},
)

#set text(
  font: {fonts_lit},
  size: font_size,
  lang: doc_lang,
  hyphenate: true,
)
#set par(justify: false, leading: {leading})
#show heading: set text(fill: accent_color)

// --- Empfänger & Datum ---
#grid(
  columns: (1fr, auto),
  align: (left + top, right + top),
  [
    #if sender_line != "" [
      #text(size: 7pt, fill: luma(90), underline(offset: 2pt, sender_line))
      #v(3mm)
    ]
    #set text(size: 10pt)
    #if rec_name != "" or rec_street != "" or rec_city != "" [
      #if rec_name != "" [#rec_name \\ ]
      #if rec_street != "" [#rec_street \\ ]
      #if rec_city != "" [#rec_city \\ ]
      #if rec_country != "" [#upper(rec_country)]
    ] else [
      #render_multiline(rec_fallback)
    ]
  ],
  [
    #set text(size: 9pt, fill: luma(70))
    #if reference != "" [*Zeichen:* #reference \\ ]
    #letter_date
  ],
)

#v(8mm)

// --- Betreffzeile ---
#if subject != "" {{
  text(size: 11.5pt, weight: "bold", fill: accent_color, subject)
  v(6mm)
}}

// --- Brieftext aus Djot ---
#include "content.typ"
"""
        return common_header + body

    # Standard-Modus: DIN 5008 Form B (kompatibel zu brief_geschaeftlich.typ)
    logo_in_info = cfg.logo_position == "info_column"
    logo_in_header_left = cfg.logo_position == "header_left"
    logo_in_header_right = cfg.logo_position == "header_right"

    top_header_snippet = ""
    if logo_in_header_left or logo_in_header_right:
        h_align = "top + left" if logo_in_header_left else "top + right"
        h_dx = "25mm" if logo_in_header_left else "-12mm"
        top_header_snippet = f"""
    // Briefkopf-Logo (Seite 1)
    if page_num == 1 and logo_file != "" {{
      place(
        {h_align},
        dx: {h_dx},
        dy: 10mm,
        no-frame(image(logo_file, width: {logo_w:.1f}mm, fit: "contain")),
      )
    }}
"""

    info_logo_snippet = ""
    if logo_in_info:
        info_logo_snippet = f"""          #if logo_file != "" {{
            no-frame(image(logo_file, width: {min(logo_w, 39.0):.1f}mm, fit: "contain"))
            v(5mm)
          }}
"""

    body_din = f"""
#set page(
  paper: "a4",
  // DIN 5008 Form B: linker Rand 25 mm, rechter Rand reserviert Platz für die Info-Spalte
  margin: (left: 25mm, right: 65mm, top: 20mm, bottom: 32mm),
  background: context {{
    let page_num = counter(page).get().first()

    // Falz- und Lochmarken (nur Seite 1)
    if show_marks and page_num == 1 {{
      place(top + left, dx: 4mm, dy: 105mm, line(length: 4mm, stroke: 0.4pt + luma(120)))
      place(top + left, dx: 4mm, dy: 148.5mm, line(length: 6mm, stroke: 0.5pt + luma(100)))
      place(top + left, dx: 4mm, dy: 210mm, line(length: 4mm, stroke: 0.4pt + luma(120)))
    }}
{top_header_snippet}
    // Optionale Kopfzeile oben links (Seite 1)
    if page_num == 1 and header_text != "" {{
      place(
        top + left,
        dx: 25mm,
        dy: {"28mm" if logo_in_header_left else "12mm"},
        box(width: 115mm)[
          #set text(size: 8pt, fill: accent_color)
          #render_multiline(header_text)
        ],
      )
    }}

    // Durchgehende rechte Info-Spalte (DIN 5008 Form B)
    place(
      top + right,
      dx: -12mm,
      dy: {"34mm" if logo_in_header_right else "15mm"},
      box(
        width: 46mm,
        height: {"228mm" if logo_in_header_right else "247mm"},
        inset: (left: 5mm, top: 2mm, right: 2mm, bottom: 2mm),
        stroke: (left: 0.8pt + accent_color),
      )[
        #set text(size: 8.5pt, fill: luma(60))
        #set par(leading: 0.55em)
        #if page_num == 1 [
{info_logo_snippet}          #text(size: 10pt, weight: "bold", fill: accent_color, sender_name) \\
          #if sender_address != "" [#sender_address \\ ]
          #if sender_city != "" [#sender_city \\ ]
          #if sender_country != "" [#sender_country \\ ]
          #v(5mm)
          #if sender_contact != "" [
            *Kontakt* \\
            #render_multiline(sender_contact)
            #v(5mm)
          ]
          #if reference != "" [
            *Geschäftszeichen* \\
            #reference
            #v(5mm)
          ]
          *Datum* \\
          #letter_date
        ] else [
          #text(size: 8pt, fill: luma(110))[
            #sender_name \\
            #letter_date
          ]
        ]
      ]
    )
  }},
  footer: context {{
    let page_num = counter(page).get().first()
    let page_total = counter(page).final().first()
    set text(size: 7.5pt, fill: luma(95))
    pad(right: -53mm)[
      #line(length: 100%, stroke: 0.5pt + accent_color)
      #v(2.5pt)
      #if footer_cols == 3 [
        #grid(columns: (1fr, 1fr, 1fr), column-gutter: 6mm, render_multiline(footer_1), render_multiline(footer_2), render_multiline(footer_3))
      ] else if footer_cols == 2 [
        #grid(columns: (1fr, 1fr), column-gutter: 8mm, render_multiline(footer_1), render_multiline(footer_2))
      ] else [
        #grid(
          columns: (1fr, auto),
          align: (left, right),
          render_multiline(footer_1),
          if page_total > 1 [Seite #page_num von #page_total] else [],
        )
      ]
    ]
  }},
)

#set text(
  font: {fonts_lit},
  size: font_size,
  lang: doc_lang,
  hyphenate: true,
)
#set par(justify: false, leading: {leading})
#show heading: set text(fill: accent_color)

// --- Adressfeld (DIN 5008 Form B: ab 45 mm von oben) ---
#v(22mm)
#block(height: 42mm, width: 85mm)[
  #text(size: 7pt, fill: luma(90), underline(offset: 2pt, sender_line))
  #v(4mm)
  #set text(size: 10pt)
  #if rec_name != "" or rec_street != "" or rec_city != "" [
    #if rec_name != "" [#rec_name \\ ]
    #if rec_street != "" [#rec_street \\ ]
    #if rec_city != "" [#rec_city \\ ]
    #if rec_country != "" [#upper(rec_country)]
  ] else [
    #render_multiline(rec_fallback)
  ]
]

#v(8mm)

// --- Betreffzeile ---
#if subject != "" {{
  text(size: 11pt, weight: "bold", fill: accent_color, subject)
  v(7mm)
}}

// --- Brieftext aus Djot ---
#include "content.typ"
"""
    return common_header + body_din


def generate_abteilung_yaml(cfg: TemplateBuildConfig) -> str:
    """Erzeugt ein kommentiertes abteilung.yaml-Grundgerüst passend zur Vorlage."""
    stem = sanitize_template_stem(cfg.template_stem, ensure_brief_prefix=False)
    logo_rel = ""
    if cfg.logo_image is not None and cfg.logo_image.typst_supported:
        logo_rel = f"{stem}_assets/{sanitize_asset_filename(cfg.logo_image.filename)}"

    payload = {
        "vorlage": f"{stem}.typ",
        "layout_modus": cfg.layout_mode,
        "absender": {
            "name": cfg.sender_name,
            "strasse": cfg.sender_address,
            "ort": cfg.sender_city,
            "kontakt": cfg.sender_contact,
        },
        "design": {
            "schriftart": cfg.font_family,
            "schriftgroesse_pt": cfg.font_size_pt,
            "akzentfarbe": _safe_accent_hex(cfg.accent_color),
            "logo": logo_rel,
            "falzmarken": cfg.fold_marks,
        },
        "kopfzeile": cfg.header_text,
        "fusszeile": {
            "spalten": max(1, min(3, int(cfg.footer_cols))),
            "spalte_1": cfg.footer_1,
            "spalte_2": cfg.footer_2,
            "spalte_3": cfg.footer_3,
        },
    }
    header_comment = (
        "# SchreibmaschinePY — Abteilungs- und Briefvorgaben (aus Word-Vorlage extrahiert)\n"
        "# Kann als Referenz oder Projektvorgabe neben der Typst-Vorlage gepflegt werden.\n"
    )
    return header_comment + yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )


def save_extracted_template(
    cfg: TemplateBuildConfig,
    output_dir: str | Path,
    *,
    write_abteilung_yaml: bool = False,
) -> tuple[Path, Path | None, Path | None]:
    """Speichert .typ-Vorlage, optionales Logo (<stem>_assets/) und optional abteilung.yaml."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    stem = sanitize_template_stem(cfg.template_stem, ensure_brief_prefix=False)
    cfg_copy = TemplateBuildConfig(**cfg.__dict__)
    cfg_copy.template_stem = stem

    typ_path = out_dir / f"{stem}.typ"
    typ_content = generate_typst_template(cfg_copy)
    typ_path.write_text(typ_content, encoding="utf-8")

    saved_logo: Path | None = None
    if cfg_copy.logo_image is not None and cfg_copy.logo_image.typst_supported:
        assets_dir = out_dir / f"{stem}_assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        logo_name = sanitize_asset_filename(cfg_copy.logo_image.filename)
        saved_logo = assets_dir / logo_name
        saved_logo.write_bytes(cfg_copy.logo_image.data)

    saved_yaml: Path | None = None
    if write_abteilung_yaml:
        saved_yaml = out_dir / "abteilung.yaml"
        saved_yaml.write_text(generate_abteilung_yaml(cfg_copy), encoding="utf-8")

    return typ_path, saved_logo, saved_yaml


_BLINDTEXT_CONTENT_TYP = """Sehr geehrte Damen und Herren,

dies ist eine automatisch erzeugte Sichtprobe Ihrer aus Word extrahierten Briefvorlage. \
Prüfen Sie in dieser PDF-Vorschau insbesondere den Stand des Adressfelds, die Position \
Ihres Logos, die Hausfarbe sowie die Spaltenaufteilung der Fußzeile.

Alle Texte, Empfängerangaben, das Datum und das Geschäftszeichen werden im täglichen Betrieb \
automatisch aus dem YAML-Frontmatter und dem Brief-Export-Dialog von SchreibmaschinePY gefüllt:

- Saubere Typografie und automatische deutsche Silbentrennung
- Falz- und Lochmarken nach DIN 5008 Form B (optional abschaltbar)
- Klare Trennung zwischen Brieftext (Djot) und Gestaltung (Typst)

Mit freundlichen Grüßen

Max Mustermann
"""


def render_blindtext_preview_pdf(
    cfg: TemplateBuildConfig,
    output_pdf: str | Path,
    *,
    render_fn: Callable[..., object] | None = None,
) -> Path:
    """Kompiliert die konfigurierte Vorlage mit deutschem Blindtext als Sichtprobe."""
    if render_fn is None:
        from core.typst_runner import render_typst as render_fn

    out_pdf = Path(output_pdf)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="schreibmaschine_word_preview_") as tmp_str:
        tmp_dir = Path(tmp_str)
        typ_path, _, _ = save_extracted_template(cfg, tmp_dir, write_abteilung_yaml=False)

        # Gemeinsame Hilfsmodule (*_style.typ) bereitstellen
        if TEMPLATES_DIR.exists():
            for style_file in TEMPLATES_DIR.glob("*_style.typ"):
                shutil.copy2(style_file, tmp_dir / style_file.name)

        (tmp_dir / "content.typ").write_text(_BLINDTEXT_CONTENT_TYP, encoding="utf-8")

        preview_inputs = {
            "recipient_name": "Erika Musterfrau",
            "recipient_street": "Beispielallee 42",
            "recipient_city": "10115 Berlin",
            "subject": "Sichtprobe der extrahierten Briefvorlage",
            "reference": "AZ 2026-015/WM",
            "lang": "de",
        }
        render_fn(
            template=typ_path,
            output_pdf=out_pdf,
            inputs=preview_inputs,
            root_dir=tmp_dir,
            cwd=tmp_dir,
        )

    return out_pdf


# ---------------------------------------------------------------------------
# PySide6 3-Schritt-Assistent
# ---------------------------------------------------------------------------


class WordTemplateExtractorDialog(QDialog):
    """3-Schritt-Dialog zum Extrahieren einer Word-Vorlage (.dotx/.docx) nach Typst."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None):
        super().__init__(parent or ctx.window)
        self.ctx = ctx
        self._word_data: WordTemplateData | None = None
        self._accent_color: str = "#2C4A6E"
        self._images: list[ExtractedImage] = []
        self._updating_ui = False

        self.setWindowTitle("Word-Briefvorlagen-Extraktor (.dotx/.docx → Typst)")
        self.resize(920, 720)
        self._build_ui()
        self._apply_theme()

    def _apply_theme(self) -> None:
        t = self.ctx.theme
        if t is None:
            return
        btn_bg = getattr(t, "button_bg", t.sidebar_bg)
        inp_bg = getattr(t, "input_bg", t.paper_bg)
        inp_fg = getattr(t, "input_fg", t.fg)
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {t.sidebar_bg};
                color: {t.toolbar_fg};
            }}
            QGroupBox {{
                border: 1px solid {t.accent};
                border-radius: 6px;
                margin-top: 10px;
                padding: 10px 8px 8px 8px;
                font-weight: bold;
                color: {t.toolbar_fg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }}
            QLabel {{
                color: {t.toolbar_fg};
            }}
            QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget {{
                background: {inp_bg};
                color: {inp_fg};
                border: 1px solid {t.accent};
                border-radius: 4px;
                padding: 4px 6px;
            }}
            QPushButton {{
                background: {btn_bg};
                color: {t.toolbar_fg};
                border: 1px solid {t.accent};
                border-radius: 4px;
                padding: 6px 12px;
            }}
            QPushButton:hover {{
                background: {t.accent};
                color: #FFFFFF;
            }}
            QPushButton:disabled {{
                opacity: 0.5;
            }}
            QTabWidget::pane {{
                border: 1px solid {t.accent};
                border-radius: 4px;
                background: {t.sidebar_bg};
            }}
            QTabBar::tab {{
                background: {btn_bg};
                color: {t.toolbar_fg};
                border: 1px solid {t.accent};
                padding: 6px 12px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 2px;
            }}
            QTabBar::tab:selected {{
                background: {t.accent};
                color: #FFFFFF;
            }}
            """
        )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # --- Schritt 1: Quelle laden ---
        grp_src = QGroupBox("Schritt 1 — Word-Vorlage (.dotx / .docx) laden")
        src_lay = QVBoxLayout(grp_src)

        row_file = QHBoxLayout()
        self.ed_source = QLineEdit()
        self.ed_source.setPlaceholderText("Pfad zu einer Word-Briefvorlage (.dotx oder .docx)…")
        self.ed_source.setReadOnly(True)
        btn_browse = QPushButton("Word-Datei wählen…")
        btn_browse.clicked.connect(self._browse_source)
        row_file.addWidget(self.ed_source, 1)
        row_file.addWidget(btn_browse)
        src_lay.addLayout(row_file)

        self.lbl_summary = QLabel(
            "Noch keine Vorlage geladen. Es werden ausschließlich Strukturdaten per Python-Stdlib "
            "ausgelesen — schwebende Textfelder erscheinen als kopierbare Textvorschau."
        )
        self.lbl_summary.setWordWrap(True)
        src_lay.addWidget(self.lbl_summary)

        self.lbl_warnings = QLabel("")
        self.lbl_warnings.setWordWrap(True)
        self.lbl_warnings.setVisible(False)
        src_lay.addWidget(self.lbl_warnings)
        root.addWidget(grp_src)

        # --- Schritt 2: Prüfen, Anpassen & Layout wählen ---
        grp_edit = QGroupBox("Schritt 2 — Extrahierte Werte prüfen, anpassen & Basis-Layout wählen")
        edit_lay = QVBoxLayout(grp_edit)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_design_tab(), "Layout & Design")
        self.tabs.addTab(self._build_header_footer_tab(), "Kopf-, Fußzeile & Textfelder")
        self.tabs.addTab(self._build_preview_tab(), "Typst-Vorschau")
        edit_lay.addWidget(self.tabs)
        root.addWidget(grp_edit, 1)

        # --- Schritt 3: Speichern & Sicht-Test ---
        grp_out = QGroupBox("Schritt 3 — Vorlage speichern & mit Blindtext testen")
        out_lay = QVBoxLayout(grp_out)

        row_dir = QHBoxLayout()
        row_dir.addWidget(QLabel("Zielordner:"))
        self.ed_outdir = QLineEdit(str(get_user_typst_templates_dir()))
        btn_outdir = QPushButton("Ordner…")
        btn_outdir.clicked.connect(self._browse_outdir)
        row_dir.addWidget(self.ed_outdir, 1)
        row_dir.addWidget(btn_outdir)
        out_lay.addLayout(row_dir)

        row_actions = QHBoxLayout()
        self.chk_abteilung_yaml = QCheckBox("Begleitende abteilung.yaml mit Vorgaben erzeugen")
        self.chk_abteilung_yaml.setChecked(False)
        row_actions.addWidget(self.chk_abteilung_yaml)
        row_actions.addStretch(1)

        self.btn_test_pdf = QPushButton("Test-PDF mit Blindtext erstellen")
        self.btn_test_pdf.clicked.connect(self._on_test_pdf)
        self.btn_save = QPushButton("Vorlage speichern")
        self.btn_save.clicked.connect(self._on_save)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)

        row_actions.addWidget(self.btn_test_pdf)
        row_actions.addWidget(self.btn_save)
        row_actions.addWidget(btn_close)
        out_lay.addLayout(row_actions)

        root.addWidget(grp_out)
        self._refresh_typst_preview()

    def _build_design_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        grid = QGridLayout(container)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        # Linke Spalte: Basis-Layout, Name, Maße
        left_form = QFormLayout()

        layout_row = QHBoxLayout()
        self.rb_din5008 = QRadioButton("DIN 5008 Form B (Empfohlen)")
        self.rb_free = QRadioButton("Freies Layout (Word-Maße)")
        self.rb_din5008.setChecked(True)
        self.rb_din5008.toggled.connect(self._on_config_changed)
        layout_row.addWidget(self.rb_din5008)
        layout_row.addWidget(self.rb_free)
        left_form.addRow("Basis-Layout:", layout_row)

        self.ed_stem = QLineEdit("brief_vorlage")
        self.ed_stem.setToolTip("Dateiname ohne .typ — Prefix 'brief_' erscheint direkt im Brief-Export.")
        self.ed_stem.textChanged.connect(self._on_config_changed)
        left_form.addRow("Vorlagenname:", self.ed_stem)

        self.cmb_paper = QComboBox()
        self.cmb_paper.addItem("DIN A4 (210 × 297 mm)", "a4")
        self.cmb_paper.addItem("DIN A5 (148 × 210 mm)", "a5")
        self.cmb_paper.addItem("US Letter (215,9 × 279,4 mm)", "us-letter")
        self.cmb_paper.addItem("Benutzerdefiniert (aus Word)", "custom")
        self.cmb_paper.currentIndexChanged.connect(self._on_config_changed)
        left_form.addRow("Papierformat:", self.cmb_paper)

        margins_row = QHBoxLayout()
        self.spn_left = self._make_mm_spin(25.0)
        self.spn_right = self._make_mm_spin(20.0)
        self.spn_top = self._make_mm_spin(20.0)
        self.spn_bottom = self._make_mm_spin(30.0)
        for lbl, spn in (
            ("L:", self.spn_left),
            ("R:", self.spn_right),
            ("O:", self.spn_top),
            ("U:", self.spn_bottom),
        ):
            margins_row.addWidget(QLabel(lbl))
            margins_row.addWidget(spn)
        left_form.addRow("Ränder (mm):", margins_row)

        self.ed_font = QLineEdit("Calibri")
        self.ed_font.textChanged.connect(self._on_config_changed)
        left_form.addRow("Schriftfamilie:", self.ed_font)

        typo_row = QHBoxLayout()
        self.spn_font_size = QDoubleSpinBox()
        self.spn_font_size.setRange(7.0, 18.0)
        self.spn_font_size.setSingleStep(0.5)
        self.spn_font_size.setSuffix(" pt")
        self.spn_font_size.setValue(10.5)
        self.spn_font_size.valueChanged.connect(self._on_config_changed)

        self.spn_spacing = QDoubleSpinBox()
        self.spn_spacing.setRange(1.0, 2.0)
        self.spn_spacing.setSingleStep(0.05)
        self.spn_spacing.setValue(1.15)
        self.spn_spacing.valueChanged.connect(self._on_config_changed)

        typo_row.addWidget(QLabel("Größe:"))
        typo_row.addWidget(self.spn_font_size)
        typo_row.addWidget(QLabel("Zeilenabst.:"))
        typo_row.addWidget(self.spn_spacing)
        left_form.addRow("Typografie:", typo_row)

        color_row = QHBoxLayout()
        self.ed_color = QLineEdit(self._accent_color)
        self.ed_color.setMaximumWidth(95)
        self.ed_color.textChanged.connect(self._on_color_text_changed)
        self.btn_color = QPushButton("Farbe wählen…")
        self.btn_color.clicked.connect(self._pick_accent_color)
        self.cmb_word_colors = QComboBox()
        self.cmb_word_colors.addItem("— Erkannte Word-Farben —", "")
        self.cmb_word_colors.currentIndexChanged.connect(self._on_word_color_picked)
        color_row.addWidget(self.ed_color)
        color_row.addWidget(self.btn_color)
        color_row.addWidget(self.cmb_word_colors, 1)
        left_form.addRow("Akzentfarbe:", color_row)

        self.chk_fold_marks = QCheckBox("Falz- und Lochmarken anzeigen (DIN 5008)")
        self.chk_fold_marks.setChecked(True)
        self.chk_fold_marks.toggled.connect(self._on_config_changed)
        left_form.addRow("", self.chk_fold_marks)

        grid.addLayout(left_form, 0, 0)

        # Rechte Spalte: Logo & Absender-Vorgaben
        right_form = QFormLayout()

        self.cmb_logo = QComboBox()
        self.cmb_logo.addItem("— Kein Logo einbetten —", -1)
        self.cmb_logo.currentIndexChanged.connect(self._on_logo_changed)
        right_form.addRow("Briefkopf-Logo:", self.cmb_logo)

        logo_opts = QHBoxLayout()
        self.spn_logo_width = QDoubleSpinBox()
        self.spn_logo_width.setRange(12.0, 90.0)
        self.spn_logo_width.setSuffix(" mm")
        self.spn_logo_width.setValue(38.0)
        self.spn_logo_width.valueChanged.connect(self._on_config_changed)

        self.cmb_logo_pos = QComboBox()
        self.cmb_logo_pos.addItem("Rechte Info-Spalte", "info_column")
        self.cmb_logo_pos.addItem("Kopfzeile links", "header_left")
        self.cmb_logo_pos.addItem("Kopfzeile rechts", "header_right")
        self.cmb_logo_pos.currentIndexChanged.connect(self._on_config_changed)

        logo_opts.addWidget(QLabel("Breite:"))
        logo_opts.addWidget(self.spn_logo_width)
        logo_opts.addWidget(self.cmb_logo_pos, 1)
        right_form.addRow("Logo-Optionen:", logo_opts)

        self.lbl_logo_preview = QLabel("Keine Logo-Vorschau")
        self.lbl_logo_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_logo_preview.setMinimumHeight(74)
        self.lbl_logo_preview.setMaximumHeight(96)
        self.lbl_logo_preview.setFrameShape(QFrame.Shape.StyledPanel)
        right_form.addRow("Vorschau:", self.lbl_logo_preview)

        self.ed_sender_name = QLineEdit("Musterorganisation")
        self.ed_sender_name.textChanged.connect(self._on_config_changed)
        right_form.addRow("Absender (Default):", self.ed_sender_name)

        self.ed_sender_addr = QLineEdit("Musterstraße 1")
        self.ed_sender_addr.textChanged.connect(self._on_config_changed)
        right_form.addRow("Straße:", self.ed_sender_addr)

        self.ed_sender_city = QLineEdit("06844 Dessau-Roßlau")
        self.ed_sender_city.textChanged.connect(self._on_config_changed)
        right_form.addRow("PLZ / Ort:", self.ed_sender_city)

        grid.addLayout(right_form, 0, 1)
        scroll.setWidget(container)
        return scroll

    def _build_header_footer_tab(self) -> QWidget:
        widget = QWidget()
        lay = QVBoxLayout(widget)

        # Kopfzeile
        lay.addWidget(QLabel("Kopfzeilentext (optional, mehrzeilig):"))
        self.ed_header = QPlainTextEdit()
        self.ed_header.setMaximumHeight(64)
        self.ed_header.textChanged.connect(self._on_config_changed)
        lay.addWidget(self.ed_header)

        # Fußzeile (1–3 Spalten)
        row_fc = QHBoxLayout()
        row_fc.addWidget(QLabel("Fußzeilen-Spalten:"))
        self.spn_footer_cols = QSpinBox()
        self.spn_footer_cols.setRange(1, 3)
        self.spn_footer_cols.setValue(1)
        self.spn_footer_cols.valueChanged.connect(self._on_footer_cols_changed)
        row_fc.addWidget(self.spn_footer_cols)
        row_fc.addStretch(1)
        lay.addLayout(row_fc)

        cols_row = QHBoxLayout()
        self.ed_footer_1 = QPlainTextEdit()
        self.ed_footer_2 = QPlainTextEdit()
        self.ed_footer_3 = QPlainTextEdit()
        for idx, ed in enumerate((self.ed_footer_1, self.ed_footer_2, self.ed_footer_3), start=1):
            ed.setPlaceholderText(f"Fußzeile Spalte {idx}…")
            ed.setMaximumHeight(95)
            ed.textChanged.connect(self._on_config_changed)
            cols_row.addWidget(ed)
        lay.addLayout(cols_row)
        self._update_footer_col_visibility()

        # Extrahierte Textfelder (w:txbxContent)
        tb_row = QHBoxLayout()
        tb_row.addWidget(QLabel("Extrahierte schwebende Textfelder (<w:txbxContent>) — zum Kopieren:"))
        tb_row.addStretch(1)
        btn_copy_tb = QPushButton("Ausgewähltes Textfeld kopieren")
        btn_copy_tb.clicked.connect(self._copy_selected_textbox)
        tb_row.addWidget(btn_copy_tb)
        lay.addLayout(tb_row)

        self.list_textboxes = QListWidget()
        self.list_textboxes.setMinimumHeight(110)
        lay.addWidget(self.list_textboxes, 1)

        return widget

    def _build_preview_tab(self) -> QWidget:
        widget = QWidget()
        lay = QVBoxLayout(widget)

        top = QHBoxLayout()
        top.addWidget(QLabel("Generierter Typst-Quellcode (Live-Vorschau):"))
        top.addStretch(1)
        btn_copy_code = QPushButton("Typst-Code kopieren")
        btn_copy_code.clicked.connect(self._copy_typst_code)
        top.addWidget(btn_copy_code)
        lay.addLayout(top)

        self.ed_preview = QPlainTextEdit()
        self.ed_preview.setReadOnly(True)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPointSize(9)
        self.ed_preview.setFont(mono)
        lay.addWidget(self.ed_preview, 1)
        return widget

    def _make_mm_spin(self, default_val: float) -> QDoubleSpinBox:
        spn = QDoubleSpinBox()
        spn.setRange(5.0, 80.0)
        spn.setSingleStep(1.0)
        spn.setDecimals(1)
        spn.setValue(default_val)
        spn.valueChanged.connect(self._on_config_changed)
        return spn

    def _browse_source(self) -> None:
        start_dir = str(Path.home())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Word-Briefvorlage wählen",
            start_dir,
            "Word-Vorlagen & Dokumente (*.dotx *.docx);;Alle Dateien (*)",
        )
        if file_path:
            self.load_word_file(Path(file_path))

    def load_word_file(self, path: Path) -> bool:
        """Lädt und analysiert eine .dotx/.docx-Datei und befüllt die Felder."""
        try:
            data = extract_word_template(path)
        except WordExtractError as exc:
            QMessageBox.warning(self, "Word-Vorlage nicht lesbar", str(exc))
            return False
        except Exception as exc:
            QMessageBox.critical(self, "Fehler beim Analysieren", str(exc))
            return False

        self._word_data = data
        self._images = list(data.images)
        cfg = config_from_word_data(data)

        self._updating_ui = True
        try:
            self.ed_source.setText(str(path))
            self.ed_stem.setText(cfg.template_stem)

            paper_idx = self.cmb_paper.findData(cfg.paper_name)
            if paper_idx >= 0:
                self.cmb_paper.setCurrentIndex(paper_idx)

            self.spn_left.setValue(max(5.0, min(80.0, cfg.margin_left_mm)))
            self.spn_right.setValue(max(5.0, min(80.0, cfg.margin_right_mm)))
            self.spn_top.setValue(max(5.0, min(80.0, cfg.margin_top_mm)))
            self.spn_bottom.setValue(max(5.0, min(80.0, cfg.margin_bottom_mm)))

            self.ed_font.setText(cfg.font_family)
            self.spn_font_size.setValue(max(7.0, min(18.0, cfg.font_size_pt)))
            self.spn_spacing.setValue(max(1.0, min(2.0, cfg.line_spacing)))

            self._accent_color = cfg.accent_color
            self.ed_color.setText(cfg.accent_color)

            self.cmb_word_colors.clear()
            self.cmb_word_colors.addItem("— Erkannte Word-Farben —", "")
            for col in data.detected_colors:
                self.cmb_word_colors.addItem(col, col)

            self.cmb_logo.clear()
            self.cmb_logo.addItem("— Kein Logo einbetten —", -1)
            selected_logo_combo_idx = 0
            for idx, img in enumerate(self._images):
                kb = max(1, round(img.size_bytes / 1024))
                suffix = "" if img.typst_supported else " [nicht direkt Typst-fähig]"
                self.cmb_logo.addItem(f"{img.filename} ({kb} KB){suffix}", idx)
                if selected_logo_combo_idx == 0 and img.typst_supported:
                    selected_logo_combo_idx = self.cmb_logo.count() - 1
            self.cmb_logo.setCurrentIndex(selected_logo_combo_idx)

            self.ed_header.setPlainText(cfg.header_text)
            self.spn_footer_cols.setValue(cfg.footer_cols)
            self.ed_footer_1.setPlainText(cfg.footer_1)
            self.ed_footer_2.setPlainText(cfg.footer_2)
            self.ed_footer_3.setPlainText(cfg.footer_3)

            self.list_textboxes.clear()
            if data.textboxes:
                for idx, tb in enumerate(data.textboxes, start=1):
                    item = QListWidgetItem(f"[Textfeld {idx}] {tb}")
                    item.setData(Qt.ItemDataRole.UserRole, tb)
                    self.list_textboxes.addItem(item)
            else:
                item = QListWidgetItem("(Keine schwebenden Textfelder gefunden)")
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_textboxes.addItem(item)

            # Zusammenfassung & Warnungen
            supported_logos = sum(1 for i in data.images if i.typst_supported)
            self.lbl_summary.setText(
                f"Analysiert: {path.name} — "
                f"{data.page_width_mm:.0f} × {data.page_height_mm:.0f} mm ({data.paper_name.upper()}), "
                f"Ränder L/R/O/U: {data.margin_left_mm:.1f}/{data.margin_right_mm:.1f}/"
                f"{data.margin_top_mm:.1f}/{data.margin_bottom_mm:.1f} mm · "
                f"Schrift: {data.font_family} {data.font_size_pt:g} pt · "
                f"Logos: {supported_logos}/{len(data.images)} nutzbar · "
                f"Fußzeilenspalten: {len(data.footer_columns)} · "
                f"Textfelder: {len(data.textboxes)}"
            )
            if data.warnings:
                self.lbl_warnings.setText("Hinweise:\n• " + "\n• ".join(data.warnings))
                self.lbl_warnings.setVisible(True)
            else:
                self.lbl_warnings.clear()
                self.lbl_warnings.setVisible(False)
        finally:
            self._updating_ui = False

        self._update_footer_col_visibility()
        self._update_logo_preview()
        self._refresh_typst_preview()
        return True

    def build_config(self) -> TemplateBuildConfig:
        """Liest die aktuelle UI-Konfiguration als TemplateBuildConfig aus."""
        img_idx = self.cmb_logo.currentData()
        chosen_img: ExtractedImage | None = None
        if isinstance(img_idx, int) and 0 <= img_idx < len(self._images):
            cand = self._images[img_idx]
            if cand.typst_supported:
                chosen_img = cand

        paper_name = str(self.cmb_paper.currentData() or "a4")
        pw = self._word_data.page_width_mm if self._word_data else 210.0
        ph = self._word_data.page_height_mm if self._word_data else 297.0

        return TemplateBuildConfig(
            layout_mode="din5008" if self.rb_din5008.isChecked() else "free",
            template_stem=sanitize_template_stem(self.ed_stem.text(), ensure_brief_prefix=False),
            paper_name=paper_name,
            page_width_mm=pw,
            page_height_mm=ph,
            margin_top_mm=self.spn_top.value(),
            margin_right_mm=self.spn_right.value(),
            margin_bottom_mm=self.spn_bottom.value(),
            margin_left_mm=self.spn_left.value(),
            font_family=self.ed_font.text().strip() or "Calibri",
            font_size_pt=self.spn_font_size.value(),
            line_spacing=self.spn_spacing.value(),
            accent_color=_safe_accent_hex(self.ed_color.text()),
            logo_image=chosen_img,
            logo_width_mm=self.spn_logo_width.value(),
            logo_position=str(self.cmb_logo_pos.currentData() or "info_column"),
            header_text=self.ed_header.toPlainText().strip(),
            footer_cols=self.spn_footer_cols.value(),
            footer_1=self.ed_footer_1.toPlainText().strip(),
            footer_2=self.ed_footer_2.toPlainText().strip(),
            footer_3=self.ed_footer_3.toPlainText().strip(),
            sender_name=self.ed_sender_name.text().strip() or "Musterorganisation",
            sender_address=self.ed_sender_addr.text().strip(),
            sender_city=self.ed_sender_city.text().strip(),
            fold_marks=self.chk_fold_marks.isChecked(),
        )

    def _on_config_changed(self) -> None:
        if not self._updating_ui:
            self._refresh_typst_preview()

    def _on_color_text_changed(self, text: str) -> None:
        norm = normalize_hex_color(text)
        if norm:
            self._accent_color = norm
        if not self._updating_ui:
            self._refresh_typst_preview()

    def _pick_accent_color(self) -> None:
        picked = QColorDialog.getColor(QColor(self._accent_color), self, "Akzentfarbe wählen")
        if picked.isValid():
            self._accent_color = picked.name().upper()
            self.ed_color.setText(self._accent_color)

    def _on_word_color_picked(self) -> None:
        if self._updating_ui:
            return
        col = str(self.cmb_word_colors.currentData() or "")
        if col:
            self._accent_color = col
            self.ed_color.setText(col)

    def _on_logo_changed(self) -> None:
        self._update_logo_preview()
        if not self._updating_ui:
            self._refresh_typst_preview()

    def _update_logo_preview(self) -> None:
        img_idx = self.cmb_logo.currentData()
        if not isinstance(img_idx, int) or img_idx < 0 or img_idx >= len(self._images):
            self.lbl_logo_preview.setPixmap(QPixmap())
            self.lbl_logo_preview.setText("Kein Logo ausgewählt")
            return
        img = self._images[img_idx]
        if not img.typst_supported:
            self.lbl_logo_preview.setPixmap(QPixmap())
            self.lbl_logo_preview.setText(f"{img.filename}: {img.warning}")
            return
        pix = QPixmap()
        if pix.loadFromData(img.data):
            scaled = pix.scaled(
                220,
                84,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_logo_preview.setPixmap(scaled)
        else:
            self.lbl_logo_preview.setPixmap(QPixmap())
            self.lbl_logo_preview.setText(f"{img.filename} ({img.ext.upper()})")

    def _on_footer_cols_changed(self) -> None:
        self._update_footer_col_visibility()
        if not self._updating_ui:
            self._refresh_typst_preview()

    def _update_footer_col_visibility(self) -> None:
        cols = self.spn_footer_cols.value()
        self.ed_footer_2.setEnabled(cols >= 2)
        self.ed_footer_3.setEnabled(cols >= 3)

    def _refresh_typst_preview(self) -> None:
        cfg = self.build_config()
        self.ed_preview.setPlainText(generate_typst_template(cfg))

    def _copy_selected_textbox(self) -> None:
        item = self.list_textboxes.currentItem()
        if item is None:
            return
        txt = item.data(Qt.ItemDataRole.UserRole)
        if txt:
            QApplication.clipboard().setText(str(txt))
            self.ctx.show_status("Textfeld in Zwischenablage kopiert.", 3000)

    def _copy_typst_code(self) -> None:
        QApplication.clipboard().setText(self.ed_preview.toPlainText())
        self.ctx.show_status("Typst-Code in Zwischenablage kopiert.", 3000)

    def _browse_outdir(self) -> None:
        start_dir = self.ed_outdir.text().strip() or str(get_user_typst_templates_dir())
        chosen = QFileDialog.getExistingDirectory(self, "Zielordner für Typst-Vorlage wählen", start_dir)
        if chosen:
            self.ed_outdir.setText(chosen)

    def _on_test_pdf(self) -> None:
        cfg = self.build_config()
        preview_pdf = Path(tempfile.gettempdir()) / f"schreibmaschine_vorschau_{cfg.template_stem}.pdf"
        try:
            render_blindtext_preview_pdf(cfg, preview_pdf, render_fn=self.ctx.render_typst)
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Test-PDF konnte nicht erstellt werden",
                f"Typst-Kompilierung fehlgeschlagen:\n\n{exc}",
            )
            return

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(preview_pdf)))
        self.ctx.show_status(f"Test-PDF erstellt: {preview_pdf.name}", 5000)

    def _on_save(self) -> None:
        out_dir = Path(self.ed_outdir.text().strip() or str(get_user_typst_templates_dir()))
        cfg = self.build_config()
        target_typ = out_dir / f"{cfg.template_stem}.typ"
        if target_typ.exists():
            ans = QMessageBox.question(
                self,
                "Vorlage überschreiben?",
                f"Die Datei '{target_typ.name}' existiert bereits.\nMöchtest du sie überschreiben?",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        try:
            typ_path, logo_path, yaml_path = save_extracted_template(
                cfg,
                out_dir,
                write_abteilung_yaml=self.chk_abteilung_yaml.isChecked(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Fehler beim Speichern", str(exc))
            return

        details = [f"• Typst-Vorlage: {typ_path}"]
        if logo_path:
            details.append(f"• Logo-Asset: {logo_path}")
        if yaml_path:
            details.append(f"• Vorgaben-YAML: {yaml_path}")

        hint = ""
        if out_dir.resolve() == get_user_typst_templates_dir().resolve():
            hint = "\n\nDie Vorlage ist ab sofort im Export-Dialog (Brief) auswählbar."

        QMessageBox.information(
            self,
            "Briefvorlage gespeichert",
            "Erfolgreich erzeugt:\n\n" + "\n".join(details) + hint,
        )
        self.ctx.show_status(f"Briefvorlage gespeichert: {typ_path.name}", 5000)


# ---------------------------------------------------------------------------
# Plugin-Registrierung (API v2.1)
# ---------------------------------------------------------------------------


def register(ctx: AppContext) -> None:
    """Registriert den Word-Briefvorlagen-Extraktor im Plugins-Menü und der Befehlspalette."""
    active_dialogs: list[WordTemplateExtractorDialog] = []

    def _open_dialog() -> None:
        dlg = WordTemplateExtractorDialog(ctx, parent=ctx.window)
        active_dialogs.append(dlg)
        try:
            dlg.exec()
        finally:
            if dlg in active_dialogs:
                active_dialogs.remove(dlg)

    ctx.add_command(
        title="Briefvorlage aus Word (.dotx/.docx) extrahieren…",
        callback=_open_dialog,
        keywords="word dotx docx briefvorlage extraktor vorlage typst din 5008 migration",
        category="Büro & Post",
    )

    def _cleanup() -> None:
        for dlg in list(active_dialogs):
            try:
                dlg.close()
            except Exception:
                pass
        active_dialogs.clear()

    ctx.on_unload(_cleanup)
