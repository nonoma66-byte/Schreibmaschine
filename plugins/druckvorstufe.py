"""
Druckvorstufen-Plugin (PDF/X-3, PDF/X-1a & PDF/X-4) via externem Ghostscript.

Lizenz- & Architektur-Prinzipien (Verfassung Artikel 2, 3, 4, 5, 6, 8):
- Ghostscript (Artifex, AGPL v3) wird strikt als externes Sidecar-Werkzeug via subprocess
  aufgerufen und niemals im Repository, Nuitka-Build, Installer oder Portable-ZIP gebündelt.
- ICC-Farbprofile (z. B. ECI ISO Coated v2 300%, PSO Uncoated v3 FOGRA52) werden niemals
  mitgeliefert, sondern vom Nutzer in %APPDATA%\\SchreibmaschinePY\\icc\\ (bzw. portable icc\\)
  importiert oder aus dem Windows-Farbspeicher gelesen.
- Reines Python (Stdlib) + PySide6 — keine zusätzlichen pip-Abhängigkeiten.
"""
from __future__ import annotations

import atexit
import os
import queue
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Druckvorstufe (PDF/X)",
    "version": "1.0",
    "category": "Werkzeuge",
    "description": (
        "Bereitet Typst- und andere PDFs über externes Ghostscript druckreif für Buch- und "
        "Online-Druckereien auf: PDF/X-3:2002, PDF/X-3:2003, PDF/X-1a:2001 & PDF/X-4, "
        "CMYK-Konvertierung mit ECI-ICC-Profilen, 100-%-K-Textschwarz, TrimBox/BleedBox, "
        "Beschnittzugabe, optionale Schnittmarken, Preflight-Kurzbericht und Export-Dialog-Haken."
    ),
}

MM_TO_PT = 72.0 / 25.4
PT_TO_MM = 25.4 / 72.0
CROP_MARK_PAD_MM = 8.0

ECI_DOWNLOAD_URL = "https://www.eci.org/doku.php_id=de_downloads.html"
GHOSTSCRIPT_DOWNLOAD_URL = "https://ghostscript.com/releases/gsdnld.html"

PDFX_STANDARDS: dict[str, dict[str, str]] = {
    "pdfx3_2002": {
        "label": "PDF/X-3:2002 (Ghostscript-nativ, empfohlen)",
        "gts_version": "PDF/X-3:2002",
        "gts_conformance": "",
        "pdf_level": "1.3",
        "suffix": "_pdfx3",
        "note": "Ghostscript-nativ via -dPDFX (PDF 1.3, Transparenzen flachgerechnet). Höchste Druckerei-Kompatibilität.",
    },
    "pdfx3_2003": {
        "label": "PDF/X-3:2003 (PDF 1.4)",
        "gts_version": "PDF/X-3:2003",
        "gts_conformance": "PDF/X-3:2003",
        "pdf_level": "1.4",
        "suffix": "_pdfx3",
        "note": "PDF 1.4 mit flachgerechneten Transparenzen, CMYK-OutputIntent und XMP-Metadaten.",
    },
    "pdfx1a_2001": {
        "label": "PDF/X-1a:2001 (strikt CMYK)",
        "gts_version": "PDF/X-1:2001",
        "gts_conformance": "PDF/X-1a:2001",
        "pdf_level": "1.3",
        "suffix": "_pdfx1a",
        "note": "Strikter klassischer Offset-Standard (PDF 1.3, ausschließlich CMYK/Graustufen, keine Transparenzen).",
    },
    "pdfx4": {
        "label": "PDF/X-4 (PDF 1.6, Live-Transparenzen)",
        "gts_version": "PDF/X-4",
        "gts_conformance": "",
        "pdf_level": "1.6",
        "suffix": "_pdfx4",
        "note": "Moderner Digital-/Offsetdruck (PDF 1.6, erhält Live-Transparenzen & ICC-OutputIntent; Ghostscript validiert X-4 nicht selbst — vor Großauflage Druckerei-Preflight prüfen).",
    },
    "ebook_email": {
        "label": "E-Book / Korrektur-PDF (kompakt für E-Mail, RGB, 150 dpi)",
        "gts_version": "E-Book (RGB)",
        "gts_conformance": "",
        "pdf_level": "1.4",
        "suffix": "_ebook",
        "note": "Kompakte Lese- & Korrektur-PDF via Ghostscript -dPDFSETTINGS=/ebook (RGB, 150 dpi, Schriften eingebettet, ohne CMYK/Beschnitt) — ideal für den E-Mail-Versand.",
    },
}

PRINT_PRESETS: dict[str, dict[str, Any]] = {
    "werkdruck_uncoated": {
        "label": "Buchdruck — Werkdruckpapier (ungestrichen, 0 mm Beschnitt)",
        "standard": "pdfx3_2002",
        "bleed_mm": 0.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": True,
        "typst_bleed": False,
        "image_dpi": 300,
        "mono_dpi": 1200,
        "prefer_profile_keywords": ("uncoated", "fogra52", "fogra47", "pso_uncoated"),
        "default_condition_id": "FOGRA52",
        "default_condition_desc": "PSO Uncoated v3 (FOGRA52)",
    },
    "bilderdruck_coated_300": {
        "label": "Farbbuch / Bilderdruck — ISO Coated v2 300 % (3 mm Beschnitt)",
        "standard": "pdfx3_2002",
        "bleed_mm": 3.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": True,
        "typst_bleed": True,
        "image_dpi": 300,
        "mono_dpi": 1200,
        "prefer_profile_keywords": ("isocoated_v2_300", "coated_v2_300", "fogra39", "psocoated_v3", "coated"),
        "default_condition_id": "FOGRA39",
        "default_condition_desc": "ISO Coated v2 300% (ECI)",
    },
    "klassik_x3_2003": {
        "label": "Klassischer Druckstandard — PDF/X-3:2003 (3 mm Beschnitt)",
        "standard": "pdfx3_2003",
        "bleed_mm": 3.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": True,
        "typst_bleed": True,
        "image_dpi": 300,
        "mono_dpi": 1200,
        "prefer_profile_keywords": ("isocoated_v2_300", "fogra39", "coated"),
        "default_condition_id": "FOGRA39",
        "default_condition_desc": "ISO Coated v2 300% (ECI)",
    },
    "strikt_x1a": {
        "label": "Strikter Offset-Standard — PDF/X-1a:2001 (nur CMYK, 3 mm)",
        "standard": "pdfx1a_2001",
        "bleed_mm": 3.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": True,
        "typst_bleed": True,
        "image_dpi": 300,
        "mono_dpi": 1200,
        "prefer_profile_keywords": ("isocoated_v2_300", "fogra39", "coated"),
        "default_condition_id": "FOGRA39",
        "default_condition_desc": "ISO Coated v2 300% (ECI)",
    },
    "modern_x4": {
        "label": "Moderner Digital-/Offsetdruck — PDF/X-4 (Live-Transparenzen, 3 mm)",
        "standard": "pdfx4",
        "bleed_mm": 3.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": True,
        "typst_bleed": True,
        "image_dpi": 300,
        "mono_dpi": 1200,
        "prefer_profile_keywords": ("psocoated_v3", "fogra51", "isocoated_v2_300", "coated"),
        "default_condition_id": "FOGRA51",
        "default_condition_desc": "PSO Coated v3 (FOGRA51)",
    },
    "ebook_korrektur": {
        "label": "Korrektur-PDF / E-Mail — E-Book-Größe (kompakt, 150 dpi, RGB)",
        "standard": "ebook_email",
        "bleed_mm": 0.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": False,
        "typst_bleed": False,
        "image_dpi": 150,
        "mono_dpi": 300,
        "prefer_profile_keywords": (),
        "default_condition_id": "",
        "default_condition_desc": "",
    },
    "custom": {
        "label": "Benutzerdefiniert",
        "standard": "pdfx3_2002",
        "bleed_mm": 0.0,
        "bleed_mode": "add_margin",
        "crop_marks": False,
        "preserve_k_black": True,
        "typst_bleed": False,
        "image_dpi": 300,
        "mono_dpi": 1200,
        "prefer_profile_keywords": (),
        "default_condition_id": "FOGRA39",
        "default_condition_desc": "Commercial and specialty printing",
    },
}

DEFAULT_CONFIG: dict[str, Any] = {
    "ghostscript_path": "",
    "export_hook_enabled": False,
    "preset": "bilderdruck_coated_300",
    "standard": "pdfx3_2002",
    "icc_profile_path": "",
    "output_condition_id": "FOGRA39",
    "output_condition_desc": "ISO Coated v2 300% (ECI)",
    "bleed_mm": 3.0,
    "bleed_mode": "add_margin",  # "add_margin" | "already_included"
    "crop_marks": False,
    "preserve_k_black": True,
    "typst_bleed": True,
    "keep_original_pdf": True,
    "image_dpi": 300,
    "mono_dpi": 1200,
}


# ---------------------------------------------------------------------------
# Datenstrukturen
# ---------------------------------------------------------------------------
@dataclass
class IccProfileInfo:
    path: Path
    name: str
    color_space: str  # "CMYK", "RGB ", "GRAY", ...
    source: str       # "Benutzer-ICC" | "Windows" | "Ghostscript-Fallback"
    is_fallback: bool = False
    condition_id: str = "FOGRA39"
    condition_desc: str = "Commercial and specialty printing"

    @property
    def display_label(self) -> str:
        prefix = "⚠ [Test-Fallback] " if self.is_fallback else ""
        return f"{prefix}{self.name} ({self.path.name} — {self.source})"


@dataclass
class PageBoxSpec:
    media_box: tuple[float, float, float, float]
    bleed_box: tuple[float, float, float, float]
    trim_box: tuple[float, float, float, float]
    translate_x: float
    translate_y: float
    trim_w_mm: float
    trim_h_mm: float
    bleed_w_mm: float
    bleed_h_mm: float


@dataclass
class PreflightReport:
    pdf_path: Path
    pdf_version: str = ""
    pdfx_version: str = ""
    has_output_intent: bool = False
    output_condition: str = ""
    page_count: int = 0
    trim_w_mm: float = 0.0
    trim_h_mm: float = 0.0
    bleed_w_mm: float = 0.0
    bleed_h_mm: float = 0.0
    media_w_mm: float = 0.0
    media_h_mm: float = 0.0
    file_size_kb: float = 0.0
    source_size_kb: float = 0.0
    is_ebook_mode: bool = False
    warnings: list[str] = field(default_factory=list)

    def format_summary(self) -> str:
        if self.is_ebook_mode:
            size_line = f"Datei: {self.pdf_path.name} ({self.file_size_kb:.1f} KB)"
            if self.source_size_kb > 0.0:
                delta_pct = ((self.file_size_kb - self.source_size_kb) / self.source_size_kb) * 100.0
                size_line = (
                    f"Datei: {self.pdf_path.name} "
                    f"({self.source_size_kb:.1f} KB → {self.file_size_kb:.1f} KB, {delta_pct:+.0f} %)"
                )
            lines = [
                size_line,
                f"PDF-Version: {self.pdf_version or '1.4'}  |  Modus: E-Book / Korrektur-PDF (RGB, /ebook)",
                f"Seiten: {self.page_count}",
            ]
            if self.media_w_mm > 0 and self.media_h_mm > 0:
                lines.append(f"Seitenformat: {self.media_w_mm:.1f} × {self.media_h_mm:.1f} mm")
            for w in self.warnings:
                lines.append(f"⚠ {w}")
            return "\n".join(lines)

        lines = [
            f"Datei: {self.pdf_path.name} ({self.file_size_kb:.1f} KB)",
            f"PDF-Version: {self.pdf_version or 'unbekannt'}  |  Standard: {self.pdfx_version or 'nicht erkannt'}",
            f"Seiten: {self.page_count}",
        ]
        if self.trim_w_mm > 0 and self.trim_h_mm > 0:
            lines.append(f"Endformat (TrimBox): {self.trim_w_mm:.1f} × {self.trim_h_mm:.1f} mm")
        if self.bleed_w_mm > 0 and self.bleed_h_mm > 0:
            lines.append(f"Beschnitt (BleedBox): {self.bleed_w_mm:.1f} × {self.bleed_h_mm:.1f} mm")
        if self.has_output_intent:
            cond = self.output_condition or "eingebettet"
            lines.append(f"Ausgabeprofil (OutputIntent): ✓ {cond}")
        else:
            lines.append("Ausgabeprofil (OutputIntent): ⚠ nicht gefunden")
        for w in self.warnings:
            lines.append(f"⚠ {w}")
        return "\n".join(lines)


@dataclass
class ConversionResult:
    ok: bool
    output_path: Path | None = None
    preflight: PreflightReport | None = None
    log_text: str = ""
    error_message: str = ""


# ---------------------------------------------------------------------------
# Ghostscript-Erkennung, Prozess-Steuerung & Hilfsfunktionen
# ---------------------------------------------------------------------------
_ACTIVE_GS_LOCK = threading.Lock()
_ACTIVE_GS_PROCS: set[subprocess.Popen[Any]] = set()
_RE_GS_TOTAL_PAGES = re.compile(r"Processing pages\s+\d+\s+through\s+(\d+)", re.IGNORECASE)
_RE_GS_CURRENT_PAGE = re.compile(r"^Page\s+(\d+)\s*$", re.IGNORECASE)


def _terminate_proc(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=2.0)
            except Exception:
                pass
    except Exception:
        pass


def terminate_all_ghostscript() -> None:
    """Beendet alle noch laufenden, von diesem Plugin gestarteten Ghostscript-Prozesse."""
    with _ACTIVE_GS_LOCK:
        procs = list(_ACTIVE_GS_PROCS)
        _ACTIVE_GS_PROCS.clear()
    for proc in procs:
        _terminate_proc(proc)


atexit.register(terminate_all_ghostscript)


def _no_window_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        return {"startupinfo": si, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def _is_safe_ps_ascii_path(path: Path) -> bool:
    s = path.as_posix()
    return all(32 <= ord(ch) < 127 for ch in s) and not any(ch in s for ch in ("(", ")", "\\", "%"))


def _run_ghostscript_monitored(
    cmd: list[str],
    *,
    total_timeout_s: float = 900.0,
    stall_timeout_s: float = 300.0,
    on_progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> tuple[int | None, str, str, int, int]:
    """
    Führt Ghostscript über Popen aus, liest Seitenfortschritt live mit und stellt sicher,
    dass der Prozess bei Abbruch, Timeout oder Programmende sauber beendet wird.
    Liefert (returncode, log_text, abort_reason, last_page, total_pages).
    """
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        **_no_window_kwargs(),
    )
    with _ACTIVE_GS_LOCK:
        _ACTIVE_GS_PROCS.add(proc)

    line_queue: queue.Queue[str | None] = queue.Queue()

    def _reader() -> None:
        stream = proc.stdout
        if stream is None:
            line_queue.put(None)
            return
        try:
            for raw_line in stream:
                line_queue.put(raw_line)
        except Exception:
            pass
        finally:
            line_queue.put(None)

    reader_thread = threading.Thread(target=_reader, daemon=True)
    reader_thread.start()

    head_lines: list[str] = []
    tail_lines: list[str] = []
    total_pages = 0
    current_page = 0
    abort_reason = ""
    start_ts = time.monotonic()
    last_activity_ts = start_ts
    eof_reached = False

    def _emit_progress(cur: int, tot: int, msg: str) -> None:
        if callable(on_progress):
            try:
                on_progress(cur, tot, msg)
            except Exception:
                pass

    try:
        while not eof_reached:
            if cancel_event is not None and cancel_event.is_set():
                abort_reason = "cancelled"
                _terminate_proc(proc)
                break

            now = time.monotonic()
            if (now - last_activity_ts) > stall_timeout_s:
                abort_reason = "stall_timeout"
                _terminate_proc(proc)
                break
            if (now - start_ts) > total_timeout_s:
                abort_reason = "total_timeout"
                _terminate_proc(proc)
                break

            try:
                item = line_queue.get(timeout=0.2)
            except queue.Empty:
                if proc.poll() is not None and not reader_thread.is_alive():
                    break
                continue

            if item is None:
                eof_reached = True
                break

            last_activity_ts = time.monotonic()
            stripped = item.strip()
            if not stripped:
                continue

            m_tot = _RE_GS_TOTAL_PAGES.search(stripped)
            if m_tot:
                total_pages = int(m_tot.group(1))
                _emit_progress(0, total_pages, f"Ghostscript verarbeitet {total_pages} Seiten…")
            else:
                m_page = _RE_GS_CURRENT_PAGE.match(stripped)
                if m_page:
                    current_page = int(m_page.group(1))
                    msg = (
                        f"Ghostscript: Seite {current_page} von {total_pages}…"
                        if total_pages > 0
                        else f"Ghostscript: Seite {current_page}…"
                    )
                    _emit_progress(current_page, total_pages, msg)
                    continue

            if len(head_lines) < 30:
                head_lines.append(stripped)
            else:
                tail_lines.append(stripped)
                if len(tail_lines) > 200:
                    tail_lines.pop(0)

        if not abort_reason:
            try:
                proc.wait(timeout=10.0)
            except subprocess.TimeoutExpired:
                abort_reason = "total_timeout"
                _terminate_proc(proc)
    finally:
        with _ACTIVE_GS_LOCK:
            _ACTIVE_GS_PROCS.discard(proc)
        if proc.poll() is None:
            _terminate_proc(proc)
        if proc.stdout is not None:
            try:
                proc.stdout.close()
            except Exception:
                pass

    if tail_lines:
        log_text = "\n".join(head_lines + ["…"] + tail_lines)
    else:
        log_text = "\n".join(head_lines)
    rc = proc.returncode if not abort_reason else None
    return rc, log_text, abort_reason, current_page, total_pages


def _version_sort_key(path: Path) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(path))
    return tuple(int(n) for n in nums) if nums else (0,)


def find_ghostscript(custom_path: str = "") -> Path | None:
    """Sucht Ghostscript (gswin64c.exe / gswin32c.exe / gs) defensiv im System."""
    c_str = str(custom_path or "").strip()
    if c_str:
        cp = Path(c_str).expanduser()
        if cp.is_file():
            # Auf Windows stets Konsolen-Binary (gswin64c.exe / gswin32c.exe) bevorzugen
            if os.name == "nt":
                low = cp.name.lower()
                if low in ("gswin64.exe", "gswin32.exe"):
                    console_sibling = cp.with_name(f"{cp.stem}c{cp.suffix}")
                    if console_sibling.is_file():
                        return console_sibling
            return cp

    for exe_name in ("gswin64c", "gswin32c", "gs"):
        found = shutil.which(exe_name)
        if found:
            p = Path(found)
            if p.is_file():
                return p

    if os.name == "nt":
        roots: list[Path] = []
        for env_var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            val = os.environ.get(env_var, "").strip()
            if val:
                base = Path(val)
                roots.append(base / "gs")
                roots.append(base / "Programs" / "gs")
        candidates: list[Path] = []
        for root in roots:
            if not root.is_dir():
                continue
            for gs_dir in root.glob("gs*"):
                for name in ("gswin64c.exe", "gswin32c.exe"):
                    cand = gs_dir / "bin" / name
                    if cand.is_file():
                        candidates.append(cand)
        if candidates:
            candidates.sort(key=_version_sort_key, reverse=True)
            return candidates[0]
    return None


def get_ghostscript_version(gs_exe: Path | None) -> str:
    if gs_exe is None or not gs_exe.is_file():
        return ""
    try:
        res = subprocess.run(
            [str(gs_exe), "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=6,
            **_no_window_kwargs(),
        )
        if res.returncode == 0:
            return (res.stdout or res.stderr).strip().splitlines()[0].strip()
    except Exception:
        pass
    return ""


def _gs_icc_dir(gs_exe: Path | None) -> Path | None:
    if gs_exe is None:
        return None
    # Typical layout: C:\Program Files\gs\gs10.02.1\bin\gswin64c.exe -> ...\iccprofiles
    parent = gs_exe.resolve().parent
    for cand in (parent.parent / "iccprofiles", parent.parent / "share" / "ghostscript" / "iccprofiles"):
        if cand.is_dir():
            return cand
    return None


# ---------------------------------------------------------------------------
# ICC-Profil-Parser, -Suche & sicherer ZIP-Import (reine Stdlib)
# ---------------------------------------------------------------------------
def get_icc_dir(data_dir: Path) -> Path:
    icc_dir = Path(data_dir) / "icc"
    icc_dir.mkdir(parents=True, exist_ok=True)
    return icc_dir


def parse_icc_metadata(path: Path) -> tuple[str, str]:
    """
    Liest Farbraum (Bytes 16..20, z. B. 'CMYK', 'RGB ', 'GRAY') und den eingebetteten
    Profilnamen ('desc'-Tag) aus einer ICC-/ICM-Datei ohne externe Bibliotheken.
    """
    try:
        raw = path.read_bytes()
    except OSError:
        return "", path.stem
    if len(raw) < 132 or raw[36:40] != b"acsp":
        return "", path.stem

    color_space = raw[16:20].decode("ascii", errors="ignore").strip().upper()
    name = path.stem

    try:
        tag_count = struct.unpack(">I", raw[128:132])[0]
        pos = 132
        for _ in range(min(tag_count, 256)):
            if pos + 12 > len(raw):
                break
            sig = raw[pos : pos + 4]
            offset, size = struct.unpack(">II", raw[pos + 4 : pos + 12])
            pos += 12
            if sig == b"desc" and offset + size <= len(raw) and size >= 12:
                chunk = raw[offset : offset + size]
                tag_type = chunk[0:4]
                if tag_type == b"desc" and len(chunk) >= 12:
                    ascii_len = struct.unpack(">I", chunk[8:12])[0]
                    text = chunk[12 : 12 + max(0, ascii_len - 1)].decode("latin-1", errors="ignore").strip("\x00 ")
                    if text:
                        name = text
                elif tag_type == b"mluc" and len(chunk) >= 28:
                    rec_count, rec_size = struct.unpack(">II", chunk[8:16])
                    if rec_count >= 1 and rec_size >= 12:
                        str_len, str_off = struct.unpack(">II", chunk[20:28])
                        if str_off + str_len <= len(chunk):
                            text = chunk[str_off : str_off + str_len].decode("utf-16-be", errors="ignore").strip("\x00 ")
                            if text:
                                name = text
                break
    except Exception:
        pass

    return color_space, name


def guess_output_condition(name_or_filename: str) -> tuple[str, str]:
    """Ordnet bekannten ECI-/FOGRA-Profilnamen den passenden OutputConditionIdentifier zu."""
    low = str(name_or_filename or "").lower()
    if "fogra52" in low or ("pso" in low and "uncoated" in low and "v3" in low):
        return "FOGRA52", "PSO Uncoated v3 (FOGRA52)"
    if "fogra51" in low or ("pso" in low and "coated" in low and "v3" in low):
        return "FOGRA51", "PSO Coated v3 (FOGRA51)"
    if "fogra47" in low or ("uncoated" in low and "v2" in low):
        return "FOGRA47", "PSO Uncoated ISO12647 (FOGRA47)"
    if "fogra39" in low or "isocoated_v2" in low or "iso coated v2" in low:
        if "300" in low:
            return "FOGRA39", "ISO Coated v2 300% (ECI)"
        return "FOGRA39", "ISO Coated v2 (ECI)"
    if "uncoated" in low:
        return "FOGRA52", "PSO Uncoated v3 (FOGRA52)"
    if "coated" in low or "eci" in low:
        return "FOGRA39", "ISO Coated v2 300% (ECI)"
    if "swop" in low:
        return "CGATS TR001", "US Web Coated (SWOP)"
    return "FOGRA39", str(name_or_filename or "Commercial and specialty printing").strip() or "Commercial and specialty printing"


def discover_icc_profiles(data_dir: Path, gs_exe: Path | None = None) -> list[IccProfileInfo]:
    """Findet alle gültigen CMYK-ICC-Profile (Benutzerordner → Windows-Farbspeicher → GS-Fallback)."""
    found: list[IccProfileInfo] = []
    seen: set[Path] = set()

    def _scan_dir(folder: Path, source: str, is_fallback: bool = False) -> None:
        if not folder.is_dir():
            return
        for ext in ("*.icc", "*.icm", "*.ICC", "*.ICM"):
            for fp in sorted(folder.glob(ext)):
                try:
                    resolved = fp.resolve()
                except OSError:
                    resolved = fp
                if resolved in seen or not fp.is_file():
                    continue
                seen.add(resolved)
                cspace, desc = parse_icc_metadata(fp)
                if cspace != "CMYK":
                    continue
                cid, cdesc = guess_output_condition(f"{fp.name} {desc}")
                found.append(
                    IccProfileInfo(
                        path=fp,
                        name=desc,
                        color_space=cspace,
                        source=source,
                        is_fallback=is_fallback,
                        condition_id=cid,
                        condition_desc=cdesc,
                    )
                )

    _scan_dir(get_icc_dir(data_dir), "Benutzer-ICC", is_fallback=False)

    if os.name == "nt":
        win_dir = os.environ.get("WINDIR", r"C:\Windows")
        _scan_dir(Path(win_dir) / "System32" / "spool" / "drivers" / "color", "Windows", is_fallback=False)

    gs_icc = _gs_icc_dir(gs_exe)
    if gs_icc is not None:
        fallback_cmyk = gs_icc / "default_cmyk.icc"
        if fallback_cmyk.is_file():
            cspace, desc = parse_icc_metadata(fallback_cmyk)
            if cspace == "CMYK":
                found.append(
                    IccProfileInfo(
                        path=fallback_cmyk,
                        name=desc or "Ghostscript Default CMYK",
                        color_space="CMYK",
                        source="Ghostscript-Fallback",
                        is_fallback=True,
                        condition_id="FOGRA39",
                        condition_desc="Ghostscript Default CMYK (Test-Fallback)",
                    )
                )

    return found


def import_icc_or_zip(src_path: Path, target_icc_dir: Path) -> list[Path]:
    """
    Importiert eine einzelne .icc/.icm-Datei oder entpackt alle gültigen CMYK-Profile
    flach (Zip-Slip-sicher!) aus einem ECI-.zip-Archiv in den Benutzer-ICC-Ordner.
    """
    src = Path(src_path)
    if not src.is_file():
        raise FileNotFoundError(f"Datei nicht gefunden: {src}")

    target_icc_dir.mkdir(parents=True, exist_ok=True)
    imported: list[Path] = []
    ext = src.suffix.lower()

    if ext in (".icc", ".icm"):
        cspace, _ = parse_icc_metadata(src)
        if cspace != "CMYK":
            raise ValueError(
                f"Die Datei „{src.name}“ ist kein CMYK-ICC-Profil (erkannt: {cspace or 'ungültig'})."
            )
        dst = target_icc_dir / src.name
        if dst.resolve() != src.resolve():
            shutil.copy2(src, dst)
        imported.append(dst)
        return imported

    if ext == ".zip":
        with zipfile.ZipFile(src, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                member_name = Path(info.filename).name
                if not member_name or member_name.startswith(".") or member_name.startswith("__"):
                    continue
                if Path(member_name).suffix.lower() not in (".icc", ".icm"):
                    continue
                # Sicher gegen Zip-Slip: flacher Dateiname, kein Pfad-Traversal
                safe_name = re.sub(r'[<>:"/\\|?*]+', "_", member_name).strip()
                if not safe_name or safe_name in (".", ".."):
                    continue
                data = zf.read(info)
                if len(data) < 132 or data[36:40] != b"acsp":
                    continue
                if data[16:20].decode("ascii", errors="ignore").strip().upper() != "CMYK":
                    continue
                dst = (target_icc_dir / safe_name).resolve()
                if target_icc_dir.resolve() not in dst.parents:
                    continue
                dst.write_bytes(data)
                imported.append(dst)
        if not imported:
            raise ValueError(
                f"Im ZIP-Archiv „{src.name}“ wurden keine gültigen CMYK-ICC-Profile (.icc/.icm) gefunden."
            )
        return imported

    raise ValueError("Bitte eine .icc-, .icm- oder ECI-.zip-Datei auswählen.")


# ---------------------------------------------------------------------------
# Seitenbox-Geometrie & PostScript-Generatoren
# ---------------------------------------------------------------------------
def _ps_escape(text: str) -> str:
    """Escapet Strings sicher für PostScript-Klammerliterale (ASCII)."""
    clean = str(text or "").encode("ascii", errors="replace").decode("ascii")
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def compute_pdfx_boxes(
    page_w_pt: float,
    page_h_pt: float,
    bleed_mm: float = 0.0,
    bleed_mode: str = "add_margin",
    crop_marks: bool = False,
) -> PageBoxSpec:
    """
    Berechnet MediaBox, BleedBox, TrimBox sowie den Versatz (translate_x/y) in PostScript-Points.

    - bleed_mode == "add_margin": Quell-PDF ist Endformat; bei bleed_mm > 0 wird symmetrisch erweitert.
    - bleed_mode == "already_included": Quell-PDF enthält bereits Beschnitt (z. B. Typst bleed_mm);
      TrimBox wird um bleed_mm nach innen eingerückt.
    """
    bleed_mm = max(0.0, min(15.0, float(bleed_mm)))
    bleed_pt = bleed_mm * MM_TO_PT
    mark_pad_pt = (CROP_MARK_PAD_MM * MM_TO_PT) if crop_marks else 0.0

    if bleed_mode == "already_included":
        # Quelle ist bereits Bleed-Größe (W x H)
        eff_bleed = min(bleed_pt, max(0.0, min(page_w_pt, page_h_pt) * 0.25))
        media_w = page_w_pt + 2.0 * mark_pad_pt
        media_h = page_h_pt + 2.0 * mark_pad_pt
        tx = mark_pad_pt
        ty = mark_pad_pt
        bleed_box = (mark_pad_pt, mark_pad_pt, mark_pad_pt + page_w_pt, mark_pad_pt + page_h_pt)
        trim_box = (
            mark_pad_pt + eff_bleed,
            mark_pad_pt + eff_bleed,
            mark_pad_pt + page_w_pt - eff_bleed,
            mark_pad_pt + page_h_pt - eff_bleed,
        )
    else:
        # Quelle ist Endformat (W x H) -> ggf. +bleed_pt rundum erweitern
        media_w = page_w_pt + 2.0 * (bleed_pt + mark_pad_pt)
        media_h = page_h_pt + 2.0 * (bleed_pt + mark_pad_pt)
        tx = mark_pad_pt + bleed_pt
        ty = mark_pad_pt + bleed_pt
        bleed_box = (
            mark_pad_pt,
            mark_pad_pt,
            mark_pad_pt + page_w_pt + 2.0 * bleed_pt,
            mark_pad_pt + page_h_pt + 2.0 * bleed_pt,
        )
        trim_box = (
            mark_pad_pt + bleed_pt,
            mark_pad_pt + bleed_pt,
            mark_pad_pt + bleed_pt + page_w_pt,
            mark_pad_pt + bleed_pt + page_h_pt,
        )

    return PageBoxSpec(
        media_box=(0.0, 0.0, media_w, media_h),
        bleed_box=bleed_box,
        trim_box=trim_box,
        translate_x=tx,
        translate_y=ty,
        trim_w_mm=(trim_box[2] - trim_box[0]) * PT_TO_MM,
        trim_h_mm=(trim_box[3] - trim_box[1]) * PT_TO_MM,
        bleed_w_mm=(bleed_box[2] - bleed_box[0]) * PT_TO_MM,
        bleed_h_mm=(bleed_box[3] - bleed_box[1]) * PT_TO_MM,
    )


def _xml_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_pdfx_def_ps(
    *,
    standard_key: str,
    icc_ascii_path: str,
    title: str,
    output_condition_id: str,
    output_condition_desc: str,
) -> str:
    """Erzeugt die Ghostscript-pdfmark-Konfiguration für PDF/X-3:2002, X-3:2003, X-1a:2001 oder X-4."""
    spec = PDFX_STANDARDS.get(standard_key, PDFX_STANDARDS["pdfx3_2002"])
    gts_ver = _ps_escape(spec["gts_version"])
    gts_conf = _ps_escape(spec.get("gts_conformance", ""))
    ps_title = _ps_escape(title or "SchreibmaschinePY Dokument")
    ps_cid = _ps_escape(output_condition_id or "FOGRA39")
    ps_cdesc = _ps_escape(output_condition_desc or "ISO Coated v2 300% (ECI)")
    ps_icc = _ps_escape(icc_ascii_path)

    docinfo_lines = [
        f"[ /GTS_PDFXVersion ({gts_ver})",
    ]
    if gts_conf:
        docinfo_lines.append(f"  /GTS_PDFXConformance ({gts_conf})")
    docinfo_lines.extend(
        [
            f"  /Title ({ps_title})",
            "  /Trapped /False",
            "/DOCINFO pdfmark",
        ]
    )

    parts = [
        "%!",
        "\n".join(docinfo_lines),
        "",
        "[/_objdef {icc_PDFX} /type /stream /OBJ pdfmark",
        "[{icc_PDFX} << /N 4 >> /PUT pdfmark",
        f"[{{icc_PDFX}} ({ps_icc}) (r) file /PUT pdfmark",
        "",
        "[/_objdef {OutputIntent_PDFX} /type /dict /OBJ pdfmark",
        "[{OutputIntent_PDFX} <<",
        "  /Type /OutputIntent",
        "  /S /GTS_PDFX",
        f"  /OutputCondition ({ps_cdesc})",
        f"  /Info ({ps_cdesc})",
        f"  /OutputConditionIdentifier ({ps_cid})",
        "  /RegistryName (http://www.color.org)",
        "  /DestOutputProfile {icc_PDFX}",
        ">> /PUT pdfmark",
        "[{Catalog} <</OutputIntents [ {OutputIntent_PDFX} ]>> /PUT pdfmark",
    ]

    # Für PDF/X-3:2003 und PDF/X-4 zusätzlich XMP-Metadaten-Stream einbetten
    if standard_key in ("pdfx3_2003", "pdfx4"):
        xml_title = _xml_escape(title or "SchreibmaschinePY Dokument")
        if standard_key == "pdfx4":
            xmp_block = (
                '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
                '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
                ' <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
                '  <rdf:Description rdf:about=""'
                '   xmlns:pdfxid="http://www.npes.org/pdfx/ns/id/"'
                '   xmlns:dc="http://purl.org/dc/elements/1.1/"'
                '   xmlns:pdf="http://ns.adobe.com/pdf/1.3/">\n'
                '   <pdfxid:GTS_PDFXVersion>PDF/X-4</pdfxid:GTS_PDFXVersion>\n'
                '   <pdf:Trapped>False</pdf:Trapped>\n'
                f'   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">{xml_title}</rdf:li></rdf:Alt></dc:title>\n'
                '  </rdf:Description>\n'
                ' </rdf:RDF>\n'
                '</x:xmpmeta>\n'
                '<?xpacket end="w"?>'
            )
        else:
            xmp_block = (
                '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
                '<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
                ' <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
                '  <rdf:Description rdf:about=""'
                '   xmlns:pdfx="http://ns.adobe.com/pdfx/1.3/"'
                '   xmlns:dc="http://purl.org/dc/elements/1.1/"'
                '   xmlns:pdf="http://ns.adobe.com/pdf/1.3/">\n'
                '   <pdfx:GTS_PDFXVersion>PDF/X-3:2003</pdfx:GTS_PDFXVersion>\n'
                '   <pdfx:GTS_PDFXConformance>PDF/X-3:2003</pdfx:GTS_PDFXConformance>\n'
                '   <pdf:Trapped>False</pdf:Trapped>\n'
                f'   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">{xml_title}</rdf:li></rdf:Alt></dc:title>\n'
                '  </rdf:Description>\n'
                ' </rdf:RDF>\n'
                '</x:xmpmeta>\n'
                '<?xpacket end="w"?>'
            )
        ps_xmp = _ps_escape(xmp_block).replace("\n", "\\n")
        parts.extend(
            [
                "",
                "[/_objdef {xmp_PDFX} /type /stream /OBJ pdfmark",
                "[{xmp_PDFX} << /Type /Metadata /Subtype /XML >> /PUT pdfmark",
                f"[{{xmp_PDFX}} ({ps_xmp}) /PUT pdfmark",
                "[{Catalog} << /Metadata {xmp_PDFX} >> /PUT pdfmark",
            ]
        )

    return "\n".join(parts) + "\n"


def build_boxes_and_marks_ps(box: PageBoxSpec, crop_marks: bool = False) -> str:
    """Erzeugt PostScript-BeginPage/EndPage-Anweisungen für TrimBox, BleedBox und optionale Schnittmarken."""
    mb = box.media_box
    bb = box.bleed_box
    tb = box.trim_box

    lines = [
        "%!",
        "<<",
        "  /BeginPage {",
        "    pop",
        f"    {box.translate_x:.4f} {box.translate_y:.4f} translate",
        f"    [ /CropBox [{mb[0]:.4f} {mb[1]:.4f} {mb[2]:.4f} {mb[3]:.4f}]",
        f"      /BleedBox [{bb[0]:.4f} {bb[1]:.4f} {bb[2]:.4f} {bb[3]:.4f}]",
        f"      /TrimBox [{tb[0]:.4f} {tb[1]:.4f} {tb[2]:.4f} {tb[3]:.4f}]",
        "    /PAGE pdfmark",
        "  } bind",
    ]

    if crop_marks:
        # Feine 0.25-pt-Schnittmarken in 100 % K (bzw. Passermarken außerhalb BleedBox)
        tx0, ty0, tx1, ty1 = tb
        bx0, by0, bx1, by1 = bb
        gap = 3.0  # pt Abstand von BleedBox
        mlen = 14.0  # pt Strichlänge (~5 mm)
        lines.extend(
            [
                "  /EndPage {",
                "    exch pop 2 ne {",
                "      gsave",
                "      initmatrix",
                "      0 0 0 1 setcmykcolor",
                "      0.25 setlinewidth",
                # Unten links
                f"      {tx0:.4f} {by0 - gap:.4f} moveto {tx0:.4f} {max(1.0, by0 - gap - mlen):.4f} lineto stroke",
                f"      {bx0 - gap:.4f} {ty0:.4f} moveto {max(1.0, bx0 - gap - mlen):.4f} {ty0:.4f} lineto stroke",
                # Unten rechts
                f"      {tx1:.4f} {by0 - gap:.4f} moveto {tx1:.4f} {max(1.0, by0 - gap - mlen):.4f} lineto stroke",
                f"      {bx1 + gap:.4f} {ty0:.4f} moveto {min(mb[2] - 1.0, bx1 + gap + mlen):.4f} {ty0:.4f} lineto stroke",
                # Oben links
                f"      {tx0:.4f} {by1 + gap:.4f} moveto {tx0:.4f} {min(mb[3] - 1.0, by1 + gap + mlen):.4f} lineto stroke",
                f"      {bx0 - gap:.4f} {ty1:.4f} moveto {max(1.0, bx0 - gap - mlen):.4f} {ty1:.4f} lineto stroke",
                # Oben rechts
                f"      {tx1:.4f} {by1 + gap:.4f} moveto {tx1:.4f} {min(mb[3] - 1.0, by1 + gap + mlen):.4f} lineto stroke",
                f"      {bx1 + gap:.4f} {ty1:.4f} moveto {min(mb[2] - 1.0, bx1 + gap + mlen):.4f} {ty1:.4f} lineto stroke",
                "      grestore",
                "      true",
                "    } { false } ifelse",
                "  } bind",
            ]
        )

    lines.append(">> setpagedevice")
    return "\n".join(lines) + "\n"


def _parse_box_list(line: str) -> tuple[float, float, float, float] | None:
    m = re.search(r"\[\s*([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s*\]", line)
    if not m:
        return None
    return (float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)))


def query_pdf_page_boxes(pdf_path: Path, gs_exe: Path) -> list[dict[str, tuple[float, float, float, float]]]:
    """Liest MediaBox, BleedBox und TrimBox pro Seite zuverlässig über Ghostscript -dNODISPLAY aus."""
    src_p = Path(pdf_path).resolve()

    def _run_query(target_pdf: Path, permit_dir: Path) -> list[dict[str, tuple[float, float, float, float]]]:
        ps_code = (
            f"({target_pdf.as_posix()}) (r) file runpdfbegin "
            "1 1 pdfpagecount { "
            "  pdfgetpage "
            "  dup /MediaBox pget { (MB:) print == } if "
            "  dup /BleedBox pget { (BB:) print == } if "
            "  /TrimBox pget { (TB:) print == } if "
            "  (---PAGE---) = "
            "} for quit"
        )
        res = subprocess.run(
            [
                str(gs_exe),
                "-q",
                "-dNODISPLAY",
                "-dBATCH",
                "-dNOPAUSE",
                f"--permit-file-read={permit_dir.as_posix()}/",
                "-c",
                ps_code,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
            **_no_window_kwargs(),
        )
        pages: list[dict[str, tuple[float, float, float, float]]] = []
        current: dict[str, tuple[float, float, float, float]] = {}
        for ln in (res.stdout or "").splitlines():
            s = ln.strip()
            if s == "---PAGE---":
                if current:
                    pages.append(current)
                current = {}
            elif s.startswith("MB:"):
                b = _parse_box_list(s)
                if b:
                    current["MediaBox"] = b
            elif s.startswith("BB:"):
                b = _parse_box_list(s)
                if b:
                    current["BleedBox"] = b
            elif s.startswith("TB:"):
                b = _parse_box_list(s)
                if b:
                    current["TrimBox"] = b
        return pages

    # Bei reinem ASCII-Pfad direkt lesen (spart bei großen 200+ MB PDFs eine komplette Temp-Kopie)
    if _is_safe_ps_ascii_path(src_p):
        return _run_query(src_p, src_p.parent)

    with tempfile.TemporaryDirectory(prefix="smpy_qbox_") as td:
        tmp_dir = Path(td)
        tmp_pdf = tmp_dir / "q.pdf"
        shutil.copy2(src_p, tmp_pdf)
        return _run_query(tmp_pdf, tmp_dir)


def inspect_pdf_preflight(
    pdf_path: Path,
    gs_exe: Path | None = None,
    *,
    ebook_mode: bool = False,
    source_size_kb: float = 0.0,
) -> PreflightReport:
    """Führt einen leichten, rein lokalen Struktur-Preflight auf der fertigen PDF-Datei aus."""
    report = PreflightReport(
        pdf_path=Path(pdf_path),
        is_ebook_mode=bool(ebook_mode),
        source_size_kb=float(source_size_kb or 0.0),
    )
    if not report.pdf_path.is_file():
        report.warnings.append("Zieldatei existiert nicht.")
        return report

    raw = report.pdf_path.read_bytes()
    report.file_size_kb = len(raw) / 1024.0

    # PDF-Header (%PDF-1.x)
    hm = re.match(rb"%PDF-(\d+\.\d+)", raw[:32])
    if hm:
        report.pdf_version = hm.group(1).decode("ascii", errors="ignore")

    if ebook_mode:
        report.pdfx_version = "E-Book (RGB)"
    else:
        # GTS_PDFXVersion aus Info-Dictionary oder XMP
        m_x = re.search(rb"/GTS_PDFXVersion\s*\(([^)]+)\)", raw)
        if not m_x:
            m_x = re.search(rb"GTS_PDFXVersion>([^<]+)<", raw)
        if m_x:
            report.pdfx_version = m_x.group(1).decode("latin-1", errors="ignore").strip()
        else:
            report.warnings.append("Keine GTS_PDFXVersion-Kennung im PDF gefunden.")

        # OutputIntents & OutputCondition
        report.has_output_intent = b"/OutputIntents" in raw or b"/GTS_PDFX" in raw
        m_cond = re.search(rb"/OutputConditionIdentifier\s*\(([^)]+)\)", raw)
        m_info = re.search(rb"/OutputCondition\s*\(([^)]+)\)", raw)
        if m_cond and m_info:
            cid = m_cond.group(1).decode("latin-1", errors="ignore").strip()
            cinfo = m_info.group(1).decode("latin-1", errors="ignore").strip()
            report.output_condition = f"{cinfo} [{cid}]" if cid and cid not in cinfo else (cinfo or cid)
        elif m_cond:
            report.output_condition = m_cond.group(1).decode("latin-1", errors="ignore").strip()
        elif m_info:
            report.output_condition = m_info.group(1).decode("latin-1", errors="ignore").strip()

        if not report.has_output_intent:
            report.warnings.append("Kein eingebettetes OutputIntent-ICC-Profil erkannt.")

    # Seitenboxen über Ghostscript auslesen (präzise auch bei komprimierten Streams)
    if gs_exe is not None and gs_exe.is_file():
        try:
            pages = query_pdf_page_boxes(report.pdf_path, gs_exe)
            report.page_count = len(pages)
            if pages:
                p0 = pages[0]
                if "MediaBox" in p0:
                    mb = p0["MediaBox"]
                    report.media_w_mm = abs(mb[2] - mb[0]) * PT_TO_MM
                    report.media_h_mm = abs(mb[3] - mb[1]) * PT_TO_MM
                if "BleedBox" in p0:
                    bb = p0["BleedBox"]
                    report.bleed_w_mm = abs(bb[2] - bb[0]) * PT_TO_MM
                    report.bleed_h_mm = abs(bb[3] - bb[1]) * PT_TO_MM
                if "TrimBox" in p0:
                    tb = p0["TrimBox"]
                    report.trim_w_mm = abs(tb[2] - tb[0]) * PT_TO_MM
                    report.trim_h_mm = abs(tb[3] - tb[1]) * PT_TO_MM
                elif not ebook_mode:
                    report.warnings.append("Keine explizite TrimBox auf Seite 1 gefunden.")
        except Exception:
            pass

    if report.page_count == 0:
        # Einfacher Fallback-Zähler
        report.page_count = len(re.findall(rb"/Type\s*/Page\b", raw))

    return report


def default_pdfx_output_path(src_pdf: Path, standard_key: str) -> Path:
    suffix = PDFX_STANDARDS.get(standard_key, PDFX_STANDARDS["pdfx3_2002"])["suffix"]
    stem = src_pdf.stem
    for s in ("_pdfx3", "_pdfx1a", "_pdfx4", "_ebook"):
        if stem.endswith(s):
            stem = stem[: -len(s)]
            break
    return src_pdf.with_name(f"{stem}{suffix}.pdf")


def _format_abort_error(abort_reason: str, last_page: int, total_pages: int) -> str:
    page_hint = (
        f" (zuletzt bei Seite {last_page} von {total_pages})"
        if last_page > 0 and total_pages > 0
        else (f" (zuletzt bei Seite {last_page})" if last_page > 0 else "")
    )
    if abort_reason == "cancelled":
        return f"Ghostscript-Verarbeitung wurde abgebrochen{page_hint}."
    if abort_reason == "stall_timeout":
        return f"Ghostscript hat 5 Min. lang keinen Fortschritt mehr gemeldet{page_hint}."
    return f"Ghostscript hat das Gesamt-Zeitlimit (15 Min.) überschritten{page_hint}."


def convert_pdf_to_pdfx(
    src_pdf: Path,
    dst_pdf: Path,
    cfg: dict[str, Any],
    gs_exe: Path,
    *,
    title: str = "",
    on_progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> ConversionResult:
    """
    Konvertiert eine beliebige Quell-PDF über externes Ghostscript in eine druckfertige
    PDF/X-Datei (PDF/X-3:2002, PDF/X-3:2003, PDF/X-1a:2001 oder PDF/X-4) oder kompakte E-Book-PDF.
    Arbeitet strikt in einem ASCII-Temporärverzeichnis mit --permit-file-read und Live-Fortschritt.
    """
    src = Path(src_pdf)
    dst = Path(dst_pdf)
    if not src.is_file():
        return ConversionResult(ok=False, error_message=f"Quell-PDF nicht gefunden:\n{src}")
    if gs_exe is None or not gs_exe.is_file():
        return ConversionResult(ok=False, error_message="Ghostscript wurde nicht gefunden.")

    standard_key = str(cfg.get("standard") or "pdfx3_2002")
    if standard_key not in PDFX_STANDARDS:
        standard_key = "pdfx3_2002"
    std_meta = PDFX_STANDARDS[standard_key]
    is_ebook = standard_key == "ebook_email"

    def _report(cur: int, tot: int, msg: str) -> None:
        if callable(on_progress):
            try:
                on_progress(cur, tot, msg)
            except Exception:
                pass

    if is_ebook:
        image_dpi = max(72, min(600, int(cfg.get("image_dpi", 150) or 150)))
        mono_dpi = max(150, min(1200, int(cfg.get("mono_dpi", 300) or 300)))
        source_size_kb = src.stat().st_size / 1024.0
        _report(0, 0, "Bereite Quell-PDF für Ghostscript (E-Book / E-Mail) vor…")
        with tempfile.TemporaryDirectory(prefix="smpy_ebook_") as td:
            tmp_dir = Path(td)
            tmp_in = tmp_dir / "input.pdf"
            tmp_out = tmp_dir / "output.pdf"
            shutil.copy2(src, tmp_in)

            cmd = [
                str(gs_exe),
                "-dBATCH",
                "-dNOPAUSE",
                "-sDEVICE=pdfwrite",
                f"-dCompatibilityLevel={std_meta['pdf_level']}",
                "-dPDFSETTINGS=/ebook",
                "-dEmbedAllFonts=true",
                "-dSubsetFonts=true",
                "-dCompressFonts=true",
                "-dDetectDuplicateImages=false",
                "-dAutoRotatePages=/None",
                "-dAutoFilterColorImages=false",
                "-dColorImageFilter=/DCTEncode",
                "-dAutoFilterGrayImages=false",
                "-dGrayImageFilter=/DCTEncode",
                "-dDownsampleColorImages=true",
                f"-dColorImageResolution={image_dpi}",
                "-dColorImageDownsampleType=/Average",
                "-dDownsampleGrayImages=true",
                f"-dGrayImageResolution={image_dpi}",
                "-dGrayImageDownsampleType=/Average",
                "-dDownsampleMonoImages=true",
                f"-dMonoImageResolution={mono_dpi}",
                "-dMonoImageDownsampleType=/Subsample",
                f"-sOutputFile={tmp_out.as_posix()}",
                str(tmp_in),
            ]

            try:
                rc, log_text, abort_reason, last_page, total_pages = _run_ghostscript_monitored(
                    cmd,
                    on_progress=on_progress,
                    cancel_event=cancel_event,
                )
            except Exception as exc:
                return ConversionResult(ok=False, error_message=f"Ghostscript konnte nicht gestartet werden:\n{exc}")

            if abort_reason:
                return ConversionResult(
                    ok=False,
                    log_text=log_text,
                    error_message=_format_abort_error(abort_reason, last_page, total_pages),
                )

            if rc != 0 or not tmp_out.is_file() or tmp_out.stat().st_size < 100:
                return ConversionResult(
                    ok=False,
                    log_text=log_text,
                    error_message=(
                        f"Ghostscript-Komprimierung fehlgeschlagen (Exit-Code {rc}).\n"
                        f"{log_text[:600]}"
                    ).strip(),
                )

            _report(total_pages, total_pages, "Speichere fertige E-Book-PDF…")
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp_stage = dst.with_name(f".{dst.name}.tmp")
            try:
                shutil.copy2(tmp_out, tmp_stage)
                os.replace(tmp_stage, dst)
            finally:
                if tmp_stage.exists():
                    try:
                        tmp_stage.unlink()
                    except OSError:
                        pass

        _report(0, 0, "Prüfe Ergebnis-PDF (Preflight)…")
        report = inspect_pdf_preflight(
            dst,
            gs_exe=gs_exe,
            ebook_mode=True,
            source_size_kb=source_size_kb,
        )
        return ConversionResult(ok=True, output_path=dst, preflight=report, log_text=log_text)

    icc_raw = str(cfg.get("icc_profile_path") or "").strip()
    icc_path = Path(icc_raw) if icc_raw else None
    if icc_path is None or not icc_path.is_file():
        return ConversionResult(
            ok=False,
            error_message="Kein gültiges CMYK-ICC-Profil gewählt. Bitte zuerst ein ICC-Profil importieren oder auswählen.",
        )

    bleed_mm = float(cfg.get("bleed_mm", 0.0) or 0.0)
    bleed_mode = str(cfg.get("bleed_mode") or "add_margin")
    crop_marks = bool(cfg.get("crop_marks", False))
    preserve_k_black = bool(cfg.get("preserve_k_black", True))
    image_dpi = max(72, min(1200, int(cfg.get("image_dpi", 300) or 300)))
    mono_dpi = max(150, min(2400, int(cfg.get("mono_dpi", 1200) or 1200)))
    cond_id = str(cfg.get("output_condition_id") or "FOGRA39").strip() or "FOGRA39"
    cond_desc = str(cfg.get("output_condition_desc") or "ISO Coated v2 300% (ECI)").strip()

    _report(0, 0, f"Bereite Quell-PDF für {std_meta['gts_version']} vor…")
    with tempfile.TemporaryDirectory(prefix="smpy_pdfx_") as td:
        tmp_dir = Path(td)
        tmp_in = tmp_dir / "input.pdf"
        tmp_out = tmp_dir / "output.pdf"
        tmp_icc = tmp_dir / "profile.icc"
        shutil.copy2(src, tmp_in)
        shutil.copy2(icc_path, tmp_icc)

        if cancel_event is not None and cancel_event.is_set():
            return ConversionResult(ok=False, error_message="Ghostscript-Verarbeitung wurde abgebrochen.")

        _report(0, 0, "Lese Seitenformat der Quell-PDF…")
        try:
            src_pages = query_pdf_page_boxes(tmp_in, gs_exe)
        except Exception as exc:
            return ConversionResult(ok=False, error_message=f"Seitenformat der Quell-PDF konnte nicht gelesen werden:\n{exc}")

        if not src_pages or "MediaBox" not in src_pages[0]:
            return ConversionResult(ok=False, error_message="Die Quell-PDF enthält keine lesbaren Seiten.")

        mb0 = src_pages[0]["MediaBox"]
        page_w_pt = abs(mb0[2] - mb0[0])
        page_h_pt = abs(mb0[3] - mb0[1])
        box_spec = compute_pdfx_boxes(
            page_w_pt=page_w_pt,
            page_h_pt=page_h_pt,
            bleed_mm=bleed_mm,
            bleed_mode=bleed_mode,
            crop_marks=crop_marks,
        )

        def_ps = tmp_dir / "pdfx_def.ps"
        def_ps.write_text(
            build_pdfx_def_ps(
                standard_key=standard_key,
                icc_ascii_path=tmp_icc.as_posix(),
                title=title or src.stem,
                output_condition_id=cond_id,
                output_condition_desc=cond_desc,
            ),
            encoding="ascii",
        )

        boxes_ps = tmp_dir / "boxes_marks.ps"
        boxes_ps.write_text(build_boxes_and_marks_ps(box_spec, crop_marks=crop_marks), encoding="ascii")

        cmd = [
            str(gs_exe),
            "-dBATCH",
            "-dNOPAUSE",
            "-sDEVICE=pdfwrite",
            f"--permit-file-read={tmp_dir.as_posix()}/",
        ]

        if standard_key in ("pdfx3_2002", "pdfx1a_2001"):
            cmd.append("-dPDFX")
        else:
            cmd.append(f"-dCompatibilityLevel={std_meta['pdf_level']}")
            if standard_key == "pdfx3_2003":
                cmd.append("-dHaveTransparency=false")

        # Seitengröße + Boxen (nur FIXEDMEDIA wenn alle Seiten einheitlich sind, sonst dynamisch)
        uniform_pages = all(
            abs(abs(p["MediaBox"][2] - p["MediaBox"][0]) - page_w_pt) < 1.0
            and abs(abs(p["MediaBox"][3] - p["MediaBox"][1]) - page_h_pt) < 1.0
            for p in src_pages
            if "MediaBox" in p
        )
        if uniform_pages:
            cmd.extend(
                [
                    "-dFIXEDMEDIA",
                    f"-dDEVICEWIDTHPOINTS={box_spec.media_box[2]:.4f}",
                    f"-dDEVICEHEIGHTPOINTS={box_spec.media_box[3]:.4f}",
                ]
            )

        cmd.extend(
            [
                "-sColorConversionStrategy=CMYK",
                "-sProcessColorModel=DeviceCMYK",
                f"-sOutputICCProfile={tmp_icc.as_posix()}",
                "-dEmbedAllFonts=true",
                "-dSubsetFonts=true",
                "-dCompressFonts=true",
                "-dDetectDuplicateImages=false",
                "-dAutoRotatePages=/None",
                "-dBlackPtComp=1",
                "-dPreserveOverprintSettings=true",
                "-dDownsampleColorImages=true",
                f"-dColorImageResolution={image_dpi}",
                "-dColorImageDownsampleType=/Bicubic",
                "-dDownsampleGrayImages=true",
                f"-dGrayImageResolution={image_dpi}",
                "-dGrayImageDownsampleType=/Bicubic",
                "-dDownsampleMonoImages=true",
                f"-dMonoImageResolution={mono_dpi}",
                "-dMonoImageDownsampleType=/Subsample",
            ]
        )

        cmd.extend(
            [
                f"-sOutputFile={tmp_out.as_posix()}",
                str(def_ps),
                str(boxes_ps),
                str(tmp_in),
            ]
        )

        try:
            rc, log_text, abort_reason, last_page, total_pages = _run_ghostscript_monitored(
                cmd,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )
        except Exception as exc:
            return ConversionResult(ok=False, error_message=f"Ghostscript konnte nicht gestartet werden:\n{exc}")

        if abort_reason:
            return ConversionResult(
                ok=False,
                log_text=log_text,
                error_message=_format_abort_error(abort_reason, last_page, total_pages),
            )

        if rc != 0 or not tmp_out.is_file() or tmp_out.stat().st_size < 100:
            return ConversionResult(
                ok=False,
                log_text=log_text,
                error_message=(
                    f"Ghostscript-Konvertierung fehlgeschlagen (Exit-Code {rc}).\n"
                    f"{log_text[:600]}"
                ).strip(),
            )

        _report(total_pages, total_pages, "Speichere fertige Druck-PDF…")
        dst.parent.mkdir(parents=True, exist_ok=True)
        # Atomares Schreiben ans Ziel (auch wenn src == dst)
        tmp_stage = dst.with_name(f".{dst.name}.tmp")
        try:
            shutil.copy2(tmp_out, tmp_stage)
            os.replace(tmp_stage, dst)
        finally:
            if tmp_stage.exists():
                try:
                    tmp_stage.unlink()
                except OSError:
                    pass

    _report(0, 0, "Prüfe Ergebnis-PDF (Preflight)…")
    report = inspect_pdf_preflight(dst, gs_exe=gs_exe)
    if icc_path.name.lower() == "default_cmyk.icc":
        report.warnings.append(
            "Es wurde das Ghostscript-Fallback-Profil verwendet — für echte Druckereien bitte ein ECI-Profil (z. B. ISO Coated v2 300% oder PSO Uncoated v3) importieren."
        )
    if standard_key == "pdfx4":
        report.warnings.append(
            "PDF/X-4 Hinweis: Ghostscript validiert X-4 nicht nativ — vor großen Auflagen kurz im Druckerei-Preflight prüfen."
        )
    return ConversionResult(ok=True, output_path=dst, preflight=report, log_text=log_text)


# ---------------------------------------------------------------------------
# Hintergrund-Worker (QThread)
# ---------------------------------------------------------------------------
class _PrepressWorker(QThread):
    finishedResult = Signal(object)
    progressChanged = Signal(int, int, str)

    def __init__(self, src_pdf: Path, dst_pdf: Path, cfg: dict[str, Any], gs_exe: Path, title: str = ""):
        super().__init__()
        self._src = src_pdf
        self._dst = dst_pdf
        self._cfg = dict(cfg)
        self._gs = gs_exe
        self._title = title
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()
        terminate_all_ghostscript()

    def run(self) -> None:
        res = convert_pdf_to_pdfx(
            self._src,
            self._dst,
            self._cfg,
            self._gs,
            title=self._title,
            on_progress=lambda cur, tot, msg: self.progressChanged.emit(cur, tot, msg),
            cancel_event=self._cancel_event,
        )
        self.finishedResult.emit(res)


# ---------------------------------------------------------------------------
# Druckvorstufen-Dialog (nicht-modal, Theme-kompatibel)
# ---------------------------------------------------------------------------
class PrepressDialog(QDialog):
    configSaved = Signal()

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self._loading = False
        self._worker: _PrepressWorker | None = None
        self._profiles: list[IccProfileInfo] = []
        self._gs_exe: Path | None = None
        self._last_log: str = ""

        self.setWindowTitle("Druckvorstufe — PDF/X für Druckereien (Ghostscript)")
        self.resize(740, 740)
        self.setMinimumSize(640, 560)

        self._build_ui()
        self._load_state()
        self.apply_theme(getattr(ctx, "theme", None))

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 8, 4)
        layout.setSpacing(10)

        # --- 1. Ein- & Ausgabe ---
        grp_io = QGroupBox("1. PDF-Quelle & Zieldatei (Direkt-Aufbereitung)")
        io_form = QFormLayout(grp_io)
        io_form.setSpacing(7)

        src_row = QHBoxLayout()
        self.src_edit = QLineEdit()
        self.src_edit.setPlaceholderText("Fertige Typst- oder Buch-PDF auswählen…")
        btn_src = QPushButton("PDF wählen…")
        btn_src.clicked.connect(self._browse_src)
        src_row.addWidget(self.src_edit, stretch=1)
        src_row.addWidget(btn_src)
        io_form.addRow("Quell-PDF:", src_row)

        dst_row = QHBoxLayout()
        self.dst_edit = QLineEdit()
        self.dst_edit.setPlaceholderText("Wird automatisch als *_pdfx3.pdf vorgeschlagen…")
        btn_dst = QPushButton("Ziel…")
        btn_dst.clicked.connect(self._browse_dst)
        dst_row.addWidget(self.dst_edit, stretch=1)
        dst_row.addWidget(btn_dst)
        io_form.addRow("Ziel-PDF:", dst_row)

        self.chk_keep_orig = QCheckBox("Original-PDF beim Export-Haken behalten (separate *_pdfx-Datei erzeugen)")
        self.chk_keep_orig.toggled.connect(self._on_setting_changed)
        io_form.addRow("", self.chk_keep_orig)
        layout.addWidget(grp_io)

        # --- 2. Druck-Standard & CMYK-ICC-Profil ---
        grp_color = QGroupBox("2. Druckerei-Preset, PDF/X-Standard & CMYK-Profil")
        col_form = QFormLayout(grp_color)
        col_form.setSpacing(7)

        self.preset_combo = QComboBox()
        for key, pmeta in PRINT_PRESETS.items():
            self.preset_combo.addItem(pmeta["label"], userData=key)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        col_form.addRow("Preset:", self.preset_combo)

        self.std_combo = QComboBox()
        for key, smeta in PDFX_STANDARDS.items():
            self.std_combo.addItem(smeta["label"], userData=key)
        self.std_combo.currentIndexChanged.connect(self._on_standard_changed)
        col_form.addRow("PDF/X-Standard:", self.std_combo)

        self.std_note_lbl = QLabel("")
        self.std_note_lbl.setWordWrap(True)
        self.std_note_lbl.setObjectName("prepressHint")
        col_form.addRow("", self.std_note_lbl)

        icc_row = QHBoxLayout()
        self.icc_combo = QComboBox()
        self.icc_combo.currentIndexChanged.connect(self._on_icc_changed)
        btn_import_icc = QPushButton("ICC / ECI-ZIP importieren…")
        btn_import_icc.clicked.connect(self._import_icc_dialog)
        icc_row.addWidget(self.icc_combo, stretch=1)
        icc_row.addWidget(btn_import_icc)
        col_form.addRow("CMYK-ICC-Profil:", icc_row)

        cond_row = QHBoxLayout()
        self.cond_id_edit = QLineEdit()
        self.cond_id_edit.setMaximumWidth(130)
        self.cond_id_edit.setPlaceholderText("z. B. FOGRA39")
        self.cond_id_edit.editingFinished.connect(self._on_setting_changed)
        self.cond_desc_edit = QLineEdit()
        self.cond_desc_edit.setPlaceholderText("z. B. ISO Coated v2 300% (ECI)")
        self.cond_desc_edit.editingFinished.connect(self._on_setting_changed)
        cond_row.addWidget(self.cond_id_edit)
        cond_row.addWidget(self.cond_desc_edit, stretch=1)
        col_form.addRow("Ausgabebedingung:", cond_row)

        self.chk_k_black = QCheckBox("Reines Buchtext-Schwarz (100 % K) schützen statt 4-Farb-Buntschwarz")
        self.chk_k_black.toggled.connect(self._on_setting_changed)
        col_form.addRow("", self.chk_k_black)

        dpi_row = QHBoxLayout()
        self.spin_img_dpi = QSpinBox()
        self.spin_img_dpi.setRange(72, 1200)
        self.spin_img_dpi.setSingleStep(50)
        self.spin_img_dpi.setSuffix(" dpi")
        self.spin_img_dpi.valueChanged.connect(self._on_setting_changed)
        self.spin_mono_dpi = QSpinBox()
        self.spin_mono_dpi.setRange(150, 2400)
        self.spin_mono_dpi.setSingleStep(100)
        self.spin_mono_dpi.setSuffix(" dpi")
        self.spin_mono_dpi.valueChanged.connect(self._on_setting_changed)
        dpi_row.addWidget(QLabel("Bilder:"))
        dpi_row.addWidget(self.spin_img_dpi)
        dpi_row.addSpacing(12)
        dpi_row.addWidget(QLabel("Strichgrafik:"))
        dpi_row.addWidget(self.spin_mono_dpi)
        dpi_row.addStretch()
        col_form.addRow("Zielauflösung:", dpi_row)
        layout.addWidget(grp_color)

        # --- 3. Seitenrahmen & Beschnittzugabe ---
        grp_box = QGroupBox("3. Seitenrahmen (TrimBox / BleedBox) & Beschnittzugabe")
        box_form = QFormLayout(grp_box)
        box_form.setSpacing(7)

        bleed_row = QHBoxLayout()
        self.spin_bleed = QDoubleSpinBox()
        self.spin_bleed.setRange(0.0, 10.0)
        self.spin_bleed.setSingleStep(0.5)
        self.spin_bleed.setDecimals(1)
        self.spin_bleed.setSuffix(" mm")
        self.spin_bleed.valueChanged.connect(self._on_setting_changed)
        bleed_row.addWidget(self.spin_bleed)
        for quick_mm in (0.0, 2.0, 3.0):
            b = QPushButton(f"{quick_mm:g} mm")
            b.setMaximumWidth(56)
            b.clicked.connect(lambda _c=False, v=quick_mm: self.spin_bleed.setValue(v))
            bleed_row.addWidget(b)
        bleed_row.addStretch()
        box_form.addRow("Beschnittzugabe:", bleed_row)

        self.bleed_mode_combo = QComboBox()
        self.bleed_mode_combo.addItem(
            "Quell-PDF ist Endformat (Beschnitt-Sicherheitsrand symmetrisch ergänzen)",
            userData="add_margin",
        )
        self.bleed_mode_combo.addItem(
            "Quell-PDF enthält bereits Beschnitt (TrimBox um Beschnitt einrücken)",
            userData="already_included",
        )
        self.bleed_mode_combo.currentIndexChanged.connect(self._on_setting_changed)
        box_form.addRow("Beschnitt-Modus:", self.bleed_mode_combo)

        self.chk_typst_bleed = QCheckBox(
            "Beim Typst-Export-Haken Beschnitt (bleed_mm) direkt an die Buch-Vorlage übergeben"
        )
        self.chk_typst_bleed.toggled.connect(self._on_setting_changed)
        box_form.addRow("", self.chk_typst_bleed)

        self.chk_crop_marks = QCheckBox(
            "Schnittmarken außerhalb der BleedBox zeichnen (meist AUS für BoD / Online-Druckereien)"
        )
        self.chk_crop_marks.toggled.connect(self._on_setting_changed)
        box_form.addRow("", self.chk_crop_marks)
        layout.addWidget(grp_box)

        # --- 4. Einrichtung (Ghostscript & ECI-Download) + Preflight ---
        grp_env = QGroupBox("4. Einrichtung (Sidecar-Werkzeuge) & Preflight-Kurzbericht")
        env_v = QVBoxLayout(grp_env)
        env_v.setSpacing(7)

        gs_row = QHBoxLayout()
        self.gs_status_lbl = QLabel("")
        self.gs_status_lbl.setWordWrap(True)
        btn_gs_browse = QPushButton("Ghostscript wählen…")
        btn_gs_browse.clicked.connect(self._browse_gs)
        btn_gs_dl = QPushButton("Ghostscript-Download")
        btn_gs_dl.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GHOSTSCRIPT_DOWNLOAD_URL)))
        gs_row.addWidget(self.gs_status_lbl, stretch=1)
        gs_row.addWidget(btn_gs_browse)
        gs_row.addWidget(btn_gs_dl)
        env_v.addLayout(gs_row)

        icc_help_row = QHBoxLayout()
        btn_eci_dl = QPushButton("ECI-Profile direkt laden…")
        btn_eci_dl.setToolTip(
            "Lädt die offiziellen ECI-CMYK-Archive (ISO Coated v2 300%, PSO Uncoated v3 FOGRA52, "
            "PSO Coated v3) SHA-256-geprüft in deinen Benutzer-ICC-Ordner."
        )
        btn_eci_dl.clicked.connect(self._open_eci_downloader)
        btn_eci = QPushButton("eci.org im Browser")
        btn_eci.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ECI_DOWNLOAD_URL)))
        btn_icc_dir = QPushButton("ICC-Ordner öffnen")
        btn_icc_dir.clicked.connect(self._open_icc_dir)
        btn_rescan = QPushButton("Neu suchen")
        btn_rescan.clicked.connect(self._refresh_environment)
        icc_help_row.addWidget(btn_eci_dl)
        icc_help_row.addWidget(btn_eci)
        icc_help_row.addWidget(btn_icc_dir)
        icc_help_row.addWidget(btn_rescan)
        icc_help_row.addStretch()
        env_v.addLayout(icc_help_row)

        self.preflight_edit = QPlainTextEdit()
        self.preflight_edit.setReadOnly(True)
        self.preflight_edit.setMinimumHeight(115)
        self.preflight_edit.setPlaceholderText(
            "Hier erscheint nach der Konvertierung der Preflight-Kurzbericht "
            "(PDF/X-Standard, TrimBox, BleedBox, OutputIntent, Seitenzahl)…"
        )
        env_v.addWidget(self.preflight_edit)
        layout.addWidget(grp_env)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll, stretch=1)

        # Fortschritt & Aktionsleiste
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.hide()
        outer.addWidget(self.progress_bar)

        btn_row = QHBoxLayout()
        self.btn_open_out = QPushButton("Ziel-PDF öffnen")
        self.btn_open_out.setEnabled(False)
        self.btn_open_out.clicked.connect(self._open_result_pdf)
        self.btn_show_log = QPushButton("GS-Protokoll…")
        self.btn_show_log.setEnabled(False)
        self.btn_show_log.clicked.connect(self._show_gs_log)
        btn_row.addWidget(self.btn_open_out)
        btn_row.addWidget(self.btn_show_log)
        btn_row.addStretch()

        self.btn_convert = QPushButton("Jetzt nach PDF/X konvertieren")
        self.btn_convert.setDefault(True)
        self.btn_convert.clicked.connect(self._start_conversion)
        self.btn_cancel = QPushButton("Abbrechen")
        self.btn_cancel.hide()
        self.btn_cancel.clicked.connect(self._cancel_conversion)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)
        btn_row.addWidget(self.btn_convert)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(btn_close)
        outer.addLayout(btn_row)

    def _load_state(self) -> None:
        self._loading = True
        try:
            cfg = self._load_cfg()
            self._refresh_environment(selected_icc=str(cfg.get("icc_profile_path") or ""))

            self._set_combo_data(self.preset_combo, str(cfg.get("preset") or "bilderdruck_coated_300"))
            self._set_combo_data(self.std_combo, str(cfg.get("standard") or "pdfx3_2002"))
            self._update_standard_note()

            self.cond_id_edit.setText(str(cfg.get("output_condition_id") or "FOGRA39"))
            self.cond_desc_edit.setText(str(cfg.get("output_condition_desc") or "ISO Coated v2 300% (ECI)"))
            self.chk_k_black.setChecked(bool(cfg.get("preserve_k_black", True)))
            self.spin_img_dpi.setValue(int(cfg.get("image_dpi", 300) or 300))
            self.spin_mono_dpi.setValue(int(cfg.get("mono_dpi", 1200) or 1200))
            self.spin_bleed.setValue(float(cfg.get("bleed_mm", 3.0) or 0.0))
            self._set_combo_data(self.bleed_mode_combo, str(cfg.get("bleed_mode") or "add_margin"))
            self.chk_typst_bleed.setChecked(bool(cfg.get("typst_bleed", True)))
            self.chk_crop_marks.setChecked(bool(cfg.get("crop_marks", False)))
            self.chk_keep_orig.setChecked(bool(cfg.get("keep_original_pdf", True)))
            self._update_mode_controls()

            # Zuletzt exportiertes PDF vorbelegen, falls bekannt
            last_pdf = str(cfg.get("_last_src_pdf") or "").strip()
            if last_pdf and Path(last_pdf).is_file():
                self.src_edit.setText(last_pdf)
                self._sync_default_dst()
        finally:
            self._loading = False

    def _load_cfg(self) -> dict[str, Any]:
        cfg = dict(DEFAULT_CONFIG)
        loaded = self.ctx.load_config(DEFAULT_CONFIG)
        if isinstance(loaded, dict):
            cfg.update(loaded)
        return cfg

    def _collect_cfg(self) -> dict[str, Any]:
        cfg = self._load_cfg()
        cfg.update(
            {
                "preset": str(self.preset_combo.currentData() or "custom"),
                "standard": str(self.std_combo.currentData() or "pdfx3_2002"),
                "icc_profile_path": str(self.icc_combo.currentData() or ""),
                "output_condition_id": self.cond_id_edit.text().strip() or "FOGRA39",
                "output_condition_desc": self.cond_desc_edit.text().strip() or "ISO Coated v2 300% (ECI)",
                "bleed_mm": float(self.spin_bleed.value()),
                "bleed_mode": str(self.bleed_mode_combo.currentData() or "add_margin"),
                "crop_marks": self.chk_crop_marks.isChecked(),
                "preserve_k_black": self.chk_k_black.isChecked(),
                "typst_bleed": self.chk_typst_bleed.isChecked(),
                "keep_original_pdf": self.chk_keep_orig.isChecked(),
                "image_dpi": int(self.spin_img_dpi.value()),
                "mono_dpi": int(self.spin_mono_dpi.value()),
            }
        )
        return cfg

    def _save_state(self) -> None:
        if self._loading:
            return
        self.ctx.save_config(self._collect_cfg())
        self.configSaved.emit()

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _refresh_environment(self, selected_icc: str = "") -> None:
        cfg = self._load_cfg()
        self._gs_exe = find_ghostscript(str(cfg.get("ghostscript_path") or ""))
        if self._gs_exe is not None:
            ver = get_ghostscript_version(self._gs_exe)
            ver_txt = f" v{ver}" if ver else ""
            self.gs_status_lbl.setText(f"✓ Ghostscript{ver_txt}: {self._gs_exe}")
        else:
            self.gs_status_lbl.setText(
                "⚠ Ghostscript nicht gefunden — bitte installieren (z. B. über „Ghostscript-Download“ "
                "oder Zusatzprogramme_installieren.cmd) oder Pfad manuell wählen."
            )

        prev_sel = selected_icc or str(self.icc_combo.currentData() or "")
        self._profiles = discover_icc_profiles(self.ctx.data_dir, gs_exe=self._gs_exe)

        was_loading = self._loading
        self._loading = True
        try:
            self.icc_combo.clear()
            if not self._profiles:
                self.icc_combo.addItem("— Kein CMYK-ICC-Profil gefunden (bitte ECI-Profil importieren) —", userData="")
            else:
                for p in self._profiles:
                    self.icc_combo.addItem(p.display_label, userData=str(p.path))
                if prev_sel:
                    idx = self.icc_combo.findData(prev_sel)
                    if idx >= 0:
                        self.icc_combo.setCurrentIndex(idx)
        finally:
            self._loading = was_loading

        self._update_mode_controls()

    def _update_mode_controls(self) -> None:
        is_ebook = str(self.std_combo.currentData() or "pdfx3_2002") == "ebook_email"
        cmyk_enabled = not is_ebook
        for w in (
            self.icc_combo,
            self.cond_id_edit,
            self.cond_desc_edit,
            self.chk_k_black,
            self.spin_bleed,
            self.bleed_mode_combo,
            self.chk_typst_bleed,
            self.chk_crop_marks,
        ):
            w.setEnabled(cmyk_enabled)
        self.btn_convert.setText(
            "Kompakte E-Book-PDF erzeugen" if is_ebook else "Jetzt nach PDF/X konvertieren"
        )
        self.btn_convert.setEnabled(
            self._gs_exe is not None and (is_ebook or bool(self._profiles))
        )

    def _on_preset_changed(self) -> None:
        if self._loading:
            return
        key = str(self.preset_combo.currentData() or "custom")
        preset = PRINT_PRESETS.get(key)
        if not preset or key == "custom":
            self._save_state()
            return

        self._loading = True
        try:
            self._set_combo_data(self.std_combo, preset["standard"])
            self._update_standard_note()
            self.spin_bleed.setValue(float(preset["bleed_mm"]))
            self._set_combo_data(self.bleed_mode_combo, str(preset["bleed_mode"]))
            self.chk_crop_marks.setChecked(bool(preset["crop_marks"]))
            self.chk_k_black.setChecked(bool(preset["preserve_k_black"]))
            self.chk_typst_bleed.setChecked(bool(preset["typst_bleed"]))
            self.spin_img_dpi.setValue(int(preset["image_dpi"]))
            self.spin_mono_dpi.setValue(int(preset["mono_dpi"]))
            self.cond_id_edit.setText(str(preset["default_condition_id"]))
            self.cond_desc_edit.setText(str(preset["default_condition_desc"]))

            # Passendstes installiertes ICC-Profil für das Preset vorauswählen
            kws = tuple(preset.get("prefer_profile_keywords") or ())
            if kws and self._profiles:
                best_idx = -1
                for kw in kws:
                    for i, prof in enumerate(self._profiles):
                        hay = f"{prof.path.name} {prof.name}".lower()
                        if kw in hay and not prof.is_fallback:
                            best_idx = i
                            break
                    if best_idx >= 0:
                        break
                if best_idx >= 0:
                    self.icc_combo.setCurrentIndex(best_idx)
                    prof = self._profiles[best_idx]
                    self.cond_id_edit.setText(prof.condition_id)
                    self.cond_desc_edit.setText(prof.condition_desc)

            self._sync_default_dst()
            self._update_mode_controls()
        finally:
            self._loading = False
        self._save_state()

    def _on_standard_changed(self) -> None:
        self._update_standard_note()
        self._update_mode_controls()
        if not self._loading:
            self._sync_default_dst()
            self._save_state()

    def _update_standard_note(self) -> None:
        key = str(self.std_combo.currentData() or "pdfx3_2002")
        self.std_note_lbl.setText(PDFX_STANDARDS.get(key, PDFX_STANDARDS["pdfx3_2002"])["note"])

    def _on_icc_changed(self) -> None:
        if self._loading:
            return
        sel = str(self.icc_combo.currentData() or "")
        for p in self._profiles:
            if str(p.path) == sel:
                self.cond_id_edit.setText(p.condition_id)
                self.cond_desc_edit.setText(p.condition_desc)
                break
        self._save_state()

    def _on_setting_changed(self, *_args) -> None:
        if not self._loading:
            self._save_state()

    def _browse_src(self) -> None:
        start = self.src_edit.text().strip()
        if not start and self.ctx.project is not None:
            proj_root = getattr(self.ctx.project, "root_dir", getattr(self.ctx.project, "root", None))
            if proj_root:
                exp = Path(proj_root) / "export"
                start = str(exp if exp.is_dir() else proj_root)
        path, _ = QFileDialog.getOpenFileName(self, "Quell-PDF auswählen", start, "PDF-Dateien (*.pdf);;Alle Dateien (*)")
        if path:
            self.src_edit.setText(path)
            self._sync_default_dst()
            cfg = self._collect_cfg()
            cfg["_last_src_pdf"] = path
            self.ctx.save_config(cfg)

    def _sync_default_dst(self) -> None:
        src_str = self.src_edit.text().strip()
        if not src_str:
            return
        std_key = str(self.std_combo.currentData() or "pdfx3_2002")
        self.dst_edit.setText(str(default_pdfx_output_path(Path(src_str), std_key)))

    def _browse_dst(self) -> None:
        start = self.dst_edit.text().strip() or self.src_edit.text().strip()
        path, _ = QFileDialog.getSaveFileName(self, "Ziel-PDF speichern unter", start, "PDF-Dateien (*.pdf)")
        if path:
            self.dst_edit.setText(path)

    def _browse_gs(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Ghostscript-Programmdatei wählen (gswin64c.exe / gs)",
            str(self._gs_exe.parent) if self._gs_exe else "",
            "Ghostscript (gswin64c.exe gswin32c.exe gs);;Alle Dateien (*)",
        )
        if path:
            cfg = self._collect_cfg()
            cfg["ghostscript_path"] = path
            self.ctx.save_config(cfg)
            self._refresh_environment()
            self.configSaved.emit()

    def _import_icc_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "CMYK-ICC-Profil oder ECI-ZIP-Archiv importieren",
            "",
            "ICC-Profile & ECI-Archive (*.icc *.icm *.zip);;Alle Dateien (*)",
        )
        if not path:
            return
        try:
            imported = import_icc_or_zip(Path(path), get_icc_dir(self.ctx.data_dir))
        except Exception as exc:
            QMessageBox.warning(self, "ICC-Import fehlgeschlagen", str(exc))
            return

        # Bevorzuge ISO Coated v2 300% oder das erste importierte Profil
        preferred = imported[0]
        for p in imported:
            if "300" in p.name.lower() or "coated_v2" in p.name.lower() or "fogra52" in p.name.lower():
                preferred = p
                break
        self._refresh_environment(selected_icc=str(preferred))
        self._on_icc_changed()
        QMessageBox.information(
            self,
            "ICC-Import erfolgreich",
            f"{len(imported)} CMYK-Profil(e) in den Benutzer-ICC-Ordner übernommen:\n"
            + "\n".join(f"• {p.name}" for p in imported[:10]),
        )

    def _open_eci_downloader(self) -> None:
        from ui.resource_downloader_dialog import ResourceDownloaderDialog

        win = getattr(self.ctx, "window", None)
        settings = getattr(win, "settings", None)
        dlg = ResourceDownloaderDialog(
            settings,
            initial_category="icc",
            theme=getattr(self.ctx, "theme", None),
            user_data_dir=self.ctx.data_dir,
            parent=self,
        )
        dlg.exec()
        if dlg.downloaded_files:
            preferred = dlg.downloaded_files[0]
            for p in dlg.downloaded_files:
                if "300" in p.name.lower() or "fogra52" in p.name.lower():
                    preferred = p
                    break
            self._refresh_environment(selected_icc=str(preferred))
            self._on_icc_changed()

    def _open_icc_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_icc_dir(self.ctx.data_dir).resolve())))

    def _start_conversion(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        src_str = self.src_edit.text().strip()
        dst_str = self.dst_edit.text().strip()
        if not src_str:
            QMessageBox.warning(self, "Druckvorstufe", "Bitte zuerst eine Quell-PDF auswählen.")
            return
        if not dst_str:
            self._sync_default_dst()
            dst_str = self.dst_edit.text().strip()
        if self._gs_exe is None:
            QMessageBox.warning(self, "Ghostscript fehlt", "Bitte zuerst Ghostscript installieren oder den Pfad wählen.")
            return

        cfg = self._collect_cfg()
        is_ebook = str(cfg.get("standard") or "") == "ebook_email"
        if not is_ebook and not cfg.get("icc_profile_path"):
            QMessageBox.warning(self, "ICC-Profil fehlt", "Bitte zuerst ein CMYK-ICC-Profil auswählen oder importieren.")
            return
        self.ctx.save_config(cfg)

        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()
        self.btn_convert.setEnabled(False)
        self.btn_cancel.show()
        self.btn_cancel.setEnabled(True)
        self.preflight_edit.setPlainText(
            "Ghostscript erzeugt kompakte E-Book-PDF… bitte kurz warten."
            if is_ebook
            else "Ghostscript konvertiert PDF nach PDF/X… bitte kurz warten."
        )

        title = getattr(self.ctx.project, "title", "") if self.ctx.project else Path(src_str).stem
        self._worker = _PrepressWorker(Path(src_str), Path(dst_str), cfg, self._gs_exe, title=title)
        self._worker.progressChanged.connect(self._on_conversion_progress)
        self._worker.finishedResult.connect(self._on_conversion_done)
        self._worker.start()

    def _cancel_conversion(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self.btn_cancel.setEnabled(False)
            self.preflight_edit.setPlainText("Breche Ghostscript ab…")
            self._worker.cancel()

    def _on_conversion_progress(self, cur: int, tot: int, msg: str) -> None:
        if tot > 0:
            self.progress_bar.setRange(0, tot)
            self.progress_bar.setValue(min(cur, tot))
        else:
            self.progress_bar.setRange(0, 0)
        if msg:
            self.preflight_edit.setPlainText(msg)

    def _on_conversion_done(self, result: ConversionResult) -> None:
        self.progress_bar.hide()
        self.btn_cancel.hide()
        self._update_mode_controls()
        self._last_log = result.log_text or ""
        self.btn_show_log.setEnabled(bool(self._last_log))

        if not result.ok:
            self.btn_open_out.setEnabled(False)
            self.preflight_edit.setPlainText(f"Fehler:\n{result.error_message}")
            QMessageBox.critical(self, "Druckvorstufe fehlgeschlagen", result.error_message)
            return

        self.btn_open_out.setEnabled(result.output_path is not None and result.output_path.is_file())
        if result.preflight is not None:
            self.preflight_edit.setPlainText("✓ Konvertierung erfolgreich!\n\n" + result.preflight.format_summary())
        else:
            self.preflight_edit.setPlainText(f"✓ Druck-PDF erstellt:\n{result.output_path}")
        self.ctx.show_status(f"Druckvorstufe: {result.output_path.name if result.output_path else 'fertig'}")

    def _open_result_pdf(self) -> None:
        dst = Path(self.dst_edit.text().strip())
        if dst.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(dst.resolve())))

    def _show_gs_log(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("Ghostscript-Protokoll")
        box.setText("Ausgabe von Ghostscript:")
        box.setDetailedText(self._last_log or "(keine Ausgabe)")
        box.exec()

    def apply_theme(self, theme: Any) -> None:
        if theme is None:
            return
        btn_bg = getattr(theme, "button_bg", theme.paper_bg)
        inp_bg = getattr(theme, "input_bg", theme.paper_bg)
        inp_fg = getattr(theme, "input_fg", theme.text_fg)
        self.setStyleSheet(
            f"""
            QDialog, QScrollArea, QWidget {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLabel#prepressHint {{
                color: {theme.comment_fg};
                font-size: 11px;
            }}
            QGroupBox {{
                border: 1px solid {theme.toolbar_border};
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: bold;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: {theme.toolbar_fg};
            }}
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
                background-color: {inp_bg};
                color: {inp_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 10px;
            }}
            QPushButton:hover {{
                background-color: {theme.button_hover};
            }}
            """
        )

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(2500)
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Plugin-Registrierung (Plugin-API v2.1)
# ---------------------------------------------------------------------------
def register(ctx) -> None:
    state: dict[str, Any] = {"dialog": None}

    def _load_effective_cfg() -> dict[str, Any]:
        cfg = dict(DEFAULT_CONFIG)
        raw = ctx.load_config(DEFAULT_CONFIG)
        if isinstance(raw, dict):
            cfg.update(raw)
        return cfg

    def _ensure_icc_selected(cfg: dict[str, Any], gs_exe: Path | None) -> dict[str, Any]:
        icc_str = str(cfg.get("icc_profile_path") or "").strip()
        if icc_str and Path(icc_str).is_file():
            return cfg
        profs = discover_icc_profiles(ctx.data_dir, gs_exe=gs_exe)
        if profs:
            cfg = dict(cfg)
            cfg["icc_profile_path"] = str(profs[0].path)
            cfg["output_condition_id"] = profs[0].condition_id
            cfg["output_condition_desc"] = profs[0].condition_desc
        return cfg

    def _open_dialog(parent_override: QWidget | None = None) -> PrepressDialog:
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg._load_state()
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                return dlg
            except RuntimeError:
                state["dialog"] = None
        parent_w = parent_override if isinstance(parent_override, QWidget) else (
            ctx.window if isinstance(ctx.window, QWidget) else None
        )
        dlg = PrepressDialog(ctx, parent=parent_w)
        state["dialog"] = dlg
        dlg.show()
        return dlg

    def _on_theme_changed(theme: Any) -> None:
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg.apply_theme(theme)
            except RuntimeError:
                state["dialog"] = None

    def _on_unload() -> None:
        terminate_all_ghostscript()
        dlg = state.get("dialog")
        if dlg is not None:
            try:
                dlg.close()
                dlg.deleteLater()
            except RuntimeError:
                pass
            state["dialog"] = None

    # 1. Befehl in Plugins -> Werkzeuge & Befehlspalette (Strg+P)
    ctx.add_command(
        title="Druckvorstufe (PDF/X-3 / X-4 für Druckerei)…",
        callback=lambda: _open_dialog(),
        keywords="druckvorstufe pdfx pdf/x-3 pdf/x-4 cmyk ghostscript beschnitt bleed icc druckerei",
        category="Werkzeuge",
    )

    # 2. Komfort-Haken direkt im Export-Dialog (über generischen Plugin-API-v2.1-Hook)
    def _build_export_row(export_dlg: Any) -> dict[str, Any]:
        row_w = QWidget(export_dlg if isinstance(export_dlg, QWidget) else None)
        h = QHBoxLayout(row_w)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(8)

        cfg = _load_effective_cfg()
        chk = QCheckBox("Für Druckerei aufbereiten (PDF/X)")
        chk.setChecked(bool(cfg.get("export_hook_enabled", False)))

        info_lbl = QLabel("")
        info_lbl.setStyleSheet("font-size: 11px;")

        btn_cfg = QPushButton("Einstellungen…")
        btn_cfg.setMaximumWidth(115)

        h.addWidget(chk)
        h.addWidget(info_lbl, stretch=1)
        h.addWidget(btn_cfg)

        def _refresh_row_status() -> None:
            c = _load_effective_cfg()
            gs = find_ghostscript(str(c.get("ghostscript_path") or ""))
            std_k = str(c.get("standard") or "pdfx3_2002")
            std_short = PDFX_STANDARDS.get(std_k, PDFX_STANDARDS["pdfx3_2002"])["gts_version"]
            bleed_v = float(c.get("bleed_mm", 0.0) or 0.0)
            if gs is None:
                info_lbl.setText("⚠ Ghostscript nicht gefunden")
                chk.setToolTip("Ghostscript ist noch nicht installiert — klicke auf „Einstellungen…“.")
            elif std_k == "ebook_email":
                img_dpi = int(c.get("image_dpi", 150) or 150)
                info_lbl.setText(f"E-Book / E-Mail · {img_dpi} dpi · RGB kompakt")
                chk.setToolTip(
                    f"Erzeugt direkt nach dem Typst-Export eine kompakte Korrektur-PDF ({img_dpi} dpi, RGB) "
                    "für den E-Mail-Versand über Ghostscript (-dPDFSETTINGS=/ebook)."
                )
            else:
                c = _ensure_icc_selected(c, gs)
                icc_name = Path(str(c.get("icc_profile_path") or "")).stem or "kein ICC"
                info_lbl.setText(f"{std_short} · {bleed_v:g} mm · {icc_name}")
                chk.setToolTip(
                    f"Erzeugt direkt nach dem Typst-Export eine druckfertige {std_short}-Datei "
                    f"über Ghostscript ({icc_name})."
                )

        enabled_state: list[bool] = [bool(cfg.get("export_hook_enabled", False))]

        def _on_toggled(checked: bool) -> None:
            enabled_state[0] = bool(checked)
            c = _load_effective_cfg()
            c["export_hook_enabled"] = bool(checked)
            ctx.save_config(c)

        config_conn: list[Any] = [None]

        def _disconnect_config_signal(*_args: Any) -> None:
            conn = config_conn[0]
            if conn is not None:
                QObject.disconnect(conn)
                config_conn[0] = None

        def _open_from_export() -> None:
            dlg = _open_dialog(export_dlg if isinstance(export_dlg, QWidget) else None)
            _disconnect_config_signal()
            config_conn[0] = dlg.configSaved.connect(_refresh_row_status)

        row_w.destroyed.connect(_disconnect_config_signal)
        chk.toggled.connect(_on_toggled)
        btn_cfg.clicked.connect(_open_from_export)
        _refresh_row_status()

        def _apply_to_options(options: Any) -> None:
            if not chk.isChecked():
                return
            c = _load_effective_cfg()
            if str(c.get("standard") or "") == "ebook_email":
                return
            extra = getattr(options, "typst_extra_inputs", None)
            if not isinstance(extra, dict):
                return
            if bool(c.get("preserve_k_black", True)):
                extra["cmyk_black"] = "true"
            bleed_v = float(c.get("bleed_mm", 0.0) or 0.0)
            if bleed_v > 0.0 and bool(c.get("typst_bleed", True)):
                extra["bleed_mm"] = f"{bleed_v:g}"

        def _post_export(
            result_path: Path,
            fmt_key: str,
            options: Any,
            *,
            on_progress: Callable[[int, int, str], None] | None = None,
            cancel_event: threading.Event | None = None,
        ) -> tuple[Path | None, str] | None:
            if not enabled_state[0]:
                return None
            if fmt_key not in ("pdf_book", "pdf_letter"):
                return None
            c = _load_effective_cfg()
            gs = find_ghostscript(str(c.get("ghostscript_path") or ""))
            if gs is None:
                raise RuntimeError(
                    "Ghostscript wurde nicht gefunden — PDF-Nachbearbeitung übersprungen. "
                    "Bitte unter Plugins → Werkzeuge → Druckvorstufe einrichten."
                )
            std_key = str(c.get("standard") or "pdfx3_2002")
            is_ebook = std_key == "ebook_email"
            if not is_ebook:
                c = _ensure_icc_selected(c, gs)
            # Wenn Typst den Beschnitt bereits erzeugt hat, muss GS TrimBox einrücken statt nochmals erweitern
            eff_cfg = dict(c)
            if (
                not is_ebook
                and float(c.get("bleed_mm", 0.0) or 0.0) > 0.0
                and bool(c.get("typst_bleed", True))
                and fmt_key == "pdf_book"
            ):
                eff_cfg["bleed_mode"] = "already_included"

            dst_pdf = (
                default_pdfx_output_path(result_path, std_key)
                if bool(eff_cfg.get("keep_original_pdf", True))
                else result_path
            )
            res = convert_pdf_to_pdfx(
                result_path,
                dst_pdf,
                eff_cfg,
                gs,
                title=str(getattr(options, "title", "") or result_path.stem),
                on_progress=on_progress,
                cancel_event=cancel_event,
            )
            if not res.ok:
                raise RuntimeError(res.error_message or "Ghostscript-Konvertierung fehlgeschlagen.")

            # Letztes Quell-PDF für den Dialog merken
            saved_cfg = _load_effective_cfg()
            saved_cfg["_last_src_pdf"] = str(result_path)
            ctx.save_config(saved_cfg)

            heading = "Korrektur-PDF (E-Book / E-Mail):" if is_ebook else "Druckvorstufe (PDF/X):"
            note = f"{heading}\n" + (
                res.preflight.format_summary() if res.preflight else str(res.output_path)
            )
            return res.output_path, note

        return {
            "label": "Druckvorstufe:",
            "widget": row_w,
            "is_active": lambda: bool(enabled_state[0]),
            "on_format_changed": lambda _fmt: _refresh_row_status(),
            "apply_to_options": _apply_to_options,
            "post_export": _post_export,
        }

    ctx.register_export_dialog_hook(
        "druckvorstufe.pdfx",
        _build_export_row,
        formats=("pdf_book", "pdf_letter"),
    )

    ctx.on("on_theme_changed", _on_theme_changed)
    ctx.on_unload(_on_unload)
