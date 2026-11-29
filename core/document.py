from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class DjotDocument:
    """Repräsentiert eine einzelne .dj-Datei (YAML-Metadaten + reiner Djot-Text)."""

    path: Path
    body: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def title(self) -> str:
        return str(self.metadata.get("titel") or self.path.stem)

    @property
    def status(self) -> str:
        return str(self.metadata.get("status") or "entwurf")

    @property
    def tags(self) -> list[str]:
        raw = self.metadata.get("tags", [])
        if isinstance(raw, str):
            return [t.strip() for t in raw.split(",") if t.strip()]
        if isinstance(raw, list):
            return [str(t).strip() for t in raw if str(t).strip()]
        return []

    @tags.setter
    def tags(self, values: list[str]):
        cleaned = [t.strip() for t in values if t.strip()]
        if cleaned:
            self.metadata["tags"] = cleaned
        else:
            self.metadata.pop("tags", None)

    @property
    def word_count(self) -> int:
        return len(self.body.split())

    @classmethod
    def load(cls, path: Path) -> DjotDocument:
        """Lädt eine .dj-Datei und trennt einen optionalen YAML-Kopf ab."""
        raw = path.read_text(encoding="utf-8")
        metadata, body = split_frontmatter(raw)
        return cls(path=path, body=body, metadata=metadata)

    def save(self) -> None:
        """Speichert Metadaten (falls vorhanden) und Djot-Text sauber getrennt."""
        content = join_frontmatter(self.metadata, self.body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(content, encoding="utf-8")


def split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Trennt einen YAML-Kopf (--- ... ---) am Dateianfang vom eigentlichen Djot-Text."""
    normalized = raw_text.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, raw_text

    end_idx = normalized.find("\n---\n", 4)
    if end_idx == -1:
        # Sonderfall: Datei endet direkt nach dem schließenden ---
        if normalized.endswith("\n---"):
            end_idx = len(normalized) - 4
            body = ""
        else:
            return {}, raw_text
    else:
        body = normalized[end_idx + 5 :]

    yaml_block = normalized[4:end_idx]
    try:
        parsed = yaml.safe_load(yaml_block)
        metadata = parsed if isinstance(parsed, dict) else {}
    except yaml.YAMLError:
        # Falls der YAML-Kopf kaputt ist, nichts verlieren
        return {}, raw_text

    return metadata, body.lstrip("\n")


def join_frontmatter(metadata: dict[str, Any], body: str) -> str:
    """Fügt YAML-Metadaten und Djot-Text wieder zu einer Datei zusammen."""
    if not metadata:
        return body

    yaml_str = yaml.safe_dump(
        metadata,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).strip()
    return f"---\n{yaml_str}\n---\n\n{body}"