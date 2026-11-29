from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from core.document import DjotDocument


@dataclass
class BookProject:
    """Verwaltet einen Buchprojekt-Ordner inkl. projekt.yaml, Reihenfolge und Snapshots."""

    root: Path
    title: str = "Neues Buchprojekt"
    author: str = ""
    typography_profile: str = "deutsch"
    autosave_seconds: int = 30
    max_snapshots: int = 3  # Rotierender Puffer (2–10)
    chapters: list[str] = field(default_factory=list)  # Relative Pfade in manuskript/
    notes: list[str] = field(default_factory=list)     # Relative Pfade in notizen/
    
    @property
    def root_dir(self) -> Path:
        return self.root

    @property
    def config_path(self) -> Path:
        return self.root / "projekt.yaml"

    @property
    def manuscript_dir(self) -> Path:
        return self.root / "manuskript"

    @property
    def notes_dir(self) -> Path:
        return self.root / "notizen"

    @property
    def snapshots_dir(self) -> Path:
        return self.root / ".snapshots"

    @classmethod
    def create(cls, root: Path, title: str, author: str = "") -> BookProject:
        """Legt ein neues, sauberes Buchprojekt mit erstem Kapitel und Notizdatei an."""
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
        return project

    @classmethod
    def load(cls, root: Path) -> BookProject:
        """Öffnet ein bestehendes Buchprojekt und gleicht Dateien im Ordner ab."""
        config_path = root / "projekt.yaml"
        data: dict[str, Any] = {}
        if config_path.exists():
            parsed = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                data = parsed

        project = cls(
            root=root,
            title=str(data.get("titel") or root.name),
            author=str(data.get("autor") or ""),
            typography_profile=str(data.get("typografie", {}).get("profil", "deutsch")),
            autosave_seconds=int(data.get("autosave_sekunden", 30)),
            max_snapshots=max(2, min(10, int(data.get("max_snapshots", 3)))),
            chapters=list(data.get("kapitel", [])),
            notes=list(data.get("notizen", [])),
        )
        project.manuscript_dir.mkdir(exist_ok=True)
        project.notes_dir.mkdir(exist_ok=True)
        project.snapshots_dir.mkdir(exist_ok=True)
        project.sync_files()
        return project

    def save_config(self) -> None:
        """Speichert die projekt.yaml."""
        data = {
            "titel": self.title,
            "autor": self.author,
            "typografie": {"profil": self.typography_profile},
            "autosave_sekunden": self.autosave_seconds,
            "max_snapshots": self.max_snapshots,
            "kapitel": self.chapters,
            "notizen": self.notes,
        }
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