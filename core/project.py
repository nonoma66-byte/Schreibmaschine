from __future__ import annotations

import shutil
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from core.document import DjotDocument
from core.settings import (
    DEFAULT_EXPORT_DEFAULTS,
    AppSettings,
    normalize_export_defaults,
)

DJPR_SUFFIX = ".djpr"
DJPR_FORMAT = "schreibmaschine-project"
DJPR_SCHEMA_VERSION = 1

_ZIP_EXCLUDED_DIRS = frozenset({
    ".snapshots",
    "__pycache__",
    ".git",
    ".snap",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
})
_ZIP_EXCLUDED_SUFFIXES = frozenset({".tmp", ".bak", ".pyc", ".pyo", ".swp"})
_ZIP_EXCLUDED_FILES = frozenset({"thumbs.db", ".ds_store", "desktop.ini"})


class ProjectArchiveError(RuntimeError):
    """Wird geworfen, wenn ein Projekt-ZIP nicht sicher exportiert oder importiert werden kann."""


def _slugify_project_name(name: str, fallback: str = "projekt") -> str:
    """Erzeugt einen dateisystemsicheren Dateinamen (ohne Endung) aus dem Projekttitel."""
    cleaned = "".join(
        c if (c.isalnum() or c in ("-", "_")) else ("_" if c.isspace() else "")
        for c in (name or "").strip()
    )
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    cleaned = cleaned.strip("._- ")
    return cleaned or fallback


def resolve_project_root(path: Path | str) -> tuple[Path, Path]:
    """
    Löst einen Projektordner, eine .djpr-Manifestdatei oder eine projekt.yaml
    zu `(project_root, config_path)` auf.
    """
    target = Path(path).expanduser()
    if target.is_file():
        suffix = target.suffix.lower()
        if suffix == DJPR_SUFFIX:
            manifest_rel = "projekt.yaml"
            try:
                parsed = yaml.safe_load(target.read_text(encoding="utf-8"))
                if isinstance(parsed, dict) and parsed.get("manifest"):
                    manifest_rel = str(parsed["manifest"]).strip() or "projekt.yaml"
            except (OSError, yaml.YAMLError):
                pass
            base_dir = target.parent.resolve()
            manifest_path = (base_dir / manifest_rel).resolve()
            if not manifest_path.is_relative_to(base_dir):
                raise ValueError(
                    f"Ungültiger Manifest-Pfad in {target.name}: '{manifest_rel}' liegt außerhalb des Projektordners."
                )
            return manifest_path.parent, manifest_path
        if target.name.lower() == "projekt.yaml":
            resolved = target.resolve()
            return resolved.parent, resolved
        raise ValueError(f"Nicht unterstützte Projektdatei: {target.name}")

    root = target.resolve() if target.exists() else target
    return root, root / "projekt.yaml"


@dataclass
class BookProject:
    """Verwaltet einen Buchprojekt-Ordner inkl. projekt.yaml, .djpr-Manifest, Reihenfolge und Snapshots."""

    root: Path
    title: str = "Neues Buchprojekt"
    author: str = ""
    typography_profile: str = "deutsch"
    autosave_seconds: int = 30
    max_snapshots: int = 3  # Rotierender Puffer (2–10)
    theme: str = ""         # Leer = globales Standard-Theme nutzen
    export_defaults: dict[str, Any] = field(default_factory=dict)  # Nur gesetzte Überschreibungen
    chapters: list[str] = field(default_factory=list)  # Relative Pfade in manuskript/
    notes: list[str] = field(default_factory=list)     # Relative Pfade in notizen/

    @property
    def root_dir(self) -> Path:
        return self.root

    @property
    def config_path(self) -> Path:
        return self.root / "projekt.yaml"

    @property
    def djpr_path(self) -> Path:
        """Liefert die vorhandene .djpr-Datei oder den Standardpfad für das Projektmanifest."""
        existing = sorted(self.root.glob(f"*{DJPR_SUFFIX}"))
        if existing:
            return existing[0]
        slug = _slugify_project_name(self.title, fallback=self.root.name or "projekt")
        return self.root / f"{slug}{DJPR_SUFFIX}"

    @property
    def manuscript_dir(self) -> Path:
        return self.root / "manuskript"

    @property
    def notes_dir(self) -> Path:
        return self.root / "notizen"

    @property
    def snapshots_dir(self) -> Path:
        return self.root / ".snapshots"

    def write_djpr_manifest(self, filename: str | None = None) -> Path:
        """Schreibt das menschenlesbare .djpr-Projektmanifest im Projekt-Hauptordner."""
        if filename:
            clean = Path(filename).name
            if not clean.lower().endswith(DJPR_SUFFIX):
                clean += DJPR_SUFFIX
            target = self.root / clean
        else:
            target = self.djpr_path

        manifest_data = {
            "format": DJPR_FORMAT,
            "schema_version": DJPR_SCHEMA_VERSION,
            "manifest": self.config_path.name,
            "title": self.title,
        }
        target.write_text(
            yaml.safe_dump(manifest_data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        return target

    @classmethod
    def create(cls, root: Path, title: str, author: str = "") -> BookProject:
        """Legt ein neues, sauberes Buchprojekt mit erstem Kapitel, Notizdatei und .djpr-Manifest an."""
        root.mkdir(parents=True, exist_ok=True)
        project = cls(root=root, title=title, author=author)
        project.manuscript_dir.mkdir(exist_ok=True)
        project.notes_dir.mkdir(exist_ok=True)
        project.snapshots_dir.mkdir(exist_ok=True)

        # Erstes Beispielkapitel
        first_chapter = project.manuscript_dir / "01_kapitel_eins.dj"
        if not first_chapter.exists():
            doc = DjotDocument(
                path=first_chapter,
                metadata={"titel": "Kapitel 1", "status": "entwurf", "tags": ["anfang"]},
                body="# Kapitel 1\n\nHier beginnt deine Geschichte.\n",
            )
            doc.save()
        project.chapters = ["01_kapitel_eins.dj"]

        # Erste Notizdatei
        first_note = project.notes_dir / "figuren.dj"
        if not first_note.exists():
            note_doc = DjotDocument(
                path=first_note,
                metadata={"titel": "Figuren", "tags": ["recherche"]},
                body="# Figuren\n\n: Hauptfigur\n\n  Kurze Beschreibung.\n",
            )
            note_doc.save()
        project.notes = ["figuren.dj"]

        project.save_config()
        project.write_djpr_manifest()
        return project

    @classmethod
    def load(cls, root: Path | str) -> BookProject:
        """Öffnet ein bestehendes Buchprojekt (Ordner oder .djpr-Datei) und gleicht Dateien ab."""
        resolved_root, config_path = resolve_project_root(root)
        if not resolved_root.exists() or not resolved_root.is_dir():
            raise FileNotFoundError(f"Projektordner nicht gefunden: {resolved_root}")

        data: dict[str, Any] = {}
        if config_path.exists():
            parsed = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                data = parsed

        raw_export_defaults = normalize_export_defaults(
            data.get("export_defaults") if isinstance(data.get("export_defaults"), dict) else None,
            partial=True,
        )
        # Rückwärtskompatibilität: ältere projekt.yaml speichern csl_style unter settings.csl_style
        if "csl_style" not in raw_export_defaults and isinstance(data.get("settings"), dict):
            legacy_csl = str(data["settings"].get("csl_style") or "").strip()
            if legacy_csl:
                raw_export_defaults["csl_style"] = legacy_csl

        project = cls(
            root=resolved_root,
            title=str(data.get("titel") or resolved_root.name),
            author=str(data.get("autor") or ""),
            typography_profile=str(data.get("typografie", {}).get("profil", "deutsch")),
            autosave_seconds=int(data.get("autosave_sekunden", 30)),
            max_snapshots=max(2, min(10, int(data.get("max_snapshots", 3)))),
            theme=str(data.get("theme") or "").strip(),
            export_defaults=raw_export_defaults,
            chapters=list(data.get("kapitel", [])),
            notes=list(data.get("notizen", [])),
        )
        project.manuscript_dir.mkdir(exist_ok=True)
        project.notes_dir.mkdir(exist_ok=True)
        project.snapshots_dir.mkdir(exist_ok=True)
        project.sync_files()
        return project

    def save_config(self) -> None:
        """Speichert die projekt.yaml und erhält dabei bestehende Zusatzblöcke (z. B. settings, plugins)."""
        existing: dict[str, Any] = {}
        if self.config_path.exists():
            try:
                parsed = yaml.safe_load(self.config_path.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    existing = dict(parsed)
            except (OSError, yaml.YAMLError):
                existing = {}

        data: dict[str, Any] = {
            "titel": self.title,
            "autor": self.author,
            "typografie": {"profil": self.typography_profile},
            "autosave_sekunden": self.autosave_seconds,
            "max_snapshots": self.max_snapshots,
            "theme": (self.theme or "").strip(),
            "export_defaults": normalize_export_defaults(self.export_defaults, partial=True),
            "kapitel": self.chapters,
            "notizen": self.notes,
        }
        for key, val in existing.items():
            if key not in data:
                data[key] = val

        self.config_path.write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

    def sync_files(self) -> None:
        """Entfernt gelöschte Dateien aus der Liste und nimmt neue .dj-Dateien automatisch auf."""
        existing_chapters = sorted(p.name for p in self.manuscript_dir.glob("*.dj"))
        self.chapters = [c for c in self.chapters if c in existing_chapters]
        for name in existing_chapters:
            if name not in self.chapters:
                self.chapters.append(name)

        existing_notes = sorted(p.name for p in self.notes_dir.glob("*.dj"))
        self.notes = [n for n in self.notes if n in existing_notes]
        for name in existing_notes:
            if name not in self.notes:
                self.notes.append(name)

    def add_file(self, filename: str, is_note: bool = False, title: str | None = None) -> Path:
        """Legt eine neue Kapitel- oder Notizdatei an und trägt sie in projekt.yaml ein."""
        clean_name = filename.strip()
        if not clean_name.endswith(".dj"):
            clean_name += ".dj"

        target_dir = self.notes_dir if is_note else self.manuscript_dir
        path = target_dir / clean_name
        if not path.exists():
            doc_title = title or path.stem.replace("_", " ").title()
            doc = DjotDocument(
                path=path,
                metadata={"titel": doc_title, "status": "entwurf"},
                body=f"# {doc_title}\n\n",
            )
            doc.save()

        target_list = self.notes if is_note else self.chapters
        if clean_name not in target_list:
            target_list.append(clean_name)
        self.save_config()
        return path

    def get_all_document_paths(self) -> list[Path]:
        return [self.manuscript_dir / c for c in self.chapters] + [
            self.notes_dir / n for n in self.notes
        ]

    def get_all_tags(self) -> list[str]:
        """Sammelt alle im Projekt verwendeten Tags alphabetisch."""
        tags: set[str] = set()
        for path in self.get_all_document_paths():
            if path.exists():
                tags.update(DjotDocument.load(path).tags)
        return sorted(tags, key=str.lower)

    # --- Rotierende Snapshots & Meilensteine ---

    def create_snapshot(self, file_path: Path, milestone_label: str | None = None) -> Path | None:
        """
        Erstellt eine Sicherungskopie im .snapshots/-Ordner.
        - Ohne milestone_label: rotierender automatischer Puffer (max_snapshots Stück pro Datei).
        - Mit milestone_label: dauerhafter Meilenstein (wird nicht automatisch gelöscht).
        """
        if not file_path.exists():
            return None

        self.snapshots_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = file_path.stem

        if milestone_label:
            safe_label = "".join(c if c.isalnum() or c in "-_" else "_" for c in milestone_label)
            snap_name = f"{stem}__MEILENSTEIN_{stamp}_{safe_label}.dj"
            dest = self.snapshots_dir / snap_name
            shutil.copy2(file_path, dest)
            return dest

        snap_name = f"{stem}__auto_{stamp}.dj"
        dest = self.snapshots_dir / snap_name
        shutil.copy2(file_path, dest)

        # Alte automatische Snapshots dieser Datei aufräumen
        auto_snaps = sorted(self.snapshots_dir.glob(f"{stem}__auto_*.dj"))
        while len(auto_snaps) > self.max_snapshots:
            oldest = auto_snaps.pop(0)
            oldest.unlink(missing_ok=True)

        return dest


def resolve_export_defaults(
    settings: AppSettings | None,
    project: BookProject | None = None,
) -> dict[str, Any]:
    """
    Führt die zweistufigen Export-Defaults zusammen:
    Grundwerte < Globale Defaults (settings.json) < Projekt-Defaults (projekt.yaml).
    Gibt immer ein vollständiges, validiertes Dictionary zurück.
    """
    resolved = dict(DEFAULT_EXPORT_DEFAULTS)
    if settings is not None:
        resolved.update(normalize_export_defaults(getattr(settings, "export_defaults", None), partial=False))
    if project is not None:
        proj_overrides = normalize_export_defaults(getattr(project, "export_defaults", None), partial=True)
        resolved.update(proj_overrides)
    return resolved


def _is_zip_excluded(rel_path: Path) -> bool:
    """Prüft, ob ein relativer Projektpfad beim ZIP-Export ausgelassen werden soll."""
    for part in rel_path.parts[:-1]:
        if part.lower() in _ZIP_EXCLUDED_DIRS:
            return True
    name_low = rel_path.name.lower()
    if name_low in _ZIP_EXCLUDED_FILES:
        return True
    if name_low.startswith("~$"):
        return True
    return rel_path.suffix.lower() in _ZIP_EXCLUDED_SUFFIXES


def export_project_zip(project: BookProject, zip_path: Path | str) -> Path:
    """
    Packt alle relevanten Projektdateien portabel in ein .zip-Archiv.
    Schließt .snapshots/, Caches und temporäre Dateien zuverlässig aus.
    """
    project_root = project.root.resolve()
    if not project_root.is_dir():
        raise ProjectArchiveError(f"Projektordner nicht gefunden: {project_root}")

    # Sicherstellen, dass ein aktuelles .djpr-Manifest mit im Export liegt
    if not any(project_root.glob(f"*{DJPR_SUFFIX}")):
        project.write_djpr_manifest()

    target_zip = Path(zip_path).expanduser()
    if target_zip.suffix.lower() != ".zip":
        target_zip = target_zip.with_suffix(".zip")
    target_zip.parent.mkdir(parents=True, exist_ok=True)
    target_zip_resolved = target_zip.resolve()

    with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(project_root.rglob("*")):
            if not file_path.is_file():
                continue
            try:
                if file_path.resolve() == target_zip_resolved:
                    continue
            except OSError:
                continue
            rel = file_path.relative_to(project_root)
            if _is_zip_excluded(rel):
                continue
            zf.write(file_path, arcname=rel.as_posix())

    return target_zip


def _validate_zip_member(info: zipfile.ZipInfo, dest_root: Path) -> Path | None:
    """Validiert einen ZIP-Eintrag streng gegen Zip-Slip, absolute Pfade und Symlinks."""
    raw_name = info.filename.replace("\\", "/")
    if not raw_name or raw_name.startswith("/"):
        raise ProjectArchiveError(f"Unsicherer Archivpfad (absolut): {info.filename!r}")

    # Unix-Symlinks (S_IFLNK = 0o120000) strikt ablehnen
    unix_mode = (info.external_attr >> 16) & 0o170000
    if unix_mode == 0o120000:
        raise ProjectArchiveError(f"Symlinks im Projekt-Archiv sind nicht erlaubt: {info.filename!r}")

    posix_path = PurePosixPath(raw_name)
    parts = [p for p in posix_path.parts if p not in ("", ".")]
    if not parts:
        return None
    if any(p == ".." or ":" in p for p in parts):
        raise ProjectArchiveError(f"Unsicherer Archivpfad (Zip-Slip erkannt): {info.filename!r}")

    target = (dest_root / Path(*parts)).resolve()
    if not target.is_relative_to(dest_root):
        raise ProjectArchiveError(f"Archivpfad verlässt den Zielordner: {info.filename!r}")
    return target


def import_project_zip(
    zip_path: Path | str,
    target_dir: Path | str,
    *,
    allow_overwrite: bool = False,
) -> Path:
    """
    Entpackt ein exportiertes Projekt-ZIP sicher in `target_dir` (mit Zip-Slip- und Konfliktprüfung)
    und liefert den aufgelösten Projekt-Hauptordner zurück.
    """
    src_zip = Path(zip_path).expanduser()
    if not src_zip.is_file():
        raise ProjectArchiveError(f"ZIP-Datei nicht gefunden: {src_zip}")

    dest_dir = Path(target_dir).expanduser()
    dest_root = dest_dir.resolve()

    try:
        zf_ctx = zipfile.ZipFile(src_zip, "r")
    except zipfile.BadZipFile as exc:
        raise ProjectArchiveError(f"Ungültige oder beschädigte ZIP-Datei: {src_zip.name}") from exc

    with zf_ctx as zf:
        infos = zf.infolist()
        if not infos:
            raise ProjectArchiveError("Das ZIP-Archiv ist leer.")

        planned_files: list[tuple[zipfile.ZipInfo, Path]] = []
        planned_dirs: list[Path] = []
        manifest_candidates: list[Path] = []

        # 1. Vollständige Vorab-Prüfung aller Einträge (vor dem ersten Schreibzugriff!)
        for info in infos:
            resolved_target = _validate_zip_member(info, dest_root)
            if resolved_target is None:
                continue
            if info.is_dir():
                planned_dirs.append(resolved_target)
            else:
                planned_files.append((info, resolved_target))
                low_name = resolved_target.name.lower()
                if low_name == "projekt.yaml" or low_name.endswith(DJPR_SUFFIX):
                    manifest_candidates.append(resolved_target)

        if not manifest_candidates:
            raise ProjectArchiveError(
                "Das ZIP-Archiv enthält weder eine 'projekt.yaml' noch eine '.djpr'-Projektdatei."
            )

        # 2. Konfliktprüfung (kein stilles Überschreiben)
        if not allow_overwrite:
            conflicts = [p for _, p in planned_files if p.exists()]
            if conflicts:
                sample = ", ".join(p.name for p in conflicts[:3])
                more = f" (+{len(conflicts) - 3} weitere)" if len(conflicts) > 3 else ""
                raise ProjectArchiveError(
                    f"Zielordner enthält bereits vorhandene Dateien ({sample}{more}). "
                    "Bitte einen leeren Zielordner wählen."
                )

        # 3. Sicheres Entpacken
        dest_root.mkdir(parents=True, exist_ok=True)
        for d in planned_dirs:
            d.mkdir(parents=True, exist_ok=True)
        for info, target in planned_files:
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src_stream, target.open("wb") as dst_stream:
                shutil.copyfileobj(src_stream, dst_stream)

    # Projekt-Root ermitteln (flach im Zielordner oder in genau einem Wrapper-Unterordner)
    manifest_parents = sorted({p.parent for p in manifest_candidates}, key=lambda p: len(p.parts))
    return manifest_parents[0]