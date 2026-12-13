"""
Einheitliche JSON-Import-Pipeline (`core/import_pipeline.py`) für TaxoLang (.taxo) & Cooklang (.cook).

Architektur (Spec 005, Phase 4):
1. Extraktion: Externe MIT-Binaries (`taxolang.exe` / `taxo.exe`, `cook2json.exe`)
   werden per `subprocess.run(..., creationflags=CREATE_NO_WINDOW)` aufgerufen und
   liefern strukturiertes JSON auf `stdout`.
2. Aufbereitung (Python):
   - TaxoLang: Aufbereitung von `meta`, `sections`, `aliases`, `attributes`, `relations`.
   - Cooklang: Portionsskalierung, Einheiten-Vereinheitlichung sowie optionaler Abgleich
     gegen einen Warenkunde-JSON-Index (inkl. normalisiertem Alias-/Synonym-Matching).
3. Rendering (Jinja2):
   - Rendert das aufbereitete JSON über Templates aus `assets/import_templates/<format>/`
     mit Vorrang für Benutzer-Vorlagen aus `get_user_data_dir() / "import_templates/<format>/"`.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import ChoiceLoader, Environment, FileSystemLoader

from core.settings import APP_NAME, get_user_data_dir
from core.taxolang_engine import (
    TaxoBackendInfo as TaxoBackendInfo,
    TaxoLangError,
    build_tree as _taxo_build_tree,
    builtin_profiles as taxolang_builtin_profiles,
    check_directory as _taxo_check_directory,
    get_backend_info as get_taxolang_backend_info,
    parse_directory as _taxo_parse_directory,
    parse_file as _taxo_parse_file,
    render_tree_mermaid as _taxo_render_tree_mermaid,
    resolve_taxolang_binary,
)

__all__ = [
    "BIN_DIR",
    "IMPORT_TEMPLATES_DIR",
    "ImportPipelineError",
    "TaxoBackendInfo",
    "TemplateEntry",
    "WarenkundeIndex",
    "check_taxolang_directory",
    "enrich_cooklang_with_warenkunde",
    "escape_djot_inline",
    "escape_djot_table_cell",
    "extract_base_servings",
    "extract_cooklang_json",
    "extract_taxolang_collection",
    "extract_taxolang_json",
    "extract_taxolang_mermaid",
    "extract_taxolang_tree",
    "format_quantity",
    "get_taxolang_backend_info",
    "get_user_bin_dir",
    "get_user_import_templates_dir",
    "is_taxolang_list_data",
    "list_import_templates",
    "normalize_term",
    "normalize_unit",
    "parse_quantity",
    "prepare_taxolang_collection_context",
    "prepare_taxolang_context",
    "prepare_taxolang_list_context",
    "render_import_template",
    "render_tree_djot_list",
    "resolve_import_binary",
    "scale_cooklang_recipe",
    "suggest_taxolang_template",
    "taxolang_builtin_profiles",
]

try:
    from core.plugins import get_app_base_dir

    _BASE_DIR = get_app_base_dir()
except Exception:
    _BASE_DIR = Path(__file__).resolve().parent.parent

BIN_DIR = _BASE_DIR / "assets" / "bin"
IMPORT_TEMPLATES_DIR = _BASE_DIR / "assets" / "import_templates"
_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


class ImportPipelineError(RuntimeError):
    """Fehler bei der JSON-Extraktion, Aufbereitung oder dem Template-Rendering."""


@dataclass(frozen=True)
class TemplateEntry:
    name: str
    path: Path
    is_user_override: bool


def get_user_bin_dir() -> Path:
    return get_user_data_dir() / "bin"


def get_user_import_templates_dir() -> Path:
    return get_user_data_dir() / "import_templates"


# ----------------------------------------------------------------------
# 1. Nuitka-sicherer Binary-Resolver & Subprocess-Extraktion
# ----------------------------------------------------------------------
def resolve_import_binary(tool_key: str) -> Path | None:
    """Sucht das passende MIT-CLI-Binary für `'taxolang'` oder `'cooklang'`."""
    key = (tool_key or "").strip().lower()
    is_win = os.name == "nt"

    if key in ("taxolang", "taxo"):
        return resolve_taxolang_binary()
    elif key in ("cooklang", "cook", "cook2json"):
        names = ("cook2json.exe",) if is_win else ("cook2json",)
        dev_candidates = [
            _BASE_DIR.parent / "Kochmaschine" / "assets" / "bin" / ("cook2json.exe" if is_win else "cook2json"),
            _BASE_DIR.parent / "Kochmaschine" / "target" / "release" / ("cook2json.exe" if is_win else "cook2json"),
        ]
    else:
        return None

    search_dirs = [get_user_bin_dir(), BIN_DIR]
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


def _run_json_cli(cmd: list[str], *, cwd: Path | None = None, timeout: int = 20) -> Any:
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
        raise ImportPipelineError(f"Programm nicht gefunden: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ImportPipelineError(f"Zeitüberschreitung beim Ausführen von {Path(cmd[0]).name}.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise ImportPipelineError(err or f"{Path(cmd[0]).name} meldete Fehlercode {proc.returncode}.")

    raw = (proc.stdout or "").strip()
    if not raw:
        raise ImportPipelineError(f"{Path(cmd[0]).name} lieferte keine JSON-Ausgabe.")

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ImportPipelineError(f"Ungültiges JSON von {Path(cmd[0]).name}: {exc}") from exc


def extract_taxolang_json(
    taxo_path: Path,
    *,
    profile_path: Path | None = None,
    profile_spec: str | Path | None = None,
    binary_path: Path | None = None,
    force_cli: bool = False,
) -> dict[str, Any]:
    """Parst eine `.taxo`-, `.taxo.list`- oder `.taxo.inv`-Datei (PyO3 bevorzugt, CLI-Fallback)."""
    effective_profile = profile_spec if profile_spec is not None else profile_path
    try:
        return _taxo_parse_file(
            taxo_path,
            profile_spec=effective_profile,
            force_cli=force_cli,
            binary_path=binary_path,
        )
    except TaxoLangError as exc:
        raise ImportPipelineError(str(exc)) from exc


def extract_taxolang_collection(
    folder_path: Path,
    *,
    profile_spec: str | Path | None = None,
    binary_path: Path | None = None,
    force_cli: bool = False,
) -> dict[str, Any]:
    """Parst einen kompletten TaxoLang-Sammlungsordner rekursiv (`{"profile": ..., "documents": [...]}`)."""
    try:
        return _taxo_parse_directory(
            folder_path,
            profile_spec=profile_spec,
            force_cli=force_cli,
            binary_path=binary_path,
        )
    except TaxoLangError as exc:
        raise ImportPipelineError(str(exc)) from exc


def extract_taxolang_tree(
    folder_path: Path,
    *,
    profile_spec: str | Path | None = None,
    binary_path: Path | None = None,
    force_cli: bool = False,
) -> dict[str, Any]:
    """Erzeugt den redundanzfreien Stammbaum-Graph (`roots`, `nodes`, `cycles`) eines Ordners."""
    try:
        return _taxo_build_tree(
            folder_path,
            profile_spec=profile_spec,
            force_cli=force_cli,
            binary_path=binary_path,
        )
    except TaxoLangError as exc:
        raise ImportPipelineError(str(exc)) from exc


def extract_taxolang_mermaid(
    folder_path: Path,
    *,
    profile_spec: str | Path | None = None,
    binary_path: Path | None = None,
    force_cli: bool = False,
) -> str:
    """Rendert den Stammbaum eines Ordners als Mermaid-Flussdiagramm (`flowchart TD`)."""
    try:
        return _taxo_render_tree_mermaid(
            folder_path,
            profile_spec=profile_spec,
            force_cli=force_cli,
            binary_path=binary_path,
        )
    except TaxoLangError as exc:
        raise ImportPipelineError(str(exc)) from exc


def check_taxolang_directory(
    folder_path: Path,
    *,
    profile_spec: str | Path | None = None,
    binary_path: Path | None = None,
    force_cli: bool = False,
) -> dict[str, Any]:
    """Validiert einen TaxoLang-Sammlungsordner inkl. `.taxo.list` und `.taxo.inv`."""
    try:
        return _taxo_check_directory(
            folder_path,
            profile_spec=profile_spec,
            force_cli=force_cli,
            binary_path=binary_path,
        )
    except TaxoLangError as exc:
        raise ImportPipelineError(str(exc)) from exc


def extract_cooklang_json(
    cook_path: Path,
    *,
    binary_path: Path | None = None,
) -> dict[str, Any]:
    """Parst eine `.cook`-Datei über `cook2json.exe` und liefert das JSON-Dict."""
    src = Path(cook_path).resolve()
    if not src.is_file():
        raise ImportPipelineError(f"Cooklang-Datei nicht gefunden: {src}")

    exe = binary_path or resolve_import_binary("cooklang")
    if exe is None or not Path(exe).is_file():
        raise ImportPipelineError(
            f"Kein Cooklang-Binary gefunden (`cook2json.exe` in `assets/bin/` oder `%APPDATA%\\{APP_NAME}\\bin\\`)."
        )

    data = _run_json_cli([str(Path(exe).resolve()), str(src)], cwd=src.parent)
    if not isinstance(data, dict):
        raise ImportPipelineError("cook2json lieferte kein JSON-Objekt.")
    return data


# ----------------------------------------------------------------------
# 2. TaxoLang-Aufbereitung für Jinja2-Templates (Einzeldatei, Listen, Sammlungen)
# ----------------------------------------------------------------------
def _render_taxo_nodes_to_text(nodes: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type", ""))
        if ntype == "text":
            parts.append(str(n.get("text", "")))
        elif ntype == "alias":
            parts.append(str(n.get("label", "")))
        elif ntype == "attribute":
            key = str(n.get("key", "") or "").strip()
            val = str(n.get("value", n.get("label", "")) or "").strip()
            unit = str(n.get("unit", "") or "").strip()
            val_with_unit = f"{val} {unit}".strip() if (val and unit) else (val or unit)
            parts.append(f"{key}: {val_with_unit}" if (key and val_with_unit) else (val_with_unit or key))
        elif ntype == "relation":
            rel = str(n.get("relation_type") or n.get("kind") or n.get("relation") or "").strip()
            target = str(n.get("target") or n.get("label") or "").strip()
            parts.append(f"{rel}: {target}" if (rel and target) else (rel or target))
        elif ntype == "entity_ref":
            parts.append(str(n.get("label") or n.get("target") or ""))
        else:
            fallback = n.get("text") or n.get("label") or n.get("value") or ""
            if fallback:
                parts.append(str(fallback))
    return "".join(parts).strip()


def _collect_taxo_node_signals(
    nodes: list[dict[str, Any]],
    *,
    aliases: list[dict[str, str]],
    attributes: list[dict[str, str]],
    relations: list[dict[str, str]],
    entity_refs: list[str],
) -> None:
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type", ""))
        if ntype == "alias":
            lbl = str(n.get("label", "") or "").strip()
            if lbl:
                aliases.append({"label": lbl, "kind": str(n.get("kind", "") or "")})
        elif ntype == "attribute":
            key = str(n.get("key", "") or "").strip()
            val = str(n.get("value", n.get("label", "")) or "").strip()
            unit = str(n.get("unit", "") or "").strip()
            val_with_unit = f"{val} {unit}".strip() if (val and unit) else (val or unit)
            attributes.append(
                {
                    "key": key,
                    "value": val,
                    "unit": unit,
                    "display": val_with_unit,
                }
            )
        elif ntype == "relation":
            rel = str(n.get("relation_type") or n.get("kind") or n.get("relation") or "").strip()
            target = str(n.get("target") or n.get("label") or "").strip()
            relations.append(
                {
                    "kind": rel,
                    "relation_type": rel,
                    "target": target,
                }
            )
        elif ntype == "entity_ref":
            ref = str(n.get("label") or n.get("target") or "").strip()
            if ref and ref not in entity_refs:
                entity_refs.append(ref)


def _prepare_taxo_media(raw_media: Any) -> list[dict[str, Any]]:
    media_out: list[dict[str, Any]] = []
    if not isinstance(raw_media, list):
        return media_out

    for item in raw_media:
        if not isinstance(item, dict):
            continue
        raw_path = str(item.get("path", "") or "").replace("\\", "/")
        file_name = str(item.get("file_name") or (Path(raw_path).name if raw_path else "")).strip()
        suffix = str(item.get("suffix", "") or "").strip()
        key = str(item.get("key", "") or suffix).strip()
        meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}

        author = str(meta.get("author", "") or "").strip()
        license_str = str(meta.get("license", "") or "").strip()
        date_str = str(meta.get("date", "") or "").strip()
        source_str = str(meta.get("source", "") or "").strip()
        caption = str(meta.get("caption", "") or "").strip()

        credit_parts = [p for p in (author, license_str, date_str, source_str) if p]
        media_out.append(
            {
                "path": raw_path,
                "file_name": file_name,
                "suffix": suffix,
                "key": key,
                "number": item.get("number"),
                "extension": str(item.get("extension", "") or "").strip(),
                "author": author,
                "license": license_str,
                "date": date_str,
                "source": source_str,
                "caption": caption,
                "credit_line": ", ".join(credit_parts),
            }
        )
    return media_out


def _clean_taxo_source_stem(source_name: str) -> str:
    if not source_name:
        return ""
    name = Path(source_name).name
    lower = name.lower()
    for ext in (".taxo.list", ".taxo.inv", ".taxo"):
        if lower.endswith(ext):
            name = name[: -len(ext)]
            break
    else:
        name = Path(name).stem
    return name.replace("_", " ").strip()


def is_taxolang_list_data(data: Any) -> bool:
    """Prüft, ob ein TaxoLang-JSON ein Nebenformat (`.taxo.list` oder `.taxo.inv`) ist."""
    return isinstance(data, dict) and str(data.get("kind", "")).lower() in ("list", "inventory")


def prepare_taxolang_list_context(data: dict[str, Any], *, source_name: str = "") -> dict[str, Any]:
    """Bereitet ein `.taxo.list`- oder `.taxo.inv`-JSON für Djot-Jinja2-Templates auf."""
    kind = str(data.get("kind", "list") or "list").strip().lower()
    if kind not in ("list", "inventory"):
        kind = "list"
    kind_label = "Inventar" if kind == "inventory" else "Liste"

    meta = dict(data.get("meta") or {})
    raw_sections = data.get("sections") or []

    all_aliases: list[dict[str, str]] = []
    all_attributes: list[dict[str, str]] = []
    all_relations: list[dict[str, str]] = []
    all_entity_refs: list[str] = []
    sections: list[dict[str, Any]] = []

    total_items = 0
    checked_items = 0
    open_items = 0
    has_checkboxes = False
    has_ids = False
    has_quantities = False

    for sec in raw_sections:
        if not isinstance(sec, dict):
            continue
        sec_title = str(sec.get("title") or "").strip()
        sec_notes: list[str] = []
        for note_nodes in sec.get("notes") or []:
            if isinstance(note_nodes, list):
                _collect_taxo_node_signals(
                    note_nodes,
                    aliases=all_aliases,
                    attributes=all_attributes,
                    relations=all_relations,
                    entity_refs=all_entity_refs,
                )
                note_txt = _render_taxo_nodes_to_text(note_nodes)
                if note_txt:
                    sec_notes.append(note_txt)

        items_out: list[dict[str, Any]] = []
        for item in sec.get("items") or []:
            if not isinstance(item, dict):
                continue
            total_items += 1
            checked = item.get("checked")
            if isinstance(checked, bool):
                has_checkboxes = True
                if checked:
                    checked_items += 1
                else:
                    open_items += 1
            else:
                checked = None

            item_id = str(item.get("id") or "").strip()
            if item_id:
                has_ids = True

            raw_qty = item.get("quantity")
            qty_num = parse_quantity(raw_qty)
            qty_display = format_quantity(qty_num) if qty_num is not None else (str(raw_qty).strip() if raw_qty is not None else "")
            if qty_display:
                has_quantities = True

            nodes = item.get("nodes") or []
            item_aliases: list[dict[str, str]] = []
            item_attrs: list[dict[str, str]] = []
            item_rels: list[dict[str, str]] = []
            item_refs: list[str] = []
            _collect_taxo_node_signals(
                nodes,
                aliases=item_aliases,
                attributes=item_attrs,
                relations=item_rels,
                entity_refs=item_refs,
            )
            all_aliases.extend(item_aliases)
            all_attributes.extend(item_attrs)
            all_relations.extend(item_rels)
            for ref in item_refs:
                if ref not in all_entity_refs:
                    all_entity_refs.append(ref)

            item_notes: list[str] = []
            for note_nodes in item.get("notes") or []:
                if isinstance(note_nodes, list):
                    _collect_taxo_node_signals(
                        note_nodes,
                        aliases=all_aliases,
                        attributes=all_attributes,
                        relations=all_relations,
                        entity_refs=all_entity_refs,
                    )
                    ntxt = _render_taxo_nodes_to_text(note_nodes)
                    if ntxt:
                        item_notes.append(ntxt)

            items_out.append(
                {
                    "checked": checked,
                    "id": item_id,
                    "quantity": raw_qty,
                    "quantity_num": qty_num,
                    "quantity_display": qty_display,
                    "text": _render_taxo_nodes_to_text(nodes),
                    "notes": item_notes,
                    "aliases": item_aliases,
                    "attributes": item_attrs,
                    "relations": item_rels,
                    "entity_refs": item_refs,
                }
            )

        sections.append(
            {
                "title": sec_title,
                "items": items_out,
                "notes": sec_notes,
            }
        )

    title = str(meta.get("title", "") or "").strip()
    if not title:
        title = _clean_taxo_source_stem(source_name) or f"TaxoLang-{kind_label}"

    return {
        "kind": kind,
        "kind_label": kind_label,
        "title": title,
        "meta": meta,
        "sections": sections,
        "aliases": all_aliases,
        "attributes": all_attributes,
        "relations": all_relations,
        "entity_refs": all_entity_refs,
        "stats": {
            "total_items": total_items,
            "checked_items": checked_items,
            "open_items": open_items,
            "has_checkboxes": has_checkboxes,
            "has_ids": has_ids,
            "has_quantities": has_quantities,
        },
        "source_name": source_name,
        "raw": data,
    }


def prepare_taxolang_context(data: dict[str, Any], *, source_name: str = "") -> dict[str, Any]:
    """Bereitet rohes TaxoLang-JSON komfortabel für Djot-Jinja2-Templates auf."""
    if is_taxolang_list_data(data):
        return prepare_taxolang_list_context(data, source_name=source_name)

    meta = dict(data.get("meta") or {})
    raw_sections = data.get("sections") or []

    aliases: list[dict[str, str]] = []
    attributes: list[dict[str, str]] = []
    relations: list[dict[str, str]] = []
    entity_refs: list[str] = []
    sections: list[dict[str, Any]] = []

    for sec in raw_sections:
        if not isinstance(sec, dict):
            continue
        sec_title = str(sec.get("title") or "").strip()
        paragraphs: list[str] = []
        rendered_blocks: list[dict[str, str]] = []
        for blk in sec.get("blocks") or []:
            if not isinstance(blk, dict):
                continue
            nodes = blk.get("nodes") or []
            _collect_taxo_node_signals(
                nodes,
                aliases=aliases,
                attributes=attributes,
                relations=relations,
                entity_refs=entity_refs,
            )
            txt = _render_taxo_nodes_to_text(nodes)
            if txt:
                btype = str(blk.get("type") or "paragraph").strip().lower()
                paragraphs.append(txt)
                rendered_blocks.append({"type": btype, "text": txt})
        sections.append(
            {
                "title": sec_title,
                "paragraphs": paragraphs,
                "rendered_blocks": rendered_blocks,
                "blocks": sec.get("blocks") or [],
            }
        )

    # Titel bestimmen: explizites meta.title -> erster deutscher Alias -> genus + epithet -> Dateiname
    title = str(meta.get("title", "") or "").strip()
    if not title:
        de_alias = next((a["label"] for a in aliases if a.get("kind") == "de"), "")
        if de_alias:
            title = de_alias
    if not title and meta.get("genus"):
        title = " ".join(str(p) for p in (meta.get("genus"), meta.get("epithet")) if p).strip()
    if not title and aliases:
        title = aliases[0]["label"]
    if not title:
        title = _clean_taxo_source_stem(source_name) or "TaxoLang-Eintrag"

    scientific_name = str(meta.get("botanical", "") or "").strip()
    if not scientific_name and meta.get("genus"):
        scientific_name = " ".join(str(p) for p in (meta.get("genus"), meta.get("epithet")) if p).strip()

    media = _prepare_taxo_media(data.get("media"))

    return {
        "title": title,
        "scientific_name": scientific_name,
        "meta": meta,
        "aliases": aliases,
        "attributes": attributes,
        "relations": relations,
        "entity_refs": entity_refs,
        "sections": sections,
        "media": media,
        "source_name": source_name,
        "raw": data,
    }


def render_tree_djot_list(
    tree_graph: dict[str, Any] | None,
    *,
    doc_titles: dict[str, str] | None = None,
) -> list[str]:
    """Wandelt einen TaxoLang-Graph (`roots`, `nodes`, `cycles`) in eine verschachtelte Djot-Liste um."""
    if not isinstance(tree_graph, dict):
        return []
    nodes = tree_graph.get("nodes")
    roots = tree_graph.get("roots")
    if not isinstance(nodes, dict) or not isinstance(roots, list):
        return []

    titles = doc_titles or {}
    lines: list[str] = []

    def _walk(node_id: str, depth: int, path_stack: set[str]) -> None:
        node = nodes.get(node_id)
        if not isinstance(node, dict):
            return
        display = titles.get(node_id) or str(node.get("display_name") or node_id)
        escaped = escape_djot_inline(display)
        exists = bool(node.get("exists", True))
        indent = "  " * depth

        if node_id in path_stack:
            lines.append(f"{indent}- {escaped} _(Zyklus)_")
            return

        suffix = "" if exists else " _(übergeordnet)_"
        lines.append(f"{indent}- {escaped}{suffix}")

        next_stack = path_stack | {node_id}
        for child_id in node.get("children") or []:
            _walk(str(child_id), depth + 1, next_stack)

    for root_id in roots:
        _walk(str(root_id), 0, set())

    # Falls ein isolierter Zyklus keine Wurzel in `roots` hat, dessen Knoten ergänzen
    seen_roots = set(str(r) for r in roots)
    for cycle in tree_graph.get("cycles") or []:
        if isinstance(cycle, list) and cycle:
            first_id = str(cycle[0])
            if first_id not in seen_roots and first_id in nodes:
                _walk(first_id, 0, set())
                seen_roots.add(first_id)

    return lines


def prepare_taxolang_collection_context(
    collection_data: dict[str, Any],
    *,
    source_name: str = "",
    tree_graph: dict[str, Any] | None = None,
    mermaid: str = "",
    sort_mode: str = "alpha",
    tree_overview: str = "none",
    check_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Bereitet ein TaxoLang-Sammlungs-JSON (`taxo parse <ordner>`) für Sammlungs-Vorlagen auf."""
    raw_docs = collection_data.get("documents") or []
    profile_name = str(collection_data.get("profile") or "").strip()

    prepared_by_norm: dict[str, dict[str, Any]] = {}
    prepared_list: list[dict[str, Any]] = []
    doc_titles: dict[str, str] = {}

    for doc in raw_docs:
        if not isinstance(doc, dict):
            continue
        doc_id = str(doc.get("id") or "").strip()
        norm_id = str(doc.get("normalized_id") or doc_id.lower()).strip()
        rel_path = str(doc.get("path") or f"{doc_id}.taxo").replace("\\", "/")
        ctx = prepare_taxolang_context(doc, source_name=rel_path)
        ctx["id"] = doc_id
        ctx["normalized_id"] = norm_id
        ctx["path"] = rel_path
        prepared_list.append(ctx)
        if norm_id:
            prepared_by_norm[norm_id] = ctx
            doc_titles[norm_id] = ctx["title"]

    mode = (sort_mode or "alpha").strip().lower()
    if mode == "tree" and isinstance(tree_graph, dict) and isinstance(tree_graph.get("nodes"), dict):
        ordered: list[dict[str, Any]] = []
        emitted: set[str] = set()
        nodes = tree_graph["nodes"]

        def _visit(node_id: str, stack: set[str]) -> None:
            if node_id in stack:
                return
            if node_id in prepared_by_norm and node_id not in emitted:
                emitted.add(node_id)
                ordered.append(prepared_by_norm[node_id])
            node = nodes.get(node_id)
            if not isinstance(node, dict):
                return
            next_stack = stack | {node_id}
            for child_id in node.get("children") or []:
                _visit(str(child_id), next_stack)

        for root_id in tree_graph.get("roots") or []:
            _visit(str(root_id), set())

        # Zyklen ohne Root sowie alle übrigen nicht erreichten Dokumente alphabetisch anhängen
        remaining = [e for e in prepared_list if e["normalized_id"] not in emitted]
        remaining.sort(key=lambda e: (e["title"].casefold(), e["id"].casefold()))
        ordered.extend(remaining)
        entries = ordered
    else:
        entries = sorted(prepared_list, key=lambda e: (e["title"].casefold(), e["id"].casefold()))
        mode = "alpha"

    overview = (tree_overview or "none").strip().lower()
    if overview not in ("none", "djot", "mermaid"):
        overview = "none"

    tree_djot_lines = render_tree_djot_list(tree_graph, doc_titles=doc_titles) if overview == "djot" else []
    mermaid_src = (mermaid or "").strip() if overview == "mermaid" else ""

    title = (Path(source_name).name.replace("_", " ").strip() if source_name else "") or "TaxoLang-Sammlung"

    return {
        "title": title,
        "profile": profile_name,
        "entries": entries,
        "entry_count": len(entries),
        "sort_mode": mode,
        "tree_overview": overview,
        "tree_djot_lines": tree_djot_lines,
        "mermaid": mermaid_src,
        "check_report": check_report,
        "source_name": source_name,
        "raw": collection_data,
    }


def suggest_taxolang_template(
    source_path: Path,
    *,
    data: dict[str, Any] | None = None,
    profile_spec: str | Path | None = None,
    available_templates: list[str] | None = None,
) -> str:
    """Empfiehlt eine passende Jinja2-Importvorlage anhand von Quelle, JSON-Typ und Profil."""
    avail = list(available_templates or [t.name for t in list_import_templates("taxolang")])

    def _pick(preferred: str) -> str:
        if preferred in avail:
            return preferred
        return avail[0] if avail else preferred

    p = Path(source_path)
    if p.is_dir():
        return _pick("sammlung.dj.j2")

    lower_name = p.name.lower()
    if lower_name.endswith(".list") or (isinstance(data, dict) and data.get("kind") == "list"):
        return _pick("liste.dj.j2")
    if lower_name.endswith(".inv") or (isinstance(data, dict) and data.get("kind") == "inventory"):
        return _pick("inventar.dj.j2")

    prof_str = str(profile_spec or "").lower()
    if "warenkunde" in prof_str:
        return _pick("warenkunde.dj.j2")
    if "biologie" in prof_str:
        return _pick("botanik.dj.j2")

    if isinstance(data, dict):
        meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        if meta.get("nutrition_per_100g") or (meta.get("kind") and not meta.get("rank")):
            return _pick("warenkunde.dj.j2")

    return _pick("botanik.dj.j2")


# ----------------------------------------------------------------------
# 3. Cooklang-Aufbereitung: Skalierung, Einheiten & Warenkunde-Matching
# ----------------------------------------------------------------------
UNIT_NORMALIZATION_MAP: dict[str, str] = {
    "g": "g",
    "gr": "g",
    "gr.": "g",
    "gram": "g",
    "grams": "g",
    "gramm": "g",
    "kg": "kg",
    "kilo": "kg",
    "kilogram": "kg",
    "kilogramm": "kg",
    "mg": "mg",
    "ml": "ml",
    "milliliter": "ml",
    "millilitre": "ml",
    "cl": "cl",
    "dl": "dl",
    "l": "l",
    "liter": "l",
    "litre": "l",
    "el": "EL",
    "esslöffel": "EL",
    "essloeffel": "EL",
    "tbsp": "EL",
    "tbsp.": "EL",
    "tablespoon": "EL",
    "tablespoons": "EL",
    "tl": "TL",
    "teelöffel": "TL",
    "teeloeffel": "TL",
    "tsp": "TL",
    "tsp.": "TL",
    "teaspoon": "TL",
    "teaspoons": "TL",
    "stk": "Stk.",
    "stk.": "Stk.",
    "stück": "Stk.",
    "stueck": "Stk.",
    "pc": "Stk.",
    "pcs": "Stk.",
    "piece": "Stk.",
    "pieces": "Stk.",
    "prise": "Prise",
    "prisen": "Prise",
    "pinch": "Prise",
    "pinches": "Prise",
    "bund": "Bund",
    "bunch": "Bund",
    "zehe": "Zehe",
    "zehen": "Zehen",
    "clove": "Zehe",
    "cloves": "Zehen",
    "tasse": "Tasse",
    "tassen": "Tassen",
    "cup": "Tasse",
    "cups": "Tassen",
}

_RE_LEADING_NUMBER = re.compile(r"^\s*(\d+(?:[.,]\d+)?)")
_RE_FRACTION = re.compile(r"^\s*(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)\s*$")


def normalize_unit(unit: str | None) -> str:
    """Vereinheitlicht gängige Koch-Einheiten (z. B. `tbsp` → `EL`, `gramm` → `g`)."""
    raw = (unit or "").strip()
    if not raw:
        return ""
    return UNIT_NORMALIZATION_MAP.get(raw.lower(), raw)


def parse_quantity(value: Any) -> float | None:
    """Parst Zahlen, Dezimal-Strings (`1,5` / `1.5`) und Brüche (`1/2`, `1 1/2`) zu float."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return None
    m_frac = _RE_FRACTION.match(s)
    if m_frac:
        whole = int(m_frac.group(1)) if m_frac.group(1) else 0
        num = int(m_frac.group(2))
        den = int(m_frac.group(3))
        if den != 0:
            return whole + (num / den)
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def format_quantity(value: float | None, *, decimal_comma: bool = True) -> str:
    """Formatiert skalierte Mengen sauber ohne Floating-Point-Artefakte."""
    if value is None:
        return ""
    if abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    # Auf 2 Nachkommastellen runden und überflüssige Nullen entfernen
    txt = f"{value:.2f}".rstrip("0").rstrip(".")
    return txt.replace(".", ",") if decimal_comma else txt


def extract_base_servings(metadata: dict[str, Any]) -> float | None:
    """Liest die Ausgangs-Portionenzahl aus Cooklang-Metadaten (`servings` / `portionen`)."""
    for key in ("servings", "Servings", "portionen", "Portionen", "yield", "Yield"):
        if key in metadata:
            raw = metadata[key]
            q = parse_quantity(raw)
            if q and q > 0:
                return q
            m = _RE_LEADING_NUMBER.match(str(raw))
            if m:
                val = parse_quantity(m.group(1))
                if val and val > 0:
                    return val
    return None


def _scale_ingredient_dict(ing: dict[str, Any], factor: float, do_norm_units: bool) -> dict[str, Any]:
    item = copy.deepcopy(ing)
    raw_qty = item.get("quantity")
    # cooklang-rs liefert z. B. {"type": "number", "value": 250} oder direkt 250 / "250"
    if isinstance(raw_qty, dict) and "value" in raw_qty:
        q = parse_quantity(raw_qty.get("value"))
    else:
        q = parse_quantity(raw_qty)

    if q is not None:
        scaled = q * factor
        item["quantity_num"] = scaled
        item["quantity_display"] = format_quantity(scaled)
        item["quantity"] = scaled
    else:
        item["quantity_num"] = None
        item["quantity_display"] = str(raw_qty).strip() if raw_qty is not None else ""

    raw_unit = item.get("units") if "units" in item else item.get("unit", "")
    unit_str = normalize_unit(raw_unit) if do_norm_units else str(raw_unit or "").strip()
    item["unit"] = unit_str
    item["units"] = unit_str
    return item


def scale_cooklang_recipe(
    data: dict[str, Any],
    *,
    target_servings: float | None = None,
    scale_factor: float | None = None,
    normalize_units: bool = True,
    source_name: str = "",
) -> dict[str, Any]:
    """Skaliert ein Cooklang-JSON-Rezept auf Wunschportionen und vereinheitlicht Einheiten."""
    recipe = copy.deepcopy(data)
    metadata = dict(recipe.get("metadata") or {})
    base_servings = extract_base_servings(metadata)

    factor = 1.0
    if scale_factor is not None and scale_factor > 0:
        factor = float(scale_factor)
    elif target_servings is not None and target_servings > 0 and base_servings and base_servings > 0:
        factor = float(target_servings) / float(base_servings)

    effective_servings = (
        target_servings
        if (target_servings is not None and target_servings > 0)
        else (base_servings * factor if base_servings else None)
    )

    ingredients = [
        _scale_ingredient_dict(ing, factor, normalize_units)
        for ing in (recipe.get("ingredients") or [])
        if isinstance(ing, dict)
    ]

    # Auch innerhalb von Schritten (`steps`) ggf. referenzierte Zutaten mit skalieren
    steps_out: list[Any] = []
    for step in recipe.get("steps") or []:
        if isinstance(step, list):
            new_step = []
            for tok in step:
                if isinstance(tok, dict) and tok.get("type") == "ingredient":
                    new_step.append(_scale_ingredient_dict(tok, factor, normalize_units))
                else:
                    new_step.append(tok)
            steps_out.append(new_step)
        elif isinstance(step, dict):
            new_step_dict = copy.deepcopy(step)
            if isinstance(new_step_dict.get("items"), list):
                new_step_dict["items"] = [
                    _scale_ingredient_dict(tok, factor, normalize_units)
                    if isinstance(tok, dict) and tok.get("type") == "ingredient"
                    else tok
                    for tok in new_step_dict["items"]
                ]
            steps_out.append(new_step_dict)
        else:
            steps_out.append(step)

    title = (
        str(metadata.get("title") or metadata.get("Title") or metadata.get("name") or "").strip()
        or (Path(source_name).stem.replace("_", " ") if source_name else "Rezept")
    )

    recipe["title"] = title
    recipe["metadata"] = metadata
    recipe["ingredients"] = ingredients
    recipe["steps"] = steps_out
    recipe["scale_factor"] = factor
    recipe["base_servings"] = base_servings
    recipe["servings_display"] = format_quantity(effective_servings) if effective_servings else ""
    recipe["warenkunde_notes"] = []
    recipe["source_name"] = source_name
    return recipe


# ----------------------------------------------------------------------
# 4. Warenkunde-Index & normalisiertes Alias-/Synonym-Matching
# ----------------------------------------------------------------------
_RE_PAREN_NOTE = re.compile(r"\([^)]*\)")
_RE_NON_ALNUM = re.compile(r"[^a-z0-9äöüß]+")


def normalize_term(term: str) -> str:
    """Normalisiert einen Zutatennamen für fehlertolerantes Alias-/Synonym-Matching."""
    s = unicodedata.normalize("NFKC", (term or "").strip().lower())
    s = _RE_PAREN_NOTE.sub(" ", s)
    s = _RE_NON_ALNUM.sub(" ", s).strip()
    return s


def _fold_umlauts(norm: str) -> str:
    return (
        norm.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )


class WarenkundeIndex:
    """Schneller Synonym-/Alias-Index aus TaxoLang-Warenkunde-JSON-Daten."""

    def __init__(self, entries: list[dict[str, Any]] | None = None):
        self._entries: list[dict[str, Any]] = []
        self._lookup: dict[str, dict[str, Any]] = {}
        for entry in entries or []:
            self.add_entry(entry)

    def add_entry(self, entry: dict[str, Any]) -> None:
        if not isinstance(entry, dict):
            return
        # Unterstützt sowohl flache Index-Einträge als auch direkte TaxoLang-JSON-Objekte (`meta` + `sections`)
        if "meta" in entry and "sections" in entry and "name" not in entry:
            ctx = prepare_taxolang_context(entry)
            first_para = ""
            for sec in ctx["sections"]:
                if sec.get("paragraphs"):
                    first_para = sec["paragraphs"][0]
                    break
            norm_entry = {
                "name": ctx["title"],
                "botanical": ctx["scientific_name"],
                "origin": ctx["meta"].get("origin", ""),
                "kind": ctx["meta"].get("kind", ""),
                "summary": first_para,
                "aliases": [a["label"] for a in ctx["aliases"]],
                "meta": ctx["meta"],
            }
        else:
            norm_entry = dict(entry)
            norm_entry.setdefault("name", str(entry.get("title", "")).strip())
            norm_entry.setdefault("aliases", list(entry.get("aliases") or entry.get("synonyms") or []))

        self._entries.append(norm_entry)
        candidates = [norm_entry.get("name", ""), norm_entry.get("botanical", "")]
        for al in norm_entry.get("aliases") or []:
            if isinstance(al, dict):
                candidates.append(al.get("label", ""))
            else:
                candidates.append(str(al))

        for cand in candidates:
            key = normalize_term(str(cand))
            if not key:
                continue
            self._lookup.setdefault(key, norm_entry)
            folded = _fold_umlauts(key)
            if folded != key:
                self._lookup.setdefault(folded, norm_entry)

    @classmethod
    def from_json_file(cls, json_path: Path) -> "WarenkundeIndex":
        p = Path(json_path)
        if not p.is_file():
            raise ImportPipelineError(f"Warenkunde-Index nicht gefunden: {p}")
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ImportPipelineError(f"Warenkunde-Index konnte nicht gelesen werden: {exc}") from exc

        if isinstance(raw, list):
            return cls(raw)
        if isinstance(raw, dict):
            if isinstance(raw.get("documents"), list):
                return cls(raw["documents"])
            if isinstance(raw.get("entries"), list):
                return cls(raw["entries"])
            if isinstance(raw.get("items"), list):
                return cls(raw["items"])
            # Einzelnes TaxoLang-JSON-Dokument
            return cls([raw])
        raise ImportPipelineError("Warenkunde-JSON hat ein unerwartetes Format.")

    @classmethod
    def from_taxolang_source(
        cls,
        source_path: Path,
        *,
        profile_spec: str | Path | None = None,
        binary_path: Path | None = None,
        force_cli: bool = False,
    ) -> "WarenkundeIndex":
        """Lädt den Warenkunde-Index aus einer JSON-Datei oder direkt aus einem TaxoLang-Ordner."""
        p = Path(source_path)
        if p.is_dir():
            collection = extract_taxolang_collection(
                p,
                profile_spec=profile_spec or "builtin:warenkunde",
                binary_path=binary_path,
                force_cli=force_cli,
            )
            return cls(collection.get("documents") or [])
        if p.is_file() and p.suffix.lower() == ".taxo":
            doc = extract_taxolang_json(
                p,
                profile_spec=profile_spec or "builtin:warenkunde",
                binary_path=binary_path,
                force_cli=force_cli,
            )
            return cls([doc])
        return cls.from_json_file(p)

    def match(self, ingredient_name: str) -> dict[str, Any] | None:
        key = normalize_term(ingredient_name)
        if not key:
            return None
        hit = self._lookup.get(key) or self._lookup.get(_fold_umlauts(key))
        if hit is not None:
            return hit
        # Sanfter Suffix-Fallback für deutsche Plural-/Genitivformen (z. B. "zwiebeln" -> "zwiebel")
        for suffix in ("en", "n", "s", "e"):
            if len(key) > len(suffix) + 3 and key.endswith(suffix):
                stem = key[: -len(suffix)]
                hit = self._lookup.get(stem) or self._lookup.get(_fold_umlauts(stem))
                if hit is not None:
                    return hit
        return None

    def __len__(self) -> int:
        return len(self._entries)


def enrich_cooklang_with_warenkunde(
    recipe: dict[str, Any],
    index: WarenkundeIndex | None,
) -> dict[str, Any]:
    """Gleicht alle Zutaten gegen den Warenkunde-Index ab und hängt Treffer an."""
    out = copy.deepcopy(recipe)
    if index is None or len(index) == 0:
        out.setdefault("warenkunde_notes", [])
        return out

    notes: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for ing in out.get("ingredients") or []:
        if not isinstance(ing, dict):
            continue
        ing_name = str(ing.get("name", "")).strip()
        hit = index.match(ing_name)
        if hit is not None:
            ing["warenkunde"] = hit
            canonical = str(hit.get("name", ing_name))
            if canonical not in seen_names:
                seen_names.add(canonical)
                notes.append(hit)

    out["warenkunde_notes"] = notes
    return out


# ----------------------------------------------------------------------
# 5. Jinja2-Template-Loader (mit User-Overrides in AppData) & Renderer
# ----------------------------------------------------------------------
def list_import_templates(
    fmt: str,
    *,
    builtin_dir: Path | None = None,
    user_dir: Path | None = None,
) -> list[TemplateEntry]:
    """Listet alle Jinja2-Templates für `'taxolang'` oder `'cooklang'` (User-Overrides gewinnen)."""
    sub = (fmt or "").strip().lower()
    b_dir = (builtin_dir or IMPORT_TEMPLATES_DIR) / sub
    u_dir = (user_dir or get_user_import_templates_dir()) / sub

    found: dict[str, TemplateEntry] = {}
    if b_dir.is_dir():
        for p in sorted(b_dir.glob("*.j2")):
            found[p.name] = TemplateEntry(name=p.name, path=p, is_user_override=False)
    if u_dir.is_dir():
        for p in sorted(u_dir.glob("*.j2")):
            found[p.name] = TemplateEntry(name=p.name, path=p, is_user_override=True)

    return [found[k] for k in sorted(found.keys())]


_RE_DJOT_SPECIAL = re.compile(r"([*_`~\^\[\]{}\\])")


def escape_djot_inline(value: Any) -> str:
    """Escapet Djot-Steuerzeichen (z. B. '*' bei Rote-Liste-Status '*') in rohen Datenwerten."""
    s = str(value if value is not None else "")
    return _RE_DJOT_SPECIAL.sub(r"\\\1", s)


def escape_djot_table_cell(value: Any) -> str:
    """Escapet Djot-Steuerzeichen inkl. Pipe (`|`) und Zeilenumbrüche für Djot-Tabellenzellen."""
    s = escape_djot_inline(value)
    s = s.replace("|", "\\|")
    return re.sub(r"\s*\r?\n\s*", " ", s).strip()


def render_import_template(
    fmt: str,
    template_name: str,
    context: dict[str, Any],
    *,
    builtin_dir: Path | None = None,
    user_dir: Path | None = None,
) -> str:
    """Rendert den aufbereiteten JSON-Kontext per Jinja2 zu sauberem Djot."""
    sub = (fmt or "").strip().lower()
    loaders = []
    u_sub = (user_dir or get_user_import_templates_dir()) / sub
    b_sub = (builtin_dir or IMPORT_TEMPLATES_DIR) / sub

    if u_sub.is_dir():
        loaders.append(FileSystemLoader(str(u_sub)))
    if b_sub.is_dir():
        loaders.append(FileSystemLoader(str(b_sub)))

    if not loaders:
        raise ImportPipelineError(f"Kein Import-Template-Verzeichnis für '{sub}' gefunden.")

    env = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["djot"] = escape_djot_inline
    env.filters["djot_cell"] = escape_djot_table_cell
    try:
        tpl = env.get_template(template_name)
        rendered = tpl.render(**context)
    except Exception as exc:
        raise ImportPipelineError(f"Template-Rendering fehlgeschlagen ({template_name}): {exc}") from exc

    return re.sub(r"\n{3,}", "\n\n", rendered).strip() + "\n"
