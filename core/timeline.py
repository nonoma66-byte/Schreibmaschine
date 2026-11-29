from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_TRACKS: list[str] = [
    "Haupthandlung",
    "Nebenhandlung",
    "Weltgeschehen",
]

TRACK_PRESETS: dict[str, list[str]] = {
    "Roman (Standard)": ["Haupthandlung", "Nebenhandlung", "Weltgeschehen"],
    "Historisch / Biografie": ["Biografie", "Lokalgeschichte", "Politik & Zeitgeschehen"],
    "Ermittlung / Krimi": ["Tatverlauf", "Ermittlung", "Verdächtige"],
}


@dataclass
class TimelineEvent:
    """Ein einzelnes Ereignis auf der Projekt-Zeitschiene."""

    event_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    date_label: str = ""          # Frei lesbares Datum (z. B. "22.10.1878", "Herbst 1800", "Tag 3")
    sort_key: str = ""            # Sortierschlüssel (z. B. "1878-10-22" oder "0003.1")
    title: str = ""               # Kurzbeschreibung / Ereignis
    track: str = "Haupthandlung"  # Spur / Handlungsstrang
    location: str = ""            # Ort (optional, gern aus Lexikon)
    characters: list[str] = field(default_factory=list)  # Beteiligte Figuren/Personen
    chapter: str = ""             # Dateiname in manuskript/ (z. B. "01_kapitel_eins.dj")
    source_key: str = ""          # Optionaler BibTeX-Key (z. B. "Rahmede2008")
    notes: str = ""               # Details / interne Notizen

    def effective_sort_key(self) -> tuple[str, str]:
        return ((self.sort_key or self.date_label).casefold(), self.title.casefold())

    def matches(self, query: str = "", track_filter: str = "") -> bool:
        if track_filter and self.track != track_filter:
            return False
        q = query.strip().lower()
        if not q:
            return True
        haystack = " ".join(
            [
                self.date_label,
                self.sort_key,
                self.title,
                self.track,
                self.location,
                " ".join(self.characters),
                self.chapter,
                self.source_key,
                self.notes,
            ]
        ).lower()
        return q in haystack

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.event_id,
            "date_label": self.date_label.strip(),
            "sort_key": self.sort_key.strip(),
            "title": self.title.strip(),
            "track": self.track.strip() or "Haupthandlung",
        }
        if self.location.strip():
            data["location"] = self.location.strip()
        clean_chars = [c.strip() for c in self.characters if c.strip()]
        if clean_chars:
            data["characters"] = clean_chars
        if self.chapter.strip():
            data["chapter"] = self.chapter.strip()
        if self.source_key.strip():
            data["source_key"] = self.source_key.strip()
        if self.notes.strip():
            data["notes"] = self.notes.strip()
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> TimelineEvent | None:
        title = str(raw.get("title") or raw.get("titel") or "").strip()
        if not title:
            return None
        raw_chars = raw.get("characters") or raw.get("figuren") or []
        if isinstance(raw_chars, str):
            chars = [c.strip() for c in raw_chars.split(",") if c.strip()]
        elif isinstance(raw_chars, list):
            chars = [str(c).strip() for c in raw_chars if str(c).strip()]
        else:
            chars = []
        return cls(
            event_id=str(raw.get("id") or uuid.uuid4().hex[:8]),
            date_label=str(raw.get("date_label") or raw.get("datum") or "").strip(),
            sort_key=str(raw.get("sort_key") or raw.get("sortierung") or "").strip(),
            title=title,
            track=str(raw.get("track") or raw.get("spur") or "Haupthandlung").strip() or "Haupthandlung",
            location=str(raw.get("location") or raw.get("ort") or "").strip(),
            characters=chars,
            chapter=str(raw.get("chapter") or raw.get("kapitel") or "").strip(),
            source_key=str(raw.get("source_key") or raw.get("quelle") or "").strip(),
            notes=str(raw.get("notes") or raw.get("notizen") or "").strip(),
        )


class ProjectTimeline:
    """Lädt und speichert zeitschiene.yaml und generiert Djot-Zeittafeln."""

    def __init__(
        self,
        path: Path | None = None,
        events: list[TimelineEvent] | None = None,
        tracks: list[str] | None = None,
    ):
        self.path: Path | None = path
        self.tracks: list[str] = self._normalize_tracks(tracks or list(DEFAULT_TRACKS))
        self.events: list[TimelineEvent] = list(events or [])
        self._sync_event_tracks()
        self._sort_events()

    @staticmethod
    def _normalize_tracks(tracks: list[str]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for t in tracks:
            clean = str(t).strip()
            if clean and clean.casefold() not in seen:
                seen.add(clean.casefold())
                out.append(clean)
        return out or list(DEFAULT_TRACKS)

    def _sync_event_tracks(self) -> None:
        known = {t.casefold() for t in self.tracks}
        for ev in self.events:
            tr = ev.track.strip()
            if tr and tr.casefold() not in known:
                self.tracks.append(tr)
                known.add(tr.casefold())

    def _sort_events(self) -> None:
        self.events.sort(key=lambda e: e.effective_sort_key())

    @classmethod
    def load(cls, path: Path) -> ProjectTimeline:
        if not path.exists():
            return cls(path=path, events=[], tracks=list(DEFAULT_TRACKS))
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            return cls(path=path, events=[], tracks=list(DEFAULT_TRACKS))

        if isinstance(raw, dict):
            raw_tracks = raw.get("tracks") or raw.get("spuren")
            tracks = [str(t) for t in raw_tracks] if isinstance(raw_tracks, list) else list(DEFAULT_TRACKS)
            items = raw.get("events", [])
        elif isinstance(raw, list):
            tracks = list(DEFAULT_TRACKS)
            items = raw
        else:
            tracks = list(DEFAULT_TRACKS)
            items = []

        events: list[TimelineEvent] = []
        for item in items:
            if isinstance(item, dict):
                ev = TimelineEvent.from_dict(item)
                if ev is not None:
                    events.append(ev)
        return cls(path=path, events=events, tracks=tracks)

    def save(self) -> None:
        if self.path is None:
            return
        self._sync_event_tracks()
        self._sort_events()
        payload = {
            "tracks": list(self.tracks),
            "events": [e.to_dict() for e in self.events],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        yaml_text = yaml.safe_dump(
            payload,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )
        self.path.write_text(yaml_text, encoding="utf-8")

    def ensure_track(self, track: str) -> str:
        clean = track.strip() or "Haupthandlung"
        for existing in self.tracks:
            if existing.casefold() == clean.casefold():
                return existing
        self.tracks.append(clean)
        return clean

    def upsert(self, event: TimelineEvent) -> None:
        event.track = self.ensure_track(event.track)
        self.events = [e for e in self.events if e.event_id != event.event_id]
        self.events.append(event)
        self._sort_events()
        self.save()

    def remove(self, event_id: str) -> None:
        self.events = [e for e in self.events if e.event_id != event_id]
        self.save()

    def render_djot_table(self, heading: str = "Zeittafel", track_filter: str = "") -> str:
        """Erzeugt eine saubere Djot-Tabelle für den Anhang oder das Manuskript."""
        selected = [e for e in self.events if not track_filter or e.track == track_filter]
        if not selected:
            return ""

        def esc(s: str) -> str:
            return " ".join(s.splitlines()).strip().replace("|", r"\|")

        lines: list[str] = []
        if heading.strip():
            lines.append(f"# {heading.strip()}")
            lines.append("")

        lines.append("| Datum | Ereignis | Ort | Spur |")
        lines.append("|:------|:---------|:----|:-----|")
        for ev in selected:
            desc = ev.title
            if ev.source_key:
                desc += f" [@{ev.source_key}]"
            lines.append(
                f"| {esc(ev.date_label or ev.sort_key)} | {esc(desc)} | {esc(ev.location)} | {esc(ev.track)} |"
            )
        lines.append("")
        return "\n".join(lines)