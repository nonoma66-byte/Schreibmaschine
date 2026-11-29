from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CATEGORIES: list[str] = [
    "Figur",
    "Ort",
    "Begriff",
    "Organisation",
    "Sonstiges",
]

CATEGORY_PRESETS: dict[str, list[str]] = {
    "Standard": ["Figur", "Ort", "Begriff", "Organisation", "Sonstiges"],
    "Roman / Fantasy": ["Figur", "Ort", "Magische Items", "Völker & Fraktionen", "Begriff"],
    "Historisch / Sachbuch": ["Personen", "Orte", "1500–1600", "1600–1700", "Begriffe & Quellen"],
}


@dataclass
class LexiconEntry:
    """Ein einzelner Eintrag im Projektlexikon (Figur, Ort, Epoche, Fachbegriff, …)."""

    term: str
    category: str = "Begriff"
    aliases: list[str] = field(default_factory=list)
    description: str = ""
    notes: str = ""
    in_glossary: bool = True

    def matches(self, query: str, category_filter: str = "") -> bool:
        if category_filter and self.category != category_filter:
            return False
        q = query.strip().lower()
        if not q:
            return True
        haystack = " ".join(
            [self.term, self.category, " ".join(self.aliases), self.description, self.notes]
        ).lower()
        return q in haystack

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "term": self.term.strip(),
            "category": self.category.strip() or "Sonstiges",
        }
        cleaned_aliases = [a.strip() for a in self.aliases if a.strip()]
        if cleaned_aliases:
            data["aliases"] = cleaned_aliases
        if self.description.strip():
            data["description"] = self.description.strip()
        if self.notes.strip():
            data["notes"] = self.notes.strip()
        data["in_glossary"] = bool(self.in_glossary)
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> LexiconEntry | None:
        term = str(raw.get("term") or raw.get("begriff") or "").strip()
        if not term:
            return None
        category = str(raw.get("category") or raw.get("kategorie") or "Begriff").strip() or "Sonstiges"
        raw_aliases = raw.get("aliases") or raw.get("aliase") or []
        if isinstance(raw_aliases, str):
            aliases = [a.strip() for a in raw_aliases.split(",") if a.strip()]
        elif isinstance(raw_aliases, list):
            aliases = [str(a).strip() for a in raw_aliases if str(a).strip()]
        else:
            aliases = []
        return cls(
            term=term,
            category=category,
            aliases=aliases,
            description=str(raw.get("description") or raw.get("beschreibung") or "").strip(),
            notes=str(raw.get("notes") or raw.get("notizen") or "").strip(),
            in_glossary=bool(raw.get("in_glossary", True)),
        )


class ProjectLexicon:
    """Lädt und speichert lexikon.yaml (inkl. eigener Projekt-Kategorien) und generiert Djot-Glossare."""

    def __init__(
        self,
        path: Path | None = None,
        entries: list[LexiconEntry] | None = None,
        categories: list[str] | None = None,
    ):
        self.path: Path | None = path
        self.categories: list[str] = self._normalize_categories(categories or list(DEFAULT_CATEGORIES))
        self.entries: list[LexiconEntry] = list(entries or [])
        self._sync_entry_categories()
        self._sort_entries()

    @staticmethod
    def _normalize_categories(cats: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for c in cats:
            clean = str(c).strip()
            if clean and clean.casefold() not in seen:
                seen.add(clean.casefold())
                result.append(clean)
        return result or list(DEFAULT_CATEGORIES)

    def _sync_entry_categories(self) -> None:
        """Stellt sicher, dass jede in Einträgen genutzte Kategorie in self.categories vorkommt."""
        known = {c.casefold() for c in self.categories}
        for entry in self.entries:
            cat = entry.category.strip()
            if cat and cat.casefold() not in known:
                self.categories.append(cat)
                known.add(cat.casefold())

    def _sort_entries(self) -> None:
        self.entries.sort(key=lambda e: e.term.casefold())

    @classmethod
    def load(cls, path: Path) -> ProjectLexicon:
        if not path.exists():
            return cls(path=path, entries=[], categories=list(DEFAULT_CATEGORIES))
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            return cls(path=path, entries=[], categories=list(DEFAULT_CATEGORIES))

        if isinstance(raw, dict):
            raw_cats = raw.get("categories") or raw.get("kategorien")
            categories = [str(c) for c in raw_cats] if isinstance(raw_cats, list) else list(DEFAULT_CATEGORIES)
            items = raw.get("entries", [])
        elif isinstance(raw, list):
            categories = list(DEFAULT_CATEGORIES)
            items = raw
        else:
            categories = list(DEFAULT_CATEGORIES)
            items = []

        entries: list[LexiconEntry] = []
        for item in items:
            if isinstance(item, dict):
                parsed = LexiconEntry.from_dict(item)
                if parsed is not None:
                    entries.append(parsed)
        return cls(path=path, entries=entries, categories=categories)

    def save(self) -> None:
        if self.path is None:
            return
        self._sync_entry_categories()
        self._sort_entries()
        payload = {
            "categories": list(self.categories),
            "entries": [e.to_dict() for e in self.entries],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        yaml_text = yaml.safe_dump(
            payload,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )
        self.path.write_text(yaml_text, encoding="utf-8")

    def set_categories(self, categories: list[str]) -> None:
        self.categories = self._normalize_categories(categories)
        self.save()

    def ensure_category(self, category: str) -> str:
        clean = category.strip() or "Sonstiges"
        for existing in self.categories:
            if existing.casefold() == clean.casefold():
                return existing
        self.categories.append(clean)
        return clean

    def upsert(self, entry: LexiconEntry, old_term: str | None = None) -> None:
        entry.category = self.ensure_category(entry.category)
        target = (old_term or entry.term).casefold()
        self.entries = [e for e in self.entries if e.term.casefold() != target]
        self.entries.append(entry)
        self._sort_entries()
        self.save()

    def remove(self, term: str) -> None:
        target = term.casefold()
        self.entries = [e for e in self.entries if e.term.casefold() != target]
        self.save()

    def all_terms(self) -> list[str]:
        """Liefert alle Begriffe, Namen, Einzelwörter und Aliase für Ghostwriter & Rechtschreibung."""
        words: list[str] = []
        seen: set[str] = set()
        for entry in self.entries:
            candidates = [entry.term, *entry.aliases]
            for cand in candidates:
                clean = cand.strip()
                if clean and clean.casefold() not in seen:
                    seen.add(clean.casefold())
                    words.append(clean)
                for part in clean.split():
                    p = part.strip(".,;:!?()[]{}\"'")
                    if len(p) >= 3 and p.casefold() not in seen:
                        seen.add(p.casefold())
                        words.append(p)
        return words

    def render_glossary_djot(
        self,
        heading: str = "Glossar",
        category_filter: str = "",
        group_by_category: bool = False,
    ) -> str:
        """Erzeugt eine Djot-Definitionsliste (wahlweise A–Z oder nach Kategorien gruppiert)."""
        selected = [
            e
            for e in self.entries
            if e.in_glossary and (not category_filter or e.category == category_filter)
        ]
        if not selected:
            return ""

        lines: list[str] = []
        if heading.strip():
            lines.append(f"# {heading.strip()}")
            lines.append("")

        def _append_entries(items: list[LexiconEntry]) -> None:
            for entry in sorted(items, key=lambda e: e.term.casefold()):
                lines.append(f": {entry.term}")
                lines.append("")
                if entry.aliases:
                    lines.append(f"  _Auch bekannt als: {', '.join(entry.aliases)}_")
                    lines.append("")
                desc = entry.description.strip() or "_(Keine Beschreibung hinterlegt.)_"
                for desc_line in desc.splitlines():
                    lines.append(f"  {desc_line}" if desc_line.strip() else "")
                lines.append("")

        if not group_by_category or category_filter:
            _append_entries(selected)
        else:
            # Reihenfolge folgt exakt self.categories aus lexikon.yaml
            by_cat: dict[str, list[LexiconEntry]] = {}
            for entry in selected:
                by_cat.setdefault(entry.category, []).append(entry)

            ordered_cats = list(self.categories) + [c for c in by_cat if c not in self.categories]
            for cat in ordered_cats:
                cat_items = by_cat.get(cat)
                if not cat_items:
                    continue
                lines.append(f"## {cat}")
                lines.append("")
                _append_entries(cat_items)

        return "\n".join(lines).rstrip() + "\n"