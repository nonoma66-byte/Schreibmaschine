"""
TaxoLang-Notizkasten (`plugins/taxo_kasten.py`) — Spec 023.

Portabler Projekt-Zettelkasten (`<projekt>/taxo/`), Profil-Zettel-Editor,
Kapitel- & Abschnitts-Radar, Sammlungs-Kopie, 1-Klick-Migration aus
`lexikon.yaml`/`zeitschiene.yaml` sowie Service-Brücke für `text_core`.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import taxolang_engine
from ui.taxo_card_editor import TaxoCardEditor, TaxoCardReference, TaxoProfileSchema

PLUGIN_META: dict[str, Any] = {
    "name": "TaxoLang-Notizkasten",
    "version": "0.1.0",
    "description": (
        "Portabler Projekt-Notizkasten (taxo/) auf Basis von TaxoLang v0.2.0 "
        "mit Profil-Zettel-Editor, Sammlungs-Kopie und Kapitel-Radar."
    ),
    "category": "Quellen & Medien",
}

DEFAULT_NOTIZKASTEN_PROFILE_TOML = """# TaxoLang-Profil: SchreibmaschinePY Projekt-Notizkasten
[profile]
name = "notizkasten"
version = "0.1.0"
spec_version = "0.2.0"
description = "SchreibmaschinePY Projekt-Notizkasten (Personen, Orte, Zeit, Glossar & Quellen)"
file_extension = ".taxo"

[taxonomy]
hierarchy_field = "parent"
multi_parent_field = "parents"
kind_field = "type"
allowed_kinds = ["Person", "Ort", "Zeit", "Glossar", "Quelle"]

[frontmatter]
required = ["title", "type"]
optional = [
  "parent",
  "parents",
  "datum",
  "zeitraum",
  "sort_key",
  "ort",
  "spur",
  "quelle",
  "in_glossary",
  "tags",
]

[sigils.names]
qualifiers = ["syn", "de", "lat", "hist", "kurz"]

[sigils.traits]
recommended = ["Rolle", "Epoche", "Status", "Herkunft", "Bezug"]
"""

_WINDOWS_RESERVED_STEMS = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})

_MEDIA_EXCLUDED_SUFFIXES = frozenset({
    ".taxo", ".list", ".inv", ".tmp", ".bak", ".swp", ".toml", ".yaml", ".yml",
})

_UMLAUT_TRANS = str.maketrans({
    "ä": "ae",
    "ö": "oe",
    "ü": "ue",
    "ß": "ss",
    "Ä": "ae",
    "Ö": "oe",
    "Ü": "ue",
})

_RE_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_RE_ALIAS_QUALIFIED = re.compile(r"(?<!\w)~([^\n~{}]+?)\{([^}\n]+)\}")
_RE_ALIAS_SIMPLE = re.compile(r"(?<!\w)~([A-Za-z0-9ÄÖÜäöüß_\-]+)")
_RE_NON_ID = re.compile(r"[^a-z0-9äöüß]+")
_RE_NON_ASCII_ID = re.compile(r"[^a-z0-9]+")
_RE_DJOT_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_RE_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_RE_DJOT_COMMENT = re.compile(r"\{%.*?%\}", re.DOTALL)
_RE_ANCHOR_TOKEN = re.compile(r"@([A-Za-z0-9ÄÖÜäöüß_\-]+)")
_RE_TAXO_SECTION_HDR = re.compile(r"^==\s*(.+?)\s*==\s*$")


# ---------------------------------------------------------------------------
# Kanonische IDs, Dateinamen & Fallback-Parser
# ---------------------------------------------------------------------------


def normalize_taxo_id(raw: str) -> str:
    """Normalisiert einen Zettel-Bezeichner auf die kanonische TaxoLang-ID (lowercase + `_`)."""
    cleaned = str(raw or "").strip().casefold()
    if not cleaned:
        return ""
    cleaned = _RE_NON_ID.sub("_", cleaned).strip("_")
    return cleaned


def normalize_taxo_id_ascii(raw: str) -> str:
    """ASCII-Normalisierung inkl. Umlaut-Auflösung (`ä→ae`, `ö→oe`, `ü→ue`, `ß→ss`)."""
    trans = str(raw or "").strip().translate(_UMLAUT_TRANS).casefold()
    if not trans:
        return ""
    return _RE_NON_ASCII_ID.sub("_", trans).strip("_")


def safe_taxo_filename(title: str, fallback: str = "zettel") -> str:
    """Erzeugt einen sicheren, Windows-kompatiblen Dateistamm (ohne `.taxo`)."""
    stem = normalize_taxo_id_ascii(title)
    if not stem:
        stem = normalize_taxo_id_ascii(fallback) or "zettel"
    if len(stem) > 80:
        stem = stem[:80].rstrip("_") or "zettel"
    if stem.lower() in _WINDOWS_RESERVED_STEMS:
        stem = f"{stem}_zettel"
    return stem


def split_frontmatter(raw_text: str) -> tuple[dict[str, Any], str, str | None]:
    """
    Trennt YAML-Frontmatter und Fließtext verlustfrei.

    Gibt `(meta_dict, body_text, yaml_error_or_None)` zurück.
    """
    text = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    m = _RE_FRONTMATTER.match(text)
    if not m:
        return {}, text, None
    fm_raw = m.group(1)
    body = text[m.end() :]
    try:
        loaded = yaml.safe_load(fm_raw)
        if loaded is None:
            return {}, body, None
        if isinstance(loaded, dict):
            return dict(loaded), body, None
        return {}, body, "Frontmatter ist kein YAML-Mapping."
    except yaml.YAMLError as exc:
        return {}, body, str(exc)


def dump_taxo_text(meta: dict[str, Any], body: str) -> str:
    """Serialisiert Frontmatter + Fließtext als sauberes UTF-8-`.taxo`."""
    clean_body = (body or "").replace("\r\n", "\n").replace("\r", "\n")
    if meta:
        fm = yaml.safe_dump(
            meta,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        ).strip()
        if clean_body:
            if not clean_body.endswith("\n"):
                clean_body += "\n"
            return f"---\n{fm}\n---\n{clean_body}"
        return f"---\n{fm}\n---\n"
    if clean_body and not clean_body.endswith("\n"):
        clean_body += "\n"
    return clean_body


def format_taxo_alias(alias: str, qualifier: str = "syn") -> str:
    """Formatiert ein Synonym TaxoLang-v0.2.0-konform (Mehrwort-Aliase mit `{qual}`)."""
    clean = " ".join(str(alias or "").split()).strip()
    if not clean:
        return ""
    if any(ch.isspace() for ch in clean) or any(ch in clean for ch in ",.;:()[]/"):
        qual = (qualifier or "syn").strip() or "syn"
        return f"~{clean}{{{qual}}}"
    return f"~{clean}"


def _extract_aliases_from_body_fallback(body: str) -> list[str]:
    """Extrahiert `~`-Aliase im Pure-Python-Fallback (sowohl `~Wort` als auch `~Mehr Wort{syn}`)."""
    aliases: list[str] = []
    seen: set[str] = set()
    occupied: list[tuple[int, int]] = []

    for m in _RE_ALIAS_QUALIFIED.finditer(body):
        val = " ".join(m.group(1).split()).strip()
        occupied.append((m.start(), m.end()))
        if val and val.casefold() not in seen:
            seen.add(val.casefold())
            aliases.append(val)

    for m in _RE_ALIAS_SIMPLE.finditer(body):
        if any(lo <= m.start() < hi for lo, hi in occupied):
            continue
        val = m.group(1).strip()
        if val and val.casefold() not in seen:
            seen.add(val.casefold())
            aliases.append(val)

    return aliases


def _extract_aliases_from_ast(parsed: dict[str, Any]) -> list[str]:
    """Sammelt alle `alias`-Knoten aus einem `taxolang_engine.parse_file`-Ergebnis."""
    aliases: list[str] = []
    seen: set[str] = set()

    def _walk_nodes(nodes: Any) -> None:
        if not isinstance(nodes, list):
            return
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if node.get("type") == "alias":
                label = str(node.get("label") or "").strip()
                if label and label.casefold() not in seen:
                    seen.add(label.casefold())
                    aliases.append(label)
            for child_key in ("nodes", "children", "items"):
                if child_key in node:
                    _walk_nodes(node.get(child_key))

    for sec in parsed.get("sections") or []:
        if isinstance(sec, dict):
            for blk in sec.get("blocks") or []:
                if isinstance(blk, dict):
                    _walk_nodes(blk.get("nodes"))
    return aliases


def _extract_parents(meta: dict[str, Any]) -> list[str]:
    """Liest `parent` und `parents` defensiv aus dem Frontmatter."""
    parents: list[str] = []
    seen: set[str] = set()

    def _add(val: Any) -> None:
        s = str(val or "").strip()
        if s:
            nid = normalize_taxo_id(s)
            if nid and nid not in seen:
                seen.add(nid)
                parents.append(s)

    p_single = meta.get("parent")
    if isinstance(p_single, list):
        for item in p_single:
            _add(item)
    elif p_single is not None:
        _add(p_single)

    p_multi = meta.get("parents")
    if isinstance(p_multi, list):
        for item in p_multi:
            _add(item)
    elif isinstance(p_multi, str):
        for part in p_multi.split(","):
            _add(part)

    return parents


def _find_media_siblings(taxo_file: Path) -> list[Path]:
    """Findet zugehörige Medien-Suffix-Dateien (`<stem>.*`, z. B. `salbei.portrait.jpg`)."""
    if not taxo_file.parent.is_dir():
        return []
    stem = taxo_file.stem
    prefix = f"{stem}."
    media: list[Path] = []
    for cand in sorted(taxo_file.parent.iterdir()):
        if not cand.is_file() or cand == taxo_file:
            continue
        if not cand.name.startswith(prefix):
            continue
        low_name = cand.name.lower()
        if low_name.endswith(".taxo.list") or low_name.endswith(".taxo.inv"):
            continue
        if cand.suffix.lower() in _MEDIA_EXCLUDED_SUFFIXES:
            continue
        media.append(cand)
    return media


# ---------------------------------------------------------------------------
# Datenmodell & Repository
# ---------------------------------------------------------------------------


@dataclass
class TaxoCard:
    """Ein geladener `.taxo`-Zettel im Projekt-Notizkasten."""

    card_id: str
    path: Path
    rel_path: str
    title: str
    kind: str = "Glossar"
    parents: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    body: str = ""
    raw_text: str = ""
    media_files: list[Path] = field(default_factory=list)
    yaml_error: str | None = None

    @property
    def ascii_id(self) -> str:
        return normalize_taxo_id_ascii(self.card_id)

    def matches_query(self, query: str, kind_filter: str = "") -> bool:
        if kind_filter and self.kind.casefold() != kind_filter.casefold():
            return False
        q = (query or "").strip().casefold()
        if not q:
            return True
        haystack = " ".join(
            [
                self.title,
                self.card_id,
                self.kind,
                " ".join(self.aliases),
                " ".join(self.parents),
                self.body,
            ]
        ).casefold()
        return q in haystack


class TaxoRepository:
    """Verwaltet den portablen `<projekt>/taxo/`-Ordner inkl. 3-Stufen-Engine-Fallback."""

    def __init__(
        self,
        project_root: Path,
        *,
        force_fallback: bool = False,
    ) -> None:
        self.project_root = Path(project_root).resolve()
        self.force_fallback = force_fallback

    @property
    def taxo_dir(self) -> Path:
        return self.project_root / "taxo"

    @property
    def profile_path(self) -> Path:
        return self.taxo_dir / ".profile.toml"

    def exists(self) -> bool:
        return self.taxo_dir.is_dir()

    def backend_info(self) -> taxolang_engine.TaxoBackendInfo:
        if self.force_fallback:
            return taxolang_engine.TaxoBackendInfo(
                mode="none",
                version="",
                detail="Pure-Python-Fallback (erzwungen).",
                binary_path=None,
                is_v02_capable=False,
            )
        return taxolang_engine.get_backend_info()

    def ensure_initialized(self, profile_toml: str | None = None) -> Path:
        """Legt `taxo/` und (falls fehlend) `taxo/.profile.toml` an."""
        self.taxo_dir.mkdir(parents=True, exist_ok=True)
        if not self.profile_path.is_file():
            content = profile_toml if profile_toml is not None else DEFAULT_NOTIZKASTEN_PROFILE_TOML
            self.profile_path.write_text(
                content.replace("\r\n", "\n"),
                encoding="utf-8",
                newline="\n",
            )
        return self.taxo_dir

    def discover_card_files(self) -> list[Path]:
        if not self.taxo_dir.is_dir():
            return []
        files: list[Path] = []
        for p in sorted(self.taxo_dir.rglob("*.taxo")):
            if not p.is_file():
                continue
            low = p.name.lower()
            if low.endswith(".taxo.list") or low.endswith(".taxo.inv"):
                continue
            files.append(p)
        return files

    def load_card(self, file_path: Path) -> TaxoCard:
        src = Path(file_path).resolve()
        raw_text = src.read_text(encoding="utf-8", errors="replace")
        meta, body, yaml_error = split_frontmatter(raw_text)

        aliases: list[str] = []
        info = self.backend_info()
        if info.mode != "none" and yaml_error is None:
            try:
                parsed = taxolang_engine.parse_file(src)
                parsed_meta = parsed.get("meta")
                if isinstance(parsed_meta, dict) and not meta:
                    meta = dict(parsed_meta)
                aliases = _extract_aliases_from_ast(parsed)
            except taxolang_engine.TaxoLangError:
                aliases = _extract_aliases_from_body_fallback(body)
        else:
            aliases = _extract_aliases_from_body_fallback(body)

        # Fallback ergänzen, falls z. B. im AST ein Alias nicht erfasst wurde
        if not aliases and "~" in body:
            aliases = _extract_aliases_from_body_fallback(body)

        explicit_id = str(meta.get("id") or "").strip()
        card_id = normalize_taxo_id(explicit_id or src.stem) or src.stem.casefold()
        title = (
            str(meta.get("title") or meta.get("titel") or meta.get("name") or "").strip()
            or src.stem.replace("_", " ").strip()
        )
        kind = (
            str(meta.get("type") or meta.get("kind") or meta.get("kategorie") or "Glossar").strip()
            or "Glossar"
        )
        parents = _extract_parents(meta)

        try:
            rel_path = src.relative_to(self.taxo_dir).as_posix()
        except ValueError:
            rel_path = src.name

        return TaxoCard(
            card_id=card_id,
            path=src,
            rel_path=rel_path,
            title=title,
            kind=kind,
            parents=parents,
            aliases=aliases,
            meta=meta,
            body=body,
            raw_text=raw_text,
            media_files=_find_media_siblings(src),
            yaml_error=yaml_error,
        )

    def load_all(self) -> list[TaxoCard]:
        cards: list[TaxoCard] = []
        for p in self.discover_card_files():
            try:
                cards.append(self.load_card(p))
            except OSError:
                continue
        cards.sort(key=lambda c: (c.title.casefold(), c.card_id))
        return cards

    def build_hierarchy(self, cards: list[TaxoCard] | None = None) -> dict[str, Any]:
        """
        Liefert den Stammbaum (`roots`, `nodes`, `cycles`) über `taxolang_engine.build_tree`
        mit transparentem Pure-Python-Fallback.
        """
        loaded_cards = cards if cards is not None else self.load_all()
        cards_by_id = {c.card_id: c for c in loaded_cards}

        info = self.backend_info()
        if self.taxo_dir.is_dir() and info.mode != "none":
            try:
                tree = taxolang_engine.build_tree(self.taxo_dir)
                nodes = tree.get("nodes") or {}
                for nid, node in nodes.items():
                    if isinstance(node, dict) and nid in cards_by_id:
                        node["display_name"] = cards_by_id[nid].title
                return tree
            except taxolang_engine.TaxoLangError:
                pass

        return self._build_hierarchy_fallback(loaded_cards)

    @staticmethod
    def _build_hierarchy_fallback(cards: list[TaxoCard]) -> dict[str, Any]:
        nodes: dict[str, dict[str, Any]] = {}
        for card in cards:
            nodes[card.card_id] = {
                "normalized_id": card.card_id,
                "display_name": card.title,
                "exists": True,
                "parents": [],
                "children": [],
            }

        for card in cards:
            for raw_parent in card.parents:
                pid = normalize_taxo_id(raw_parent)
                if not pid or pid == card.card_id:
                    continue
                if pid not in nodes:
                    nodes[pid] = {
                        "normalized_id": pid,
                        "display_name": raw_parent.replace("_", " ").strip() or pid,
                        "exists": False,
                        "parents": [],
                        "children": [],
                    }
                if pid not in nodes[card.card_id]["parents"]:
                    nodes[card.card_id]["parents"].append(pid)
                if card.card_id not in nodes[pid]["children"]:
                    nodes[pid]["children"].append(card.card_id)

        # Einfache Zyklen-Erkennung (DFS)
        cycles: list[list[str]] = []
        state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
        path_stack: list[str] = []

        def _dfs(nid: str) -> None:
            state[nid] = 1
            path_stack.append(nid)
            for child in nodes[nid]["children"]:
                st = state.get(child, 0)
                if st == 1:
                    idx = path_stack.index(child)
                    cycles.append(path_stack[idx:] + [child])
                elif st == 0:
                    _dfs(child)
            path_stack.pop()
            state[nid] = 2

        for nid in sorted(nodes.keys()):
            if state.get(nid, 0) == 0:
                _dfs(nid)

        roots = sorted(nid for nid, n in nodes.items() if not n["parents"])
        if not roots and nodes:
            roots = sorted(nodes.keys())
        return {"roots": roots, "nodes": nodes, "cycles": cycles}

    def _unique_target_path(self, stem: str, subdir: Path | None = None) -> Path:
        base_dir = subdir if subdir is not None else self.taxo_dir
        base_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = safe_taxo_filename(stem)
        cand = base_dir / f"{safe_stem}.taxo"
        if not cand.exists():
            return cand
        idx = 2
        while True:
            cand = base_dir / f"{safe_stem}_{idx}.taxo"
            if not cand.exists():
                return cand
            idx += 1

    def create_card(
        self,
        *,
        title: str,
        kind: str = "Glossar",
        meta: dict[str, Any] | None = None,
        body: str = "",
        filename_stem: str | None = None,
    ) -> TaxoCard:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Zetteltitel darf nicht leer sein.")
        self.ensure_initialized()

        full_meta: dict[str, Any] = {"title": clean_title, "type": (kind or "Glossar").strip() or "Glossar"}
        if meta:
            for k, v in meta.items():
                if v is not None and str(v).strip() != "":
                    full_meta[k] = v

        target = self._unique_target_path(filename_stem or clean_title)
        text = dump_taxo_text(full_meta, body)
        target.write_text(text, encoding="utf-8", newline="\n")
        return self.load_card(target)

    def load_profile_schema(self) -> TaxoProfileSchema:
        """Lädt `taxo/.profile.toml` oder liefert das Standard-Notizkasten-Profil."""
        if self.profile_path.is_file():
            return TaxoProfileSchema.from_toml_file(self.profile_path)
        return TaxoProfileSchema.default_notizkasten()

    def save_card_raw(self, path: Path, raw_text: str) -> TaxoCard:
        target = Path(path).resolve()
        # Pfad-Schutz: Ziel muss innerhalb von taxo/ liegen
        try:
            target.relative_to(self.taxo_dir.resolve())
        except ValueError as exc:
            raise ValueError(f"Zielpfad liegt außerhalb des Projekt-taxo/-Ordners: {target}") from exc
        normalized = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
        if normalized and not normalized.endswith("\n"):
            normalized += "\n"
        target.write_text(normalized, encoding="utf-8", newline="\n")
        return self.load_card(target)

    def rename_card_file(
        self,
        card: TaxoCard,
        new_stem: str,
        *,
        update_parent_refs: bool = True,
    ) -> TaxoCard:
        """
        Benennt eine `.taxo`-Datei (samt zugehöriger Medien-Suffixe) um und
        aktualisiert optional `parent:`/`parents:`-Verweise in anderen Zetteln.
        """
        safe_new = safe_taxo_filename(new_stem)
        old_path = card.path.resolve()
        old_stem = old_path.stem
        old_id = card.card_id
        new_path = old_path.parent / f"{safe_new}.taxo"
        if new_path == old_path:
            return card
        if new_path.exists():
            raise FileExistsError(f"Zieldatei existiert bereits: {new_path.name}")

        old_media = _find_media_siblings(old_path)
        old_path.rename(new_path)

        old_prefix = f"{old_stem}."
        for m_path in old_media:
            suffix = m_path.name[len(old_prefix) :]
            if suffix:
                m_path.rename(old_path.parent / f"{safe_new}.{suffix}")

        renamed = self.load_card(new_path)
        new_id = renamed.card_id

        if update_parent_refs and old_id and new_id and old_id != new_id:
            for other_path in self.discover_card_files():
                if other_path.resolve() == new_path.resolve():
                    continue
                try:
                    raw = other_path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                meta, body, err = split_frontmatter(raw)
                if err is not None or not meta:
                    continue
                changed = False
                if isinstance(meta.get("parent"), str):
                    if normalize_taxo_id(meta["parent"]) == old_id:
                        meta["parent"] = new_id
                        changed = True
                if isinstance(meta.get("parents"), list):
                    updated_parents = []
                    for p in meta["parents"]:
                        if isinstance(p, str) and normalize_taxo_id(p) == old_id:
                            updated_parents.append(new_id)
                            changed = True
                        else:
                            updated_parents.append(p)
                    meta["parents"] = updated_parents
                if changed:
                    other_path.write_text(dump_taxo_text(meta, body), encoding="utf-8", newline="\n")

        return renamed

    def delete_card(self, card: TaxoCard, *, delete_media: bool = True) -> list[Path]:
        """Löscht einen `.taxo`-Zettel (sicher innerhalb `taxo/`) und optional seine Medien-Suffixe."""
        target = card.path.resolve()
        try:
            target.relative_to(self.taxo_dir.resolve())
        except ValueError as exc:
            raise ValueError(f"Zielpfad liegt außerhalb des Projekt-taxo/-Ordners: {target}") from exc

        removed: list[Path] = []
        media = _find_media_siblings(target) if delete_media else []
        if target.is_file():
            target.unlink()
            removed.append(target)
        for m_path in media:
            if m_path.is_file():
                try:
                    m_path.resolve().relative_to(self.taxo_dir.resolve())
                    m_path.unlink()
                    removed.append(m_path)
                except (ValueError, OSError):
                    continue
        return removed

    def copy_card_from_collection(
        self,
        source_file: Path,
        *,
        source_label: str = "",
        overwrite: bool = False,
    ) -> tuple[TaxoCard, list[Path]]:
        """
        Kopiert einen externen `.taxo`-Zettel (inkl. zugehöriger Medien-Suffixe wie
        `<stem>.portrait.jpg`) als unabhängige Kopie in den Projekt-`taxo/`-Ordner.
        """
        src = Path(source_file).resolve()
        if not src.is_file() or src.suffix.lower() != ".taxo":
            raise FileNotFoundError(f"Keine gültige .taxo-Datei: {src}")

        self.ensure_initialized()
        src_stem = src.stem
        safe_stem = safe_taxo_filename(src_stem)

        if overwrite:
            target = self.taxo_dir / f"{safe_stem}.taxo"
        else:
            target = self._unique_target_path(safe_stem)

        target_stem = target.stem
        raw = src.read_text(encoding="utf-8", errors="replace")
        meta, body, yaml_err = split_frontmatter(raw)

        label = (source_label or src.parent.name or "").strip()
        if yaml_err is None and label and not meta.get("quelle"):
            meta["quelle"] = label
            out_text = dump_taxo_text(meta, body)
        else:
            out_text = raw.replace("\r\n", "\n")
            if out_text and not out_text.endswith("\n"):
                out_text += "\n"

        target.write_text(out_text, encoding="utf-8", newline="\n")

        copied_media: list[Path] = []
        prefix = f"{src_stem}."
        for media_src in _find_media_siblings(src):
            suffix_part = media_src.name[len(prefix) :]
            if not suffix_part or "/" in suffix_part or "\\" in suffix_part:
                continue
            media_dst = self.taxo_dir / f"{target_stem}.{suffix_part}"
            shutil.copy2(media_src, media_dst)
            copied_media.append(media_dst)

        card = self.load_card(target)
        return card, copied_media


# ---------------------------------------------------------------------------
# Kapitel- & Abschnitts-Radar sowie Djot-Einfüge-Renderer (Etappe 3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionSlice:
    """Ein Überschriften-Abschnitt innerhalb einer `.dj`-Manuskriptdatei (Body-Offsets)."""

    file_path: Path
    rel_path: str
    heading: str
    heading_level: int
    start_line: int      # 1-basiert im Editor-Body
    start_offset: int    # Zeichen-Offset im Editor-Body
    end_offset: int
    text: str

    @property
    def section_key(self) -> tuple[str, int]:
        return (self.rel_path, self.start_offset)


@dataclass(frozen=True)
class RadarHit:
    """Fundstelle eines Zettels in einem bestimmten Manuskript-Abschnitt."""

    card_id: str
    file_path: Path
    rel_path: str
    heading: str
    section_start_line: int
    section_start_offset: int
    hit_line: int
    hit_offset: int
    match_length: int
    kind: str            # "anchor" | "mention"
    matched_text: str


@dataclass(frozen=True)
class CoOccurrenceSection:
    """Abschnitt, in dem alle ausgewählten Zettel gemeinsam vorkommen."""

    section: SectionSlice
    hits_by_card: dict[str, list[RadarHit]]

    @property
    def first_hit(self) -> RadarHit | None:
        all_hits = [h for lst in self.hits_by_card.values() for h in lst]
        if not all_hits:
            return None
        return min(all_hits, key=lambda h: h.hit_offset)


def slice_djot_sections(raw_text: str, file_path: Path, rel_path: str) -> list[SectionSlice]:
    """
    Zerlegt den Body einer `.dj`-Datei (ohne YAML-Frontmatter) anhand von
    Überschriften (`#`–`######`, außerhalb von Code-Blöcken) in `SectionSlice`-Objekte.
    """
    _, body, _ = split_frontmatter(raw_text)
    if not body:
        return []

    lines = body.splitlines(keepends=True)
    headings: list[tuple[int, int, int, str]] = []  # (line_1based, offset, level, title)
    offset = 0
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.rstrip("\r\n")
        m_fence = _RE_FENCE.match(stripped)
        if m_fence:
            marker = m_fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0
        elif not in_fence:
            m_hdr = _RE_DJOT_HEADING.match(stripped)
            if m_hdr:
                headings.append((idx, offset, len(m_hdr.group(1)), m_hdr.group(2).strip()))
        offset += len(raw_line)

    slices: list[SectionSlice] = []
    if not headings:
        if body.strip():
            slices.append(
                SectionSlice(
                    file_path=file_path,
                    rel_path=rel_path,
                    heading="(Gesamtes Kapitel)",
                    heading_level=0,
                    start_line=1,
                    start_offset=0,
                    end_offset=len(body),
                    text=body,
                )
            )
        return slices

    # Text vor der ersten Überschrift
    first_off = headings[0][1]
    if first_off > 0 and body[:first_off].strip():
        slices.append(
            SectionSlice(
                file_path=file_path,
                rel_path=rel_path,
                heading="(Einleitung)",
                heading_level=0,
                start_line=1,
                start_offset=0,
                end_offset=first_off,
                text=body[:first_off],
            )
        )

    for i, (line_no, start_off, level, title) in enumerate(headings):
        end_off = headings[i + 1][1] if i + 1 < len(headings) else len(body)
        slices.append(
            SectionSlice(
                file_path=file_path,
                rel_path=rel_path,
                heading=title,
                heading_level=level,
                start_line=line_no,
                start_offset=start_off,
                end_offset=end_off,
                text=body[start_off:end_off],
            )
        )
    return slices


def _card_search_terms(card: TaxoCard) -> list[str]:
    """Erzeugt deduplizierte Suchbegriffe (Titel + Synonyme inkl. `_` ↔ Leerzeichen)."""
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        clean = " ".join(str(raw or "").split()).strip()
        if len(clean) < 2:
            return
        low = clean.casefold()
        if low not in seen:
            seen.add(low)
            candidates.append(clean)

    _add(card.title)
    for alias in card.aliases:
        _add(alias)
        if "_" in alias:
            _add(alias.replace("_", " "))
    # Längste Begriffe zuerst, damit spezifischere Namen Vorrang haben
    candidates.sort(key=len, reverse=True)
    return candidates


def _mask_djot_comments(text: str) -> str:
    """Ersetzt `{% ... %}` durch gleichlange Leerzeichen, sodass Offsets exakt bleiben."""
    return _RE_DJOT_COMMENT.sub(lambda m: " " * (m.end() - m.start()), text)


class TaxoChapterRadar:
    """Inkrementeller Kapitel- & Abschnitts-Scanner mit `{% @ID %}`-Ankern & Überschneidungen."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = Path(project_root).resolve()
        self._cache: dict[str, tuple[int, int, list[SectionSlice]]] = {}

    def invalidate(self, file_path: Path | None = None) -> None:
        if file_path is None:
            self._cache.clear()
            return
        try:
            rel = Path(file_path).resolve().relative_to(self.project_root).as_posix()
            self._cache.pop(rel, None)
        except ValueError:
            pass

    def discover_manuscript_files(self) -> list[tuple[Path, str]]:
        man_dir = self.project_root / "manuskript"
        files: list[tuple[Path, str]] = []
        if man_dir.is_dir():
            for p in sorted(man_dir.rglob("*.dj")):
                if p.is_file():
                    files.append((p.resolve(), p.resolve().relative_to(self.project_root).as_posix()))
        else:
            for p in sorted(self.project_root.glob("*.dj")):
                if p.is_file():
                    files.append((p.resolve(), p.name))
        return files

    def get_all_sections(
        self,
        *,
        live_override: tuple[Path, str] | None = None,
    ) -> list[SectionSlice]:
        live_path: Path | None = None
        live_text: str = ""
        if live_override is not None:
            live_path = Path(live_override[0]).resolve()
            live_text = live_override[1] or ""

        all_sections: list[SectionSlice] = []
        seen_rels: set[str] = set()

        for fpath, rel in self.discover_manuscript_files():
            seen_rels.add(rel)
            if live_path is not None and fpath == live_path:
                all_sections.extend(slice_djot_sections(live_text, fpath, rel))
                continue
            try:
                st = fpath.stat()
            except OSError:
                continue
            mtime_ns = int(st.st_mtime_ns)
            size = int(st.st_size)
            cached = self._cache.get(rel)
            if cached is not None and cached[0] == mtime_ns and cached[1] == size:
                all_sections.extend(cached[2])
                continue
            try:
                raw = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            slices = slice_djot_sections(raw, fpath, rel)
            self._cache[rel] = (mtime_ns, size, slices)
            all_sections.extend(slices)

        # Gelöschte Dateien aus dem Cache entfernen
        for stale in list(self._cache.keys()):
            if stale not in seen_rels:
                self._cache.pop(stale, None)

        return all_sections

    def scan_card(
        self,
        card: TaxoCard,
        *,
        sections: list[SectionSlice] | None = None,
        live_override: tuple[Path, str] | None = None,
    ) -> list[RadarHit]:
        sec_list = sections if sections is not None else self.get_all_sections(live_override=live_override)
        if not sec_list:
            return []

        target_ids = {card.card_id, card.ascii_id}
        target_ids.discard("")
        terms = _card_search_terms(card)
        term_re = (
            re.compile(
                r"(?<!\w)(" + "|".join(re.escape(t) for t in terms) + r")(?!\w)",
                re.IGNORECASE,
            )
            if terms
            else None
        )

        hits: list[RadarHit] = []
        for sec in sec_list:
            sec_hit: RadarHit | None = None

            # 1. Explizite unsichtbare Djot-Anker {% @ID ... %} prüfen
            for cm in _RE_DJOT_COMMENT.finditer(sec.text):
                comment_body = cm.group(0)
                for am in _RE_ANCHOR_TOKEN.finditer(comment_body):
                    tok_raw = am.group(1)
                    if (
                        normalize_taxo_id(tok_raw) in target_ids
                        or normalize_taxo_id_ascii(tok_raw) in target_ids
                    ):
                        local_off = cm.start() + am.start()
                        hit_line = sec.start_line + sec.text[:local_off].count("\n")
                        sec_hit = RadarHit(
                            card_id=card.card_id,
                            file_path=sec.file_path,
                            rel_path=sec.rel_path,
                            heading=sec.heading,
                            section_start_line=sec.start_line,
                            section_start_offset=sec.start_offset,
                            hit_line=hit_line,
                            hit_offset=sec.start_offset + local_off,
                            match_length=len(am.group(0)),
                            kind="anchor",
                            matched_text=am.group(0),
                        )
                        break
                if sec_hit is not None:
                    break

            # 2. Texterwähnung (Titel / ~Synonym) außerhalb von {% ... %}
            if sec_hit is None and term_re is not None:
                masked = _mask_djot_comments(sec.text)
                tm = term_re.search(masked)
                if tm is not None:
                    local_off = tm.start()
                    hit_line = sec.start_line + sec.text[:local_off].count("\n")
                    sec_hit = RadarHit(
                        card_id=card.card_id,
                        file_path=sec.file_path,
                        rel_path=sec.rel_path,
                        heading=sec.heading,
                        section_start_line=sec.start_line,
                        section_start_offset=sec.start_offset,
                        hit_line=hit_line,
                        hit_offset=sec.start_offset + local_off,
                        match_length=tm.end() - tm.start(),
                        kind="mention",
                        matched_text=tm.group(1),
                    )

            if sec_hit is not None:
                hits.append(sec_hit)

        return hits

    def find_co_occurrences(
        self,
        cards: list[TaxoCard],
        *,
        live_override: tuple[Path, str] | None = None,
    ) -> list[CoOccurrenceSection]:
        """Liefert alle Abschnitte, in denen sämtliche `cards` gemeinsam vorkommen."""
        if len(cards) < 2:
            return []
        sections = self.get_all_sections(live_override=live_override)
        if not sections:
            return []

        sec_by_key = {s.section_key: s for s in sections}
        per_card: dict[str, dict[tuple[str, int], list[RadarHit]]] = {}

        for card in cards:
            card_hits = self.scan_card(card, sections=sections)
            grouped: dict[tuple[str, int], list[RadarHit]] = {}
            for h in card_hits:
                grouped.setdefault((h.rel_path, h.section_start_offset), []).append(h)
            per_card[card.card_id] = grouped

        common_keys: set[tuple[str, int]] | None = None
        for grouped in per_card.values():
            keys = set(grouped.keys())
            common_keys = keys if common_keys is None else (common_keys & keys)
            if not common_keys:
                return []

        results: list[CoOccurrenceSection] = []
        for sec in sections:
            if sec.section_key in common_keys:
                hits_map = {c.card_id: per_card[c.card_id][sec.section_key] for c in cards}
                results.append(CoOccurrenceSection(section=sec, hits_by_card=hits_map))
        return results


def _clean_taxo_body_for_djot(body: str) -> str:
    """Wandelt TaxoLang-Fließtext (`== Abschnitt ==`, `~Alias`, `@Ref`) in lesbaren Djot-Text."""
    out_lines: list[str] = []
    for raw_line in (body or "").replace("\r\n", "\n").splitlines():
        s = raw_line.strip()
        if not s:
            if out_lines and out_lines[-1] != "":
                out_lines.append("")
            continue
        # Reine Synonym-Zeilen oben überspringen (werden in Metazeile zusammengefasst)
        if s.startswith("~"):
            continue
        m_sec = _RE_TAXO_SECTION_HDR.match(s)
        if m_sec:
            out_lines.append(f"#### {m_sec.group(1).strip()}")
            continue
        # @Verweise und #Merkmal{Wert} sanft lesbar machen
        cleaned = re.sub(r"#([A-Za-z0-9ÄÖÜäöüß_\-]+)\{([^}]*)\}", r"\1: \2", raw_line)
        cleaned = re.sub(r"(?<!\w)@([A-Za-z0-9ÄÖÜäöüß_\-]+)", lambda m: m.group(1).replace("_", " "), cleaned)
        out_lines.append(cleaned)
    return "\n".join(out_lines).strip()


def render_card_as_djot(card: TaxoCard, style: str = "steckbrief") -> str:
    """Erzeugt sauberen Djot-Text für *Ins Manuskript einfügen* (`steckbrief` | `glossar` | `anker`)."""
    mode = (style or "steckbrief").strip().lower()
    if mode == "anker":
        return f"{{% @{card.card_id} %}}"

    body_djot = _clean_taxo_body_for_djot(card.body)

    if mode == "glossar":
        parts: list[str] = []
        if card.aliases:
            parts.append(f"_Auch: {', '.join(card.aliases)}._")
        if body_djot:
            first_para = body_djot.split("\n\n", 1)[0].replace("\n", " ").strip()
            parts.append(first_para)
        desc = " ".join(parts).strip() or f"Eintrag ({card.kind})."
        return f": {card.title}\n\n  {desc}\n"

    # Standard: kompakter Steckbrief als Djot-Infokasten
    lines: list[str] = ["::: infobox", f"### {card.title}", ""]
    meta_bits: list[str] = [f"*Typ:* {card.kind}"]
    for key, label in (
        ("datum", "Datum"),
        ("zeitraum", "Zeitraum"),
        ("ort", "Ort"),
        ("quelle", "Quelle"),
    ):
        val = str(card.meta.get(key) or "").strip()
        if val:
            meta_bits.append(f"*{label}:* {val}")
    if card.aliases:
        meta_bits.append(f"*Auch:* {', '.join(card.aliases)}")
    lines.append(" · ".join(meta_bits))
    if body_djot:
        lines.append("")
        lines.append(body_djot)
    lines.append(":::")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 1-Klick-Migration (lexikon.yaml & zeitschiene.yaml), Ghostwriter & Sichten (Etappe 4)
# ---------------------------------------------------------------------------

_LEXICON_CATEGORY_MAP: dict[str, str] = {
    "figur": "Person",
    "figuren": "Person",
    "person": "Person",
    "personen": "Person",
    "ort": "Ort",
    "orte": "Ort",
    "begriff": "Glossar",
    "begriffe": "Glossar",
    "glossar": "Glossar",
    "quelle": "Quelle",
    "quellen": "Quelle",
    "zeit": "Zeit",
    "epoche": "Zeit",
}


@dataclass
class MigrationReport:
    """Ergebnisbericht einer verlustfreien Migration aus `lexikon.yaml` / `zeitschiene.yaml`."""

    lexicon_created: int = 0
    lexicon_skipped: int = 0
    timeline_created: int = 0
    timeline_skipped: int = 0
    created_paths: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def total_created(self) -> int:
        return self.lexicon_created + self.timeline_created

    @property
    def total_skipped(self) -> int:
        return self.lexicon_skipped + self.timeline_skipped


def _map_lexicon_category(raw_cat: str) -> str:
    clean = (raw_cat or "").strip()
    if not clean:
        return "Glossar"
    return _LEXICON_CATEGORY_MAP.get(clean.casefold(), clean)


def migrate_project_yaml_to_taxo(
    repo: TaxoRepository,
    *,
    on_conflict: str = "skip",
) -> MigrationReport:
    """
    Überführt vorhandene `lexikon.yaml` und `zeitschiene.yaml` verlustfrei in
    einzelne `.taxo`-Zettel im Projekt-`taxo/`-Ordner. Originaldateien bleiben unberührt.

    `on_conflict`: `'skip'` (bestehende Zettel nicht überschreiben) oder `'rename'` (`_2`, `_3`, …).
    """
    from core.lexicon import ProjectLexicon
    from core.timeline import ProjectTimeline

    report = MigrationReport()
    lex_path = repo.project_root / "lexikon.yaml"
    tl_path = repo.project_root / "zeitschiene.yaml"

    if not lex_path.is_file() and not tl_path.is_file():
        return report

    conflict_mode = "rename" if on_conflict == "rename" else "skip"
    repo.ensure_initialized()

    # 1. Lexikon migrieren
    if lex_path.is_file():
        lex = ProjectLexicon.load(lex_path)
        for entry in lex.entries:
            stem = safe_taxo_filename(entry.term, fallback="lexikon_eintrag")
            target = repo.taxo_dir / f"{stem}.taxo"
            if target.exists():
                if conflict_mode == "skip":
                    report.lexicon_skipped += 1
                    continue
                target = repo._unique_target_path(stem)

            meta: dict[str, Any] = {
                "title": entry.term.strip(),
                "type": _map_lexicon_category(entry.category),
                "in_glossary": bool(entry.in_glossary),
            }
            if entry.category.strip() and entry.category.strip() != meta["type"]:
                meta["kategorie_alt"] = entry.category.strip()

            body_parts: list[str] = []
            alias_lines = [format_taxo_alias(a, "syn") for a in entry.aliases]
            alias_lines = [line for line in alias_lines if line]
            if alias_lines:
                body_parts.append("\n".join(alias_lines))
            if entry.description.strip():
                body_parts.append(f"== Beschreibung ==\n{entry.description.strip()}")
            if entry.notes.strip():
                body_parts.append(f"== Notizen ==\n{entry.notes.strip()}")

            body = "\n\n".join(body_parts)
            target.write_text(dump_taxo_text(meta, body), encoding="utf-8", newline="\n")
            report.lexicon_created += 1
            report.created_paths.append(target)

    # 2. Zeitschiene migrieren
    if tl_path.is_file():
        tl = ProjectTimeline.load(tl_path)
        for ev in tl.events:
            stem_seed = f"{ev.sort_key or ev.date_label}_{ev.title}" if (ev.sort_key or ev.date_label) else ev.title
            stem = safe_taxo_filename(stem_seed, fallback="ereignis")
            target = repo.taxo_dir / f"{stem}.taxo"
            if target.exists():
                if conflict_mode == "skip":
                    report.timeline_skipped += 1
                    continue
                target = repo._unique_target_path(stem)

            meta = {
                "title": ev.title.strip(),
                "type": "Zeit",
            }
            if ev.date_label.strip():
                meta["datum"] = ev.date_label.strip()
            if ev.sort_key.strip():
                meta["sort_key"] = ev.sort_key.strip()
            if ev.track.strip():
                meta["spur"] = ev.track.strip()
            if ev.location.strip():
                meta["ort"] = ev.location.strip()
            if ev.source_key.strip():
                meta["quelle"] = ev.source_key.strip()
            if ev.chapter.strip():
                meta["kapitel"] = ev.chapter.strip()

            body_parts = []
            if ev.characters:
                refs = ", ".join(f"@{safe_taxo_filename(ch)}" for ch in ev.characters if ch.strip())
                if refs:
                    body_parts.append(f"== Beteiligte ==\n{refs}")
            if ev.notes.strip():
                body_parts.append(f"== Notizen ==\n{ev.notes.strip()}")

            body = "\n\n".join(body_parts)
            target.write_text(dump_taxo_text(meta, body), encoding="utf-8", newline="\n")
            report.timeline_created += 1
            report.created_paths.append(target)

    return report


def extract_completer_words(cards: list[TaxoCard]) -> list[str]:
    """Liefert Titel, `~`-Synonyme und aussagekräftige Einzelwörter für den Ghostwriter."""
    words: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        clean = " ".join(str(raw or "").split()).strip()
        if not clean:
            return
        if clean.casefold() not in seen:
            seen.add(clean.casefold())
            words.append(clean)
        for part in clean.split():
            p = part.strip(".,;:!?()[]{}\"'")
            if len(p) >= 3 and p.casefold() not in seen:
                seen.add(p.casefold())
                words.append(p)

    for card in cards:
        _add(card.title)
        for alias in card.aliases:
            _add(alias)
            if "_" in alias:
                _add(alias.replace("_", " "))
    return words


def chronological_sort_key(card: TaxoCard) -> tuple[int, str, str]:
    """Sortierschlüssel für die Chronologie-Sicht (`sort_key` → `datum` → `zeitraum`)."""
    raw_key = str(
        card.meta.get("sort_key")
        or card.meta.get("datum")
        or card.meta.get("zeitraum")
        or ""
    ).strip()
    if not raw_key:
        return (1, "", card.title.casefold())
    return (0, raw_key.casefold(), card.title.casefold())


def card_date_label(card: TaxoCard) -> str:
    return str(
        card.meta.get("datum")
        or card.meta.get("zeitraum")
        or card.meta.get("sort_key")
        or ""
    ).strip()


def render_glossary_from_cards(
    cards: list[TaxoCard],
    *,
    heading: str = "Glossar",
    group_by_kind: bool = False,
) -> str:
    """Erzeugt eine Djot-Definitionsliste (`glossar.dj`) direkt aus dem `taxo/`-Notizkasten."""
    selected: list[TaxoCard] = []
    for c in cards:
        in_gl = c.meta.get("in_glossary")
        if in_gl is False:
            continue
        if in_gl is True or c.kind.casefold() in ("glossar", "begriff"):
            selected.append(c)

    if not selected:
        return ""

    lines: list[str] = []
    if heading.strip():
        lines.append(f"# {heading.strip()}")
        lines.append("")

    def _append(items: list[TaxoCard]) -> None:
        for card in sorted(items, key=lambda c: c.title.casefold()):
            lines.append(f": {card.title}")
            lines.append("")
            if card.aliases:
                lines.append(f"  _Auch bekannt als: {', '.join(card.aliases)}_")
                lines.append("")
            body_clean = _clean_taxo_body_for_djot(card.body)
            desc = body_clean or f"_(Eintrag: {card.kind})_"
            for dl in desc.splitlines():
                lines.append(f"  {dl}" if dl.strip() else "")
            lines.append("")

    if not group_by_kind:
        _append(selected)
    else:
        by_kind: dict[str, list[TaxoCard]] = {}
        for card in selected:
            by_kind.setdefault(card.kind or "Sonstiges", []).append(card)
        for kind_name in sorted(by_kind.keys(), key=str.casefold):
            lines.append(f"## {kind_name}")
            lines.append("")
            _append(by_kind[kind_name])

    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Service-Schnittstelle (für lose Plugin-zu-Plugin-Kopplung, z. B. text_core)
# ---------------------------------------------------------------------------


class TaxoKastenService:
    """Öffentlicher Service unter `ctx.register_service('taxo_kasten', ...)`."""

    def __init__(self, ctx: Any, panel: TaxoKastenPanel | None = None) -> None:
        self._ctx = ctx
        self._panel = panel

    def _project_root(self) -> Path | None:
        proj = getattr(self._ctx, "project", None)
        if proj is None:
            return None
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        return Path(root).resolve() if root else None

    def _repo(self) -> TaxoRepository | None:
        root = self._project_root()
        return TaxoRepository(root) if root is not None else None

    def is_active_for_project(self) -> bool:
        repo = self._repo()
        return bool(repo is not None and repo.exists())

    def get_taxo_dir(self, create: bool = False) -> Path | None:
        repo = self._repo()
        if repo is None:
            return None
        if create:
            return repo.ensure_initialized()
        return repo.taxo_dir if repo.exists() else None

    def list_cards(self) -> list[dict[str, Any]]:
        repo = self._repo()
        if repo is None or not repo.exists():
            return []
        return [
            {
                "card_id": c.card_id,
                "title": c.title,
                "kind": c.kind,
                "aliases": list(c.aliases),
                "parents": list(c.parents),
                "path": str(c.path),
                "rel_path": c.rel_path,
            }
            for c in repo.load_all()
        ]

    def create_card_draft(
        self,
        *,
        title: str,
        kind: str = "Glossar",
        meta: dict[str, Any] | None = None,
        body: str = "",
        open_in_editor: bool = False,
    ) -> tuple[bool, str, Path | None]:
        repo = self._repo()
        if repo is None:
            return False, "Kein Projekt geöffnet — `taxo/` erfordert einen Projektordner.", None
        try:
            card = repo.create_card(title=title, kind=kind, meta=meta, body=body)
        except Exception as exc:
            return False, f"Zettel konnte nicht angelegt werden: {exc}", None

        if self._panel is not None:
            self._panel.refresh(select_card_id=card.card_id)
            if open_in_editor:
                self._panel.open_card_editor(card.card_id)

        return True, f"Zettel „{card.title}“ ({card.path.name}) in taxo/ angelegt.", card.path


# ---------------------------------------------------------------------------
# Gemeinsames Theme-QSS für Panel & Zettel-Editor-Dialog
# ---------------------------------------------------------------------------


def _build_taxo_theme_qss(theme: Any, root_selector: str) -> str:
    """Erzeugt Theme-konformes QSS (analog zu `LexiconPanel.apply_theme`) für dunkle & helle Themes."""
    if theme is None:
        return ""
    toolbar_bg = getattr(theme, "toolbar_bg", "#F5F5F5")
    toolbar_fg = getattr(theme, "toolbar_fg", "#222222")
    toolbar_border = getattr(theme, "toolbar_border", "#CCCCCC")
    comment_fg = getattr(theme, "comment_fg", "#777777")
    input_bg = getattr(theme, "input_bg", "#FFFFFF")
    input_fg = getattr(theme, "input_fg", "#222222")
    button_bg = getattr(theme, "button_bg", "#E8E8E8")
    button_hover = getattr(theme, "button_hover", "#DCDCDC")
    button_checked = getattr(theme, "button_checked", "#D0D0D0")

    return f"""
        {root_selector} {{
            background-color: {toolbar_bg};
            color: {toolbar_fg};
        }}
        {root_selector} QWidget {{
            color: {toolbar_fg};
        }}
        {root_selector} QScrollArea,
        {root_selector} QScrollArea > QWidget > QWidget {{
            background-color: {toolbar_bg};
            color: {toolbar_fg};
        }}
        {root_selector} QLabel {{
            color: {toolbar_fg};
            background-color: transparent;
        }}
        {root_selector} QLabel#taxoHeader {{
            color: {toolbar_fg};
            font-size: 12.5px;
            font-weight: bold;
        }}
        {root_selector} QLabel#taxoSub {{
            color: {comment_fg};
            font-size: 11px;
        }}
        {root_selector} QLabel#taxoHint {{
            color: {toolbar_fg};
            background-color: {button_bg};
            border: 1px solid {toolbar_border};
            border-radius: 4px;
            padding: 4px 6px;
            font-size: 11px;
        }}
        {root_selector} QLineEdit,
        {root_selector} QPlainTextEdit,
        {root_selector} QComboBox,
        {root_selector} QListWidget,
        {root_selector} QTreeWidget {{
            background-color: {input_bg};
            color: {input_fg};
            border: 1px solid {toolbar_border};
            border-radius: 4px;
            padding: 3px 6px;
            font-size: 11.5px;
            selection-background-color: {button_checked};
            selection-color: {toolbar_fg};
        }}
        {root_selector} QTreeWidget::item,
        {root_selector} QListWidget::item {{
            padding: 3px 4px;
            color: {input_fg};
        }}
        {root_selector} QTreeWidget::item:selected,
        {root_selector} QListWidget::item:selected {{
            background-color: {button_checked};
            color: {toolbar_fg};
        }}
        {root_selector} QTreeWidget::item:hover:!selected,
        {root_selector} QListWidget::item:hover:!selected {{
            background-color: {button_hover};
            color: {toolbar_fg};
        }}
        {root_selector} QHeaderView::section {{
            background-color: {toolbar_bg};
            color: {toolbar_fg};
            border: none;
            border-bottom: 1px solid {toolbar_border};
            padding: 3px 6px;
            font-weight: bold;
            font-size: 11px;
        }}
        {root_selector} QPushButton {{
            background-color: {button_bg};
            color: {toolbar_fg};
            border: 1px solid {toolbar_border};
            border-radius: 4px;
            padding: 4px 8px;
            font-size: 11.5px;
        }}
        {root_selector} QPushButton:hover {{
            background-color: {button_hover};
        }}
        {root_selector} QPushButton:checked {{
            background-color: {button_checked};
            font-weight: bold;
        }}
        {root_selector} QPushButton:disabled {{
            color: {comment_fg};
        }}
        {root_selector} QPushButton[flat="true"] {{
            background-color: transparent;
            border: none;
            color: {toolbar_fg};
            padding: 2px 4px;
        }}
        {root_selector} QPushButton[flat="true"]:hover {{
            background-color: {button_hover};
        }}
        {root_selector} QCheckBox {{
            color: {toolbar_fg};
            spacing: 6px;
        }}
        {root_selector} QComboBox::drop-down {{
            border: none;
        }}
        {root_selector} QSplitter::handle:vertical {{
            background-color: {toolbar_border};
            height: 4px;
            margin: 2px 12px;
            border-radius: 2px;
        }}
        {root_selector} QSplitter::handle:vertical:hover {{
            background-color: {button_checked};
        }}
        {root_selector} QScrollBar:vertical {{
            background: {toolbar_bg};
            width: 10px;
            margin: 0px;
            border: none;
        }}
        {root_selector} QScrollBar::handle:vertical {{
            background: {toolbar_border};
            border-radius: 4px;
            min-height: 24px;
            margin: 1px;
        }}
        {root_selector} QScrollBar::handle:vertical:hover {{
            background: {button_hover};
        }}
        {root_selector} QScrollBar::add-line:vertical,
        {root_selector} QScrollBar::sub-line:vertical {{
            height: 0px;
            border: none;
        }}
        {root_selector} QScrollBar::add-page:vertical,
        {root_selector} QScrollBar::sub-page:vertical {{
            background: transparent;
        }}
        {root_selector} QScrollBar:horizontal {{
            background: {toolbar_bg};
            height: 10px;
            margin: 0px;
            border: none;
        }}
        {root_selector} QScrollBar::handle:horizontal {{
            background: {toolbar_border};
            border-radius: 4px;
            min-width: 24px;
            margin: 1px;
        }}
        {root_selector} QScrollBar::handle:horizontal:hover {{
            background: {button_hover};
        }}
        {root_selector} QScrollBar::add-line:horizontal,
        {root_selector} QScrollBar::sub-line:horizontal {{
            width: 0px;
            border: none;
        }}
        {root_selector} QScrollBar::add-page:horizontal,
        {root_selector} QScrollBar::sub-page:horizontal {{
            background: transparent;
        }}
        {root_selector} QAbstractScrollArea::corner {{
            background: {toolbar_bg};
        }}
    """


# ---------------------------------------------------------------------------
# Dialog-Wrapper für den Profil-Zettel-Editor (Etappe 2)
# ---------------------------------------------------------------------------


class TaxoCardEditorDialog(QDialog):
    """Modaler, maximierbarer Dialog rund um das entkoppelte `TaxoCardEditor`-Widget."""

    def __init__(
        self,
        repo: TaxoRepository,
        card: TaxoCard,
        known_cards: list[TaxoCardReference],
        theme: Any = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repo = repo
        self.card = card
        self.saved = False

        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.setSizeGripEnabled(True)
        self.setWindowTitle(f"Zettel bearbeiten — {card.title} ({card.rel_path})")
        self.setMinimumSize(680, 520)
        self.resize(920, 720)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        info_bar = QHBoxLayout()
        self.lbl_file = QLabel(f"<code>{card.rel_path}</code> · ID: <code>{card.card_id}</code>")
        self.lbl_file.setObjectName("taxoSub")
        self.btn_rename = QPushButton("ID/Datei umbenennen…")
        self.btn_rename.setToolTip("Dateiname & kanonische ID ändern (inkl. optionaler parent:-Aktualisierung)")
        self.btn_rename.clicked.connect(self._on_rename_clicked)
        info_bar.addWidget(self.lbl_file, 1)
        info_bar.addWidget(self.btn_rename)
        layout.addLayout(info_bar)

        schema = repo.load_profile_schema()
        self.editor = TaxoCardEditor(profile=schema, parent=self)
        self.editor.set_known_cards(known_cards)
        self.editor.load_text(card.raw_text, card_id=card.card_id)
        self.editor.save_requested.connect(self._on_save)
        layout.addWidget(self.editor, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_ok = QPushButton("Speichern & Schließen")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._on_save_and_close)
        self.btn_close = QPushButton("Schließen")
        self.btn_close.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_ok)
        btn_row.addWidget(self.btn_close)
        layout.addLayout(btn_row)

        if theme is not None:
            self.apply_theme(theme)

    def apply_theme(self, theme: Any) -> None:
        qss = _build_taxo_theme_qss(theme, "TaxoCardEditorDialog")
        if qss:
            self.setStyleSheet(qss)

    def _on_save(self, raw_text: str) -> None:
        try:
            self.card = self._repo.save_card_raw(self.card.path, raw_text)
            self.editor.mark_clean()
            self.saved = True
            self.setWindowTitle(f"Zettel bearbeiten — {self.card.title} ({self.card.rel_path})")
        except Exception as exc:
            QMessageBox.warning(self, "Fehler beim Speichern", str(exc))

    def _on_save_and_close(self) -> None:
        self._on_save(self.editor.to_text())
        if self.saved:
            self.accept()

    def _confirm_discard_or_save(self) -> bool:
        """Fragt bei ungespeicherten Änderungen freundlich nach (True = Schließen erlaubt)."""
        if not self.editor.is_dirty():
            return True
        ans = QMessageBox.question(
            self,
            "Ungespeicherte Änderungen",
            f"Der Zettel „{self.card.title}“ enthält ungespeicherte Änderungen.\n"
            "Möchtest du vor dem Schließen speichern?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if ans == QMessageBox.StandardButton.Save:
            self._on_save(self.editor.to_text())
            return not self.editor.is_dirty()
        if ans == QMessageBox.StandardButton.Discard:
            self.editor.mark_clean()
            return True
        return False

    def reject(self) -> None:
        if not self._confirm_discard_or_save():
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if not self._confirm_discard_or_save():
            event.ignore()
            return
        super().closeEvent(event)

    def _on_rename_clicked(self) -> None:
        new_stem, ok = QInputDialog.getText(
            self,
            "Dateiname / ID umbenennen",
            "Neuer Dateistamm (ohne .taxo):",
            text=self.card.path.stem,
        )
        if not ok or not new_stem.strip():
            return
        if self.editor.is_dirty():
            self._on_save(self.editor.to_text())
        try:
            self.card = self._repo.rename_card_file(
                self.card, new_stem.strip(), update_parent_refs=True
            )
            self.saved = True
            self.lbl_file.setText(
                f"<code>{self.card.rel_path}</code> · ID: <code>{self.card.card_id}</code>"
            )
            self.setWindowTitle(f"Zettel bearbeiten — {self.card.title} ({self.card.rel_path})")
        except Exception as exc:
            QMessageBox.warning(self, "Umbenennen fehlgeschlagen", str(exc))


# ---------------------------------------------------------------------------
# UI-Panel (Grundgerüst Etappe 1; Ausbau Editor/Radar/Migration in Etappen 2–4)
# ---------------------------------------------------------------------------


class TaxoKastenPanel(QWidget):
    """Seitenpanel für den portablen TaxoLang-Notizkasten."""

    def __init__(self, ctx: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.ctx = ctx
        self._loading = False
        self._repo: TaxoRepository | None = None
        self._radar: TaxoChapterRadar | None = None
        self._cards: list[TaxoCard] = []
        self._cards_by_id: dict[str, TaxoCard] = {}

        self._radar_timer = QTimer(self)
        self._radar_timer.setSingleShot(True)
        self._radar_timer.setInterval(650)
        self._radar_timer.timeout.connect(self._update_radar_view)

        self._build_ui()
        initial_theme = getattr(ctx, "theme", None)
        if initial_theme is not None:
            self.apply_theme(initial_theme)
        self.refresh()

    def apply_theme(self, theme: Any) -> None:
        qss = _build_taxo_theme_qss(theme, "TaxoKastenPanel")
        if qss:
            self.setStyleSheet(qss)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # Kopfzeile & Status
        header = QHBoxLayout()
        title_lbl = QLabel("🗂 TaxoLang-Notizkasten")
        title_lbl.setObjectName("taxoHeader")
        header.addWidget(title_lbl)
        header.addStretch(1)
        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setToolTip("Notizkasten neu einlesen")
        self.btn_refresh.setFixedWidth(28)
        self.btn_refresh.clicked.connect(lambda: self.refresh())
        header.addWidget(self.btn_refresh)
        root.addLayout(header)

        # Engine-Hinweis (nur sichtbar, wenn kein TaxoLang-Backend aktiv ist)
        self.lbl_backend_hint = QLabel()
        self.lbl_backend_hint.setObjectName("taxoHint")
        self.lbl_backend_hint.setWordWrap(True)
        self.lbl_backend_hint.setVisible(False)
        root.addWidget(self.lbl_backend_hint)

        # Leerzustand für Projekte ohne taxo/
        self.empty_box = QWidget()
        empty_l = QVBoxLayout(self.empty_box)
        empty_l.setContentsMargins(4, 12, 4, 12)
        empty_l.setSpacing(8)
        self.lbl_empty = QLabel(
            "Dieses Projekt enthält noch keinen <code>taxo/</code>-Notizkasten.\n"
            "Lege deinen ersten Zettel an oder kopiere Einträge aus einer bestehenden Sammlung."
        )
        self.lbl_empty.setWordWrap(True)
        empty_l.addWidget(self.lbl_empty)

        btn_row_empty = QHBoxLayout()
        self.btn_init_card = QPushButton("+ Ersten Zettel anlegen")
        self.btn_init_card.clicked.connect(self.create_new_card_interactive)
        self.btn_init_copy = QPushButton("📥 Aus Sammlung kopieren")
        self.btn_init_copy.clicked.connect(self.copy_from_collection_interactive)
        btn_row_empty.addWidget(self.btn_init_card)
        btn_row_empty.addWidget(self.btn_init_copy)
        empty_l.addLayout(btn_row_empty)

        self.btn_init_migrate = QPushButton("🔄 Aus Lexikon & Zeitschiene übernehmen")
        self.btn_init_migrate.setToolTip(
            "Übernimmt Einträge aus lexikon.yaml und zeitschiene.yaml verlustfrei in taxo/ (Originale bleiben erhalten)"
        )
        self.btn_init_migrate.clicked.connect(self.migrate_yaml_interactive)
        self.btn_init_migrate.setVisible(False)
        empty_l.addWidget(self.btn_init_migrate)

        empty_l.addStretch(1)
        root.addWidget(self.empty_box)

        # Hauptbereich (wenn taxo/ existiert)
        self.main_box = QWidget()
        main_l = QVBoxLayout(self.main_box)
        main_l.setContentsMargins(0, 0, 0, 0)
        main_l.setSpacing(6)

        # Aktionsleiste
        act_row = QHBoxLayout()
        self.btn_new = QPushButton("+ Zettel")
        self.btn_new.setToolTip("Neuen .taxo-Zettel im Projekt anlegen")
        self.btn_new.clicked.connect(self.create_new_card_interactive)
        self.btn_edit = QPushButton("✏ Bearbeiten")
        self.btn_edit.setToolTip("Ausgewählten Zettel im Profil-Formular bearbeiten")
        self.btn_edit.setEnabled(False)
        self.btn_edit.clicked.connect(self._edit_selected_card)
        self.btn_insert = QPushButton("⬇ Einfügen")
        self.btn_insert.setToolTip("Zettel als Djot-Steckbrief, Glossareintrag oder {% @ID %}-Anker einfügen")
        self.btn_insert.setEnabled(False)
        self.btn_insert.clicked.connect(self._show_insert_menu)
        self.btn_copy = QPushButton("📥 Sammlung")
        self.btn_copy.setToolTip("Zettel (inkl. Bild-Suffixe) als Kopie aus einer Sammlung übernehmen")
        self.btn_copy.clicked.connect(self.copy_from_collection_interactive)
        self.btn_more = QPushButton("⋯")
        self.btn_more.setFixedWidth(28)
        self.btn_more.setToolTip("Weitere Aktionen: Migration aus Lexikon/Zeitschiene & Glossar-Export")
        self.btn_more.clicked.connect(self._show_more_menu)
        act_row.addWidget(self.btn_new)
        act_row.addWidget(self.btn_edit)
        act_row.addWidget(self.btn_insert)
        act_row.addWidget(self.btn_copy)
        act_row.addStretch(1)
        act_row.addWidget(self.btn_more)
        main_l.addLayout(act_row)

        # Suche, Sicht & Typ-Filter
        filter_row = QHBoxLayout()
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Zettel suchen (Titel, ~Alias, Inhalt)…")
        self.ed_search.setClearButtonEnabled(True)
        self.ed_search.textChanged.connect(self._on_filter_changed)
        self.cmb_view = QComboBox()
        self.cmb_view.addItem("🌳 Baum", "tree")
        self.cmb_view.addItem("🏷 Kategorie", "kind")
        self.cmb_view.addItem("⏳ Chronologie", "chrono")
        self.cmb_view.setToolTip("Sicht auf den Notizkasten umschalten")
        self.cmb_view.currentIndexChanged.connect(self._on_filter_changed)
        self.cmb_kind = QComboBox()
        self.cmb_kind.addItem("Alle Typen", "")
        self.cmb_kind.currentIndexChanged.connect(self._on_filter_changed)
        filter_row.addWidget(self.ed_search, 2)
        filter_row.addWidget(self.cmb_view, 1)
        filter_row.addWidget(self.cmb_kind, 1)
        main_l.addLayout(filter_row)

        # Baumansicht (Mehrfachauswahl für Überschneidungs-Filter + Rechtsklick-Menü)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Zettel", "Typ"])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setRootIsDecorated(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_tree_context_menu)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        main_l.addWidget(self.tree, 3)

        # Kapitel- & Abschnitts-Radar (Einzelzettel oder Gemeinsame Auftritte)
        self.lbl_radar_hdr = QLabel("<b>🧭 Kapitel-Radar</b>")
        main_l.addWidget(self.lbl_radar_hdr)

        self.radar_list = QListWidget()
        self.radar_list.setMaximumHeight(140)
        self.radar_list.setToolTip("Klick oder Doppelklick springt direkt zur Stelle im Manuskript")
        self.radar_list.itemClicked.connect(self._on_radar_item_activated)
        self.radar_list.itemDoubleClicked.connect(self._on_radar_item_activated)
        main_l.addWidget(self.radar_list, 1)

        # Kompakte Vorschau
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("Zettel auswählen, um Inhalt und Metadaten zu sehen…")
        self.preview.setMaximumHeight(110)
        main_l.addWidget(self.preview, 1)

        self.lbl_footer = QLabel("")
        self.lbl_footer.setObjectName("taxoSub")
        main_l.addWidget(self.lbl_footer)

        root.addWidget(self.main_box, 1)

    def _current_project_root(self) -> Path | None:
        proj = getattr(self.ctx, "project", None)
        if proj is None:
            return None
        root = getattr(proj, "root_dir", None) or getattr(proj, "root", None)
        return Path(root).resolve() if root else None

    def refresh(self, *, select_card_id: str | None = None) -> None:
        self._loading = True
        try:
            root = self._current_project_root()
            if root is None:
                self._repo = None
                self._radar = None
                self._cards = []
                self._cards_by_id = {}
                self.radar_list.clear()
                self.lbl_backend_hint.setVisible(False)
                self.empty_box.setVisible(True)
                self.main_box.setVisible(False)
                self.lbl_empty.setText(
                    "Kein Buchprojekt geöffnet.\n"
                    "Öffne ein Projekt, um den portablen <code>taxo/</code>-Notizkasten zu nutzen."
                )
                self.btn_init_card.setEnabled(False)
                self.btn_init_copy.setEnabled(False)
                self.btn_init_migrate.setVisible(False)
                return

            self._repo = TaxoRepository(root)
            if self._radar is None or self._radar.project_root != root:
                self._radar = TaxoChapterRadar(root)
            info = self._repo.backend_info()
            if info.mode == "none":
                self.lbl_backend_hint.setText(
                    "Hinweis: Weder PyO3-Modul <code>taxolang</code> noch <code>taxo.exe</code> gefunden — "
                    "Notizkasten läuft im kompatiblen Python-Basismodus."
                )
                self.lbl_backend_hint.setVisible(True)
            else:
                self.lbl_backend_hint.setVisible(False)

            if not self._repo.exists():
                self._cards = []
                self._cards_by_id = {}
                self.empty_box.setVisible(True)
                self.main_box.setVisible(False)
                self.lbl_empty.setText(
                    "Dieses Projekt enthält noch keinen <code>taxo/</code>-Notizkasten.\n"
                    "Lege deinen ersten Zettel an oder kopiere Einträge aus einer bestehenden Sammlung."
                )
                self.btn_init_card.setEnabled(True)
                self.btn_init_copy.setEnabled(True)
                has_legacy = (root / "lexikon.yaml").is_file() or (root / "zeitschiene.yaml").is_file()
                self.btn_init_migrate.setVisible(has_legacy)
                return

            self.empty_box.setVisible(False)
            self.main_box.setVisible(True)
            self._cards = self._repo.load_all()
            self._cards_by_id = {c.card_id: c for c in self._cards}
            self._sync_ghostwriter_words()
            self._rebuild_kind_filter()
            self._rebuild_tree(select_card_id=select_card_id)
            self.lbl_footer.setText(f"{len(self._cards)} Zettel · Engine: {info.mode}")
        finally:
            self._loading = False
        self._on_selection_changed()

    def _rebuild_kind_filter(self) -> None:
        current = self.cmb_kind.currentData() or ""
        kinds = sorted({c.kind for c in self._cards if c.kind}, key=str.casefold)
        self.cmb_kind.blockSignals(True)
        try:
            self.cmb_kind.clear()
            self.cmb_kind.addItem("Alle Typen", "")
            for k in kinds:
                self.cmb_kind.addItem(k, k)
            idx = self.cmb_kind.findData(current)
            self.cmb_kind.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.cmb_kind.blockSignals(False)

    def _sync_ghostwriter_words(self) -> None:
        if not self._cards or not hasattr(self.ctx, "add_completer_words"):
            return
        words = extract_completer_words(self._cards)
        if words:
            try:
                self.ctx.add_completer_words(words)
            except Exception:
                pass

    def _rebuild_tree(self, *, select_card_id: str | None = None) -> None:
        self.tree.clear()
        if self._repo is None:
            return
        query = self.ed_search.text().strip()
        kind_filter = str(self.cmb_kind.currentData() or "")
        view_mode = str(self.cmb_view.currentData() or "tree")

        visible_cards = [c for c in self._cards if c.matches_query(query, kind_filter)]
        visible_ids = {c.card_id for c in visible_cards}

        if view_mode == "chrono":
            self.tree.setHeaderLabels(["Zettel", "Datum / Zeitraum"])
            for card in sorted(visible_cards, key=chronological_sort_key):
                d_lbl = card_date_label(card) or "—"
                item = QTreeWidgetItem([card.title, d_lbl])
                item.setData(0, Qt.ItemDataRole.UserRole, card.card_id)
                self.tree.addTopLevelItem(item)
                if select_card_id and card.card_id == select_card_id:
                    self.tree.setCurrentItem(item)
            self.tree.resizeColumnToContents(0)
            return

        self.tree.setHeaderLabels(["Zettel", "Typ"])

        if view_mode == "kind":
            by_kind: dict[str, list[TaxoCard]] = {}
            for card in visible_cards:
                by_kind.setdefault(card.kind or "Sonstiges", []).append(card)
            for kname in sorted(by_kind.keys(), key=str.casefold):
                group_item = QTreeWidgetItem([f"{kname} ({len(by_kind[kname])})", ""])
                group_item.setData(0, Qt.ItemDataRole.UserRole, "")
                self.tree.addTopLevelItem(group_item)
                for card in sorted(by_kind[kname], key=lambda c: c.title.casefold()):
                    child = QTreeWidgetItem([card.title, card.kind])
                    child.setData(0, Qt.ItemDataRole.UserRole, card.card_id)
                    group_item.addChild(child)
                    if select_card_id and card.card_id == select_card_id:
                        self.tree.setCurrentItem(child)
            self.tree.expandAll()
            self.tree.resizeColumnToContents(0)
            return

        if query or kind_filter:
            # Bei aktivem Filter: flache, direkt lesbare Trefferliste
            for card in visible_cards:
                item = QTreeWidgetItem([card.title, card.kind])
                item.setData(0, Qt.ItemDataRole.UserRole, card.card_id)
                self.tree.addTopLevelItem(item)
                if select_card_id and card.card_id == select_card_id:
                    self.tree.setCurrentItem(item)
            self.tree.resizeColumnToContents(0)
            return

        tree_data = self._repo.build_hierarchy(self._cards)
        nodes: dict[str, Any] = tree_data.get("nodes") or {}
        roots: list[str] = list(tree_data.get("roots") or [])

        placed: set[str] = set()

        def _add_node(nid: str, parent_item: QTreeWidgetItem | None, trail: set[str]) -> None:
            if nid in trail:
                return
            node = nodes.get(nid)
            if not isinstance(node, dict):
                return
            card = self._cards_by_id.get(nid)
            label = card.title if card is not None else f"({node.get('display_name') or nid})"
            kind = card.kind if card is not None else "—"
            item = QTreeWidgetItem([label, kind])
            if card is not None:
                item.setData(0, Qt.ItemDataRole.UserRole, card.card_id)
            else:
                item.setData(0, Qt.ItemDataRole.UserRole, "")

            if parent_item is None:
                self.tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)

            placed.add(nid)
            if select_card_id and nid == select_card_id:
                self.tree.setCurrentItem(item)

            next_trail = trail | {nid}
            for child_id in sorted(node.get("children") or []):
                _add_node(child_id, item, next_trail)

        for rid in sorted(roots):
            _add_node(rid, None, set())

        # Zettel, die nicht über roots erreichbar waren (z. B. reine Zyklen)
        for cid in sorted(visible_ids - placed):
            card = self._cards_by_id[cid]
            item = QTreeWidgetItem([card.title, card.kind])
            item.setData(0, Qt.ItemDataRole.UserRole, card.card_id)
            self.tree.addTopLevelItem(item)
            if select_card_id and cid == select_card_id:
                self.tree.setCurrentItem(item)

        self.tree.expandAll()
        self.tree.resizeColumnToContents(0)

    def _on_filter_changed(self) -> None:
        if self._loading:
            return
        self._rebuild_tree()

    def selected_card_ids(self) -> list[str]:
        ids: list[str] = []
        for item in self.tree.selectedItems():
            cid = str(item.data(0, Qt.ItemDataRole.UserRole) or "").strip()
            if cid and cid not in ids:
                ids.append(cid)
        return ids

    def _on_selection_changed(self) -> None:
        if self._loading:
            return
        ids = self.selected_card_ids()
        self.btn_edit.setEnabled(len(ids) == 1)
        self.btn_insert.setEnabled(len(ids) == 1)
        if not ids:
            self.preview.setPlainText("")
        elif len(ids) == 1:
            card = self._cards_by_id.get(ids[0])
            if card is not None:
                self.preview.setPlainText(card.raw_text)
        else:
            titles = [self._cards_by_id[cid].title for cid in ids if cid in self._cards_by_id]
            self.preview.setPlainText(
                f"{len(titles)} Zettel ausgewählt:\n• " + "\n• ".join(titles)
            )
        self._update_radar_view()

    def _current_live_override(self) -> tuple[Path, str] | None:
        doc = getattr(self.ctx, "current_doc", None)
        doc_path = getattr(doc, "path", None) if doc is not None else None
        if doc_path and str(doc_path).lower().endswith(".dj"):
            try:
                return (Path(doc_path), self.ctx.get_text())
            except Exception:
                return None
        return None

    def schedule_radar_refresh(self, *, invalidate_path: Path | None = None) -> None:
        if self._radar is not None and invalidate_path is not None:
            self._radar.invalidate(invalidate_path)
        if not self._cards or not self.selected_card_ids():
            return
        self._radar_timer.start()

    def _update_radar_view(self) -> None:
        self.radar_list.clear()
        ids = self.selected_card_ids()
        if self._radar is None or not ids:
            self.lbl_radar_hdr.setText("<b>🧭 Kapitel-Radar</b>")
            return

        live = self._current_live_override()
        if len(ids) == 1:
            card = self._cards_by_id.get(ids[0])
            if card is None:
                return
            hits = self._radar.scan_card(card, live_override=live)
            self.lbl_radar_hdr.setText(f"<b>🧭 Kapitel-Radar ({len(hits)} Abschnitte)</b>")
            if not hits:
                empty_it = QListWidgetItem("Keine Erwähnung im Manuskript gefunden.")
                empty_it.setFlags(Qt.ItemFlag.NoItemFlags)
                self.radar_list.addItem(empty_it)
                return
            for hit in hits:
                badge = "⚓" if hit.kind == "anchor" else "📝"
                chap = Path(hit.rel_path).name
                label = f"{badge} {chap} › {hit.heading} (Z. {hit.hit_line})"
                it = QListWidgetItem(label)
                it.setToolTip(f"{hit.rel_path} · Treffer: {hit.matched_text}")
                it.setData(Qt.ItemDataRole.UserRole, hit)
                self.radar_list.addItem(it)
            return

        selected_cards = [self._cards_by_id[cid] for cid in ids if cid in self._cards_by_id]
        co_secs = self._radar.find_co_occurrences(selected_cards, live_override=live)
        self.lbl_radar_hdr.setText(
            f"<b>🔗 Gemeinsame Auftritte ({len(co_secs)} Abschnitte · {len(selected_cards)} Zettel)</b>"
        )
        if not co_secs:
            empty_it = QListWidgetItem("Keine gemeinsamen Abschnitte gefunden.")
            empty_it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.radar_list.addItem(empty_it)
            return
        for co in co_secs:
            chap = Path(co.section.rel_path).name
            hit = co.first_hit
            line_no = hit.hit_line if hit else co.section.start_line
            it = QListWidgetItem(f"🔗 {chap} › {co.section.heading} (Z. {line_no})")
            it.setToolTip(f"{co.section.rel_path} · Alle {len(selected_cards)} Zettel vorhanden")
            it.setData(Qt.ItemDataRole.UserRole, hit or co.section)
            self.radar_list.addItem(it)

    def _on_radar_item_activated(self, item: QListWidgetItem) -> None:
        payload = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(payload, RadarHit):
            self._jump_to_manuscript(payload.file_path, payload.hit_offset, payload.match_length)
        elif isinstance(payload, SectionSlice):
            self._jump_to_manuscript(payload.file_path, payload.start_offset, 0)

    def _jump_to_manuscript(self, path: Path, start: int, length: int) -> None:
        win = getattr(self.ctx, "window", None)
        if win is not None and hasattr(win, "_jump_to_match"):
            win._jump_to_match(path, max(0, int(start)), max(0, int(length)))
            return
        if win is not None and hasattr(win, "load_document"):
            cur = getattr(win, "current_doc", None)
            if cur is None or getattr(cur, "path", None) != path:
                win.load_document(path)
        ed = getattr(self.ctx, "editor", None)
        if ed is not None:
            cursor = ed.textCursor()
            max_pos = len(ed.toPlainText())
            pos = max(0, min(int(start), max_pos))
            end = max(pos, min(pos + max(0, int(length)), max_pos))
            cursor.setPosition(pos)
            if end > pos:
                cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            ed.setTextCursor(cursor)
            ed.centerCursor()
            ed.setFocus()

    def _show_insert_menu(self) -> None:
        ids = self.selected_card_ids()
        if len(ids) != 1:
            return
        card = self._cards_by_id.get(ids[0])
        if card is None:
            return
        menu = QMenu(self)
        act_box = menu.addAction("📋 Kompakter Steckbrief (::: infobox)")
        act_box.triggered.connect(lambda: self._insert_card_into_editor(card, "steckbrief"))
        act_gloss = menu.addAction("📖 Glossareintrag (: Begriff)")
        act_gloss.triggered.connect(lambda: self._insert_card_into_editor(card, "glossar"))
        act_anchor = menu.addAction(f"⚓ Unsichtbarer Radar-Anker ({{% @{card.card_id} %}})")
        act_anchor.triggered.connect(lambda: self._insert_card_into_editor(card, "anker"))
        menu.exec(self.btn_insert.mapToGlobal(self.btn_insert.rect().bottomLeft()))

    def _insert_card_into_editor(self, card: TaxoCard, style: str) -> None:
        snippet = render_card_as_djot(card, style=style)
        if hasattr(self.ctx, "insert_text"):
            self.ctx.insert_text(snippet)
            if hasattr(self.ctx, "show_status"):
                self.ctx.show_status(f"Zettel „{card.title}“ ({style}) eingefügt.", 3000)
            self.schedule_radar_refresh()

    def _edit_selected_card(self) -> None:
        ids = self.selected_card_ids()
        if len(ids) == 1:
            self.open_card_editor(ids[0])

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        cid = str(item.data(0, Qt.ItemDataRole.UserRole) or "").strip()
        if cid:
            self.open_card_editor(cid)

    def _on_tree_context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        cid = str(item.data(0, Qt.ItemDataRole.UserRole) or "").strip()
        card = self._cards_by_id.get(cid)
        if card is None:
            return

        menu = QMenu(self)
        act_edit = menu.addAction("✏ Bearbeiten…")
        act_edit.triggered.connect(lambda: self.open_card_editor(card.card_id))

        sub_ins = menu.addMenu("⬇ Ins Manuskript einfügen")
        sub_ins.addAction("📋 Kompakter Steckbrief (::: infobox)").triggered.connect(
            lambda: self._insert_card_into_editor(card, "steckbrief")
        )
        sub_ins.addAction("📖 Glossareintrag (: Begriff)").triggered.connect(
            lambda: self._insert_card_into_editor(card, "glossar")
        )
        sub_ins.addAction(f"⚓ Radar-Anker ({{% @{card.card_id} %}})").triggered.connect(
            lambda: self._insert_card_into_editor(card, "anker")
        )

        menu.addSeparator()
        act_folder = menu.addAction("📂 Im Datei-Explorer öffnen")
        act_folder.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(card.path.parent)))
        )
        act_del = menu.addAction("🗑 Zettel löschen…")
        act_del.triggered.connect(lambda: self._delete_card_interactive(card))

        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _delete_card_interactive(self, card: TaxoCard) -> None:
        if self._repo is None:
            return
        media_note = (
            f"\n(Inkl. {len(card.media_files)} zugehöriger Mediendatei(en).)"
            if card.media_files
            else ""
        )
        ans = QMessageBox.question(
            self,
            "Zettel löschen",
            f"Soll der Zettel „{card.title}“ ({card.rel_path}) wirklich gelöscht werden?{media_note}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self._repo.delete_card(card, delete_media=True)
        except Exception as exc:
            QMessageBox.warning(self, "Löschen fehlgeschlagen", str(exc))
            return
        self.refresh()
        if hasattr(self.ctx, "show_status"):
            self.ctx.show_status(f"Zettel „{card.title}“ gelöscht.", 3500)

    def open_card_editor(self, card_id: str) -> None:
        """Öffnet den profilgesteuerten `TaxoCardEditor` für den gewählten Zettel."""
        if self._repo is None:
            return
        card = self._cards_by_id.get(card_id)
        if card is None:
            return
        known = [TaxoCardReference(c.card_id, c.title, c.kind) for c in self._cards]
        theme = getattr(self.ctx, "theme", None)
        dlg = TaxoCardEditorDialog(self._repo, card, known, theme=theme, parent=self)
        dlg.exec()
        if dlg.saved:
            self.refresh(select_card_id=dlg.card.card_id)
            if hasattr(self.ctx, "show_status"):
                self.ctx.show_status(f"Zettel „{dlg.card.title}“ gespeichert.", 3500)

    def create_new_card_interactive(self) -> None:
        root = self._current_project_root()
        if root is None:
            QMessageBox.information(
                self,
                "TaxoLang-Notizkasten",
                "Bitte öffne zuerst ein Buchprojekt, bevor du einen Zettel anlegst.",
            )
            return

        title, ok = QInputDialog.getText(self, "Neuer Zettel", "Titel des Zettels:")
        if not ok or not title.strip():
            return

        kinds = ["Person", "Ort", "Zeit", "Glossar", "Quelle"]
        kind, ok_k = QInputDialog.getItem(self, "Zettel-Typ", "Kategorie / Typ:", kinds, 0, True)
        if not ok_k:
            return

        repo = TaxoRepository(root)
        try:
            card = repo.create_card(title=title.strip(), kind=kind.strip() or "Glossar")
        except Exception as exc:
            QMessageBox.warning(self, "Fehler beim Anlegen", str(exc))
            return

        self.refresh(select_card_id=card.card_id)
        if hasattr(self.ctx, "show_status"):
            self.ctx.show_status(f"Zettel „{card.title}“ in taxo/ angelegt.", 3500)
        self.open_card_editor(card.card_id)

    def copy_from_collection_interactive(self) -> None:
        root = self._current_project_root()
        if root is None:
            QMessageBox.information(
                self,
                "TaxoLang-Notizkasten",
                "Bitte öffne zuerst ein Buchprojekt.",
            )
            return

        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Zettel aus Sammlung ins Projekt kopieren",
            str(root.parent),
            "TaxoLang-Zettel (*.taxo)",
        )
        if not paths:
            return

        repo = TaxoRepository(root)
        copied_count = 0
        media_count = 0
        last_id: str | None = None
        errors: list[str] = []

        for raw_p in paths:
            try:
                card, media = repo.copy_card_from_collection(Path(raw_p))
                copied_count += 1
                media_count += len(media)
                last_id = card.card_id
            except Exception as exc:
                errors.append(f"{Path(raw_p).name}: {exc}")

        self.refresh(select_card_id=last_id)
        if hasattr(self.ctx, "show_status") and copied_count:
            extra = f" (+ {media_count} Mediendatei(en))" if media_count else ""
            self.ctx.show_status(
                f"{copied_count} Zettel in den Projekt-Ordner taxo/ kopiert{extra}.",
                4500,
            )
        if errors:
            QMessageBox.warning(
                self,
                "Teilweise fehlgeschlagen",
                "Einige Dateien konnten nicht kopiert werden:\n" + "\n".join(errors),
            )

    def _show_more_menu(self) -> None:
        menu = QMenu(self)
        act_mig = menu.addAction("🔄 Aus Lexikon & Zeitschiene übernehmen…")
        act_mig.triggered.connect(self.migrate_yaml_interactive)
        act_gl = menu.addAction("📖 Glossar exportieren (glossar.dj)…")
        act_gl.triggered.connect(self.export_glossary_interactive)
        menu.exec(self.btn_more.mapToGlobal(self.btn_more.rect().bottomLeft()))

    def migrate_yaml_interactive(self) -> None:
        root = self._current_project_root()
        if root is None:
            QMessageBox.information(self, "Migration", "Bitte öffne zuerst ein Buchprojekt.")
            return
        has_lex = (root / "lexikon.yaml").is_file()
        has_tl = (root / "zeitschiene.yaml").is_file()
        if not has_lex and not has_tl:
            QMessageBox.information(
                self,
                "Migration",
                "Im aktuellen Projekt wurden weder lexikon.yaml noch zeitschiene.yaml gefunden.",
            )
            return

        repo = TaxoRepository(root)
        report = migrate_project_yaml_to_taxo(repo, on_conflict="skip")
        self.refresh()
        msg = (
            f"Migration abgeschlossen (Originale blieben unverändert):\n"
            f"• Lexikon: {report.lexicon_created} neu, {report.lexicon_skipped} bereits vorhanden\n"
            f"• Zeitschiene: {report.timeline_created} neu, {report.timeline_skipped} bereits vorhanden"
        )
        if hasattr(self.ctx, "show_status"):
            self.ctx.show_status(
                f"Migration: {report.total_created} Zettel in taxo/ übernommen.", 4500
            )
        QMessageBox.information(self, "Migration abgeschlossen", msg)

    def export_glossary_interactive(self) -> None:
        root = self._current_project_root()
        if root is None or not self._cards:
            QMessageBox.information(self, "Glossar-Export", "Keine Zettel im Notizkasten vorhanden.")
            return
        djot_text = render_glossary_from_cards(self._cards, heading="Glossar", group_by_kind=False)
        if not djot_text.strip():
            QMessageBox.information(
                self,
                "Glossar-Export",
                "Keine Zettel mit Typ 'Glossar' oder `in_glossary: true` gefunden.",
            )
            return
        default_dir = root / "manuskript" if (root / "manuskript").is_dir() else root
        target_str, _ = QFileDialog.getSaveFileName(
            self,
            "Glossar aus Notizkasten speichern",
            str(default_dir / "glossar.dj"),
            "Djot-Dateien (*.dj)",
        )
        if not target_str:
            return
        Path(target_str).write_text(djot_text, encoding="utf-8", newline="\n")
        if hasattr(self.ctx, "show_status"):
            self.ctx.show_status(f"Glossar gespeichert: {Path(target_str).name}", 4000)

    def cleanup(self) -> None:
        self._radar_timer.stop()
        self._cards.clear()
        self._cards_by_id.clear()
        self._repo = None
        self._radar = None


# ---------------------------------------------------------------------------
# Plugin-Einstiegspunkt (Plugin-API v2.1)
# ---------------------------------------------------------------------------


def register(ctx: Any) -> None:
    panel = TaxoKastenPanel(ctx)
    service = TaxoKastenService(ctx, panel=panel)

    ctx.add_panel_tab("right", panel, "🗂 Notizkasten")
    ctx.register_service("taxo_kasten", service)

    def _focus_panel() -> None:
        panel.refresh()
        win = getattr(ctx, "window", None)
        right_tabs = getattr(win, "right_tabs", None)
        if right_tabs is not None:
            idx = right_tabs.indexOf(panel)
            if idx >= 0:
                right_tabs.setCurrentIndex(idx)

    ctx.add_command(
        title="TaxoLang-Notizkasten öffnen",
        callback=_focus_panel,
        keywords="taxo notizkasten zettel zettelkasten wissen",
    )
    ctx.add_command(
        title="TaxoLang: Neuen Zettel anlegen",
        callback=panel.create_new_card_interactive,
        keywords="taxo zettel neu anlegen karteikarte",
    )
    ctx.add_command(
        title="TaxoLang: Zettel aus Sammlung kopieren",
        callback=panel.copy_from_collection_interactive,
        keywords="taxo sammlung kopieren import warenkunde",
    )
    ctx.add_command(
        title="TaxoLang: Aus Lexikon & Zeitschiene migrieren",
        callback=panel.migrate_yaml_interactive,
        keywords="taxo migration lexikon zeitschiene uebernehmen",
    )
    ctx.add_command(
        title="TaxoLang: Glossar aus Notizkasten exportieren",
        callback=panel.export_glossary_interactive,
        keywords="taxo glossar export djot",
    )

    def _on_project_opened(_project: Any) -> None:
        panel.refresh()

    def _on_document_opened(_doc: Any) -> None:
        panel.schedule_radar_refresh()

    def _on_document_saved(doc: Any) -> None:
        p = getattr(doc, "path", None) if doc is not None else None
        panel.schedule_radar_refresh(invalidate_path=Path(p) if p else None)

    def _on_text_changed_debounced(_text: str) -> None:
        panel.schedule_radar_refresh()

    def _on_theme_changed(theme: Any) -> None:
        panel.apply_theme(theme)

    ctx.on("on_project_opened", _on_project_opened)
    ctx.on("on_document_opened", _on_document_opened)
    ctx.on("on_document_saved", _on_document_saved)
    ctx.on("on_text_changed_debounced", _on_text_changed_debounced)
    ctx.on("on_theme_changed", _on_theme_changed)

    def _on_unload() -> None:
        panel.cleanup()

    ctx.on_unload(_on_unload)
