"""
Offline-Diktat & Audio-Transkription (`plugins/diktat_transkription.py`, Spec 020 / Issue #6).

Vollständig eigenständiges Plugin (Kategorie "Audio & Sprache") auf Basis von:
- `whisper.cpp` (`whisper-cli.exe`, MIT-Lizenz) + kuratierte MIT-Whisper-Modelle (GGML),
- optionalem `ffmpeg`-Sidecar (Formatkonvertierung, schneller Sprachfilter & `silencedetect`-Chunking)
  mit eingebautem `wave`-Fallback für `16 kHz Mono 16-bit PCM WAV`,
- optionalem Mikrofon-Rekorder via `PySide6.QtMultimedia` (direkt als `16 kHz Mono PCM WAV`,
  inkl. Live-Pegel, Sprachaktivierung mit Vor-/Nachlauf-Ringpuffer, Pause & optionalem Auto-Stopp).

Importiert null externe ML-Pakete und schreibt Binaries/Modelle strikt in `ctx.data_dir`
(Verfassung Artikel 1, 2, 3, 4, 5, 6 & 8).
"""

from __future__ import annotations

import array
import collections
import hashlib
import hmac
import html as html_lib
import http.client
import io
import json
import math
import os
import queue
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QIODevice, QObject, QPoint, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

    _HAS_MULTIMEDIA = True
except ImportError:
    QAudioFormat = None  # type: ignore[assignment]
    QAudioSource = None  # type: ignore[assignment]
    QMediaDevices = None  # type: ignore[assignment]
    _HAS_MULTIMEDIA = False

try:
    import audio_core as _audio_core
except ImportError:
    _audio_core = None

PLUGIN_META = {
    "name": "Offline-Diktat & Transkription (whisper.cpp)",
    "version": "1.2",
    "category": "Audio & Sprache",
    "description": (
        "100 % lokale Audio-Transkription & echtes Live-Diktat über whisper.cpp (MIT) — "
        "mit optionalem Rust-Audiokern (audio_core), warmem whisper-server, "
        "barrierearmem großem Untertitel-Overlay, 1-Klick-Modell-Downloader, "
        "pausenbasiertem Stückeln, Sprachfilter, Lexikon-Eigennamen-Hilfe und Djot-Unklar-Markern."
    ),
}

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_USER_AGENT = "SchreibmaschinePY/5.5 (+https://github.com/nonoma66-byte/Schreibmaschine)"
_DOWNLOAD_CHUNK_BYTES = 256 * 1024  # 256 KB Streaming-Puffer (niemals GB in den RAM laden!)
_AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma", ".mp4", ".mkv", ".webm")
# Patentfreie Formate, die `audio_core` (symphonia ohne AAC/isomp4) direkt im RAM dekodiert:
_AUDIO_CORE_EXTS = (".wav", ".mp3", ".ogg", ".flac")


def has_audio_core_speech() -> bool:
    """Prüft, ob das optionale Rust-Modul `audio_core` mit Feature `speech` geladen ist."""
    if _audio_core is None:
        return False
    try:
        caps = _audio_core.capabilities()
        return "speech" in caps
    except Exception:
        return False


def _whisper_subprocess_env() -> dict[str, str]:
    """Verhindert Thread-Überbuchung (z. B. OpenBLAS-Threads gegen whisper -t)."""
    env = os.environ.copy()
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("OMP_NUM_THREADS", "1")
    return env


def default_whisper_threads() -> int:
    """Begrenzt automatische Threads auf physische Kerne (vermeidet Hyperthreading-Bremsen)."""
    return max(2, min(8, (os.cpu_count() or 4) // 2))

# -----------------------------------------------------------------------------
# 1. Kuratierter MIT-Katalog (Engine & Modelle) und Optionen
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class WhisperDownloadItem:
    id: str
    title: str
    filename: str
    size_hint: str
    license_hint: str
    description: str
    default_url: str
    kind: str  # "engine_zip" | "model_bin"
    recommended: bool = False


WHISPER_ENGINE_VARIANTS: tuple[tuple[str, str, str], ...] = (
    (
        "CPU Standard (alle Windows-64-Bit-PCs)",
        "cpu",
        "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip",
    ),
    (
        "CPU OpenBLAS (schnellere CPU-Matrix-Berechnung)",
        "openblas",
        "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-blas-bin-x64.zip",
    ),
    (
        "NVIDIA CUDA 11.8 (auch ältere GeForce GTX 900/1000)",
        "cuda118",
        "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-win-cuda-11.8.0-x64.zip",
    ),
    (
        "NVIDIA CUDA 12.4 (neuere RTX / GTX 1600+)",
        "cuda124",
        "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-win-cuda-12.4.0-x64.zip",
    ),
)

GPU_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Auto (GPU wenn vorhanden)", "auto"),
    ("Nur CPU (-ng)", "cpu"),
)

_GPU_ERROR_MARKERS: tuple[str, ...] = (
    "vulkan",
    "vk::",
    "cuda",
    "cublas",
    "out of memory",
    "failed to allocate",
    "ggml_backend_vk",
    "ggml_backend_cuda",
    "no vulkan device",
    "device lost",
)


def has_system_vulkan() -> bool:
    """Prüft unter Windows, ob eine System-Vulkan-Laufzeit (`vulkan-1.dll`) vorhanden ist."""
    if os.name == "nt":
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        return (windir / "System32" / "vulkan-1.dll").is_file()
    return shutil.which("vulkaninfo") is not None


def detect_whisper_backend(cli_path: Path | None) -> tuple[str, str]:
    """Erkennt das installierte whisper.cpp-Backend anhand der DLLs neben `whisper-cli.exe`.

    Liefert `(key, display_label)`, z. B. `("vulkan", "Vulkan GPU")`, `("cuda", "CUDA GPU")`,
    `("openblas", "OpenBLAS CPU")` oder `("cpu", "CPU")`.
    """
    if cli_path is None:
        return ("none", "fehlt")
    bdir = Path(cli_path).parent
    if not bdir.is_dir():
        return ("cpu", "CPU")
    try:
        names = {p.name.lower() for p in bdir.iterdir() if p.is_file()}
    except OSError:
        return ("cpu", "CPU")

    if any("vulkan" in n and n.endswith(".dll") for n in names):
        return ("vulkan", "Vulkan GPU")
    if any(("cuda" in n or n.startswith("cublas")) and n.endswith(".dll") for n in names):
        return ("cuda", "CUDA GPU")
    if any("openblas" in n and n.endswith(".dll") for n in names):
        return ("openblas", "OpenBLAS CPU")
    return ("cpu", "CPU")


def _looks_like_gpu_error(err_text: str) -> bool:
    low = (err_text or "").lower()
    return any(tok in low for tok in _GPU_ERROR_MARKERS)


def detect_system_gpus() -> list[tuple[str, int]]:
    """Liest installierte Grafikkarten als `(name, vram_mb)` blitzschnell aus (Windows-Registry, < 2 ms)."""
    gpus: list[tuple[str, int]] = []
    if os.name != "nt":
        return gpus
    try:
        import winreg

        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            for i in range(16):
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as k:
                        desc, _ = winreg.QueryValueEx(k, "DriverDesc")
                        desc_s = str(desc or "").strip()
                        if not desc_s:
                            continue
                        vram_bytes = 0
                        for valname in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                raw, _ = winreg.QueryValueEx(k, valname)
                                if isinstance(raw, int):
                                    vram_bytes = raw
                                elif isinstance(raw, bytes) and len(raw) >= 4:
                                    vram_bytes = int.from_bytes(raw[:4], "little")
                                if vram_bytes > 0:
                                    break
                            except OSError:
                                pass
                        gpus.append((desc_s, int(round(vram_bytes / (1024 * 1024)))))
                except OSError:
                    pass
    except Exception:
        pass
    return gpus


def _classify_nvidia_gpu(gpus: list[tuple[str, int]]) -> tuple[str, int, str]:
    """Liefert `(gpu_name, vram_mb, tier)` für die stärkste erkannte NVIDIA-GPU.

    `tier`: `"none"` | `"modern"` (RTX / GTX 16xx / >= 4 GB) | `"legacy"` (GTX 700/800/900/1000 / < 4 GB).
    """
    nv = [(n, mb) for n, mb in gpus if "nvidia" in n.lower()]
    if not nv:
        return ("", 0, "none")
    name, vram_mb = max(nv, key=lambda x: x[1])
    low = name.lower()
    if any(tok in low for tok in ("rtx", "gtx 16", "tesla", "quadro rtx", "l4", "a10", "a40", "a100", "h100")):
        return (name, vram_mb, "modern")
    if re.search(r"gtx\s*(?:7|8|9|10)\d\d", low) or re.search(r"\bgt\s*\d", low) or re.search(r"\bmx\d", low):
        return (name, vram_mb, "legacy")
    return (name, vram_mb, "modern" if vram_mb >= 4096 else "legacy")


def recommend_whisper_variant(gpus: list[tuple[str, int]]) -> tuple[str, str]:
    """Empfiehlt anhand der erkannten Grafik-Hardware eine passende `whisper.cpp`-Variante.

    Liefert `(variant_key, hinweistext)`.
    """
    nv_name, nv_mb, tier = _classify_nvidia_gpu(gpus)
    if tier == "modern":
        vram_txt = f" ({nv_mb / 1024:.1f} GB VRAM)" if nv_mb >= 1024 else ""
        return (
            "cuda124",
            f"Erkannte GPU: {nv_name}{vram_txt} → Empfohlen: <b>NVIDIA CUDA 12.4</b> (sehr schnell) oder <b>CPU Standard</b> (kleiner Download).",
        )
    if tier == "legacy":
        vram_txt = f" ({nv_mb / 1024:.1f} GB VRAM)" if nv_mb >= 1024 else ""
        return (
            "cuda118",
            f"Erkannte GPU: {nv_name}{vram_txt} → Empfohlen: <b>NVIDIA CUDA 11.8</b> (kompatibel mit älteren GTX-Karten) oder <b>CPU Standard</b> (kompakter Download).",
        )
    if gpus:
        gpu_names = ", ".join(n for n, _mb in gpus[:2])
        return (
            "cpu",
            f"Erkannte Grafik: {gpu_names} (keine NVIDIA-GPU) → Empfohlen: <b>CPU Standard</b> (CUDA läuft nur auf NVIDIA).",
        )
    return ("cpu", "Empfohlen: <b>CPU Standard</b> (läuft zuverlässig auf jedem Windows-64-Bit-PC).")


def check_variant_compatibility(variant_key: str, gpus: list[tuple[str, int]]) -> str:
    """Gibt eine Warnung zurück, falls die gewählte Engine-Variante nicht gut zur erkannten GPU passt."""
    nv_name, nv_mb, tier = _classify_nvidia_gpu(gpus)
    if variant_key in ("cuda118", "cuda124") and tier == "none":
        return (
            "⚠ Keine NVIDIA-Grafikkarte erkannt — CUDA-Varianten funktionieren auf diesem PC nicht "
            "und laden unnötig mehrere hundert MB herunter. Bitte „CPU Standard“ wählen."
        )
    if variant_key == "cuda124" and tier == "legacy":
        return (
            f"⚠ Ältere NVIDIA-GPU erkannt ({nv_name}): CUDA 12.4 unterstützt diese Karte evtl. nicht mehr. "
            "Bitte „NVIDIA CUDA 11.8“ oder „CPU Standard“ wählen."
        )
    if variant_key in ("cuda118", "cuda124") and 0 < nv_mb < 1500:
        return (
            f"⚠ Wenig Grafikspeicher erkannt ({nv_name}, ~{nv_mb} MB VRAM): Große Modelle wechseln ggf. automatisch auf CPU (-ng)."
        )
    return ""


def _dir_size_bytes(path: Path) -> int:
    if not path.is_dir():
        return 0
    total = 0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                try:
                    total += p.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def _format_size_mb_gb(num_bytes: int) -> str:
    mb = num_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.1f} GB"
    return f"{mb:.0f} MB"


def _check_free_disk_space(dest_dir: Path, needed_bytes: int, *, margin_bytes: int = 50 * 1024 * 1024) -> None:
    """Prüft vor Download/Entpacken, ob genügend freier Speicherplatz vorhanden ist."""
    if needed_bytes <= 0:
        return
    check_path = Path(dest_dir)
    while not check_path.exists() and check_path.parent != check_path:
        check_path = check_path.parent
    try:
        free = shutil.disk_usage(check_path).free
    except OSError:
        return
    required = int(needed_bytes) + int(margin_bytes)
    if free < required:
        raise WhisperDownloadError(
            f"Nicht genügend freier Speicherplatz auf {check_path.anchor or check_path}!\n"
            f"Benötigt: ca. {_format_size_mb_gb(required)} · Verfügbar: {_format_size_mb_gb(free)}."
        )


WHISPER_ENGINE_ITEM = WhisperDownloadItem(
    id="whisper_engine_win64",
    title="whisper.cpp Programm (Windows 64-Bit, b5907)",
    filename="whisper-bin-x64.zip",
    size_hint="~12 MB",
    license_hint="MIT (ggml-org/whisper.cpp)",
    description=(
        "Vorkompiliertes whisper-cli.exe & whisper-server.exe inkl. DLLs. "
        "Über die Varianten-Auswahl lassen sich CPU, OpenBLAS oder NVIDIA CUDA wählen; "
        "eigene Vulkan-Builds (mit ggml-vulkan.dll für AMD/Intel/NVIDIA) werden automatisch erkannt."
    ),
    default_url="https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip",
    kind="engine_zip",
    recommended=True,
)

WHISPER_MODEL_ITEMS: tuple[WhisperDownloadItem, ...] = (
    WhisperDownloadItem(
        id="model_large_v3_turbo_q5",
        title="Large-v3-Turbo (q5_0) — Empfohlen für Deutsch",
        filename="ggml-large-v3-turbo-q5_0.bin",
        size_hint="~574 MB",
        license_hint="MIT (OpenAI Whisper / GGML)",
        description="Sehr hohe Genauigkeit auf Deutsch bei kompaktem Speicherbedarf.",
        default_url="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin",
        kind="model_bin",
        recommended=True,
    ),
    WhisperDownloadItem(
        id="model_small",
        title="Small — Kompakt & schnell",
        filename="ggml-small.bin",
        size_hint="~465 MB",
        license_hint="MIT (OpenAI Whisper / GGML)",
        description="Gute Balance aus Tempo und Qualität auch auf älteren CPUs.",
        default_url="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin",
        kind="model_bin",
    ),
    WhisperDownloadItem(
        id="model_medium",
        title="Medium — Sehr genau (lange Aufnahmen)",
        filename="ggml-medium.bin",
        size_hint="~1,5 GB",
        license_hint="MIT (OpenAI Whisper / GGML)",
        description="Hohe Präzision für Vorträge und Fachtexte (benötigt mehr Rechenzeit).",
        default_url="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.bin",
        kind="model_bin",
    ),
    WhisperDownloadItem(
        id="model_base",
        title="Base (q5_1) — Ultrakompakt & schnell für CPU-Live-Diktat",
        filename="ggml-base-q5_1.bin",
        size_hint="~60 MB",
        license_hint="MIT (OpenAI Whisper / GGML)",
        description="Ideal als schnelles Live-Vorschau-Modell auf normalen CPUs (kombiniert mit Quality-Pass).",
        default_url="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q5_1.bin",
        kind="model_bin",
        recommended=True,
    ),
)

LANGUAGE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Deutsch (de)", "de"),
    ("Automatisch erkennen", "auto"),
    ("Englisch (en)", "en"),
    ("Französisch (fr)", "fr"),
)

CHUNK_LENGTH_OPTIONS: tuple[tuple[str, int], ...] = (
    ("Auto (~75 s, Pausen)", 75),
    ("Kurz (~45 s, schnelleres Live-Feedback)", 45),
    ("Lang (~120 s)", 120),
    ("Am Stück (nicht teilen)", 0),
)

AUDIO_FILTER_OPTIONS: tuple[tuple[str, str, str], ...] = (
    ("Aus (Roh-Audio — empfohlen)", "off", ""),
    ("Sanft (nur Hoch-/Tiefpass gegen Brummen)", "soft", "highpass=f=85,lowpass=f=7600"),
    ("Stark (verrauschte Umgebung)", "strong", "highpass=f=85,lowpass=f=7600,afftdn=nr=12:nf=-25"),
)

UNCLEAR_MODE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Marker {=UNKLAR: …=}", "highlight"),
    ("Notiz {% UNKLAR: … %}", "note"),
    ("Entfernen", "strip"),
)

_DEFAULT_CONFIG: dict[str, Any] = {
    "whisper_cli_path": "",
    "ffmpeg_path": "",
    "model_filename": "ggml-large-v3-turbo-q5_0.bin",
    "language": "de",
    "chunk_seconds": 75,
    "audio_filter": "off",
    "unclear_mode": "highlight",
    "paragraph_per_chunk": True,
    "include_timestamps": False,
    "threads": 0,
    "gpu_mode": "auto",
    "skip_silence": True,
    "auto_stop_seconds": 0,
    "live_show_overlay": True,
    "live_direct_cursor": False,
    "live_quality_pass": True,
    "overlay_font_pt": 28,
    "custom_urls": {},
}


# -----------------------------------------------------------------------------
# 2. Pfadauflösung (ctx.data_dir, whisper-cli, ffmpeg, Modelle)
# -----------------------------------------------------------------------------
def get_bin_dir(data_dir: Path) -> Path:
    p = Path(data_dir) / "bin"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_models_dir(data_dir: Path) -> Path:
    p = Path(data_dir) / "models"
    p.mkdir(parents=True, exist_ok=True)
    return p


def find_whisper_cli(data_dir: Path, configured_path: str = "") -> Path | None:
    cfg = (configured_path or "").strip()
    if cfg:
        cp = Path(cfg)
        if cp.is_file():
            return cp
        found_cfg = shutil.which(cfg)
        if found_cfg:
            return Path(found_cfg)

    bin_dir = Path(data_dir) / "bin"
    for exe_name in ("whisper-cli.exe", "whisper-cli", "main.exe"):
        cand = bin_dir / exe_name
        if cand.is_file():
            return cand

    for exe_name in ("whisper-cli.exe", "whisper-cli"):
        found = shutil.which(exe_name)
        if found:
            return Path(found)
    return None


def find_whisper_server(data_dir: Path, configured_cli_path: str = "") -> Path | None:
    """Sucht `whisper-server.exe` neben `whisper-cli.exe`, in `ctx.data_dir/bin` oder im PATH."""
    cli = find_whisper_cli(data_dir, configured_cli_path)
    if cli is not None:
        for name in ("whisper-server.exe", "whisper-server"):
            cand = cli.parent / name
            if cand.is_file():
                return cand
    bin_dir = Path(data_dir) / "bin"
    for name in ("whisper-server.exe", "whisper-server"):
        cand = bin_dir / name
        if cand.is_file():
            return cand
    for name in ("whisper-server.exe", "whisper-server"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_ffmpeg(configured_path: str = "") -> Path | None:
    cfg = (configured_path or "").strip()
    if cfg:
        cp = Path(cfg)
        if cp.is_file():
            return cp
        found_cfg = shutil.which(cfg)
        if found_cfg:
            return Path(found_cfg)

    found = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
    if found:
        return Path(found)

    # Typische WinGet-Benutzerpfade unter Windows
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        pkg_root = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if pkg_root.is_dir():
            for cand in pkg_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"):
                if cand.is_file():
                    return cand
            for cand in pkg_root.glob("*FFmpeg*/**/ffmpeg.exe"):
                if cand.is_file():
                    return cand
    return None


def list_installed_models(data_dir: Path) -> list[Path]:
    mdir = Path(data_dir) / "models"
    if not mdir.is_dir():
        return []
    return sorted(
        (p for p in mdir.glob("*.bin") if p.is_file() and p.stat().st_size > 1024),
        key=lambda p: p.name.lower(),
    )


def pick_fast_live_model(
    data_dir: Path,
    quality_model: Path,
    *,
    use_gpu: bool = False,
) -> tuple[Path, bool, str]:
    """Wählt fürs Live-Diktat das beste schnelle Modell — abhängig von GPU vs. CPU.

    - Mit aktiver GPU (CUDA/Vulkan): bevorzugt `small-q5` → `small` (deutlich saubereres Deutsch)
      vor `base-q5` → `base` → `tiny`.
    - Auf CPU: bevorzugt `base-q5` → `base` → `tiny` → `small` für minimale Latenz.

    Liefert `(live_model_path, is_fast_enough, optional_hint)`.
    """
    installed = list_installed_models(data_dir)
    by_low = [(p.name.lower(), p) for p in installed]

    if use_gpu:
        for needle in ("small-q5", "small", "base-q5", "base", "tiny"):
            for low, path in by_low:
                if needle in low:
                    is_small = needle in ("small-q5", "small")
                    hint = (
                        ""
                        if is_small
                        else "Tipp: Mit GPU liefert „Small“ (~465 MB, ⚙ Einrichten) spürbar saubereres Deutsch im Live-Diktat."
                    )
                    return path, True, hint
        return (
            quality_model,
            True,
            "Tipp: Auf GPU läuft „Small“ (~465 MB, ⚙ Einrichten) als Live-Modell besonders flüssig & genau.",
        )

    for needle in ("base-q5", "base", "tiny", "small"):
        for low, path in by_low:
            if needle in low:
                is_fast = needle in ("base-q5", "base", "tiny")
                hint = (
                    ""
                    if is_fast
                    else "Tipp: Mit „Base (q5_1)“ (~60 MB, ⚙ Einrichten) reagiert das Live-Diktat auf CPU noch ~3× flotter."
                )
                return path, is_fast, hint

    return (
        quality_model,
        False,
        "Tipp: Aktuell ist nur ein großes Modell installiert. Lade „Base (q5_1)“ (~60 MB) unter ⚙ Einrichten für schnelles CPU-Live-Diktat!",
    )


def get_audio_filter_chain(filter_key: str) -> str:
    for _lbl, key, chain in AUDIO_FILTER_OPTIONS:
        if key == (filter_key or "").strip().lower():
            return chain
    return AUDIO_FILTER_OPTIONS[0][2]


# -----------------------------------------------------------------------------
# 3. Streaming-Downloader & Zip-Slip-sicheres Entpacken (reine Standardbibliothek)
# -----------------------------------------------------------------------------
class WhisperDownloadError(RuntimeError):
    """Benutzerverständlicher Fehler beim Herunterladen oder Entpacken."""


class WhisperDownloadCancelled(WhisperDownloadError):
    """Wird geworfen, wenn der Nutzer einen laufenden Download abbricht."""


def _validate_http_url(url: str) -> str:
    clean = (url or "").strip()
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise WhisperDownloadError("Ungültige Download-URL (nur http:// oder https:// erlaubt).")
    return clean


def _looks_like_html_head(head: bytes) -> bool:
    low = head[:512].lstrip().lower()
    return low.startswith((b"<!doctype html", b"<html", b"<head", b"<body"))


def _stream_download_file(
    url: str,
    target_path: Path,
    *,
    expected_sha256: str = "",
    min_bytes: int = 1024,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    timeout: int = 30,
    required_multiplier: float = 1.0,
) -> str:
    """Lädt eine beliebig große Datei blockweise (256 KB) in `*.part` und verschiebt sie atomar."""
    safe_url = _validate_http_url(url)
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = target_path.with_name(f"{target_path.name}.part")

    req = urllib.request.Request(safe_url, headers={"User-Agent": _USER_AGENT})
    hasher = hashlib.sha256()
    downloaded = 0
    total = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            cl_hdr = resp.headers.get("Content-Length")
            if cl_hdr and cl_hdr.strip().isdigit():
                total = int(cl_hdr.strip())
                # Vor dem ersten Byte prüfen, ob genügend Speicherplatz frei ist
                _check_free_disk_space(
                    target_path.parent,
                    int(total * max(1.0, float(required_multiplier))),
                )

            first_chunk = True
            with open(part_path, "wb") as out_f:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise WhisperDownloadCancelled("Download wurde abgebrochen.")
                    buf = resp.read(_DOWNLOAD_CHUNK_BYTES)
                    if not buf:
                        break
                    if first_chunk:
                        first_chunk = False
                        if _looks_like_html_head(buf):
                            raise WhisperDownloadError(
                                "Die Gegenstelle hat eine HTML-Seite statt der erwarteten Datei geliefert. "
                                "Bitte prüfe die Download-URL."
                            )
                    out_f.write(buf)
                    hasher.update(buf)
                    downloaded += len(buf)
                    if on_progress is not None:
                        on_progress(downloaded, total)

        if downloaded < min_bytes:
            raise WhisperDownloadError(
                f"Heruntergeladene Datei ist unerwartet klein ({downloaded} Bytes) und wirkt unvollständig."
            )

        actual_sha = hasher.hexdigest().lower()
        exp = re.sub(r"\s+", "", expected_sha256 or "").lower()
        if exp and not hmac.compare_digest(actual_sha, exp):
            raise WhisperDownloadError(
                f"SHA-256-Prüfsumme stimmt nicht überein!\nErwartet: {exp}\nErhalten: {actual_sha}"
            )

        os.replace(part_path, target_path)
        return actual_sha
    except WhisperDownloadCancelled:
        if part_path.exists():
            try:
                part_path.unlink()
            except OSError:
                pass
        raise
    except urllib.error.URLError as exc:
        if part_path.exists():
            try:
                part_path.unlink()
            except OSError:
                pass
        raise WhisperDownloadError(f"Netzwerkfehler beim Download: {exc.reason or exc}") from exc
    except Exception:
        if part_path.exists():
            try:
                part_path.unlink()
            except OSError:
                pass
        raise


def _extract_whisper_zip(zip_path: Path, bin_dir: Path) -> Path:
    """Entpackt `.exe`- und `.dll`-Dateien aus einem whisper.cpp-ZIP flach und Zip-Slip-sicher."""
    bin_dir = Path(bin_dir).resolve()
    bin_dir.mkdir(parents=True, exist_ok=True)

    extracted: list[Path] = []
    extracted_lower: set[str] = set()
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # 1. Sicherheits- & Speicherplatz-Vorabcheck über das gesamte ZIP vor dem Schreiben
            entries: list[tuple[zipfile.ZipInfo, str]] = []
            total_unpacked = 0
            for info in zf.infolist():
                if info.is_dir():
                    continue
                norm = info.filename.replace("\\", "/")
                if norm.startswith("/") or ".." in norm.split("/"):
                    raise WhisperDownloadError(f"Unsicherer Archivpfad im ZIP erkannt (Zip-Slip): {info.filename}")
                base_name = Path(norm).name
                if not base_name:
                    continue
                ext = Path(base_name).suffix.lower()
                if ext not in (".exe", ".dll"):
                    continue
                entries.append((info, base_name))
                total_unpacked += max(0, int(info.file_size))

            _check_free_disk_space(bin_dir, total_unpacked)

            # 2. Dateien sicher entpacken
            for info, base_name in entries:
                dest = (bin_dir / base_name).resolve()
                if not dest.is_relative_to(bin_dir):
                    raise WhisperDownloadError(f"Zielpfad außerhalb des Zielordners: {base_name}")
                tmp_dest = dest.with_name(f"{dest.name}.part")
                with zf.open(info, "r") as src, open(tmp_dest, "wb") as dst:
                    shutil.copyfileobj(src, dst, length=_DOWNLOAD_CHUNK_BYTES)
                os.replace(tmp_dest, dest)
                extracted.append(dest)
                extracted_lower.add(base_name.lower())
    except zipfile.BadZipFile as exc:
        raise WhisperDownloadError(f"Heruntergeladene Datei ist kein gültiges ZIP-Archiv: {exc}") from exc

    # 3. Fragmentfrei aufräumen: alle alten .exe/.dll-Dateien aus früheren Varianten (z. B. CUDA -> CPU) entfernen
    for old in list(bin_dir.iterdir()):
        if not old.is_file():
            continue
        low = old.name.lower()
        if old.suffix.lower() in (".exe", ".dll") and low not in extracted_lower:
            try:
                old.unlink()
            except OSError:
                pass

    for preferred in ("whisper-cli.exe", "main.exe"):
        cand = bin_dir / preferred
        if cand.is_file():
            return cand
    if extracted:
        for f in extracted:
            if f.suffix.lower() == ".exe":
                return f
    raise WhisperDownloadError(
        "Im heruntergeladenen ZIP-Archiv wurde keine `whisper-cli.exe` gefunden."
    )


# -----------------------------------------------------------------------------
# 4. Audio-Vorbereitung, Pausenerkennung (`silencedetect`) & Python-`wave`-Chunking
# -----------------------------------------------------------------------------
_RE_SILENCE_START = re.compile(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)")
_RE_SILENCE_END = re.compile(r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)")


def parse_silencedetect_stderr(stderr_text: str) -> list[float]:
    """Extrahiert die Mittelpunkte erkannter Sprechpausen (in Sekunden) aus ffmpeg-`silencedetect`."""
    midpoints: list[float] = []
    cur_start: float | None = None
    for line in (stderr_text or "").splitlines():
        ms = _RE_SILENCE_START.search(line)
        if ms:
            try:
                cur_start = float(ms.group(1))
            except ValueError:
                cur_start = None
            continue
        me = _RE_SILENCE_END.search(line)
        if me:
            try:
                end_v = float(me.group(1))
            except ValueError:
                continue
            if cur_start is not None and end_v >= cur_start:
                midpoints.append((cur_start + end_v) / 2.0)
            else:
                midpoints.append(end_v)
            cur_start = None
    return sorted(midpoints)


def compute_chunk_ranges(
    total_sec: float,
    target_sec: float,
    silence_points: list[float] | None = None,
    *,
    overlap_sec: float = 2.0,
) -> list[tuple[float, float]]:
    """Berechnet `(start_sec, end_sec)`-Intervalle — bevorzugt an Sprechpausen, sonst mit Überlappung."""
    if total_sec <= 0.0:
        return []
    if target_sec <= 0 or total_sec <= target_sec * 1.25:
        return [(0.0, total_sec)]

    silences = sorted(p for p in (silence_points or []) if 0.0 < p < total_sec)
    ranges: list[tuple[float, float]] = []
    pos = 0.0
    min_step = max(10.0, target_sec * 0.55)

    while pos < total_sec - 0.25:
        remaining = total_sec - pos
        if remaining <= target_sec * 1.25:
            ranges.append((pos, total_sec))
            break

        ideal = pos + target_sec
        win_lo = max(pos + min_step, ideal - 15.0)
        win_hi = min(total_sec - 5.0, ideal + 20.0)
        candidates = [p for p in silences if win_lo <= p <= win_hi]

        if candidates:
            # Nächstgelegene echte Sprechpause -> sauberer Schnitt ohne Überlappung
            cut = min(candidates, key=lambda p: abs(p - ideal))
            ranges.append((pos, cut))
            pos = cut
        else:
            # Keine Pause gefunden -> Schnitt bei `ideal` mit kleiner Überlappung gegen Wortbruch
            end = min(total_sec, ideal)
            ranges.append((pos, end))
            next_pos = end - max(0.0, min(overlap_sec, target_sec * 0.15))
            pos = next_pos if next_pos > pos + 1.0 else end

    return ranges


def slice_wav_chunks(
    wav_path: Path,
    ranges: list[tuple[float, float]],
    out_dir: Path,
) -> list[tuple[int, float, float, Path]]:
    """Schneidet eine PCM-WAV-Datei extrem schnell per Standardbibliothek `wave` in Stücke."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[tuple[int, float, float, Path]] = []

    with wave.open(str(wav_path), "rb") as wf:
        params = wf.getparams()
        fr = params.framerate
        total_frames = params.nframes

        for idx, (st_sec, en_sec) in enumerate(ranges):
            s_frame = max(0, min(total_frames, int(st_sec * fr)))
            e_frame = max(s_frame, min(total_frames, int(en_sec * fr)))
            if e_frame <= s_frame:
                continue
            wf.setpos(s_frame)
            raw = wf.readframes(e_frame - s_frame)
            out_wav = out_dir / f"chunk_{idx:03d}.wav"
            with wave.open(str(out_wav), "wb") as out_wf:
                out_wf.setparams(params)
                out_wf.writeframes(raw)
            chunks.append((idx, st_sec, en_sec, out_wav))

    return chunks


def get_wav_info(wav_path: Path) -> tuple[int, int, int, float]:
    """Liefert `(channels, sampwidth, framerate, duration_sec)` einer WAV-Datei."""
    with wave.open(str(wav_path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        fr = wf.getframerate()
        nf = wf.getnframes()
        dur = (nf / float(fr)) if fr > 0 else 0.0
        return ch, sw, fr, dur


def compute_wav_waveform(wav_path: Path, *, bars: int = 120) -> list[float]:
    """Berechnet normierte Amplituden-Balken (`0.06 .. 1.0`) einer PCM-WAV für die Waveform-Anzeige.

    Arbeitet mit begrenzten Stichproben pro Balken, sodass auch stundenlange Aufnahmen in < 10 ms
    und ohne nennenswerten RAM-Bedarf ausgewertet werden.
    """
    bars = max(8, min(400, int(bars)))
    try:
        with wave.open(str(wav_path), "rb") as wf:
            nframes = wf.getnframes()
            sw = wf.getsampwidth()
            ch = max(1, wf.getnchannels())
            if nframes <= 0 or sw != 2:
                return [0.15] * bars

            frames_per_bar = max(1, nframes // bars)
            sample_frames = min(frames_per_bar, 400)
            raw_peaks: list[float] = []

            for i in range(bars):
                pos = min(nframes - 1, int(i * nframes / bars))
                wf.setpos(pos)
                data = wf.readframes(sample_frames)
                if not data:
                    raw_peaks.append(0.0)
                    continue
                n_s = len(data) // 2
                if n_s <= 0:
                    raw_peaks.append(0.0)
                    continue
                samples = array.array("h")
                samples.frombytes(data[: n_s * 2])
                peak = max(abs(s) for s in samples[::ch]) / 32768.0
                raw_peaks.append(peak)
    except Exception:
        return [0.15] * bars

    if not raw_peaks:
        return [0.15] * bars
    max_p = max(raw_peaks)
    scale = (1.0 / max_p) if max_p > 0.02 else 1.0
    return [max(0.06, min(1.0, (p * scale) ** 0.72)) for p in raw_peaks]


def compute_chunks_waveform(
    chunks: list[tuple[int, float, float, Path]],
    *,
    bars: int = 120,
) -> tuple[list[float], list[float]]:
    """Erstellt eine Gesamt-Waveform samt normierten Abschnittsgrenzen (`0.0 .. 1.0`) aus Chunks."""
    if not chunks:
        return [], []
    total_dur = max(en for _idx, _st, en, _p in chunks)
    if total_dur <= 0.0:
        return [0.15] * bars, []

    if len(chunks) == 1:
        return compute_wav_waveform(chunks[0][3], bars=bars), []

    peaks: list[float] = []
    boundaries: list[float] = []
    for pos, (_idx, st, en, wav_p) in enumerate(chunks):
        seg_dur = max(0.05, en - st)
        seg_bars = max(4, int(round(bars * (seg_dur / total_dur))))
        peaks.extend(compute_wav_waveform(wav_p, bars=seg_bars))
        if pos < len(chunks) - 1:
            boundaries.append(max(0.0, min(1.0, en / total_dur)))

    if len(peaks) > bars:
        step = len(peaks) / float(bars)
        peaks = [peaks[min(len(peaks) - 1, int(i * step))] for i in range(bars)]
    elif len(peaks) < bars and peaks:
        peaks.extend([peaks[-1]] * (bars - len(peaks)))
    return peaks, boundaries


def prepare_audio_chunks(
    audio_path: Path,
    temp_dir: Path,
    *,
    ffmpeg_exe: Path | None,
    chunk_seconds: int = 75,
    audio_filter: str = "soft",
    cancel_event: threading.Event | None = None,
    on_status: Callable[[str], None] | None = None,
    register_proc: Callable[[subprocess.Popen | None], None] | None = None,
    use_audio_core: bool = True,
    trim_long_silence: bool = False,
) -> list[tuple[int, float, float, Path]]:
    """Bereitet eine Audio-/Videodatei für `whisper.cpp` vor und teilt sie temporär in Stücke.

    Priorität:
    1. Optionales Rust-Modul `audio_core` (Feature `speech`) für patentfreie Formate (`.wav`, `.mp3`, `.ogg`/Vorbis, `.flac`).
    2. Externes `ffmpeg` für übrige Formate (`.m4a`, `.aac`, `.opus`, Opus-in-`.ogg`, Video) oder wenn `audio_core` fehlt.
    3. Reiner Python-`wave`-Fallback für unkomprimierte 16-kHz-Mono-16-Bit-WAVs.
    """
    src = Path(audio_path)
    if not src.is_file():
        raise RuntimeError(f"Audiodatei nicht gefunden: {src}")
    temp_dir = Path(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    def _run_cancellable(cmd: list[str], *, capture_stderr: bool = True) -> tuple[int, str]:
        if cancel_event is not None and cancel_event.is_set():
            raise WhisperDownloadCancelled("Vorgang abgebrochen.")
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE if capture_stderr else subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_SUBPROCESS_FLAGS,
        )
        if register_proc is not None:
            register_proc(proc)
        try:
            _out, err = proc.communicate()
            return proc.returncode, (err or "")
        finally:
            if register_proc is not None:
                register_proc(None)

    wav_16k: Path | None = None
    silence_points: list[float] = []
    total_sec: float = 0.0
    audio_core_error: str = ""
    norm_filter = (audio_filter or "off").strip().lower()
    if norm_filter not in ("off", "soft", "strong"):
        norm_filter = "soft"

    # 1. Bevorzugter Pfad: natives Rust-Modul `audio_core` (Single-Pass-Streaming, patentfreie Formate)
    if use_audio_core and has_audio_core_speech() and src.suffix.lower() in _AUDIO_CORE_EXTS:
        if cancel_event is not None and cancel_event.is_set():
            raise WhisperDownloadCancelled("Transkription abgebrochen.")
        try:
            # Schneller Zero-Reencode-Pfad für bestehende 16-kHz-Mono-WAV ohne Filter (z. B. Quality-Pass)
            reuse_direct_wav = False
            if src.suffix.lower() == ".wav" and norm_filter == "off" and not trim_long_silence:
                try:
                    ch, sw, fr, _dur = get_wav_info(src)
                    if ch == 1 and sw == 2 and fr == 16000:
                        reuse_direct_wav = True
                except Exception:
                    reuse_direct_wav = False

            if reuse_direct_wav:
                if on_status:
                    on_status("Analysiere Sprechpausen per Rust (audio_core)…")
                total_sec, silence_points = _audio_core.detect_wav_silences(  # type: ignore[union-attr]
                    str(src), -35.0, 0.45
                )
                wav_16k = src
            else:
                if on_status:
                    on_status("Konvertiere & analysiere Audio im RAM per Rust (audio_core)…")
                out_wav = temp_dir / "source_16k.wav"
                total_sec, silence_points = _audio_core.prepare_wav_and_silences(  # type: ignore[union-attr]
                    str(src),
                    str(out_wav),
                    norm_filter,
                    -35.0,
                    0.45,
                    bool(trim_long_silence),
                )
                wav_16k = out_wav
        except Exception as exc:
            # Z. B. Opus-Stream in einer `.ogg`-Datei -> sauberer Fallback auf FFmpeg!
            audio_core_error = str(exc)
            wav_16k = None
            silence_points = []

    # 2. Fallback: Externes FFmpeg (für .m4a, .aac, .opus, Opus-in-.ogg, Video oder ohne audio_core)
    if wav_16k is None and ffmpeg_exe is not None:
        if on_status:
            on_status("Konvertiere Audio nach 16 kHz Mono WAV (FFmpeg)…")
        wav_16k = temp_dir / "source_16k.wav"
        cmd = [str(ffmpeg_exe), "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000"]
        af = get_audio_filter_chain(norm_filter)
        if af:
            cmd.extend(["-af", af])
        cmd.extend(["-c:a", "pcm_s16le", str(wav_16k)])

        rc, err = _run_cancellable(cmd)
        if cancel_event is not None and cancel_event.is_set():
            raise WhisperDownloadCancelled("Transkription abgebrochen.")
        if rc != 0 or not wav_16k.is_file():
            # Defensiver Fallback ohne Filter (falls eine ältere ffmpeg-Version z. B. afftdn nicht kennt)
            if af:
                cmd_plain = [
                    str(ffmpeg_exe),
                    "-y",
                    "-i",
                    str(src),
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-c:a",
                    "pcm_s16le",
                    str(wav_16k),
                ]
                rc2, err2 = _run_cancellable(cmd_plain)
                if rc2 != 0 or not wav_16k.is_file():
                    tail = (err2 or err).strip().splitlines()[-1:] or ["unbekannter Fehler"]
                    raise RuntimeError(f"FFmpeg-Konvertierung fehlgeschlagen: {tail[0]}")
            else:
                tail = err.strip().splitlines()[-1:] or ["unbekannter Fehler"]
                raise RuntimeError(f"FFmpeg-Konvertierung fehlgeschlagen: {tail[0]}")

        _ch, _sw, _fr, total_sec = get_wav_info(wav_16k)
        if chunk_seconds > 0 and total_sec > chunk_seconds * 1.25:
            if on_status:
                on_status("Suche Sprechpausen zum sauberen Stückeln…")
            if use_audio_core and has_audio_core_speech():
                try:
                    _d, silence_points = _audio_core.detect_wav_silences(  # type: ignore[union-attr]
                        str(wav_16k), -35.0, 0.45
                    )
                except Exception:
                    silence_points = []
            if not silence_points:
                cmd_sil = [
                    str(ffmpeg_exe),
                    "-i",
                    str(wav_16k),
                    "-af",
                    "silencedetect=noise=-35dB:d=0.45",
                    "-f",
                    "null",
                    "-",
                ]
                _rc_s, sil_stderr = _run_cancellable(cmd_sil)
                silence_points = parse_silencedetect_stderr(sil_stderr)
    elif wav_16k is None:
        # 3. Letzter Fallback ohne audio_core & ohne FFmpeg: nur 16-kHz-Mono-16-bit-PCM-WAVs
        if src.suffix.lower() != ".wav":
            extra = f"\n(audio_core-Hinweis: {audio_core_error})" if audio_core_error else ""
            raise RuntimeError(
                f"Für das Format '{src.suffix}' wird FFmpeg benötigt (oder vorab nach WAV/MP3/FLAC konvertieren).{extra}\n"
                "Tipp: Installiere FFmpeg über 'Zusatzprogramme_installieren.cmd'."
            )
        try:
            ch, sw, fr, total_sec = get_wav_info(src)
        except (wave.Error, EOFError, OSError) as exc:
            raise RuntimeError(f"WAV-Datei konnte nicht gelesen werden: {exc}") from exc
        if ch != 1 or sw != 2 or fr != 16000:
            raise RuntimeError(
                f"Diese WAV-Datei hat {fr} Hz / {ch} Kanal / {sw * 8} Bit. "
                "whisper.cpp benötigt 16.000 Hz, Mono, 16-Bit PCM — bitte installiere FFmpeg "
                "für die automatische Konvertierung."
            )
        wav_16k = src

    if cancel_event is not None and cancel_event.is_set():
        raise WhisperDownloadCancelled("Transkription abgebrochen.")

    ranges = compute_chunk_ranges(total_sec, float(chunk_seconds), silence_points)
    if not ranges:
        raise RuntimeError("Die Audiodatei enthält keine auswertbare Länge.")
    if len(ranges) == 1 and wav_16k == src:
        return [(0, 0.0, total_sec, src)]
    if on_status and len(ranges) > 1:
        on_status(f"Teile Aufnahme in {len(ranges)} handliche Stücke…")
    return slice_wav_chunks(wav_16k, ranges, temp_dir / "chunks")


# -----------------------------------------------------------------------------
# 5. Textbereinigung, Djot-Unklar-Marker & Lexikon-Prompt
# -----------------------------------------------------------------------------
_SILENCE_TOKENS: frozenset[str] = frozenset(
    {
        "blank_audio",
        "blank audio",
        "silence",
        "stille",
        "pause",
        "no speech",
        "keine sprache",
    }
)

_RE_BRACKET_MARKER = re.compile(
    r"(?<!\{)(\[([^\]\n]{1,42})\]|\((unverständlich|undeutlich|unkenntlich|inaudible|musik|music|lachen|laughter|applaus|applause|geräusch|geraeusche|husten|räuspern|\?)\))",
    re.IGNORECASE,
)
_RE_SRT_INDEX = re.compile(r"^\s*\d+\s*$", re.MULTILINE)
_RE_SRT_TIME = re.compile(r"^\s*\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}\s*$", re.MULTILINE)
_RE_INLINE_TS = re.compile(r"^\s*\[\d{2}:\d{2}:\d{2}(?:[.,]\d{3})?\s*-->\s*\d{2}:\d{2}:\d{2}(?:[.,]\d{3})?\]\s*", re.MULTILINE)


def _format_unclear_marker(inner_label: str, unclear_mode: str) -> str:
    clean = inner_label.strip().strip("_")
    low = clean.lower()
    if low in _SILENCE_TOKENS:
        return ""
    if unclear_mode == "strip":
        return ""
    if low in ("inaudible", "unintelligible", "?"):
        display = "unverständlich"
    elif low == "music":
        display = "Musik"
    elif low == "laughter":
        display = "Lachen"
    elif low == "applause":
        display = "Applaus"
    else:
        display = clean
    if unclear_mode == "note":
        return f"{{% UNKLAR: {display} %}}"
    # Standard: Djot-Highlight {=...=} (gelber Textmarker, kein Innen-Leerzeichen direkt nach {= / vor =})
    return f"{{=UNKLAR: {display}=}}"


_RE_REPEAT_MULTIWORD = re.compile(
    r"(?i)\b([\wäöüÄÖÜß'-]+(?:\s+[\wäöüÄÖÜß'-]+){1,5})(?:[\s.,!?;:…—–-]+\1){2,}"
)
_RE_REPEAT_SINGLEWORD = re.compile(
    r"(?i)\b([\wäöüÄÖÜß'-]{2,})(?:[\s.,!?;:…—–-]+\1){3,}"
)


def collapse_whisper_repetitions(text: str) -> str:
    """Dampft pathologische Whisper-Endlosschleifen sauber ein (auch über `...`/Satzzeichen hinweg).

    - Mehrwort-Phrasen (2–6 Wörter): ab 3× direkter Wiederholung → 1×
    - Einzelwörter: ab 4× direkter Wiederholung → 1×
    Normale menschliche Betonungen (z. B. „sehr, sehr gut — nein, nein, nein!“) bleiben erhalten.
    """
    if not text or len(text) < 16:
        return text
    out = text
    for _ in range(2):
        nxt = _RE_REPEAT_MULTIWORD.sub(r"\1", out)
        nxt = _RE_REPEAT_SINGLEWORD.sub(r"\1", nxt)
        if nxt == out:
            break
        out = nxt
    return out


def clean_whisper_text(text: str, *, unclear_mode: str = "highlight") -> str:
    """Bereinigt Whisper-Ausgaben: entfernt Stille-Marker, entschärft Endlosschleifen und wandelt unklare Stellen um."""
    if not text:
        return ""

    def _rep(match: re.Match) -> str:
        inner = match.group(2) if match.group(2) is not None else (match.group(3) or "")
        return _format_unclear_marker(inner, unclear_mode)

    out = _RE_BRACKET_MARKER.sub(_rep, text.replace("\r\n", "\n").replace("\r", "\n"))
    out = collapse_whisper_repetitions(out)
    # Mehrfache Leerzeichen pro Zeile bereinigen, Zeilenenden erhalten
    lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in out.splitlines()]
    # Leere Randzeilen und doppelte Leerzeilen reduzieren
    compact: list[str] = []
    prev_empty = True
    for ln in lines:
        if not ln:
            if not prev_empty:
                compact.append("")
                prev_empty = True
        else:
            compact.append(ln)
            prev_empty = False
    return "\n".join(compact).strip()


_RE_DJOT_MARKER = re.compile(r"\{[=%][^}]*[=%]\}")
_RE_EDGE_PUNCT = re.compile(r"^[^\wäöüÄÖÜß]+|[^\wäöüÄÖÜß]+$")


def strip_djot_markers_for_prompt(text: str, *, max_chars: int = 120) -> str:
    """Entfernt Djot-Marker (`{=...=}`, `{% ... %}`) und liefert den sauberen Schlussteil als Kontext-Prompt."""
    plain = _RE_DJOT_MARKER.sub("", text or "")
    plain = re.sub(r"\s+", " ", plain).strip()
    if len(plain) <= max_chars:
        return plain
    tail = plain[-max_chars:]
    # Nicht mitten im Wort abschneiden
    sp = tail.find(" ")
    return tail[sp + 1 :].strip() if 0 < sp < 30 else tail.strip()


def dedupe_overlap(prev_text: str, next_text: str, *, min_words: int = 2, max_words: int = 6) -> str:
    """Entfernt doppelte 2–6-Wort-Überlappungen an Abschnittsgrenzen (bei erzwungenem 2-s-Overlap)."""
    if not prev_text or not next_text:
        return next_text
    prev_tokens = prev_text.split()
    next_tokens = next_text.split()
    if len(prev_tokens) < min_words or len(next_tokens) < min_words:
        return next_text

    def _norm(tok: str) -> str:
        return _RE_EDGE_PUNCT.sub("", tok).lower()

    prev_norm = [_norm(t) for t in prev_tokens[-max_words:]]
    next_norm = [_norm(t) for t in next_tokens[:max_words]]
    upper = min(max_words, len(prev_norm), len(next_norm))

    for k in range(upper, min_words - 1, -1):
        p_slice = prev_norm[-k:]
        n_slice = next_norm[:k]
        if all(p_slice) and p_slice == n_slice:
            return " ".join(next_tokens[k:]).strip()
    return next_text


def postprocess_transcript_text(
    raw_text: str,
    *,
    unclear_mode: str = "highlight",
    punctuation_fn: Callable[[str], str] | None = None,
) -> str:
    """Gekapselte Nachbereitungsstufe für Rohtranskripte.

    Optionale Zeichensetzungs-Glättung (z. B. künftiger `text_core`-Service T1) läuft bewusst
    *vor* dem Erzeugen von Djot-Markern, damit Marker niemals beschädigt werden (Artikel 6).
    """
    text = raw_text or ""
    if punctuation_fn is not None and text.strip():
        try:
            smoothed = punctuation_fn(text)
            if isinstance(smoothed, str) and smoothed.strip():
                text = smoothed
        except Exception:
            pass
    return clean_whisper_text(text, unclear_mode=unclear_mode)


def strip_timestamps(text: str) -> str:
    """Entfernt SRT- und `[00:00:00 --> 00:00:05]`-Zeitstempel aus dem Transkript."""
    out = _RE_SRT_TIME.sub("", text)
    out = _RE_INLINE_TS.sub("", out)
    out = _RE_SRT_INDEX.sub("", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def smooth_paragraphs(text: str) -> str:
    """Führt harte Einzel-Zeilenumbrüche innerhalb von Absätzen zu ruhigem Fließtext zusammen."""
    paragraphs = re.split(r"\n[ \t]*\n+", text.replace("\r\n", "\n").strip())
    joined: list[str] = []
    for para in paragraphs:
        merged = " ".join(ln.strip() for ln in para.splitlines() if ln.strip())
        if merged:
            joined.append(re.sub(r"\s{2,}", " ", merged))
    return "\n\n".join(joined)


def extract_lexicon_prompt_words(lexicon: Any, *, max_chars: int = 240) -> str:
    """Extrahiert Eigennamen & Fachbegriffe aus `ctx.lexicon` als kompakten `--prompt` für whisper.cpp."""
    if lexicon is None:
        return ""
    entries = getattr(lexicon, "entries", None)
    if not entries:
        return ""
    terms: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        t = str(getattr(entry, "term", "") or "").strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            terms.append(t)
        for alias in getattr(entry, "aliases", ()) or ():
            a = str(alias or "").strip()
            if a and a.lower() not in seen:
                seen.add(a.lower())
                terms.append(a)

    out: list[str] = []
    total = 0
    for term in terms:
        add = len(term) + (2 if out else 0)
        if total + add > max_chars:
            break
        out.append(term)
        total += add
    return ", ".join(out)


def _format_hms(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _slugify_filename(title: str, fallback: str = "transkript") -> str:
    tr = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"})
    s = (title or "").translate(tr).lower()
    s = re.sub(r"[^a-z0-9_-]+", "_", s).strip("_")
    return s[:48] or fallback


# -----------------------------------------------------------------------------
# 6. Hintergrund-Worker: Streaming-Download & Stückweise Transkription
# -----------------------------------------------------------------------------
class DownloadWorker(QThread):
    progress = Signal(int, int)
    status = Signal(str)
    finished_ok = Signal(str, str)  # (item_id, message)
    failed = Signal(str)

    def __init__(self, item: WhisperDownloadItem, url: str, data_dir: Path, parent=None):
        super().__init__(parent)
        self.item = item
        self.url = url
        self.data_dir = Path(data_dir)
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            if self.item.kind == "engine_zip":
                with tempfile.TemporaryDirectory(prefix="sm_whisper_dl_") as td:
                    zip_target = Path(td) / self.item.filename
                    self.status.emit(f"Lade {self.item.title}…")
                    _stream_download_file(
                        self.url,
                        zip_target,
                        min_bytes=100_000,
                        cancel_event=self.cancel_event,
                        on_progress=lambda dl, tot: self.progress.emit(dl, tot),
                        required_multiplier=2.5,
                    )
                    self.status.emit("Entpacke whisper-cli.exe und DLLs…")
                    exe = _extract_whisper_zip(zip_target, get_bin_dir(self.data_dir))
                self.finished_ok.emit(self.item.id, f"Installiert: {exe.name}")
            else:
                target = get_models_dir(self.data_dir) / self.item.filename
                self.status.emit(f"Lade Modell {self.item.filename} ({self.item.size_hint})…")
                _stream_download_file(
                    self.url,
                    target,
                    min_bytes=1_000_000,
                    cancel_event=self.cancel_event,
                    on_progress=lambda dl, tot: self.progress.emit(dl, tot),
                )
                self.finished_ok.emit(self.item.id, f"Modell bereit: {target.name}")
        except WhisperDownloadCancelled:
            self.failed.emit("Download abgebrochen.")
        except Exception as exc:
            self.failed.emit(str(exc))


class TranscriptionWorker(QThread):
    progress = Signal(int, int, str)  # (current, total, status)
    waveform_ready = Signal(list, list)  # (peaks: list[float], chunk_boundaries: list[float])
    chunk_ready = Signal(int, float, str)  # (chunk_idx, start_sec, cleaned_text)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        *,
        audio_path: Path,
        whisper_cli: Path,
        model_path: Path,
        ffmpeg_exe: Path | None,
        language: str = "de",
        chunk_seconds: int = 75,
        audio_filter: str = "soft",
        unclear_mode: str = "highlight",
        include_timestamps: bool = False,
        prompt_text: str = "",
        threads: int = 0,
        no_gpu: bool = False,
        server_exe: Path | None = None,
        punctuation_fn: Callable[[str], str] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.audio_path = Path(audio_path)
        self.whisper_cli = Path(whisper_cli)
        self.model_path = Path(model_path)
        self.ffmpeg_exe = ffmpeg_exe
        self.language = language
        self.chunk_seconds = int(chunk_seconds)
        self.audio_filter = audio_filter
        self.unclear_mode = unclear_mode
        self.include_timestamps = bool(include_timestamps)
        self.prompt_text = prompt_text.strip()
        self.threads = int(threads) if int(threads) > 0 else default_whisper_threads()
        self.no_gpu = bool(no_gpu)
        self.server_exe = server_exe
        self.punctuation_fn = punctuation_fn

        self.cancel_event = threading.Event()
        self._proc_lock = threading.Lock()
        self._active_proc: subprocess.Popen | None = None
        self._active_server: _WhisperLocalServer | None = None

    def _set_proc(self, proc: subprocess.Popen | None) -> None:
        with self._proc_lock:
            self._active_proc = proc

    def _set_server(self, srv: _WhisperLocalServer | None) -> None:
        with self._proc_lock:
            self._active_server = srv

    def cancel(self) -> None:
        self.cancel_event.set()
        with self._proc_lock:
            proc = self._active_proc
            srv = self._active_server
        if srv is not None:
            try:
                srv.stop()
            except Exception:
                pass
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _build_chunk_prompt(self, recent_ctx: str) -> str:
        parts: list[str] = []
        if self.prompt_text:
            parts.append(self.prompt_text)
        if recent_ctx:
            parts.append(recent_ctx)
        return " ".join(parts).strip()

    def run(self) -> None:
        warm_server: _WhisperLocalServer | None = None
        try:
            with tempfile.TemporaryDirectory(prefix="sm_whisper_run_") as td:
                temp_dir = Path(td)
                self.progress.emit(0, 1, "Bereite Audiodatei vor…")
                chunks = prepare_audio_chunks(
                    self.audio_path,
                    temp_dir,
                    ffmpeg_exe=self.ffmpeg_exe,
                    chunk_seconds=self.chunk_seconds,
                    audio_filter=self.audio_filter,
                    cancel_event=self.cancel_event,
                    on_status=lambda msg: self.progress.emit(0, 1, msg),
                    register_proc=self._set_proc,
                )

                total = len(chunks)
                # Echte Audio-Wellenform + Schnittgrenzen für die Fortschrittsanzeige berechnen (< 10 ms)
                try:
                    wf_peaks, wf_bounds = compute_chunks_waveform(chunks, bars=120)
                    if wf_peaks:
                        self.waveform_ready.emit(wf_peaks, wf_bounds)
                except Exception:
                    pass
                out_dir = temp_dir / "out"
                out_dir.mkdir(exist_ok=True)
                emitted_any = False

                # Warmes Modell über whisper-server bei Multi-Chunk ohne Zeitstempel (vermeidet wiederholtes Laden!)
                srv_exe = self.server_exe
                if (
                    total > 1
                    and not self.include_timestamps
                    and srv_exe is not None
                    and srv_exe.is_file()
                ):
                    try:
                        self.progress.emit(0, total, f"Lade Modell „{self.model_path.name}“ einmalig in den RAM…")
                        cand_srv = _WhisperLocalServer(
                            server_exe=srv_exe,
                            model_path=self.model_path,
                            language=self.language or "de",
                            threads=self.threads,
                            beam_size=2,
                            best_of=1,
                            audio_ctx=0,
                            no_gpu=self.no_gpu,
                        )
                        self._set_server(cand_srv)
                        cand_srv.start(cancel_event=self.cancel_event)
                        warm_server = cand_srv
                    except WhisperDownloadCancelled:
                        raise
                    except Exception:
                        # Defensiver Fallback auf whisper-cli.exe
                        self._set_server(None)
                        warm_server = None

                prev_cleaned = ""
                prev_en_sec = -1.0

                for pos, (idx, st_sec, en_sec, wav_chunk) in enumerate(chunks, start=1):
                    if self.cancel_event.is_set():
                        raise WhisperDownloadCancelled("Transkription abgebrochen.")

                    self.progress.emit(
                        pos - 1,
                        total,
                        f"Transkribiere Abschnitt {pos} / {total} ({_format_hms(st_sec)}–{_format_hms(en_sec)})…",
                    )

                    recent_ctx = strip_djot_markers_for_prompt(prev_cleaned, max_chars=120) if prev_cleaned else ""
                    chunk_prompt = self._build_chunk_prompt(recent_ctx)

                    if warm_server is not None and warm_server.is_running:
                        raw_txt = warm_server.transcribe_wav_bytes(
                            wav_chunk.read_bytes(),
                            prompt=chunk_prompt,
                            language=self.language or "de",
                            timeout_sec=300.0,
                        )
                    else:
                        out_base = out_dir / f"res_{idx:03d}"

                        def _run_cli_attempt(*, force_cpu: bool) -> tuple[int, str, str]:
                            cmd = [
                                str(self.whisper_cli),
                                "-m",
                                str(self.model_path),
                                "-f",
                                str(wav_chunk),
                                "-l",
                                self.language or "de",
                                "-t",
                                str(self.threads),
                                "-bs",
                                "2",
                                "-bo",
                                "1",
                                "--temperature-inc",
                                "0.4",
                                "--no-prints",
                                "-of",
                                str(out_base),
                            ]
                            if force_cpu:
                                cmd.append("-ng")
                            if self.include_timestamps:
                                cmd.append("-osrt")
                            else:
                                cmd.extend(["-nt", "-otxt"])
                            if chunk_prompt:
                                cmd.extend(["--prompt", chunk_prompt])

                            proc = subprocess.Popen(
                                cmd,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE,
                                text=True,
                                encoding="utf-8",
                                errors="replace",
                                cwd=str(self.whisper_cli.parent),
                                env=_whisper_subprocess_env(),
                                creationflags=_SUBPROCESS_FLAGS,
                            )
                            self._set_proc(proc)
                            try:
                                s_out, s_err = proc.communicate()
                            finally:
                                self._set_proc(None)
                            return proc.returncode, (s_out or ""), (s_err or "")

                        rc, stdout_txt, stderr_txt = _run_cli_attempt(force_cpu=self.no_gpu)
                        if self.cancel_event.is_set():
                            raise WhisperDownloadCancelled("Transkription abgebrochen.")

                        # Automatischer CPU-Fallback (-ng), falls GPU/Vulkan/CUDA fehlschlägt
                        if rc != 0 and not self.no_gpu and _looks_like_gpu_error(stderr_txt + "\n" + stdout_txt):
                            self.no_gpu = True
                            self.progress.emit(
                                pos - 1,
                                total,
                                f"⚠ GPU-Fehler erkannt — wechsle automatisch auf CPU (-ng) für Abschnitt {pos}/{total}…",
                            )
                            rc, stdout_txt, stderr_txt = _run_cli_attempt(force_cpu=True)
                            if self.cancel_event.is_set():
                                raise WhisperDownloadCancelled("Transkription abgebrochen.")

                        if rc != 0:
                            err_ln = (stderr_txt or stdout_txt or "").strip().splitlines()
                            msg = err_ln[-1] if err_ln else f"Exitcode {rc}"
                            raise RuntimeError(f"whisper-cli Fehler in Abschnitt {pos}/{total}: {msg}")

                        out_file = out_base.with_suffix(".srt" if self.include_timestamps else ".txt")
                        if out_file.is_file():
                            raw_txt = out_file.read_text(encoding="utf-8", errors="replace")
                        else:
                            raw_txt = stdout_txt or ""

                    cleaned = postprocess_transcript_text(
                        raw_txt,
                        unclear_mode=self.unclear_mode,
                        punctuation_fn=self.punctuation_fn,
                    )
                    # Bei erzwungenem 2-s-Overlap doppelte 2–6-Wort-Nahtstellen entfernen
                    if cleaned and prev_cleaned and not self.include_timestamps and st_sec < (prev_en_sec - 0.05):
                        cleaned = dedupe_overlap(prev_cleaned, cleaned)
                    prev_en_sec = en_sec

                    if cleaned:
                        emitted_any = True
                        prev_cleaned = cleaned
                        self.chunk_ready.emit(idx, st_sec, cleaned)

                    self.progress.emit(pos, total, f"Abschnitt {pos} / {total} fertig.")

                if emitted_any:
                    self.finished_ok.emit(f"Transkription abgeschlossen ({total} {'Abschnitt' if total == 1 else 'Abschnitte'}).")
                else:
                    self.finished_ok.emit("Fertig — keine verständliche Sprache in der Aufnahme erkannt.")
        except WhisperDownloadCancelled:
            self.failed.emit("Transkription abgebrochen.")
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if warm_server is not None:
                warm_server.stop()
            self._set_server(None)


# -----------------------------------------------------------------------------
# 6b. Warmes Live-Diktat über lokalen `whisper-server.exe` (127.0.0.1)
# -----------------------------------------------------------------------------
def _find_free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pcm16_to_wav_bytes(pcm_bytes: bytes, *, framerate: int = 16000) -> bytes:
    """Verpackt rohe 16-kHz-Mono-Int16-PCM-Samples blitzschnell im RAM als gültige WAV."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(framerate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _encode_multipart_form(
    fields: dict[str, str],
    files: list[tuple[str, str, bytes, str]],
) -> tuple[bytes, str]:
    """Erzeugt einen RFC-7578 `multipart/form-data`-Body in reiner Standardbibliothek."""
    boundary = f"----SchreibmaschineWhisper{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    for field_name, filename, content, mime in files:
        chunks.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n".encode("utf-8")
        )
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


class _WhisperLocalServer:
    """Hält ein Whisper-Modell über `whisper-server.exe` auf 127.0.0.1 warm im RAM."""

    def __init__(
        self,
        *,
        server_exe: Path,
        model_path: Path,
        language: str = "de",
        threads: int = 4,
        beam_size: int = 1,
        best_of: int = 1,
        audio_ctx: int = 0,
        no_gpu: bool = False,
    ):
        self.server_exe = Path(server_exe)
        self.model_path = Path(model_path)
        self.language = language or "de"
        self.threads = max(1, int(threads))
        self.beam_size = max(1, int(beam_size))
        self.best_of = max(1, int(best_of))
        self.audio_ctx = max(0, int(audio_ctx))
        self.no_gpu = bool(no_gpu)
        self.used_cpu_fallback: bool = False
        self.port: int = 0
        self._proc: subprocess.Popen | None = None
        self._stderr_lines: collections.deque[str] = collections.deque(maxlen=80)
        self._stderr_thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start_stderr_drain(self, pipe: Any) -> None:
        """Liest `stderr` kontinuierlich leer, damit der 4-KB-Windows-Pipe-Puffer niemals blockiert."""
        self._stderr_lines.clear()
        if pipe is None:
            return

        def _drain() -> None:
            try:
                for line in pipe:
                    s = line.rstrip("\r\n")
                    if s:
                        self._stderr_lines.append(s)
            except Exception:
                pass
            finally:
                try:
                    pipe.close()
                except Exception:
                    pass

        t = threading.Thread(target=_drain, name="sm-whisper-stderr", daemon=True)
        self._stderr_thread = t
        t.start()

    def _get_stderr_tail(self) -> str:
        t = self._stderr_thread
        if t is not None and t.is_alive():
            t.join(timeout=0.4)
        return "\n".join(self._stderr_lines).strip()

    def _build_start_cmd(self, *, use_audio_ctx: bool, force_cpu: bool | None = None) -> list[str]:
        no_gpu = self.no_gpu if force_cpu is None else bool(force_cpu)
        cmd = [
            str(self.server_exe),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "-m",
            str(self.model_path),
            "-l",
            self.language,
            "-t",
            str(self.threads),
            "-nt",
            "-sns",
            "-mc",
            "64",
            "-bo",
            str(self.best_of),
            "-bs",
            str(self.beam_size),
            "--inference-path",
            "/inference",
        ]
        if no_gpu:
            cmd.append("-ng")
        if use_audio_ctx and self.audio_ctx > 0:
            cmd.extend(["-ac", str(self.audio_ctx)])
        return cmd

    def start(self, *, cancel_event: threading.Event | None = None, timeout_sec: float = 35.0) -> None:
        self._start_once(
            cancel_event=cancel_event,
            timeout_sec=timeout_sec,
            use_audio_ctx=(self.audio_ctx > 0),
            force_cpu=self.no_gpu,
        )

    def _start_once(
        self,
        *,
        cancel_event: threading.Event | None,
        timeout_sec: float,
        use_audio_ctx: bool,
        force_cpu: bool,
    ) -> None:
        self.stop()
        self.port = _find_free_local_port()
        cmd = self._build_start_cmd(use_audio_ctx=use_audio_ctx, force_cpu=force_cpu)
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(self.server_exe.parent),
            env=_whisper_subprocess_env(),
            creationflags=_SUBPROCESS_FLAGS,
        )
        self._start_stderr_drain(self._proc.stderr)

        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                self.stop()
                raise WhisperDownloadCancelled("Live-Diktat abgebrochen.")
            if self._proc.poll() is not None:
                err = self._get_stderr_tail()
                self.stop()
                # Defensiver Fallback 1: ältere/fremde whisper-server-Version kennt `-ac` nicht
                if use_audio_ctx and ("-ac" in err or "unknown argument" in err.lower()):
                    self._start_once(
                        cancel_event=cancel_event,
                        timeout_sec=timeout_sec,
                        use_audio_ctx=False,
                        force_cpu=force_cpu,
                    )
                    return
                # Defensiver Fallback 2: GPU-/Vulkan-/CUDA-/VRAM-Fehler -> automatisch auf CPU (-ng) wechseln
                if not force_cpu and _looks_like_gpu_error(err):
                    self.no_gpu = True
                    self.used_cpu_fallback = True
                    self._start_once(
                        cancel_event=cancel_event,
                        timeout_sec=timeout_sec,
                        use_audio_ctx=use_audio_ctx,
                        force_cpu=True,
                    )
                    return
                tail = err.splitlines()[-1] if err else f"Exitcode {self._proc.returncode}"
                raise RuntimeError(f"whisper-server konnte nicht gestartet werden: {tail}")
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.35):
                    return
            except OSError:
                time.sleep(0.15)

        self.stop()
        raise RuntimeError("Zeitüberschreitung beim Laden des Whisper-Modells in whisper-server.")

    def transcribe_wav_bytes(
        self,
        wav_bytes: bytes,
        *,
        prompt: str = "",
        language: str = "",
        timeout_sec: float = 45.0,
    ) -> str:
        if not self.is_running or self.port <= 0:
            raise RuntimeError("whisper-server läuft nicht.")
        fields: dict[str, str] = {
            "response_format": "json",
            "temperature": "0.0",
            "temperature_inc": "0.4",
        }
        if language:
            fields["language"] = language
        if prompt:
            fields["prompt"] = prompt
        body, content_type = _encode_multipart_form(
            fields,
            [("file", "satz.wav", wav_bytes, "audio/wav")],
        )
        # Direktes http.client auf 127.0.0.1 (umgeht garantiert eventuelle Windows-System-Proxys)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=max(15.0, float(timeout_sec)))
        try:
            conn.request(
                "POST",
                "/inference",
                body=body,
                headers={
                    "Content-Type": content_type,
                    "Content-Length": str(len(body)),
                    "User-Agent": _USER_AGENT,
                },
            )
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            if resp.status >= 400:
                raise RuntimeError(f"whisper-server HTTP {resp.status}: {raw[:160]}")
        finally:
            conn.close()
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return str(parsed.get("text") or "")
        except json.JSONDecodeError:
            pass
        return raw

    def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


class LiveDiktatWorker(QThread):
    """Transkribiert eingehende Sprachsätze verzögerungsarm über einen warmen `whisper-server.exe`."""

    server_ready = Signal(str)
    sentence_ready = Signal(str, bool)  # (cleaned_text, is_long_pause)
    status_changed = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        *,
        server_exe: Path | None,
        whisper_cli: Path | None,
        model_path: Path,
        language: str = "de",
        unclear_mode: str = "highlight",
        base_prompt: str = "",
        threads: int = 0,
        no_gpu: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.server_exe = server_exe
        self.whisper_cli = whisper_cli
        self.model_path = Path(model_path)
        self.language = language or "de"
        self.unclear_mode = unclear_mode
        self.base_prompt = base_prompt.strip()
        self.threads = int(threads) if int(threads) > 0 else default_whisper_threads()
        self.no_gpu = bool(no_gpu)

        self._queue: queue.Queue[tuple[bytes, bool] | None] = queue.Queue()
        self.cancel_event = threading.Event()
        self._server: _WhisperLocalServer | None = None
        self._recent_context: str = ""

    def enqueue_utterance(self, wav_bytes: bytes, is_long_pause: bool = False) -> None:
        if not self.cancel_event.is_set() and wav_bytes:
            self._queue.put((wav_bytes, bool(is_long_pause)))

    def stop_gracefully(self) -> None:
        self._queue.put(None)

    def cancel(self) -> None:
        self.cancel_event.set()
        self._queue.put(None)
        if self._server is not None:
            self._server.stop()

    def _build_prompt(self) -> str:
        parts: list[str] = []
        if self.base_prompt:
            parts.append(self.base_prompt)
        if self._recent_context:
            parts.append(self._recent_context[-140:])
        return " ".join(parts).strip()

    def _transcribe_via_cli_fallback(self, wav_bytes: bytes, prompt: str) -> str:
        if self.whisper_cli is None:
            return ""
        with tempfile.TemporaryDirectory(prefix="sm_live_cli_") as td:
            in_wav = Path(td) / "satz.wav"
            out_base = Path(td) / "out"
            in_wav.write_bytes(wav_bytes)
            cmd = [
                str(self.whisper_cli),
                "-m",
                str(self.model_path),
                "-f",
                str(in_wav),
                "-l",
                self.language,
                "-t",
                str(self.threads),
                "--no-prints",
                "-nt",
                "-otxt",
                "-of",
                str(out_base),
            ]
            if self.no_gpu:
                cmd.append("-ng")
            if prompt:
                cmd.extend(["--prompt", prompt])
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(self.whisper_cli.parent),
                env=_whisper_subprocess_env(),
                creationflags=_SUBPROCESS_FLAGS,
            )
            txt_file = out_base.with_suffix(".txt")
            if proc.returncode == 0 and txt_file.is_file():
                return txt_file.read_text(encoding="utf-8", errors="replace")
        return ""

    def run(self) -> None:
        try:
            if self.server_exe is not None and self.server_exe.is_file():
                self.status_changed.emit(f"Lade Modell „{self.model_path.name}“ in den Arbeitsspeicher…")
                self._server = _WhisperLocalServer(
                    server_exe=self.server_exe,
                    model_path=self.model_path,
                    language=self.language,
                    threads=self.threads,
                    beam_size=1,
                    best_of=1,
                    audio_ctx=512,
                    no_gpu=self.no_gpu,
                )
                self._server.start(cancel_event=self.cancel_event)
                fb_note = " [CPU-Fallback]" if self._server.used_cpu_fallback else ""
                self.server_ready.emit(
                    f"Live-Diktat bereit ({self.model_path.name}{fb_note}) — einfach drauflossprechen!"
                )
            else:
                self.server_ready.emit("Live-Diktat bereit (CLI-Modus — für noch schnelleres Live-Diktat whisper-server nutzen).")

            while True:
                item = self._queue.get()
                if item is None or self.cancel_event.is_set():
                    break
                wav_bytes, is_long_pause = item
                self.status_changed.emit("Erkenne Satz…")
                prompt = self._build_prompt()
                try:
                    if self._server is not None and self._server.is_running:
                        raw_txt = self._server.transcribe_wav_bytes(
                            wav_bytes, prompt=prompt, language=self.language
                        )
                    else:
                        raw_txt = self._transcribe_via_cli_fallback(wav_bytes, prompt)
                except Exception as exc:
                    if self.cancel_event.is_set():
                        break
                    self.status_changed.emit(f"⚠ Satz übersprungen: {exc}")
                    continue

                cleaned = clean_whisper_text(raw_txt, unclear_mode=self.unclear_mode)
                if cleaned:
                    # Nur ruhige, schleifenfreie Live-Sätze als kurzen Kontext merken (verhindert Aufschaukeln bei base-q5_1)
                    had_loop = collapse_whisper_repetitions(raw_txt) != raw_txt
                    plain_ctx = re.sub(r"\{[=%][^}]*[=%]\}", "", cleaned).strip()
                    if plain_ctx and not had_loop and len(plain_ctx) <= 180:
                        self._recent_context = (self._recent_context + " " + plain_ctx).strip()[-140:]
                    elif had_loop:
                        self._recent_context = ""
                    self.sentence_ready.emit(cleaned, is_long_pause)
                self.status_changed.emit("🎙 Höre zu…")
        except WhisperDownloadCancelled:
            pass
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if self._server is not None:
                self._server.stop()
                self._server = None


# -----------------------------------------------------------------------------
# 7. Mikrofon-Rekorder (16 kHz Mono PCM WAV + RMS-Pegel + Live-Satz-Segmenter)
# -----------------------------------------------------------------------------
def compute_pcm16_rms(pcm_bytes: bytes) -> float:
    """Berechnet normierten RMS-Pegel (0.0 bis 1.0) auf 16-Bit-Little-Endian-PCM-Samples."""
    n_samples = len(pcm_bytes) // 2
    if n_samples <= 0:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes[: n_samples * 2])
    sq = sum(s * s for s in samples)
    return min(1.0, math.sqrt(sq / n_samples) / 32768.0)


class _MicRecorder(QObject):
    """Nimmt direkt 16 kHz Mono 16-bit PCM WAV auf — wahlweise als Datei oder Live-Satz-Stream."""

    levelChanged = Signal(float)  # 0.0 .. 1.0
    timeChanged = Signal(float, bool)  # (recorded_speech_seconds, is_writing_now)
    utteranceReady = Signal(bytes, bool)  # (wav_bytes, had_long_pause_before)
    autoStopped = Signal(str)  # pfad zur fertigen temp-wav (nur im Datei-Modus)
    errorOccurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._audio_source: Any = None
        self._io_dev: QIODevice | None = None
        self._wav: wave.Wave_write | None = None
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._wav_path: Path | None = None

        self.is_recording: bool = False
        self.is_paused: bool = False
        self.live_mode: bool = False
        self.skip_silence: bool = True
        self.auto_stop_seconds: int = 0
        self.silence_threshold: float = 0.010  # dynamisch adaptierte Basis-Schwelle
        self.live_pause_sec: float = 0.50
        self.live_max_utt_sec: float = 7.5
        self.live_hard_max_utt_sec: float = 9.5  # inkl. Vorlauf sicher unterhalb von -ac 512 (~10,24 s)
        self.long_pause_sec: float = 2.6
        self.audio_filter: str = "soft"

        self._pre_roll: collections.deque[bytes] = collections.deque(maxlen=6)  # ~0,3 s Vorlauf
        self._hangover_sec: float = 0.8
        self._hangover_left: float = 0.0
        self._silent_streak: float = 0.0
        self._written_bytes: int = 0
        self._has_heard_speech: bool = False
        self._noise_floor: float = 0.004  # adaptiver Grundrausch-Schätzer

        # Live-Satz-Puffer
        self._utt_buf = bytearray()
        self._utt_speech_sec: float = 0.0
        self._utt_total_sec: float = 0.0
        self._utt_silent_tail: float = 0.0
        self._pending_long_pause: bool = False
        self._emitted_first_utt: bool = False

    @staticmethod
    def is_available() -> bool:
        if not _HAS_MULTIMEDIA or QMediaDevices is None:
            return False
        try:
            dev = QMediaDevices.defaultAudioInput()
            return not dev.isNull()
        except Exception:
            return False

    def start(
        self,
        *,
        skip_silence: bool = True,
        auto_stop_seconds: int = 0,
        live_mode: bool = False,
        audio_filter: str = "soft",
    ) -> bool:
        if self.is_recording:
            return False
        if not self.is_available():
            self.errorOccurred.emit("Kein Mikrofon oder QtMultimedia-Audioeingang gefunden.")
            return False

        self.cleanup_temp()
        self.live_mode = bool(live_mode)
        self.audio_filter = (audio_filter or "off").strip().lower()
        self._temp_dir = tempfile.TemporaryDirectory(prefix="sm_mic_")
        self._wav_path = Path(self._temp_dir.name) / (
            "session_full.wav" if self.live_mode else "diktat_aufnahme.wav"
        )

        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)

        dev = QMediaDevices.defaultAudioInput()
        if not dev.isFormatSupported(fmt):
            self.errorOccurred.emit("Das Mikrofon unterstützt 16 kHz / Mono / 16-Bit PCM nicht direkt.")
            self.cleanup_temp()
            return False

        if self._wav_path is not None:
            try:
                self._wav = wave.open(str(self._wav_path), "wb")
                self._wav.setnchannels(1)
                self._wav.setsampwidth(2)
                self._wav.setframerate(16000)
            except OSError as exc:
                self.errorOccurred.emit(f"Temporäre Aufnahme-WAV konnte nicht erstellt werden: {exc}")
                self.cleanup_temp()
                return False

        self.skip_silence = bool(skip_silence)
        self.auto_stop_seconds = max(0, int(auto_stop_seconds))
        self.is_recording = True
        self.is_paused = False
        self._pre_roll.clear()
        self._hangover_left = 0.0
        self._silent_streak = 0.0
        self._written_bytes = 0
        self._has_heard_speech = False
        self._noise_floor = 0.004
        self._utt_buf.clear()
        self._utt_speech_sec = 0.0
        self._utt_total_sec = 0.0
        self._utt_silent_tail = 0.0
        self._pending_long_pause = False
        self._emitted_first_utt = False

        self._audio_source = QAudioSource(dev, fmt, self)
        self._io_dev = self._audio_source.start()
        if self._io_dev is None:
            self.stop()
            self.errorOccurred.emit("Mikrofon-Aufnahme konnte nicht gestartet werden.")
            return False
        self._io_dev.readyRead.connect(self._on_ready_read)
        return True

    def toggle_pause(self) -> bool:
        if not self.is_recording:
            return False
        self.is_paused = not self.is_paused
        if self.is_paused:
            if self.live_mode:
                self._flush_live_utterance(force=True)
            self.levelChanged.emit(0.0)
        return self.is_paused

    def _flush_live_utterance(self, *, force: bool = False) -> None:
        min_speech = 0.12 if force else 0.35
        if self._utt_buf and self._utt_speech_sec >= min_speech:
            raw_pcm = bytes(self._utt_buf)
            live_pcm = raw_pcm
            if has_audio_core_speech() and self.audio_filter in ("soft", "strong"):
                try:
                    live_pcm = _audio_core.clean_pcm16(  # type: ignore[union-attr]
                        raw_pcm, self.audio_filter, 16000
                    )
                except Exception:
                    live_pcm = raw_pcm
            wav_bytes = _pcm16_to_wav_bytes(live_pcm, framerate=16000)
            long_p = self._pending_long_pause and self._emitted_first_utt
            self._emitted_first_utt = True
            self._pending_long_pause = False
            self._utt_buf.clear()
            self._utt_speech_sec = 0.0
            self._utt_total_sec = 0.0
            self._utt_silent_tail = 0.0
            self.utteranceReady.emit(wav_bytes, long_p)
        else:
            self._utt_buf.clear()
            self._utt_speech_sec = 0.0
            self._utt_total_sec = 0.0
            self._utt_silent_tail = 0.0

    def _effective_threshold(self, rms: float) -> float:
        """Passt die Sprachschwelle sanft an ruhige Laptops wie rauschende Headsets an, ohne bei leiser Sprache wegzulaufen."""
        # Grundrauschen nur in echter Stille (nicht während aktiver Sprache) und streng gedeckelt nachführen
        if not self._utt_buf and rms < 0.015:
            alpha = 0.12 if rms < self._noise_floor else 0.02
            self._noise_floor = max(0.001, min(0.010, (1.0 - alpha) * self._noise_floor + alpha * rms))
        elif rms < self._noise_floor:
            self._noise_floor = max(0.001, 0.88 * self._noise_floor + 0.12 * rms)
        return max(0.005, min(0.022, self._noise_floor * 2.0 + 0.0025))

    def _process_live_pcm(self, data: bytes, rms: float, chunk_dur: float) -> bool:
        """Segmentiert laufendes Audio im Live-Modus an kurzen Sprechpausen (~0,75 s)."""
        thresh = self._effective_threshold(rms)
        is_speech = rms >= thresh
        if is_speech:
            if not self._utt_buf:
                if self._silent_streak >= self.long_pause_sec:
                    self._pending_long_pause = True
                for pre in self._pre_roll:
                    self._utt_buf.extend(pre)
                    self._utt_total_sec += len(pre) / (16000.0 * 2.0)
                self._pre_roll.clear()
            self._has_heard_speech = True
            self._silent_streak = 0.0
            self._utt_silent_tail = 0.0
            self._utt_buf.extend(data)
            self._utt_speech_sec += chunk_dur
            self._utt_total_sec += chunk_dur
            self._written_bytes += len(data)
            if self._utt_total_sec >= min(self.live_hard_max_utt_sec, self.live_max_utt_sec + 2.0):
                self._flush_live_utterance()
            return True

        # Stille
        self._silent_streak += chunk_dur
        if self._utt_buf:
            self._utt_buf.extend(data)
            self._utt_total_sec += chunk_dur
            self._utt_silent_tail += chunk_dur
            should_cut = (
                (self._utt_speech_sec >= 0.35 and self._utt_silent_tail >= self.live_pause_sec)
                or (self._utt_total_sec >= self.live_max_utt_sec and self._utt_silent_tail >= 0.20)
            )
            if should_cut:
                self._flush_live_utterance()
            return True

        self._pre_roll.append(data)
        return False

    def _on_ready_read(self) -> None:
        if not self.is_recording or self._io_dev is None:
            return
        data = bytes(self._io_dev.readAll())
        if not data or self.is_paused:
            return

        rms = compute_pcm16_rms(data)
        self.levelChanged.emit(min(1.0, rms * 4.5))
        chunk_dur = len(data) / (16000.0 * 2.0)

        if self.live_mode:
            # Komplette Live-Aufnahme lückenlos & roh in session_full.wav mitschreiben,
            # damit im Quality-Pass garantiert keine Silbe verloren geht!
            if self._wav is not None:
                try:
                    self._wav.writeframes(data)
                except Exception:
                    pass
            writing = self._process_live_pcm(data, rms, chunk_dur)
            rec_sec = self._written_bytes / (16000.0 * 2.0)
            self.timeChanged.emit(rec_sec, writing)
            return

        if self._wav is None:
            return

        writing = True
        if self.skip_silence:
            if rms >= self.silence_threshold:
                self._has_heard_speech = True
                self._silent_streak = 0.0
                self._hangover_left = self._hangover_sec
                if self._pre_roll:
                    for pre in self._pre_roll:
                        self._wav.writeframes(pre)
                        self._written_bytes += len(pre)
                    self._pre_roll.clear()
                self._wav.writeframes(data)
                self._written_bytes += len(data)
            elif self._hangover_left > 0.0:
                self._hangover_left = max(0.0, self._hangover_left - chunk_dur)
                self._silent_streak += chunk_dur
                self._wav.writeframes(data)
                self._written_bytes += len(data)
            else:
                writing = False
                self._pre_roll.append(data)
                if self._has_heard_speech:
                    self._silent_streak += chunk_dur
        else:
            self._wav.writeframes(data)
            self._written_bytes += len(data)
            if rms >= self.silence_threshold:
                self._has_heard_speech = True
                self._silent_streak = 0.0
            elif self._has_heard_speech:
                self._silent_streak += chunk_dur

        rec_sec = self._written_bytes / (16000.0 * 2.0)
        self.timeChanged.emit(rec_sec, writing)

        if (
            self.auto_stop_seconds > 0
            and self._has_heard_speech
            and self._silent_streak >= float(self.auto_stop_seconds)
        ):
            out = self.stop()
            if out is not None:
                self.autoStopped.emit(str(out))

    def stop(self) -> Path | None:
        was_rec = self.is_recording
        was_live = self.live_mode
        if was_rec and was_live:
            self._flush_live_utterance(force=True)
        self.is_recording = False
        self.is_paused = False
        self.live_mode = False
        if self._io_dev is not None:
            try:
                self._io_dev.readyRead.disconnect(self._on_ready_read)
            except Exception:
                pass
            self._io_dev = None
        if self._audio_source is not None:
            try:
                self._audio_source.stop()
            except Exception:
                pass
            self._audio_source = None
        if self._wav is not None:
            try:
                self._wav.close()
            except Exception:
                pass
            self._wav = None
        self.levelChanged.emit(0.0)
        if was_rec and self._wav_path is not None and self._wav_path.is_file() and (
            self._written_bytes > 0 or self._wav_path.stat().st_size > 1600
        ):
            return self._wav_path
        return None

    def cleanup_temp(self) -> None:
        self.stop()
        if self._temp_dir is not None:
            try:
                self._temp_dir.cleanup()
            except Exception:
                pass
            self._temp_dir = None
        self._wav_path = None


# -----------------------------------------------------------------------------
# 7a. Waveform-Fortschritts- & Live-Pegel-Widget (reines QPainter, 0 Abhängigkeiten)
# -----------------------------------------------------------------------------
class _WaveformProgressWidget(QWidget):
    """Zeigt wahlweise eine rollende Live-Wellenform oder eine Audio-Waveform als Fortschrittsbalken."""

    def __init__(self, *, dark_theme: bool = False, height: int = 36, parent=None):
        super().__init__(parent)
        self._dark = bool(dark_theme)
        self._mode: str = "idle"  # "idle" | "live" | "progress"
        self._min: int = 0
        self._max: int = 100
        self._val: int = 0
        self._format: str = ""

        # Live-Historie: (level 0..1, is_speech)
        self._live_bars: collections.deque[tuple[float, bool]] = collections.deque(maxlen=96)
        # Fortschritts-Wellenform + Chunk-Grenzen
        self._peaks: list[float] = []
        self._boundaries: list[float] = []
        self._pulse_phase: float = 0.0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(55)
        self._anim_timer.timeout.connect(self._on_anim_tick)

        self.setMinimumHeight(height)
        self.setMaximumHeight(height + 8)

    # --- QProgressBar-kompatible Schnittstelle ---
    def setRange(self, minimum: int, maximum: int) -> None:
        self._min = int(minimum)
        self._max = int(maximum)
        if self._max == 0 and self._min == 0:
            self._mode = "progress"
            self._ensure_anim(True)
        elif self._mode == "progress":
            self._ensure_anim(self._val < self._max)
        self.update()

    def setValue(self, value: int) -> None:
        self._val = int(value)
        if self._max > self._min and self._val >= self._max:
            self._ensure_anim(False)
        elif self._mode == "progress" and self._max > self._min and self._val > self._min:
            self._ensure_anim(True)
        self.update()

    def value(self) -> int:
        return self._val

    def maximum(self) -> int:
        return self._max

    def setFormat(self, fmt: str) -> None:
        self._format = str(fmt or "")
        self.update()

    # --- Spezifische Waveform-Methoden ---
    def start_live(self) -> None:
        self._mode = "live"
        self._live_bars.clear()
        self._format = ""
        self._ensure_anim(False)
        self.update()

    def push_live_level(self, level: float, *, is_speech: bool = False) -> None:
        if self._mode != "live":
            self._mode = "live"
        lv = max(0.0, min(1.0, float(level)))
        self._live_bars.append((lv, bool(is_speech)))
        self.update()

    def set_waveform(self, peaks: list[float], boundaries: list[float] | None = None) -> None:
        self._peaks = [max(0.06, min(1.0, float(p))) for p in (peaks or [])]
        self._boundaries = [max(0.0, min(1.0, float(b))) for b in (boundaries or [])]
        self._mode = "progress"
        self._ensure_anim(self._max == 0 or self._val < self._max)
        self.update()

    def set_idle(self, label: str = "") -> None:
        self._mode = "idle"
        self._val = 0
        self._max = 100
        self._format = label
        self._ensure_anim(False)
        self.update()

    def _ensure_anim(self, running: bool) -> None:
        if running and self.isVisible():
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        else:
            if self._anim_timer.isActive():
                self._anim_timer.stop()

    def _on_anim_tick(self) -> None:
        self._pulse_phase = (self._pulse_phase + 0.045) % 1.0
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._mode == "progress" and (self._max == 0 or self._val < self._max):
            self._ensure_anim(True)

    def hideEvent(self, event) -> None:
        self._ensure_anim(False)
        super().hideEvent(event)

    def _display_text(self) -> str:
        if self._mode == "live":
            return ""
        if self._format:
            if "%p" in self._format and self._max > self._min:
                pct = int(round(100.0 * max(0, self._val - self._min) / float(self._max - self._min)))
                return self._format.replace("%p", str(min(100, pct)))
            return self._format
        if self._mode == "progress":
            if self._max == 0 and self._min == 0:
                return "Verarbeite Audio…"
            if self._max > self._min:
                pct = int(round(100.0 * max(0, self._val - self._min) / float(self._max - self._min)))
                if pct >= 100:
                    return "✓ 100 %"
                if self._max <= 60:
                    return f"{self._val} / {self._max} ({pct} %)"
                return f"{pct} %"
        return ""

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        radius = 8.0

        bg = QColor(255, 255, 255, 22) if self._dark else QColor(242, 244, 248)
        border = QColor(255, 255, 255, 55) if self._dark else QColor(208, 214, 224)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.fillPath(path, bg)
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)

        inner = rect.adjusted(8.0, 5.0, -8.0, -5.0)
        mid_y = inner.center().y()
        half_h = max(3.0, inner.height() * 0.46)

        mid_col = QColor(255, 255, 255, 34) if self._dark else QColor(180, 188, 200, 110)
        p.setPen(QPen(mid_col, 1.0))
        p.drawLine(inner.left(), mid_y, inner.right(), mid_y)

        if self._mode == "live":
            n_slots = self._live_bars.maxlen or 96
            step = inner.width() / float(n_slots)
            bar_w = max(1.6, step * 0.62)
            offset = n_slots - len(self._live_bars)
            p.setPen(Qt.PenStyle.NoPen)
            for idx, (lv, is_sp) in enumerate(self._live_bars):
                x = inner.left() + (offset + idx) * step
                amp = max(0.08, min(1.0, lv ** 0.78))
                bh = max(2.5, amp * half_h * 2.0)
                if lv >= 0.88:
                    col = QColor("#F87171")
                elif is_sp or lv >= 0.14:
                    col = QColor("#34D399") if self._dark else QColor("#10B981")
                elif lv >= 0.04:
                    col = QColor("#FBBF24")
                else:
                    col = QColor(156, 163, 175, 130)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(x, mid_y - bh * 0.5, bar_w, bh), bar_w * 0.5, bar_w * 0.5)

        elif self._mode == "progress":
            peaks = self._peaks
            if not peaks:
                peaks = [
                    0.18 + 0.24 * abs(math.sin(i * 0.35 + self._pulse_phase * 6.28))
                    for i in range(72)
                ]
            n = len(peaks)
            step = inner.width() / float(max(1, n))
            bar_w = max(1.6, step * 0.64)
            indeterminate = (self._max == 0 and self._min == 0)
            frac = 0.0
            active_end = 0.0
            if not indeterminate and self._max > self._min:
                frac = max(0.0, min(1.0, (self._val - self._min) / float(self._max - self._min)))
                chunk_span = 1.0 / float(max(1, self._max - self._min))
                active_end = min(1.0, frac + chunk_span)

            col_done = QColor("#38BDF8") if self._dark else QColor("#2563EB")
            col_active = QColor("#7DD3FC") if self._dark else QColor("#60A5FA")
            col_todo = QColor(255, 255, 255, 62) if self._dark else QColor(165, 176, 194, 150)

            p.setPen(Qt.PenStyle.NoPen)
            for idx, amp in enumerate(peaks):
                pos_f = (idx + 0.5) / float(n)
                x = inner.left() + idx * step
                bh = max(3.0, amp * half_h * 2.0)

                if indeterminate:
                    dist = abs(pos_f - self._pulse_phase)
                    dist = min(dist, 1.0 - dist)
                    glow = max(0.0, 1.0 - dist * 5.2)
                    if glow > 0.01:
                        c = QColor(col_done)
                        c.setAlpha(int(110 + 145 * glow))
                        p.setBrush(c)
                    else:
                        p.setBrush(col_todo)
                else:
                    if pos_f <= frac:
                        p.setBrush(col_done)
                    elif pos_f <= active_end and frac < 1.0:
                        pulse = 0.5 + 0.5 * math.sin(self._pulse_phase * 2.0 * math.pi)
                        c = QColor(col_active)
                        c.setAlpha(int(120 + 125 * pulse))
                        p.setBrush(c)
                    else:
                        p.setBrush(col_todo)

                p.drawRoundedRect(QRectF(x, mid_y - bh * 0.5, bar_w, bh), bar_w * 0.5, bar_w * 0.5)

            if self._boundaries:
                b_col = QColor(255, 255, 255, 90) if self._dark else QColor(100, 116, 139, 110)
                p.setPen(QPen(b_col, 1.0, Qt.PenStyle.DashLine))
                for bf in self._boundaries:
                    bx = inner.left() + bf * inner.width()
                    p.drawLine(bx, inner.top(), bx, inner.bottom())

        txt = self._display_text()
        if txt:
            font = QFont(self.font())
            font.setPointSize(9 if not self._dark else 10)
            font.setBold(True)
            p.setFont(font)
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(txt) + 16
            th = fm.height() + 4
            pill = QRectF(
                rect.center().x() - tw * 0.5,
                rect.center().y() - th * 0.5,
                tw,
                th,
            )
            pill_bg = QColor(15, 23, 42, 195) if self._dark else QColor(255, 255, 255, 215)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pill_bg)
            p.drawRoundedRect(pill, th * 0.5, th * 0.5)
            p.setPen(QColor("#F8FAFC") if self._dark else QColor("#1E293B"))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, txt)

        p.end()


# -----------------------------------------------------------------------------
# 7b. Barrierearmes, halbtransparentes Live-Untertitel-Overlay
# -----------------------------------------------------------------------------
class _LiveCaptionOverlay(QWidget):
    """Großes, kontrastreiches, halbtransparentes Live-Diktat-Overlay (barrierearm, frei skalierbar)."""

    pauseRequested = Signal()
    stopRequested = Signal()
    continueRequested = Signal()
    insertRequested = Signal()
    openDialogRequested = Signal()
    closeOverlayRequested = Signal()
    directCursorToggled = Signal(bool)
    fontSizeChanged = Signal(int)

    def __init__(self, *, font_pt: int = 28, parent=None):
        super().__init__(parent if isinstance(parent, QWidget) else None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._font_pt = max(16, min(52, int(font_pt)))
        self._committed_text: str = ""
        self._history: list[str] = []
        self._drag_offset: QPoint | None = None
        self._direct_cursor: bool = False
        self._is_large_mode: bool = False
        self._normal_geom = None
        self._anchor_widget: Any = None

        self.setMinimumSize(720, 320)
        self.resize(1040, 400)
        self._build_ui()
        self._apply_font_size()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 16, 18, 14)
        outer.setSpacing(10)

        # 1. Kopfzeile (Griffleiste zum Verschieben + große barrierearme Steuerung)
        head = QHBoxLayout()
        head.setSpacing(8)

        self.status_lbl = QLabel("● Live-Diktat")
        self.status_lbl.setStyleSheet(
            "color: #FFD166; font-size: 14px; font-weight: 700; background: transparent;"
        )

        btn_css = (
            "QPushButton { background: rgba(255,255,255,30); color: #FAF8F3; border: 1px solid rgba(255,255,255,68); "
            "border-radius: 6px; padding: 5px 11px; font-size: 13px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(255,255,255,58); }"
            "QPushButton:disabled { color: rgba(255,255,255,100); background: rgba(255,255,255,14); }"
        )

        self.chk_direct = QCheckBox("Am Cursor")
        self.chk_direct.setToolTip("Schreibt erkannte Sätze sofort an der Cursorposition im Manuskript mit.")
        self.chk_direct.setStyleSheet(
            "QCheckBox { color: #FAF8F3; font-size: 13px; font-weight: 600; background: transparent; }"
        )
        self.chk_direct.toggled.connect(self.directCursorToggled.emit)

        self.btn_pause = QPushButton("⏸ Pause")
        self.btn_pause.setStyleSheet(btn_css)
        self.btn_pause.clicked.connect(self.pauseRequested.emit)

        self.btn_stop = QPushButton("⏹ Stopp")
        self.btn_stop.setStyleSheet(
            "QPushButton { background: rgba(210,65,65,205); color: #FFFFFF; border: 1px solid rgba(255,175,175,140); "
            "border-radius: 6px; padding: 5px 12px; font-size: 13px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(235,75,75,240); }"
        )
        self.btn_stop.clicked.connect(self.stopRequested.emit)

        self.btn_continue = QPushButton("🎙 Weiterdiktieren")
        self.btn_continue.setToolTip(
            "Startet eine neue Live-Runde und behält den bisherigen fertigen Text oben ausgegraut sichtbar."
        )
        self.btn_continue.setStyleSheet(
            "QPushButton { background: rgba(16,160,110,215); color: #FFFFFF; border: 1px solid rgba(167,243,208,160); "
            "border-radius: 6px; padding: 5px 12px; font-size: 13px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(22,188,130,245); }"
        )
        self.btn_continue.clicked.connect(self.continueRequested.emit)
        self.btn_continue.setVisible(False)

        btn_smaller = QPushButton("A−")
        btn_smaller.setToolTip("Schrift im Overlay verkleinern")
        btn_smaller.setStyleSheet(btn_css)
        btn_smaller.clicked.connect(lambda: self._step_font(-3))

        btn_larger = QPushButton("A+")
        btn_larger.setToolTip("Schrift im Overlay vergrößern")
        btn_larger.setStyleSheet(btn_css)
        btn_larger.clicked.connect(lambda: self._step_font(3))

        self.btn_expand = QPushButton("⛶ Groß")
        self.btn_expand.setToolTip("Wechselt zwischen normaler und extragroßer Ansicht")
        self.btn_expand.setStyleSheet(btn_css)
        self.btn_expand.clicked.connect(self._toggle_large_mode)

        btn_close = QPushButton("✕")
        btn_close.setToolTip("Overlay schließen (Text bleibt im Diktat-Fenster erhalten)")
        btn_close.setStyleSheet(btn_css)
        btn_close.clicked.connect(self.closeOverlayRequested.emit)

        head.addWidget(self.status_lbl, 1)
        head.addWidget(self.chk_direct)
        head.addWidget(self.btn_pause)
        head.addWidget(self.btn_stop)
        head.addWidget(self.btn_continue)
        head.addWidget(btn_smaller)
        head.addWidget(btn_larger)
        head.addWidget(self.btn_expand)
        head.addWidget(btn_close)
        outer.addLayout(head)

        # 2. Mittelbereich: Links großer scrollbarer Text, Rechts vertikale Audio-Pegel-Ampel
        body_row = QHBoxLayout()
        body_row.setSpacing(16)

        self.caption_view = QTextEdit()
        self.caption_view.setReadOnly(True)
        self.caption_view.setFrameShape(QTextEdit.Shape.NoFrame)
        self.caption_view.setStyleSheet(
            "QTextEdit { background: transparent; color: #FFFFFF; border: none; }"
            "QScrollBar:vertical { background: rgba(255,255,255,18); width: 10px; border-radius: 5px; }"
            "QScrollBar::handle:vertical { background: rgba(255,255,255,95); border-radius: 5px; }"
        )
        body_row.addWidget(self.caption_view, 1)

        # Rechte vertikale Pegel-Ampel (barrierearm, sofort erkennbar)
        vu_box = QWidget()
        vu_box.setFixedWidth(74)
        vu_lay = QVBoxLayout(vu_box)
        vu_lay.setContentsMargins(0, 2, 0, 2)
        vu_lay.setSpacing(6)
        vu_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        vu_title = QLabel("PEGEL")
        vu_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vu_title.setStyleSheet(
            "color: rgba(240,240,245,170); font-size: 10px; font-weight: 700; letter-spacing: 1px; background: transparent;"
        )
        vu_lay.addWidget(vu_title)

        self.level_bar = QProgressBar()
        self.level_bar.setOrientation(Qt.Orientation.Vertical)
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setTextVisible(False)
        self.level_bar.setFixedWidth(30)
        vu_lay.addWidget(self.level_bar, 1, Qt.AlignmentFlag.AlignHCenter)

        self.level_state_lbl = QLabel("○ Still")
        self.level_state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.level_state_lbl.setWordWrap(True)
        self.level_state_lbl.setStyleSheet(
            "color: #9CA3AF; font-size: 11px; font-weight: 700; background: transparent;"
        )
        vu_lay.addWidget(self.level_state_lbl)
        body_row.addWidget(vu_box)

        outer.addLayout(body_row, 1)

        # 3. Fortschrittsbereich für den Quality-Pass (erscheint nach Stopp, gut sichtbar beschriftet)
        self.quality_info_lbl = QLabel("")
        self.quality_info_lbl.setWordWrap(True)
        self.quality_info_lbl.setVisible(False)
        self.quality_info_lbl.setStyleSheet(
            "color: #7DD3FC; font-size: 15px; font-weight: 700; background: transparent; padding-top: 2px;"
        )
        outer.addWidget(self.quality_info_lbl)

        self.quality_bar = _WaveformProgressWidget(dark_theme=True, height=44, parent=self)
        self.quality_bar.setRange(0, 100)
        self.quality_bar.setValue(0)
        self.quality_bar.setVisible(False)
        outer.addWidget(self.quality_bar)

        # 4. Untere Hinweis- & Übergabe-Leiste (damit beim Schließen nichts verloren geht!)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.hint_lbl = QLabel("Text bleibt automatisch im Diktat-Fenster gesichert · Zum Verschieben ziehen")
        self.hint_lbl.setStyleSheet("color: rgba(235,235,240,165); font-size: 12px; background: transparent;")

        self.btn_insert_now = QPushButton("✓ Am Cursor einfügen")
        self.btn_insert_now.setStyleSheet(
            "QPushButton { background: rgba(34,160,96,215); color: #FFFFFF; border: 1px solid rgba(167,243,208,160); "
            "border-radius: 6px; padding: 5px 14px; font-size: 13px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(40,185,112,245); }"
        )
        self.btn_insert_now.clicked.connect(self.insertRequested.emit)
        self.btn_insert_now.setVisible(False)

        self.btn_open_win = QPushButton("📄 Diktat-Fenster")
        self.btn_open_win.setStyleSheet(btn_css)
        self.btn_open_win.clicked.connect(self.openDialogRequested.emit)

        grip = QSizeGrip(self)
        grip.setFixedSize(16, 16)

        foot.addWidget(self.hint_lbl, 1)
        foot.addWidget(self.btn_insert_now)
        foot.addWidget(self.btn_open_win)
        foot.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        outer.addLayout(foot)

        self.set_level(0.0)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(2, 2, -2, -2)
        path = QPainterPath()
        path.addRoundedRect(rect, 16.0, 16.0)
        painter.fillPath(path, QColor(16, 18, 24, 232))
        painter.setPen(QColor(235, 224, 196, 130))
        painter.drawPath(path)
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def _toggle_large_mode(self) -> None:
        geom = self._resolve_anchor_geometry(self._anchor_widget)
        if geom is None:
            return
        if not self._is_large_mode:
            self._normal_geom = self.geometry()
            self._is_large_mode = True
            self.btn_expand.setText("🗗 Normal")
            w = max(820, int(geom.width() * 0.94))
            h = max(440, int(geom.height() * 0.78))
            self.resize(w, h)
            self.move(geom.x() + (geom.width() - w) // 2, geom.y() + (geom.height() - h) // 2)
        else:
            self._is_large_mode = False
            self.btn_expand.setText("⛶ Groß")
            if self._normal_geom is not None:
                self.setGeometry(self._normal_geom)
            else:
                self.position_over_anchor(self._anchor_widget)

    def _step_font(self, delta: int) -> None:
        self._font_pt = max(16, min(52, self._font_pt + delta))
        self._apply_font_size()
        self.fontSizeChanged.emit(self._font_pt)

    def _apply_font_size(self) -> None:
        self._render_history()

    def _resolve_anchor_geometry(self, anchor_widget: Any = None):
        if isinstance(anchor_widget, QWidget) and anchor_widget.isVisible():
            return anchor_widget.frameGeometry()
        screen = QApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def position_over_anchor(self, anchor_widget: Any = None) -> None:
        """Positioniert das Overlay großzügig & ruhig über dem Hauptfenster oder Bildschirm."""
        self._anchor_widget = anchor_widget
        self._is_large_mode = False
        self.btn_expand.setText("⛶ Groß")
        geom = self._resolve_anchor_geometry(anchor_widget)
        if geom is None:
            return
        w = max(760, min(1360, int(geom.width() * 0.90)))
        h = max(340, min(520, int(geom.height() * 0.46)))
        self.resize(w, h)
        x = geom.x() + (geom.width() - w) // 2
        y = geom.y() + geom.height() - h - 28
        self.move(x, max(geom.y() + 20, y))

    def set_status(self, text: str) -> None:
        self.status_lbl.setText(text)

    def set_level(self, level: float, *, is_speech: bool = False) -> None:
        pct = int(max(0.0, min(1.0, level)) * 100)
        self.level_bar.setValue(pct)
        if pct >= 88:
            color = "#F87171"  # Rot: zu laut / übersteuert
            lbl_txt = "⚠ Zu laut"
            lbl_col = "#FCA5A5"
        elif is_speech or pct >= 14:
            color = "#34D399"  # Sattes Grün: optimaler Sprachpegel!
            lbl_txt = "✓ Pegel gut"
            lbl_col = "#6EE7B7"
        elif pct >= 4:
            color = "#FBBF24"  # Bernstein: zu leise / Flüstern!
            lbl_txt = "🔈 Zu leise"
            lbl_col = "#FCD34D"
        else:
            color = "#6B7280"  # Ruhiges Grau: Stille
            lbl_txt = "○ Still"
            lbl_col = "#9CA3AF"

        self.level_bar.setStyleSheet(
            "QProgressBar { background: rgba(255,255,255,26); border-radius: 8px; "
            "border: 1px solid rgba(255,255,255,55); }"
            f"QProgressBar::chunk {{ background: {color}; border-radius: 7px; }}"
        )
        self.level_state_lbl.setText(lbl_txt)
        self.level_state_lbl.setStyleSheet(
            f"color: {lbl_col}; font-size: 11px; font-weight: 700; background: transparent;"
        )

    def set_paused(self, paused: bool) -> None:
        self.btn_pause.setText("▶ Weiter" if paused else "⏸ Pause")
        self.set_status("⏸ Live-Diktat pausiert" if paused else "● Live-Diktat läuft")

    def set_live_controls_active(self, active: bool) -> None:
        self.btn_pause.setEnabled(active)
        self.btn_stop.setEnabled(active)
        self.btn_stop.setVisible(active)
        if active:
            self.btn_continue.setVisible(False)
        else:
            self.set_level(0.0)

    def set_continue_available(self, available: bool) -> None:
        self.btn_continue.setVisible(bool(available))
        if available:
            self.btn_stop.setVisible(False)

    def set_quality_waveform(self, peaks: list[float], boundaries: list[float] | None = None) -> None:
        self.quality_bar.set_waveform(peaks, boundaries)

    def set_quality_progress(self, visible: bool, current: int = 0, total: int = 0, label: str = "") -> None:
        self.quality_info_lbl.setVisible(visible)
        self.quality_bar.setVisible(visible)
        if not visible:
            self.quality_info_lbl.setText("")
            self.quality_bar.set_idle()
            return
        info_txt = label or "Die Aufnahme wird im Qualitätsdurchlauf bearbeitet — bitte kurz warten, das kann etwas dauern…"
        self.quality_info_lbl.setText(f"✨ {info_txt}")
        if total > 0:
            self.quality_bar.setRange(0, total)
            self.quality_bar.setValue(min(current, total))
            self.quality_bar.setFormat(f"{current} / {total} Abschnitte (%p %)")
        else:
            self.quality_bar.setRange(0, 0)
            self.quality_bar.setFormat("Die Aufnahme wird bearbeitet…")

    def set_ready_for_insert(self, ready: bool) -> None:
        self.btn_insert_now.setVisible(ready and (bool(self._history) or bool(self._committed_text)))

    def set_direct_cursor_mode(self, enabled: bool) -> None:
        self._direct_cursor = bool(enabled)
        self.chk_direct.blockSignals(True)
        self.chk_direct.setChecked(self._direct_cursor)
        self.chk_direct.blockSignals(False)
        mode_txt = "Direkt am Cursor aktiv" if enabled else "Text wird sicher im Diktat-Fenster gesammelt"
        self.hint_lbl.setText(f"{mode_txt} · Ziehen zum Verschieben · Ecke rechts unten zum Vergrößern ({self._font_pt} pt)")

    def clear_captions(self, *, quality_pass_enabled: bool = True, live_model: str = "", quality_model: str = "") -> None:
        self._committed_text = ""
        self._history.clear()
        self.btn_insert_now.setVisible(False)
        self.btn_continue.setVisible(False)
        self.quality_info_lbl.setVisible(False)
        self.quality_bar.setVisible(False)
        if quality_pass_enabled:
            lm = f" ({html_lib.escape(live_model)})" if live_model else ""
            qm = f" ({html_lib.escape(quality_model)})" if quality_model else ""
            qp_note = (
                f"<br><span style='font-size:13pt; color:#CBD5E1;'>"
                f"<b>Hinweis:</b> Die Live-Anzeige nutzt zunächst ein schnelles Basis-Modell{lm} zur Sichtprüfung. "
                f"Nach <b>„⏹ Stopp“</b> wird die gesamte Aufnahme automatisch im <b>Qualitätsdurchlauf{qm}</b> "
                f"verfeinert — je nach Aufnahmelänge kann das etwas dauern."
                "</span>"
            )
        else:
            qp_note = ""
        self.caption_view.setHtml(
            f"<div style='color:#C6CBD4; font-size:{self._font_pt}pt; line-height:1.35;'>"
            "Sprich einfach los — dein Text erscheint hier groß und live…<br>"
            "<span style='font-size:14pt; color:#9CA3AF;'>"
            "Achte rechts auf die Pegel-Ampel: <b>Grün = optimal</b>, <b>Gelb = etwas lauter sprechen</b>."
            "</span>"
            f"{qp_note}</div>"
        )

    def begin_continue_round(self, committed_text: str) -> None:
        """Übernimmt den fertigen Text ausgegraut nach oben und bereitet eine neue Live-Runde vor."""
        self._committed_text = (committed_text or "").strip()
        self._history.clear()
        self.btn_insert_now.setVisible(False)
        self.btn_continue.setVisible(False)
        self.quality_info_lbl.setVisible(False)
        self.quality_bar.setVisible(False)
        self._render_history()

    def set_full_text(self, text: str, *, committed_text: str | None = None) -> None:
        """Zeigt nach dem Quality-Pass die verfeinerte Fassung groß & kontrastreich an."""
        if committed_text is not None:
            self._committed_text = committed_text.strip()
        clean = (text or "").strip()
        self._history = [clean] if clean else []
        self._render_history()

    def append_sentence(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        self._history.append(clean)
        self._render_history()

    def _render_history(self) -> None:
        if not self._history and not self._committed_text:
            return
        small_pt = max(15, int(self._font_pt * 0.76))
        committed_pt = max(14, int(self._font_pt * 0.68))
        parts: list[str] = []

        if self._committed_text:
            comm_html = html_lib.escape(self._committed_text).replace("\n", "<br>")
            parts.append(
                f"<div style='color:#7E8796; font-size:{committed_pt}pt; line-height:1.30; "
                f"padding-bottom:8px; margin-bottom:10px; border-bottom:1px solid rgba(255,255,255,40);'>"
                f"<span style='font-size:11pt; color:#6EE7B7; font-weight:700;'>✓ Bisher gesichert</span><br>"
                f"{comm_html}</div>"
            )

        if self._history:
            prev = self._history[:-1]
            latest = self._history[-1]
            if prev:
                prev_html = html_lib.escape(" ".join(prev)).replace("\n", "<br>")
                parts.append(
                    f"<div style='color:#B4BAC6; font-size:{small_pt}pt; line-height:1.32; margin-bottom:8px;'>"
                    f"{prev_html}</div>"
                )
            latest_html = html_lib.escape(latest).replace("\n", "<br>")
            parts.append(
                f"<div style='color:#FFFFFF; font-size:{self._font_pt}pt; font-weight:600; line-height:1.35;'>"
                f"{latest_html}</div>"
            )
        else:
            parts.append(
                f"<div style='color:#CBD5E1; font-size:{small_pt}pt; font-style:italic; line-height:1.35;'>"
                "🎙 Sprich einfach weiter — neue Sätze erscheinen hier…</div>"
            )

        self.caption_view.setHtml("".join(parts))
        sb = self.caption_view.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    @property
    def caption_lbl(self) -> QTextEdit:
        """Abwärtskompatibler Zugriff auf den Overlay-Textbereich."""
        return self.caption_view


# -----------------------------------------------------------------------------
# 8. Einrichtungsdialog (1-Klick-Download für whisper.cpp & MIT-Modelle)
# -----------------------------------------------------------------------------
class _WhisperSetupDialog(QDialog):
    """Einrichtung von whisper.cpp (MIT), MIT-Modellen (Streaming-Download) & optionalem FFmpeg."""

    def __init__(self, data_dir: Path, config: dict[str, Any], parent=None):
        super().__init__(parent)
        self.data_dir = Path(data_dir)
        self.config = config
        self._custom_urls: dict[str, str] = dict(config.get("custom_urls") or {})
        self._dl_worker: DownloadWorker | None = None
        self._url_edits: dict[str, QLineEdit] = {}
        self._status_labels: dict[str, QLabel] = {}
        self._dl_buttons: dict[str, QPushButton] = {}
        self._del_buttons: dict[str, QPushButton] = {}
        self._system_gpus: list[tuple[str, int]] = detect_system_gpus()
        self.last_installed_model: str = ""

        self.setWindowTitle("whisper.cpp & MIT-Modelle einrichten")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.setSizeGripEnabled(True)
        self.setMinimumSize(820, 560)
        self.resize(960, 720)
        self._build_ui()
        self._refresh_statuses()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        intro_row = QHBoxLayout()
        intro = QLabel(
            "<b>100 % lokal &amp; MIT-lizenziert (privat und kommerziell frei nutzbar):</b><br>"
            f"Alle Dateien werden ausschließlich in deinem Benutzer-/Portable-Ordner gespeichert:<br>"
            f"<code>{self.data_dir}</code>"
        )
        intro.setWordWrap(True)
        btn_open_dir = QPushButton("📂 Ordner öffnen")
        btn_open_dir.setToolTip("Öffnet den Speicherordner (bin/ und models/) im Datei-Explorer.")
        btn_open_dir.clicked.connect(self._open_data_dir)
        intro_row.addWidget(intro, 1)
        intro_row.addWidget(btn_open_dir, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(intro_row)

        self.storage_lbl = QLabel("")
        self.storage_lbl.setStyleSheet("font-size: 11px; color: #444;")
        root.addWidget(self.storage_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        clay = QVBoxLayout(content)
        clay.setSpacing(10)

        # 1. Engine (whisper.cpp)
        grp_eng = QGroupBox("1. Programm: whisper.cpp (MIT)")
        eng_lay = QVBoxLayout(grp_eng)
        eng_lay.addWidget(self._build_item_widget(WHISPER_ENGINE_ITEM))

        var_row = QHBoxLayout()
        var_row.addWidget(QLabel("Download-Variante:"))
        self.engine_variant_combo = QComboBox()
        cur_eng_url = self._url_edits[WHISPER_ENGINE_ITEM.id].text().strip()
        rec_key, rec_text = recommend_whisper_variant(self._system_gpus)
        sel_v = 0
        for idx_v, (v_lbl, v_key, v_url) in enumerate(WHISPER_ENGINE_VARIANTS):
            tag = " ★ Empfohlen" if v_key == rec_key else ""
            self.engine_variant_combo.addItem(f"{v_lbl}{tag}", userData=(v_key, v_url))
            if v_url == cur_eng_url:
                sel_v = idx_v
        self.engine_variant_combo.setCurrentIndex(sel_v)
        self.engine_variant_combo.currentIndexChanged.connect(self._on_engine_variant_changed)
        var_row.addWidget(self.engine_variant_combo, 1)
        eng_lay.addLayout(var_row)

        self.gpu_hint_lbl = QLabel(rec_text)
        self.gpu_hint_lbl.setWordWrap(True)
        self.gpu_hint_lbl.setStyleSheet("font-size: 11px; color: #2b4c7e;")
        eng_lay.addWidget(self.gpu_hint_lbl)

        self.gpu_warn_lbl = QLabel("")
        self.gpu_warn_lbl.setWordWrap(True)
        self.gpu_warn_lbl.setStyleSheet(
            "font-size: 11px; color: #9a3412; background: #fff7ed; border: 1px solid #fdba74; "
            "border-radius: 4px; padding: 4px 6px;"
        )
        self.gpu_warn_lbl.setVisible(False)
        eng_lay.addWidget(self.gpu_warn_lbl)

        self.backend_info_lbl = QLabel("")
        self.backend_info_lbl.setWordWrap(True)
        self.backend_info_lbl.setStyleSheet("font-size: 11px; color: #444;")
        eng_lay.addWidget(self.backend_info_lbl)

        man_eng = QHBoxLayout()
        man_eng.addWidget(QLabel("Eigener Pfad (optional):"))
        self.cli_path_edit = QLineEdit(str(self.config.get("whisper_cli_path", "")))
        self.cli_path_edit.setPlaceholderText("Leer = automatisch aus plugin_data/.../bin/ verwenden")
        btn_cli = QPushButton("…")
        btn_cli.setMaximumWidth(32)
        btn_cli.clicked.connect(self._browse_cli)
        man_eng.addWidget(self.cli_path_edit, 1)
        man_eng.addWidget(btn_cli)
        eng_lay.addLayout(man_eng)
        clay.addWidget(grp_eng)

        # 2. MIT-Modelle
        grp_mod = QGroupBox("2. Sprachmodelle (OpenAI Whisper GGML — alle MIT-Lizenz)")
        mod_lay = QVBoxLayout(grp_mod)
        for item in WHISPER_MODEL_ITEMS:
            mod_lay.addWidget(self._build_item_widget(item))

        # Container für weitere/ältere lokale Modelle (z. B. altes ggml-base.bin oder importierte .bin)
        self.extra_models_box = QWidget()
        self.extra_models_lay = QVBoxLayout(self.extra_models_box)
        self.extra_models_lay.setContentsMargins(0, 4, 0, 4)
        self.extra_models_lay.setSpacing(4)
        self.extra_models_box.setVisible(False)
        mod_lay.addWidget(self.extra_models_box)

        imp_row = QHBoxLayout()
        btn_import_model = QPushButton("Lokale .bin-Modelldatei importieren…")
        btn_import_model.clicked.connect(self._import_local_model)
        btn_reset_urls = QPushButton("Standard-URLs wiederherstellen")
        btn_reset_urls.clicked.connect(self._reset_urls)
        imp_row.addWidget(btn_import_model)
        imp_row.addStretch()
        imp_row.addWidget(btn_reset_urls)
        mod_lay.addLayout(imp_row)
        clay.addWidget(grp_mod)

        # 3. Audio-Engine (Rust audio_core & optionales FFmpeg)
        grp_ff = QGroupBox("3. Audio-Engine (Rust audio_core & optionales FFmpeg)")
        ff_lay = QVBoxLayout(grp_ff)
        self.ffmpeg_status_lbl = QLabel("")
        self.ffmpeg_status_lbl.setWordWrap(True)
        ff_lay.addWidget(self.ffmpeg_status_lbl)

        ff_row = QHBoxLayout()
        ff_row.addWidget(QLabel("ffmpeg.exe (optional):"))
        self.ffmpeg_path_edit = QLineEdit(str(self.config.get("ffmpeg_path", "")))
        self.ffmpeg_path_edit.setPlaceholderText("Leer = automatisch im System suchen (z. B. via winget)")
        btn_ff = QPushButton("…")
        btn_ff.setMaximumWidth(32)
        btn_ff.clicked.connect(self._browse_ffmpeg)
        ff_row.addWidget(self.ffmpeg_path_edit, 1)
        ff_row.addWidget(btn_ff)
        ff_lay.addLayout(ff_row)
        clay.addWidget(grp_ff)

        clay.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # Fortschrittsbalken für laufenden Streaming-Download
        dl_row = QHBoxLayout()
        self.dl_status_lbl = QLabel("Bereit.")
        self.dl_bar = QProgressBar()
        self.dl_bar.setRange(0, 100)
        self.dl_bar.setValue(0)
        self.dl_bar.setVisible(False)
        self.btn_cancel_dl = QPushButton("Abbrechen")
        self.btn_cancel_dl.setVisible(False)
        self.btn_cancel_dl.clicked.connect(self._cancel_download)
        dl_row.addWidget(self.dl_status_lbl, 1)
        dl_row.addWidget(self.dl_bar, 1)
        dl_row.addWidget(self.btn_cancel_dl)
        root.addLayout(dl_row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        buttons.rejected.connect(self._on_close)
        root.addWidget(buttons)

    def _build_item_widget(self, item: WhisperDownloadItem) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 4, 0, 6)
        lay.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(10)
        badge = " ★" if item.recommended else ""
        title_lbl = QLabel(f"<b>{item.title}{badge}</b> · {item.size_hint}")
        title_lbl.setWordWrap(True)
        status_lbl = QLabel("")
        status_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        status_lbl.setMinimumWidth(115)
        btn = QPushButton("Herunterladen")
        btn.setMinimumWidth(116)
        btn.clicked.connect(lambda _chk=False, it=item: self._start_download(it))
        btn_del = QPushButton("🗑")
        btn_del.setFixedWidth(32)
        btn_del.setToolTip(f"{item.title} lokal entfernen und Speicherplatz freigeben")
        btn_del.clicked.connect(lambda _chk=False, it=item: self._delete_item(it))
        btn_del.setEnabled(False)
        self._status_labels[item.id] = status_lbl
        self._dl_buttons[item.id] = btn
        self._del_buttons[item.id] = btn_del

        top.addWidget(title_lbl, 1)
        top.addWidget(status_lbl, 0)
        top.addWidget(btn, 0)
        top.addWidget(btn_del, 0)
        lay.addLayout(top)

        desc_lbl = QLabel(f"{item.description}  <i>({item.license_hint})</i>")
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet("color: #666; font-size: 11px;")
        lay.addWidget(desc_lbl)

        url_edit = QLineEdit(self._custom_urls.get(item.id, item.default_url))
        url_edit.setStyleSheet("font-size: 11px; color: #555;")
        self._url_edits[item.id] = url_edit
        lay.addWidget(url_edit)
        return box

    def _refresh_statuses(self) -> None:
        cli = find_whisper_cli(self.data_dir, self.cli_path_edit.text().strip())
        bin_dir = get_bin_dir(self.data_dir)
        bin_bytes = _dir_size_bytes(bin_dir)
        lbl_eng = self._status_labels[WHISPER_ENGINE_ITEM.id]
        b_key, b_label = detect_whisper_backend(cli)
        if cli is not None:
            size_note = f", {_format_size_mb_gb(bin_bytes)}" if bin_bytes > 0 else ""
            lbl_eng.setText(f"<span style='color:#2a7d2e;'><b>✓ Installiert ({b_label}{size_note})</b></span>")
        else:
            lbl_eng.setText("<span style='color:#b35c00;'>Fehlt</span>")
        self._del_buttons[WHISPER_ENGINE_ITEM.id].setEnabled(bin_bytes > 0)

        self._update_variant_warning()

        vk_sys = has_system_vulkan()
        vk_note = (
            "System-Vulkan (<code>vulkan-1.dll</code>): <span style='color:#2a7d2e;'><b>✓ vorhanden</b></span> "
            "(eigene Vulkan-Builds mit <code>ggml-vulkan.dll</code> werden automatisch genutzt)."
            if vk_sys
            else "System-Vulkan: nicht erkannt."
        )
        self.backend_info_lbl.setText(
            f"<b>Erkanntes Backend:</b> {b_label} · {vk_note}"
        )

        mdir = get_models_dir(self.data_dir)
        catalog_names = {item.filename.lower() for item in WHISPER_MODEL_ITEMS}
        for item in WHISPER_MODEL_ITEMS:
            p = mdir / item.filename
            lbl = self._status_labels[item.id]
            exists = p.is_file() and p.stat().st_size > 1_000_000
            if exists:
                mb = p.stat().st_size / (1024 * 1024)
                lbl.setText(f"<span style='color:#2a7d2e;'><b>✓ Bereit ({mb:.0f} MB)</b></span>")
            else:
                lbl.setText("<span style='color:#888;'>Nicht geladen</span>")
            self._del_buttons[item.id].setEnabled(p.is_file())

        # Weitere lokale/ältere Modelle in models/ anzeigen (mit eigenem Entfernen-Button)
        while self.extra_models_lay.count():
            child = self.extra_models_lay.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()
        extra_models = [p for p in list_installed_models(self.data_dir) if p.name.lower() not in catalog_names]
        if extra_models:
            hdr = QLabel("<b>Weitere lokale Modelle im Ordner:</b>")
            hdr.setStyleSheet("font-size: 11px; color: #555;")
            self.extra_models_lay.addWidget(hdr)
            for ep in extra_models:
                row_w = QWidget()
                rl = QHBoxLayout(row_w)
                rl.setContentsMargins(0, 0, 0, 0)
                rl.setSpacing(8)
                mb = ep.stat().st_size / (1024 * 1024)
                rl.addWidget(QLabel(f"<code>{ep.name}</code> ({mb:.0f} MB)"), 1)
                b_rm = QPushButton("🗑 Entfernen")
                b_rm.clicked.connect(lambda _chk=False, path=ep: self._delete_model_file(path))
                rl.addWidget(b_rm)
                self.extra_models_lay.addWidget(row_w)
            self.extra_models_box.setVisible(True)
        else:
            self.extra_models_box.setVisible(False)

        # Gesamtspeicher-Anzeige aktualisieren
        mod_bytes = _dir_size_bytes(mdir)
        total_used = bin_bytes + mod_bytes
        try:
            free_bytes = shutil.disk_usage(self.data_dir).free
            free_txt = _format_size_mb_gb(free_bytes)
        except OSError:
            free_txt = "unbekannt"
        self.storage_lbl.setText(
            f"<b>Speicherplatz:</b> Belegt {_format_size_mb_gb(total_used)} "
            f"(Engine: {_format_size_mb_gb(bin_bytes)} · Modelle: {_format_size_mb_gb(mod_bytes)}) · "
            f"<b>Frei auf Laufwerk:</b> {free_txt}"
        )

        ff = find_ffmpeg(self.ffmpeg_path_edit.text().strip())
        ac_ok = has_audio_core_speech()
        if ac_ok:
            ac_line = (
                "<span style='color:#2a7d2e;'><b>Audio-Engine: ✓ (Rust / audio_core)</b></span> — "
                "WAV, MP3, FLAC, Ogg (Vorbis), Sprachfilter &amp; Pausenschnitt laufen direkt im RAM ohne FFmpeg."
            )
        else:
            ac_line = (
                "<span style='color:#b35c00;'><b>Audio-Engine: FFmpeg (Fallback)</b></span> — "
                "Rust-Modul <code>audio_core</code> nicht geladen."
            )
        if ff is not None:
            ff_line = (
                f"<br><span style='color:#2a7d2e;'><b>FFmpeg: ✓ Gefunden</b></span> "
                f"(<code>{ff}</code> — für M4A/AAC, Opus/WhatsApp &amp; Video)."
            )
        else:
            ff_line = (
                "<br><span style='color:#666;'>FFmpeg: nicht gefunden (optional — nur für M4A/AAC, "
                "Opus/WhatsApp oder Videodateien via <code>Zusatzprogramme_installieren.cmd</code> nötig).</span>"
            )
        self.ffmpeg_status_lbl.setText(ac_line + ff_line)

    def _set_dl_busy(self, busy: bool) -> None:
        for btn in self._dl_buttons.values():
            btn.setEnabled(not busy)
        if busy:
            for dbtn in self._del_buttons.values():
                dbtn.setEnabled(False)
        self.dl_bar.setVisible(busy)
        self.btn_cancel_dl.setVisible(busy)

    def _start_download(self, item: WhisperDownloadItem) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        url = self._url_edits[item.id].text().strip()
        if url != item.default_url:
            self._custom_urls[item.id] = url
        else:
            self._custom_urls.pop(item.id, None)

        self._set_dl_busy(True)
        self.dl_bar.setRange(0, 0)
        self._dl_worker = DownloadWorker(item, url, self.data_dir, parent=self)
        self._dl_worker.status.connect(self.dl_status_lbl.setText)
        self._dl_worker.progress.connect(self._on_dl_progress)
        self._dl_worker.finished_ok.connect(self._on_dl_done)
        self._dl_worker.failed.connect(self._on_dl_failed)
        self._dl_worker.start()

    def _on_dl_progress(self, downloaded: int, total: int) -> None:
        dl_mb = downloaded / (1024 * 1024)
        if total > 0:
            pct = min(100, int(downloaded * 100 / total))
            self.dl_bar.setRange(0, 100)
            self.dl_bar.setValue(pct)
            tot_mb = total / (1024 * 1024)
            self.dl_status_lbl.setText(f"{dl_mb:.1f} / {tot_mb:.1f} MB ({pct} %)")
        else:
            self.dl_status_lbl.setText(f"{dl_mb:.1f} MB geladen…")

    def _on_dl_done(self, item_id: str, msg: str) -> None:
        self._set_dl_busy(False)
        self.dl_status_lbl.setText(f"✓ {msg}")
        for it in WHISPER_MODEL_ITEMS:
            if it.id == item_id:
                self.last_installed_model = it.filename
                break
        self._refresh_statuses()

    def _on_dl_failed(self, err: str) -> None:
        self._set_dl_busy(False)
        self.dl_status_lbl.setText(f"⚠ {err}")
        if "abgebrochen" not in err.lower():
            QMessageBox.warning(self, "Download fehlgeschlagen", err)
        self._refresh_statuses()

    def _cancel_download(self) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self.dl_status_lbl.setText("Breche Download ab…")

    def _browse_cli(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self, "whisper-cli.exe wählen", str(get_bin_dir(self.data_dir)), "Ausführbare Dateien (*.exe);;Alle Dateien (*.*)"
        )
        if p:
            self.cli_path_edit.setText(p)
            self._refresh_statuses()

    def _browse_ffmpeg(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self, "ffmpeg.exe wählen", "", "Ausführbare Dateien (*.exe);;Alle Dateien (*.*)"
        )
        if p:
            self.ffmpeg_path_edit.setText(p)
            self._refresh_statuses()

    def _import_local_model(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self, "GGML-Whisper-Modell wählen", "", "Whisper-Modelle (*.bin);;Alle Dateien (*.*)"
        )
        if not p:
            return
        src = Path(p)
        dst = get_models_dir(self.data_dir) / src.name
        try:
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            self.last_installed_model = dst.name
            self.dl_status_lbl.setText(f"✓ Modell übernommen: {dst.name}")
            self._refresh_statuses()
        except OSError as exc:
            QMessageBox.critical(self, "Kopierfehler", str(exc))

    def _open_data_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.data_dir.resolve())))

    def _update_variant_warning(self) -> None:
        data = self.engine_variant_combo.currentData()
        v_key = data[0] if isinstance(data, tuple) and len(data) >= 1 else "cpu"
        warn = check_variant_compatibility(v_key, self._system_gpus)
        self.gpu_warn_lbl.setText(warn)
        self.gpu_warn_lbl.setVisible(bool(warn))

    def _on_engine_variant_changed(self, _index: int) -> None:
        data = self.engine_variant_combo.currentData()
        url = data[1] if isinstance(data, tuple) and len(data) >= 2 else str(data or "")
        url = url.strip()
        if url and WHISPER_ENGINE_ITEM.id in self._url_edits:
            self._url_edits[WHISPER_ENGINE_ITEM.id].setText(url)
        self._update_variant_warning()

    def _delete_item(self, item: WhisperDownloadItem) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        if item.kind == "engine_zip":
            bdir = get_bin_dir(self.data_dir)
            size_txt = _format_size_mb_gb(_dir_size_bytes(bdir))
            ans = QMessageBox.question(
                self,
                "whisper.cpp entfernen",
                f"Alle installierten whisper.cpp-Programmdateien und DLLs in\n{bdir}\n({size_txt}) wirklich löschen?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
            removed = 0
            for p in list(bdir.iterdir()):
                if p.is_file():
                    try:
                        p.unlink()
                        removed += 1
                    except OSError:
                        pass
            self.dl_status_lbl.setText(f"whisper.cpp entfernt ({removed} Dateien gelöscht).")
            self._refresh_statuses()
        else:
            p = get_models_dir(self.data_dir) / item.filename
            self._delete_model_file(p)

    def _delete_model_file(self, path: Path) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        if not path.is_file():
            self._refresh_statuses()
            return
        size_txt = _format_size_mb_gb(path.stat().st_size)
        ans = QMessageBox.question(
            self,
            "Modell entfernen",
            f"Sprachmodell „{path.name}“ ({size_txt}) wirklich löschen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            path.unlink()
            self.dl_status_lbl.setText(f"Modell entfernt: {path.name} ({size_txt} freigegeben).")
        except OSError as exc:
            QMessageBox.warning(self, "Löschen fehlgeschlagen", f"Datei konnte nicht gelöscht werden:\n{exc}")
        self._refresh_statuses()

    def _reset_urls(self) -> None:
        self._custom_urls.clear()
        self._url_edits[WHISPER_ENGINE_ITEM.id].setText(WHISPER_ENGINE_ITEM.default_url)
        for item in WHISPER_MODEL_ITEMS:
            self._url_edits[item.id].setText(item.default_url)
        self.dl_status_lbl.setText("Standard-URLs wiederhergestellt.")

    def _save_to_config(self) -> None:
        self.config["whisper_cli_path"] = self.cli_path_edit.text().strip()
        self.config["ffmpeg_path"] = self.ffmpeg_path_edit.text().strip()
        urls: dict[str, str] = {}
        for item in (WHISPER_ENGINE_ITEM, *WHISPER_MODEL_ITEMS):
            cur = self._url_edits[item.id].text().strip()
            if cur and cur != item.default_url:
                urls[item.id] = cur
        self.config["custom_urls"] = urls

    def _on_close(self) -> None:
        self._cancel_download()
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.wait(2000)
        self._save_to_config()
        self.accept()

    def closeEvent(self, event) -> None:
        self._cancel_download()
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.wait(2000)
        self._save_to_config()
        super().closeEvent(event)


# -----------------------------------------------------------------------------
# 9. Nicht-modales Transkript-Fenster (`DiktatDialog`)
# -----------------------------------------------------------------------------
class DiktatDialog(QDialog):
    """Schlichtes, nicht-modales Fenster für Offline-Audio-Transkription & Direkt-Diktat."""

    def __init__(self, ctx: Any, parent=None):
        super().__init__(parent if isinstance(parent, QWidget) else None)
        self.ctx = ctx
        self.data_dir = Path(ctx.data_dir)
        self.config = ctx.load_config(dict(_DEFAULT_CONFIG))
        self._worker: TranscriptionWorker | None = None
        self._live_worker: LiveDiktatWorker | None = None
        self._overlay: _LiveCaptionOverlay | None = None
        self._quality_pass_active: bool = False
        self._quality_pass_chunks: list[str] = []
        self._live_model_used: str = ""
        self._live_inserted_directly: bool = False
        self._live_direct_start: int | None = None
        self._live_direct_text: str = ""
        self._live_direct_prefix: str = ""
        self._committed_live_text: str = ""
        self._current_round_live_text: str = ""
        self._mic = _MicRecorder(self)
        self._mic.levelChanged.connect(self._on_mic_level)
        self._mic.timeChanged.connect(self._on_mic_time)
        self._mic.utteranceReady.connect(self._on_live_utterance)
        self._mic.autoStopped.connect(self._on_mic_auto_stopped)
        self._mic.errorOccurred.connect(lambda msg: QMessageBox.warning(self, "Mikrofon", msg))

        self.setWindowTitle("Offline-Diktat & Audio-Transkription (whisper.cpp)")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.resize(880, 680)
        self.setAcceptDrops(True)

        self._build_ui()
        self._refresh_environment()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        # 1. Audio-Quelle & Status / Einrichtung
        src_row = QHBoxLayout()
        src_row.addWidget(QLabel("Audio-Datei:"))
        self.audio_path_edit = QLineEdit()
        self.audio_path_edit.setPlaceholderText("Audio-Datei wählen oder hier ins Fenster ziehen (.mp3, .m4a, .wav, .ogg, .mp4)…")
        btn_browse = QPushButton("📂 Datei wählen…")
        btn_browse.clicked.connect(self._browse_audio)
        btn_setup = QPushButton("⚙ Einrichten / Modelle…")
        btn_setup.clicked.connect(self._open_setup)

        src_row.addWidget(self.audio_path_edit, 1)
        src_row.addWidget(btn_browse)
        src_row.addWidget(btn_setup)
        root.addLayout(src_row)

        # 2. Mikrofon-Leiste: Echtes Live-Diktat (warmes whisper-server + Overlay) & Datei-Aufnahme
        mic_row = QHBoxLayout()
        self.btn_live_dict = QPushButton("🔴 Live-Diktat")
        self.btn_live_dict.setToolTip(
            "Echtes Live-Diktat über warmen whisper-server: Sätze erscheinen sofort nach jeder kurzen Pause."
        )
        self.btn_live_dict.clicked.connect(self._toggle_live_dictation)

        self.btn_mic_rec = QPushButton("🎙 Aufnahme (WAV)")
        self.btn_mic_rec.setToolTip("Nimmt als 16-kHz-Mono-WAV auf und transkribiert gesammelt nach Stopp.")
        self.btn_mic_rec.clicked.connect(self._toggle_mic_recording)

        self.btn_mic_pause = QPushButton("⏸ Pause")
        self.btn_mic_pause.setEnabled(False)
        self.btn_mic_pause.clicked.connect(self._toggle_mic_pause)

        self.mic_level_bar = QProgressBar()
        self.mic_level_bar.setRange(0, 100)
        self.mic_level_bar.setValue(0)
        self.mic_level_bar.setTextVisible(False)
        self.mic_level_bar.setFixedWidth(95)
        self.mic_level_bar.setFixedHeight(14)

        self.mic_time_lbl = QLabel("00:00")
        self.mic_time_lbl.setMinimumWidth(52)

        mic_row.addWidget(self.btn_live_dict)
        mic_row.addWidget(self.btn_mic_rec)
        mic_row.addWidget(self.btn_mic_pause)
        mic_row.addWidget(self.mic_level_bar)
        mic_row.addWidget(self.mic_time_lbl)
        mic_row.addStretch()
        root.addLayout(mic_row)

        # 2b. Barrierearmes Overlay & Diktat-Optionen
        live_opt_row = QHBoxLayout()
        self.show_overlay_check = QCheckBox("Großes Untertitel-Overlay (barrierearm)")
        self.show_overlay_check.setToolTip(
            "Zeigt diktierte Sätze groß, kontrastreich und halbtransparent über dem Fenster an (A−/A+ anpassbar)."
        )
        self.show_overlay_check.setChecked(bool(self.config.get("live_show_overlay", True)))
        self.show_overlay_check.toggled.connect(self._on_overlay_toggle)

        self.direct_cursor_check = QCheckBox("Direkt am Cursor mitschreiben")
        self.direct_cursor_check.setToolTip(
            "Schreibt erkannte Sätze beim Live-Diktat sofort auch an der Cursorposition im Manuskript mit."
        )
        self.direct_cursor_check.setChecked(bool(self.config.get("live_direct_cursor", False)))
        self.direct_cursor_check.toggled.connect(self._on_direct_cursor_toggle)

        self.quality_pass_check = QCheckBox("Nach Stopp verfeinern (Quality-Pass)")
        self.quality_pass_check.setToolTip(
            "Puffert das Live-Diktat verlustfrei mit und verfeinert es nach Stopp mit dem gewählten Qualitäts-Modell."
        )
        self.quality_pass_check.setChecked(bool(self.config.get("live_quality_pass", True)))

        self.skip_silence_check = QCheckBox("Stille überspringen")
        self.skip_silence_check.setToolTip("Überspringt Denkpausen automatisch (mit kurzem Vor-/Nachlauf gegen abgeschnittene Wortanfänge).")
        self.skip_silence_check.setChecked(bool(self.config.get("skip_silence", True)))

        live_opt_row.addWidget(self.show_overlay_check)
        live_opt_row.addWidget(self.direct_cursor_check)
        live_opt_row.addWidget(self.quality_pass_check)
        live_opt_row.addWidget(self.skip_silence_check)
        live_opt_row.addWidget(QLabel("Auto-Stopp (s):"))
        self.auto_stop_spin = QSpinBox()
        self.auto_stop_spin.setRange(0, 120)
        self.auto_stop_spin.setSpecialValueText("Aus")
        self.auto_stop_spin.setValue(int(self.config.get("auto_stop_seconds", 0)))
        self.auto_stop_spin.setToolTip("Beendet die WAV-Aufnahme automatisch nach X Sekunden Stille (0 = Aus).")
        live_opt_row.addWidget(self.auto_stop_spin)
        live_opt_row.addStretch()
        root.addLayout(live_opt_row)

        # 3. Kompakte Transkriptions-Optionen
        opt_form = QFormLayout()
        opt_form.setSpacing(6)

        row_a = QHBoxLayout()
        self.model_combo = QComboBox()
        self.lang_combo = QComboBox()
        for lbl, code in LANGUAGE_OPTIONS:
            self.lang_combo.addItem(lbl, userData=code)
        l_idx = self.lang_combo.findData(str(self.config.get("language", "de")))
        self.lang_combo.setCurrentIndex(l_idx if l_idx >= 0 else 0)

        self.chunk_combo = QComboBox()
        for lbl, secs in CHUNK_LENGTH_OPTIONS:
            self.chunk_combo.addItem(lbl, userData=secs)
        c_idx = self.chunk_combo.findData(int(self.config.get("chunk_seconds", 75)))
        self.chunk_combo.setCurrentIndex(c_idx if c_idx >= 0 else 0)

        row_a.addWidget(self.model_combo, 2)
        row_a.addWidget(QLabel("  Sprache:"))
        row_a.addWidget(self.lang_combo)
        row_a.addWidget(QLabel("  Stücke:"))
        row_a.addWidget(self.chunk_combo)
        opt_form.addRow("Modell & Sprache:", row_a)

        row_b = QHBoxLayout()
        self.filter_combo = QComboBox()
        for lbl, key, _chain in AUDIO_FILTER_OPTIONS:
            self.filter_combo.addItem(lbl, userData=key)
        f_idx = self.filter_combo.findData(str(self.config.get("audio_filter", "soft")))
        self.filter_combo.setCurrentIndex(f_idx if f_idx >= 0 else 0)

        self.unclear_combo = QComboBox()
        for lbl, key in UNCLEAR_MODE_OPTIONS:
            self.unclear_combo.addItem(lbl, userData=key)
        u_idx = self.unclear_combo.findData(str(self.config.get("unclear_mode", "highlight")))
        self.unclear_combo.setCurrentIndex(u_idx if u_idx >= 0 else 0)

        self.para_chunk_check = QCheckBox("Absätze je Stück")
        self.para_chunk_check.setChecked(bool(self.config.get("paragraph_per_chunk", True)))
        self.ts_check = QCheckBox("Zeitstempel")
        self.ts_check.setChecked(bool(self.config.get("include_timestamps", False)))
        self.text_core_t1_check = QCheckBox("Komma-Glättung (text_core T1)")
        self.text_core_t1_check.setChecked(bool(self.config.get("use_text_core_t1", False)))
        self.text_core_t1_check.setToolTip(
            "Glättet fehlende Kommas in längeren Rohtranskripten über text_core (T1) — garantiert ohne Wortänderungen."
        )

        self.gpu_combo = QComboBox()
        for lbl, key in GPU_MODE_OPTIONS:
            self.gpu_combo.addItem(lbl, userData=key)
        g_idx = self.gpu_combo.findData(str(self.config.get("gpu_mode", "auto")))
        self.gpu_combo.setCurrentIndex(g_idx if g_idx >= 0 else 0)
        self.gpu_combo.setToolTip(
            "Auto nutzt GPU (Vulkan/CUDA), falls im whisper.cpp-Build vorhanden, mit automatischem CPU-Fallback (-ng)."
        )
        self.gpu_combo.currentIndexChanged.connect(lambda _i: self._refresh_environment())

        row_b.addWidget(self.filter_combo)
        row_b.addWidget(QLabel("  Unklar:"))
        row_b.addWidget(self.unclear_combo)
        row_b.addWidget(QLabel("  Rechenart:"))
        row_b.addWidget(self.gpu_combo)
        row_b.addSpacing(8)
        row_b.addWidget(self.para_chunk_check)
        row_b.addWidget(self.ts_check)
        row_b.addWidget(self.text_core_t1_check)
        row_b.addStretch()
        opt_form.addRow("Sprachfilter & Text:", row_b)

        prompt_row = QHBoxLayout()
        self.prompt_edit = QLineEdit()
        self.prompt_edit.setPlaceholderText("Optionale Eigennamen, Orte oder Fachbegriffe (kommagetrennt) für bessere Erkennung")
        btn_lex = QPushButton("Aus Lexikon")
        btn_lex.setToolTip("Übernimmt Stichwörter aus dem aktuellen Projekt-Lexikon als Erkennungshilfe.")
        btn_lex.clicked.connect(self._fill_prompt_from_lexicon)
        prompt_row.addWidget(self.prompt_edit, 1)
        prompt_row.addWidget(btn_lex)
        opt_form.addRow("Eigennamen:", prompt_row)
        root.addLayout(opt_form)

        # 4. Start / Abbrechen + Fortschritt
        run_row = QHBoxLayout()
        self.btn_start = QPushButton("▶ Transkribieren")
        self.btn_start.clicked.connect(self._start_transcription)
        self.btn_stop = QPushButton("■ Abbrechen")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._cancel_transcription)

        self.progress_bar = _WaveformProgressWidget(dark_theme=False, height=34, parent=self)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setToolTip("Live-Wellenform bei Aufnahme · Audio-Waveform & Fortschritt bei Transkription")
        self.status_lbl = QLabel("Bereit.")
        self.status_lbl.setStyleSheet("color: #555; font-size: 11px;")

        run_row.addWidget(self.btn_start)
        run_row.addWidget(self.btn_stop)
        run_row.addWidget(self.progress_bar, 1)
        root.addLayout(run_row)
        root.addWidget(self.status_lbl)

        # 5. Schlichtes Transkript-Fenster (ohne Rechtschreibung / Highlighter / Thesaurus)
        txt_head = QHBoxLayout()
        txt_head.addWidget(QLabel("<b>Transkript</b> (schlichte Vorschau &amp; Kurz-Korrektur):"))
        txt_head.addStretch()
        for lbl, fn in (
            ("Absätze glätten", self._on_smooth_text),
            ("Zeitstempel weg", self._on_strip_ts),
            ("Kopieren", self._on_copy_text),
            ("Leeren", lambda: self.transcript_edit.clear()),
        ):
            b = QPushButton(lbl)
            b.clicked.connect(fn)
            txt_head.addWidget(b)
        root.addLayout(txt_head)

        self.transcript_edit = QPlainTextEdit()
        self.transcript_edit.setPlaceholderText(
            "Hier erscheint der transkribierte Text Abschnitt für Abschnitt live…"
        )
        root.addWidget(self.transcript_edit, 1)

        # 6. Übergabe ins Manuskript
        ins_row = QHBoxLayout()
        btn_cursor = QPushButton("Am Cursor einfügen")
        btn_cursor.clicked.connect(self._insert_at_cursor)
        self.btn_chapter = QPushButton("Als neues Kapitel anlegen…")
        self.btn_chapter.clicked.connect(self._create_new_chapter)
        btn_newfile = QPushButton("In neue Datei übernehmen")
        btn_newfile.clicked.connect(self._open_in_new_file)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)

        ins_row.addWidget(btn_cursor)
        ins_row.addWidget(self.btn_chapter)
        ins_row.addWidget(btn_newfile)
        ins_row.addStretch()
        ins_row.addWidget(btn_close)
        root.addLayout(ins_row)

    # ------------------------------------------------------------------
    # Drag & Drop
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in _AUDIO_EXTS:
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                p = Path(url.toLocalFile())
                if p.suffix.lower() in _AUDIO_EXTS:
                    self.audio_path_edit.setText(str(p))
                    self.status_lbl.setText(f"Datei bereit: {p.name}")
                    event.acceptProposedAction()
                    return

    # ------------------------------------------------------------------
    # Status, Setup & Mikrofon
    # ------------------------------------------------------------------
    def _refresh_environment(self, *, select_model: str = "") -> None:
        cli = find_whisper_cli(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        srv = find_whisper_server(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        ff = find_ffmpeg(str(self.config.get("ffmpeg_path", "")))
        models = list_installed_models(self.data_dir)

        cur_sel = select_model or str(self.model_combo.currentData() or self.config.get("model_filename", ""))
        self.model_combo.clear()
        if models:
            for mp in models:
                mb = mp.stat().st_size / (1024 * 1024)
                self.model_combo.addItem(f"{mp.name} ({mb:.0f} MB)", userData=mp.name)
            idx = self.model_combo.findData(cur_sel)
            self.model_combo.setCurrentIndex(idx if idx >= 0 else 0)
        else:
            self.model_combo.addItem("— Noch kein Modell geladen (⚙ Einrichten…) —", userData="")

        mic_ok = self._mic.is_available()
        self.btn_mic_rec.setEnabled(mic_ok)
        self.btn_live_dict.setEnabled(mic_ok)
        if not mic_ok:
            tip = "Kein Mikrofon oder Audio-Eingang erkannt (Datei-Import bleibt aktiv)."
            self.btn_mic_rec.setToolTip(tip)
            self.btn_live_dict.setToolTip(tip)

        self.btn_chapter.setEnabled(self.ctx.project is not None)

        tc_svc = self.ctx.get_service("text_core") if hasattr(self.ctx, "get_service") else None
        t1_ready = bool(tc_svc is not None and tc_svc.is_available("t1_punct"))
        self.text_core_t1_check.setEnabled(t1_ready)
        if t1_ready:
            self.text_core_t1_check.setToolTip(
                "Glättet fehlende Kommas in längeren Rohtranskripten über text_core (T1) — garantiert ohne Wortänderungen."
            )
        else:
            self.text_core_t1_check.setToolTip(
                "Optional: Aktiviert sich automatisch, sobald im Plugin text_core (Strg+Alt+A → Einrichtung) "
                "das ONNX-Sidecar und Modul T1 geladen sind."
            )

        b_key, b_label = detect_whisper_backend(cli)
        force_cpu = str(self.gpu_combo.currentData() or self.config.get("gpu_mode", "auto")) == "cpu"
        if cli is None:
            whisper_status = "whisper.cpp: fehlt"
        elif force_cpu and b_key in ("vulkan", "cuda"):
            whisper_status = f"whisper.cpp: ✓ (Nur CPU / {b_label} aus)"
        else:
            whisper_status = f"whisper.cpp: ✓ ({b_label})"

        audio_engine_txt = (
            "Audio-Engine: ✓ (Rust / audio_core)"
            if has_audio_core_speech()
            else ("Audio-Engine: FFmpeg (Fallback)" if ff else "Audio-Engine: Basis-WAV (FFmpeg optional)")
        )
        parts = [
            whisper_status,
            f"Live-Server: {'✓' if srv else 'Fallback'}",
            audio_engine_txt,
            f"Modelle: {len(models)}",
        ]
        if has_audio_core_speech() and ff:
            parts.append("FFmpeg: ✓")
        if cli is None or not models:
            parts.append("→ Bitte zuerst auf „⚙ Einrichten / Modelle…“ klicken.")
        self.status_lbl.setText(" · ".join(parts))

    def _open_setup(self) -> None:
        dlg = _WhisperSetupDialog(self.data_dir, self.config, parent=self)
        dlg.exec()
        if dlg.last_installed_model:
            self.config["model_filename"] = dlg.last_installed_model
        self.ctx.save_config(self.config)
        self._refresh_environment(select_model=dlg.last_installed_model)

    def _browse_audio(self) -> None:
        exts = " ".join(f"*{e}" for e in _AUDIO_EXTS)
        p, _ = QFileDialog.getOpenFileName(
            self,
            "Audio- oder Videodatei wählen",
            str(Path.home()),
            f"Audio / Video ({exts});;WAV-Audio (*.wav);;Alle Dateien (*.*)",
        )
        if p:
            self.audio_path_edit.setText(p)
            self.status_lbl.setText(f"Datei bereit: {Path(p).name}")

    def _fill_prompt_from_lexicon(self) -> None:
        words = extract_lexicon_prompt_words(self.ctx.lexicon)
        if not words:
            QMessageBox.information(
                self,
                "Projekt-Lexikon",
                "Im aktuellen Projekt sind noch keine Lexikon-Einträge vorhanden.",
            )
            return
        self.prompt_edit.setText(words)
        self.status_lbl.setText("Eigennamen aus dem Projekt-Lexikon übernommen.")

    def _ensure_overlay(self) -> _LiveCaptionOverlay:
        if self._overlay is None:
            self._overlay = _LiveCaptionOverlay(
                font_pt=int(self.config.get("overlay_font_pt", 28)),
                parent=None,
            )
            self._overlay.pauseRequested.connect(self._toggle_mic_pause)
            self._overlay.stopRequested.connect(self._stop_live_dictation)
            self._overlay.continueRequested.connect(self._continue_live_dictation)
            self._overlay.insertRequested.connect(self._insert_from_overlay)
            self._overlay.openDialogRequested.connect(self._show_dialog_from_overlay)
            self._overlay.closeOverlayRequested.connect(self._on_overlay_close_requested)
            self._overlay.directCursorToggled.connect(self.direct_cursor_check.setChecked)
            self._overlay.fontSizeChanged.connect(self._on_overlay_font_changed)
        return self._overlay

    def _replace_live_direct_in_editor(self, new_text: str) -> bool:
        """Ersetzt einen zuvor direkt am Cursor mitgeschriebenen Live-Entwurf atomar (Strg+Z-sicher)."""
        if not self._live_inserted_directly or self._live_direct_start is None or not self._live_direct_text:
            return False
        editor = getattr(self.ctx, "editor", None)
        if editor is None or not hasattr(editor, "textCursor"):
            return False
        try:
            doc = editor.document()
            start = int(self._live_direct_start)
            old_len = len(self._live_direct_text)
            if start < 0 or start + old_len > doc.characterCount():
                return False
            cur = editor.textCursor()
            cur.setPosition(start)
            cur.setPosition(start + old_len, cur.MoveMode.KeepAnchor)
            # QTextCursor.selectedText() nutzt U+2029 für Absatzumbrüche
            selected = cur.selectedText().replace("\u2029", "\n")
            if selected != self._live_direct_text:
                return False
            cur.beginEditBlock()
            cur.insertText(new_text)
            cur.endEditBlock()
            editor.setTextCursor(cur)
            self._live_direct_text = new_text
            return True
        except Exception:
            return False

    def _insert_from_overlay(self) -> None:
        txt = self.transcript_edit.toPlainText().strip()
        if not txt:
            return
        if self._replace_live_direct_in_editor(txt):
            self.ctx.show_status("Live-Entwurf im Manuskript durch verfeinerte Fassung ersetzt.", 3500)
        else:
            self.ctx.insert_text(txt)
            self._live_inserted_directly = True
            self.ctx.show_status("Transkript am Cursor eingefügt.", 3000)
        if self._overlay is not None:
            self._overlay.set_status("✓ Text im Manuskript übernommen!")
            self._overlay.set_ready_for_insert(False)
            self._overlay.hide()

    def _show_dialog_from_overlay(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_overlay_close_requested(self) -> None:
        if self._is_live_running():
            # Live-Diktat sauber stoppen (löst ggf. Quality-Pass aus oder sichert Text)
            self._stop_live_dictation(closing_overlay=True)
            return
        if self._quality_pass_active and self._worker is not None and self._worker.isRunning():
            # Quality-Pass läuft noch -> Overlay nur verstecken und Hauptfenster zeigen, damit Fortschritt sichtbar bleibt
            if self._overlay is not None:
                self._overlay.hide()
            self.show()
            self.raise_()
            return
        if self._overlay is not None:
            self._overlay.hide()
        # Sicherheitsnetz: Wenn Text vorhanden ist, aber noch nicht direkt eingefügt wurde -> Diktat-Fenster zeigen!
        if self.transcript_edit.toPlainText().strip() and not self._live_inserted_directly and not self.isVisible():
            self.show()
            self.raise_()
            self.ctx.show_status("Dein diktierter Text bleibt im Diktat-Fenster erhalten.", 4000)

    def _on_overlay_font_changed(self, pt: int) -> None:
        self.config["overlay_font_pt"] = int(pt)
        if self._overlay is not None:
            self._overlay.set_direct_cursor_mode(self.direct_cursor_check.isChecked())

    def _on_overlay_toggle(self, checked: bool) -> None:
        if self._is_live_running():
            ov = self._ensure_overlay()
            if checked:
                ov.position_over_anchor(self.ctx.window)
                ov.set_direct_cursor_mode(self.direct_cursor_check.isChecked())
                ov.show()
                ov.raise_()
            else:
                ov.hide()

    def _on_direct_cursor_toggle(self, checked: bool) -> None:
        if self._overlay is not None:
            self._overlay.set_direct_cursor_mode(checked)

    def _is_live_running(self) -> bool:
        return (self._live_worker is not None and self._live_worker.isRunning()) or (
            self._mic.is_recording and self._mic.live_mode
        )

    def _toggle_live_dictation(self) -> None:
        if self._is_live_running():
            self._stop_live_dictation()
        else:
            self.start_live_dictation()

    def _continue_live_dictation(self) -> None:
        """Startet aus dem Live-Overlay eine neue Diktat-Runde und behält den fertigen Text ausgegraut oben."""
        if self._is_live_running():
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self.start_live_dictation(continue_session=True)

    def start_live_dictation(self, *, continue_session: bool = False) -> bool:
        """Startet das warme Live-Diktat (whisper-server.exe + Satz-Streaming + barrierearmes Overlay)."""
        if self._is_live_running():
            return True
        if self._worker is not None and self._worker.isRunning():
            QMessageBox.information(self, "Transkription läuft", "Bitte warte kurz oder brich die laufende Datei-Transkription ab.")
            return False
        if self._mic.is_recording:
            self._mic.stop()

        cli = find_whisper_cli(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        srv = find_whisper_server(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        if srv is None and cli is None:
            QMessageBox.warning(
                self,
                "whisper.cpp fehlt",
                "whisper-server.exe / whisper-cli.exe wurde noch nicht eingerichtet.\n"
                "Bitte klicke zuerst auf „⚙ Einrichten / Modelle…“.",
            )
            return False

        model_name = str(self.model_combo.currentData() or "")
        quality_model_path = get_models_dir(self.data_dir) / model_name if model_name else Path()
        if not model_name or not quality_model_path.is_file():
            QMessageBox.warning(
                self,
                "Kein Modell geladen",
                "Bitte lade zuerst ein MIT-Whisper-Modell über „⚙ Einrichten / Modelle…“ herunter.",
            )
            return False

        # Für flüssiges Live-Diktat: mit GPU (CUDA/Vulkan) bevorzugt `small` (saubereres Deutsch), auf CPU `base-q5`/`base`
        b_key, _b_label = detect_whisper_backend(cli or srv)
        force_cpu = str(self.gpu_combo.currentData() or "auto") == "cpu"
        use_gpu_live = (b_key in ("vulkan", "cuda")) and not force_cpu
        live_model_path, _is_fast, live_hint = pick_fast_live_model(
            self.data_dir, quality_model_path, use_gpu=use_gpu_live
        )
        self._live_model_used = live_model_path.name
        if continue_session:
            self._committed_live_text = self.transcript_edit.toPlainText().strip()
        else:
            self._committed_live_text = ""
            self.transcript_edit.clear()
        self._current_round_live_text = ""
        self._live_inserted_directly = False
        self._live_direct_start = None
        self._live_direct_text = ""
        self._live_direct_prefix = ""
        self._quality_pass_active = False

        self._save_ui_config()
        self.btn_live_dict.setText("⏹ Live stoppen")
        self.btn_mic_rec.setEnabled(False)
        self.btn_start.setEnabled(False)
        self.btn_mic_pause.setEnabled(False)
        self.mic_time_lbl.setText("00:00")
        short_live = live_model_path.name.replace("ggml-", "").replace(".bin", "")
        self.status_lbl.setText(
            f"⏳ Lade Live-Modell „{short_live}“…{(' · ' + live_hint) if live_hint else ''}"
        )

        if self.show_overlay_check.isChecked():
            ov = self._ensure_overlay()
            short_qual = model_name.replace("ggml-", "").replace(".bin", "")
            if continue_session and self._committed_live_text:
                ov.begin_continue_round(self._committed_live_text)
            else:
                ov.clear_captions(
                    quality_pass_enabled=self.quality_pass_check.isChecked(),
                    live_model=short_live,
                    quality_model=short_qual,
                )
            ov.set_live_controls_active(True)
            ov.set_continue_available(False)
            ov.set_quality_progress(False)
            ov.set_ready_for_insert(False)
            ov.set_direct_cursor_mode(self.direct_cursor_check.isChecked())
            ov.set_status(f"⏳ Lade schnelles Live-Modell ({short_live})…")
            if live_hint:
                ov.hint_lbl.setText(live_hint)
            elif self.quality_pass_check.isChecked():
                ov.hint_lbl.setText(
                    f"Sichtprüfung läuft mit „{short_live}“ · Nach „⏹ Stopp“ startet der Qualitätsdurchlauf mit „{short_qual}“ (kann etwas dauern)."
                )
            if not continue_session or not ov.isVisible():
                ov.position_over_anchor(self.ctx.window)
            ov.show()
            ov.raise_()

        base_prompt_live = self.prompt_edit.text().strip()
        if continue_session and self._committed_live_text:
            tail_ctx = strip_djot_markers_for_prompt(self._committed_live_text, max_chars=120)
            if tail_ctx:
                base_prompt_live = f"{base_prompt_live} {tail_ctx}".strip()

        self._live_worker = LiveDiktatWorker(
            server_exe=srv,
            whisper_cli=cli,
            model_path=live_model_path,
            language=str(self.lang_combo.currentData() or "de"),
            unclear_mode=str(self.unclear_combo.currentData() or "highlight"),
            base_prompt=base_prompt_live,
            threads=int(self.config.get("threads", 0)),
            no_gpu=(str(self.gpu_combo.currentData() or "auto") == "cpu"),
            parent=self,
        )
        self._live_worker.server_ready.connect(self._on_live_server_ready)
        self._live_worker.sentence_ready.connect(self._on_live_sentence_ready)
        self._live_worker.status_changed.connect(self._on_live_status)
        self._live_worker.failed.connect(self._on_live_failed)
        self._live_worker.start()
        return True

    def _on_live_server_ready(self, msg: str) -> None:
        ok = self._mic.start(
            skip_silence=True,
            auto_stop_seconds=0,
            live_mode=True,
            audio_filter=str(self.filter_combo.currentData() or "soft"),
        )
        if not ok:
            self._stop_live_dictation(run_quality_pass=False)
            return
        self.progress_bar.start_live()
        self.btn_mic_pause.setEnabled(True)
        self.btn_mic_pause.setText("⏸ Pause")
        self.status_lbl.setText(f"🔴 {msg}")
        if self._overlay is not None and self._overlay.isVisible():
            mname = (self._live_model_used or "").replace("ggml-", "").replace(".bin", "")
            self._overlay.set_status(f"● Live-Diktat ({mname}) — sprich einfach los!")

    def _on_live_utterance(self, wav_bytes: bytes, is_long_pause: bool) -> None:
        if self._live_worker is not None and self._live_worker.isRunning():
            self._live_worker.enqueue_utterance(wav_bytes, is_long_pause)
            if self._overlay is not None and self._overlay.isVisible():
                self._overlay.set_status("⏳ Satz wird erkannt…")

    def _on_live_sentence_ready(self, text: str, is_long_pause: bool) -> None:
        # Verspätete Signale eines gestoppten Live-Workers niemals in den Quality-Pass mischen
        if self._quality_pass_active:
            return
        if self._current_round_live_text:
            sep = "\n\n" if is_long_pause else " "
            self._current_round_live_text = self._current_round_live_text.rstrip() + sep + text
        else:
            self._current_round_live_text = text

        if self._committed_live_text:
            combined = self._committed_live_text.rstrip() + "\n\n" + self._current_round_live_text
        else:
            combined = self._current_round_live_text
        self.transcript_edit.setPlainText(combined)
        sb = self.transcript_edit.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

        if self._overlay is not None and self._overlay.isVisible():
            self._overlay.append_sentence(text)

        if self.direct_cursor_check.isChecked():
            if not self._live_direct_text:
                lead = ""
                if self._committed_live_text:
                    editor = getattr(self.ctx, "editor", None)
                    if editor is not None and hasattr(editor, "textCursor"):
                        try:
                            cur = editor.textCursor()
                            pos = cur.selectionStart()
                            if pos > 0:
                                doc_txt = editor.toPlainText()[:pos]
                                if doc_txt and not doc_txt.endswith("\n\n"):
                                    lead = "\n" if doc_txt.endswith("\n") else "\n\n"
                        except Exception:
                            lead = "\n\n"
                self._live_direct_prefix = lead
                piece = lead + text
            else:
                prefix = "\n\n" if is_long_pause else " "
                piece = prefix + text

            if self._live_direct_start is None:
                editor = getattr(self.ctx, "editor", None)
                if editor is not None and hasattr(editor, "textCursor"):
                    try:
                        self._live_direct_start = int(editor.textCursor().selectionStart())
                    except Exception:
                        self._live_direct_start = None
            self.ctx.insert_text(piece)
            self._live_direct_text += piece
            self._live_inserted_directly = True

    def _on_live_status(self, msg: str) -> None:
        self.status_lbl.setText(msg)
        if self._overlay is not None and self._overlay.isVisible():
            self._overlay.set_status(msg)

    def _on_live_failed(self, err: str) -> None:
        self._stop_live_dictation(run_quality_pass=False)
        self.status_lbl.setText(f"⚠ {err}")
        if "abgebrochen" not in err.lower():
            QMessageBox.warning(self, "Live-Diktat", err)

    def _stop_live_dictation(self, *, run_quality_pass: bool = True, closing_overlay: bool = False) -> None:
        session_wav: Path | None = None
        if self._mic.is_recording and self._mic.live_mode:
            session_wav = self._mic.stop()
        if self._live_worker is not None:
            lw = self._live_worker
            self._live_worker = None
            try:
                lw.sentence_ready.disconnect(self._on_live_sentence_ready)
            except Exception:
                pass
            lw.cancel()
            if lw.isRunning():
                lw.wait(2500)

        self.btn_live_dict.setText("🔴 Live-Diktat")
        self.btn_mic_pause.setText("⏸ Pause")
        self.btn_mic_pause.setEnabled(False)
        self.btn_mic_rec.setEnabled(self._mic.is_available())
        self.btn_start.setEnabled(True)

        # Optionaler Quality-Pass über die gepufferte Session-WAV (nachdem Live-Server RAM/CPU freigegeben hat!)
        want_qp = (
            run_quality_pass
            and self.quality_pass_check.isChecked()
            and session_wav is not None
            and session_wav.is_file()
            and session_wav.stat().st_size > 8000
        )
        if want_qp and session_wav is not None:
            started_qp = self._start_quality_pass(session_wav)
            if started_qp:
                if closing_overlay and self._overlay is not None:
                    self._overlay.hide()
                    self.show()
                    self.raise_()
                return

        if self._overlay is not None:
            self._overlay.set_live_controls_active(False)
            self._overlay.set_quality_progress(False)
            has_text = bool(self.transcript_edit.toPlainText().strip())
            if closing_overlay or not self._overlay.isVisible():
                self._overlay.hide()
                if has_text and not self._live_inserted_directly and not self.isVisible():
                    self.show()
                    self.raise_()
            else:
                self._overlay.set_status("✓ Live-Diktat beendet — bereit zum Einfügen oder Weiterdiktieren.")
                self._overlay.set_ready_for_insert(has_text and not self._live_inserted_directly)
                self._overlay.set_continue_available(True)

        self.status_lbl.setText("Live-Diktat beendet (whisper-server geschlossen).")

    def _start_quality_pass(self, session_wav: Path) -> bool:
        """Startet nach Stopp des Live-Servers den verlustfreien Quality-Pass mit dem Qualitäts-Modell."""
        cli = find_whisper_cli(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        model_name = str(self.model_combo.currentData() or "")
        model_path = get_models_dir(self.data_dir) / model_name if model_name else Path()
        if cli is None or not model_name or not model_path.is_file():
            return False

        self._quality_pass_active = True
        self._quality_pass_chunks = []
        self.audio_path_edit.setText(str(session_wav))
        self.btn_start.setEnabled(False)
        self.btn_live_dict.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_bar.setRange(0, 0)

        short_q = model_name.replace("ggml-", "").replace(".bin", "")
        msg = f"Die Aufnahme wird im Qualitätsdurchlauf bearbeitet (Modell: {short_q}) — bitte kurz warten, das kann etwas dauern…"
        self.status_lbl.setText(f"✨ {msg}")

        if self._overlay is not None and self._overlay.isVisible():
            self._overlay.set_live_controls_active(False)
            self._overlay.set_continue_available(False)
            self._overlay.set_status(f"✨ Qualitätsdurchlauf ({short_q}) läuft…")
            self._overlay.set_quality_progress(True, 0, 0, msg)
            self._overlay.set_ready_for_insert(False)

        srv = find_whisper_server(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        qp_filter = str(self.filter_combo.currentData() or "off")
        qp_prompt = self.prompt_edit.text().strip()
        if self._committed_live_text:
            tail_ctx = strip_djot_markers_for_prompt(self._committed_live_text, max_chars=120)
            if tail_ctx:
                qp_prompt = f"{qp_prompt} {tail_ctx}".strip()
        self._worker = TranscriptionWorker(
            audio_path=session_wav,
            whisper_cli=cli,
            model_path=model_path,
            ffmpeg_exe=None,  # Session-WAV ist bereits roh 16 kHz Mono PCM; audio_core übernimmt Filter/Pausen
            language=str(self.lang_combo.currentData() or "de"),
            chunk_seconds=int(self.chunk_combo.currentData() or 75),
            audio_filter=qp_filter if has_audio_core_speech() else "off",
            unclear_mode=str(self.unclear_combo.currentData() or "highlight"),
            include_timestamps=False,
            prompt_text=qp_prompt,
            threads=int(self.config.get("threads", 0)),
            no_gpu=(str(self.gpu_combo.currentData() or "auto") == "cpu"),
            server_exe=srv,
            punctuation_fn=self._resolve_t1_punctuation_fn(),
            parent=self,
        )
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.waveform_ready.connect(self._on_worker_waveform)
        self._worker.chunk_ready.connect(self._on_chunk_ready)
        self._worker.finished_ok.connect(self._on_worker_finished)
        self._worker.failed.connect(self._on_worker_failed)
        self._worker.start()
        return True

    def _toggle_mic_recording(self) -> None:
        if self._is_live_running():
            return
        if self._mic.is_recording:
            out = self._mic.stop()
            self.btn_mic_rec.setText("🎙 Aufnahme (WAV)")
            self.btn_mic_pause.setText("⏸ Pause")
            self.btn_mic_pause.setEnabled(False)
            self.btn_live_dict.setEnabled(self._mic.is_available())
            if out is not None:
                self.audio_path_edit.setText(str(out))
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(0)
                self.progress_bar.set_waveform(compute_wav_waveform(out, bars=120), [])
                self.progress_bar.setFormat("Aufnahme bereit")
                self.status_lbl.setText("Aufnahme beendet — bereit zum Transkribieren.")
            else:
                self.progress_bar.set_idle()
                self.status_lbl.setText("Aufnahme beendet (keine Sprache aufgezeichnet).")
        else:
            ok = self._mic.start(
                skip_silence=self.skip_silence_check.isChecked(),
                auto_stop_seconds=self.auto_stop_spin.value(),
                live_mode=False,
            )
            if ok:
                self.progress_bar.start_live()
                self.btn_mic_rec.setText("⏹ Stopp")
                self.btn_live_dict.setEnabled(False)
                self.btn_mic_pause.setText("⏸ Pause")
                self.btn_mic_pause.setEnabled(True)
                self.mic_time_lbl.setText("00:00")
                self.status_lbl.setText("🎙 WAV-Aufnahme läuft…")

    def _toggle_mic_pause(self) -> None:
        paused = self._mic.toggle_pause()
        self.btn_mic_pause.setText("▶ Weiter" if paused else "⏸ Pause")
        self.status_lbl.setText("⏸ Aufnahme pausiert." if paused else "🎙 Aufnahme läuft…")
        if self._overlay is not None and self._overlay.isVisible():
            self._overlay.set_paused(paused)

    def _on_mic_level(self, level: float) -> None:
        self.mic_level_bar.setValue(int(max(0.0, min(1.0, level)) * 100))
        is_sp = self._mic.is_recording and (self._mic._utt_speech_sec > 0.05 or level >= 0.14)
        if self._mic.is_recording and not self._mic.is_paused:
            self.progress_bar.push_live_level(level, is_speech=is_sp)
        if self._overlay is not None and self._overlay.isVisible():
            self._overlay.set_level(level, is_speech=is_sp)

    def _on_mic_time(self, rec_sec: float, writing: bool) -> None:
        tag = "●" if writing else "○"
        self.mic_time_lbl.setText(f"{tag} {_format_hms(rec_sec)}")
        if self._mic.live_mode and self._overlay is not None and self._overlay.isVisible() and not self._mic.is_paused:
            if writing and self._mic._utt_speech_sec >= 0.25:
                self._overlay.set_status(f"🎙 Höre Sprache… ({self._mic._utt_total_sec:.1f} s)")

    def _on_mic_auto_stopped(self, wav_path: str) -> None:
        self.btn_mic_rec.setText("🎙 Aufnahme (WAV)")
        self.btn_mic_pause.setText("⏸ Pause")
        self.btn_mic_pause.setEnabled(False)
        self.btn_live_dict.setEnabled(self._mic.is_available())
        self.audio_path_edit.setText(wav_path)
        self.status_lbl.setText("Auto-Stopp nach Stille — starte Transkription…")
        self._start_transcription()

    # ------------------------------------------------------------------
    # Transkription starten & live entgegennehmen
    # ------------------------------------------------------------------
    def _resolve_t1_punctuation_fn(self) -> Callable[[str], str] | None:
        if not self.text_core_t1_check.isEnabled() or not self.text_core_t1_check.isChecked():
            return None
        tc_svc = self.ctx.get_service("text_core") if hasattr(self.ctx, "get_service") else None
        if tc_svc is not None and tc_svc.is_available("t1_punct"):
            return tc_svc.punctuate_transcript
        return None

    def _save_ui_config(self) -> None:
        self.config["model_filename"] = str(self.model_combo.currentData() or "")
        self.config["language"] = str(self.lang_combo.currentData() or "de")
        self.config["chunk_seconds"] = int(self.chunk_combo.currentData() or 0)
        self.config["audio_filter"] = str(self.filter_combo.currentData() or "soft")
        self.config["unclear_mode"] = str(self.unclear_combo.currentData() or "highlight")
        self.config["gpu_mode"] = str(self.gpu_combo.currentData() or "auto")
        self.config["paragraph_per_chunk"] = self.para_chunk_check.isChecked()
        self.config["include_timestamps"] = self.ts_check.isChecked()
        self.config["use_text_core_t1"] = self.text_core_t1_check.isChecked()
        self.config["skip_silence"] = self.skip_silence_check.isChecked()
        self.config["auto_stop_seconds"] = self.auto_stop_spin.value()
        self.config["live_show_overlay"] = self.show_overlay_check.isChecked()
        self.config["live_direct_cursor"] = self.direct_cursor_check.isChecked()
        self.config["live_quality_pass"] = self.quality_pass_check.isChecked()
        self.ctx.save_config(self.config)

    def _start_transcription(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        if self._mic.is_recording:
            out = self._mic.stop()
            self.btn_mic_rec.setText("🎙 Aufnehmen")
            self.btn_mic_pause.setEnabled(False)
            if out is not None:
                self.audio_path_edit.setText(str(out))

        audio_txt = self.audio_path_edit.text().strip()
        if not audio_txt or not Path(audio_txt).is_file():
            QMessageBox.information(
                self, "Keine Audiodatei", "Bitte wähle zuerst eine Audiodatei aus oder starte eine Mikrofon-Aufnahme."
            )
            return

        cli = find_whisper_cli(self.data_dir, str(self.config.get("whisper_cli_path", "")))
        if cli is None:
            QMessageBox.warning(
                self,
                "whisper.cpp fehlt",
                "whisper-cli.exe wurde noch nicht eingerichtet.\nBitte klicke zuerst auf „⚙ Einrichten / Modelle…“.",
            )
            return

        model_name = str(self.model_combo.currentData() or "")
        model_path = get_models_dir(self.data_dir) / model_name if model_name else Path()
        if not model_name or not model_path.is_file():
            QMessageBox.warning(
                self,
                "Kein Modell geladen",
                "Bitte lade zuerst ein MIT-Whisper-Modell über „⚙ Einrichten / Modelle…“ herunter.",
            )
            return

        self._save_ui_config()
        ff = find_ffmpeg(str(self.config.get("ffmpeg_path", "")))
        srv = find_whisper_server(self.data_dir, str(self.config.get("whisper_cli_path", "")))

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_bar.setFormat("")
        self.progress_bar.setRange(0, 0)

        self._worker = TranscriptionWorker(
            audio_path=Path(audio_txt),
            whisper_cli=cli,
            model_path=model_path,
            ffmpeg_exe=ff,
            language=str(self.lang_combo.currentData() or "de"),
            chunk_seconds=int(self.chunk_combo.currentData() or 0),
            audio_filter=str(self.filter_combo.currentData() or "soft"),
            unclear_mode=str(self.unclear_combo.currentData() or "highlight"),
            include_timestamps=self.ts_check.isChecked(),
            prompt_text=self.prompt_edit.text().strip(),
            threads=int(self.config.get("threads", 0)),
            no_gpu=(str(self.gpu_combo.currentData() or "auto") == "cpu"),
            server_exe=srv,
            punctuation_fn=self._resolve_t1_punctuation_fn(),
            parent=self,
        )
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.waveform_ready.connect(self._on_worker_waveform)
        self._worker.chunk_ready.connect(self._on_chunk_ready)
        self._worker.finished_ok.connect(self._on_worker_finished)
        self._worker.failed.connect(self._on_worker_failed)
        self._worker.start()

    def _cancel_transcription(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.status_lbl.setText("Breche Transkription ab…")

    def _on_worker_waveform(self, peaks: list[float], boundaries: list[float]) -> None:
        self.progress_bar.setFormat("")
        self.progress_bar.set_waveform(peaks, boundaries)
        if self._quality_pass_active and self._overlay is not None:
            self._overlay.set_quality_waveform(peaks, boundaries)

    def _on_worker_progress(self, current: int, total: int, status: str) -> None:
        if total > 0 and current > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(current)
        elif total > 1:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(0)
        self.status_lbl.setText(status)
        if self._quality_pass_active and self._overlay is not None and self._overlay.isVisible():
            self._overlay.set_status(f"✨ Qualitätsdurchlauf: {status}")
            self._overlay.set_quality_progress(
                True,
                current,
                total if total > 1 else 0,
                f"Die Aufnahme wird bearbeitet ({status}) — bitte kurz warten, das kann etwas dauern…",
            )

    def _on_chunk_ready(self, _idx: int, _start_sec: float, text: str) -> None:
        if self._quality_pass_active:
            self._quality_pass_chunks.append(text)
            round_refined = ("\n\n" if self.para_chunk_check.isChecked() else " ").join(self._quality_pass_chunks)
            full_text = (
                (self._committed_live_text.rstrip() + "\n\n" + round_refined)
                if self._committed_live_text
                else round_refined
            )
            self.transcript_edit.setPlainText(full_text)
            if self._overlay is not None:
                self._overlay.set_full_text(round_refined, committed_text=self._committed_live_text)
            return

        existing = self.transcript_edit.toPlainText()
        sep = ("\n\n" if self.para_chunk_check.isChecked() else " ") if existing.strip() else ""
        self.transcript_edit.setPlainText(existing.rstrip() + sep + text if existing.strip() else text)
        sb = self.transcript_edit.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    def _on_worker_finished(self, summary: str) -> None:
        was_qp = self._quality_pass_active
        self._quality_pass_active = False
        self.btn_start.setEnabled(True)
        self.btn_live_dict.setEnabled(self._mic.is_available())
        self.btn_stop.setEnabled(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)

        if was_qp:
            round_refined = ("\n\n" if self.para_chunk_check.isChecked() else " ").join(
                self._quality_pass_chunks
            ).strip()
            replaced_in_editor = False
            if self._live_inserted_directly and round_refined:
                replaced_in_editor = self._replace_live_direct_in_editor(
                    self._live_direct_prefix + round_refined
                )

            if replaced_in_editor:
                self.status_lbl.setText(f"✓ Quality-Pass abgeschlossen — Live-Entwurf im Manuskript aktualisiert! {summary}")
            else:
                self.status_lbl.setText(f"✓ Quality-Pass abgeschlossen! {summary}")

            if self._overlay is not None and self._overlay.isVisible():
                self._overlay.set_quality_progress(False)
                self._overlay.set_continue_available(True)
                if replaced_in_editor:
                    self._overlay.set_status("✓ Quality-Pass fertig — bereit zum Weiterdiktieren!")
                    self._overlay.set_ready_for_insert(False)
                    self._overlay.hint_lbl.setText(
                        "Der vorläufige Live-Entwurf im Manuskript wurde sauber ersetzt (Strg+Z macht es rückgängig) · Klick auf „🎙 Weiterdiktieren“ für den nächsten Absatz."
                    )
                else:
                    self._overlay.set_status("✓ Quality-Pass fertig! Bereit zum Einfügen oder Weiterdiktieren.")
                    self._overlay.set_ready_for_insert(True)
                    if self._live_inserted_directly:
                        self._overlay.hint_lbl.setText(
                            "Verfeinerte Fassung bereit (im Diktat-Fenster gesichert; Klick auf „Am Cursor einfügen“ oder „🎙 Weiterdiktieren“)."
                        )
        else:
            self.status_lbl.setText(f"✓ {summary}")

    def _on_worker_failed(self, err: str) -> None:
        was_qp = self._quality_pass_active
        self._quality_pass_active = False
        self.btn_start.setEnabled(True)
        self.btn_live_dict.setEnabled(self._mic.is_available())
        self.btn_stop.setEnabled(False)
        self.progress_bar.setFormat("")
        self.progress_bar.set_idle()
        self.status_lbl.setText(f"⚠ {err}")
        if was_qp and self._overlay is not None and self._overlay.isVisible():
            self._overlay.set_quality_progress(False)
            self._overlay.set_continue_available(True)
            self._overlay.set_status(f"⚠ Quality-Pass: {err} (Live-Entwurf bleibt erhalten)")
            self._overlay.set_ready_for_insert(True)
        if "abgebrochen" not in err.lower():
            QMessageBox.warning(self, "Transkription", err)

    # ------------------------------------------------------------------
    # Text-Helfer & Übergabe ins Manuskript
    # ------------------------------------------------------------------
    def _selected_or_all_text(self) -> str:
        sel = self.transcript_edit.textCursor().selectedText().replace("\u2029", "\n").strip()
        return sel if sel else self.transcript_edit.toPlainText().strip()

    def _on_smooth_text(self) -> None:
        txt = self.transcript_edit.toPlainText()
        if txt.strip():
            self.transcript_edit.setPlainText(smooth_paragraphs(txt))

    def _on_strip_ts(self) -> None:
        txt = self.transcript_edit.toPlainText()
        if txt.strip():
            self.transcript_edit.setPlainText(strip_timestamps(txt))

    def _on_copy_text(self) -> None:
        txt = self._selected_or_all_text()
        if txt:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(txt)
            self.status_lbl.setText("Transkript in die Zwischenablage kopiert.")

    def _insert_at_cursor(self) -> None:
        txt = self._selected_or_all_text()
        if not txt:
            QMessageBox.information(self, "Kein Text", "Das Transkript-Fenster ist noch leer.")
            return
        self.ctx.insert_text(txt)
        self.ctx.show_status("Transkript am Cursor eingefügt.", 3000)

    def _create_new_chapter(self) -> None:
        txt = self._selected_or_all_text()
        if not txt:
            QMessageBox.information(self, "Kein Text", "Das Transkript-Fenster ist noch leer.")
            return
        proj = self.ctx.project
        if proj is None:
            QMessageBox.information(self, "Kein Projekt offen", "Bitte öffne zuerst ein Buchprojekt.")
            return

        default_title = Path(self.audio_path_edit.text().strip()).stem.replace("_", " ").title() or "Neues Transkript"
        title, ok = QInputDialog.getText(
            self, "Neues Kapitel aus Transkript", "Kapiteltitel:", text=default_title
        )
        if not ok or not title.strip():
            return
        title = title.strip()
        slug = _slugify_filename(title, fallback="transkript")
        # Eindeutigen Dateinamen im manuskript/-Ordner finden
        fname = f"{slug}.dj"
        counter = 2
        while (proj.manuscript_dir / fname).exists():
            fname = f"{slug}_{counter}.dj"
            counter += 1

        path = proj.add_file(fname, is_note=False, title=title)
        existing = path.read_text(encoding="utf-8")
        path.write_text(existing.rstrip() + "\n\n" + txt + "\n", encoding="utf-8")

        win = self.ctx.window
        pt = getattr(win, "project_tree", None)
        if pt is not None and hasattr(pt, "refresh_tree"):
            pt.refresh_tree()
        if win is not None and hasattr(win, "load_document"):
            win.load_document(path)
        self.ctx.show_status(f"Neues Kapitel angelegt: {path.name}", 3500)

    def _open_in_new_file(self) -> None:
        txt = self._selected_or_all_text()
        if not txt:
            QMessageBox.information(self, "Kein Text", "Das Transkript-Fenster ist noch leer.")
            return
        win = self.ctx.window
        if win is not None and hasattr(win, "new_file"):
            win.new_file()
        self.ctx.insert_text(txt)
        self.ctx.show_status("Transkript in neue Datei übernommen.", 3000)

    # ------------------------------------------------------------------
    # Sauberes Schließen / Aufräumen
    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        self._stop_live_dictation(run_quality_pass=False, closing_overlay=True)
        if self._overlay is not None:
            try:
                self._overlay.close()
            except Exception:
                pass
            self._overlay = None
        self._cancel_transcription()
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2500)
        self._mic.cleanup_temp()
        try:
            self._save_ui_config()
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        self.shutdown()
        super().closeEvent(event)


# -----------------------------------------------------------------------------
# 10. Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def register(ctx) -> None:
    """Einstiegspunkt des Plugins Offline-Diktat & Audio-Transkription."""
    open_dialogs: list[DiktatDialog] = []

    def _get_or_create_dialog(*, show_dialog: bool = True) -> DiktatDialog:
        for existing in list(open_dialogs):
            try:
                existing._refresh_environment()
                if show_dialog:
                    existing.show()
                    existing.raise_()
                    existing.activateWindow()
                return existing
            except Exception:
                pass

        dlg = DiktatDialog(ctx, parent=ctx.window)
        open_dialogs.append(dlg)

        def _on_destroyed(_obj=None, d=dlg) -> None:
            if d in open_dialogs:
                open_dialogs.remove(d)

        dlg.destroyed.connect(_on_destroyed)
        if show_dialog:
            dlg.show()
        return dlg

    def open_diktat_dialog() -> None:
        _get_or_create_dialog(show_dialog=True)

    def toggle_live_overlay_dictation() -> None:
        dlg = _get_or_create_dialog(show_dialog=False)
        dlg.show_overlay_check.setChecked(True)
        # Ohne Quality-Pass beim direkten Overlay-Start sofort am Cursor mitschreiben;
        # mit Quality-Pass erst verfeinern und dann per 1-Klick-Button übernehmen!
        if not dlg.isVisible() and not dlg.quality_pass_check.isChecked():
            dlg.direct_cursor_check.setChecked(True)
        dlg._toggle_live_dictation()

    ctx.add_command(
        title="Offline-Diktat & Audio-Transkription (whisper.cpp)…",
        callback=open_diktat_dialog,
        shortcut="Ctrl+Alt+T",
        keywords="diktat whisper audio sprache transkription mp3 wav mikrofon aufnahme",
    )

    ctx.add_command(
        title="Live-Diktat mit großem Untertitel-Overlay starten/stoppen",
        callback=toggle_live_overlay_dictation,
        shortcut="Ctrl+Alt+L",
        keywords="live diktat overlay barrierearm untertitel sprache whisper mikrofon",
    )

    ctx.add_panel_button(
        "tools",
        "🎙 Diktat / Audio…",
        open_diktat_dialog,
        tooltip="Audiodateien & Live-Diktat (mit großem Untertitel-Overlay) via whisper.cpp (Strg+Alt+T / Strg+Alt+L)",
    )

    def _on_context_menu(menu, _editor) -> None:
        act = QAction("🎙 Offline-Diktat / Audio transkribieren…", menu)
        act.triggered.connect(open_diktat_dialog)
        menu.addAction(act)
        act_live = QAction("🔴 Live-Diktat mit großem Overlay starten/stoppen", menu)
        act_live.triggered.connect(toggle_live_overlay_dictation)
        menu.addAction(act_live)

    ctx.add_context_menu_hook(_on_context_menu)

    def _cleanup() -> None:
        for dlg in list(open_dialogs):
            try:
                dlg.shutdown()
                dlg.close()
            except Exception:
                pass
        open_dialogs.clear()

    ctx.on_unload(_cleanup)
