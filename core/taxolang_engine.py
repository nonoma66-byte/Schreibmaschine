"""
TaxoLang-Engine (`core/taxolang_engine.py`) für TaxoLang v0.2.0.

Kapselt das optionale native Rust/PyO3-Modul `taxolang` (bevorzugt, kein
Subprozess-Overhead) mit vollständigem, transparentem Fallback auf das
MIT-CLI-Binary `taxolang.exe` / `taxo.exe` (Verfassung Artikel 3).

Alle Funktionen liefern unabhängig vom Backend identische Python-Datenstrukturen
(`dict`, `list`, `str`) und werfen bei Problemen `TaxoLangError`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from core.settings import APP_NAME, get_user_data_dir

try:
    from core.plugins import get_app_base_dir

    _BASE_DIR = get_app_base_dir()
except Exception:
    _BASE_DIR = Path(__file__).resolve().parent.parent

try:
    import taxolang as _NATIVE_TAXOLANG  # type: ignore[import-not-found]
except Exception:
    _NATIVE_TAXOLANG = None

BIN_DIR = _BASE_DIR / "assets" / "bin"
_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

_DEFAULT_BUILTIN_PROFILES: list[dict[str, str]] = [
    {"key": "biologie", "description": "Biologie (Botanik, Mykologie, Zoologie – Standardprofil für .taxo)"},
    {"key": "warenkunde", "description": "Kulinarische Warenkunde (Gewürze, Kräuter, Öle, Mischungen & Grundzutaten)"},
    {"key": "screen", "description": "Screenmaschine (lineare und nicht-lineare Präsentationen & Wissensräume)"},
    {"key": "kosmos", "description": "Projekt-Kosmos (interaktive Projekt- und Evolutionskarten für GitHub Pages)"},
]

_RE_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_RE_CHECK_LINE = re.compile(r"^\[(FEHLER|WARNUNG|HINWEIS)\]\s*(.+)$")
_RE_CHECK_SUMMARY = re.compile(r"^Geprüft:\s*(\d+)\s+Datei\(en\)(?:\s*\(Profil:\s*(.+?)\))?")

_SEVERITY_MAP = {
    "FEHLER": "error",
    "WARNUNG": "warning",
    "HINWEIS": "info",
}


class TaxoLangError(RuntimeError):
    """Fehler bei TaxoLang-Parsing, Stammbaum-Erzeugung, Profil-Auflösung oder Check."""


@dataclass(frozen=True)
class TaxoBackendInfo:
    mode: str  # "native" | "cli" | "none"
    version: str
    detail: str
    binary_path: Path | None = None
    is_v02_capable: bool = False


def is_native_available() -> bool:
    """Gibt `True` zurück, wenn das native PyO3-Modul `taxolang` geladen ist."""
    return _NATIVE_TAXOLANG is not None


def _parse_version_tuple(version_str: str) -> tuple[int, int, int] | None:
    m = _RE_VERSION.search(version_str or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _is_v02_version(version_str: str) -> bool:
    vt = _parse_version_tuple(version_str)
    return vt is not None and vt >= (0, 2, 0)


def resolve_taxolang_binary() -> Path | None:
    """Sucht das MIT-CLI-Binary `taxolang.exe` / `taxo.exe` Nuitka-sicher."""
    is_win = os.name == "nt"
    names = ("taxolang.exe", "taxo.exe") if is_win else ("taxolang", "taxo")
    dev_candidates = [
        _BASE_DIR.parent / "TaxoLang" / "target" / "release" / ("taxo.exe" if is_win else "taxo"),
        _BASE_DIR.parent / "TaxoLang" / "target" / "release" / ("taxolang.exe" if is_win else "taxolang"),
    ]

    search_dirs = [get_user_data_dir() / "bin", BIN_DIR]
    for d in search_dirs:
        if d.is_dir():
            for n in names:
                cand = d / n
                if cand.is_file():
                    return cand

    for n in names:
        hit = shutil.which(n)
        if hit and Path(hit).is_file():
            return Path(hit)

    for cand in dev_candidates:
        if cand.is_file():
            return cand

    return None


def _probe_cli_version(exe: Path) -> str:
    try:
        proc = subprocess.run(
            [str(exe), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=_SUBPROCESS_FLAGS,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        m = _RE_VERSION.search(out)
        return m.group(0) if m else out
    except Exception:
        return ""


def get_backend_info(*, force_cli: bool = False, binary_path: Path | None = None) -> TaxoBackendInfo:
    """Ermittelt das aktive TaxoLang-Backend (natives PyO3-Modul bevorzugt, sonst CLI)."""
    if not force_cli and _NATIVE_TAXOLANG is not None and binary_path is None:
        ver = str(getattr(_NATIVE_TAXOLANG, "__version__", "") or "").strip()
        label = f"Natives Modul: taxolang {ver}".strip()
        return TaxoBackendInfo(
            mode="native",
            version=ver,
            detail=label,
            binary_path=None,
            is_v02_capable=_is_v02_version(ver) or True,
        )

    exe = binary_path or resolve_taxolang_binary()
    if exe is not None and Path(exe).is_file():
        resolved = Path(exe).resolve()
        ver = _probe_cli_version(resolved)
        ver_suffix = f" (taxo {ver})" if ver else ""
        return TaxoBackendInfo(
            mode="cli",
            version=ver,
            detail=f"CLI-Binary: {resolved}{ver_suffix}",
            binary_path=resolved,
            is_v02_capable=_is_v02_version(ver),
        )

    return TaxoBackendInfo(
        mode="none",
        version="",
        detail=(
            f"Nicht gefunden (weder Python-Modul `taxolang` noch `taxolang.exe`/`taxo.exe` "
            f"in `assets/bin/` oder `%APPDATA%\\{APP_NAME}\\bin\\`)."
        ),
        binary_path=None,
        is_v02_capable=False,
    )


def _use_native(*, force_cli: bool, binary_path: Path | None) -> bool:
    return (not force_cli) and (binary_path is None) and (_NATIVE_TAXOLANG is not None)


def _require_cli_binary(binary_path: Path | None) -> Path:
    exe = binary_path or resolve_taxolang_binary()
    if exe is None or not Path(exe).is_file():
        raise TaxoLangError(
            f"Kein TaxoLang-Backend gefunden (weder Python-Modul `taxolang` noch `taxolang.exe` / `taxo.exe` "
            f"in `assets/bin/` oder `%APPDATA%\\{APP_NAME}\\bin\\`)."
        )
    return Path(exe).resolve()


def _format_cli_error(exe: Path, raw_err: str, returncode: int, *, requires_v02: bool = False) -> str:
    msg = (raw_err or "").strip() or f"{exe.name} meldete Fehlercode {returncode}."
    lower = msg.lower()
    old_cli_indicators = (
        "unrecognized subcommand",
        "invalid value 'mermaid'",
        "invalid value 'json'",
        "unexpected argument",
        "is a directory",
        "zugriff verweigert",
        "access is denied",
    )
    if requires_v02 or any(ind in lower for ind in old_cli_indicators):
        ver = _probe_cli_version(exe)
        if ver and not _is_v02_version(ver):
            return (
                f"{msg}\n"
                f"Hinweis: Gefundenes Binary `{exe}` hat Version {ver}. "
                f"Für Ordner-, Listen-, Baum- und Prüf-Funktionen wird TaxoLang ≥ v0.2.0 benötigt."
            )
    return msg


def _run_cli(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 30,
    allowed_returncodes: tuple[int, ...] = (0,),
    requires_v02: bool = False,
) -> subprocess.CompletedProcess[str]:
    exe = Path(cmd[0])
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd and cwd.is_dir() else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_SUBPROCESS_FLAGS,
        )
    except FileNotFoundError as exc:
        raise TaxoLangError(f"TaxoLang-Programm nicht gefunden: {exe}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TaxoLangError(f"Zeitüberschreitung beim Ausführen von {exe.name}.") from exc

    if proc.returncode not in allowed_returncodes:
        raw_err = (proc.stderr or proc.stdout or "").strip()
        raise TaxoLangError(_format_cli_error(exe, raw_err, proc.returncode, requires_v02=requires_v02))
    return proc


def _run_cli_json(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 30,
    requires_v02: bool = False,
) -> Any:
    proc = _run_cli(cmd, cwd=cwd, timeout=timeout, requires_v02=requires_v02)
    raw = (proc.stdout or "").strip()
    if not raw:
        raise TaxoLangError(f"{Path(cmd[0]).name} lieferte keine JSON-Ausgabe.")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TaxoLangError(f"Ungültiges JSON von {Path(cmd[0]).name}: {exc}") from exc


def builtin_profiles(
    *,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> list[dict[str, str]]:
    """Liefert alle eingebetteten TaxoLang-Standardprofile (`key`, `description`)."""
    if _use_native(force_cli=force_cli, binary_path=binary_path):
        try:
            raw = _NATIVE_TAXOLANG.builtin_profiles()
            if isinstance(raw, list) and raw:
                return [
                    {"key": str(p.get("key", "")), "description": str(p.get("description", ""))}
                    for p in raw
                    if isinstance(p, dict) and p.get("key")
                ]
        except Exception:
            pass

    exe = binary_path or resolve_taxolang_binary()
    if exe is not None and Path(exe).is_file():
        try:
            proc = _run_cli([str(Path(exe).resolve()), "init", "--list"], timeout=10, requires_v02=True)
            entries: list[dict[str, str]] = []
            for line in (proc.stdout or "").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                parts = stripped.split(None, 1)
                key = parts[0].strip()
                desc = parts[1].strip() if len(parts) > 1 else key
                if key:
                    entries.append({"key": key, "description": desc})
            if entries:
                return entries
        except TaxoLangError:
            pass

    return [dict(item) for item in _DEFAULT_BUILTIN_PROFILES]


def get_builtin_profile(
    name: str,
    *,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> str:
    """Liefert den TOML-Quelltext eines eingebetteten Standardprofils (`biologie`, `warenkunde`, …)."""
    key = (name or "").strip().lower()
    if not key:
        raise TaxoLangError("Kein Profilname angegeben.")

    if _use_native(force_cli=force_cli, binary_path=binary_path):
        try:
            return str(_NATIVE_TAXOLANG.get_builtin_profile(key))
        except Exception as exc:
            raise TaxoLangError(str(exc)) from exc

    exe = _require_cli_binary(binary_path)
    proc = _run_cli([str(exe), "init", key], timeout=10, requires_v02=True)
    toml_text = proc.stdout or ""
    if not toml_text.strip():
        raise TaxoLangError(f"Eingebettetes Profil '{key}' lieferte keinen Inhalt.")
    return toml_text


@contextmanager
def resolve_profile_spec(
    profile_spec: str | Path | None,
    *,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> Iterator[Path | None]:
    """
    Löst eine Profilangabe in einen konkreten `.profile.toml`-Pfad (oder `None` für Auto-Kaskade) auf.

    Unterstützt:
    - `None` / `""` / `"auto"` → `None` (TaxoLang-5-Stufen-Kaskade)
    - `"builtin:<name>"` → schreibt das eingebettete Profil temporär als `.profile.toml` aus
    - Pfad (`Path` oder Dateipfad-String) → prüft Existenz und liefert aufgelösten Pfad
    """
    if profile_spec is None:
        yield None
        return

    if isinstance(profile_spec, Path):
        p = profile_spec.resolve()
        if not p.is_file():
            raise TaxoLangError(f"TaxoLang-Profil nicht gefunden: {p}")
        yield p
        return

    spec = str(profile_spec).strip()
    if not spec or spec.lower() == "auto":
        yield None
        return

    if spec.lower().startswith("builtin:"):
        prof_name = spec.split(":", 1)[1].strip()
        toml_text = get_builtin_profile(prof_name, force_cli=force_cli, binary_path=binary_path)
        normalized_toml = toml_text.replace("\r\n", "\n").replace("\r", "\n")
        with tempfile.TemporaryDirectory(prefix="taxo_profile_") as tmpdir:
            tmp_path = Path(tmpdir) / f"{prof_name}.profile.toml"
            tmp_path.write_text(normalized_toml, encoding="utf-8", newline="\n")
            yield tmp_path
        return

    p = Path(spec).resolve()
    if not p.is_file():
        raise TaxoLangError(f"TaxoLang-Profil nicht gefunden: {p}")
    yield p


def parse_file(
    path: Path,
    *,
    profile_spec: str | Path | None = None,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Parst eine einzelne `.taxo`-, `.taxo.list`- oder `.taxo.inv`-Datei."""
    src = Path(path).resolve()
    if not src.is_file():
        raise TaxoLangError(f"TaxoLang-Datei nicht gefunden: {src}")

    lower_name = src.name.lower()
    is_companion = lower_name.endswith((".list", ".inv"))

    with resolve_profile_spec(profile_spec, force_cli=force_cli, binary_path=binary_path) as prof_path:
        if _use_native(force_cli=force_cli, binary_path=binary_path):
            try:
                data = _NATIVE_TAXOLANG.parse_file(
                    str(src),
                    profile=str(prof_path) if prof_path is not None else None,
                )
            except Exception as exc:
                raise TaxoLangError(str(exc)) from exc
        else:
            exe = _require_cli_binary(binary_path)
            cmd = [str(exe), "parse", str(src), "--format", "json"]
            if prof_path is not None:
                cmd.extend(["--profile", str(prof_path)])
            data = _run_cli_json(cmd, cwd=src.parent, requires_v02=is_companion)

    if not isinstance(data, dict):
        raise TaxoLangError("TaxoLang lieferte kein JSON-Objekt.")
    return data


def parse_directory(
    path: Path,
    *,
    profile_spec: str | Path | None = None,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Parst einen Sammlungsordner rekursiv und liefert `{"profile": ..., "documents": [...]}`."""
    src = Path(path).resolve()
    if not src.is_dir():
        raise TaxoLangError(f"TaxoLang-Ordner nicht gefunden: {src}")

    with resolve_profile_spec(profile_spec, force_cli=force_cli, binary_path=binary_path) as prof_path:
        if _use_native(force_cli=force_cli, binary_path=binary_path):
            try:
                data = _NATIVE_TAXOLANG.parse_directory(
                    str(src),
                    profile=str(prof_path) if prof_path is not None else None,
                )
            except Exception as exc:
                raise TaxoLangError(str(exc)) from exc
        else:
            exe = _require_cli_binary(binary_path)
            cmd = [str(exe), "parse", str(src), "--format", "json"]
            if prof_path is not None:
                cmd.extend(["--profile", str(prof_path)])
            data = _run_cli_json(cmd, cwd=src, requires_v02=True)

    if not isinstance(data, dict) or not isinstance(data.get("documents"), list):
        raise TaxoLangError("TaxoLang-Ordnerexport lieferte kein gültiges Sammlungsobjekt.")
    return data


def build_tree(
    path: Path,
    *,
    profile_spec: str | Path | None = None,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Liefert den redundanzfreien Stammbaum-Graph (`roots`, `nodes`, `cycles`) eines Ordners."""
    src = Path(path).resolve()
    if not src.is_dir():
        raise TaxoLangError(f"TaxoLang-Ordner nicht gefunden: {src}")

    with resolve_profile_spec(profile_spec, force_cli=force_cli, binary_path=binary_path) as prof_path:
        if _use_native(force_cli=force_cli, binary_path=binary_path):
            try:
                data = _NATIVE_TAXOLANG.build_tree(
                    str(src),
                    profile=str(prof_path) if prof_path is not None else None,
                )
            except Exception as exc:
                raise TaxoLangError(str(exc)) from exc
        else:
            exe = _require_cli_binary(binary_path)
            cmd = [str(exe), "tree", str(src), "--format", "json"]
            if prof_path is not None:
                cmd.extend(["--profile", str(prof_path)])
            data = _run_cli_json(cmd, cwd=src, requires_v02=True)

    if not isinstance(data, dict) or "nodes" not in data:
        raise TaxoLangError("TaxoLang lieferte keinen gültigen Stammbaum-Graphen.")
    return data


def render_tree_mermaid(
    path: Path,
    *,
    profile_spec: str | Path | None = None,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> str:
    """Rendert den Stammbaum eines Ordners als Mermaid-Flussdiagramm (`flowchart TD`)."""
    src = Path(path).resolve()
    if not src.is_dir():
        raise TaxoLangError(f"TaxoLang-Ordner nicht gefunden: {src}")

    with resolve_profile_spec(profile_spec, force_cli=force_cli, binary_path=binary_path) as prof_path:
        if _use_native(force_cli=force_cli, binary_path=binary_path):
            try:
                return str(
                    _NATIVE_TAXOLANG.render_tree_mermaid(
                        str(src),
                        profile=str(prof_path) if prof_path is not None else None,
                    )
                ).strip()
            except Exception as exc:
                raise TaxoLangError(str(exc)) from exc

        exe = _require_cli_binary(binary_path)
        cmd = [str(exe), "tree", str(src), "--format", "mermaid"]
        if prof_path is not None:
            cmd.extend(["--profile", str(prof_path)])
        proc = _run_cli(cmd, cwd=src, requires_v02=True)
        return (proc.stdout or "").strip()


def _parse_cli_check_output(stdout: str, stderr: str) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    checked_files = 0
    profile_name: str | None = None

    combined = "\n".join(part for part in (stdout, stderr) if part).splitlines()
    for raw_line in combined:
        line = raw_line.strip()
        if not line:
            continue
        m_sum = _RE_CHECK_SUMMARY.match(line)
        if m_sum:
            checked_files = int(m_sum.group(1))
            if m_sum.group(2):
                profile_name = m_sum.group(2).strip()
            continue

        m_diag = _RE_CHECK_LINE.match(line)
        if m_diag:
            sev_key = m_diag.group(1)
            body = m_diag.group(2).strip()
            diag_path: str | None = None
            msg = body
            # Format aus taxo::check::Diagnostic Display: "<pfad>: <meldung>"
            # Unter Windows enthält der Pfad ggf. Laufwerksbuchstaben ("D:\..."), daher nach ".taxo" / ": " suchen
            idx = body.find(": ")
            if idx > 0:
                cand_path = body[:idx].strip()
                # Laufwerks-Doppelpunkt hat direkt danach "\" oder "/", nicht ": "
                if cand_path and ("\\" in cand_path or "/" in cand_path or "." in cand_path):
                    diag_path = cand_path
                    msg = body[idx + 2 :].strip()
            entry: dict[str, Any] = {
                "severity": _SEVERITY_MAP.get(sev_key, "warning"),
                "message": msg,
            }
            if diag_path is not None:
                entry["path"] = diag_path
            diagnostics.append(entry)

    result: dict[str, Any] = {
        "checked_files": checked_files,
        "diagnostics": diagnostics,
    }
    if profile_name:
        result["profile_name"] = profile_name
    return result


def check_directory(
    path: Path,
    *,
    profile_spec: str | Path | None = None,
    force_cli: bool = False,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Validiert einen Sammlungsordner inkl. `.taxo.list` und `.taxo.inv`."""
    src = Path(path).resolve()
    if not src.is_dir():
        raise TaxoLangError(f"TaxoLang-Ordner nicht gefunden: {src}")

    with resolve_profile_spec(profile_spec, force_cli=force_cli, binary_path=binary_path) as prof_path:
        if _use_native(force_cli=force_cli, binary_path=binary_path):
            try:
                report = _NATIVE_TAXOLANG.check_directory(
                    str(src),
                    profile=str(prof_path) if prof_path is not None else None,
                )
            except Exception as exc:
                raise TaxoLangError(str(exc)) from exc
            if not isinstance(report, dict):
                raise TaxoLangError("TaxoLang-Check lieferte kein gültiges Ergebnis.")
            return report

        exe = _require_cli_binary(binary_path)
        cmd = [str(exe), "check", str(src)]
        if prof_path is not None:
            cmd.extend(["--profile", str(prof_path)])
        proc = _run_cli(cmd, cwd=src, allowed_returncodes=(0, 1), requires_v02=True)
        return _parse_cli_check_output(proc.stdout or "", proc.stderr or "")
