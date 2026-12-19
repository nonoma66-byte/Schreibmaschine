"""
Lokales Text-Analyse-Paket `text_core` („Buch-Turbo“, Spec 022).

100 % optionales, lokales Brücken-Plugin (Kategorie "Lektorat", Modi publication & office)
für deterministische, prüfbare Text-Signale ohne Cloud-APIs und ohne generative
Umformulierungen:
- T0: Sidecar- & Modell-Manager unter `ctx.data_dir` (Vorab-Speicherplatzprüfung,
      fragmentfreies Entpacken, Speicherbalken, gezieltes Laden & Entfernen),
      warmer JSON-Lines-Sidecar-Client (`rust/text-core`) mit `stderr`-Drain-Schutz
      sowie zentrale Service-API (`ctx.register_service("text_core", ...)`).
- T6: Automatische `{lang=...}`-Erkennung für fremdsprachige Zitate (DE/EN/FR/LA/IT/ES)
      mit 1-Klick-Klammerung `[Zitat]{lang=xx}` und längentreuer Djot-Maskierung.
- T1: Stummer Komma-Lektor & Diktat-Glättung (quantisiertes ONNX INT8 + strikter
      Python-Diff-Filter, der garantiert niemals Wörter verändert).
- T4: Verwechslungs-Radar / Kontext-Rechtschreibung (`distilbert-base-german-cased`
      INT8 Fill-Mask) für klassische Stolperpaare (*das/dass*, *seid/seit*, *wieder/wider*,
      *viel/fiel*, *den/denn*, …).
- Vorbereiteter Katalog & Service-Vertrag für Etappe 3 (T2 Zero-Shot-NER, T3 Zeit-/Epochen-Finder)
  und Etappe 4 (T5 ProjektGedächtnis & Doppelungs-Radar).

Importiert null externe ML-Pakete im Nuitka-Kern (Verfassung Artikel 1–6 & 8).
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.settings import get_app_base_dir

PLUGIN_META = {
    "name": "Text-Analyse-Paket (text_core)",
    "version": "1.0",
    "category": "Lektorat",
    "modes": ["publication", "office"],
    "description": (
        "Lokales, modulares Text-Analyse-Paket („Buch-Turbo“) ohne Cloud und ohne "
        "generative Text-Umschreibung: Fremdsprachen-Erkennung ({lang=...}), "
        "stummer Komma-Lektor & Diktat-Glättung (T1), Verwechslungs-Radar (T4), "
        "Begriffs-/Orts-/Namen-Radar (T2 GLiNER), Zeit- & Epochen-Finder (T3), "
        "ProjektGedächtnis & Doppelungs-Radar (T5) sowie Sidecar- & Modell-Manager."
    ),
}

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_USER_AGENT = "SchreibmaschinePY/5.5 (+https://github.com/nonoma66-byte/Schreibmaschine)"
_DOWNLOAD_CHUNK_BYTES = 256 * 1024
_SIDECAR_EXE_NAME = "text-core-sidecar.exe" if os.name == "nt" else "text-core-sidecar"
_DEFAULT_CONFIG: dict[str, Any] = {
    "active_module": "t6_lang",
    "default_lang": "de",
    "highlight_hits": True,
    "min_words": 3,
    "min_chars": 16,
    "min_confidence": 0.56,
    "t1_min_confidence": 0.78,
    "t4_min_confidence": 0.82,
    "t4_min_margin": 0.45,
    "t2_labels": "Person, Ort, Fachterminus, Institution, Historisches Ereignis",
    "t2_threshold": 0.45,
    "t2_only_new": False,
    "t5_include_taxo": True,
    "custom_sidecar_path": "",
}

NER_LABEL_PRESETS: dict[str, list[str]] = {
    "Buch / Sachbuch": ["Person", "Ort", "Fachterminus", "Institution", "Historisches Ereignis"],
    "Roman / Belletristik": ["Person", "Ort", "Organisation", "Gegenstand", "Ereignis"],
    "BriefmaschinePY / Büro": ["Aktenzeichen", "Frist", "Ansprechpartner", "Organisation", "Ort"],
}

LANG_DISPLAY_NAMES: dict[str, str] = {
    "de": "Deutsch (de)",
    "en": "Englisch (en)",
    "fr": "Französisch (fr)",
    "la": "Latein (la)",
    "it": "Italienisch (it)",
    "es": "Spanisch (es)",
}

# Klassische deutsche Stolperpaare für T4 (Verwechslungs-Radar)
CONFUSABLE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("das", "dass"),
    ("seid", "seit"),
    ("wieder", "wider"),
    ("viel", "fiel"),
    ("den", "denn"),
    ("wen", "wenn"),
    ("in", "ihn"),
    ("im", "ihm"),
    ("tod", "tot"),
    ("lehre", "leere"),
    ("waise", "weise"),
)

_CONFUSABLE_LOOKUP: dict[str, tuple[str, ...]] = {}
for _grp in CONFUSABLE_GROUPS:
    for _w in _grp:
        _CONFUSABLE_LOOKUP[_w] = tuple(other for other in _grp if other != _w)

_RE_CONFUSABLE_WORD = re.compile(
    r"\b(" + "|".join(sorted(_CONFUSABLE_LOOKUP.keys(), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# -----------------------------------------------------------------------------
# 1. Kuratierter Modul-Katalog (T0–T6, MIT & Apache-2.0, verifizierte HF-URLs)
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class TextCoreCatalogItem:
    id: str
    code: str  # "T6", "T1", "T4", "T2/T3", "T5"
    title: str
    description: str
    size_hint: str
    size_bytes_est: int
    license_hint: str
    kind: str  # "builtin" | "model_files"
    stage: int  # 1..4
    capability: str = ""  # Sidecar-Capability ("punctuate", "confusables", "ner", "embed")
    files: tuple[tuple[str, str], ...] = ()  # (rel_filename, default_url)


TEXT_CORE_CATALOG: tuple[TextCoreCatalogItem, ...] = (
    TextCoreCatalogItem(
        id="t6_lang",
        code="T6",
        title="Fremdsprachen-Erkennung ({lang=…})",
        description=(
            "Erkennt fremdsprachige Zitate und Sätze (Englisch, Französisch, Latein, "
            "Italienisch, Spanisch) im deutschen Manuskript und klammert sie per Klick."
        ),
        size_hint="0 MB (eingebaut)",
        size_bytes_est=0,
        license_hint="MIT",
        kind="builtin",
        stage=1,
        capability="detect_lang",
    ),
    TextCoreCatalogItem(
        id="t1_punct",
        code="T1",
        title="Stummer Komma-Lektor & Diktat-Glättung",
        description=(
            "Quantisiertes INT8-ONNX-Zeichensetzungsmodell (punctuate-all-ONNX) "
            "für Komma-Hinweise und ruhige Diktat-Glättung — garantiert ohne Wortänderungen."
        ),
        size_hint="ca. 282 MB",
        size_bytes_est=296 * 1024 * 1024,
        license_hint="MIT",
        kind="model_files",
        stage=2,
        capability="punctuate",
        files=(
            (
                "model_int8.onnx",
                "https://huggingface.co/onnx-community/punctuate-all-ONNX/resolve/main/onnx/model_int8.onnx",
            ),
            (
                "tokenizer.json",
                "https://huggingface.co/onnx-community/punctuate-all-ONNX/resolve/main/tokenizer.json",
            ),
            (
                "config.json",
                "https://huggingface.co/onnx-community/punctuate-all-ONNX/resolve/main/config.json",
            ),
        ),
    ),
    TextCoreCatalogItem(
        id="t4_confusables",
        code="T4",
        title="Verwechslungs-Radar (das/dass, seid/seit, …)",
        description=(
            "Kompaktes deutsches Kontext-Modell (distilbert-base-german-cased INT8) "
            "prüft klassische Stolperpaare im Satzkontext als Ergänzung zu spylls."
        ),
        size_hint="ca. 89 MB",
        size_bytes_est=93 * 1024 * 1024,
        license_hint="Apache-2.0",
        kind="model_files",
        stage=2,
        capability="confusables",
        files=(
            (
                "model_int8.onnx",
                "https://huggingface.co/onnx-community/distilbert-base-german-cased-ONNX/resolve/main/onnx/model_int8.onnx",
            ),
            (
                "tokenizer.json",
                "https://huggingface.co/onnx-community/distilbert-base-german-cased-ONNX/resolve/main/tokenizer.json",
            ),
            (
                "config.json",
                "https://huggingface.co/onnx-community/distilbert-base-german-cased-ONNX/resolve/main/config.json",
            ),
        ),
    ),
    TextCoreCatalogItem(
        id="t2_ner",
        code="T2 + T3",
        title="Begriffs-, Orts-, Namen- & Zeit-Radar (GLiNER)",
        description=(
            "Zero-Shot-NER für Deutsch (gliner_multi-v2.1 INT8) mit freien Etiketten "
            "für lexikon.yaml, woerterbuch.txt, zeitschiene.yaml (T3: 0 MB extra) und BriefmaschinePY."
        ),
        size_hint="ca. 350 MB",
        size_bytes_est=366 * 1024 * 1024,
        license_hint="Apache-2.0",
        kind="model_files",
        stage=3,
        capability="ner",
        files=(
            (
                "model_int8.onnx",
                "https://huggingface.co/onnx-community/gliner_multi-v2.1/resolve/main/onnx/model_int8.onnx",
            ),
            (
                "tokenizer.json",
                "https://huggingface.co/onnx-community/gliner_multi-v2.1/resolve/main/tokenizer.json",
            ),
            (
                "gliner_config.json",
                "https://huggingface.co/onnx-community/gliner_multi-v2.1/resolve/main/gliner_config.json",
            ),
        ),
    ),
    TextCoreCatalogItem(
        id="t5_embed",
        code="T5+",
        title="ProjektGedächtnis & Doppelungs-Radar (Semantik-Upgrade)",
        description=(
            "Kompaktes mehrsprachiges Embedding-Modell (paraphrase-multilingual-MiniLM-L12-v2 INT8) "
            "für thematische Notiz-Echos (@key) und kapitelübergreifende Doppelungen "
            "(Basis-Index funktioniert bereits mit 0 MB)."
        ),
        size_hint="ca. 130 MB",
        size_bytes_est=138 * 1024 * 1024,
        license_hint="Apache-2.0",
        kind="model_files",
        stage=4,
        capability="embed",
        files=(
            (
                "model_int8.onnx",
                "https://huggingface.co/onnx-community/paraphrase-multilingual-MiniLM-L12-v2-ONNX/resolve/main/onnx/model_int8.onnx",
            ),
            (
                "tokenizer.json",
                "https://huggingface.co/onnx-community/paraphrase-multilingual-MiniLM-L12-v2-ONNX/resolve/main/tokenizer.json",
            ),
            (
                "config.json",
                "https://huggingface.co/onnx-community/paraphrase-multilingual-MiniLM-L12-v2-ONNX/resolve/main/config.json",
            ),
        ),
    ),
)

CATALOG_BY_ID: dict[str, TextCoreCatalogItem] = {item.id: item for item in TEXT_CORE_CATALOG}


# -----------------------------------------------------------------------------
# 2. Längentreue Djot-Maskierung (Artikel 6)
# -----------------------------------------------------------------------------

_MASK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL),          # YAML-Frontmatter
    re.compile(r"```.*?```", re.DOTALL),                           # Codeblöcke
    re.compile(r"\{%.*?%\}", re.DOTALL),                           # Lektorats-Notizen
    re.compile(r"`[^`\n]+`"),                                      # Inline-Code
    re.compile(r"\[[^\]\n]+\]\{[^{}\n]*\blang=[A-Za-z-]+[^{}\n]*\}"),  # Bereits mit {lang=...} getaggte Spannen
    re.compile(r"\{[^{}\n]*\}"),                                   # Djot-Attribute & Marker
    re.compile(r"\]\([^\)\n]+\)"),                                 # Linkziele inkl. Titel
    re.compile(r"https?://\S+"),                                   # URLs
    re.compile(r"^[ \t]*#{1,6}[ \t]+.*$", re.MULTILINE),           # Überschriftenzeilen
    re.compile(r"^[ \t]*:{3,}.*$", re.MULTILINE),                  # Container-Begrenzer
    re.compile(r"^[ \t]*-{3,}[ \t]*$", re.MULTILINE),              # Trennlinien
    re.compile(r"^[ \t]*\|.*\|[ \t]*$", re.MULTILINE),             # Tabellenzeilen
    re.compile(r"^\[\^[^\]]+\]:", re.MULTILINE),                   # Fußnoten-Präfix
)


def mask_djot_text(text: str) -> str:
    """Ersetzt geschützte Djot-Bereiche längentreu durch `\\x00` (Zeilenumbrüche bleiben erhalten)."""
    if not text:
        return ""
    buf = list(text)
    for pat in _MASK_PATTERNS:
        for m in pat.finditer(text):
            for idx in range(m.start(), m.end()):
                if buf[idx] not in ("\n", "\r"):
                    buf[idx] = "\x00"
    return "".join(buf)


def _doc_fingerprint(text: str) -> str:
    return f"{len(text)}:{hashlib.sha1(text.encode('utf-8', errors='replace')).hexdigest()[:16]}"


def _line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, max(0, pos)) + 1


def _extract_context(text: str, start: int, end: int, radius: int = 38) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    snippet = text[left:right].replace("\n", " ").strip()
    if left > 0:
        snippet = "…" + snippet
    if right < len(text):
        snippet = snippet + "…"
    return snippet


def format_bytes_human(num_bytes: int) -> str:
    value = max(0, int(num_bytes))
    if value < 1024:
        return f"{value} B"
    if value < 1024 * 1024:
        return f"{value / 1024:.1f} KB"
    if value < 1024 * 1024 * 1024:
        return f"{value / (1024 * 1024):.1f} MB"
    return f"{value / (1024 * 1024 * 1024):.2f} GB"


# -----------------------------------------------------------------------------
# 3. Speicher-, Platzprüfungs- & Bereinigungs-Manager (T0)
# -----------------------------------------------------------------------------


def _nearest_existing_dir(path: Path) -> Path:
    cur = path
    while not cur.exists() and cur != cur.parent:
        cur = cur.parent
    return cur


def check_free_disk_space(
    target_dir: Path,
    required_bytes: int,
    *,
    safety_multiplier: float = 1.25,
    extra_buffer_bytes: int = 80 * 1024 * 1024,
) -> tuple[bool, int, int]:
    """Prüft vor Downloads/Entpacken den freien Speicherplatz auf dem Ziellaufwerk."""
    probe = _nearest_existing_dir(target_dir)
    usage = shutil.disk_usage(probe)
    needed = int(max(0, required_bytes) * safety_multiplier) + max(0, extra_buffer_bytes)
    return (usage.free >= needed, int(usage.free), needed)


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for fname in files:
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                pass
    return total


class TextCoreStorage:
    """Verwaltet `bin/`, `models/` und `cache/` strikt unter `ctx.data_dir`."""

    def __init__(self, base_dir: Path, custom_sidecar_path: str = "") -> None:
        self.base_dir = Path(base_dir)
        self.bin_dir = self.base_dir / "bin"
        self.models_dir = self.base_dir / "models"
        self.cache_dir = self.base_dir / "cache"
        self.custom_sidecar_path = custom_sidecar_path.strip()

    def ensure_dirs(self) -> None:
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def dev_sidecar_candidates(self) -> list[Path]:
        """Findet im Entwickler-Checkout lokal gebaute `text-core-sidecar.exe`-Binaries."""
        candidates: list[Path] = []
        roots: list[Path] = []
        try:
            roots.append(get_app_base_dir())
        except Exception:
            pass
        try:
            roots.append(Path(__file__).resolve().parent.parent)
        except Exception:
            pass

        seen: set[Path] = set()
        for root in roots:
            for profile in ("release", "debug"):
                cand = root / "rust" / "text-core" / "target" / profile / _SIDECAR_EXE_NAME
                try:
                    resolved = cand.resolve()
                except OSError:
                    resolved = cand
                if resolved not in seen:
                    seen.add(resolved)
                    candidates.append(cand)
        return candidates

    def find_dev_sidecar(self) -> Path | None:
        for cand in self.dev_sidecar_candidates():
            if cand.is_file():
                return cand
        return None

    def find_sidecar_executable(self) -> tuple[Path | None, str]:
        """Liefert `(pfad, quelle)` mit Quelle in `installed | custom | dev_local | missing`."""
        installed = self.bin_dir / _SIDECAR_EXE_NAME
        if installed.is_file():
            return installed, "installed"
        if self.custom_sidecar_path:
            custom = Path(self.custom_sidecar_path)
            if custom.is_file():
                return custom, "custom"
        dev_bin = self.find_dev_sidecar()
        if dev_bin is not None:
            return dev_bin, "dev_local"
        return None, "missing"

    def model_dir(self, item_id: str) -> Path:
        return self.models_dir / item_id

    def is_model_installed(self, item_id: str) -> bool:
        item = CATALOG_BY_ID.get(item_id)
        if item is None:
            return False
        if item.kind == "builtin":
            return True
        mdir = self.model_dir(item_id)
        if not mdir.is_dir():
            return False
        if not item.files:
            return any(mdir.iterdir())
        for rel_name, _url in item.files:
            fpath = mdir / rel_name
            if fpath.is_file() and fpath.stat().st_size > 0:
                continue
            # Abwärtskompatibel für ältere ONNX-Namen
            if rel_name == "model_int8.onnx":
                alt = mdir / "model_quantized.onnx"
                if alt.is_file() and alt.stat().st_size > 0:
                    continue
            return False
        return True

    def get_model_size_bytes(self, item_id: str) -> int:
        item = CATALOG_BY_ID.get(item_id)
        if item is None or item.kind == "builtin":
            return 0
        return _dir_size_bytes(self.model_dir(item_id))

    def get_sidecar_size_bytes(self) -> int:
        return _dir_size_bytes(self.bin_dir)

    def get_cache_size_bytes(self) -> int:
        return _dir_size_bytes(self.cache_dir)

    def get_total_used_bytes(self) -> int:
        return (
            self.get_sidecar_size_bytes()
            + _dir_size_bytes(self.models_dir)
            + self.get_cache_size_bytes()
        )

    def get_free_disk_bytes(self) -> int:
        probe = _nearest_existing_dir(self.base_dir)
        return int(shutil.disk_usage(probe).free)

    def remove_sidecar(self) -> int:
        """Entfernt sämtliche Dateien im `bin/`-Ordner fragmentfrei."""
        freed = self.get_sidecar_size_bytes()
        if self.bin_dir.exists():
            shutil.rmtree(self.bin_dir, ignore_errors=False)
        self.bin_dir.mkdir(parents=True, exist_ok=True)
        return freed

    def remove_model(self, item_id: str) -> int:
        """Entfernt ein einzelnes Modellverzeichnis rückstandslos."""
        mdir = self.model_dir(item_id)
        freed = _dir_size_bytes(mdir)
        if mdir.exists():
            shutil.rmtree(mdir, ignore_errors=False)
        return freed

    def clear_cache(self) -> int:
        freed = self.get_cache_size_bytes()
        if self.cache_dir.exists():
            shutil.rmtree(self.cache_dir, ignore_errors=False)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return freed

    def install_sidecar_from_file(self, src_exe: Path) -> Path:
        """Kopiert ein lokal gebautes Sidecar-Binary sauber nach `bin/`."""
        src = Path(src_exe)
        if not src.is_file():
            raise FileNotFoundError(f"Sidecar-Datei nicht gefunden: {src}")
        size = src.stat().st_size
        ok, free_b, need_b = check_free_disk_space(
            self.base_dir, size, safety_multiplier=1.5, extra_buffer_bytes=20 * 1024 * 1024
        )
        if not ok:
            raise OSError(
                f"Nicht genügend Speicherplatz für Sidecar "
                f"(benötigt: {format_bytes_human(need_b)}, frei: {format_bytes_human(free_b)})."
            )
        self.ensure_dirs()
        self.remove_sidecar()
        target = self.bin_dir / _SIDECAR_EXE_NAME
        shutil.copy2(src, target)
        # Begleitende DLLs mitkopieren, falls vorhanden (z. B. onnxruntime.dll)
        for dll_name in ("onnxruntime.dll",):
            dll = src.parent / dll_name
            if dll.is_file():
                shutil.copy2(dll, self.bin_dir / dll_name)
        return target

    def install_sidecar_from_zip(self, zip_path: Path) -> Path:
        """Entpackt ein Sidecar-ZIP fragmentfrei (inkl. Zip-Slip- & Platzprüfung) nach `bin/`."""
        zpath = Path(zip_path)
        if not zpath.is_file():
            raise FileNotFoundError(f"ZIP-Archiv nicht gefunden: {zpath}")
        with zipfile.ZipFile(zpath, "r") as zf:
            uncompressed = sum(info.file_size for info in zf.infolist() if not info.is_dir())
            ok, free_b, need_b = check_free_disk_space(
                self.base_dir,
                uncompressed,
                safety_multiplier=2.0,
                extra_buffer_bytes=50 * 1024 * 1024,
            )
            if not ok:
                raise OSError(
                    f"Nicht genügend Speicherplatz zum Entpacken "
                    f"(benötigt: {format_bytes_human(need_b)}, frei: {format_bytes_human(free_b)})."
                )

            self.ensure_dirs()
            stage_dir = self.base_dir / f".bin_stage_{int(time.time() * 1000)}"
            stage_dir.mkdir(parents=True, exist_ok=True)
            try:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    fname = Path(info.filename).name
                    if not fname or fname in (".", ".."):
                        continue
                    lower = fname.lower()
                    if not (
                        lower == _SIDECAR_EXE_NAME.lower()
                        or lower.endswith((".dll", ".so", ".dylib", ".json", ".txt"))
                    ):
                        continue
                    dest = (stage_dir / fname).resolve()
                    if dest.parent != stage_dir.resolve():
                        raise ValueError(f"Unsicherer Archivpfad blockiert: {info.filename}")
                    with zf.open(info, "r") as src_f, open(dest, "wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)

                found_exe = stage_dir / _SIDECAR_EXE_NAME
                if not found_exe.is_file():
                    raise ValueError(f"Im Archiv wurde '{_SIDECAR_EXE_NAME}' nicht gefunden.")

                self.remove_sidecar()
                for child in stage_dir.iterdir():
                    shutil.move(str(child), str(self.bin_dir / child.name))
                return self.bin_dir / _SIDECAR_EXE_NAME
            finally:
                if stage_dir.exists():
                    shutil.rmtree(stage_dir, ignore_errors=True)


class TextCoreDownloadWorker(QThread):
    """Streamender Hintergrund-Downloader für einzelne `text_core`-Module mit `.part`-Hygiene."""

    progress = Signal(int, str)  # (prozent 0..100, status_text)
    finished_ok = Signal(str)    # item_id
    failed = Signal(str, str)    # (item_id, fehlermeldung)

    def __init__(self, storage: TextCoreStorage, item: TextCoreCatalogItem, parent=None) -> None:
        super().__init__(parent)
        self.storage = storage
        self.item = item
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        if not self.item.files:
            self.failed.emit(self.item.id, "Für dieses Modul sind keine Download-Dateien definiert.")
            return

        ok, free_b, need_b = check_free_disk_space(
            self.storage.base_dir,
            self.item.size_bytes_est,
            safety_multiplier=1.25,
            extra_buffer_bytes=80 * 1024 * 1024,
        )
        if not ok:
            self.failed.emit(
                self.item.id,
                f"Zu wenig freier Speicherplatz für „{self.item.title}“: "
                f"benötigt ca. {format_bytes_human(need_b)}, frei: {format_bytes_human(free_b)}.",
            )
            return

        self.storage.ensure_dirs()
        stage_dir = self.storage.models_dir / f".{self.item.id}.part"
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)
        stage_dir.mkdir(parents=True, exist_ok=True)

        try:
            total_files = len(self.item.files)
            downloaded_total = 0
            est_total = max(1, self.item.size_bytes_est)

            for idx, (rel_name, url) in enumerate(self.item.files, start=1):
                if self._cancel_event.is_set():
                    raise InterruptedError("Download vom Nutzer abgebrochen.")

                dest_path = stage_dir / rel_name
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                self.progress.emit(
                    min(99, int(downloaded_total * 100 / est_total)),
                    f"Lade Datei {idx}/{total_files}: {rel_name} …",
                )

                req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    with open(dest_path, "wb") as out_f:
                        while True:
                            if self._cancel_event.is_set():
                                raise InterruptedError("Download vom Nutzer abgebrochen.")
                            chunk = resp.read(_DOWNLOAD_CHUNK_BYTES)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            downloaded_total += len(chunk)
                            pct = min(99, int(downloaded_total * 100 / est_total))
                            self.progress.emit(
                                pct,
                                f"Lade {self.item.code} ({idx}/{total_files}): "
                                f"{format_bytes_human(downloaded_total)} …",
                            )

            final_dir = self.storage.model_dir(self.item.id)
            if final_dir.exists():
                shutil.rmtree(final_dir, ignore_errors=False)
            shutil.move(str(stage_dir), str(final_dir))
            self.progress.emit(100, f"{self.item.code} erfolgreich installiert.")
            self.finished_ok.emit(self.item.id)

        except InterruptedError as exc:
            shutil.rmtree(stage_dir, ignore_errors=True)
            self.failed.emit(self.item.id, str(exc))
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            shutil.rmtree(stage_dir, ignore_errors=True)
            self.failed.emit(self.item.id, f"Download fehlgeschlagen: {exc}")
        except Exception as exc:
            shutil.rmtree(stage_dir, ignore_errors=True)
            self.failed.emit(self.item.id, f"Unerwarteter Fehler: {exc}")


# -----------------------------------------------------------------------------
# 4. Warmer JSON-Lines-Sidecar-Client (mit Windows-stderr-Drain-Schutz)
# -----------------------------------------------------------------------------


class TextCoreSidecarClient:
    """Kapselt den persistenten JSON-Lines-Subprocess `text-core-sidecar.exe`."""

    def __init__(self, storage: TextCoreStorage) -> None:
        self.storage = storage
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._exe_path: Path | None = None
        self._req_id = 0
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=80)
        self._stdout_queue: queue.Queue[str | None] = queue.Queue()
        self._stdout_thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._cached_info: dict[str, Any] | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def last_stderr(self) -> str:
        return "\n".join(self._stderr_tail)

    def _start_readers(self, proc: subprocess.Popen[str]) -> None:
        self._stdout_queue = queue.Queue()
        self._stderr_tail.clear()

        def _drain_stdout() -> None:
            pipe = proc.stdout
            if pipe is None:
                self._stdout_queue.put(None)
                return
            try:
                for line in pipe:
                    self._stdout_queue.put(line)
            except Exception:
                pass
            finally:
                self._stdout_queue.put(None)

        def _drain_stderr() -> None:
            pipe = proc.stderr
            if pipe is None:
                return
            try:
                for line in pipe:
                    stripped = line.rstrip("\r\n")
                    if stripped:
                        self._stderr_tail.append(stripped)
            except Exception:
                pass

        self._stdout_thread = threading.Thread(
            target=_drain_stdout, name="text-core-stdout", daemon=True
        )
        self._stderr_thread = threading.Thread(
            target=_drain_stderr, name="text-core-stderr", daemon=True
        )
        self._stdout_thread.start()
        self._stderr_thread.start()

    def ensure_started(self) -> bool:
        with self._lock:
            exe_path, _source = self.storage.find_sidecar_executable()
            if exe_path is None:
                return False
            if self.is_running and self._exe_path == exe_path:
                return True
            self.stop()
            try:
                proc = subprocess.Popen(
                    [str(exe_path)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    creationflags=_SUBPROCESS_FLAGS,
                )
            except OSError:
                return False
            self._proc = proc
            self._exe_path = exe_path
            self._cached_info = None
            self._start_readers(proc)
            return True

    def request(
        self,
        cmd: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float = 30.0,
        retry_once: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            if not self.ensure_started():
                raise RuntimeError("text-core-sidecar ist nicht installiert.")

            assert self._proc is not None and self._proc.stdin is not None
            self._req_id += 1
            req_id = self._req_id
            msg: dict[str, Any] = {"id": req_id, "cmd": cmd}
            if payload:
                msg.update(payload)

            try:
                self._proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
                self._proc.stdin.flush()
            except OSError as exc:
                self.stop()
                if retry_once:
                    return self.request(cmd, payload, timeout=timeout, retry_once=False)
                raise RuntimeError(f"Sidecar-Schreibfehler: {exc}") from exc

            deadline = time.monotonic() + max(0.5, timeout)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.stop()
                    raise TimeoutError(f"Zeitüberschreitung bei Sidecar-Befehl '{cmd}'.")
                try:
                    raw_line = self._stdout_queue.get(timeout=remaining)
                except queue.Empty:
                    self.stop()
                    raise TimeoutError(f"Zeitüberschreitung bei Sidecar-Befehl '{cmd}'.")

                if raw_line is None:
                    err_tail = self.last_stderr()
                    self.stop()
                    if retry_once:
                        return self.request(cmd, payload, timeout=timeout, retry_once=False)
                    raise RuntimeError(
                        f"Sidecar wurde unerwartet beendet ({cmd})."
                        + (f" Details: {err_tail}" if err_tail else "")
                    )

                line = raw_line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if data.get("id") != req_id:
                    continue
                if not data.get("ok", False):
                    raise RuntimeError(str(data.get("error") or f"Sidecar-Fehler bei '{cmd}'"))
                return data.get("result") or {}

    def info(self, *, force_refresh: bool = False) -> dict[str, Any] | None:
        with self._lock:
            if self._cached_info is not None and self.is_running and not force_refresh:
                return dict(self._cached_info)
            if not self.ensure_started():
                return None
            try:
                res = self.request("info", timeout=5.0)
                self._cached_info = dict(res)
                return dict(res)
            except Exception:
                return None

    def unload_models(self) -> None:
        with self._lock:
            if self.is_running:
                try:
                    self.request("unload_models", timeout=3.0, retry_once=False)
                except Exception:
                    pass

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            self._exe_path = None
            self._cached_info = None
            if proc is None:
                return
            try:
                if proc.poll() is None and proc.stdin is not None:
                    self._req_id += 1
                    proc.stdin.write(
                        json.dumps({"id": self._req_id, "cmd": "shutdown"}) + "\n"
                    )
                    proc.stdin.flush()
                    proc.stdin.close()
                    try:
                        proc.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                        try:
                            proc.wait(timeout=1.0)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                else:
                    if proc.stdin is not None:
                        proc.stdin.close()
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            finally:
                for pipe in (proc.stdout, proc.stderr):
                    if pipe is not None:
                        try:
                            pipe.close()
                        except Exception:
                            pass


# -----------------------------------------------------------------------------
# 5. Pure-Python-Fallback für T6 (6 Sprachen: de/en/fr/la/it/es)
# -----------------------------------------------------------------------------

_PY_LANG_PROFILES: dict[str, dict[str, frozenset[str]]] = {
    "de": {
        "stop": frozenset({
            "der", "die", "das", "und", "nicht", "ist", "ein", "eine", "einer", "eines",
            "einem", "einen", "mit", "auf", "für", "sich", "auch", "wird", "werden", "wurde",
            "dass", "aber", "oder", "über", "nach", "aus", "von", "vom", "dem", "den", "des",
            "zu", "zum", "zur", "im", "am", "um", "bei", "noch", "wie", "nur", "wenn", "als",
            "sind", "war", "waren", "hat", "haben", "hatte", "kann", "können", "muss", "soll",
            "man", "wir", "ihr", "ich", "sie", "er", "es", "dies", "diese", "dieser", "dieses",
            "sehr", "mehr", "schon", "immer", "hier", "dort", "heute", "durch", "gegen", "ohne",
            "unter", "vor", "zwischen", "während", "weil", "obwohl", "jedoch", "denn", "doch",
            "sondern",
        }),
        "tri": frozenset({
            "sch", "ich", "ein", "der", "die", "und", "che", "den", "ten", "ung", "gen", "ver",
            "ber", "cht", "ter", "ere", "ach", "aus", "eit", "ste", "nte", "nde", "auf", "ges",
            "lic", "ige", "ern", "das", "mit", "vor", "ben", "ren", "nen", "ist", "ind",
        }),
        "end": frozenset({"ung", "keit", "heit", "lich", "isch", "chen", "lein", "schaft", "ieren"}),
    },
    "en": {
        "stop": frozenset({
            "the", "and", "that", "with", "for", "this", "from", "have", "has", "had", "they",
            "their", "them", "would", "could", "should", "which", "about", "into", "there",
            "been", "were", "was", "are", "you", "your", "not", "but", "what", "when", "where",
            "who", "how", "why", "will", "can", "all", "one", "two", "more", "some", "any",
            "only", "also", "very", "just", "than", "then", "now", "here", "out", "our", "its",
            "his", "her", "she", "him", "did", "does", "doing", "done", "between", "through",
            "without", "never", "always", "every", "other", "because", "while", "before", "after",
            "under", "over", "again", "world", "time", "people", "life", "nothing", "something",
            "everything", "however", "therefore", "although", "whether",
        }),
        "tri": frozenset({
            "the", "and", "ing", "her", "hat", "his", "tha", "ere", "for", "ent", "ion", "ter",
            "was", "you", "ith", "ver", "all", "wit", "thi", "tio", "eve", "oul", "ght", "our",
            "out", "whi", "ave", "hav", "hin", "ome", "rea", "are", "not", "but", "fro", "rom",
        }),
        "end": frozenset({"ing", "tion", "ment", "ness", "able", "ible", "ough", "ould", "ight", "ship"}),
    },
    "fr": {
        "stop": frozenset({
            "les", "des", "que", "qui", "une", "dans", "pour", "pas", "sur", "avec", "mais",
            "est", "sont", "nous", "vous", "cette", "tout", "tous", "plus", "comme", "aux", "été",
            "être", "fait", "faire", "ses", "ces", "par", "son", "sa", "leur", "leurs", "elle",
            "elles", "ils", "lui", "dont", "sans", "sous", "entre", "chez", "bien", "très",
            "aussi", "même", "encore", "toujours", "jamais", "rien", "autre", "autres", "peu",
            "temps", "monde", "vie", "homme", "jour", "fois", "peut", "faut", "avoir", "était",
            "avait", "après", "avant", "depuis", "pendant", "alors", "donc", "ainsi", "ceux",
            "celui", "celle", "quelle", "quel", "où", "quand", "pourquoi", "c'est", "d'un",
            "d'une", "l'homme", "n'est", "qu'il", "qu'elle",
        }),
        "tri": frozenset({
            "ent", "les", "ede", "des", "que", "ait", "ion", "par", "our", "eur", "est", "une",
            "dan", "ans", "pou", "pas", "sur", "ave", "vec", "mai", "ais", "tou", "ous", "com",
            "mme", "qui", "aux", "ell", "lle", "tre", "eau", "eux", "oin", "ain", "ien", "che",
        }),
        "end": frozenset({"ment", "tion", "eur", "euse", "aux", "eux", "oir", "ait", "aient", "ique"}),
    },
    "la": {
        "stop": frozenset({
            "est", "et", "non", "in", "ad", "ut", "cum", "sed", "quod", "qui", "quae", "quam",
            "per", "pro", "autem", "enim", "tamen", "inter", "omnes", "omnia", "omnium", "sunt",
            "erat", "erant", "esse", "fuit", "hoc", "haec", "hic", "ille", "illa", "illud",
            "illis", "sine", "sub", "ex", "ab", "si", "ne", "nec", "neque", "vel", "aut", "iam",
            "nunc", "semper", "dum", "ubi", "ibi", "quia", "ita", "ergo", "igitur", "quoque",
            "etiam", "tibi", "mihi", "nobis", "vobis", "meus", "tuus", "suus", "noster", "vester",
            "vita", "pax", "pacem", "bellum", "lex", "ius", "res", "rex", "deus", "dei", "homo",
            "homines", "tempus", "tempora", "mores", "alea", "iacta", "veni", "vidi", "vici",
            "dubio", "reo", "bono", "cogito", "sum", "carpe", "diem", "memento", "mori",
            "errare", "humanum", "mens", "sana", "corpore", "sano", "divide", "impera", "dura",
            "quis", "quid", "cui", "cur", "quot", "tot", "nihil", "nulla", "magna", "magnum",
            "veritas", "scientia", "potentia", "gloria", "mundi", "sic", "transit", "finis",
            "coronat", "opus", "vis", "para", "urbis", "orbis", "populus", "senatus", "roma",
            "patria", "terra", "aqua", "ignis", "animus", "anima", "corpus", "virtus", "fides",
            "spes", "amor", "vincit", "fortuna", "audaces", "iuvat", "ars", "longa", "brevis",
            "acta", "fabula", "plaudite", "vox", "populi", "salus", "suprema", "esto",
        }),
        "tri": frozenset({
            "que", "ium", "tur", "rum", "bus", "ent", "ant", "unt", "tis", "tus", "ter", "per",
            "pro", "con", "com", "qua", "qui", "quo", "est", "ess", "sse", "ita", "ati", "tio",
            "ion", "one", "nem", "tem", "rem", "sem", "eor", "ori", "ari", "eri", "iri", "mus",
        }),
        "end": frozenset({
            "orum", "arum", "ibus", "tur", "ntur", "mini", "isse", "andi", "endi", "tate",
            "tatis", "ius", "ium", "ae", "um", "em", "is", "us",
        }),
    },
    "it": {
        "stop": frozenset({
            "che", "non", "per", "una", "con", "della", "delle", "degli", "dello", "sono",
            "anche", "come", "questo", "questa", "questi", "queste", "dalla", "nella", "nelle",
            "nel", "sul", "sulla", "gli", "più", "tutto", "tutti", "tutte", "essere", "stato",
            "stata", "fatto", "tra", "fra", "dopo", "sempre", "molto", "solo", "dove", "quando",
            "perché", "ma", "se", "suo", "sua", "suoi", "loro", "noi", "voi", "lui", "lei",
            "ogni", "altro", "altra", "altri", "senza", "prima", "ancora", "così", "tempo",
            "mondo", "vita", "uomo", "giorno", "bene", "male", "può", "deve", "hanno", "era",
            "erano", "aveva", "quello", "quella", "cui", "chi", "cosa", "niente", "nulla",
        }),
        "tri": frozenset({
            "che", "ell", "lla", "per", "ion", "one", "ent", "ato", "ata", "tti", "tto", "gli",
            "con", "non", "del", "nel", "sul", "sta", "sto", "ere", "are", "ire", "zio", "nte",
            "ano", "ono", "ino", "ini", "chi", "cch", "ggi", "zz", "qu", "ue", "uo", "ia",
        }),
        "end": frozenset({"zione", "mente", "ezza", "ismo", "ista", "abile", "ibile", "avano", "erono"}),
    },
    "es": {
        "stop": frozenset({
            "que", "los", "las", "una", "uno", "un", "el", "por", "con", "para", "como", "pero",
            "más", "del", "este", "esta", "estos", "estas", "son", "está", "están", "sobre",
            "entre", "todo", "todos", "todas", "también", "muy", "desde", "hasta", "cuando",
            "donde", "porque", "sin", "sus", "ese", "esa", "esos", "ser", "fue", "fueron", "era",
            "hay", "tiene", "tienen", "puede", "pueden", "hacer", "hecho", "tiempo", "mundo",
            "vida", "hombre", "día", "siempre", "nunca", "nada", "algo", "otro", "otra", "otros",
            "mismo", "misma", "bien", "solo", "antes", "después", "aquí", "allí", "ahora", "así",
            "quien", "cual", "cuyo", "cuya", "quiero", "lugar", "nombre", "nos", "vos", "ellos",
            "ellas", "usted", "nuestro", "nuestra", "aunque", "sino", "entonces", "luego",
            "mientras", "contra", "hacia", "según",
        }),
        "tri": frozenset({
            "que", "ent", "ion", "ión", "ado", "ada", "los", "las", "con", "por", "par", "ara",
            "est", "sta", "del", "nde", "nte", "ero", "era", "ido", "ida", "cie", "ien", "uen",
            "cue", "tad", "dad", "men", "com", "omo", "tra", "res", "des", "esp", "aci", "cio",
        }),
        "end": frozenset({"ción", "sión", "miento", "mente", "dad", "tad", "able", "ible", "ando", "iendo"}),
    },
}

_RE_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:'[A-Za-zÀ-ÖØ-öø-ÿ]+)?")
_QUOTE_PAIRS: tuple[tuple[str, str], ...] = (
    ("„", "“"),
    ("“", "”"),
    ("»", "«"),
    ("«", "»"),
    ('"', '"'),
)


def classify_text_py(text: str) -> dict[str, Any]:
    """Leichtgewichtiger Pure-Python-Fallback zur Spracherkennung (DE/EN/FR/LA/IT/ES)."""
    words = [w.lower().strip("'") for w in _RE_WORD.findall(text)]
    raw_scores: dict[str, float] = {code: 0.0 for code in _PY_LANG_PROFILES}
    if not words:
        return {"lang": "de", "confidence": 0.0, "margin": 0.0, "scores": raw_scores}

    for ch in text:
        if ch in "äöüÄÖÜß":
            raw_scores["de"] += 3.5
        elif ch in "éèêëçœîôûÉÈÊÇ":
            raw_scores["fr"] += 2.6
            if ch in "èéòìù":
                raw_scores["it"] += 0.9
        elif ch in "àòìùÀÒÌÙ":
            raw_scores["it"] += 2.2
            if ch in "àù":
                raw_scores["fr"] += 1.6
        elif ch in "ñÑ¿¡":
            raw_scores["es"] += 4.5
        elif ch in "áíóúÁÍÓÚ":
            raw_scores["es"] += 2.2

    for w in words:
        if "'" in w:
            prefix = w.split("'", 1)[0]
            if prefix in ("l", "d", "j", "qu", "c", "n", "s", "m", "t"):
                raw_scores["fr"] += 2.4
                if prefix in ("l", "d", "un", "all", "dell", "nell"):
                    raw_scores["it"] += 1.6
            elif prefix in (
                "don", "can", "won", "isn", "aren", "wasn", "weren", "it",
                "that", "there", "i", "we", "they", "you", "he", "she",
            ):
                raw_scores["en"] += 2.4

        if "w" in w or "k" in w:
            raw_scores["de"] += 0.35
            raw_scores["en"] += 0.35
        if "ae" in w and "ä" not in w:
            raw_scores["la"] += 0.7

        tris = [w[i : i + 3] for i in range(len(w) - 2)] if len(w) >= 3 else []
        for code, prof in _PY_LANG_PROFILES.items():
            if w in prof["stop"]:
                raw_scores[code] += 3.2
            if len(w) >= 4:
                for end in prof["end"]:
                    if w.endswith(end):
                        raw_scores[code] += 1.1
                        break
            for tg in tris:
                if tg in prof["tri"]:
                    raw_scores[code] += 0.65

    total = sum(raw_scores.values())
    ranked = sorted(
        ((code, (score / total) if total > 0 else 0.0) for code, score in raw_scores.items()),
        key=lambda x: x[1],
        reverse=True,
    )
    best_lang, best_conf = ranked[0]
    second_conf = ranked[1][1] if len(ranked) > 1 else 0.0
    return {
        "lang": best_lang,
        "confidence": round(best_conf, 3),
        "margin": round(max(0.0, best_conf - second_conf), 3),
        "scores": {k: round(v, 3) for k, v in ranked},
    }


def _trim_span(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and (text[start].isspace() or text[start] == "\x00"):
        start += 1
    while end > start and (text[end - 1].isspace() or text[end - 1] == "\x00"):
        end -= 1
    return start, end


def _is_already_lang_tagged_py(text: str, end: int) -> bool:
    tail = text[end : end + 24].lstrip()
    return tail.startswith(("]{lang=", "{lang=", '"{lang=', "“{lang=", "«{lang="))


def detect_foreign_spans_py(
    masked_text: str,
    *,
    default_lang: str = "de",
    min_words: int = 3,
    min_chars: int = 16,
    min_confidence: float = 0.56,
) -> list[dict[str, Any]]:
    """Pure-Python-Spiegelung von `rust/text-core/src/lang.rs::detect_foreign_spans`."""
    default_norm = default_lang.strip().lower() or "de"
    n = len(masked_text)

    quote_spans: list[tuple[int, int]] = []
    i = 0
    while i < n:
        ch = masked_text[i]
        close = None
        for op, cl in _QUOTE_PAIRS:
            if ch == op:
                close = cl
                break
        if close is not None:
            j = i + 1
            found = None
            limit = min(n, i + 500)
            while j < limit:
                cj = masked_text[j]
                if cj in ("\n", "\x00"):
                    break
                if cj == close:
                    found = j
                    break
                j += 1
            if found is not None:
                if found > i + 1:
                    quote_spans.append((i + 1, found))
                i = found + 1
                continue
        i += 1

    sentence_spans: list[tuple[int, int]] = []

    def _flush(s0: int, e0: int) -> None:
        s, e = _trim_span(masked_text, s0, e0)
        if e <= s:
            return
        if any(s < qe and e > qs for qs, qe in quote_spans):
            return
        sentence_spans.append((s, e))

    seg_start = 0
    for idx, ch in enumerate(masked_text):
        if ch in ("\x00", "\n"):
            _flush(seg_start, idx)
            seg_start = idx + 1
        elif ch in ".!?":
            next_is_boundary = (
                idx + 1 >= n
                or masked_text[idx + 1].isspace()
                or masked_text[idx + 1] in '"“”«»)]'
            )
            if next_is_boundary:
                _flush(seg_start, idx + 1)
                seg_start = idx + 1
    _flush(seg_start, n)

    candidates = [(s, e, True) for s, e in quote_spans] + [
        (s, e, False) for s, e in sentence_spans
    ]
    candidates.sort(key=lambda t: t[0])

    results: list[dict[str, Any]] = []
    for raw_s, raw_e, is_quote in candidates:
        s, e = _trim_span(masked_text, raw_s, raw_e)
        if e <= s or _is_already_lang_tagged_py(masked_text, e):
            continue
        seg = masked_text[s:e]
        if "\x00" in seg:
            continue

        words = _RE_WORD.findall(seg)
        eff_min_words = max(3, min_words) if is_quote else max(4, min_words)
        eff_min_chars = min(14, min_chars) if is_quote else max(20, min_chars)
        if len(words) < eff_min_words or (e - s) < eff_min_chars:
            continue

        cls = classify_text_py(seg)
        if cls["lang"] == default_norm:
            continue

        default_score = float(cls["scores"].get(default_norm, 0.0))
        eff_conf = max(0.42, min_confidence - 0.12) if is_quote else max(0.48, min_confidence)
        min_margin = 0.14 if is_quote else 0.18
        if (
            cls["confidence"] >= eff_conf
            and cls["margin"] >= min_margin
            and (cls["confidence"] - default_score) >= min_margin
        ):
            preview = seg if len(seg) <= 90 else seg[:87] + "…"
            results.append(
                {
                    "start": s,
                    "end": e,
                    "length": e - s,
                    "lang": cls["lang"],
                    "confidence": cls["confidence"],
                    "margin": cls["margin"],
                    "preview": preview,
                }
            )
    return results


# -----------------------------------------------------------------------------
# 6. T1 Strikter Diff-Filter & T4 Kandidaten-Extraktion (Artikel 6)
# -----------------------------------------------------------------------------

_RE_WORD_TOKENS_ONLY = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+")
_PUNCT_BLOCK_FOLLOWING = frozenset({
    ",", ".", "!", "?", ";", ":", "—", "–", "(", ")", "[", "]", "{", "}",
    "„", "“", "”", "»", "«", '"', "\n", "\r", "\x00",
})


@dataclass
class TextSuggestion:
    module_id: str  # "t6_lang" | "t1_punct" | "t4_confusables"
    start: int
    end: int
    line: int
    original: str
    replacement: str
    reason: str
    confidence: float
    badge: str = ""
    context: str = ""
    engine: str = "sidecar"

    @property
    def fingerprint(self) -> tuple[str, int, str, str]:
        return (self.module_id, self.start, self.original, self.replacement)


@dataclass
class LanguageSpan:
    start: int
    end: int
    line: int
    lang: str
    confidence: float
    original: str
    replacement: str
    context: str
    engine: str  # "sidecar" | "python"

    @property
    def fingerprint(self) -> tuple[str, int, str]:
        return (self.lang, self.start, self.original)

    def to_suggestion(self) -> TextSuggestion:
        lang_name = LANG_DISPLAY_NAMES.get(self.lang, self.lang)
        return TextSuggestion(
            module_id="t6_lang",
            start=self.start,
            end=self.end,
            line=self.line,
            original=self.original,
            replacement=self.replacement,
            reason=f"Fremdsprache erkannt: {lang_name}",
            confidence=self.confidence,
            badge=self.lang.upper(),
            context=self.context,
            engine=self.engine,
        )


def _match_case(word: str, target_lower: str) -> str:
    """Übernimmt Groß-/Kleinschreibung des Originals (z. B. 'Das' -> 'Dass', 'DAS' -> 'DASS')."""
    if word.isupper() and len(word) > 1:
        return target_lower.upper()
    if word and word[0].isupper():
        return target_lower[0].upper() + target_lower[1:]
    return target_lower


def filter_punctuation_predictions(
    text: str,
    predictions: list[dict[str, Any]],
    *,
    min_confidence: float = 0.78,
) -> list[TextSuggestion]:
    """
    Strikter Python-Diff-Filter für T1 (Artikel 6):
    Lässt ausschließlich Komma-Einfügungen und eindeutige Fragezeichen-Ausreißer durch.
    Garantiert 0 Wortänderungen.
    """
    suggestions: list[TextSuggestion] = []
    text_len = len(text)
    if not text or not predictions:
        return suggestions

    for idx, pred in enumerate(predictions):
        s = int(pred.get("start", -1))
        e = int(pred.get("end", -1))
        word = str(pred.get("word", ""))
        label = str(pred.get("label", "0")).strip()
        existing = str(pred.get("existing", "")).strip()
        prob = float(pred.get("prob", 0.0))

        if s < 0 or e <= s or e > text_len:
            continue
        actual_word = text[s:e]
        # Exakter Wort-Abgleich: niemals fremde Positionen anfassen
        if actual_word != word:
            continue

        # Nächstes sichtbares Zeichen nach dem Wort prüfen
        after_ch = text[e] if e < text_len else "\n"
        next_word = str(predictions[idx + 1].get("word", "")) if idx + 1 < len(predictions) else ""

        # Fall 1: Fehlendes Komma einfügen
        if label == "," and not existing and prob >= min_confidence:
            if after_ch in _PUNCT_BLOCK_FOLLOWING:
                continue
            # Kein Komma am Satz-/Absatzende
            if not next_word:
                continue
            # Prüfen, ob zwischen diesem und dem nächsten Wort ein Zeilenumbruch oder Sonderzeichen liegt
            next_start = int(predictions[idx + 1].get("start", text_len))
            gap = text[e:next_start]
            if "\n" in gap or any(c in gap for c in "—–([{\"„»;:!?"):
                continue
            # Im Deutschen ist Komma vor 'und'/'oder' meist optional -> nur bei sehr hoher Sicherheit
            if next_word.lower() in ("und", "oder", "sowie") and prob < 0.90:
                continue

            replacement = f"{actual_word},"
            # Zusätzliche Diff-Garantie: Wortstrom bleibt absolut identisch
            if _RE_WORD_TOKENS_ONLY.findall(actual_word) != _RE_WORD_TOKENS_ONLY.findall(replacement):
                continue

            suggestions.append(
                TextSuggestion(
                    module_id="t1_punct",
                    start=s,
                    end=e,
                    line=_line_number_at(text, s),
                    original=actual_word,
                    replacement=replacement,
                    reason=f"Fehlendes Komma nach „{actual_word}“ (vor „{next_word}“)",
                    confidence=prob,
                    badge="KOMMA",
                    context=_extract_context(text, s, e),
                    engine="sidecar",
                )
            )
            continue

        # Fall 2: Offensichtlicher Fragezeichen-Ausreißer (Punkt statt Fragezeichen bei >= 92 %)
        if label == "?" and existing == "." and prob >= max(0.92, min_confidence):
            if e < text_len and text[e] == ".":
                orig_span = text[s : e + 1]
                repl_span = f"{actual_word}?"
                if _RE_WORD_TOKENS_ONLY.findall(orig_span) == _RE_WORD_TOKENS_ONLY.findall(repl_span):
                    suggestions.append(
                        TextSuggestion(
                            module_id="t1_punct",
                            start=s,
                            end=e + 1,
                            line=_line_number_at(text, s),
                            original=orig_span,
                            replacement=repl_span,
                            reason="Satzzeichen-Ausreißer: Fragezeichen statt Punkt erwartet",
                            confidence=prob,
                            badge="SATZZEICHEN",
                            context=_extract_context(text, s, e + 1),
                            engine="sidecar",
                        )
                    )

    return suggestions


def reconstruct_punctuated_transcript(
    raw_text: str,
    predictions: list[dict[str, Any]],
    *,
    min_confidence: float = 0.72,
) -> str:
    """
    Glättet fehlende Kommas/Satzpunkte in einem Whisper-Rohtranskript (vor Djot-Markern).
    Strikter Wort-Integritäts-Check garantiert: Kein einziges Wort darf verändert werden.
    """
    if not raw_text or not predictions:
        return raw_text

    edits: list[tuple[int, int, str]] = []
    text_len = len(raw_text)

    for idx, pred in enumerate(predictions):
        s = int(pred.get("start", -1))
        e = int(pred.get("end", -1))
        word = str(pred.get("word", ""))
        label = str(pred.get("label", "0")).strip()
        existing = str(pred.get("existing", "")).strip()
        prob = float(pred.get("prob", 0.0))

        if s < 0 or e <= s or e > text_len or raw_text[s:e] != word:
            continue
        if existing:
            continue
        after_ch = raw_text[e] if e < text_len else "\n"
        if after_ch in _PUNCT_BLOCK_FOLLOWING:
            continue
        if idx + 1 >= len(predictions):
            continue
        next_word = str(predictions[idx + 1].get("word", ""))
        next_start = int(predictions[idx + 1].get("start", text_len))
        gap = raw_text[e:next_start]
        if "\n" in gap or any(c in gap for c in "—–([{\"„»;:!?"):
            continue

        if label == "," and prob >= min_confidence:
            if next_word.lower() in ("und", "oder") and prob < 0.88:
                continue
            edits.append((e, e, ","))
        elif label in (".", "?") and prob >= 0.85 and next_word and next_word[0].isupper():
            edits.append((e, e, label))

    if not edits:
        return raw_text

    # Rückwärts anwenden, damit Offsets stabil bleiben
    out = raw_text
    for s, e, ins in reversed(edits):
        out = out[:s] + ins + out[e:]

    # Absoluter Sicherheits-Check (Artikel 6): Wortfolge muss 100 % unverändert sein
    if _RE_WORD_TOKENS_ONLY.findall(raw_text) != _RE_WORD_TOKENS_ONLY.findall(out):
        return raw_text
    return out


def _extract_sentence_window(text: str, masked: str, start: int, end: int, radius: int = 160) -> tuple[int, int]:
    """Bestimmt ein sauberes Satzfenster um `[start:end]` ohne `\0`-Masken zu überqueren."""
    left = max(0, start - radius)
    right = min(len(text), end + radius)

    # Nach links bis Satzende / Absatz / Maske begrenzen
    for i in range(start - 1, left - 1, -1):
        ch = masked[i]
        if ch in ("\x00", "\n"):
            left = i + 1
            break
        if ch in ".!?" and (i + 1 < start and masked[i + 1].isspace()):
            left = i + 1
            break

    # Nach rechts bis Satzende / Absatz / Maske begrenzen
    for i in range(end, right):
        ch = masked[i]
        if ch in ("\x00", "\n"):
            right = i
            break
        if ch in ".!?":
            right = i + 1
            break

    return left, right


def find_confusable_candidates(text: str, masked_text: str) -> list[dict[str, Any]]:
    """Findet Stolperpaar-Kandidaten im unmaskierten Fließtext und baut `[MASK]`-Satzfenster."""
    candidates: list[dict[str, Any]] = []
    for m in _RE_CONFUSABLE_WORD.finditer(masked_text):
        s, e = m.start(), m.end()
        original = text[s:e]
        low = original.lower()
        alts_lower = _CONFUSABLE_LOOKUP.get(low)
        if not alts_lower:
            continue
        alts = [_match_case(original, a) for a in alts_lower]

        win_l, win_r = _extract_sentence_window(text, masked_text, s, e)
        prefix = text[win_l:s]
        suffix = text[e:win_r]
        sentence_masked = f"{prefix}[MASK]{suffix}".strip()
        if len(sentence_masked) < 12:
            continue

        candidates.append(
            {
                "idx": len(candidates),
                "start": s,
                "end": e,
                "original": original,
                "alternatives": alts,
                "sentence_masked": sentence_masked,
            }
        )
    return candidates


# -----------------------------------------------------------------------------
# 6b. T2 (Begriffs-/Orts-/Namen-Radar) & T3 (Zeit- & Epochen-Finder, 0 MB)
# -----------------------------------------------------------------------------


@dataclass
class EntityHit:
    start: int
    end: int
    line: int
    text: str
    label: str
    score: float
    context: str = ""
    in_lexicon: bool = False
    in_dict: bool = False

    @property
    def fingerprint(self) -> tuple[str, int, str, str]:
        return ("t2_ner", self.start, self.text, self.label)


@dataclass
class TimeHit:
    start: int
    end: int
    line: int
    date_label: str
    sort_key: str
    kind: str  # "Datum" | "Jahr/Zeitraum" | "Jahrhundert/Dekade" | "Epoche" | "Relativ" | "NER"
    suggested_title: str
    context: str = ""
    source: str = "rules"
    confidence: float = 0.9

    @property
    def fingerprint(self) -> tuple[str, int, str, str]:
        return ("t3_time", self.start, self.date_label, self.sort_key)


_DE_MONTHS: dict[str, int] = {
    "januar": 1, "jän": 1, "jänner": 1, "februar": 2, "märz": 3, "april": 4,
    "mai": 5, "juni": 6, "juli": 7, "august": 8, "september": 9,
    "oktober": 10, "november": 11, "dezember": 12,
}
_DE_SEASONS: dict[str, str] = {
    "frühjahr": "04", "frühling": "04", "sommer": "07", "herbst": "10", "winter": "01",
}
_DE_CENTURY_PART: dict[str, int] = {
    "anfang": 15, "beginn": 15, "früh": 20, "mitte": 50, "ende": 85, "ausgang": 90,
}

_RE_DATE_MONTH = re.compile(
    r"\b(?P<day>[1-3]?\d)\.\s*(?P<month>Januar|Jänner|Februar|März|April|Mai|Juni|Juli|"
    r"August|September|Oktober|November|Dezember)\s+(?P<year>[12]\d{3}|\d{3})\b",
    re.IGNORECASE,
)
_RE_DATE_DOT = re.compile(
    r"\b(?P<day>[0-3]?\d)\.(?P<month>[01]?\d)\.(?P<year>[12]\d{3})\b"
)
_RE_SEASON_YEAR = re.compile(
    r"\b(?:im\s+|seit\s+|ab\s+|bis\s+)?(?P<season>Frühjahr|Frühling|Sommer|Herbst|Winter)\s+"
    r"(?:des\s+Jahres\s+)?(?P<year>[12]\d{3})\b",
    re.IGNORECASE,
)
_RE_YEAR_RANGE = re.compile(
    r"\b(?P<y1>[12]\d{3})\s*(?:–|-|/|bis)\s*(?P<y2>[12]\d{3}|\d{2})\b"
)
_RE_YEAR_CONTEXT = re.compile(
    r"\b(?:im\s+Jahre?|Anno|um|ab|seit|bis|nach|vor|gegen|zwischen)\s+"
    r"(?P<year>[12]\d{3})(?:\s+und\s+(?P<year2>[12]\d{3}))?\b",
    re.IGNORECASE,
)
_RE_CENTURY = re.compile(
    r"\b(?:(?P<part>Anfang|Beginn|Mitte|Ende|Ausgang)\s+des\s+|im\s+|seit\s+dem\s+|bis\s+ins\s+)?"
    r"(?P<num>[12]?\d)\.\s*(?:Jahrhundert(?:s|en)?|Jh\.?)\b",
    re.IGNORECASE,
)
_RE_DECADE = re.compile(
    r"\b(?:(?P<part>Anfang|Beginn|Mitte|Ende)\s+der\s+|in\s+den\s+)?"
    r"(?P<dec>[12]\d{2}0)er(?:[- ]?Jahren?)?\b",
    re.IGNORECASE,
)
_RE_EPOCHS = re.compile(
    r"\b(?:im\s+|in\s+der\s+|während\s+des\s+|während\s+der\s+|zur\s+Zeit\s+des\s+|zur\s+Zeit\s+der\s+)?"
    r"(?P<epoch>Spätmittelalters?|Frühmittelalters?|Hochmittelalters?|Mittelalters?|"
    r"Renaissance|Barocks?|Aufklärung|Biedermeiers?|Vormärz|Gründerzeit|"
    r"Weimarer\s+Republik|Kaiserreichs?|Dreißigjährigen\s+Krieges|Nachkriegszeit|"
    r"Reformationszeit|Antike|Spätantike|Völkerwanderungszeit)\b",
    re.IGNORECASE,
)
_RE_RELATIVE_TIME = re.compile(
    r"\b(?:"
    r"(?:im\s+(?:Frühjahr|Frühling|Sommer|Herbst|Winter)|am\s+(?:Morgen|Abend)|in\s+der\s+Nacht)"
    r"\s+des\s+(?:folgenden|nächsten|vorigen|selben|darauffolgenden)\s+Jahres"
    r"|(?:ein(?:en|e|em)?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|wenige|einige|mehrere|\d+)"
    r"\s+(?:Tage?n?|Wochen?|Monate?n?|Jahre?n?|Jahrzehnte?n?)\s+(?:später|zuvor|vorher|danach|darauf)"
    r"|am\s+Vorabend\s+(?:der|des)\s+[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]+"
    r"|im\s+(?:folgenden|darauffolgenden|nächsten|vorigen)\s+(?:Jahr|Monat|Sommer|Winter|Herbst|Frühjahr)"
    r")\b",
    re.IGNORECASE,
)


def _suggest_title_from_sentence(text: str, masked: str, start: int, end: int) -> str:
    win_l, win_r = _extract_sentence_window(text, masked, start, end, radius=90)
    sent = " ".join(text[win_l:win_r].split()).strip()
    if len(sent) > 72:
        sent = sent[:69].rstrip(" ,;:") + "…"
    return sent or text[start:end]


def extract_time_expressions_rules(text: str, masked_text: str) -> list[TimeHit]:
    """Deterministischer deutscher Zeit- & Epochen-Finder (T3, 0 MB Download)."""
    raw: list[TimeHit] = []

    def _add(m: re.Match[str], sort_key: str, kind: str, conf: float = 0.92) -> None:
        s, e = m.start(), m.end()
        label = text[s:e].strip()
        if not label or "\x00" in masked_text[s:e]:
            return
        raw.append(
            TimeHit(
                start=s,
                end=e,
                line=_line_number_at(text, s),
                date_label=label,
                sort_key=sort_key,
                kind=kind,
                suggested_title=_suggest_title_from_sentence(text, masked_text, s, e),
                context=_extract_context(text, s, e),
                source="rules",
                confidence=conf,
            )
        )

    for m in _RE_DATE_MONTH.finditer(masked_text):
        day = int(m.group("day"))
        mon = _DE_MONTHS.get(m.group("month").lower(), 1)
        yr = int(m.group("year"))
        if 1 <= day <= 31:
            _add(m, f"{yr:04d}-{mon:02d}-{day:02d}", "Datum", 0.98)

    for m in _RE_DATE_DOT.finditer(masked_text):
        day = int(m.group("day"))
        mon = int(m.group("month"))
        yr = int(m.group("year"))
        if 1 <= day <= 31 and 1 <= mon <= 12:
            _add(m, f"{yr:04d}-{mon:02d}-{day:02d}", "Datum", 0.98)

    for m in _RE_SEASON_YEAR.finditer(masked_text):
        mon_s = _DE_SEASONS.get(m.group("season").lower(), "01")
        yr = int(m.group("year"))
        _add(m, f"{yr:04d}-{mon_s}", "Jahr/Zeitraum", 0.94)

    for m in _RE_YEAR_RANGE.finditer(masked_text):
        yr1 = int(m.group("y1"))
        _add(m, f"{yr1:04d}", "Jahr/Zeitraum", 0.93)

    for m in _RE_YEAR_CONTEXT.finditer(masked_text):
        yr = int(m.group("year"))
        _add(m, f"{yr:04d}", "Jahr/Zeitraum", 0.92)

    for m in _RE_CENTURY.finditer(masked_text):
        c_num = int(m.group("num"))
        if 1 <= c_num <= 21:
            part = (m.group("part") or "").lower()
            offset = _DE_CENTURY_PART.get(part, 0)
            approx_year = max(0, (c_num - 1) * 100 + offset)
            _add(m, f"{approx_year:04d}", "Jahrhundert/Dekade", 0.91)

    for m in _RE_DECADE.finditer(masked_text):
        dec = int(m.group("dec"))
        part = (m.group("part") or "").lower()
        add_y = 5 if part == "mitte" else (8 if part == "ende" else 0)
        _add(m, f"{dec + add_y:04d}", "Jahrhundert/Dekade", 0.91)

    for m in _RE_EPOCHS.finditer(masked_text):
        _add(m, "", "Epoche", 0.88)

    for m in _RE_RELATIVE_TIME.finditer(masked_text):
        _add(m, "", "Relativ", 0.86)

    # Überlappungsfrei deduplizieren (längere/spezifischere Fundstelle gewinnt)
    raw.sort(key=lambda h: (-h.confidence, -(h.end - h.start), h.start))
    kept: list[TimeHit] = []
    for hit in raw:
        if not any(hit.start < k.end and hit.end > k.start for k in kept):
            kept.append(hit)
    kept.sort(key=lambda h: (h.start, h.end))
    return kept


def _project_root_from_ctx(ctx) -> Path | None:
    proj = getattr(ctx, "project", None)
    if proj is not None:
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        if root:
            return Path(root)
    return None


def collect_known_lexicon_terms(ctx) -> set[str]:
    """Liefert alle bereits bekannten Begriffe & Aliase (kleingeschrieben) aus `lexikon.yaml`."""
    lex = getattr(ctx, "lexicon", None)
    if lex is None:
        root = _project_root_from_ctx(ctx)
        if root is not None and (root / "lexikon.yaml").is_file():
            try:
                from core.lexicon import ProjectLexicon

                lex = ProjectLexicon.load(root / "lexikon.yaml")
            except Exception:
                lex = None
    if lex is None:
        return set()
    try:
        return {t.strip().casefold() for t in lex.all_terms() if t.strip()}
    except Exception:
        return set()


def collect_known_dict_words(ctx) -> set[str]:
    """Liefert bereits bekannte Wörter aus dem Projektwörterbuch (`woerterbuch.txt`)."""
    words: set[str] = set()
    editor = getattr(ctx, "editor", None)
    sc = getattr(editor, "spellchecker", None) if editor is not None else None
    if sc is not None and hasattr(sc, "project_words_lower"):
        words.update(str(w).casefold() for w in sc.project_words_lower)
    root = _project_root_from_ctx(ctx)
    if root is not None:
        dpath = root / "woerterbuch.txt"
        if dpath.is_file():
            try:
                for line in dpath.read_text(encoding="utf-8", errors="ignore").splitlines():
                    w = line.strip()
                    if w and not w.startswith("#"):
                        words.add(w.casefold())
            except OSError:
                pass
    return words


def _map_ner_label_to_lexicon_category(label: str, existing_categories: list[str]) -> str:
    low = label.strip().lower()
    mapping = {
        "person": ("Figur", "Personen", "Person"),
        "ansprechpartner": ("Figur", "Personen", "Person"),
        "ort": ("Ort", "Orte"),
        "institution": ("Organisation", "Institution"),
        "organisation": ("Organisation", "Institution"),
        "fachterminus": ("Begriff", "Begriffe & Quellen"),
        "gegenstand": ("Begriff", "Sonstiges"),
        "historisches ereignis": ("Begriff", "Sonstiges"),
        "ereignis": ("Begriff", "Sonstiges"),
    }
    preferred = mapping.get(low, ())
    existing_lower = {c.lower(): c for c in existing_categories}
    for cand in preferred:
        if cand.lower() in existing_lower:
            return existing_lower[cand.lower()]
    if preferred:
        return preferred[0]
    return label.strip() or "Begriff"


def add_entity_to_lexicon(ctx, hit: EntityHit) -> tuple[bool, str]:
    """Übernimmt eine T2-Entität direkt in `lexikon.yaml` (mit Panel-Refresh)."""
    from core.lexicon import LexiconEntry, ProjectLexicon

    lex = getattr(ctx, "lexicon", None)
    if lex is None:
        root = _project_root_from_ctx(ctx)
        if root is None:
            return False, "Kein Projekt geöffnet — `lexikon.yaml` erfordert einen Projektordner."
        lex = ProjectLexicon.load(root / "lexikon.yaml")

    cat = _map_ner_label_to_lexicon_category(hit.label, list(lex.categories))
    entry = LexiconEntry(
        term=hit.text.strip(),
        category=cat,
        description="",
        notes=f"Erkannt via text_core (T2 · {hit.label}): {hit.context}",
        in_glossary=True,
    )
    lex.upsert(entry)
    lex.save()

    win = getattr(ctx, "window", None)
    panel = getattr(win, "lexicon_panel", None) if win is not None else None
    if panel is not None and hasattr(panel, "refresh"):
        try:
            panel.refresh()
        except Exception:
            pass
    return True, f"„{hit.text}“ in lexikon.yaml ({cat}) gespeichert."


def add_entity_to_dictionary(ctx, word: str) -> tuple[bool, str]:
    """Übernimmt einen Begriff dauerhaft in `woerterbuch.txt`."""
    clean = word.strip()
    if not clean:
        return False, "Leerer Begriff."
    editor = getattr(ctx, "editor", None)
    sc = getattr(editor, "spellchecker", None) if editor is not None else None
    if sc is not None and hasattr(sc, "add_to_project_dictionary"):
        if sc.add_to_project_dictionary(clean):
            return True, f"„{clean}“ in woerterbuch.txt aufgenommen."
    root = _project_root_from_ctx(ctx)
    if root is None:
        return False, "Kein Projekt geöffnet — `woerterbuch.txt` erfordert einen Projektordner."
    dpath = root / "woerterbuch.txt"
    existing = set()
    if dpath.is_file():
        existing = {
            ln.strip().casefold()
            for ln in dpath.read_text(encoding="utf-8", errors="ignore").splitlines()
            if ln.strip()
        }
    if clean.casefold() not in existing:
        with open(dpath, "a", encoding="utf-8") as fh:
            fh.write(clean + "\n")
    return True, f"„{clean}“ in woerterbuch.txt gespeichert."


def add_time_hit_to_timeline(ctx, hit: TimeHit, track: str = "Haupthandlung") -> tuple[bool, str]:
    """Legt aus einem T3-Zeittreffer direkt einen Entwurf in `zeitschiene.yaml` an."""
    from core.timeline import ProjectTimeline, TimelineEvent

    tl = getattr(ctx, "timeline", None)
    if tl is None:
        root = _project_root_from_ctx(ctx)
        if root is None:
            return False, "Kein Projekt geöffnet — `zeitschiene.yaml` erfordert einen Projektordner."
        tl = ProjectTimeline.load(root / "zeitschiene.yaml")

    cur_doc = getattr(ctx, "current_doc", None)
    chapter_name = ""
    if cur_doc is not None and getattr(cur_doc, "path", None):
        chapter_name = Path(cur_doc.path).name

    eff_track = track.strip() or (tl.tracks[0] if tl.tracks else "Haupthandlung")
    ev = TimelineEvent(
        date_label=hit.date_label,
        sort_key=hit.sort_key,
        title=hit.suggested_title or hit.date_label,
        track=eff_track,
        chapter=chapter_name,
        notes=f"Entwurf aus text_core (T3 · {hit.kind}, Z. {hit.line}): {hit.context}",
    )
    tl.upsert(ev)
    tl.save()

    win = getattr(ctx, "window", None)
    panel = getattr(win, "timeline_panel", None) if win is not None else None
    if panel is not None and hasattr(panel, "reload"):
        try:
            panel.reload()
        except Exception:
            pass
    elif panel is not None and hasattr(panel, "refresh"):
        try:
            panel.refresh()
        except Exception:
            pass
    return True, f"Entwurf „{hit.date_label}“ in zeitschiene.yaml ({eff_track}) angelegt."


def _map_ner_label_to_taxo_kind(label: str) -> str:
    low = (label or "").strip().casefold()
    if any(k in low for k in ("person", "figur", "autor", "ansprechpartner")):
        return "Person"
    if any(k in low for k in ("ort", "stadt", "region", "land")):
        return "Ort"
    if any(k in low for k in ("ereignis", "epoche", "zeit", "frist")):
        return "Zeit"
    if any(k in low for k in ("quelle", "aktenzeichen", "dokument")):
        return "Quelle"
    return "Glossar"


def add_entity_to_taxo(ctx, hit: EntityHit) -> tuple[bool, str]:
    """Legt aus einer T2-Entität über den optionalen `taxo_kasten`-Service einen `.taxo`-Zettel an."""
    svc = ctx.get_service("taxo_kasten") if hasattr(ctx, "get_service") else None
    if svc is None or not hasattr(svc, "create_card_draft"):
        return False, "Plugin „TaxoLang-Notizkasten“ ist nicht aktiv."
    kind = _map_ner_label_to_taxo_kind(hit.label)
    body = f"== Kontext ==\nErkannt via text_core (T2 · {hit.label}, Z. {hit.line}): {hit.context}\n"
    ok, msg, _path = svc.create_card_draft(
        title=hit.text.strip(),
        kind=kind,
        body=body,
        open_in_editor=False,
    )
    return bool(ok), str(msg)


def add_time_hit_to_taxo(ctx, hit: TimeHit, track: str = "Haupthandlung") -> tuple[bool, str]:
    """Legt aus einem T3-Zeittreffer über den optionalen `taxo_kasten`-Service einen Zeit-Zettel an."""
    svc = ctx.get_service("taxo_kasten") if hasattr(ctx, "get_service") else None
    if svc is None or not hasattr(svc, "create_card_draft"):
        return False, "Plugin „TaxoLang-Notizkasten“ ist nicht aktiv."
    cur_doc = getattr(ctx, "current_doc", None)
    chapter_name = ""
    if cur_doc is not None and getattr(cur_doc, "path", None):
        chapter_name = Path(cur_doc.path).name
    meta: dict[str, Any] = {}
    if hit.date_label:
        meta["datum"] = hit.date_label
    if hit.sort_key:
        meta["sort_key"] = hit.sort_key
    if track.strip():
        meta["spur"] = track.strip()
    if chapter_name:
        meta["kapitel"] = chapter_name
    body = f"== Kontext ==\nEntwurf aus text_core (T3 · {hit.kind}, Z. {hit.line}): {hit.context}\n"
    ok, msg, _path = svc.create_card_draft(
        title=(hit.suggested_title or hit.date_label).strip(),
        kind="Zeit",
        meta=meta,
        body=body,
        open_in_editor=False,
    )
    return bool(ok), str(msg)


# -----------------------------------------------------------------------------
# 6c. T5: ProjektGedächtnis (Notiz-Echo mit @key) & Doppelungs-Radar
# -----------------------------------------------------------------------------

_T5_INDEX_SCHEMA = 1
_RE_BIB_ENTRY = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,", re.IGNORECASE)
_RE_BIB_TITLE = re.compile(r"\btitle\s*=\s*(?:\{([^{}]+)\}|\"([^\"]+)\")", re.IGNORECASE)
_RE_CITE_KEY = re.compile(r"(?<![A-Za-z0-9_.])@([A-Za-z][A-Za-z0-9_:-]{1,60})")
_RE_INLINE_NOTE = re.compile(r"\{%(.*?)%\}", re.DOTALL)
_RE_FRONTMATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
_RE_CODEBLOCK = re.compile(r"```.*?```", re.DOTALL)

_DE_STOPWORDS_T5 = frozenset({
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einer", "eines", "einem", "einen",
    "und", "oder", "aber", "denn", "doch", "sondern", "weil", "dass", "obwohl", "wenn", "als",
    "wie", "nicht", "auch", "noch", "nur", "schon", "sehr", "mehr", "immer", "wieder", "hier",
    "dort", "dann", "nun", "jetzt", "heute", "ist", "sind", "war", "waren", "wird", "werden",
    "wurde", "wurden", "hat", "haben", "hatte", "hatten", "kann", "können", "muss", "müssen",
    "soll", "sollen", "will", "wollen", "mit", "auf", "für", "von", "vom", "aus", "bei", "nach",
    "über", "unter", "vor", "durch", "gegen", "ohne", "zwischen", "während", "zum", "zur", "im",
    "am", "in", "an", "zu", "um", "sich", "ich", "du", "er", "sie", "es", "wir", "ihr", "man",
    "dies", "diese", "dieser", "dieses", "diesem", "diesen", "sein", "seine", "seiner", "ihre",
    "ihrer", "unser", "unsere", "etwa", "also", "etwas", "alles", "alle", "jeder", "jede",
})


@dataclass
class NoteEchoHit:
    rel_path: str
    abs_path: str
    line: int
    start: int
    end: int
    score: float
    preview: str
    cite_keys: list[str]
    bib_titles: dict[str, str]
    engine: str  # "lexical" | "onnx_hybrid"


@dataclass
class DuplicateHit:
    rel_path_a: str
    abs_path_a: str
    line_a: int
    start_a: int
    end_a: int
    preview_a: str
    rel_path_b: str
    abs_path_b: str
    line_b: int
    start_b: int
    end_b: int
    preview_b: str
    score: float
    engine: str  # "lexical" | "onnx_hybrid"


def parse_bib_keys(bib_path: Path) -> dict[str, str]:
    """Extrahiert alle BibTeX-Schlüssel (inkl. Kurztitel falls vorhanden) aus `literatur.bib`."""
    if not bib_path.is_file():
        return {}
    try:
        raw = bib_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {}
    result: dict[str, str] = {}
    matches = list(_RE_BIB_ENTRY.finditer(raw))
    for i, m in enumerate(matches):
        key = m.group(1).strip()
        if not key:
            continue
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        body = raw[m.end() : seg_end]
        tm = _RE_BIB_TITLE.search(body)
        title = ""
        if tm:
            title = " ".join((tm.group(1) or tm.group(2) or "").split()).strip()
        result[key] = title
    return result


def _extract_cite_keys(text: str, valid_bib_keys: set[str] | None = None) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in _RE_CITE_KEY.finditer(text):
        key = m.group(1).strip()
        if valid_bib_keys and key not in valid_bib_keys:
            continue
        if key not in seen:
            seen.add(key)
            found.append(key)
    return found


def split_document_paragraphs(
    raw_text: str,
    rel_path: str,
    *,
    is_note_file: bool,
    valid_bib_keys: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Zerlegt eine `.dj`/Notiz-Datei in saubere Absätze (ohne YAML/Code) + Inline-Notizen."""
    if not raw_text or not raw_text.strip():
        return []

    chunks: list[dict[str, Any]] = []
    # 1. Inline-Lektorats-/Recherche-Notizen {% ... %} aus Kapiteln als eigene Notiz-Chunks sichern
    if not is_note_file:
        for m in _RE_INLINE_NOTE.finditer(raw_text):
            inner = " ".join(m.group(1).split()).strip()
            wcount = len(_RE_WORD_TOKENS_ONLY.findall(inner))
            if wcount >= 5:
                chunks.append(
                    {
                        "rel_path": rel_path,
                        "is_note": True,
                        "line": _line_number_at(raw_text, m.start()),
                        "start": m.start(),
                        "end": m.end(),
                        "text": inner,
                        "word_count": wcount,
                        "cite_keys": _extract_cite_keys(inner, valid_bib_keys),
                        "embedding": [],
                    }
                )

    # 2. YAML-Frontmatter, Codeblöcke und Inline-Notizen längentreu maskieren
    clean = list(raw_text)
    for pat in (_RE_FRONTMATTER, _RE_CODEBLOCK, _RE_INLINE_NOTE):
        for m in pat.finditer(raw_text):
            for idx in range(m.start(), m.end()):
                if clean[idx] not in ("\n", "\r"):
                    clean[idx] = " "
    cleaned = "".join(clean)

    # Absätze an Leerzeilen trennen
    pos = 0
    n = len(cleaned)
    while pos < n:
        # Führende Leerzeilen überspringen
        while pos < n and cleaned[pos] in ("\n", "\r", " ", "\t"):
            pos += 1
        if pos >= n:
            break
        m_sep = re.search(r"\r?\n[ \t]*\r?\n", cleaned[pos:])
        end = (pos + m_sep.start()) if m_sep else n
        para_raw = cleaned[pos:end].strip()
        # Überschriften, Tabellen & Trennlinien überspringen
        if para_raw and not para_raw.startswith(("#", ":::", "---", "|")):
            compact = " ".join(para_raw.split())
            wcount = len(_RE_WORD_TOKENS_ONLY.findall(compact))
            if wcount >= 6:
                chunks.append(
                    {
                        "rel_path": rel_path,
                        "is_note": bool(is_note_file),
                        "line": _line_number_at(raw_text, pos),
                        "start": pos,
                        "end": end,
                        "text": compact,
                        "word_count": wcount,
                        "cite_keys": _extract_cite_keys(compact, valid_bib_keys),
                        "embedding": [],
                    }
                )
        pos = (pos + m_sep.end()) if m_sep else n
    return chunks


def _lexical_features(text: str) -> dict[str, float]:
    """Erzeugt gewichtete Wort- + 4-Zeichen-n-Gramm-Features (0 MB, stark für Deutsch)."""
    counts: dict[str, float] = {}
    words = [w.lower() for w in _RE_WORD_TOKENS_ONLY.findall(text)]
    for w in words:
        if len(w) < 3 or w in _DE_STOPWORDS_T5:
            continue
        k = f"w:{w}"
        counts[k] = counts.get(k, 0.0) + 2.0
        # 4-Zeichen-n-Gramme erfassen deutsche Komposita & Beugungen (z. B. Druckerei / Buchdruck)
        if len(w) >= 5:
            for i in range(len(w) - 3):
                ng = f"c:{w[i : i + 4]}"
                counts[ng] = counts.get(ng, 0.0) + 0.45
    return counts


def _build_idf(feature_docs: list[dict[str, float]]) -> dict[str, float]:
    n_docs = max(1, len(feature_docs))
    df: dict[str, int] = {}
    for feats in feature_docs:
        for k in feats:
            df[k] = df.get(k, 0) + 1
    return {k: math.log((n_docs + 1.0) / (cnt + 1.0)) + 1.0 for k, cnt in df.items()}


def _tfidf_vector(feats: dict[str, float], idf: dict[str, float]) -> tuple[dict[str, float], float]:
    vec: dict[str, float] = {}
    norm_sq = 0.0
    for k, tf in feats.items():
        w = tf * idf.get(k, 1.0)
        vec[k] = w
        norm_sq += w * w
    return vec, math.sqrt(norm_sq)


def _sparse_cosine(
    vec_a: dict[str, float], norm_a: float, vec_b: dict[str, float], norm_b: float
) -> float:
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    dot = 0.0
    for k, va in vec_a.items():
        vb = vec_b.get(k)
        if vb is not None:
            dot += va * vb
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _dense_cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    return max(0.0, min(1.0, float(dot)))


def _prepare_taxo_text_for_t5(raw_text: str) -> str:
    """Bereitet eine `.taxo`-Datei sauber für den T5-Absatzindex auf (Titel + Synonyme + Inhalt)."""
    text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    title = ""
    extra_bits: list[str] = []
    body = text
    m = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", text, re.DOTALL)
    if m:
        body = text[m.end() :]
        for line in m.group(1).splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            key = k.strip().lower()
            val = v.strip().strip("\"'")
            if not val:
                continue
            if key in ("title", "titel", "name") and not title:
                title = val
            elif key in ("type", "kind", "datum", "zeitraum", "ort", "quelle"):
                extra_bits.append(f"{key}: {val}")

    clean_lines: list[str] = []
    if title:
        header = f"{title} ({', '.join(extra_bits)})" if extra_bits else title
        clean_lines.append(header)
        clean_lines.append("")

    for ln in body.splitlines():
        s = ln.strip()
        if s.startswith("==") and s.endswith("=="):
            clean_lines.append(s.strip("= "))
        elif s.startswith("~"):
            alias_clean = re.sub(r"\{[^}]*\}", "", s[1:]).replace("_", " ").strip()
            if alias_clean:
                clean_lines.append(alias_clean)
        else:
            clean_lines.append(ln)
    return "\n".join(clean_lines).strip()


def _discover_project_files(
    project_root: Path,
    *,
    include_taxo: bool = True,
) -> list[tuple[Path, str, bool]]:
    """Findet alle Kapitel (`.dj`), Notizen (`notizen/` / …) und optional `taxo/*.taxo` im Projekt."""
    root = Path(project_root)
    if not root.is_dir():
        return []
    found: list[tuple[Path, str, bool]] = []
    seen: set[Path] = set()
    skip_dirs = {".git", ".snapshots", ".snap", "__pycache__", ".venv", "export", "exports", "build"}
    note_dir_names = {"notizen", "notes", "recherche", "exzerpte"}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in sorted(dirnames) if d.lower() not in skip_dirs and not d.startswith(".")]
        cur_dir = Path(dirpath)
        rel_parts = {p.lower() for p in cur_dir.relative_to(root).parts}
        in_taxo = "taxo" in rel_parts
        is_note = bool(rel_parts & note_dir_names) or in_taxo
        for fname in sorted(filenames):
            fpath = cur_dir / fname
            low_name = fname.lower()
            suf = fpath.suffix.lower()
            is_valid_taxo = (
                include_taxo
                and in_taxo
                and suf == ".taxo"
                and not low_name.endswith(".taxo.list")
                and not low_name.endswith(".taxo.inv")
            )
            if suf == ".dj" or (is_note and suf in (".md", ".txt")) or is_valid_taxo:
                resolved = fpath.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    rel = fpath.relative_to(root).as_posix()
                    found.append((fpath, rel, is_note))
    return found


class ProjectMemoryIndex:
    """Inkrementeller, projektbezogener Absatz- & Embedding-Cache unter `cache/`."""

    def __init__(self, storage: TextCoreStorage, sidecar: TextCoreSidecarClient) -> None:
        self.storage = storage
        self.sidecar = sidecar

    def _cache_path(self, project_root: Path) -> Path:
        key = hashlib.sha1(str(Path(project_root).resolve()).lower().encode("utf-8")).hexdigest()[:12]
        self.storage.ensure_dirs()
        return self.storage.cache_dir / f"project_index_{key}.json"

    def _load_cache(self, cache_file: Path) -> dict[str, Any]:
        if not cache_file.is_file():
            return {"schema": _T5_INDEX_SCHEMA, "files": {}}
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("schema") == _T5_INDEX_SCHEMA:
                return data
        except Exception:
            pass
        return {"schema": _T5_INDEX_SCHEMA, "files": {}}

    def sync_project(
        self,
        project_root: Path,
        *,
        use_onnx_embeddings: bool = False,
        embed_model_dir: str = "",
        include_taxo: bool = True,
    ) -> dict[str, Any]:
        """Synchronisiert den Projekt-Index inkrementell (nur geänderte Dateien neu berechnen)."""
        root = Path(project_root)
        bib_map = parse_bib_keys(root / "literatur.bib")
        valid_bib_keys = set(bib_map.keys()) if bib_map else None

        cache_file = self._cache_path(root)
        cache = self._load_cache(cache_file)
        cached_files: dict[str, Any] = dict(cache.get("files") or {})

        discovered = _discover_project_files(root, include_taxo=include_taxo)
        new_files_map: dict[str, Any] = {}
        recomputed_files = 0
        all_chunks: list[dict[str, Any]] = []

        for fpath, rel, is_note in discovered:
            try:
                st = fpath.stat()
            except OSError:
                continue
            mtime_ns = int(st.st_mtime_ns)
            size = int(st.st_size)

            prev = cached_files.get(rel)
            same_file = (
                isinstance(prev, dict)
                and prev.get("mtime_ns") == mtime_ns
                and prev.get("size") == size
                and prev.get("is_note") == is_note
            )
            needs_embed = use_onnx_embeddings and not (
                isinstance(prev, dict) and prev.get("embedded") is True
            )

            if same_file and not needs_embed:
                chunks = list(prev.get("chunks") or [])
                new_files_map[rel] = prev
            else:
                recomputed_files += 1
                try:
                    raw = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                if fpath.suffix.lower() == ".taxo":
                    raw = _prepare_taxo_text_for_t5(raw)
                chunks = split_document_paragraphs(
                    raw, rel, is_note_file=is_note, valid_bib_keys=valid_bib_keys
                )
                embedded_ok = False
                if use_onnx_embeddings and embed_model_dir and chunks:
                    try:
                        res = self.sidecar.request(
                            "embed",
                            {
                                "model_dir": embed_model_dir,
                                "texts": [c["text"] for c in chunks],
                            },
                            timeout=120.0,
                        )
                        vecs = list(res.get("embeddings") or [])
                        if len(vecs) == len(chunks):
                            for c, v in zip(chunks, vecs):
                                c["embedding"] = v
                            embedded_ok = True
                    except Exception:
                        embedded_ok = False

                new_files_map[rel] = {
                    "mtime_ns": mtime_ns,
                    "size": size,
                    "is_note": is_note,
                    "embedded": embedded_ok,
                    "chunks": chunks,
                }

            for c in chunks:
                c_copy = dict(c)
                c_copy["abs_path"] = str(fpath)
                all_chunks.append(c_copy)

        # Nur speichern, wenn sich etwas geändert hat (oder Cache neu ist)
        if recomputed_files > 0 or set(new_files_map.keys()) != set(cached_files.keys()) or not cache_file.is_file():
            try:
                cache_file.write_text(
                    json.dumps(
                        {"schema": _T5_INDEX_SCHEMA, "files": new_files_map},
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            except OSError:
                pass

        return {
            "chunks": all_chunks,
            "bib_map": bib_map,
            "file_count": len(new_files_map),
            "recomputed_files": recomputed_files,
            "note_chunks": sum(1 for c in all_chunks if c.get("is_note")),
            "chapter_chunks": sum(1 for c in all_chunks if not c.get("is_note")),
            "onnx_active": bool(
                use_onnx_embeddings and any(c.get("embedding") for c in all_chunks)
            ),
        }


# -----------------------------------------------------------------------------
# 7. Zentrale Service-Schnittstelle (`ctx.register_service("text_core", ...)`)
# -----------------------------------------------------------------------------


class TextCoreService:
    """Öffentlicher Service (`ctx.get_service('text_core')`) für Diktat, Briefmaschine & Editor."""

    def __init__(self, storage: TextCoreStorage, sidecar: TextCoreSidecarClient) -> None:
        self.storage = storage
        self.sidecar = sidecar

    def runtime_status(self) -> dict[str, Any]:
        exe, source = self.storage.find_sidecar_executable()
        info = self.sidecar.info() if exe is not None else None
        return {
            "sidecar_path": str(exe) if exe is not None else "",
            "sidecar_source": source,
            "sidecar_ready": info is not None,
            "version": (info or {}).get("version", ""),
            "onnx": bool((info or {}).get("onnx", False)),
            "capabilities": list((info or {}).get("capabilities", [])),
        }

    def is_available(self, module_id: str | None = None) -> bool:
        if module_id is None or module_id in ("t6_lang", "t3_time", "t5_memory"):
            return True
        item = CATALOG_BY_ID.get(module_id)
        if item is None:
            return False
        if not self.storage.is_model_installed(module_id):
            return False
        status = self.runtime_status()
        if not (status["sidecar_ready"] and status["onnx"]):
            return False
        if item.capability and item.capability not in status["capabilities"]:
            return False
        return True

    def detect_languages(
        self,
        text: str,
        *,
        default_lang: str = "de",
        min_words: int = 3,
        min_chars: int = 16,
        min_confidence: float = 0.56,
    ) -> list[LanguageSpan]:
        """Erkennt fremdsprachige Zitate/Sätze (T6) mit längentreuer Djot-Maskierung."""
        if not text or not text.strip():
            return []
        masked = mask_djot_text(text)
        raw_spans: list[dict[str, Any]] | None = None
        engine = "python"

        exe, _src = self.storage.find_sidecar_executable()
        if exe is not None:
            try:
                res = self.sidecar.request(
                    "detect_lang",
                    {
                        "text": masked,
                        "default_lang": default_lang,
                        "min_words": int(min_words),
                        "min_chars": int(min_chars),
                        "min_confidence": float(min_confidence),
                    },
                    timeout=10.0,
                )
                raw_spans = list(res.get("spans") or [])
                engine = "sidecar"
            except Exception:
                raw_spans = None

        if raw_spans is None:
            raw_spans = detect_foreign_spans_py(
                masked,
                default_lang=default_lang,
                min_words=min_words,
                min_chars=min_chars,
                min_confidence=min_confidence,
            )
            engine = "python"

        hits: list[LanguageSpan] = []
        text_len = len(text)
        for sp in raw_spans:
            s = int(sp.get("start", 0))
            e = int(sp.get("end", 0))
            if s < 0 or e <= s or e > text_len:
                continue
            original = text[s:e]
            lang = str(sp.get("lang", "")).strip().lower()
            if not lang or lang == default_lang.strip().lower():
                continue
            hits.append(
                LanguageSpan(
                    start=s,
                    end=e,
                    line=_line_number_at(text, s),
                    lang=lang,
                    confidence=float(sp.get("confidence", 0.0)),
                    original=original,
                    replacement=f"[{original}]{{lang={lang}}}",
                    context=_extract_context(text, s, e),
                    engine=engine,
                )
            )
        return hits

    def classify_snippet(self, text: str) -> dict[str, Any]:
        """Schnellklassifikation für kurze Markierungen (z. B. Kontextmenü)."""
        clean = (text or "").strip()
        if not clean:
            return {"lang": "de", "confidence": 0.0, "margin": 0.0, "scores": {}}
        exe, _src = self.storage.find_sidecar_executable()
        if exe is not None:
            try:
                return self.sidecar.request("classify_text", {"text": clean}, timeout=3.0)
            except Exception:
                pass
        return classify_text_py(clean)

    # --- T1: Stummer Komma-Lektor & Diktat-Glättung ---

    def check_punctuation(
        self,
        text: str,
        *,
        min_confidence: float = 0.78,
    ) -> list[TextSuggestion]:
        """Prüft Djot-Text auf fehlende Kommas und Satzzeichen-Ausreißer (T1, 0 Wortänderungen)."""
        if not text or not text.strip() or not self.is_available("t1_punct"):
            return []
        masked = mask_djot_text(text)
        mdir = str(self.storage.model_dir("t1_punct"))
        res = self.sidecar.request(
            "punctuate",
            {"model_dir": mdir, "text": masked},
            timeout=90.0,
        )
        preds = list(res.get("predictions") or [])
        return filter_punctuation_predictions(text, preds, min_confidence=min_confidence)

    def punctuate_transcript(self, raw_text: str, *, min_confidence: float = 0.72) -> str:
        """Glättet ein Whisper-Rohtranskript (vor Djot-Markern) mit T1; Fallback: unverändert."""
        if not raw_text or not raw_text.strip() or not self.is_available("t1_punct"):
            return raw_text
        try:
            mdir = str(self.storage.model_dir("t1_punct"))
            res = self.sidecar.request(
                "punctuate",
                {"model_dir": mdir, "text": raw_text},
                timeout=60.0,
            )
            preds = list(res.get("predictions") or [])
            return reconstruct_punctuated_transcript(
                raw_text, preds, min_confidence=min_confidence
            )
        except Exception:
            return raw_text

    # --- T4: Verwechslungs-Radar / Kontext-Rechtschreibung ---

    def check_confusables(
        self,
        text: str,
        *,
        min_confidence: float = 0.82,
        min_margin: float = 0.45,
    ) -> list[TextSuggestion]:
        """Prüft deutsche Stolperpaare (das/dass, seid/seit, …) im Satzkontext (T4)."""
        if not text or not text.strip() or not self.is_available("t4_confusables"):
            return []
        masked = mask_djot_text(text)
        candidates = find_confusable_candidates(text, masked)
        if not candidates:
            return []

        payload_items = [
            {
                "idx": c["idx"],
                "sentence_masked": c["sentence_masked"],
                "original": c["original"],
                "alternatives": c["alternatives"],
            }
            for c in candidates
        ]
        mdir = str(self.storage.model_dir("t4_confusables"))
        res = self.sidecar.request(
            "confusables",
            {"model_dir": mdir, "items": payload_items},
            timeout=90.0,
        )
        raw_results = list(res.get("results") or [])
        by_idx = {int(r.get("idx", -1)): r for r in raw_results}

        hits: list[TextSuggestion] = []
        for cand in candidates:
            r = by_idx.get(cand["idx"])
            if not r or r.get("skipped"):
                continue
            best_word = str(r.get("best_word", ""))
            best_prob = float(r.get("best_prob", 0.0))
            orig_prob = float(r.get("original_prob", 0.0))
            if not best_word or best_word == cand["original"]:
                continue
            if best_prob < min_confidence or (best_prob - orig_prob) < min_margin:
                continue
            s, e = cand["start"], cand["end"]
            hits.append(
                TextSuggestion(
                    module_id="t4_confusables",
                    start=s,
                    end=e,
                    line=_line_number_at(text, s),
                    original=cand["original"],
                    replacement=best_word,
                    reason=(
                        f"Kontext-Vorschlag: „{best_word}“ statt „{cand['original']}“ "
                        f"({int(round(best_prob * 100))} % vs. {int(round(orig_prob * 100))} %)"
                    ),
                    confidence=best_prob,
                    badge="KONTEXT",
                    context=_extract_context(text, s, e),
                    engine="sidecar",
                )
            )
        return hits

    # --- T2: Zero-Shot-NER (Begriffs-, Orts- & Namen-Radar + BriefmaschinePY) ---

    def extract_entities(
        self,
        text: str,
        labels: list[str] | None = None,
        *,
        threshold: float = 0.45,
        known_lexicon: set[str] | None = None,
        known_dict: set[str] | None = None,
    ) -> list[EntityHit]:
        """Extrahiert Zero-Shot-Entitäten über GLiNER INT8 (T2); nutzbar auch für BriefmaschinePY."""
        if not text or not text.strip() or not self.is_available("t2_ner"):
            return []
        eff_labels = [
            lbl.strip()
            for lbl in (labels or NER_LABEL_PRESETS["Buch / Sachbuch"])
            if lbl and lbl.strip()
        ]
        if not eff_labels:
            return []
        masked = mask_djot_text(text)
        mdir = str(self.storage.model_dir("t2_ner"))
        res = self.sidecar.request(
            "ner",
            {
                "model_dir": mdir,
                "text": masked,
                "labels": eff_labels,
                "threshold": float(threshold),
            },
            timeout=120.0,
        )
        raw_ents = list(res.get("entities") or [])
        lex_set = known_lexicon or set()
        dict_set = known_dict or set()

        hits: list[EntityHit] = []
        text_len = len(text)
        for ent in raw_ents:
            s = int(ent.get("start", -1))
            e = int(ent.get("end", -1))
            if s < 0 or e <= s or e > text_len:
                continue
            txt = text[s:e].strip()
            if len(txt) < 2:
                continue
            low = txt.casefold()
            hits.append(
                EntityHit(
                    start=s,
                    end=e,
                    line=_line_number_at(text, s),
                    text=txt,
                    label=str(ent.get("label", "Begriff")),
                    score=float(ent.get("score", 0.0)),
                    context=_extract_context(text, s, e),
                    in_lexicon=(low in lex_set),
                    in_dict=(low in dict_set),
                )
            )
        return hits

    # --- T3: Zeit- & Epochen-Finder (0 MB Regeln + optionales T2-GLiNER-Upgrade) ---

    def extract_time_expressions(
        self,
        text: str,
        *,
        include_ner: bool = True,
        ner_threshold: float = 0.50,
    ) -> list[TimeHit]:
        """Findet Daten, Epochen & relative Zeitangaben (sofort 0 MB; mit T2 zusätzlich NER-gestützt)."""
        if not text or not text.strip():
            return []
        masked = mask_djot_text(text)
        hits = extract_time_expressions_rules(text, masked)

        if include_ner and self.is_available("t2_ner"):
            try:
                ner_hits = self.extract_entities(
                    text,
                    labels=["Datum", "Zeitraum", "Epoche"],
                    threshold=ner_threshold,
                )
                for nh in ner_hits:
                    if any(nh.start < h.end and nh.end > h.start for h in hits):
                        continue
                    hits.append(
                        TimeHit(
                            start=nh.start,
                            end=nh.end,
                            line=nh.line,
                            date_label=nh.text,
                            sort_key="",
                            kind=nh.label,
                            suggested_title=_suggest_title_from_sentence(
                                text, masked, nh.start, nh.end
                            ),
                            context=nh.context,
                            source="gliner",
                            confidence=nh.score,
                        )
                    )
                hits.sort(key=lambda h: (h.start, h.end))
            except Exception:
                pass
        return hits

    # --- T5: ProjektGedächtnis (Notiz-Echo mit @key) & Doppelungs-Radar ---

    def _memory_index(self) -> ProjectMemoryIndex:
        return ProjectMemoryIndex(self.storage, self.sidecar)

    def sync_project_memory(
        self, project_root: Path, *, include_taxo: bool = True
    ) -> dict[str, Any]:
        use_onnx = self.is_available("t5_embed")
        mdir = str(self.storage.model_dir("t5_embed")) if use_onnx else ""
        return self._memory_index().sync_project(
            project_root,
            use_onnx_embeddings=use_onnx,
            embed_model_dir=mdir,
            include_taxo=include_taxo,
        )

    def find_related_notes(
        self,
        query_text: str,
        project_root: Path,
        *,
        current_rel_path: str = "",
        top_k: int = 6,
        min_score: float = 0.14,
        include_taxo: bool = True,
    ) -> list[NoteEchoHit]:
        """Findet thematisch passende Projekt-Notizen/Exzerpte samt `@key` aus `literatur.bib`."""
        q_clean = " ".join((query_text or "").split()).strip()
        if len(q_clean) < 12 or not project_root:
            return []

        idx = self.sync_project_memory(project_root, include_taxo=include_taxo)
        bib_map: dict[str, str] = idx["bib_map"]
        # Bevorzugt Notizen; falls Projekt noch keine Notizen hat, auch andere Kapitel durchsuchen
        candidates = [c for c in idx["chunks"] if c.get("is_note")]
        if not candidates:
            cur_norm = current_rel_path.replace("\\", "/")
            candidates = [
                c for c in idx["chunks"] if c.get("rel_path", "").replace("\\", "/") != cur_norm
            ]
        if not candidates:
            return []

        q_feats = _lexical_features(q_clean)
        cand_feats = [_lexical_features(c["text"]) for c in candidates]
        idf = _build_idf([q_feats] + cand_feats)
        q_vec, q_norm = _tfidf_vector(q_feats, idf)

        q_dense: list[float] = []
        if idx["onnx_active"] and self.is_available("t5_embed"):
            try:
                res = self.sidecar.request(
                    "embed",
                    {
                        "model_dir": str(self.storage.model_dir("t5_embed")),
                        "texts": [q_clean],
                    },
                    timeout=30.0,
                )
                vecs = res.get("embeddings") or []
                if vecs and isinstance(vecs[0], list):
                    q_dense = vecs[0]
            except Exception:
                q_dense = []

        hits: list[NoteEchoHit] = []
        for cand, cf in zip(candidates, cand_feats):
            c_vec, c_norm = _tfidf_vector(cf, idf)
            lex_sim = _sparse_cosine(q_vec, q_norm, c_vec, c_norm)
            if q_dense and cand.get("embedding"):
                dense_sim = _dense_cosine(q_dense, cand["embedding"])
                score = 0.72 * dense_sim + 0.28 * lex_sim
                engine = "onnx_hybrid"
            else:
                score = lex_sim
                engine = "lexical"

            if score < min_score:
                continue
            txt = str(cand["text"])
            preview = txt if len(txt) <= 130 else txt[:127] + "…"
            ckeys = list(cand.get("cite_keys") or [])
            hits.append(
                NoteEchoHit(
                    rel_path=str(cand["rel_path"]),
                    abs_path=str(cand.get("abs_path") or (Path(project_root) / cand["rel_path"])),
                    line=int(cand["line"]),
                    start=int(cand["start"]),
                    end=int(cand["end"]),
                    score=round(score, 3),
                    preview=preview,
                    cite_keys=ckeys,
                    bib_titles={k: bib_map.get(k, "") for k in ckeys},
                    engine=engine,
                )
            )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: max(1, top_k)]

    def find_duplicates(
        self,
        project_root: Path,
        *,
        min_score: float = 0.55,
        min_words: int = 12,
        max_hits: int = 30,
    ) -> list[DuplicateHit]:
        """Erkennt versehentlich doppelt erzählte Anekdoten oder fast wortgleiche Absätze im Projekt."""
        if not project_root:
            return []
        idx = self.sync_project_memory(project_root)
        chapters = [
            c
            for c in idx["chunks"]
            if not c.get("is_note") and int(c.get("word_count", 0)) >= min_words
        ]
        if len(chapters) < 2:
            return []

        feats = [_lexical_features(c["text"]) for c in chapters]
        idf = _build_idf(feats)
        vecs = [_tfidf_vector(f, idf) for f in feats]
        use_dense = bool(idx["onnx_active"])

        dups: list[DuplicateHit] = []
        n = len(chapters)
        for i in range(n):
            ca = chapters[i]
            va, na = vecs[i]
            ea = ca.get("embedding") if use_dense else None
            for j in range(i + 1, n):
                cb = chapters[j]
                vb, nb = vecs[j]
                lex_sim = _sparse_cosine(va, na, vb, nb)
                if use_dense and ea and cb.get("embedding"):
                    dense_sim = _dense_cosine(ea, cb["embedding"])
                    score = 0.70 * dense_sim + 0.30 * lex_sim
                    engine = "onnx_hybrid"
                else:
                    score = lex_sim
                    engine = "lexical"

                if score < min_score:
                    continue
                ta = str(ca["text"])
                tb = str(cb["text"])
                dups.append(
                    DuplicateHit(
                        rel_path_a=str(ca["rel_path"]),
                        abs_path_a=str(ca.get("abs_path") or (Path(project_root) / ca["rel_path"])),
                        line_a=int(ca["line"]),
                        start_a=int(ca["start"]),
                        end_a=int(ca["end"]),
                        preview_a=ta if len(ta) <= 95 else ta[:92] + "…",
                        rel_path_b=str(cb["rel_path"]),
                        abs_path_b=str(cb.get("abs_path") or (Path(project_root) / cb["rel_path"])),
                        line_b=int(cb["line"]),
                        start_b=int(cb["start"]),
                        end_b=int(cb["end"]),
                        preview_b=tb if len(tb) <= 95 else tb[:92] + "…",
                        score=round(score, 3),
                        engine=engine,
                    )
                )
        dups.sort(key=lambda d: d.score, reverse=True)
        return dups[: max(1, max_hits)]

    def shutdown(self) -> None:
        self.sidecar.stop()


# -----------------------------------------------------------------------------
# 8. Benutzeroberfläche: Breiter, nicht-modaler Dialog (T6/T1/T4 + T0 Manager)
# -----------------------------------------------------------------------------


def _get_raw_editor_text(ctx) -> str:
    editor = getattr(ctx, "editor", None)
    if editor is not None and hasattr(editor, "toPlainText"):
        return editor.toPlainText()
    return ctx.get_text()


_MODULE_COLORS: dict[str, str] = {
    "t6_lang": "#DCEAF7",
    "t1_punct": "#F6DFB8",
    "t4_confusables": "#F5D6E0",
    "t2_ner": "#DDF3E4",
    "t3_time": "#EAE2F8",
}

_MODULE_INTRO: dict[str, str] = {
    "t6_lang": (
        "<b>T6 · Fremdsprachen-Finder ({lang=…}):</b> Erkennt englische, französische, "
        "lateinische, italienische und spanische Zitate oder Sätze (0 MB Download). "
        "Djot-Markup bleibt geschützt."
    ),
    "t1_punct": (
        "<b>T1 · Stummer Komma-Lektor (ONNX INT8):</b> Markiert fehlende Kommas und "
        "eindeutige Satzzeichen-Ausreißer dezent im Editor. Ein strikter Diff-Filter "
        "garantiert, dass niemals Wörter umformuliert werden."
    ),
    "t4_confusables": (
        "<b>T4 · Verwechslungs-Radar (ONNX INT8):</b> Prüft deutsche Stolperpaare "
        "(<i>das/dass, seid/seit, wieder/wider, viel/fiel, den/denn, wen/wenn, in/ihn, "
        "im/ihm, tod/tot, lehre/leere, waise/weise</i>) im Satzkontext."
    ),
    "t2_ner": (
        "<b>T2 · Begriffs-, Orts- & Namen-Radar (GLiNER ONNX INT8):</b> Zero-Shot-NER "
        "mit frei wählbaren Etiketten — gleicht gegen <code>lexikon.yaml</code> und "
        "<code>woerterbuch.txt</code> ab und übernimmt neue Treffer per 1-Klick."
    ),
    "t3_time": (
        "<b>T3 · Zeit- & Epochen-Finder (0 MB extra):</b> Erkennt exakte Daten, "
        "Jahrhunderte, Epochen und relative Zeitangaben (<i>„im Frühjahr des folgenden "
        "Jahres“</i>) und legt direkt Entwürfe in <code>zeitschiene.yaml</code> an "
        "(nutzt optional zusätzlich T2-GLiNER, falls geladen)."
    ),
}


class TextCoreDialog(QDialog):
    """Zentraler, nicht-modaler Dialog für `text_core` (Analyse T6/T1/T4 & Modell-/Speicher-Manager)."""

    def __init__(
        self,
        ctx,
        service: TextCoreService,
        cfg: dict[str, Any],
        parent=None,
    ) -> None:
        super().__init__(parent or getattr(ctx, "window", None))
        self.ctx = ctx
        self.service = service
        self.cfg = cfg
        self._loading = False
        self._hits: list[TextSuggestion] = []
        self._entity_hits: list[EntityHit] = []
        self._time_hits: list[TimeHit] = []
        self._echo_hits: list[NoteEchoHit] = []
        self._dup_hits: list[DuplicateHit] = []
        self._ignored: set[tuple[str, int, str, str]] = set()
        self._scan_fingerprint: str = ""
        self._download_worker: TextCoreDownloadWorker | None = None
        self._module_widgets: dict[str, dict[str, Any]] = {}

        self.setWindowTitle("Text-Analyse-Paket (text_core · Buch-Turbo)")
        self.setMinimumSize(820, 520)
        self.resize(940, 640)
        self._build_ui()
        self._load_cfg_to_ui()
        self.refresh_storage_ui()
        self._update_module_controls()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, stretch=1)

        # --- Tab 1: Analyse (T6 / T1 / T4) ---
        tab_analyze = QWidget()
        al = QVBoxLayout(tab_analyze)
        al.setContentsMargins(10, 10, 10, 10)
        al.setSpacing(8)

        # Modul-Auswahlleiste
        mod_row = QHBoxLayout()
        mod_row.addWidget(QLabel("<b>Analyse-Modul:</b>"))
        self.cmb_module = QComboBox()
        self.cmb_module.addItem("🌐 T6 · Fremdsprachen-Finder ({lang=…})", "t6_lang")
        self.cmb_module.addItem("✏️ T1 · Stummer Komma-Lektor (ONNX)", "t1_punct")
        self.cmb_module.addItem("🔎 T4 · Verwechslungs-Radar (das/dass, seid/seit, …)", "t4_confusables")
        self.cmb_module.addItem("🧭 T2 · Begriffs-, Orts- & Namen-Radar (GLiNER ONNX)", "t2_ner")
        self.cmb_module.addItem("⏳ T3 · Zeit- & Epochen-Finder (0 MB / +GLiNER)", "t3_time")
        self.cmb_module.currentIndexChanged.connect(self._on_module_changed)
        mod_row.addWidget(self.cmb_module, stretch=1)

        self.lbl_lang_prefix = QLabel("Grundsprache:")
        self.cmb_default_lang = QComboBox()
        for code, label in LANG_DISPLAY_NAMES.items():
            self.cmb_default_lang.addItem(label, code)
        self.cmb_default_lang.currentIndexChanged.connect(self._on_cfg_changed)
        mod_row.addWidget(self.lbl_lang_prefix)
        mod_row.addWidget(self.cmb_default_lang)
        al.addLayout(mod_row)

        self.lbl_intro = QLabel(_MODULE_INTRO["t6_lang"])
        self.lbl_intro.setWordWrap(True)
        al.addWidget(self.lbl_intro)

        # Kontext-Zeile für T2 (Etiketten-Profile & Filter)
        self.t2_row_widget = QWidget()
        t2_l = QHBoxLayout(self.t2_row_widget)
        t2_l.setContentsMargins(0, 0, 0, 0)
        t2_l.setSpacing(6)
        t2_l.addWidget(QLabel("Profil:"))
        self.cmb_t2_preset = QComboBox()
        for preset_name in NER_LABEL_PRESETS:
            self.cmb_t2_preset.addItem(preset_name)
        self.cmb_t2_preset.currentTextChanged.connect(self._on_t2_preset_changed)
        t2_l.addWidget(self.cmb_t2_preset)
        t2_l.addWidget(QLabel("Etiketten:"))
        self.edit_t2_labels = QLineEdit()
        self.edit_t2_labels.setPlaceholderText("Kommagetrennte Etiketten, z. B. Person, Ort, Fachterminus")
        self.edit_t2_labels.editingFinished.connect(self._on_cfg_changed)
        t2_l.addWidget(self.edit_t2_labels, stretch=1)
        self.chk_t2_only_new = QCheckBox("Nur neue Begriffe")
        self.chk_t2_only_new.setToolTip("Blendet Begriffe aus, die bereits in lexikon.yaml oder woerterbuch.txt stehen.")
        self.chk_t2_only_new.toggled.connect(self._on_cfg_changed)
        t2_l.addWidget(self.chk_t2_only_new)
        self.t2_row_widget.setVisible(False)
        al.addWidget(self.t2_row_widget)

        # Kontext-Zeile für T3 (Zeitschienen-Spur)
        self.t3_row_widget = QWidget()
        t3_l = QHBoxLayout(self.t3_row_widget)
        t3_l.setContentsMargins(0, 0, 0, 0)
        t3_l.setSpacing(6)
        t3_l.addWidget(QLabel("Ziel-Spur in zeitschiene.yaml:"))
        self.cmb_t3_track = QComboBox()
        self.cmb_t3_track.setEditable(True)
        for tr in ("Haupthandlung", "Nebenhandlung", "Weltgeschehen", "Biografie", "Lokalgeschichte"):
            self.cmb_t3_track.addItem(tr)
        t3_l.addWidget(self.cmb_t3_track)
        t3_l.addStretch()
        self.t3_row_widget.setVisible(False)
        al.addWidget(self.t3_row_widget)

        # Hinweis-Banner, falls gewähltes ONNX-Modul noch nicht geladen ist
        self.banner_missing = QFrame()
        self.banner_missing.setFrameShape(QFrame.Shape.StyledPanel)
        bl = QHBoxLayout(self.banner_missing)
        bl.setContentsMargins(10, 6, 10, 6)
        self.lbl_missing = QLabel("")
        self.lbl_missing.setWordWrap(True)
        self.btn_goto_setup = QPushButton("⚙ Jetzt im Modell-Manager laden…")
        self.btn_goto_setup.clicked.connect(lambda: self.tabs.setCurrentIndex(2))
        bl.addWidget(self.lbl_missing, stretch=1)
        bl.addWidget(self.btn_goto_setup)
        self.banner_missing.setVisible(False)
        al.addWidget(self.banner_missing)

        opt_row = QHBoxLayout()
        self.chk_hl = QCheckBox("Treffer im Editor farbig hervorheben")
        self.chk_hl.toggled.connect(self._on_cfg_changed)
        opt_row.addWidget(self.chk_hl)
        opt_row.addStretch()
        self.btn_reset_ignored = QPushButton("Ignorierte zurücksetzen")
        self.btn_reset_ignored.setEnabled(False)
        self.btn_reset_ignored.clicked.connect(self._reset_ignored)
        opt_row.addWidget(self.btn_reset_ignored)
        al.addLayout(opt_row)

        self.list_hits = QListWidget()
        self.list_hits.itemClicked.connect(self._jump_to_item)
        self.list_hits.itemDoubleClicked.connect(self._apply_selected)
        al.addWidget(self.list_hits, stretch=1)

        self.lbl_hit_detail = QLabel("")
        self.lbl_hit_detail.setWordWrap(True)
        self.lbl_hit_detail.setStyleSheet("font-size: 11px; opacity: 0.85;")
        al.addWidget(self.lbl_hit_detail)

        act_row = QHBoxLayout()
        self.btn_scan = QPushButton("🔍 Dokument prüfen")
        self.btn_scan.clicked.connect(self.run_active_scan)
        self.btn_apply = QPushButton("Vorschlag übernehmen")
        self.btn_apply.setDefault(True)
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._apply_selected)
        self.btn_t2_lexicon = QPushButton("📖 In lexikon.yaml")
        self.btn_t2_lexicon.setEnabled(False)
        self.btn_t2_lexicon.setVisible(False)
        self.btn_t2_lexicon.clicked.connect(self._add_selected_to_lexicon)
        self.btn_t2_dict = QPushButton("📝 In woerterbuch.txt")
        self.btn_t2_dict.setEnabled(False)
        self.btn_t2_dict.setVisible(False)
        self.btn_t2_dict.clicked.connect(self._add_selected_to_dict)
        self.btn_t2_index = QPushButton("🔖 Stichwörter kopieren")
        self.btn_t2_index.setEnabled(False)
        self.btn_t2_index.setVisible(False)
        self.btn_t2_index.clicked.connect(self._copy_t2_index)
        self.btn_t3_timeline = QPushButton("⏳ In zeitschiene.yaml anlegen")
        self.btn_t3_timeline.setEnabled(False)
        self.btn_t3_timeline.setVisible(False)
        self.btn_t3_timeline.clicked.connect(self._add_selected_to_timeline)
        self.btn_taxo_card = QPushButton("🗂 Als .taxo-Zettel")
        self.btn_taxo_card.setToolTip("Als neuen Zettel im TaxoLang-Notizkasten (taxo/) anlegen")
        self.btn_taxo_card.setEnabled(False)
        self.btn_taxo_card.setVisible(False)
        self.btn_taxo_card.clicked.connect(self._add_selected_to_taxo)
        self.btn_ignore = QPushButton("Ignorieren")
        self.btn_ignore.setEnabled(False)
        self.btn_ignore.clicked.connect(self._ignore_selected)
        act_row.addWidget(self.btn_scan)
        act_row.addWidget(self.btn_apply)
        act_row.addWidget(self.btn_t2_lexicon)
        act_row.addWidget(self.btn_t2_dict)
        act_row.addWidget(self.btn_t2_index)
        act_row.addWidget(self.btn_t3_timeline)
        act_row.addWidget(self.btn_taxo_card)
        act_row.addWidget(self.btn_ignore)
        act_row.addStretch()
        al.addLayout(act_row)

        self.lbl_analyze_status = QLabel("Bereit.")
        al.addWidget(self.lbl_analyze_status)

        self.tabs.addTab(tab_analyze, "🔍 Analyse (T6 · T1 · T4 · T2 · T3)")

        # --- Tab 2: ProjektGedächtnis & Doppelungs-Radar (T5) ---
        tab_memory = QWidget()
        mem_l = QVBoxLayout(tab_memory)
        mem_l.setContentsMargins(10, 10, 10, 10)
        mem_l.setSpacing(8)

        mem_head = QHBoxLayout()
        self.lbl_t5_info = QLabel(
            "<b>T5 · ProjektGedächtnis & Doppelungs-Radar:</b> Lokaler Absatz-Index mit "
            "Hash-Cache (sofort 0 MB Basis · optionales ONNX-Semantik-Upgrade)."
        )
        self.lbl_t5_info.setWordWrap(True)
        self.btn_t5_sync = QPushButton("🔄 Index aktualisieren")
        self.btn_t5_sync.clicked.connect(self._run_t5_sync)
        self.chk_t5_taxo = QCheckBox("taxo/-Zettel einbeziehen")
        self.chk_t5_taxo.setChecked(bool(self.cfg.get("t5_include_taxo", True)))
        self.chk_t5_taxo.toggled.connect(self._on_t5_taxo_toggled)
        mem_head.addWidget(self.lbl_t5_info, stretch=1)
        mem_head.addWidget(self.chk_t5_taxo)
        mem_head.addWidget(self.btn_t5_sync)
        mem_l.addLayout(mem_head)

        # Sektion A: Notiz-Echo
        grp_echo = QGroupBox("Notiz-Echo (passende Notizen & @key-Quellen zum aktuellen Absatz)")
        el = QVBoxLayout(grp_echo)
        echo_top = QHBoxLayout()
        self.btn_t5_echo = QPushButton("🔍 Zum aktuellen Absatz suchen")
        self.btn_t5_echo.clicked.connect(self._run_t5_echo)
        self.btn_t5_insert_cite = QPushButton("📎 Zitat [@key] einfügen")
        self.btn_t5_insert_cite.setEnabled(False)
        self.btn_t5_insert_cite.clicked.connect(self._insert_selected_echo_cite)
        self.btn_t5_open_note = QPushButton("📂 Notiz öffnen")
        self.btn_t5_open_note.setEnabled(False)
        self.btn_t5_open_note.clicked.connect(self._open_selected_echo_note)
        echo_top.addWidget(self.btn_t5_echo)
        echo_top.addWidget(self.btn_t5_insert_cite)
        echo_top.addWidget(self.btn_t5_open_note)
        echo_top.addStretch()
        el.addLayout(echo_top)

        self.list_t5_echo = QListWidget()
        self.list_t5_echo.currentRowChanged.connect(self._on_echo_row_changed)
        self.list_t5_echo.itemDoubleClicked.connect(lambda _it: self._open_selected_echo_note())
        el.addWidget(self.list_t5_echo, stretch=1)
        mem_l.addWidget(grp_echo, stretch=1)

        # Sektion B: Doppelungs-Radar
        grp_dup = QGroupBox("Doppelungs-Radar (kapitelübergreifende Wiederholungen & ähnliche Anekdoten)")
        dl = QVBoxLayout(grp_dup)
        dup_top = QHBoxLayout()
        self.btn_t5_dups = QPushButton("🔍 Projekt auf Doppelungen prüfen")
        self.btn_t5_dups.clicked.connect(self._run_t5_dups)
        self.btn_t5_open_a = QPushButton("📂 Stelle A öffnen")
        self.btn_t5_open_a.setEnabled(False)
        self.btn_t5_open_a.clicked.connect(lambda: self._open_selected_dup("a"))
        self.btn_t5_open_b = QPushButton("📂 Stelle B öffnen")
        self.btn_t5_open_b.setEnabled(False)
        self.btn_t5_open_b.clicked.connect(lambda: self._open_selected_dup("b"))
        dup_top.addWidget(self.btn_t5_dups)
        dup_top.addWidget(self.btn_t5_open_a)
        dup_top.addWidget(self.btn_t5_open_b)
        dup_top.addStretch()
        dl.addLayout(dup_top)

        self.list_t5_dups = QListWidget()
        self.list_t5_dups.currentRowChanged.connect(self._on_dup_row_changed)
        dl.addWidget(self.list_t5_dups, stretch=1)
        mem_l.addWidget(grp_dup, stretch=1)

        self.lbl_t5_status = QLabel("Bereit — erfordert ein geöffnetes Buchprojekt.")
        mem_l.addWidget(self.lbl_t5_status)

        self.tabs.addTab(tab_memory, "🧠 ProjektGedächtnis (T5)")

        # --- Tab 3: Einrichtung, Sidecar & Speicher-Manager (T0) ---
        tab_setup = QWidget()
        sl = QVBoxLayout(tab_setup)
        sl.setContentsMargins(10, 10, 10, 10)
        sl.setSpacing(8)

        grp_storage = QGroupBox("Speicherplatz & Datenordner")
        st_l = QVBoxLayout(grp_storage)
        self.lbl_storage_summary = QLabel("")
        self.lbl_storage_summary.setWordWrap(True)
        st_l.addWidget(self.lbl_storage_summary)
        self.bar_storage = QProgressBar()
        self.bar_storage.setRange(0, 100)
        self.bar_storage.setTextVisible(True)
        st_l.addWidget(self.bar_storage)

        st_btns = QHBoxLayout()
        btn_open_dir = QPushButton("📂 Ordner öffnen")
        btn_open_dir.clicked.connect(self._open_data_dir)
        self.btn_clear_cache = QPushButton("🧹 Cache leeren")
        self.btn_clear_cache.clicked.connect(self._clear_cache)
        st_btns.addWidget(btn_open_dir)
        st_btns.addWidget(self.btn_clear_cache)
        st_btns.addStretch()
        st_l.addLayout(st_btns)
        sl.addWidget(grp_storage)

        grp_sidecar = QGroupBox("Rust-Sidecar (text-core-sidecar · ONNX CPU)")
        sc_l = QVBoxLayout(grp_sidecar)
        self.lbl_sidecar_status = QLabel("")
        self.lbl_sidecar_status.setWordWrap(True)
        sc_l.addWidget(self.lbl_sidecar_status)

        sc_btns = QHBoxLayout()
        self.btn_sidecar_dev = QPushButton("⚙ Lokalen Build übernehmen")
        self.btn_sidecar_dev.clicked.connect(self._install_dev_sidecar)
        self.btn_sidecar_zip = QPushButton("📥 Sidecar-ZIP / EXE importieren…")
        self.btn_sidecar_zip.clicked.connect(self._import_sidecar_zip)
        self.btn_sidecar_remove = QPushButton("🗑 Sidecar entfernen")
        self.btn_sidecar_remove.clicked.connect(self._remove_sidecar)
        sc_btns.addWidget(self.btn_sidecar_dev)
        sc_btns.addWidget(self.btn_sidecar_zip)
        sc_btns.addWidget(self.btn_sidecar_remove)
        sc_btns.addStretch()
        sc_l.addLayout(sc_btns)
        sl.addWidget(grp_sidecar)

        grp_models = QGroupBox("Modulare Analyse-Pakete (einzeln laden & entfernen)")
        ml_outer = QVBoxLayout(grp_models)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(2, 2, 2, 2)
        scroll_layout.setSpacing(6)

        for item in TEXT_CORE_CATALOG:
            card = QFrame()
            card.setFrameShape(QFrame.Shape.StyledPanel)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 7, 10, 7)
            cl.setSpacing(3)

            head = QHBoxLayout()
            lbl_title = QLabel(f"<b>{item.code} · {item.title}</b>")
            lbl_badge = QLabel("")
            head.addWidget(lbl_title)
            head.addStretch()
            head.addWidget(lbl_badge)
            cl.addLayout(head)

            lbl_desc = QLabel(
                f"{item.description} "
                f"<span style='opacity:0.8'>({item.size_hint} · Lizenz: {item.license_hint})</span>"
            )
            lbl_desc.setWordWrap(True)
            lbl_desc.setStyleSheet("font-size: 11px;")
            cl.addWidget(lbl_desc)

            row_btn = QHBoxLayout()
            lbl_meta = QLabel("")
            lbl_meta.setStyleSheet("font-size: 11px; opacity: 0.85;")
            row_btn.addWidget(lbl_meta)
            row_btn.addStretch()

            btn_dl: QPushButton | None = None
            btn_rm: QPushButton | None = None
            if item.kind == "model_files":
                btn_dl = QPushButton("⬇ Laden")
                btn_dl.clicked.connect(lambda _checked=False, iid=item.id: self._download_model(iid))
                btn_rm = QPushButton("🗑 Entfernen")
                btn_rm.clicked.connect(lambda _checked=False, iid=item.id: self._remove_model(iid))
                row_btn.addWidget(btn_dl)
                row_btn.addWidget(btn_rm)

            cl.addLayout(row_btn)
            scroll_layout.addWidget(card)
            self._module_widgets[item.id] = {
                "badge": lbl_badge,
                "meta": lbl_meta,
                "btn_dl": btn_dl,
                "btn_rm": btn_rm,
            }

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        ml_outer.addWidget(scroll)
        sl.addWidget(grp_models, stretch=1)

        dl_row = QHBoxLayout()
        self.bar_download = QProgressBar()
        self.bar_download.setRange(0, 100)
        self.bar_download.setVisible(False)
        self.btn_cancel_dl = QPushButton("Abbrechen")
        self.btn_cancel_dl.setVisible(False)
        self.btn_cancel_dl.clicked.connect(self._cancel_download)
        dl_row.addWidget(self.bar_download, stretch=1)
        dl_row.addWidget(self.btn_cancel_dl)
        sl.addLayout(dl_row)

        self.lbl_dl_status = QLabel("")
        sl.addWidget(self.lbl_dl_status)

        self.tabs.addTab(tab_setup, "⚙ Einrichtung & Speicher (T0)")

        footer = QHBoxLayout()
        footer.addStretch()
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)
        footer.addWidget(btn_close)
        root.addLayout(footer)

    def _active_module_id(self) -> str:
        return str(self.cmb_module.currentData() or "t6_lang")

    def _load_cfg_to_ui(self) -> None:
        self._loading = True
        try:
            mod = str(self.cfg.get("active_module", "t6_lang"))
            m_idx = self.cmb_module.findData(mod)
            if m_idx >= 0:
                self.cmb_module.setCurrentIndex(m_idx)
            lang = str(self.cfg.get("default_lang", "de")).lower()
            l_idx = self.cmb_default_lang.findData(lang)
            if l_idx >= 0:
                self.cmb_default_lang.setCurrentIndex(l_idx)
            self.chk_hl.setChecked(bool(self.cfg.get("highlight_hits", True)))
            self.edit_t2_labels.setText(
                str(self.cfg.get("t2_labels", ", ".join(NER_LABEL_PRESETS["Buch / Sachbuch"])))
            )
            self.chk_t2_only_new.setChecked(bool(self.cfg.get("t2_only_new", False)))
        finally:
            self._loading = False

    def _on_t2_preset_changed(self, preset_name: str) -> None:
        if self._loading:
            return
        labels = NER_LABEL_PRESETS.get(preset_name)
        if labels:
            self.edit_t2_labels.setText(", ".join(labels))
            self._on_cfg_changed()

    def _refresh_t3_tracks(self) -> None:
        tl = getattr(self.ctx, "timeline", None)
        if tl is None or not getattr(tl, "tracks", None):
            return
        current = self.cmb_t3_track.currentText().strip()
        existing = {self.cmb_t3_track.itemText(i) for i in range(self.cmb_t3_track.count())}
        for tr in tl.tracks:
            if tr not in existing:
                self.cmb_t3_track.addItem(tr)
        if current:
            self.cmb_t3_track.setCurrentText(current)

    def _update_module_controls(self) -> None:
        mod = self._active_module_id()
        is_t6 = mod == "t6_lang"
        is_t2 = mod == "t2_ner"
        is_t3 = mod == "t3_time"
        is_text_edit_mod = mod in ("t6_lang", "t1_punct", "t4_confusables")

        self.lbl_lang_prefix.setVisible(is_t6)
        self.cmb_default_lang.setVisible(is_t6)
        self.t2_row_widget.setVisible(is_t2)
        self.t3_row_widget.setVisible(is_t3)
        if is_t3:
            self._refresh_t3_tracks()

        self.lbl_intro.setText(_MODULE_INTRO.get(mod, ""))
        self.btn_apply.setVisible(is_text_edit_mod)
        self.btn_apply.setText("Mit {lang=…} klammern" if is_t6 else "Vorschlag übernehmen")
        self.btn_t2_lexicon.setVisible(is_t2)
        self.btn_t2_dict.setVisible(is_t2)
        self.btn_t2_index.setVisible(is_t2)
        self.btn_t3_timeline.setVisible(is_t3)
        has_taxo_svc = (
            hasattr(self.ctx, "get_service")
            and self.ctx.get_service("taxo_kasten") is not None
        )
        self.btn_taxo_card.setVisible((is_t2 or is_t3) and has_taxo_svc)

        avail = self.service.is_available(mod)
        if not avail:
            item = CATALOG_BY_ID.get(mod)
            rt = self.service.runtime_status()
            if not rt["sidecar_ready"] or not rt["onnx"]:
                msg = (
                    f"<b>{item.code if item else mod}</b> benötigt das ONNX-fähige Rust-Sidecar "
                    f"(v0.3+) sowie das zugehörige Modell."
                )
            elif item and item.capability and item.capability not in rt["capabilities"]:
                msg = (
                    f"<b>{item.code}</b> benötigt das aktuelle Rust-Sidecar v0.3+ "
                    f"(im Einrichtungs-Tab auf „Lokalen Build übernehmen“ klicken)."
                )
            else:
                msg = (
                    f"Das Modell für <b>{item.code if item else mod}</b> ({item.size_hint if item else ''}) "
                    f"ist noch nicht geladen."
                )
            self.lbl_missing.setText(msg)
            self.banner_missing.setVisible(True)
        else:
            self.banner_missing.setVisible(False)

    def _on_module_changed(self) -> None:
        if self._loading:
            return
        self.cfg["active_module"] = self._active_module_id()
        self.ctx.save_config(self.cfg)
        self._update_module_controls()
        if self.service.is_available(self._active_module_id()):
            self.run_active_scan()
        else:
            self._hits = []
            self._entity_hits = []
            self._time_hits = []
            self._populate_hits()

    def _on_cfg_changed(self) -> None:
        if self._loading:
            return
        self.cfg["default_lang"] = str(self.cmb_default_lang.currentData() or "de")
        self.cfg["highlight_hits"] = self.chk_hl.isChecked()
        self.cfg["t2_labels"] = self.edit_t2_labels.text().strip()
        self.cfg["t2_only_new"] = self.chk_t2_only_new.isChecked()
        self.ctx.save_config(self.cfg)
        if self._active_module_id() == "t2_ner" and self._entity_hits:
            self._populate_hits()
        else:
            self._update_highlights()

    # --- Einheitlicher Analyse-Flow (T6 / T1 / T4) ---

    def _reset_ignored(self) -> None:
        self._ignored.clear()
        self.btn_reset_ignored.setEnabled(False)
        self.run_active_scan()

    def run_t6_scan(self) -> None:
        """Abwärtskompatibler Alias (wählt T6 und prüft)."""
        idx = self.cmb_module.findData("t6_lang")
        if idx >= 0 and self.cmb_module.currentIndex() != idx:
            self._loading = True
            self.cmb_module.setCurrentIndex(idx)
            self._loading = False
            self._update_module_controls()
        self.run_active_scan()

    def run_active_scan(self) -> None:
        mod = self._active_module_id()
        self._update_module_controls()
        if not self.service.is_available(mod):
            self._hits = []
            self._entity_hits = []
            self._time_hits = []
            self._populate_hits()
            self.lbl_analyze_status.setText("Modul noch nicht eingerichtet — bitte im Tab Einrichtung laden.")
            return

        text = _get_raw_editor_text(self.ctx)
        fp = _doc_fingerprint(text)
        default_lang = str(self.cfg.get("default_lang", "de"))
        min_words = int(self.cfg.get("min_words", 3))
        min_chars = int(self.cfg.get("min_chars", 16))
        min_conf = float(self.cfg.get("min_confidence", 0.56))
        t1_conf = float(self.cfg.get("t1_min_confidence", 0.78))
        t4_conf = float(self.cfg.get("t4_min_confidence", 0.82))
        t4_margin = float(self.cfg.get("t4_min_margin", 0.45))
        t2_labels = [
            s.strip()
            for s in (self.edit_t2_labels.text() or "").split(",")
            if s.strip()
        ] or list(NER_LABEL_PRESETS["Buch / Sachbuch"])
        t2_threshold = float(self.cfg.get("t2_threshold", 0.45))
        known_lex = collect_known_lexicon_terms(self.ctx) if mod == "t2_ner" else set()
        known_dict = collect_known_dict_words(self.ctx) if mod == "t2_ner" else set()

        self.btn_scan.setEnabled(False)
        self.lbl_analyze_status.setText("Prüfe Dokument im Hintergrund (ONNX/Rust) …")

        def _work() -> tuple[str, str, list[Any]]:
            if mod == "t6_lang":
                spans = self.service.detect_languages(
                    text,
                    default_lang=default_lang,
                    min_words=min_words,
                    min_chars=min_chars,
                    min_confidence=min_conf,
                )
                return mod, fp, [s.to_suggestion() for s in spans]
            if mod == "t1_punct":
                return mod, fp, self.service.check_punctuation(text, min_confidence=t1_conf)
            if mod == "t4_confusables":
                return (
                    mod,
                    fp,
                    self.service.check_confusables(
                        text, min_confidence=t4_conf, min_margin=t4_margin
                    ),
                )
            if mod == "t2_ner":
                return (
                    mod,
                    fp,
                    self.service.extract_entities(
                        text,
                        labels=t2_labels,
                        threshold=t2_threshold,
                        known_lexicon=known_lex,
                        known_dict=known_dict,
                    ),
                )
            if mod == "t3_time":
                return mod, fp, self.service.extract_time_expressions(text, include_ner=True)
            return mod, fp, []

        def _done(payload: tuple[str, str, list[Any]]) -> None:
            self.btn_scan.setEnabled(True)
            res_mod, result_fp, all_hits = payload
            if res_mod != self._active_module_id():
                return
            self._scan_fingerprint = result_fp
            self._hits = []
            self._entity_hits = []
            self._time_hits = []
            if res_mod == "t2_ner":
                self._entity_hits = [h for h in all_hits if h.fingerprint not in self._ignored]
            elif res_mod == "t3_time":
                self._time_hits = [h for h in all_hits if h.fingerprint not in self._ignored]
            else:
                self._hits = [h for h in all_hits if h.fingerprint not in self._ignored]
            self._populate_hits()

        def _err(err_msg: str) -> None:
            self.btn_scan.setEnabled(True)
            self.lbl_analyze_status.setText(f"Fehler bei der Prüfung: {err_msg}")

        self.ctx.run_background(_work, on_done=_done, on_error=_err)

    def _visible_entity_hits(self) -> list[EntityHit]:
        if self.chk_t2_only_new.isChecked():
            return [h for h in self._entity_hits if not (h.in_lexicon or h.in_dict)]
        return list(self._entity_hits)

    def _populate_hits(self) -> None:
        self.list_hits.clear()
        self.lbl_hit_detail.setText("")
        mod = self._active_module_id()

        if mod == "t2_ner":
            vis = self._visible_entity_hits()
            if not vis:
                empty = QListWidgetItem(
                    "Keine passenden Entitäten gefunden"
                    + (" (Filter „Nur neue Begriffe“ aktiv)." if self.chk_t2_only_new.isChecked() else ".")
                )
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_hits.addItem(empty)
            else:
                for idx, ent in enumerate(vis):
                    pct = int(round(ent.score * 100))
                    flags: list[str] = []
                    if ent.in_lexicon:
                        flags.append("im Lexikon")
                    if ent.in_dict:
                        flags.append("im Wörterbuch")
                    flag_txt = f"  [{', '.join(flags)}]" if flags else "  [NEU]"
                    label = (
                        f"🧭 Z. {ent.line} [{ent.label} · {pct} %]:  "
                        f"„{ent.text}“{flag_txt}"
                    )
                    item = QListWidgetItem(label)
                    item.setToolTip(f"Etikett: {ent.label}\nKontext: {ent.context}")
                    item.setData(Qt.ItemDataRole.UserRole, idx)
                    self.list_hits.addItem(item)
                self.list_hits.setCurrentRow(0)
                self.lbl_hit_detail.setText(
                    f"Etikett: {vis[0].label} ({int(round(vis[0].score * 100))} %)  |  Kontext: {vis[0].context}"
                )
            has_any = bool(vis)
            self.btn_t2_lexicon.setEnabled(has_any)
            self.btn_t2_dict.setEnabled(has_any)
            self.btn_t2_index.setEnabled(has_any)
            self.btn_taxo_card.setEnabled(has_any)
            self.btn_ignore.setEnabled(has_any)
            count_shown = len(vis)
        elif mod == "t3_time":
            if not self._time_hits:
                empty = QListWidgetItem("Keine Zeitangaben oder Epochen im Dokument gefunden.")
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_hits.addItem(empty)
            else:
                for idx, th in enumerate(self._time_hits):
                    sort_info = f" · Sort: {th.sort_key}" if th.sort_key else ""
                    src_tag = " +GLiNER" if th.source == "gliner" else ""
                    label = (
                        f"⏳ Z. {th.line} [{th.kind}{sort_info}{src_tag}]:  "
                        f"„{th.date_label}“"
                    )
                    item = QListWidgetItem(label)
                    item.setToolTip(f"Titel-Vorschlag: {th.suggested_title}\nKontext: {th.context}")
                    item.setData(Qt.ItemDataRole.UserRole, idx)
                    self.list_hits.addItem(item)
                self.list_hits.setCurrentRow(0)
                self.lbl_hit_detail.setText(
                    f"Vorschlag Zeitschiene: „{self._time_hits[0].suggested_title}“  |  Kontext: {self._time_hits[0].context}"
                )
            has_any = bool(self._time_hits)
            self.btn_t3_timeline.setEnabled(has_any)
            self.btn_taxo_card.setEnabled(has_any)
            self.btn_ignore.setEnabled(has_any)
            count_shown = len(self._time_hits)
        else:
            if not self._hits:
                empty_txt = {
                    "t6_lang": "Keine fremdsprachigen Zitate oder Sätze gefunden.",
                    "t1_punct": "Keine offenen Komma- oder Satzzeichen-Hinweise.",
                    "t4_confusables": "Keine verdächtigen Wortverwechslungen gefunden.",
                }.get(mod, "Keine Treffer gefunden.")
                empty = QListWidgetItem(empty_txt)
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_hits.addItem(empty)
            else:
                icon = {"t6_lang": "🌐", "t1_punct": "✏️", "t4_confusables": "🔎"}.get(mod, "•")
                for idx, hit in enumerate(self._hits):
                    pct = int(round(hit.confidence * 100))
                    orig_p = hit.original if len(hit.original) <= 52 else hit.original[:49] + "…"
                    repl_p = hit.replacement if len(hit.replacement) <= 52 else hit.replacement[:49] + "…"
                    label = (
                        f"{icon} Z. {hit.line} [{hit.badge} · {pct} %]:  "
                        f"„{orig_p}“  →  „{repl_p}“"
                    )
                    item = QListWidgetItem(label)
                    item.setToolTip(f"{hit.reason}\nKontext: {hit.context}")
                    item.setData(Qt.ItemDataRole.UserRole, idx)
                    self.list_hits.addItem(item)
                self.list_hits.setCurrentRow(0)
                self._show_hit_detail(self._hits[0])
            has_any = bool(self._hits)
            self.btn_apply.setEnabled(has_any)
            self.btn_ignore.setEnabled(has_any)
            count_shown = len(self._hits)

        self.btn_reset_ignored.setEnabled(bool(self._ignored))

        engine_txt = (
            "Rust-Sidecar (ONNX)"
            if self.service.runtime_status().get("onnx")
            else (
                "Rust-Sidecar"
                if self.service.runtime_status().get("sidecar_ready")
                else "Python-Fallback"
            )
        )
        ignored_note = f" ({len(self._ignored)} ignoriert)" if self._ignored else ""
        self.lbl_analyze_status.setText(
            f"{count_shown} Fundstelle(n){ignored_note} · Engine: {engine_txt}."
        )
        self.ctx.show_status(f"text_core: {count_shown} Fundstelle(n){ignored_note}.")
        self._update_highlights()

    def _show_hit_detail(self, hit: TextSuggestion) -> None:
        self.lbl_hit_detail.setText(f"{hit.reason}  |  Kontext: {hit.context}")

    def _update_highlights(self) -> None:
        mod = self._active_module_id()
        if not self.cfg.get("highlight_hits", True):
            self.ctx.clear_highlights()
            return
        if mod == "t2_ner":
            ranges = [(h.start, h.end - h.start) for h in self._visible_entity_hits()]
        elif mod == "t3_time":
            ranges = [(h.start, h.end - h.start) for h in self._time_hits]
        else:
            ranges = [(h.start, h.end - h.start) for h in self._hits]
        if ranges:
            color = _MODULE_COLORS.get(mod, "#DCEAF7")
            self.ctx.set_highlights(ranges, color=color)
        else:
            self.ctx.clear_highlights()

    def _current_hit(self) -> TextSuggestion | None:
        item = self.list_hits.currentItem()
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self._hits):
            return None
        return self._hits[idx]

    def _current_entity(self) -> EntityHit | None:
        item = self.list_hits.currentItem()
        if item is None:
            return None
        vis = self._visible_entity_hits()
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(vis):
            return None
        return vis[idx]

    def _current_time_hit(self) -> TimeHit | None:
        item = self.list_hits.currentItem()
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self._time_hits):
            return None
        return self._time_hits[idx]

    def _jump_to_item(self, item: QListWidgetItem) -> None:
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None:
            return
        mod = self._active_module_id()
        if mod == "t2_ner":
            vis = self._visible_entity_hits()
            if idx >= len(vis):
                return
            ent = vis[idx]
            self.lbl_hit_detail.setText(
                f"Etikett: {ent.label} ({int(round(ent.score * 100))} %)  |  Kontext: {ent.context}"
            )
            start, end = ent.start, ent.end
        elif mod == "t3_time":
            if idx >= len(self._time_hits):
                return
            th = self._time_hits[idx]
            self.lbl_hit_detail.setText(
                f"Vorschlag Zeitschiene: „{th.suggested_title}“  |  Kontext: {th.context}"
            )
            start, end = th.start, th.end
        else:
            if idx >= len(self._hits):
                return
            hit = self._hits[idx]
            self._show_hit_detail(hit)
            start, end = hit.start, hit.end

        editor = self.ctx.editor
        doc_len = len(editor.toPlainText())
        cur = editor.textCursor()
        cur.setPosition(min(start, doc_len))
        cur.setPosition(min(end, doc_len), QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cur)
        editor.setFocus()

    def _apply_selected(self, _item=None) -> None:
        mod = self._active_module_id()
        if mod == "t2_ner":
            self._add_selected_to_lexicon()
            return
        if mod == "t3_time":
            self._add_selected_to_timeline()
            return
        hit = self._current_hit()
        if hit is None:
            return
        current_text = _get_raw_editor_text(self.ctx)
        if self._scan_fingerprint and _doc_fingerprint(current_text) != self._scan_fingerprint:
            QMessageBox.information(
                self,
                "Dokument geändert",
                "Der Text wurde seit der letzten Prüfung verändert. "
                "Die Fundstellen werden jetzt automatisch neu ermittelt.",
            )
            self.run_active_scan()
            return
        if current_text[hit.start : hit.end] != hit.original:
            self.run_active_scan()
            return

        editor = self.ctx.editor
        cur = editor.textCursor()
        cur.beginEditBlock()
        cur.setPosition(hit.start)
        cur.setPosition(hit.end, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(hit.replacement)
        cur.endEditBlock()
        self.ctx.show_status(
            f"Übernommen: „{hit.original[:32]}“ → „{hit.replacement[:36]}“ (Strg+Z macht rückgängig)."
        )
        self.run_active_scan()

    def _add_selected_to_lexicon(self) -> None:
        ent = self._current_entity()
        if ent is None:
            return
        ok, msg = add_entity_to_lexicon(self.ctx, ent)
        if ok:
            ent.in_lexicon = True
            self.ctx.show_status(msg)
            self.lbl_analyze_status.setText(f"✓ {msg}")
            self._populate_hits()
        else:
            QMessageBox.information(self, "Lexikon", msg)

    def _add_selected_to_dict(self) -> None:
        ent = self._current_entity()
        if ent is None:
            return
        ok, msg = add_entity_to_dictionary(self.ctx, ent.text)
        if ok:
            ent.in_dict = True
            self.ctx.show_status(msg)
            self.lbl_analyze_status.setText(f"✓ {msg}")
            self._populate_hits()
        else:
            QMessageBox.information(self, "Projektwörterbuch", msg)

    def _copy_t2_index(self) -> None:
        vis = self._visible_entity_hits()
        if not vis:
            return
        unique: dict[tuple[str, str], EntityHit] = {}
        for ent in vis:
            unique.setdefault((ent.label, ent.text.casefold()), ent)
        lines = [
            f"- **{ent.text}** ({ent.label})"
            for ent in sorted(unique.values(), key=lambda x: (x.label, x.text.casefold()))
        ]
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText("\n".join(lines))
        self.lbl_analyze_status.setText(
            f"✓ {len(lines)} eindeutige Stichwörter als Djot-Liste in die Zwischenablage kopiert."
        )

    def _add_selected_to_timeline(self) -> None:
        th = self._current_time_hit()
        if th is None:
            return
        track = self.cmb_t3_track.currentText().strip() or "Haupthandlung"
        ok, msg = add_time_hit_to_timeline(self.ctx, th, track=track)
        if ok:
            self.ctx.show_status(msg)
            self.lbl_analyze_status.setText(f"✓ {msg}")
        else:
            QMessageBox.information(self, "Zeitschiene", msg)

    def _add_selected_to_taxo(self) -> None:
        mod = self._active_module_id()
        if mod == "t2_ner":
            ent = self._current_entity()
            if ent is None:
                return
            ok, msg = add_entity_to_taxo(self.ctx, ent)
        elif mod == "t3_time":
            th = self._current_time_hit()
            if th is None:
                return
            track = self.cmb_t3_track.currentText().strip() or "Haupthandlung"
            ok, msg = add_time_hit_to_taxo(self.ctx, th, track=track)
        else:
            return
        if ok:
            self.ctx.show_status(msg)
            self.lbl_analyze_status.setText(f"✓ {msg}")
        else:
            QMessageBox.information(self, "TaxoLang-Notizkasten", msg)

    def _on_t5_taxo_toggled(self, checked: bool) -> None:
        self.cfg["t5_include_taxo"] = bool(checked)
        if hasattr(self.ctx, "save_config"):
            try:
                self.ctx.save_config(self.cfg)
            except Exception:
                pass

    def _ignore_selected(self) -> None:
        mod = self._active_module_id()
        if mod == "t2_ner":
            ent = self._current_entity()
            if ent is None:
                return
            self._ignored.add(ent.fingerprint)
            self._entity_hits = [h for h in self._entity_hits if h.fingerprint != ent.fingerprint]
            self._populate_hits()
            return
        if mod == "t3_time":
            th = self._current_time_hit()
            if th is None:
                return
            self._ignored.add(th.fingerprint)
            self._time_hits = [h for h in self._time_hits if h.fingerprint != th.fingerprint]
            self._populate_hits()
            return
        hit = self._current_hit()
        if hit is None:
            return
        self._ignored.add(hit.fingerprint)
        self.run_active_scan()

    # --- T5 ProjektGedächtnis & Doppelungs-Radar ---

    def _current_paragraph_for_echo(self) -> str:
        editor = getattr(self.ctx, "editor", None)
        if editor is None:
            return ""
        cur = editor.textCursor()
        sel = cur.selectedText().replace("\u2029", "\n").strip()
        if len(sel) >= 15:
            return sel
        block_txt = cur.block().text().strip()
        if len(block_txt) >= 15:
            return block_txt
        full = editor.toPlainText().strip()
        return full[:600]

    def _open_project_location(self, abs_path: str, start_pos: int, end_pos: int) -> None:
        target = Path(abs_path)
        if not target.is_file():
            QMessageBox.information(self, "Datei nicht gefunden", f"Datei existiert nicht mehr:\n{target}")
            return
        win = getattr(self.ctx, "window", None)
        if win is not None and hasattr(win, "load_document"):
            cur_doc = getattr(self.ctx, "current_doc", None)
            cur_path = Path(cur_doc.path).resolve() if (cur_doc and getattr(cur_doc, "path", None)) else None
            if cur_path != target.resolve():
                win.load_document(target)
        editor = getattr(self.ctx, "editor", None)
        if editor is not None:
            doc_len = len(editor.toPlainText())
            cur = editor.textCursor()
            cur.setPosition(min(max(0, start_pos), doc_len))
            cur.setPosition(min(max(start_pos, end_pos), doc_len), QTextCursor.MoveMode.KeepAnchor)
            editor.setTextCursor(cur)
            editor.setFocus()

    def _run_t5_sync(self) -> None:
        root = _project_root_from_ctx(self.ctx)
        if root is None:
            self.lbl_t5_status.setText("⚠ Kein Buchprojekt geöffnet — bitte zuerst ein Projekt öffnen.")
            return
        self.btn_t5_sync.setEnabled(False)
        self.lbl_t5_status.setText("Aktualisiere Projekt-Index im Hintergrund …")

        include_taxo = bool(self.cfg.get("t5_include_taxo", True))

        def _work() -> dict[str, Any]:
            return self.service.sync_project_memory(root, include_taxo=include_taxo)

        def _done(res: dict[str, Any]) -> None:
            self.btn_t5_sync.setEnabled(True)
            mode = "ONNX-Semantik + Basis" if res.get("onnx_active") else "0 MB Basis-Index"
            self.lbl_t5_status.setText(
                f"✓ Index aktuell ({mode}): {res['file_count']} Datei(en), "
                f"{res['chapter_chunks']} Kapitel-Absätze, {res['note_chunks']} Notiz-Absätze, "
                f"{len(res['bib_map'])} BibTeX-Keys ({res['recomputed_files']} Datei(en) neu berechnet)."
            )
            self.refresh_storage_ui()

        def _err(msg: str) -> None:
            self.btn_t5_sync.setEnabled(True)
            self.lbl_t5_status.setText(f"⚠ Index-Fehler: {msg}")

        self.ctx.run_background(_work, on_done=_done, on_error=_err)

    def _run_t5_echo(self) -> None:
        root = _project_root_from_ctx(self.ctx)
        if root is None:
            self.lbl_t5_status.setText("⚠ Kein Buchprojekt geöffnet — Notiz-Echo benötigt einen Projektordner.")
            return
        query = self._current_paragraph_for_echo()
        if len(query) < 12:
            self.lbl_t5_status.setText("Bitte Cursor in einen Absatz mit Text setzen oder einen Satz markieren.")
            return
        cur_doc = getattr(self.ctx, "current_doc", None)
        cur_rel = ""
        if cur_doc and getattr(cur_doc, "path", None):
            try:
                cur_rel = Path(cur_doc.path).resolve().relative_to(root.resolve()).as_posix()
            except Exception:
                cur_rel = Path(cur_doc.path).name

        self.btn_t5_echo.setEnabled(False)
        self.lbl_t5_status.setText("Suche passende Notizen & Quellen …")

        include_taxo = bool(self.cfg.get("t5_include_taxo", True))

        def _work() -> list[NoteEchoHit]:
            return self.service.find_related_notes(
                query, root, current_rel_path=cur_rel, include_taxo=include_taxo
            )

        def _done(hits: list[NoteEchoHit]) -> None:
            self.btn_t5_echo.setEnabled(True)
            self._echo_hits = hits
            self.list_t5_echo.clear()
            if not hits:
                empty = QListWidgetItem("Keine thematisch passenden Notizen im Projekt gefunden.")
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_t5_echo.addItem(empty)
                self.btn_t5_insert_cite.setEnabled(False)
                self.btn_t5_open_note.setEnabled(False)
            else:
                for idx, h in enumerate(hits):
                    pct = int(round(h.score * 100))
                    cites = f"  [{', '.join('@' + k for k in h.cite_keys)}]" if h.cite_keys else ""
                    item = QListWidgetItem(
                        f"📝 {pct} % · {h.rel_path} (Z. {h.line}){cites}\n    {h.preview}"
                    )
                    tip_lines = [f"Quelle: {h.rel_path}, Zeile {h.line} ({h.engine})"]
                    for k, title in h.bib_titles.items():
                        tip_lines.append(f"@{k}: {title or '(in literatur.bib)'}")
                    item.setToolTip("\n".join(tip_lines))
                    item.setData(Qt.ItemDataRole.UserRole, idx)
                    self.list_t5_echo.addItem(item)
                self.list_t5_echo.setCurrentRow(0)
            self.lbl_t5_status.setText(f"Notiz-Echo: {len(hits)} passende Fundstelle(n) gefunden.")

        def _err(msg: str) -> None:
            self.btn_t5_echo.setEnabled(True)
            self.lbl_t5_status.setText(f"⚠ Notiz-Echo-Fehler: {msg}")

        self.ctx.run_background(_work, on_done=_done, on_error=_err)

    def _on_echo_row_changed(self, row: int) -> None:
        valid = 0 <= row < len(self._echo_hits)
        self.btn_t5_open_note.setEnabled(valid)
        self.btn_t5_insert_cite.setEnabled(valid and bool(self._echo_hits[row].cite_keys))

    def _insert_selected_echo_cite(self) -> None:
        row = self.list_t5_echo.currentRow()
        if not (0 <= row < len(self._echo_hits)):
            return
        keys = self._echo_hits[row].cite_keys
        if not keys:
            return
        cite_str = "[" + "; ".join(f"@{k}" for k in keys) + "]"
        editor = getattr(self.ctx, "editor", None)
        if editor is not None:
            cur = editor.textCursor()
            cur.beginEditBlock()
            cur.insertText(cite_str)
            cur.endEditBlock()
            editor.setFocus()
            self.ctx.show_status(f"Zitat {cite_str} eingefügt (Strg+Z macht rückgängig).")

    def _open_selected_echo_note(self) -> None:
        row = self.list_t5_echo.currentRow()
        if not (0 <= row < len(self._echo_hits)):
            return
        h = self._echo_hits[row]
        self._open_project_location(h.abs_path, h.start, h.end)

    def _run_t5_dups(self) -> None:
        root = _project_root_from_ctx(self.ctx)
        if root is None:
            self.lbl_t5_status.setText("⚠ Kein Buchprojekt geöffnet — Doppelungs-Radar benötigt ein Projekt.")
            return
        self.btn_t5_dups.setEnabled(False)
        self.lbl_t5_status.setText("Prüfe alle Kapitel-Absätze auf Doppelungen …")

        def _work() -> list[DuplicateHit]:
            return self.service.find_duplicates(root)

        def _done(dups: list[DuplicateHit]) -> None:
            self.btn_t5_dups.setEnabled(True)
            self._dup_hits = dups
            self.list_t5_dups.clear()
            if not dups:
                empty = QListWidgetItem("Keine auffälligen Doppelungen zwischen Kapitel-Absätzen gefunden.")
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_t5_dups.addItem(empty)
                self.btn_t5_open_a.setEnabled(False)
                self.btn_t5_open_b.setEnabled(False)
            else:
                for idx, d in enumerate(dups):
                    pct = int(round(d.score * 100))
                    item = QListWidgetItem(
                        f"⚠ {pct} % · {d.rel_path_a} (Z. {d.line_a})  ↔  {d.rel_path_b} (Z. {d.line_b})\n"
                        f"    A: {d.preview_a}\n"
                        f"    B: {d.preview_b}"
                    )
                    item.setData(Qt.ItemDataRole.UserRole, idx)
                    self.list_t5_dups.addItem(item)
                self.list_t5_dups.setCurrentRow(0)
            self.lbl_t5_status.setText(f"Doppelungs-Radar: {len(dups)} verdächtige Überschneidung(en).")

        def _err(msg: str) -> None:
            self.btn_t5_dups.setEnabled(True)
            self.lbl_t5_status.setText(f"⚠ Doppelungs-Radar-Fehler: {msg}")

        self.ctx.run_background(_work, on_done=_done, on_error=_err)

    def _on_dup_row_changed(self, row: int) -> None:
        valid = 0 <= row < len(self._dup_hits)
        self.btn_t5_open_a.setEnabled(valid)
        self.btn_t5_open_b.setEnabled(valid)

    def _open_selected_dup(self, side: str) -> None:
        row = self.list_t5_dups.currentRow()
        if not (0 <= row < len(self._dup_hits)):
            return
        d = self._dup_hits[row]
        if side == "a":
            self._open_project_location(d.abs_path_a, d.start_a, d.end_a)
        else:
            self._open_project_location(d.abs_path_b, d.start_b, d.end_b)

    # --- T0 Speicher-, Sidecar- & Modell-Manager ---

    def refresh_storage_ui(self) -> None:
        st = self.service.storage
        used_b = st.get_total_used_bytes()
        free_b = st.get_free_disk_bytes()
        cache_b = st.get_cache_size_bytes()

        self.lbl_storage_summary.setText(
            f"Datenordner: <code>{st.base_dir}</code><br>"
            f"Belegt durch text_core: <b>{format_bytes_human(used_b)}</b> "
            f"(davon Cache: {format_bytes_human(cache_b)}) · "
            f"Frei auf Laufwerk: <b>{format_bytes_human(free_b)}</b>"
        )
        ref_bytes = max(1024 * 1024 * 1024, used_b)
        pct = min(100, int(round(used_b * 100 / ref_bytes)))
        self.bar_storage.setValue(pct)
        self.bar_storage.setFormat(f"{format_bytes_human(used_b)} belegt")
        self.btn_clear_cache.setEnabled(cache_b > 0)

        is_admin = bool(getattr(self.ctx, "is_admin", True))
        rt = self.service.runtime_status()
        src = rt["sidecar_source"]
        onnx_badge = "✓ aktiv" if rt["onnx"] else "nicht aktiv (Update auf v0.2+ nötig)"
        if src == "installed":
            sc_size = format_bytes_human(st.get_sidecar_size_bytes())
            sc_txt = (
                f"✓ <b>Installiert</b> (v{rt['version'] or '?'}, {sc_size}) · "
                f"ONNX: {onnx_badge} · "
                f"Funktionen: {', '.join(rt['capabilities']) or '–'}"
            )
        elif src == "dev_local":
            sc_txt = (
                f"⚙ <b>Lokaler Entwickler-Build aktiv</b> (v{rt['version'] or '?'}) · "
                f"ONNX: {onnx_badge} · "
                f"Funktionen: {', '.join(rt['capabilities']) or '–'}<br>"
                f"<code>{rt['sidecar_path']}</code>"
            )
        elif src == "custom":
            sc_txt = f"✓ <b>Benutzerdefinierter Pfad</b> · ONNX: {onnx_badge} · <code>{rt['sidecar_path']}</code>"
        else:
            sc_txt = (
                "○ <b>Nicht installiert</b> — T6 nutzt automatisch den eingebauten "
                "Python-Fallback. Für ONNX-Module (T1/T4/T2) wird das Rust-Sidecar benötigt."
            )
        self.lbl_sidecar_status.setText(sc_txt)

        has_dev = st.find_dev_sidecar() is not None
        self.btn_sidecar_dev.setVisible(has_dev)
        self.btn_sidecar_dev.setEnabled(has_dev and is_admin)
        self.btn_sidecar_zip.setEnabled(is_admin)
        self.btn_sidecar_remove.setEnabled(src == "installed" and is_admin)

        dl_busy = self._download_worker is not None and self._download_worker.isRunning()
        caps = set(rt["capabilities"])
        for item in TEXT_CORE_CATALOG:
            w = self._module_widgets.get(item.id)
            if not w:
                continue
            installed = st.is_model_installed(item.id)
            cap_ready = (not item.capability) or (item.capability in caps)
            if item.kind == "builtin":
                w["badge"].setText("⚡ Eingebaut (sofort bereit)")
                w["meta"].setText("Kein Download nötig.")
            else:
                if installed:
                    actual_size = format_bytes_human(st.get_model_size_bytes(item.id))
                    w["badge"].setText(f"✓ Geladen ({actual_size})")
                else:
                    w["badge"].setText("○ Nicht geladen")

                if cap_ready and rt["onnx"]:
                    w["meta"].setText(
                        "✓ Analyse-Engine bereit." if installed else "Bereit zum Laden & sofort nutzbar."
                    )
                else:
                    w["meta"].setText(
                        "Benötigt ONNX-Sidecar v0.4+ (oben über „Lokalen Build übernehmen“ oder Import)."
                    )
                if w["btn_dl"] is not None:
                    w["btn_dl"].setEnabled((not dl_busy) and is_admin)
                    w["btn_dl"].setText("↻ Neu laden" if installed else "⬇ Laden")
                if w["btn_rm"] is not None:
                    w["btn_rm"].setEnabled(installed and (not dl_busy) and is_admin)

        self._update_module_controls()

    def _open_data_dir(self) -> None:
        self.service.storage.ensure_dirs()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.service.storage.base_dir)))

    def _clear_cache(self) -> None:
        freed = self.service.storage.clear_cache()
        self.lbl_dl_status.setText(f"Cache geleert ({format_bytes_human(freed)} freigegeben).")
        self.refresh_storage_ui()

    def _install_dev_sidecar(self) -> None:
        dev_bin = self.service.storage.find_dev_sidecar()
        if dev_bin is None:
            return
        self.service.sidecar.stop()
        try:
            self.service.storage.install_sidecar_from_file(dev_bin)
            self.lbl_dl_status.setText("Lokaler Rust-Sidecar-Build wurde nach bin/ übernommen.")
        except Exception as exc:
            QMessageBox.warning(self, "Sidecar übernehmen", str(exc))
        self.refresh_storage_ui()

    def _import_sidecar_zip(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Sidecar-ZIP oder text-core-sidecar.exe auswählen",
            str(self.service.storage.base_dir),
            "Sidecar-Archiv (*.zip);;Programmdatei (*.exe);;Alle Dateien (*.*)",
        )
        if not path:
            return
        src = Path(path)
        self.service.sidecar.stop()
        try:
            if src.suffix.lower() == ".zip":
                self.service.storage.install_sidecar_from_zip(src)
            else:
                self.service.storage.install_sidecar_from_file(src)
            self.lbl_dl_status.setText("Sidecar erfolgreich installiert.")
        except Exception as exc:
            QMessageBox.warning(self, "Sidecar-Import fehlgeschlagen", str(exc))
        self.refresh_storage_ui()

    def _remove_sidecar(self) -> None:
        ans = QMessageBox.question(
            self,
            "Sidecar entfernen",
            "Soll das installierte Rust-Sidecar (bin/) wirklich entfernt werden?\n"
            "Bereits geladene Modelle bleiben erhalten.",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.service.sidecar.stop()
        try:
            freed = self.service.storage.remove_sidecar()
            self.lbl_dl_status.setText(
                f"Sidecar entfernt ({format_bytes_human(freed)} freigegeben)."
            )
        except Exception as exc:
            QMessageBox.warning(self, "Entfernen fehlgeschlagen", str(exc))
        self.refresh_storage_ui()

    def _download_model(self, item_id: str) -> None:
        item = CATALOG_BY_ID.get(item_id)
        if item is None:
            return
        if self._download_worker is not None and self._download_worker.isRunning():
            return

        worker = TextCoreDownloadWorker(self.service.storage, item, parent=self)
        self._download_worker = worker
        worker.progress.connect(self._on_dl_progress)
        worker.finished_ok.connect(self._on_dl_finished)
        worker.failed.connect(self._on_dl_failed)

        self.bar_download.setValue(0)
        self.bar_download.setVisible(True)
        self.btn_cancel_dl.setVisible(True)
        self.lbl_dl_status.setText(f"Starte Download für {item.code} ({item.size_hint}) …")
        self.refresh_storage_ui()
        worker.start()

    def _cancel_download(self) -> None:
        if self._download_worker is not None and self._download_worker.isRunning():
            self._download_worker.cancel()
            self.lbl_dl_status.setText("Breche Download ab und räume temporäre Dateien auf …")

    def _on_dl_progress(self, pct: int, msg: str) -> None:
        self.bar_download.setValue(pct)
        self.lbl_dl_status.setText(msg)

    def _on_dl_finished(self, item_id: str) -> None:
        self.bar_download.setVisible(False)
        self.btn_cancel_dl.setVisible(False)
        self._download_worker = None
        item = CATALOG_BY_ID.get(item_id)
        label = item.title if item else item_id
        self.lbl_dl_status.setText(f"✓ „{label}“ erfolgreich geladen.")
        self.refresh_storage_ui()

    def _on_dl_failed(self, _item_id: str, err_msg: str) -> None:
        self.bar_download.setVisible(False)
        self.btn_cancel_dl.setVisible(False)
        self._download_worker = None
        self.lbl_dl_status.setText(f"⚠ {err_msg}")
        self.refresh_storage_ui()

    def _remove_model(self, item_id: str) -> None:
        item = CATALOG_BY_ID.get(item_id)
        if item is None:
            return
        ans = QMessageBox.question(
            self,
            "Modell entfernen",
            f"Soll das Modell „{item.title}“ vollständig von der Festplatte entfernt werden?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.service.sidecar.unload_models()
        try:
            freed = self.service.storage.remove_model(item_id)
            self.lbl_dl_status.setText(
                f"Modell „{item.code}“ entfernt ({format_bytes_human(freed)} freigegeben)."
            )
        except Exception as exc:
            QMessageBox.warning(self, "Entfernen fehlgeschlagen", str(exc))
        self.refresh_storage_ui()

    def closeEvent(self, event) -> None:
        self._cancel_download()
        self.ctx.clear_highlights()
        super().closeEvent(event)


# -----------------------------------------------------------------------------
# 9. Plugin-Registrierung (Plugin-API v2.1)
# -----------------------------------------------------------------------------


def register(ctx) -> None:
    cfg: dict[str, Any] = dict(_DEFAULT_CONFIG)
    saved = ctx.load_config() or {}
    if isinstance(saved, dict):
        cfg.update(saved)

    storage = TextCoreStorage(
        ctx.data_dir,
        custom_sidecar_path=str(cfg.get("custom_sidecar_path", "")),
    )
    sidecar = TextCoreSidecarClient(storage)
    service = TextCoreService(storage, sidecar)
    ctx.register_service("text_core", service)

    state: dict[str, Any] = {"dlg": None}

    def open_dialog(tab_index: int = 0, module_id: str | None = None) -> None:
        dlg = state["dlg"]
        if dlg is None:
            dlg = TextCoreDialog(ctx, service, cfg)
            state["dlg"] = dlg
        if module_id:
            idx = dlg.cmb_module.findData(module_id)
            if idx >= 0:
                dlg._loading = True
                dlg.cmb_module.setCurrentIndex(idx)
                dlg._loading = False
                cfg["active_module"] = module_id
        dlg.tabs.setCurrentIndex(tab_index)
        dlg.refresh_storage_ui()
        if tab_index == 0 and service.is_available(dlg._active_module_id()):
            dlg.run_active_scan()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def on_context_menu(menu, editor) -> None:
        sel = editor.textCursor().selectedText().replace("\u2029", "\n").strip()
        if len(sel) < 12 or len(_RE_WORD.findall(sel)) < 2 or "{lang=" in sel:
            return
        cls = service.classify_snippet(sel)
        default_lang = str(cfg.get("default_lang", "de")).lower()
        lang = str(cls.get("lang", "")).lower()
        if not lang or lang == default_lang or float(cls.get("confidence", 0.0)) < 0.42:
            return

        def _wrap_selection() -> None:
            cur = editor.textCursor()
            if not cur.hasSelection():
                return
            raw_sel = cur.selectedText().replace("\u2029", "\n")
            cur.beginEditBlock()
            cur.insertText(f"[{raw_sel}]{{lang={lang}}}")
            cur.endEditBlock()
            ctx.show_status(f"Markierung mit {{lang={lang}}} ausgezeichnet (Strg+Z macht rückgängig).")

        menu.addSeparator()
        act = menu.addAction(f"🌐 Auswahl als […]" + "{lang=" + lang + "} klammern (text_core)")
        act.triggered.connect(_wrap_selection)

    def on_doc_opened(_doc) -> None:
        ctx.clear_highlights()
        dlg = state["dlg"]
        if dlg is not None:
            dlg._ignored.clear()
            if dlg.isVisible() and dlg.tabs.currentIndex() == 0:
                dlg.run_active_scan()

    def on_unload() -> None:
        ctx.clear_highlights()
        dlg = state["dlg"]
        if dlg is not None:
            dlg.close()
            state["dlg"] = None
        service.shutdown()

    ctx.add_command(
        title="Text-Analyse-Paket (text_core / Buch-Turbo)…",
        callback=lambda: open_dialog(0),
        shortcut="Ctrl+Alt+A",
        keywords="text_core buch turbo lektorat sprache lang zitat komma das dass onnx sidecar modelle",
    )
    ctx.add_command(
        title="text_core: Stummer Komma-Lektor (T1)…",
        callback=lambda: open_dialog(0, "t1_punct"),
        keywords="text_core komma zeichensetzung lektorat t1 onnx",
    )
    ctx.add_command(
        title="text_core: Verwechslungs-Radar (T4 · das/dass, seid/seit)…",
        callback=lambda: open_dialog(0, "t4_confusables"),
        keywords="text_core verwechslung das dass seid seit wieder wider kontext t4",
    )
    ctx.add_command(
        title="text_core: Begriffs-, Orts- & Namen-Radar (T2 · GLiNER)…",
        callback=lambda: open_dialog(0, "t2_ner"),
        keywords="text_core ner gliner person ort lexikon woerterbuch begriffe t2",
    )
    ctx.add_command(
        title="text_core: Zeit- & Epochen-Finder (T3 · Zeitschiene)…",
        callback=lambda: open_dialog(0, "t3_time"),
        keywords="text_core zeit epoche datum jahrhundert zeitschiene t3",
    )
    ctx.add_command(
        title="text_core: ProjektGedächtnis & Doppelungs-Radar (T5)…",
        callback=lambda: open_dialog(1),
        keywords="text_core projektgedaechtnis notiz echo bibtex doppelung duplikat t5",
    )
    ctx.add_command(
        title="text_core: Einrichtung & Modell-Manager…",
        callback=lambda: open_dialog(2),
        keywords="text_core modelle download sidecar speicher einrichtung",
    )
    ctx.add_panel_button(
        "notes",
        "Text-Analyse (text_core)…",
        lambda: open_dialog(0),
        tooltip="Fremdsprachen (T6), Komma (T1), Verwechslungen (T4), NER (T2), Zeit-Finder (T3), ProjektGedächtnis (T5) & Modell-Manager (Strg+Alt+A)",
    )
    ctx.add_context_menu_hook(on_context_menu)
    ctx.on("on_document_opened", on_doc_opened)
    ctx.on_unload(on_unload)
