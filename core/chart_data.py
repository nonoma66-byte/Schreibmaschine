"""
Daten-Layer für Daten-Diagramme (`core/chart_data.py`, 100 % Python-Standardbibliothek).

Unterstützt verlustfreies und fehlertolerantes Einlesen aus:
- Zwischenablage (TSV aus Excel/LibreOffice Calc, CSV mit `;` oder `,`),
- `.csv` / `.tsv` (UTF-8-SIG, UTF-8, CP1252),
- `.xlsx` (Excel OpenXML direkt via `zipfile` + `xml.etree.ElementTree`, inkl. `workbook.xml.rels`,
  `sharedStrings.xml` mit Rich-Text, `inlineStr` und Zellkoordinaten),
- `.ods` (OpenDocument Spreadsheet via `content.xml`, inkl. Spalten- und Zeilenwiederholungen).

Importiert bewusst weder `PySide6` noch `plugins/*` (Verfassung Artikel 3 & 5).
"""

from __future__ import annotations

import csv
import datetime as _dt
import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

MAX_ROWS = 500
MAX_COLS = 30

_MISSING_MARKERS: frozenset[str] = frozenset(
    {"", "-", "–", "—", "k. a.", "k.a.", "n/a", "na", "nan", "null", "none", "#nv", "#n/v", "#div/0!"}
)

_UNIT_TOKENS: tuple[str, ...] = ("‰", "%", "€", "$", "£", "CHF", "EUR", "USD")
_RE_LEADING_UNIT = re.compile(r"^(?:€|\$|£|CHF|EUR|USD)\s*", re.IGNORECASE)
_RE_TRAILING_UNIT = re.compile(r"\s*(%|‰|€|\$|£|CHF|EUR|USD)$", re.IGNORECASE)
_RE_CELL_REF = re.compile(r"^([A-Za-z]+)(\d+)$")
_RE_SCI_NUM = re.compile(r"^[+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+$")
_RE_DE_THOUSANDS_ONLY = re.compile(r"^[+-]?\d{1,3}(?:\.\d{3})+$")
_RE_EN_THOUSANDS_ONLY = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+$")

# OpenXML-Namespaces (.xlsx)
_NS_XLSX_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_XLSX_REL_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_XLSX_REL_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"

# OpenDocument-Namespaces (.ods)
_NS_ODS_OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
_NS_ODS_TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_NS_ODS_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"

# Excel-Standard-Datums-Nummernformate (ECMA-376)
_XLSX_BUILTIN_DATE_FMTS: frozenset[int] = frozenset({14, 15, 16, 17, 22})


@dataclass
class ChartTable:
    """Normalisierte Datentabelle für Diagramme."""

    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    detected_unit: str = ""

    @property
    def col_count(self) -> int:
        if self.headers:
            return len(self.headers)
        return max((len(r) for r in self.rows), default=0)

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def is_empty(self) -> bool:
        return not self.rows or self.col_count == 0

    def column_values(self, col_index: int) -> list[str]:
        return [r[col_index] if col_index < len(r) else "" for r in self.rows]


# -----------------------------------------------------------------------------
# 1. Zahlen-Normalisierung & Spalten-Heuristik (DE / EN)
# -----------------------------------------------------------------------------
def _extract_unit_token(raw: str) -> tuple[str, str]:
    """Trennt optionales Einheits-/Währungszeichen von einem numerischen Zellwert."""
    s = str(raw).replace("\u00a0", " ").replace("\u202f", " ").strip()
    if not s:
        return "", ""

    unit = ""
    m_tr = _RE_TRAILING_UNIT.search(s)
    if m_tr:
        unit = m_tr.group(1)
        s = s[: m_tr.start()].strip()
    else:
        m_ld = _RE_LEADING_UNIT.match(s)
        if m_ld:
            unit = m_ld.group(0).strip()
            s = s[m_ld.end() :].strip()
    return s, unit


def _normalize_sign_and_spaces(s: str) -> str:
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    # Leerzeichen innerhalb von Zahlen (z. B. "1 234,56" oder "- 12,4") entfernen
    s = re.sub(r"\s+", "", s)
    return s


def parse_number(raw: object, *, prefer_decimal: str = ",") -> float | None:
    """Parst deutsche und englische Zahlenformate fehlertolerant in `float | None`.

    * `prefer_decimal=","` (Standard): behandelt mehrdeutige Werte wie `1,234` als `1.234`
      und `1.234` als Tausenderzahl `1234.0`.
    * `prefer_decimal="."`: behandelt `1,234` als Tausenderzahl `1234.0` und `1.234` als `1.234`.
    * Leere Zellen, Bindestriche oder Marker (`k. A.`, `n/a`) liefern `None`.
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if val == val else None  # NaN-Schutz

    text = str(raw).strip()
    if not text or text.lower() in _MISSING_MARKERS:
        return None

    cleaned, _unit = _extract_unit_token(text)
    if not cleaned or cleaned.lower() in _MISSING_MARKERS:
        return None

    s = _normalize_sign_and_spaces(cleaned)
    if not s or s.lower() in _MISSING_MARKERS:
        return None

    # Wissenschaftliche Notation (z. B. 1,5e-3 oder 2.4E+6)
    if _RE_SCI_NUM.match(s):
        try:
            return float(s.replace(",", "."))
        except ValueError:
            return None

    has_dot = "." in s
    has_comma = "," in s

    if has_dot and has_comma:
        # Das weiter rechts stehende Zeichen ist der Dezimaltrenner
        if s.rfind(",") > s.rfind("."):
            # Deutsch: 1.234,56
            cand = s.replace(".", "").replace(",", ".")
        else:
            # Englisch: 1,234.56
            cand = s.replace(",", "")
        try:
            return float(cand)
        except ValueError:
            return None

    if has_comma:
        if s.count(",") > 1:
            # Mehrere Kommas -> eindeutig Tausendertrenner (z. B. 1,234,567)
            if _RE_EN_THOUSANDS_ONLY.match(s):
                try:
                    return float(s.replace(",", ""))
                except ValueError:
                    return None
            return None
        # Genau ein Komma
        left, right = s.split(",", 1)
        left_digits = left.lstrip("+-")
        if (
            prefer_decimal == "."
            and len(right) == 3
            and right.isdigit()
            and left_digits.isdigit()
            and 1 <= len(left_digits) <= 3
            and not left_digits.startswith("0")
        ):
            cand = left + right
        else:
            cand = f"{left}.{right}"
        try:
            return float(cand)
        except ValueError:
            return None

    if has_dot:
        if s.count(".") > 1:
            # Mehrere Punkte -> eindeutig Tausendertrenner (z. B. 1.234.567)
            if _RE_DE_THOUSANDS_ONLY.match(s):
                try:
                    return float(s.replace(".", ""))
                except ValueError:
                    return None
            return None
        # Genau ein Punkt
        left, right = s.split(".", 1)
        left_digits = left.lstrip("+-")
        if (
            prefer_decimal == ","
            and len(right) == 3
            and right.isdigit()
            and left_digits.isdigit()
            and 1 <= len(left_digits) <= 3
            and not left_digits.startswith("0")
        ):
            cand = left + right
        else:
            cand = s
        try:
            return float(cand)
        except ValueError:
            return None

    try:
        return float(s)
    except ValueError:
        return None


def detect_column_decimal_mode(values: list[str]) -> str:
    """Ermittelt spaltenweise das wahrscheinlichste Dezimalzeichen (`,` oder `.`)."""
    de_score = 0
    en_score = 0

    for raw in values:
        cleaned, _ = _extract_unit_token(str(raw))
        s = _normalize_sign_and_spaces(cleaned)
        if not s or s.lower() in _MISSING_MARKERS:
            continue
        has_dot = "." in s
        has_comma = "," in s
        if has_dot and has_comma:
            if s.rfind(",") > s.rfind("."):
                de_score += 3
            else:
                en_score += 3
        elif has_comma:
            if s.count(",") > 1 and _RE_EN_THOUSANDS_ONLY.match(s):
                en_score += 3
            elif s.count(",") == 1:
                left, right = s.split(",", 1)
                left_d = left.lstrip("+-")
                if right.isdigit() and left_d.isdigit():
                    if len(right) != 3 or left_d == "0" or len(left_d) > 3:
                        de_score += 2
        elif has_dot:
            if s.count(".") > 1 and _RE_DE_THOUSANDS_ONLY.match(s):
                de_score += 3
            elif s.count(".") == 1:
                left, right = s.split(".", 1)
                left_d = left.lstrip("+-")
                if right.isdigit() and left_d.isdigit():
                    if len(right) != 3 or left_d == "0" or len(left_d) > 3:
                        en_score += 2

    return "." if en_score > de_score else ","


def parse_column_numbers(values: list[str]) -> list[float | None]:
    """Parst alle Zellen einer Spalte mit einheitlich erkannter Dezimal-Konvention."""
    mode = detect_column_decimal_mode(values)
    return [parse_number(v, prefer_decimal=mode) for v in values]


def detect_unit_from_values(values: list[str]) -> str:
    """Erkennt eine konsistente Einheit (z. B. `%`, `€`, `$`) in einer Werte-Liste."""
    counts: dict[str, int] = {}
    numeric_total = 0

    for raw in values:
        cleaned, unit = _extract_unit_token(str(raw))
        if not cleaned or cleaned.lower() in _MISSING_MARKERS:
            continue
        if parse_number(cleaned) is None:
            continue
        numeric_total += 1
        if unit:
            norm = unit.upper() if unit.isalpha() else unit
            counts[norm] = counts.get(norm, 0) + 1

    if numeric_total == 0 or not counts:
        return ""
    best_unit, best_cnt = max(counts.items(), key=lambda kv: kv[1])
    if best_cnt >= max(1, (numeric_total + 1) // 2):
        return best_unit
    return ""


# -----------------------------------------------------------------------------
# 2. Normalisierung, Schutzlimits, Transponieren & CSV-Serialisierung
# -----------------------------------------------------------------------------
def _normalize_grid(raw_rows: list[list[str]], warnings: list[str] | None = None) -> ChartTable:
    warns = list(warnings or [])

    # Zellen trimmen und komplett leere Zeilen entfernen
    cleaned_rows: list[list[str]] = []
    for row in raw_rows:
        cells = [str(c).strip() if c is not None else "" for c in row]
        if any(cells):
            cleaned_rows.append(cells)

    if not cleaned_rows:
        return ChartTable(headers=[], rows=[], warnings=warns, detected_unit="")

    # Maximale Spaltenzahl ermitteln und leere Randspalten rechts/links entfernen
    max_len = max(len(r) for r in cleaned_rows)
    padded = [r + [""] * (max_len - len(r)) for r in cleaned_rows]

    left = 0
    while left < max_len and all(r[left] == "" for r in padded):
        left += 1
    right = max_len
    while right > left and all(r[right - 1] == "" for r in padded):
        right -= 1

    if left >= right:
        return ChartTable(headers=[], rows=[], warnings=warns, detected_unit="")

    trimmed = [r[left:right] for r in padded]

    # Spaltenlimit prüfen
    if len(trimmed[0]) > MAX_COLS:
        warns.append(
            f"Tabelle enthält {len(trimmed[0])} Spalten — auf maximal {MAX_COLS} Spalten gekürzt."
        )
        trimmed = [r[:MAX_COLS] for r in trimmed]

    headers = trimmed[0]
    data_rows = trimmed[1:]

    # Zeilenlimit prüfen
    if len(data_rows) > MAX_ROWS:
        warns.append(
            f"Tabelle enthält {len(data_rows)} Datenzeilen — auf maximal {MAX_ROWS} Zeilen gekürzt."
        )
        data_rows = data_rows[:MAX_ROWS]

    # Konsistente Einheit aus Datenspalten erkennen (ab Spalte 1, bei 1-spaltiger Tabelle Spalte 0)
    unit_sample: list[str] = []
    start_col = 1 if len(headers) > 1 else 0
    for r in data_rows:
        unit_sample.extend(r[start_col:])
    detected_unit = detect_unit_from_values(unit_sample)

    return ChartTable(
        headers=headers,
        rows=data_rows,
        warnings=warns,
        detected_unit=detected_unit,
    )


def transpose_table(table: ChartTable) -> ChartTable:
    """Vertauscht Zeilen und Spalten (inkl. Kopfzeile) sauber."""
    if not table.headers and not table.rows:
        return ChartTable(warnings=list(table.warnings))

    matrix: list[list[str]] = []
    if table.headers:
        matrix.append(list(table.headers))
    matrix.extend(list(r) for r in table.rows)

    col_n = max((len(r) for r in matrix), default=0)
    if col_n == 0:
        return ChartTable(warnings=list(table.warnings))

    padded = [r + [""] * (col_n - len(r)) for r in matrix]
    transposed = [[padded[r_idx][c_idx] for r_idx in range(len(padded))] for c_idx in range(col_n)]
    return _normalize_grid(transposed, warnings=table.warnings)


def serialize_chart_csv(table: ChartTable, *, delimiter: str = ";") -> str:
    """Serialisiert eine `ChartTable` ins lesbare, `;`-getrennte Plaintext-CSV."""
    if not table.headers and not table.rows:
        return ""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    if table.headers:
        writer.writerow(table.headers)
    for row in table.rows:
        writer.writerow(row)
    return buf.getvalue().rstrip("\n")


# -----------------------------------------------------------------------------
# 3. Zwischenablage & CSV/TSV-Import
# -----------------------------------------------------------------------------
def _detect_delimiter(sample_lines: list[str]) -> str:
    """Erkennt Trennzeichen mit Priorität `\\t` → `;` → `,` inkl. `csv.Sniffer`."""
    non_empty = [ln for ln in sample_lines if ln.strip()][:20]
    if not non_empty:
        return ";"

    # 1. Tabulator (Excel / LibreOffice Calc Zwischenablage) immer bevorzugen, wenn konsistent
    tab_counts = [ln.count("\t") for ln in non_empty]
    if all(c > 0 for c in tab_counts) or (sum(1 for c in tab_counts if c > 0) >= max(1, len(tab_counts) // 2) and max(tab_counts) > 0):
        return "\t"

    # 2. csv.Sniffer testen und über Zeilenkonsistenz absichern
    sample_text = "\n".join(non_empty)
    sniffed: str | None = None
    try:
        dialect = csv.Sniffer().sniff(sample_text, delimiters="\t;,")
        if dialect.delimiter in ("\t", ";", ","):
            sniffed = dialect.delimiter
    except csv.Error:
        sniffed = None

    def _score(delim: str) -> tuple[int, int]:
        try:
            counts = [len(row) for row in csv.reader(non_empty, delimiter=delim)]
        except csv.Error:
            return (0, 0)
        multi = sum(1 for c in counts if c > 1)
        if multi == 0:
            return (0, 0)
        # Konstante Spaltenzahl über alle Zeilen stark belohnen
        consistent = 1 if len(set(counts)) == 1 else 0
        return (consistent, multi)

    # Wenn Semikolon vorhanden und mindestens so konsistent wie Komma, Semikolon bevorzugen
    # (schützt deutsche Dezimalkommas wie "2024;12,4;15,8"!)
    semi_score = _score(";")
    comma_score = _score(",")

    if semi_score[1] > 0 and semi_score >= comma_score:
        return ";"
    if sniffed == ";" and semi_score[1] > 0:
        return ";"
    if sniffed == "," and comma_score[1] > 0:
        return ","
    if comma_score[1] > 0:
        return ","
    if semi_score[1] > 0:
        return ";"
    return sniffed or ";"


def parse_delimited_text(text: str, *, delimiter: str | None = None) -> ChartTable:
    """Liest TSV-/CSV-Text (z. B. aus Zwischenablage oder `::: chart`-Block) ein."""
    if not text or not text.strip():
        return ChartTable(warnings=["Keine Tabellendaten vorhanden."])

    cleaned = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = cleaned.splitlines()
    delim = delimiter if delimiter in ("\t", ";", ",") else _detect_delimiter(lines)

    warnings: list[str] = []
    raw_rows: list[list[str]] = []
    try:
        reader = csv.reader(io.StringIO(cleaned), delimiter=delim)
        for row in reader:
            raw_rows.append(row)
            if len(raw_rows) > MAX_ROWS + 50:
                # Frühzeitiges Stoppen bei riesigen Dateien, Rest wird über Hinweis gemeldet
                warnings.append(
                    f"Sehr große Tabelle erkannt — nur die ersten {MAX_ROWS} Datenzeilen wurden eingelesen."
                )
                break
    except csv.Error as exc:
        return ChartTable(warnings=[f"CSV/TSV konnte nicht gelesen werden: {exc}"])

    return _normalize_grid(raw_rows, warnings=warnings)


def load_csv_file(path: Path | str) -> ChartTable:
    """Lädt eine `.csv`- oder `.tsv`-Datei mit automatischer Kodierungserkennung."""
    p = Path(path)
    if not p.is_file():
        return ChartTable(warnings=[f"Datei nicht gefunden: {p.name}"])

    raw_bytes: bytes
    try:
        raw_bytes = p.read_bytes()
    except OSError as exc:
        return ChartTable(warnings=[f"Datei konnte nicht gelesen werden: {exc}"])

    text: str | None = None
    extra_warnings: list[str] = []
    for enc in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue

    if text is None:
        text = raw_bytes.decode("latin-1", errors="replace")
        extra_warnings.append("Unbekannte Zeichenkodierung — Datei wurde fehlertolerant als Latin-1 gelesen.")

    forced_delim = "\t" if p.suffix.lower() == ".tsv" else None
    table = parse_delimited_text(text, delimiter=forced_delim)
    if extra_warnings:
        table.warnings = extra_warnings + table.warnings
    return table


# -----------------------------------------------------------------------------
# 4. Excel (.xlsx) & LibreOffice Calc (.ods) — reine Standardbibliothek
# -----------------------------------------------------------------------------
def _col_letters_to_index(letters: str) -> int:
    idx = 0
    for ch in letters.upper():
        if "A" <= ch <= "Z":
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _normalize_zip_member(base_dir: str, target: str) -> str:
    t = target.replace("\\", "/").strip()
    if t.startswith("/"):
        norm = posixpath.normpath(t.lstrip("/"))
    else:
        norm = posixpath.normpath(posixpath.join(base_dir, t))
    return norm.lstrip("/")


def _xlsx_sheet_entries(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """Ermittelt `(Blattname, Archivpfad)` über `xl/workbook.xml` + `xl/_rels/workbook.xml.rels`."""
    wb_root = ET.fromstring(zf.read("xl/workbook.xml"))

    rel_map: dict[str, str] = {}
    rels_path = "xl/_rels/workbook.xml.rels"
    if rels_path in zf.namelist():
        try:
            rels_root = ET.fromstring(zf.read(rels_path))
            for rel in rels_root.findall(f"{{{_NS_XLSX_REL_PKG}}}Relationship"):
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "")
                if rid and target:
                    rel_map[rid] = _normalize_zip_member("xl", target)
        except (ET.ParseError, KeyError):
            rel_map = {}

    entries: list[tuple[str, str]] = []
    sheets_el = wb_root.find(f"{{{_NS_XLSX_MAIN}}}sheets")
    if sheets_el is None:
        return entries

    for idx, sh in enumerate(sheets_el.findall(f"{{{_NS_XLSX_MAIN}}}sheet")):
        name = sh.attrib.get("name", f"Blatt {idx + 1}")
        rid = sh.attrib.get(f"{{{_NS_XLSX_REL_DOC}}}id", "")
        target_path = rel_map.get(rid) or f"xl/worksheets/sheet{idx + 1}.xml"
        entries.append((name, target_path))
    return entries


def _xlsx_read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except (ET.ParseError, KeyError):
        return []

    strings: list[str] = []
    t_tag = f"{{{_NS_XLSX_MAIN}}}t"
    r_tag = f"{{{_NS_XLSX_MAIN}}}r"
    for si in root.findall(f"{{{_NS_XLSX_MAIN}}}si"):
        # Direktes <t> oder Rich-Text <r><t>; phonetische <rPh> ignorieren
        direct_t = si.find(t_tag)
        if direct_t is not None and si.find(r_tag) is None:
            strings.append(direct_t.text or "")
        else:
            parts: list[str] = []
            for run in si.findall(r_tag):
                rt = run.find(t_tag)
                if rt is not None and rt.text:
                    parts.append(rt.text)
            if parts:
                strings.append("".join(parts))
            elif direct_t is not None:
                strings.append(direct_t.text or "")
            else:
                strings.append("")
    return strings


def _xlsx_detect_date_style_indices(zf: zipfile.ZipFile) -> set[int]:
    """Ermittelt Style-Indizes (`s="..."`), die in `xl/styles.xml` als Datumsformat markiert sind."""
    if "xl/styles.xml" not in zf.namelist():
        return set()
    try:
        root = ET.fromstring(zf.read("xl/styles.xml"))
    except (ET.ParseError, KeyError):
        return set()

    custom_date_fmts: set[int] = set()
    num_fmts = root.find(f"{{{_NS_XLSX_MAIN}}}numFmts")
    if num_fmts is not None:
        for nf in num_fmts.findall(f"{{{_NS_XLSX_MAIN}}}numFmt"):
            try:
                fid = int(nf.attrib.get("numFmtId", "-1"))
            except ValueError:
                continue
            code = nf.attrib.get("formatCode", "").lower()
            # Grobfilter für Datumsformate (ohne reine Zeit-/Textformate)
            stripped = re.sub(r'"[^"]*"', "", code)
            if any(tok in stripped for tok in ("yyyy", "yy", "dd", "tt")) and not any(
                tok in stripped for tok in ("#", "0.0")
            ):
                custom_date_fmts.add(fid)

    date_styles: set[int] = set()
    cell_xfs = root.find(f"{{{_NS_XLSX_MAIN}}}cellXfs")
    if cell_xfs is not None:
        for idx, xf in enumerate(cell_xfs.findall(f"{{{_NS_XLSX_MAIN}}}xf")):
            try:
                fid = int(xf.attrib.get("numFmtId", "-1"))
            except ValueError:
                continue
            if fid in _XLSX_BUILTIN_DATE_FMTS or fid in custom_date_fmts:
                date_styles.add(idx)
    return date_styles


def _format_excel_serial_date(raw_val: str) -> str | None:
    try:
        num = float(raw_val)
    except ValueError:
        return None
    if num < 1 or num > 2958465:
        return None
    base = _dt.date(1899, 12, 30)
    try:
        d = base + _dt.timedelta(days=int(num))
    except OverflowError:
        return None
    return d.strftime("%d.%m.%Y")


def _load_xlsx_file(path: Path, sheet_index: int = 0) -> ChartTable:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            entries = _xlsx_sheet_entries(zf)
            if not entries:
                return ChartTable(warnings=["Keine Tabellenblätter in der Excel-Datei gefunden."])
            if sheet_index < 0 or sheet_index >= len(entries):
                warnings.append(
                    f"Blatt-Index {sheet_index + 1} existiert nicht — es wurde das erste Blatt geladen."
                )
                sheet_index = 0

            _sheet_name, sheet_path = entries[sheet_index]
            if sheet_path not in zf.namelist():
                return ChartTable(warnings=[f"Tabellenblatt-XML fehlt im Archiv: {sheet_path}"])

            shared_strings = _xlsx_read_shared_strings(zf)
            date_styles = _xlsx_detect_date_style_indices(zf)
            ws_root = ET.fromstring(zf.read(sheet_path))
    except (zipfile.BadZipFile, OSError) as exc:
        return ChartTable(warnings=[f"Excel-Datei konnte nicht geöffnet werden (kein gültiges ZIP/XLSX): {exc}"])
    except (KeyError, ET.ParseError) as exc:
        return ChartTable(warnings=[f"Excel-Struktur konnte nicht gelesen werden: {exc}"])

    sheet_data = ws_root.find(f"{{{_NS_XLSX_MAIN}}}sheetData")
    if sheet_data is None:
        return ChartTable(warnings=["Das gewählte Excel-Blatt enthält keine Daten."])

    c_tag = f"{{{_NS_XLSX_MAIN}}}c"
    v_tag = f"{{{_NS_XLSX_MAIN}}}v"
    is_tag = f"{{{_NS_XLSX_MAIN}}}is"
    t_tag = f"{{{_NS_XLSX_MAIN}}}t"
    r_tag = f"{{{_NS_XLSX_MAIN}}}r"

    raw_rows: list[list[str]] = []
    converted_dates = False

    for row_el in sheet_data.findall(f"{{{_NS_XLSX_MAIN}}}row"):
        if len(raw_rows) >= MAX_ROWS + 2:
            warnings.append(
                f"Excel-Blatt enthält mehr als {MAX_ROWS} Datenzeilen — gekürzt."
            )
            break

        row_cells: dict[int, str] = {}
        fallback_col = 0
        for c_el in row_el.findall(c_tag):
            ref = c_el.attrib.get("r", "")
            m_ref = _RE_CELL_REF.match(ref)
            if m_ref:
                col_idx = _col_letters_to_index(m_ref.group(1))
                fallback_col = col_idx + 1
            else:
                col_idx = fallback_col
                fallback_col += 1

            if col_idx >= MAX_COLS + 2:
                continue

            ctype = c_el.attrib.get("t", "")
            val_str = ""
            if ctype == "s":
                v_el = c_el.find(v_tag)
                if v_el is not None and v_el.text is not None:
                    try:
                        s_idx = int(v_el.text.strip())
                        if 0 <= s_idx < len(shared_strings):
                            val_str = shared_strings[s_idx]
                    except ValueError:
                        val_str = v_el.text
            elif ctype == "inlineStr":
                is_el = c_el.find(is_tag)
                if is_el is not None:
                    parts = [el.text for el in is_el.iter(t_tag) if el.text]
                    val_str = "".join(parts)
            elif ctype == "b":
                v_el = c_el.find(v_tag)
                val_str = "WAHR" if (v_el is not None and v_el.text == "1") else "FALSCH"
            else:
                v_el = c_el.find(v_tag)
                if v_el is not None and v_el.text is not None:
                    raw_v = v_el.text.strip()
                    s_attr = c_el.attrib.get("s")
                    if ctype == "" and s_attr is not None:
                        try:
                            if int(s_attr) in date_styles:
                                formatted = _format_excel_serial_date(raw_v)
                                if formatted is not None:
                                    val_str = formatted
                                    converted_dates = True
                                else:
                                    val_str = raw_v
                            else:
                                val_str = raw_v
                        except ValueError:
                            val_str = raw_v
                    else:
                        val_str = raw_v

            if val_str != "":
                row_cells[col_idx] = val_str

        if row_cells:
            width = max(row_cells.keys()) + 1
            line = [row_cells.get(i, "") for i in range(width)]
            raw_rows.append(line)

    if converted_dates:
        warnings.append("Excel-Datumszellen wurden automatisch als TT.MM.JJJJ übernommen.")

    return _normalize_grid(raw_rows, warnings=warnings)


def _ods_cell_text(cell_el: ET.Element) -> str:
    p_tag = f"{{{_NS_ODS_TEXT}}}p"
    paragraphs = ["".join(p.itertext()).strip() for p in cell_el.findall(p_tag)]
    text_val = " ".join(p for p in paragraphs if p)
    if text_val:
        return text_val

    val_type = cell_el.attrib.get(f"{{{_NS_ODS_OFFICE}}}value-type", "")
    office_val = cell_el.attrib.get(f"{{{_NS_ODS_OFFICE}}}value", "")
    if office_val:
        if val_type == "percentage":
            try:
                return f"{float(office_val) * 100:g}%"
            except ValueError:
                return office_val
        return office_val

    date_val = cell_el.attrib.get(f"{{{_NS_ODS_OFFICE}}}date-value", "")
    if date_val:
        return date_val
    return ""


def _load_ods_file(path: Path, sheet_index: int = 0) -> ChartTable:
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            content_root = ET.fromstring(zf.read("content.xml"))
    except (zipfile.BadZipFile, OSError) as exc:
        return ChartTable(warnings=[f"ODS-Datei konnte nicht geöffnet werden (kein gültiges ZIP/ODS): {exc}"])
    except (KeyError, ET.ParseError) as exc:
        return ChartTable(warnings=[f"ODS-Inhalt (`content.xml`) konnte nicht gelesen werden: {exc}"])

    table_tag = f"{{{_NS_ODS_TABLE}}}table"
    row_tag = f"{{{_NS_ODS_TABLE}}}table-row"
    cell_tag = f"{{{_NS_ODS_TABLE}}}table-cell"
    covered_tag = f"{{{_NS_ODS_TABLE}}}covered-table-cell"
    col_rep_attr = f"{{{_NS_ODS_TABLE}}}number-columns-repeated"
    row_rep_attr = f"{{{_NS_ODS_TABLE}}}number-rows-repeated"

    tables = list(content_root.iter(table_tag))
    if not tables:
        return ChartTable(warnings=["Keine Tabellenblätter in der ODS-Datei gefunden."])

    if sheet_index < 0 or sheet_index >= len(tables):
        warnings.append(
            f"Blatt-Index {sheet_index + 1} existiert nicht — es wurde das erste Blatt geladen."
        )
        sheet_index = 0

    sheet = tables[sheet_index]
    raw_rows: list[list[str]] = []
    row_limit_hit = False

    for row_el in sheet.findall(row_tag):
        try:
            row_repeat = max(1, int(row_el.attrib.get(row_rep_attr, "1")))
        except ValueError:
            row_repeat = 1

        row_vals: list[str] = []
        for child in row_el:
            if child.tag not in (cell_tag, covered_tag):
                continue
            try:
                col_repeat = max(1, int(child.attrib.get(col_rep_attr, "1")))
            except ValueError:
                col_repeat = 1

            cell_val = _ods_cell_text(child) if child.tag == cell_tag else ""
            remaining_cap = (MAX_COLS + 2) - len(row_vals)
            if remaining_cap <= 0:
                break

            if cell_val == "":
                # Leere Wiederholungsspalten (oft 1024+ am Zeilenende) begrenzen
                effective = min(col_repeat, remaining_cap)
                row_vals.extend([""] * effective)
            else:
                effective = min(col_repeat, remaining_cap)
                row_vals.extend([cell_val] * effective)

        # Leere Endzellen abschneiden
        while row_vals and row_vals[-1] == "":
            row_vals.pop()

        if not row_vals:
            # Komplett leere Wiederholungszeilen (Calc schreibt oft 1048576 ans Ende) überspringen!
            continue

        remaining_rows = (MAX_ROWS + 2) - len(raw_rows)
        if remaining_rows <= 0:
            row_limit_hit = True
            break

        copies = min(row_repeat, remaining_rows)
        if row_repeat > remaining_rows:
            row_limit_hit = True
        for _ in range(copies):
            raw_rows.append(list(row_vals))

    if row_limit_hit:
        warnings.append(
            f"ODS-Blatt enthält mehr als {MAX_ROWS} Datenzeilen — auf {MAX_ROWS} gekürzt."
        )

    return _normalize_grid(raw_rows, warnings=warnings)


def list_sheets(path: Path | str) -> list[str]:
    """Liefert die Liste der Tabellenblattnamen für `.xlsx` oder `.ods` (sonst `[]`)."""
    p = Path(path)
    if not p.is_file():
        return []
    ext = p.suffix.lower()
    if ext == ".xlsx":
        try:
            with zipfile.ZipFile(p, "r") as zf:
                return [name for name, _target in _xlsx_sheet_entries(zf)]
        except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError):
            return []
    if ext == ".ods":
        try:
            with zipfile.ZipFile(p, "r") as zf:
                root = ET.fromstring(zf.read("content.xml"))
            table_tag = f"{{{_NS_ODS_TABLE}}}table"
            name_attr = f"{{{_NS_ODS_TABLE}}}name"
            return [
                el.attrib.get(name_attr, f"Blatt {idx + 1}")
                for idx, el in enumerate(root.iter(table_tag))
            ]
        except (zipfile.BadZipFile, KeyError, ET.ParseError, OSError):
            return []
    return []


def load_spreadsheet_file(path: Path | str, sheet_index: int = 0) -> ChartTable:
    """Einheitlicher Datei-Loader für `.csv`, `.tsv`, `.xlsx` und `.ods`."""
    p = Path(path)
    if not p.is_file():
        return ChartTable(warnings=[f"Datei nicht gefunden: {p.name}"])
    ext = p.suffix.lower()
    if ext == ".xlsx":
        return _load_xlsx_file(p, sheet_index=sheet_index)
    if ext == ".ods":
        return _load_ods_file(p, sheet_index=sheet_index)
    if ext in (".csv", ".tsv", ".txt"):
        return load_csv_file(p)
    return ChartTable(warnings=[f"Dateiformat '{ext or 'unbekannt'}' wird nicht unterstützt (erlaubt: .csv, .tsv, .xlsx, .ods)."])
