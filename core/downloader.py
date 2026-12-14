"""
Zentraler, lizenzsauberer Ressourcen-Downloader für SchreibmaschinePY (Spec 012 / Issue #1).

- Reine Python-Standardbibliothek (urllib, hashlib, zipfile, xml, tempfile) — keine Fremdpakete.
- Lädt optionale, fremdlizenzierte Ressourcen auf ausdrücklichen Nutzerklick nach
  %APPDATA%\\SchreibmaschinePY\\ (bzw. relativ im Portable-Modus):
    * Hunspell-Wörterbücher (dicts/)
    * OpenThesaurus (dicts/openthesaurus.txt)
    * CSL-Zitierstile (csl/)
    * ECI-CMYK-Farbprofile für die Druckvorstufe (icc/)
- SHA-256-Integritätsprüfung für gepinnte Standard-Quellen (und optional für eigene Intranet-URLs),
  Inhaltsvalidierung gegen HTML-Fehlerseiten, Zip-Slip-Schutz und atomares Schreiben.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from core.settings import get_app_base_dir, get_user_data_dir

USER_AGENT = "SchreibmaschinePY/5.2 (+https://github.com/nonoma66-byte/Schreibmaschine)"
DEFAULT_TIMEOUT = 30
CHUNK_SIZE = 32 * 1024

# Gepinnte offizielle Commits für unveränderliche, SHA-256-verifizierbare Standard-Downloads
_LO_DICTS_SHA = "79195b017e6d70151337856c59e7d13d311d6630"
_CSL_STYLES_SHA = "14da41dfc0761649e4545f693421fdf42c33d153"


class DownloadError(RuntimeError):
    """Benutzerverständlicher Fehler bei Download, SHA-256-Prüfung oder Validierung."""


class DownloadCancelled(DownloadError):
    """Wird ausgelöst, wenn der Nutzer einen laufenden Download abbricht."""


@dataclass(frozen=True)
class ResourceFilePart:
    url_key: str
    target_filename: str
    default_url: str
    default_sha256: str = ""
    kind: str = "generic"  # "dic" | "aff" | "csl" | "zip_openthesaurus" | "zip_icc"


@dataclass(frozen=True)
class ResourceSpec:
    id: str
    category: str          # "dicts" | "openthesaurus" | "csl" | "icc"
    title: str
    description: str
    target_subdir: str     # "dicts" | "csl" | "icc"
    parts: tuple[ResourceFilePart, ...]
    check_files: tuple[str, ...] = ()
    license_hint: str = ""


@dataclass
class DownloadResult:
    ok: bool
    installed_files: list[Path] = field(default_factory=list)
    sha256_map: dict[str, str] = field(default_factory=dict)
    sha256_verified: bool = False
    message: str = ""


RESOURCE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("dicts", "Wörterbücher (Hunspell)"),
    ("openthesaurus", "OpenThesaurus (Synonyme)"),
    ("csl", "Zitierstile (CSL)"),
    ("icc", "Druck-Farbprofile (ECI-ICC)"),
)


RESOURCE_CATALOG: tuple[ResourceSpec, ...] = (
    # --- 1. Hunspell-Wörterbücher ---
    ResourceSpec(
        id="dict_de_DE",
        category="dicts",
        title="Deutsch (de_DE — frami)",
        description="Umfangreiches deutsches Hunspell-Wörterbuch aus LibreOffice (de_DE.dic + de_DE.aff).",
        target_subdir="dicts",
        parts=(
            ResourceFilePart(
                url_key="dict_de_DE_dic",
                target_filename="de_DE.dic",
                default_url=f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{_LO_DICTS_SHA}/de/de_DE_frami.dic",
                default_sha256="4ca3c958b0e5545910999bc246f668840bf8ede3df8e5e6790d05edd5a586c38",
                kind="dic",
            ),
            ResourceFilePart(
                url_key="dict_de_DE_aff",
                target_filename="de_DE.aff",
                default_url=f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{_LO_DICTS_SHA}/de/de_DE_frami.aff",
                default_sha256="646bf3333ac69c23e9d794533ee5241d6f755c359e8fe10a648f87613743d594",
                kind="aff",
            ),
        ),
        check_files=("de_DE.dic", "de_DE.aff"),
        license_hint="GPLv2/GPLv3/OASIS (LibreOffice Dictionaries)",
    ),
    ResourceSpec(
        id="dict_en_GB",
        category="dicts",
        title="Englisch (en_GB)",
        description="Britisches Englisch-Wörterbuch für Rechtschreibprüfung und {lang=en}-Passagen.",
        target_subdir="dicts",
        parts=(
            ResourceFilePart(
                url_key="dict_en_GB_dic",
                target_filename="en_GB.dic",
                default_url=f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{_LO_DICTS_SHA}/en/en_GB.dic",
                default_sha256="04e90f34f5263bf26780e9c4a442e9ad16584e227af49ddd1b3b21b01df5b29c",
                kind="dic",
            ),
            ResourceFilePart(
                url_key="dict_en_GB_aff",
                target_filename="en_GB.aff",
                default_url=f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{_LO_DICTS_SHA}/en/en_GB.aff",
                default_sha256="0fd6ed120ef28957847d98ba5149b117e27116cf81b5aa36208453f6755a36fd",
                kind="aff",
            ),
        ),
        check_files=("en_GB.dic", "en_GB.aff"),
        license_hint="LGPL (LibreOffice Dictionaries)",
    ),
    ResourceSpec(
        id="dict_fr_FR",
        category="dicts",
        title="Französisch (fr_FR)",
        description="Französisches Hunspell-Wörterbuch für {lang=fr}-Passagen und Zitate.",
        target_subdir="dicts",
        parts=(
            ResourceFilePart(
                url_key="dict_fr_FR_dic",
                target_filename="fr_FR.dic",
                default_url=f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{_LO_DICTS_SHA}/fr_FR/dictionaries/fr.dic",
                default_sha256="b78a868e31dd6e373b6c3217969afb898a9acde828a5e7ef97308da42218c88c",
                kind="dic",
            ),
            ResourceFilePart(
                url_key="dict_fr_FR_aff",
                target_filename="fr_FR.aff",
                default_url=f"https://raw.githubusercontent.com/LibreOffice/dictionaries/{_LO_DICTS_SHA}/fr_FR/dictionaries/fr.aff",
                default_sha256="c176610cd5dc4846806a65ddd029f422d87978bf58f224aa44222662a16a2de5",
                kind="aff",
            ),
        ),
        check_files=("fr_FR.dic", "fr_FR.aff"),
        license_hint="MPL 2.0 (Dicollecte / LibreOffice)",
    ),
    # --- 2. OpenThesaurus ---
    ResourceSpec(
        id="openthesaurus",
        category="openthesaurus",
        title="OpenThesaurus Deutsch (openthesaurus.txt)",
        description=(
            "Offline-Synonymwörterbuch von openthesaurus.de (täglich aktualisiertes ZIP-Archiv; "
            "wird per ZIP- & Text-Validierung geprüft, SHA-256 wird nach dem Laden angezeigt)."
        ),
        target_subdir="dicts",
        parts=(
            ResourceFilePart(
                url_key="openthesaurus_zip",
                target_filename="openthesaurus.txt",
                default_url="https://www.openthesaurus.de/export/OpenThesaurus-Textversion.zip",
                default_sha256="",  # Tägliches Roll-Archiv
                kind="zip_openthesaurus",
            ),
        ),
        check_files=("openthesaurus.txt",),
        license_hint="LGPL (openthesaurus.de)",
    ),
    # --- 3. CSL-Zitierstile ---
    ResourceSpec(
        id="csl_deutsche_sprache",
        category="csl",
        title="Deutsche Sprache (Autor-Jahr)",
        description="Deutschsprachiger geisteswissenschaftlicher Zitierstil (deutsche-sprache.csl).",
        target_subdir="csl",
        parts=(
            ResourceFilePart(
                url_key="csl_deutsche_sprache",
                target_filename="deutsche-sprache.csl",
                default_url=f"https://raw.githubusercontent.com/citation-style-language/styles/{_CSL_STYLES_SHA}/deutsche-sprache.csl",
                default_sha256="7bab09f88f2c0b0daea1ce211fb3c92885f4e240e17b78210f3ab0b4058bcc45",
                kind="csl",
            ),
        ),
        check_files=("deutsche-sprache.csl",),
        license_hint="CC-BY-SA 3.0 (CSL Project)",
    ),
    ResourceSpec(
        id="csl_rgk_dai",
        category="csl",
        title="RGK / Deutsches Archäologisches Institut",
        description="Römisch-Germanische Kommission des DAI — Autor-Datum (Geschichts-/Archäologie-Standard).",
        target_subdir="csl",
        parts=(
            ResourceFilePart(
                url_key="csl_rgk_dai",
                target_filename="deutsches-archaologisches-institut-romisch-germanische-kommission-author-date.csl",
                default_url=(
                    f"https://raw.githubusercontent.com/citation-style-language/styles/{_CSL_STYLES_SHA}/"
                    "deutsches-archaologisches-institut-romisch-germanische-kommission-author-date.csl"
                ),
                default_sha256="15ba0c1bf53eaa2f446c06c8664b107f216a43f185494e9357ce5c2ff1d297a9",
                kind="csl",
            ),
        ),
        check_files=("deutsches-archaologisches-institut-romisch-germanische-kommission-author-date.csl",),
        license_hint="CC-BY-SA 3.0 (CSL Project)",
    ),
    ResourceSpec(
        id="csl_apa",
        category="csl",
        title="APA (7. Auflage)",
        description="Internationaler Standardstil der American Psychological Association (apa.csl).",
        target_subdir="csl",
        parts=(
            ResourceFilePart(
                url_key="csl_apa",
                target_filename="apa.csl",
                default_url=f"https://raw.githubusercontent.com/citation-style-language/styles/{_CSL_STYLES_SHA}/apa.csl",
                default_sha256="3917def5fc951b104d64216c3373096042368b9704ba269ca83c14ebaba889fc",
                kind="csl",
            ),
        ),
        check_files=("apa.csl",),
        license_hint="CC-BY-SA 3.0 (CSL Project)",
    ),
    ResourceSpec(
        id="csl_chicago",
        category="csl",
        title="Chicago Manual of Style (Fußnoten & Literaturverzeichnis)",
        description="Klassischer Buch- und Geisteswissenschafts-Stil mit Fußnoten (chicago-notes-bibliography.csl).",
        target_subdir="csl",
        parts=(
            ResourceFilePart(
                url_key="csl_chicago",
                target_filename="chicago-notes-bibliography.csl",
                default_url=f"https://raw.githubusercontent.com/citation-style-language/styles/{_CSL_STYLES_SHA}/chicago-notes-bibliography.csl",
                default_sha256="4b6be4bceaf8f3c31b49331c9f9e38c977f666d6ab80e19a2ac8482c7511abeb",
                kind="csl",
            ),
        ),
        check_files=("chicago-notes-bibliography.csl",),
        license_hint="CC-BY-SA 3.0 (CSL Project)",
    ),
    # --- 4. ECI-ICC-Farbprofile für die Druckvorstufe (Spec 011) ---
    ResourceSpec(
        id="eci_offset_2009",
        category="icc",
        title="ECI Offset 2009 — ISO Coated v2 300 % (FOGRA39)",
        description=(
            "Das meistverlangte Druckprofil deutscher Online- & Buchdruckereien für Bilderdruck/Farbbücher "
            "(enthält ISOcoated_v2_300_eci.icc u. a., ~17 MB)."
        ),
        target_subdir="icc",
        parts=(
            ResourceFilePart(
                url_key="eci_offset_2009_zip",
                target_filename="ISOcoated_v2_300_eci.icc",
                default_url="https://www.eci.org/lib/exe/eci_offset_2009.zip",
                default_sha256="e4537702b825ef14c3eb930f68df0a73550220b832bdda4bd812dcf3fe966306",
                kind="zip_icc",
            ),
        ),
        check_files=("ISOcoated_v2_300_eci.icc",),
        license_hint="ECI Nutzungsbedingungen (eci.org)",
    ),
    ResourceSpec(
        id="eci_pso_uncoated_v3",
        category="icc",
        title="ECI PSO Uncoated v3 (FOGRA52 — Werkdruckpapier)",
        description="Aktuelles ECI-Standardprofil für ungestrichenes Buch- und Werkdruckpapier (~1,7 MB).",
        target_subdir="icc",
        parts=(
            ResourceFilePart(
                url_key="eci_pso_uncoated_v3_zip",
                target_filename="PSOuncoated_v3_FOGRA52.icc",
                default_url="https://www.eci.org/lib/exe/pso-uncoated_v3_fogra52.zip",
                default_sha256="644cabd621faa6f92c81f5596cd60f8360a7cb520b0061454c8d17e6b94cf08a",
                kind="zip_icc",
            ),
        ),
        check_files=("PSOuncoated_v3_FOGRA52.icc",),
        license_hint="ECI Nutzungsbedingungen (eci.org)",
    ),
    ResourceSpec(
        id="eci_pso_coated_v3",
        category="icc",
        title="ECI PSO Coated v3 (FOGRA51 — moderner Bilderdruck)",
        description="Aktuelles ECI-Standardprofil nach ISO 12647-2:2013 für gestrichenes Bilderdruckpapier (~1,8 MB).",
        target_subdir="icc",
        parts=(
            ResourceFilePart(
                url_key="eci_pso_coated_v3_zip",
                target_filename="PSOcoated_v3.icc",
                default_url="https://www.eci.org/lib/exe/pso-coated_v3.zip",
                default_sha256="5c8ed32d40949c2e8b84a03642ca7aadc4e3f153237cf439d3cdddffffd4ed95",
                kind="zip_icc",
            ),
        ),
        check_files=("PSOcoated_v3.icc",),
        license_hint="ECI Nutzungsbedingungen (eci.org)",
    ),
)

DEFAULT_RESOURCE_URLS: dict[str, str] = {
    part.url_key: part.default_url
    for spec in RESOURCE_CATALOG
    for part in spec.parts
}

DEFAULT_RESOURCE_SHA256: dict[str, str] = {
    part.url_key: part.default_sha256
    for spec in RESOURCE_CATALOG
    for part in spec.parts
    if part.default_sha256
}


def get_resource_by_id(resource_id: str) -> ResourceSpec | None:
    for spec in RESOURCE_CATALOG:
        if spec.id == resource_id:
            return spec
    return None


def get_resource_target_dir(subdir: str, user_data_dir: Path | None = None) -> Path:
    base = Path(user_data_dir) if user_data_dir is not None else get_user_data_dir()
    target = base / subdir
    target.mkdir(parents=True, exist_ok=True)
    return target


def is_resource_installed(spec: ResourceSpec, user_data_dir: Path | None = None) -> bool:
    """Prüft, ob die Ressource im Benutzerverzeichnis (oder im lokalen assets/-Ordner) vorhanden ist."""
    if not spec.check_files:
        return False
    u_base = Path(user_data_dir) if user_data_dir is not None else get_user_data_dir()
    search_dirs = [u_base / spec.target_subdir]
    if user_data_dir is None:
        search_dirs.append(get_app_base_dir() / "assets" / spec.target_subdir)

    for fname in spec.check_files:
        if not any((d / fname).is_file() for d in search_dirs):
            return False
    return True


def normalize_sha256(value: str) -> str:
    clean = re.sub(r"\s+", "", str(value or "")).lower()
    if not clean:
        return ""
    if not re.fullmatch(r"[0-9a-f]{64}", clean):
        raise DownloadError(
            "Ungültige SHA-256-Prüfsumme (erwartet werden genau 64 Hexadezimalzeichen 0–9, a–f)."
        )
    return clean


def verify_sha256_bytes(data: bytes, expected_sha256: str) -> tuple[bool, str]:
    actual = hashlib.sha256(data).hexdigest().lower()
    exp = normalize_sha256(expected_sha256) if expected_sha256.strip() else ""
    if not exp:
        return True, actual
    return hmac.compare_digest(actual, exp), actual


def resolve_part_url_and_sha256(
    part: ResourceFilePart,
    custom_urls: dict[str, str] | None = None,
    custom_hashes: dict[str, str] | None = None,
) -> tuple[str, str]:
    """
    Liefert (effektive_url, effektive_expected_sha256).
    - Bei unveränderter Standard-URL bleibt die gepinnte Standard-SHA-256 zwingend aktiv.
    - Bei geänderter Benutzer-URL (z. B. Intranet-Spiegel) gilt ein optionaler Benutzer-Hash;
      ist keiner eingetragen, wird der alte Standard-Hash nicht fälschlich erzwungen.
    """
    c_urls = custom_urls or {}
    c_hashes = custom_hashes or {}
    raw_url = str(c_urls.get(part.url_key) or "").strip()
    url = raw_url or part.default_url
    raw_hash = str(c_hashes.get(part.url_key) or "").strip()

    if raw_hash:
        return url, normalize_sha256(raw_hash)
    if url == part.default_url:
        return url, part.default_sha256.lower()
    return url, ""


def _looks_like_html(data: bytes) -> bool:
    head = data[:512].lstrip().lower()
    return head.startswith(b"<!doctype html") or head.startswith(b"<html") or b"<body" in head[:256]


def validate_resource_bytes(kind: str, data: bytes, filename: str = "") -> None:
    """Prüft heruntergeladene Bytes gegen offensichtliche Fehlerseiten oder beschädigte Strukturen."""
    if not data:
        raise DownloadError(f"Heruntergeladene Datei „{filename}“ ist leer.")

    if kind == "csl":
        if _looks_like_html(data):
            raise DownloadError(
                f"Die URL für „{filename}“ hat eine HTML-Webseite statt einer CSL-XML-Datei geliefert."
            )
        try:
            root = ET.fromstring(data)
        except ET.ParseError as exc:
            raise DownloadError(f"„{filename}“ ist kein gültiges CSL-XML ({exc}).") from exc
        tag = root.tag.lower()
        if not (tag == "style" or tag.endswith("}style")):
            raise DownloadError(f"„{filename}“ enthält kein CSL-<style>-Wurzelelement.")
        return

    if kind in ("dic", "aff"):
        if _looks_like_html(data):
            raise DownloadError(
                f"Die URL für „{filename}“ hat eine HTML-Webseite statt einer Hunspell-Datei geliefert."
            )
        if len(data) < 32:
            raise DownloadError(f"Hunspell-Datei „{filename}“ ist ungewöhnlich klein ({len(data)} Bytes).")
        return

    if kind == "icc":
        if len(data) < 132 or data[36:40] != b"acsp":
            raise DownloadError(f"„{filename}“ ist keine gültige ICC-Datei (Signatur 'acsp' fehlt).")
        if data[16:20].decode("ascii", errors="ignore").strip().upper() != "CMYK":
            raise DownloadError(f"„{filename}“ ist kein CMYK-ICC-Profil.")
        return

    if kind == "openthesaurus_txt":
        if _looks_like_html(data):
            raise DownloadError("OpenThesaurus-Datei enthält HTML statt einer Synonym-Textliste.")
        if len(data) < 256 or b";" not in data[:4096]:
            raise DownloadError("OpenThesaurus-Datei hat nicht das erwartete Textformat (Semikolon-Listen).")
        return

    if kind in ("zip_openthesaurus", "zip_icc"):
        if _looks_like_html(data) or data[:2] != b"PK":
            raise DownloadError(
                f"Die URL für „{filename}“ hat kein gültiges ZIP-Archiv geliefert (evtl. HTML-Fehlerseite)."
            )


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.smpy_tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def download_url_bytes(
    url: str,
    *,
    expected_sha256: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    progress_cb: Callable[[int, int], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[bytes, str, bool]:
    """
    Lädt eine HTTP(S)-URL im Stream, prüft Abbruch & optionale SHA-256-Prüfsumme.
    Liefert (bytes, actual_sha256_hex, sha256_was_verified).
    """
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise DownloadError(f"Ungültige Download-URL (nur http:// und https:// erlaubt): {url}")

    exp_hash = normalize_sha256(expected_sha256) if expected_sha256.strip() else ""
    req = urllib.request.Request(url.strip(), headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            buf = bytearray()
            hasher = hashlib.sha256()
            received = 0
            if progress_cb is not None:
                progress_cb(0, total)
            while True:
                if cancel_check is not None and cancel_check():
                    raise DownloadCancelled("Download wurde abgebrochen.")
                chunk = resp.read(CHUNK_SIZE)
                if not chunk:
                    break
                buf.extend(chunk)
                hasher.update(chunk)
                received += len(chunk)
                if progress_cb is not None:
                    progress_cb(received, total)
    except DownloadCancelled:
        raise
    except urllib.error.HTTPError as exc:
        raise DownloadError(
            f"Server meldet HTTP {exc.code} ({exc.reason}) für:\n{url}\n\n"
            "Hinweis: Falls sich der Link geändert hat, kannst du die URL direkt im Dialog anpassen."
        ) from exc
    except urllib.error.URLError as exc:
        raise DownloadError(
            f"Verbindung fehlgeschlagen ({exc.reason}) für:\n{url}\n\n"
            "Bitte Internetverbindung/Proxy prüfen oder die Datei manuell importieren."
        ) from exc
    except TimeoutError as exc:
        raise DownloadError(f"Zeitüberschreitung beim Laden von:\n{url}") from exc
    except OSError as exc:
        raise DownloadError(f"Netzwerkfehler beim Laden von {url}: {exc}") from exc

    data = bytes(buf)
    actual_sha = hasher.hexdigest().lower()

    if exp_hash:
        if not hmac.compare_digest(actual_sha, exp_hash):
            raise DownloadError(
                "Sicherheitsabbruch: SHA-256-Prüfsumme stimmt nicht überein!\n\n"
                f"URL:      {url}\n"
                f"Erwartet: {exp_hash}\n"
                f"Erhalten: {actual_sha}\n\n"
                "Die Datei wurde aus Sicherheitsgründen verworfen."
            )
        return data, actual_sha, True

    return data, actual_sha, False


def _extract_openthesaurus_zip(zip_bytes: bytes, target_dir: Path) -> Path:
    import io

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        candidates = [
            info
            for info in zf.infolist()
            if not info.is_dir() and Path(info.filename).name.lower() == "openthesaurus.txt"
        ]
        if not candidates:
            # Fallback: größte .txt-Datei im Archiv (ohne Lizenz/Readme)
            candidates = sorted(
                (
                    info
                    for info in zf.infolist()
                    if not info.is_dir()
                    and Path(info.filename).suffix.lower() == ".txt"
                    and "license" not in Path(info.filename).name.lower()
                    and "readme" not in Path(info.filename).name.lower()
                ),
                key=lambda i: i.file_size,
                reverse=True,
            )
        if not candidates:
            raise DownloadError("Im OpenThesaurus-ZIP wurde keine openthesaurus.txt gefunden.")
        txt_bytes = zf.read(candidates[0])
        validate_resource_bytes("openthesaurus_txt", txt_bytes, "openthesaurus.txt")
        dst = (target_dir / "openthesaurus.txt").resolve()
        if target_dir.resolve() not in dst.parents:
            raise DownloadError("Ungültiger Zielpfad (Zip-Slip-Schutz).")
        _atomic_write_bytes(dst, txt_bytes)
        return dst


def _extract_icc_zip(zip_bytes: bytes, target_dir: Path) -> list[Path]:
    import io

    installed: list[Path] = []
    target_resolved = target_dir.resolve()
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = Path(info.filename).name
            if not raw_name or raw_name.startswith(".") or raw_name.startswith("__"):
                continue
            if Path(raw_name).suffix.lower() not in (".icc", ".icm"):
                continue
            safe_name = re.sub(r'[<>:"/\\|?*]+', "_", raw_name).strip()
            if not safe_name or safe_name in (".", ".."):
                continue
            payload = zf.read(info)
            try:
                validate_resource_bytes("icc", payload, safe_name)
            except DownloadError:
                continue
            dst = (target_dir / safe_name).resolve()
            if target_resolved not in dst.parents:
                continue
            _atomic_write_bytes(dst, payload)
            installed.append(dst)

    if not installed:
        raise DownloadError("Im heruntergeladenen ZIP-Archiv wurden keine gültigen CMYK-ICC-Profile gefunden.")
    return installed


def download_resource(
    spec: ResourceSpec,
    *,
    user_data_dir: Path | None = None,
    custom_urls: dict[str, str] | None = None,
    custom_hashes: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> DownloadResult:
    """
    Lädt alle Teile einer ResourceSpec herunter, prüft SHA-256 & Inhalt, entpackt sicher
    und schreibt atomar ins Zielverzeichnis (%APPDATA%\\SchreibmaschinePY\\<subdir>).
    """
    target_dir = get_resource_target_dir(spec.target_subdir, user_data_dir=user_data_dir)
    downloaded_parts: list[tuple[ResourceFilePart, bytes, str, bool]] = []

    n_parts = len(spec.parts)
    for idx, part in enumerate(spec.parts, start=1):
        url, exp_sha = resolve_part_url_and_sha256(part, custom_urls, custom_hashes)
        status_label = f"Lade {part.target_filename} ({idx}/{n_parts})…"

        def _cb(rec: int, tot: int, lbl: str = status_label) -> None:
            if progress_cb is not None:
                progress_cb(rec, tot, lbl)

        data, actual_sha, verified = download_url_bytes(
            url,
            expected_sha256=exp_sha,
            timeout=timeout,
            progress_cb=_cb,
            cancel_check=cancel_check,
        )
        validate_resource_bytes(part.kind, data, part.target_filename)
        downloaded_parts.append((part, data, actual_sha, verified))

    # Erst nach erfolgreichem Download + Hash-/Inhaltsprüfung ALLER Teile schreiben (atomar)
    installed: list[Path] = []
    sha_map: dict[str, str] = {}
    all_verified = bool(downloaded_parts) and all(v for _p, _d, _h, v in downloaded_parts)

    for part, data, actual_sha, _verified in downloaded_parts:
        sha_map[part.url_key] = actual_sha
        if part.kind == "zip_openthesaurus":
            installed.append(_extract_openthesaurus_zip(data, target_dir))
        elif part.kind == "zip_icc":
            installed.extend(_extract_icc_zip(data, target_dir))
        else:
            dst = (target_dir / part.target_filename).resolve()
            if target_dir.resolve() not in dst.parents:
                raise DownloadError("Ungültiger Zielpfad.")
            _atomic_write_bytes(dst, data)
            installed.append(dst)

    sha_note = "SHA-256 geprüft ✓" if all_verified else "Inhalt geprüft (kein statischer Hash hinterlegt)"
    msg = f"{spec.title} erfolgreich installiert ({len(installed)} Datei(en), {sha_note})."
    return DownloadResult(
        ok=True,
        installed_files=installed,
        sha256_map=sha_map,
        sha256_verified=all_verified,
        message=msg,
    )


def download_custom_csl(
    url: str,
    *,
    filename: str = "",
    expected_sha256: str = "",
    user_data_dir: Path | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> DownloadResult:
    """Lädt eine beliebige .csl-Direkt-URL ins Benutzer-CSL-Verzeichnis (inkl. XML- & optionalem SHA-256-Check)."""
    clean_url = str(url or "").strip()
    if not clean_url:
        raise DownloadError("Bitte eine gültige .csl-URL angeben.")

    fname = str(filename or "").strip()
    if not fname:
        parsed = urllib.parse.urlparse(clean_url)
        fname = Path(urllib.parse.unquote(parsed.path)).name or "custom_style.csl"
    fname = re.sub(r'[<>:"/\\|?*]+', "_", fname).strip()
    if not fname.lower().endswith(".csl"):
        fname += ".csl"

    def _cb(rec: int, tot: int) -> None:
        if progress_cb is not None:
            progress_cb(rec, tot, f"Lade {fname}…")

    data, actual_sha, verified = download_url_bytes(
        clean_url,
        expected_sha256=expected_sha256,
        timeout=timeout,
        progress_cb=_cb,
        cancel_check=cancel_check,
    )
    validate_resource_bytes("csl", data, fname)

    target_dir = get_resource_target_dir("csl", user_data_dir=user_data_dir)
    dst = (target_dir / fname).resolve()
    if target_dir.resolve() not in dst.parents:
        raise DownloadError("Ungültiger Zielpfad.")
    _atomic_write_bytes(dst, data)

    sha_note = "SHA-256 geprüft ✓" if verified else f"SHA-256: {actual_sha[:16]}…"
    return DownloadResult(
        ok=True,
        installed_files=[dst],
        sha256_map={fname: actual_sha},
        sha256_verified=verified,
        message=f"CSL-Stil „{dst.name}“ gespeichert ({sha_note}).",
    )
