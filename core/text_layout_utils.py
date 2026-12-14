from __future__ import annotations

import re

# Regex-Muster für Djot-Strukturblöcke (ohne Qt-Abhängigkeit, 100 % headless testbar)
_CODE_FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_CONTAINER_OPEN_RE = re.compile(r"^\s*(:{3,})\s+(.+?)\s*$")
_CONTAINER_CLOSE_RE = re.compile(r"^\s*(:{3,})\s*$")
_HEADING_RE = re.compile(r"^\s*#{1,6}(?:\s|$)")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*")
_THEMATIC_BREAK_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_FIRST_TOKEN_RE = re.compile(r"^([^\s,;:!?()\[\]\"„“‚‘'»«]+)")

# Deutsche Ergänzungsbindestrich-Folgewörter (z. B. "Buch-\nund Satzwerkstatt")
_COMPOUND_HYPHEN_FOLLOWERS: frozenset[str] = frozenset(
    {"und", "oder", "bzw.", "bzw", "sowie", "wie", "bis"}
)


def _find_yaml_end(lines: list[str]) -> int:
    """Gibt den schließenden Zeilenindex des YAML-Frontmatters zurück, oder -1."""
    if not lines or lines[0].strip() != "---":
        return -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            return idx
    return -1


def _find_code_block_lines(lines: list[str], start_idx: int) -> set[int]:
    """Ermittelt alle Zeilenindizes, die zu Fenced Codeblöcken (``` oder ~~~) gehören."""
    code_lines: set[int] = set()
    in_code = False
    fence_char = ""
    fence_len = 0

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        if not in_code:
            m = _CODE_FENCE_OPEN_RE.match(line)
            if m:
                fence = m.group(1)
                info = m.group(2)
                # Backtick-Info-Strings dürfen gemäß Djot/CommonMark keine Backticks enthalten
                if fence[0] == "`" and "`" in info:
                    continue
                in_code = True
                fence_char = fence[0]
                fence_len = len(fence)
                code_lines.add(idx)
        else:
            code_lines.add(idx)
            stripped = line.strip()
            if (
                len(stripped) >= fence_len
                and set(stripped) == {fence_char}
            ):
                in_code = False
                fence_char = ""
                fence_len = 0

    return code_lines


def _extract_container_alignment(spec: str) -> str | None:
    """
    Extrahiert die Ausrichtungs-Klasse aus einem Djot-Container-Kopf:
    'zentriert' -> 'center', 'rechts' -> 'right', 'links' -> 'left', sonst None.
    Unterstützt sowohl `::: zentriert` als auch `::: {.zentriert}` oder Mischformen.
    """
    cleaned = spec.replace("{", " ").replace("}", " ")
    classes: set[str] = set()
    for token in cleaned.split():
        if token.startswith("."):
            cls = token[1:].strip().lower()
            if cls:
                classes.add(cls)
        elif not token.startswith("#") and "=" not in token:
            classes.add(token.strip().lower())

    if "zentriert" in classes:
        return "center"
    if "rechts" in classes:
        return "right"
    if "links" in classes:
        return "left"
    return None


def _pair_closed_containers(
    lines: list[str],
    start_idx: int,
    code_lines: set[int],
) -> tuple[dict[int, tuple[int, str | None]], set[int]]:
    """
    Paart alle sauber geschlossenen Djot-Container (`::: klasse` ... `:::`).
    Ungeschlossene Container (z. B. während des Tippens) werden bewusst ignoriert,
    damit der restliche Dokumenttext nicht unkontrolliert flackert.

    Rückgabe:
      - closed_openers: {open_idx: (close_idx, align_kind)}
      - all_fence_lines: Menge aller Container-Begrenzungszeilen (Öffner + Schließer)
    """
    stack: list[tuple[int, int, str | None]] = []
    closed_openers: dict[int, tuple[int, str | None]] = {}
    all_fence_lines: set[int] = set()

    for idx in range(start_idx, len(lines)):
        if idx in code_lines:
            continue
        line = lines[idx]

        m_close = _CONTAINER_CLOSE_RE.match(line)
        if m_close and stack:
            close_len = len(m_close.group(1))
            # Passenden geöffneten Container vom Stack holen (neuester zuerst)
            match_pos = -1
            for s_pos in range(len(stack) - 1, -1, -1):
                if close_len >= stack[s_pos][1]:
                    match_pos = s_pos
                    break
            if match_pos != -1:
                open_idx, _open_len, align_kind = stack[match_pos]
                # Alles oberhalb blieb ungeschlossen und wird verworfen
                del stack[match_pos:]
                closed_openers[open_idx] = (idx, align_kind)
                all_fence_lines.add(open_idx)
                all_fence_lines.add(idx)
            continue

        m_open = _CONTAINER_OPEN_RE.match(line)
        if m_open:
            fence_len = len(m_open.group(1))
            align_kind = _extract_container_alignment(m_open.group(2))
            stack.append((idx, fence_len, align_kind))
            all_fence_lines.add(idx)

    return closed_openers, all_fence_lines


def compute_block_alignments(
    lines: list[str],
    *,
    justify_preview: bool = False,
) -> list[str]:
    """
    Berechnet pro Zeile die gewünschte optische Ausrichtung für den Editor:
      - "default": erbt QTextDocument.defaultTextOption() (AlignJustify bzw. AlignLeft)
      - "left":    explizit linksbündig (z. B. YAML, Code, Überschriften, Tabellen im Blocksatz)
      - "center":  explizit zentriert (`::: zentriert`)
      - "right":   explizit rechtsbündig (`::: rechts`)
    """
    n = len(lines)
    if n == 0:
        return []

    struct_align = "left" if justify_preview else "default"
    result: list[str] = ["default"] * n

    yaml_end = _find_yaml_end(lines)
    start_idx = 0
    if yaml_end >= 0:
        for i in range(0, yaml_end + 1):
            result[i] = struct_align
        start_idx = yaml_end + 1

    code_lines = _find_code_block_lines(lines, start_idx)
    closed_openers, all_fence_lines = _pair_closed_containers(lines, start_idx, code_lines)

    # Aktiver Stack geschlossener Container: [(close_idx, align_kind)]
    active_containers: list[tuple[int, str | None]] = []

    for idx in range(start_idx, n):
        # Beendete Container schließen
        while active_containers and idx > active_containers[-1][0]:
            active_containers.pop()

        if idx in code_lines:
            result[idx] = struct_align
            continue

        if idx in closed_openers:
            close_idx, align_kind = closed_openers[idx]
            result[idx] = struct_align
            active_containers.append((close_idx, align_kind))
            continue

        if idx in all_fence_lines:
            result[idx] = struct_align
            if active_containers and idx == active_containers[-1][0]:
                active_containers.pop()
            continue

        line = lines[idx]

        # Tabellenzeilen bleiben immer strukturell linksbündig
        if _TABLE_ROW_RE.match(line):
            result[idx] = struct_align
            continue

        # Aktive Container-Ausrichtung (innerster Container mit expliziter Ausrichtung)
        container_align: str | None = None
        for _c_end, c_align in reversed(active_containers):
            if c_align is not None:
                container_align = c_align
                break

        if container_align == "center":
            result[idx] = "center"
            continue
        if container_align == "right":
            result[idx] = "right"
            continue
        if container_align == "left":
            result[idx] = struct_align
            continue

        # Außerhalb von Ausrichtungs-Containern: Strukturzeilen im Blocksatz schützen
        if _HEADING_RE.match(line) or _THEMATIC_BREAK_RE.match(line):
            result[idx] = struct_align
        else:
            result[idx] = "default"

    return result


def is_in_protected_block(lines: list[str], line_idx: int) -> bool:
    """
    Prüft, ob `line_idx` im YAML-Frontmatter oder in einem Fenced Codeblock liegt.
    Wird genutzt, damit `Strg+J` ohne Auswahl keine YAML- oder Code-Zeilen zerstört.
    """
    if line_idx < 0 or line_idx >= len(lines):
        return False
    yaml_end = _find_yaml_end(lines)
    if yaml_end >= 0 and line_idx <= yaml_end:
        return True
    start_idx = yaml_end + 1 if yaml_end >= 0 else 0
    code_lines = _find_code_block_lines(lines, start_idx)
    return line_idx in code_lines


def join_two_lines_smart(line_a: str, line_b: str) -> str:
    """
    Verbindet zwei Zeilen intelligent zu einer durchgehenden Zeile:
      - 'Schreib-' + 'maschine'      -> 'Schreibmaschine' (Worttrennung aufheben)
      - 'Nord-' + 'Ost'              -> 'Nord-Ost'        (echter Bindestrich)
      - 'Buch-' + 'und Satzwerkstatt'-> 'Buch- und Satzwerkstatt' (Ergänzungsbindestrich)
      - 'Hallo' + 'Welt'             -> 'Hallo Welt'
    """
    a = line_a.rstrip()
    b = line_b.lstrip()
    if not a:
        return b
    if not b:
        return a

    if len(a) >= 2 and a[-1] == "-" and a[-2].isalpha():
        m = _FIRST_TOKEN_RE.match(b)
        first_token = m.group(1).lower() if m else ""
        if first_token in _COMPOUND_HYPHEN_FOLLOWERS:
            return f"{a} {b}"
        if b[0].islower():
            return f"{a[:-1]}{b}"
        if b[0].isupper():
            return f"{a}{b}"
        return f"{a} {b}"

    return f"{a} {b}"


def join_lines_smart(text: str) -> str:
    """
    Fasst mehrzeilige markierte Textblöcke absatzweise zusammen.
    Leerzeilen bleiben als echte Absatzgrenzen erhalten.
    """
    if not text or "\n" not in text:
        return text

    raw_lines = text.split("\n")
    out_lines: list[str] = []
    current_para: str | None = None

    for line in raw_lines:
        if line.strip() == "":
            if current_para is not None:
                out_lines.append(current_para)
                current_para = None
            out_lines.append("")
        else:
            if current_para is None:
                current_para = line.rstrip()
            else:
                current_para = join_two_lines_smart(current_para, line)

    if current_para is not None:
        out_lines.append(current_para)

    return "\n".join(out_lines)
