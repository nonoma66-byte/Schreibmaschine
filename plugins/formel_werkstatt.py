from __future__ import annotations

import hashlib
import html as html_lib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QPainter, QPixmap, QTextCursor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Formel-Werkstatt",
    "version": "1.0",
    "category": "Werkzeuge",
    "description": (
        "Formel-Editor mit Baukasten (Mathematik, Analysis, Matrizen, Griechisch, "
        "Physik & Chemie), 100 % offline Live-Vorschau über Typst und nummerierten "
        "Gleichungen (::: formel) mit Querverweis-Labels."
    ),
}

_SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

_HTML_FORMEL_CSS = """
.formel-block {
  margin: 1em 0;
  text-align: center;
}
.formel-legende {
  font-size: 0.88em;
  font-style: italic;
  color: #555;
  margin-top: 0.25em;
}
"""

_RE_FENCED_CODE = re.compile(r"(^`{3,}.*?^`{3,}\s*$)", re.MULTILINE | re.DOTALL)
_RE_FORMEL_BLOCK = re.compile(
    r"^:::\s*formel(?:\s*\{([^}]*)\})?\s*\n(.*?)\n:::\s*$",
    re.MULTILINE | re.DOTALL,
)
_RE_DJOT_DISPLAY_MATH = re.compile(r"^\$\$`(.*)`(?:\$\$)?$", re.DOTALL)
_RE_DJOT_INLINE_MATH = re.compile(r"^\$`(.*)`\$?$", re.DOTALL)
_RE_LATEX_DOLLAR_BLOCK = re.compile(r"^\$\$(.*)\$\$$", re.DOTALL)
_RE_LATEX_CMD = re.compile(r"\\[A-Za-z]{2,}")


# -----------------------------------------------------------------------------
# 1. Parser & Export-Preprocessor für ::: formel
# -----------------------------------------------------------------------------
def _is_typst_export(options: Any) -> bool:
    if options is None:
        return True
    fmt = str(getattr(options, "format_key", "") or "").lower()
    return fmt in ("", "pdf_book", "pdf_letter")


def _typst_str(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", "\n").strip()


def _typst_markup(val: str) -> str:
    txt = val.strip().replace("\r\n", "\n")
    if not txt:
        return ""
    parts = re.split(r"[ \t]*(?:\\+[ \t]*\n?|\n)[ \t]*", txt)
    cleaned = [p.strip() for p in parts if p.strip()]
    return " \\\n  ".join(cleaned)


def _strip_math_fences(raw: str) -> str:
    s = raw.strip()
    for pat in (_RE_DJOT_DISPLAY_MATH, _RE_DJOT_INLINE_MATH, _RE_LATEX_DOLLAR_BLOCK):
        m = pat.match(s)
        if m:
            return m.group(1).strip()
    if s.startswith("$") and s.endswith("$") and len(s) >= 2:
        return s[1:-1].strip()
    return s


def parse_formel_block(match: re.Match) -> dict[str, Any]:
    """Parst einen ::: formel {...} Block in strukturierte Felder."""
    attrs_raw = match.group(1) or ""
    body = match.group(2) or ""

    label_name = ""
    syntax = "latex"
    nummeriert = True
    beschreibung = ""

    m_id = re.search(r"#([A-Za-z][A-Za-z0-9_:-]*)", attrs_raw)
    if m_id:
        label_name = m_id.group(1).strip()
    m_lbl = re.search(r'label\s*=\s*"?([A-Za-z][A-Za-z0-9_:-]*)"?', attrs_raw, re.IGNORECASE)
    if m_lbl and not label_name:
        label_name = m_lbl.group(1).strip()

    m_syn = re.search(r'syntax\s*=\s*"?([A-Za-z]+)"?', attrs_raw, re.IGNORECASE)
    if m_syn and m_syn.group(1).strip().lower() == "typst":
        syntax = "typst"

    if re.search(r"nummeriert\s*=\s*false", attrs_raw, re.IGNORECASE):
        nummeriert = False

    m_desc = re.search(r'beschreibung\s*=\s*"((?:\\.|[^"\\])*)"', attrs_raw, re.IGNORECASE)
    if m_desc:
        beschreibung = m_desc.group(1).replace('\\"', '"').replace("\\\\", "\\").strip()

    # Body trennen: erster Absatz = Formel, optionaler Folgeabsatz = Beschreibung/Legende
    body_norm = body.strip().replace("\r\n", "\n")
    paragraphs = re.split(r"\n[ \t]*\n+", body_norm) if body_norm else []
    formula_raw = paragraphs[0].strip() if paragraphs else ""
    trailing_desc = "\n".join(p.strip() for p in paragraphs[1:] if p.strip())

    if not beschreibung and trailing_desc:
        beschreibung = trailing_desc

    expr = _strip_math_fences(formula_raw)
    return {
        "expr": expr,
        "syntax": syntax,
        "nummeriert": nummeriert,
        "label_name": label_name,
        "beschreibung": beschreibung,
    }


def _convert_formel_typst(match: re.Match) -> str:
    data = parse_formel_block(match)
    expr = data["expr"]
    if not expr:
        return match.group(0)

    args = [f"nummeriert: {'true' if data['nummeriert'] else 'false'}"]
    if data["beschreibung"]:
        args.append(f"beschriftung: [{_typst_markup(data['beschreibung'])}]")
    if data["label_name"]:
        args.append(f'label_name: "{_typst_str(data["label_name"])}"')
    arg_str = ", ".join(args)

    if data["syntax"] == "typst":
        typ_expr = _ensure_typst_math(expr)
        return (
            "\n\n```=typst\n"
            f"#sm_formel({arg_str})[\n"
            f"  $ {typ_expr} $\n"
            "]\n"
            "```\n\n"
        )

    # LaTeX-Syntax: Pandoc konvertiert $$`...` nativ nach Typst-Math
    return (
        "\n\n```=typst\n"
        f"#sm_formel({arg_str})[\n"
        "```\n\n"
        f"$$`{expr}`\n\n"
        "```=typst\n"
        "]\n"
        "```\n\n"
    )


def _convert_formel_fallback(match: re.Match) -> str:
    data = parse_formel_block(match)
    expr = data["expr"]
    if not expr:
        return match.group(0)

    id_attr = f" #{data['label_name']}" if data["label_name"] else ""
    out: list[str] = [f"::: {{.formel-block{id_attr}}}"]
    if data["syntax"] == "typst":
        out.append(f"```typst\n{expr}\n```")
    else:
        out.append(f"$$`{expr}`")
    if data["beschreibung"]:
        out.append("")
        out.append(f"_{data['beschreibung']}_")
    out.append(":::")
    return "\n\n" + "\n".join(out) + "\n\n"


def preprocess_formel_djot(djot_text: str, options: Any = None) -> str:
    """Wandelt ::: formel-Blöcke vor Pandoc um (Codeblöcke bleiben geschützt)."""
    if "formel" not in djot_text:
        return djot_text

    converter = _convert_formel_typst if _is_typst_export(options) else _convert_formel_fallback
    parts = _RE_FENCED_CODE.split(djot_text)
    for i in range(0, len(parts), 2):
        if "formel" in parts[i]:
            parts[i] = _RE_FORMEL_BLOCK.sub(converter, parts[i])
    return "".join(parts)


# -----------------------------------------------------------------------------
# 2. Offline-Vorschau-Helfer (LaTeX -> Typst + Typst -> SVG)
# -----------------------------------------------------------------------------
_GREEK_AND_SYMBOLS: dict[str, str] = {
    r"\alpha": "alpha", r"\beta": "beta", r"\gamma": "gamma", r"\delta": "delta",
    r"\epsilon": "epsilon", r"\varepsilon": "epsilon.alt", r"\zeta": "zeta",
    r"\eta": "eta", r"\theta": "theta", r"\iota": "iota", r"\kappa": "kappa",
    r"\lambda": "lambda", r"\mu": "mu", r"\nu": "nu", r"\xi": "xi",
    r"\pi": "pi", r"\rho": "rho", r"\sigma": "sigma", r"\tau": "tau",
    r"\upsilon": "upsilon", r"\phi": "phi", r"\varphi": "phi.alt",
    r"\chi": "chi", r"\psi": "psi", r"\omega": "omega",
    r"\Gamma": "Gamma", r"\Delta": "Delta", r"\Theta": "Theta", r"\Lambda": "Lambda",
    r"\Xi": "Xi", r"\Pi": "Pi", r"\Sigma": "Sigma", r"\Phi": "Phi",
    r"\Psi": "Psi", r"\Omega": "Omega",
    r"\infty": "infinity", r"\partial": "partial", r"\nabla": "nabla",
    r"\pm": "plus.minus", r"\mp": "minus.plus", r"\cdot": "dot.op",
    r"\times": "times", r"\div": "div", r"\approx": "approx", r"\neq": "eq.not",
    r"\ne": "eq.not", r"\le": "lt.eq", r"\leq": "lt.eq", r"\ge": "gt.eq", r"\geq": "gt.eq",
    r"\equiv": "equiv", r"\propto": "prop", r"\sim": "tilde.op",
    r"\sum": "sum", r"\prod": "product", r"\int": "integral", r"\oint": "integral.cont",
    r"\lim": "lim", r"\sin": "sin", r"\cos": "cos", r"\tan": "tan",
    r"\ln": "ln", r"\log": "log", r"\exp": "exp",
    r"\in": "in", r"\notin": "in.not", r"\subset": "subset", r"\subseteq": "subset.eq",
    r"\cup": "union", r"\cap": "sect", r"\forall": "forall", r"\exists": "exists",
    r"\rightarrow": "arrow.r", r"\to": "arrow.r", r"\leftarrow": "arrow.l",
    r"\leftrightarrow": "arrow.l.r", r"\Rightarrow": "arrow.r.double",
    r"\Leftarrow": "arrow.l.double", r"\Leftrightarrow": "arrow.l.r.double",
    r"\rightleftharpoons": "harpoons.rtlb",
    r"\dots": "dots", r"\ldots": "dots", r"\cdots": "dots.c",
    r"\,": " thin ", r"\;": " med ", r"\quad": " quad ", r"\qquad": " wide ",
    r"\{": " {", r"\}": "} ",
}


def _extract_brace_arg(s: str, start: int) -> tuple[str, int] | None:
    if start >= len(s) or s[start] != "{":
        return None
    depth = 0
    for idx in range(start, len(s)):
        ch = s[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[start + 1 : idx], idx + 1
    return None


def _replace_latex_cmd_2args(s: str, cmd: str, fmt_fn) -> str:
    out: list[str] = []
    i = 0
    n = len(s)
    clen = len(cmd)
    while i < n:
        if s.startswith(cmd, i) and (i + clen == n or not s[i + clen].isalpha()):
            j = i + clen
            while j < n and s[j].isspace():
                j += 1
            a1 = _extract_brace_arg(s, j)
            if a1 is not None:
                k = a1[1]
                while k < n and s[k].isspace():
                    k += 1
                a2 = _extract_brace_arg(s, k)
                if a2 is not None:
                    out.append(fmt_fn(a1[0], a2[0]))
                    i = a2[1]
                    continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _replace_latex_cmd_1arg(s: str, cmd: str, fmt_fn) -> str:
    out: list[str] = []
    i = 0
    n = len(s)
    clen = len(cmd)
    while i < n:
        if s.startswith(cmd, i) and (i + clen == n or not s[i + clen].isalpha()):
            j = i + clen
            while j < n and s[j].isspace():
                j += 1
            a1 = _extract_brace_arg(s, j)
            if a1 is not None:
                out.append(fmt_fn(a1[0]))
                i = a1[1]
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _convert_latex_environments(s: str) -> str:
    def _rep_mat(m: re.Match) -> str:
        env = m.group(1)
        inner = m.group(2).strip()
        delim = '"["' if env == "bmatrix" else '"("'
        rows = [r.strip() for r in re.split(r"\\\\", inner) if r.strip()]
        typ_rows = [", ".join(c.strip() for c in r.split("&")) for r in rows]
        return f"mat(delim: {delim}, " + "; ".join(typ_rows) + ")"

    s = re.sub(
        r"\\begin\{(pmatrix|bmatrix)\}(.*?)\\end\{\1\}",
        _rep_mat,
        s,
        flags=re.DOTALL,
    )

    def _rep_cases(m: re.Match) -> str:
        inner = m.group(1).strip()
        rows = [r.strip() for r in re.split(r"\\\\", inner) if r.strip()]
        typ_rows = [r.replace("&", " & ") for r in rows]
        return "cases(" + ", ".join(typ_rows) + ")"

    s = re.sub(r"\\begin\{cases\}(.*?)\\end\{cases\}", _rep_cases, s, flags=re.DOTALL)

    def _rep_aligned(m: re.Match) -> str:
        inner = m.group(1).strip()
        return inner.replace("\\\\", " \\ ")

    s = re.sub(r"\\begin\{aligned\}(.*?)\\end\{aligned\}", _rep_aligned, s, flags=re.DOTALL)
    return s


def latex_to_typst_fallback(expr: str) -> str:
    """Leichtgewichtiger Offline-Übersetzer LaTeX -> Typst-Math für Live-Vorschau ohne Pandoc."""
    s = expr.strip()
    if not s:
        return ""
    s = _convert_latex_environments(s)

    # \sqrt[n]{x} -> root(n, x)
    def _rep_nth_root(m: re.Match) -> str:
        return f"root({m.group(1)}, {m.group(2)})"

    s = re.sub(r"\\sqrt\s*\[([^\]]+)\]\s*\{([^{}]+)\}", _rep_nth_root, s)

    # Verschachtelte \frac, \sqrt, \mathrm, \text, \vec, \hat, \bar iterativ auflösen
    for _ in range(4):
        prev = s
        s = _replace_latex_cmd_2args(s, r"\frac", lambda a, b: f"({a}) / ({b})")
        s = _replace_latex_cmd_1arg(s, r"\sqrt", lambda a: f"sqrt({a})")
        s = _replace_latex_cmd_1arg(s, r"\mathrm", lambda a: f'upright("{a}")' if re.fullmatch(r"[A-Za-z0-9/.\- ]+", a) else f"upright({a})")
        s = _replace_latex_cmd_1arg(s, r"\text", lambda a: f'"{a}"')
        s = _replace_latex_cmd_1arg(s, r"\vec", lambda a: f"arrow({a})")
        s = _replace_latex_cmd_1arg(s, r"\hat", lambda a: f"hat({a})")
        s = _replace_latex_cmd_1arg(s, r"\bar", lambda a: f"macron({a})")
        if s == prev:
            break

    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\left[", "[").replace(r"\right]", "]")
    s = s.replace(r"\left|", "abs(").replace(r"\right|", ")")

    # Längere Befehle zuerst ersetzen, um Präfix-Kollisionen zu vermeiden
    for cmd in sorted(_GREEK_AND_SYMBOLS.keys(), key=len, reverse=True):
        repl = _GREEK_AND_SYMBOLS[cmd]
        if cmd[1:].isalpha():
            s = re.sub(re.escape(cmd) + r"(?![A-Za-z])", f" {repl} ", s)
        else:
            s = s.replace(cmd, repl)

    # Gruppierende { ... } in Typst-Klammern ( ... ) umwandeln
    s = s.replace("{", "(").replace("}", ")")
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def _ensure_typst_math(expr: str) -> str:
    """Übersetzt versehentliche LaTeX-Befehle (z. B. '\\sqrt{2}') in Typst-Math ('sqrt(2)').

    Reines Typst-Math enthält keine mehrbuchstabigen Backslash-Befehle (\\[A-Za-z]{2,})
    und bleibt unverändert.
    """
    if _RE_LATEX_CMD.search(expr):
        return latex_to_typst_fallback(expr)
    return expr


def _resolve_tool_path(ctx: Any, tool_key: str) -> str | None:
    win = getattr(ctx, "window", None)
    settings = getattr(win, "settings", None) if win is not None else None
    if settings is not None:
        raw = str(getattr(settings, "tool_paths", {}).get(tool_key, "") or "").strip()
        if raw and (Path(raw).is_file() or shutil.which(raw)):
            return raw
    return shutil.which(tool_key)


def _latex_to_typst_via_pandoc(expr: str, pandoc_exe: str | None) -> str | None:
    if not pandoc_exe:
        return None
    try:
        proc = subprocess.run(
            [pandoc_exe, "-f", "djot", "-t", "typst"],
            input=f"$$`{expr}`\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            creationflags=_SUBPROCESS_FLAGS,
        )
        if proc.returncode != 0:
            return None
        out = proc.stdout.strip()
        m_math = re.match(r"^\$(.*)\$$", out, re.DOTALL)
        if m_math:
            return m_math.group(1).strip()
        return None
    except Exception:
        return None


def render_formula_preview_svg(
    ctx: Any,
    expr: str,
    *,
    syntax: str = "latex",
    cache_dir: Path,
    pandoc_cache: dict[str, str] | None = None,
) -> tuple[bytes | None, str]:
    """Rendert eine Formel 100 % offline über Typst als SVG-Bytes (für QSvgWidget)."""
    clean_expr = expr.strip()
    if not clean_expr:
        return None, "Formel eingeben oder Baustein wählen…"

    typst_bin = _resolve_tool_path(ctx, "typst")
    if not typst_bin:
        return None, "Live-Vorschau benötigt Typst (Einfügen funktioniert trotzdem)."

    if syntax == "typst":
        typst_math = _ensure_typst_math(clean_expr)
    else:
        if pandoc_cache is not None and clean_expr in pandoc_cache:
            typst_math = pandoc_cache[clean_expr]
        else:
            pandoc_exe = _resolve_tool_path(ctx, "pandoc")
            converted = _latex_to_typst_via_pandoc(clean_expr, pandoc_exe)
            typst_math = converted if converted else latex_to_typst_fallback(clean_expr)
            if pandoc_cache is not None and len(pandoc_cache) < 128:
                pandoc_cache[clean_expr] = typst_math

    key = hashlib.sha1(f"{syntax}:{typst_math}".encode("utf-8")).hexdigest()[:12]
    src_typ = cache_dir / f"preview_{key}.typ"
    out_svg = cache_dir / f"preview_{key}.svg"

    if out_svg.is_file():
        return out_svg.read_bytes(), "Vorschau aktuell (Typst)"

    typ_content = (
        '#set page(width: auto, height: auto, margin: 10pt, fill: rgb("#FAF8F3"))\n'
        '#set text(size: 14pt, fill: rgb("#222222"))\n'
        f"$ {typst_math} $\n"
    )
    src_typ.write_text(typ_content, encoding="utf-8")

    try:
        ctx.render_typst(src_typ, out_svg, root_dir=cache_dir)
        if out_svg.is_file():
            return out_svg.read_bytes(), "Vorschau aktuell (Typst)"
        return None, "Vorschau konnte nicht erzeugt werden."
    except Exception as exc:
        msg = str(exc).splitlines()[0] if str(exc) else "Typst-Syntaxfehler"
        return None, f"Vorschau-Hinweis: {msg}"


# -----------------------------------------------------------------------------
# 3. Baustein-Definitionen (LaTeX & Typst)
# -----------------------------------------------------------------------------
PALETTE_TABS: list[tuple[str, list[tuple[str, str, str, str]]]] = [
    # (Reitername, [(Anzeige, Tooltip, LaTeX-Snippet, Typst-Snippet), ...])
    (
        "Basis",
        [
            ("a / b", "Bruch", r"\frac{¦}{}", "(¦) / ()"),
            ("√x", "Quadratwurzel", r"\sqrt{¦}", "sqrt(¦)"),
            ("ⁿ√x", "n-te Wurzel", r"\sqrt[n]{¦}", "root(n, ¦)"),
            ("xⁿ", "Hochgestellt / Potenz", "^{¦}", "^(¦)"),
            ("xₙ", "Tiefgestellt / Index", "_{¦}", "_(¦)"),
            ("( … )", "Wachsende Klammern", r"\left( ¦ \right)", "(¦)"),
            ("| x |", "Betrag", r"\left| ¦ \right|", "abs(¦)"),
            ("x⃗", "Vektor", r"\vec{¦}", "arrow(¦)"),
            ("x̄", "Mittelwert / Querstrich", r"\bar{¦}", "macron(¦)"),
            ("·", "Malpunkt", r" \cdot ", " dot.op "),
            ("±", "Plus-Minus", r" \pm ", " plus.minus "),
            ("≈", "Ungefähr gleich", r" \approx ", " approx "),
            ("≠", "Ungleich", r" \neq ", " != "),
            ("≤", "Kleiner gleich", r" \leq ", " <= "),
            ("≥", "Größer gleich", r" \geq ", " >= "),
        ],
    ),
    (
        "Analysis & Matrix",
        [
            ("∑ Summe", "Summe mit Grenzen", r"\sum_{i=1}^{n} ¦", "sum_(i=1)^n ¦"),
            ("∏ Produkt", "Produkt mit Grenzen", r"\prod_{i=1}^{n} ¦", "product_(i=1)^n ¦"),
            ("∫ Integral", "Bestimmtes Integral", r"\int_{a}^{b} ¦ \,\mathrm{d}x", "integral_a^b ¦ dif x"),
            ("lim", "Grenzwert", r"\lim_{x \to \infty} ¦", "lim_(x -> infinity) ¦"),
            ("d / dx", "Ableitung", r"\frac{\mathrm{d}¦}{\mathrm{d}x}", "(dif ¦) / (dif x)"),
            ("∂ / ∂x", "Partielle Ableitung", r"\frac{\partial ¦}{\partial x}", "(partial ¦) / (partial x)"),
            ("2×2 ( )", "Matrix mit runden Klammern", r"\begin{pmatrix} ¦ & b \\ c & d \end{pmatrix}", "mat(¦, b; c, d)"),
            ("2×2 [ ]", "Matrix mit eckigen Klammern", r"\begin{bmatrix} ¦ & b \\ c & d \end{bmatrix}", 'mat(delim: "[", ¦, b; c, d)'),
            ("Fälle {", "Fallunterscheidung", r"\begin{cases} ¦ & x \geq 0 \\ -x & x < 0 \end{cases}", "cases(¦ & x >= 0, -x & x < 0)"),
            ("Mehrzeilig", "Ausgerichtete Gleichung", r"\begin{aligned} ¦ &= a + b \\ &= c \end{aligned}", "¦ &= a + b \\\n  &= c"),
        ],
    ),
    (
        "Griechisch & Logik",
        [
            ("α", "Alpha", r"\alpha", "alpha"),
            ("β", "Beta", r"\beta", "beta"),
            ("γ", "Gamma", r"\gamma", "gamma"),
            ("δ", "Delta (klein)", r"\delta", "delta"),
            ("ε", "Epsilon", r"\varepsilon", "epsilon"),
            ("θ", "Theta", r"\theta", "theta"),
            ("λ", "Lambda", r"\lambda", "lambda"),
            ("μ", "My", r"\mu", "mu"),
            ("π", "Pi", r"\pi", "pi"),
            ("ρ", "Rho", r"\rho", "rho"),
            ("σ", "Sigma (klein)", r"\sigma", "sigma"),
            ("φ", "Phi", r"\varphi", "phi"),
            ("ω", "Omega (klein)", r"\omega", "omega"),
            ("Δ", "Delta (groß)", r"\Delta", "Delta"),
            ("Σ", "Sigma (groß)", r"\Sigma", "Sigma"),
            ("Ω", "Omega (groß)", r"\Omega", "Omega"),
            ("∞", "Unendlich", r"\infty", "infinity"),
            ("∈", "Element von", r" \in ", " in "),
            ("⇒", "Folgt daraus", r" \Rightarrow ", " => "),
            ("⇔", "Äquivalent", r" \Leftrightarrow ", " <=> "),
        ],
    ),
    (
        "Physik & Chemie",
        [
            ("Einheit", "Aufrechte Einheit", r"\,\mathrm{¦}", ' upright("¦")'),
            ("m/s²", "Beschleunigung", r"\,\mathrm{m/s^2}", ' upright("m/s")^2'),
            ("kJ/mol", "Molare Energie", r"\,\mathrm{kJ/mol}", ' upright("kJ/mol")'),
            ("→ Reaktion", "Reaktionspfeil", r" \rightarrow ", " -> "),
            ("⇌ Gleichgew.", "Gleichgewichtspfeil", r" \rightleftharpoons ", " harpoons.rtlb "),
            ("H₂O", "Wasser", r"\mathrm{H_2O}", 'upright("H")_2 upright("O")'),
            ("CO₂", "Kohlendioxid", r"\mathrm{CO_2}", 'upright("CO")_2'),
            ("¹⁴₆C", "Isotop", r"^{14}_{6}\mathrm{C}", 'attach(upright("C"), tl: 14, bl: 6)'),
            ("E = mc²", "Masse-Energie-Äquivalenz", r"E = m c^2", "E = m c^2"),
            ("Pythagoras", "Satz des Pythagoras", r"a^2 + b^2 = c^2", "a^2 + b^2 = c^2"),
        ],
    ),
]


# -----------------------------------------------------------------------------
# 4. Formel-Werkstatt-Dialog
# -----------------------------------------------------------------------------
class _SvgPreviewWidget(QLabel):
    """Nuitka-sichere SVG-Vorschau auf Basis von PySide6.QtSvg.QSvgRenderer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_svg_bytes(self, svg_bytes: bytes | None, *, max_w: int = 640, max_h: int = 124, max_scale: float = 1.6) -> None:
        if not svg_bytes:
            self.setPixmap(QPixmap())
            return
        renderer = QSvgRenderer(QByteArray(svg_bytes))
        if not renderer.isValid():
            self.setPixmap(QPixmap())
            return
        sz = renderer.defaultSize()
        if sz.width() <= 0 or sz.height() <= 0:
            self.setPixmap(QPixmap())
            return
        scale = min(max_w / sz.width(), max_h / sz.height(), max_scale)
        w = max(48, int(sz.width() * scale))
        h = max(32, int(sz.height() * scale))
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pix = QPixmap(int(w * dpr), int(h * dpr))
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        renderer.render(painter, QRectF(0, 0, w, h))
        painter.end()
        self.setPixmap(pix)


class FormulaEditorDialog(QDialog):
    """Komfortabler Formel-Editor mit Baustein-Palette und Offline-Typst-Live-Vorschau."""

    def __init__(self, ctx: Any, initial_text: str = "", parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.config = ctx.load_config(
            {
                "mode": "display",
                "syntax": "latex",
                "numbered": True,
                "favorites": [
                    {"name": "Masse-Energie", "syntax": "latex", "expr": r"E = m c^2"},
                    {"name": "Gauß-Integral", "syntax": "latex", "expr": r"\int_{-\infty}^{\infty} e^{-x^2}\,\mathrm{d}x = \sqrt{\pi}"},
                ],
            }
        )
        self._loading: bool = False
        self._preview_gen: int = 0
        self._pandoc_cache: dict[str, str] = {}
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="sm_formel_preview_")
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(320)
        self._preview_timer.timeout.connect(self._trigger_preview_render)

        self.result_djot: str = ""

        self.setWindowTitle("Formel-Werkstatt")
        self.resize(760, 680)

        self._build_ui()
        if initial_text.strip():
            self._prefill_from_text(initial_text.strip())
        self._update_djot_preview()
        self._schedule_preview_render()

    def closeEvent(self, event) -> None:
        self._cleanup_resources()
        super().closeEvent(event)

    def _cleanup_resources(self) -> None:
        self._preview_timer.stop()
        self._preview_gen += 1
        try:
            self._tmp_dir.cleanup()
        except Exception:
            pass

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        # 1. Baustein-Palette
        self.palette_tabs = QTabWidget()
        self.palette_tabs.setMaximumHeight(168)
        for tab_name, items in PALETTE_TABS:
            self.palette_tabs.addTab(self._build_palette_page(items), tab_name)
        self.palette_tabs.addTab(self._build_favorites_page(), "Eigene Vorlagen")
        root.addWidget(self.palette_tabs)

        # 2. Formel-Eingabe + Optionen
        input_hdr = QHBoxLayout()
        input_hdr.addWidget(QLabel("Formel-Ausdruck:"))
        input_hdr.addStretch()
        self.syntax_combo = QComboBox()
        self.syntax_combo.addItem("LaTeX / Djot (PDF, HTML, Word)", userData="latex")
        self.syntax_combo.addItem("Typst-Math (direkt)", userData="typst")
        s_idx = self.syntax_combo.findData(str(self.config.get("syntax", "latex")))
        self.syntax_combo.setCurrentIndex(s_idx if s_idx >= 0 else 0)
        self.syntax_combo.currentIndexChanged.connect(self._on_syntax_changed)
        input_hdr.addWidget(QLabel("Syntax:"))
        input_hdr.addWidget(self.syntax_combo)
        root.addLayout(input_hdr)

        self.expr_edit = QPlainTextEdit()
        self.expr_edit.setPlaceholderText(r"z. B. E = m c^2  oder  \frac{a + b}{c}")
        self.expr_edit.setFixedHeight(86)
        self.expr_edit.setStyleSheet("font-family: 'Consolas', 'Courier New', monospace; font-size: 12.5px;")
        self.expr_edit.textChanged.connect(self._on_expr_changed)
        root.addWidget(self.expr_edit)

        # 3. Live-Vorschau (QSvgWidget, 100 % offline)
        prev_frame = QFrame()
        prev_frame.setFrameShape(QFrame.Shape.StyledPanel)
        prev_frame.setStyleSheet(
            "QFrame { background: #FAF8F3; border: 1px solid #C8C1B4; border-radius: 4px; }"
        )
        prev_layout = QVBoxLayout(prev_frame)
        prev_layout.setContentsMargins(8, 6, 8, 6)
        prev_layout.setSpacing(4)

        self.svg_widget = _SvgPreviewWidget()
        self.svg_widget.setMinimumHeight(88)
        self.svg_widget.setMaximumHeight(140)
        prev_layout.addWidget(self.svg_widget, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview_status_lbl = QLabel("Formel eingeben oder Baustein wählen…")
        self.preview_status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_status_lbl.setStyleSheet("color: #6E6A62; font-size: 11px; border: none;")
        prev_layout.addWidget(self.preview_status_lbl)
        root.addWidget(prev_frame)

        # 4. Darstellungs-Optionen
        form = QFormLayout()
        form.setSpacing(6)

        mode_row = QHBoxLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Inline im Fließtext ($`…`)", userData="inline")
        self.mode_combo.addItem("Abgesetzt / zentriert ($$`…`)", userData="display")
        self.mode_combo.addItem("Nummerierte Gleichung (::: formel)", userData="numbered")
        m_idx = self.mode_combo.findData(str(self.config.get("mode", "display")))
        self.mode_combo.setCurrentIndex(m_idx if m_idx >= 0 else 1)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)

        self.numbered_check = QCheckBox("Gleichungsnummer (1), (2)…")
        self.numbered_check.setChecked(bool(self.config.get("numbered", True)))
        self.numbered_check.toggled.connect(self._update_djot_preview)

        mode_row.addWidget(self.mode_combo, 1)
        mode_row.addSpacing(10)
        mode_row.addWidget(self.numbered_check)
        form.addRow("Darstellung:", mode_row)

        meta_row = QHBoxLayout()
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("optional, z. B. eq-energie (für @eq-energie)")
        self.label_edit.textChanged.connect(self._update_djot_preview)

        self.desc_edit = QLineEdit()
        self.desc_edit.setPlaceholderText("optionale kurze Erläuterung unter der Gleichung")
        self.desc_edit.textChanged.connect(self._update_djot_preview)

        meta_row.addWidget(self.label_edit, 1)
        meta_row.addWidget(QLabel("  Legende:"))
        meta_row.addWidget(self.desc_edit, 2)
        self.meta_row_label = QLabel("Querverweis-Label:")
        form.addRow(self.meta_row_label, meta_row)

        root.addLayout(form)
        self._sync_mode_controls()

        # 5. Djot-Vorschau
        root.addWidget(QLabel("Djot-Ausgabe:"))
        self.djot_preview = QTextEdit()
        self.djot_preview.setReadOnly(True)
        self.djot_preview.setFixedHeight(78)
        self.djot_preview.setStyleSheet("font-family: 'Consolas', 'Courier New', monospace; font-size: 11.5px;")
        root.addWidget(self.djot_preview)

        # 6. Dialog-Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Einfügen")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _build_palette_page(self, items: list[tuple[str, str, str, str]]) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(4)
        cols = 5
        for idx, (label, tip, latex_snip, typst_snip) in enumerate(items):
            btn = QPushButton(label)
            btn.setToolTip(f"{tip}\nLaTeX: {latex_snip.replace('¦', '…')}\nTypst: {typst_snip.replace('¦', '…')}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _chk=False, ls=latex_snip, ts=typst_snip: self._insert_snippet(ls, ts)
            )
            grid.addWidget(btn, idx // cols, idx % cols)
        return page

    def _build_favorites_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        self.fav_list = QListWidget()
        self.fav_list.itemDoubleClicked.connect(self._apply_selected_favorite)
        self._reload_favorites_list()
        layout.addWidget(self.fav_list, 1)

        btn_col = QVBoxLayout()
        btn_use = QPushButton("Übernehmen")
        btn_use.clicked.connect(self._apply_selected_favorite)
        btn_save = QPushButton("Aktuelle merken…")
        btn_save.clicked.connect(self._save_current_favorite)
        btn_del = QPushButton("Entfernen")
        btn_del.clicked.connect(self._remove_selected_favorite)
        btn_col.addWidget(btn_use)
        btn_col.addWidget(btn_save)
        btn_col.addWidget(btn_del)
        btn_col.addStretch()
        layout.addLayout(btn_col)
        return page

    def _reload_favorites_list(self) -> None:
        self.fav_list.clear()
        for fav in self.config.get("favorites", []):
            if not isinstance(fav, dict):
                continue
            name = str(fav.get("name", "")).strip() or "Vorlage"
            expr = str(fav.get("expr", "")).strip()
            syn = str(fav.get("syntax", "latex")).strip()
            if not expr:
                continue
            item = QListWidgetItem(f"{name}  [{syn}]  —  {expr[:48]}")
            item.setData(Qt.ItemDataRole.UserRole, {"name": name, "syntax": syn, "expr": expr})
            self.fav_list.addItem(item)

    def _apply_selected_favorite(self) -> None:
        item = self.fav_list.currentItem()
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole) or {}
        syn = str(data.get("syntax", "latex"))
        expr = str(data.get("expr", ""))
        self._loading = True
        try:
            idx = self.syntax_combo.findData(syn)
            if idx >= 0:
                self.syntax_combo.setCurrentIndex(idx)
            self.expr_edit.setPlainText(expr)
        finally:
            self._loading = False
        self._sync_mode_controls()
        self._update_djot_preview()
        self._schedule_preview_render()

    def _save_current_favorite(self) -> None:
        expr = self.expr_edit.toPlainText().strip()
        if not expr:
            QMessageBox.information(self, "Leere Formel", "Bitte zuerst eine Formel eingeben.")
            return
        name, ok = QInputDialog.getText(self, "Vorlage speichern", "Name für diese Formel-Vorlage:")
        if not ok or not name.strip():
            return
        favs = list(self.config.get("favorites", []))
        favs.append(
            {
                "name": name.strip(),
                "syntax": str(self.syntax_combo.currentData() or "latex"),
                "expr": expr,
            }
        )
        self.config["favorites"] = favs
        self.ctx.save_config(self.config)
        self._reload_favorites_list()

    def _remove_selected_favorite(self) -> None:
        row = self.fav_list.currentRow()
        if row < 0:
            return
        favs = list(self.config.get("favorites", []))
        if row < len(favs):
            favs.pop(row)
            self.config["favorites"] = favs
            self.ctx.save_config(self.config)
            self._reload_favorites_list()

    def _insert_snippet(self, latex_snip: str, typst_snip: str) -> None:
        syntax = str(self.syntax_combo.currentData() or "latex")
        snip = typst_snip if syntax == "typst" else latex_snip
        cur = self.expr_edit.textCursor()
        selected = cur.selectedText().replace("\u2029", "\n")

        if "¦" in snip:
            before, after = snip.split("¦", 1)
            cur.insertText(before + selected + after)
            if not selected:
                pos = cur.position() - len(after)
                cur.setPosition(pos)
                self.expr_edit.setTextCursor(cur)
        else:
            cur.insertText(snip)
        self.expr_edit.setFocus()

    def _sync_mode_controls(self) -> None:
        mode = str(self.mode_combo.currentData() or "display")
        syntax = str(self.syntax_combo.currentData() or "latex")
        # Typst-Math benötigt immer den ::: formel-Block
        is_block_div = mode == "numbered" or syntax == "typst"
        self.numbered_check.setEnabled(is_block_div)
        self.label_edit.setEnabled(is_block_div)
        self.desc_edit.setEnabled(is_block_div)
        self.meta_row_label.setEnabled(is_block_div)

    def _on_syntax_changed(self) -> None:
        if self._loading:
            return
        if str(self.syntax_combo.currentData() or "latex") == "typst":
            self._loading = True
            try:
                num_idx = self.mode_combo.findData("numbered")
                if num_idx >= 0 and self.mode_combo.currentData() != "numbered":
                    self.mode_combo.setCurrentIndex(num_idx)
                cur_expr = self.expr_edit.toPlainText().strip()
                if cur_expr and _RE_LATEX_CMD.search(cur_expr):
                    self.expr_edit.setPlainText(latex_to_typst_fallback(cur_expr))
            finally:
                self._loading = False
        self._sync_mode_controls()
        self._update_djot_preview()
        self._schedule_preview_render()

    def _on_mode_changed(self) -> None:
        if self._loading:
            return
        self._sync_mode_controls()
        self._update_djot_preview()

    def _on_expr_changed(self) -> None:
        if self._loading:
            return
        self._update_djot_preview()
        self._schedule_preview_render()

    def _prefill_from_text(self, raw: str) -> None:
        self._loading = True
        try:
            m_div = _RE_FORMEL_BLOCK.match(raw)
            if m_div:
                data = parse_formel_block(m_div)
                self.expr_edit.setPlainText(data["expr"])
                s_idx = self.syntax_combo.findData(data["syntax"])
                if s_idx >= 0:
                    self.syntax_combo.setCurrentIndex(s_idx)
                m_idx = self.mode_combo.findData("numbered")
                if m_idx >= 0:
                    self.mode_combo.setCurrentIndex(m_idx)
                self.numbered_check.setChecked(bool(data["nummeriert"]))
                self.label_edit.setText(data["label_name"])
                self.desc_edit.setText(data["beschreibung"])
            elif _RE_DJOT_DISPLAY_MATH.match(raw):
                self.expr_edit.setPlainText(_RE_DJOT_DISPLAY_MATH.match(raw).group(1).strip())
                self.mode_combo.setCurrentIndex(self.mode_combo.findData("display"))
            elif _RE_DJOT_INLINE_MATH.match(raw):
                self.expr_edit.setPlainText(_RE_DJOT_INLINE_MATH.match(raw).group(1).strip())
                self.mode_combo.setCurrentIndex(self.mode_combo.findData("inline"))
            else:
                self.expr_edit.setPlainText(_strip_math_fences(raw))
            self._sync_mode_controls()
        finally:
            self._loading = False

    def build_djot(self) -> str:
        expr = self.expr_edit.toPlainText().strip()
        if not expr:
            return ""
        mode = str(self.mode_combo.currentData() or "display")
        syntax = str(self.syntax_combo.currentData() or "latex")

        if syntax == "latex" and mode == "inline":
            single_line = " ".join(expr.splitlines()).strip()
            return f"$`{single_line}`"
        if syntax == "latex" and mode == "display":
            return f"$$`{expr}`"

        # Nummerierte Gleichung oder Typst-Math -> ::: formel {...}
        attrs: list[str] = []
        raw_lbl = re.sub(r"[^A-Za-z0-9_:-]+", "-", self.label_edit.text().strip().lstrip("#")).strip("-")
        if raw_lbl:
            attrs.append(f"#{raw_lbl}")
        if syntax == "typst":
            attrs.append("syntax=typst")
        if not self.numbered_check.isChecked():
            attrs.append("nummeriert=false")

        opener = f"::: formel {{{' '.join(attrs)}}}" if attrs else "::: formel"
        lines = [opener]
        if syntax == "typst":
            lines.append(expr)
        else:
            lines.append(f"$$`{expr}`")
        desc = self.desc_edit.text().strip()
        if desc:
            lines.append("")
            lines.append(desc)
        lines.append(":::")
        return "\n".join(lines)

    def _update_djot_preview(self) -> None:
        if self._loading:
            return
        self.djot_preview.setPlainText(self.build_djot())

    def _schedule_preview_render(self) -> None:
        if self._loading:
            return
        expr = self.expr_edit.toPlainText().strip()
        if not expr:
            self.svg_widget.set_svg_bytes(None)
            self.preview_status_lbl.setText("Formel eingeben oder Baustein wählen…")
            return
        self.preview_status_lbl.setText("Rendere Vorschau…")
        self._preview_timer.start()

    def _trigger_preview_render(self) -> None:
        expr = self.expr_edit.toPlainText().strip()
        if not expr:
            return
        syntax = str(self.syntax_combo.currentData() or "latex")
        self._preview_gen += 1
        my_gen = self._preview_gen
        cache_dir = Path(self._tmp_dir.name)

        def _work():
            return render_formula_preview_svg(
                self.ctx,
                expr,
                syntax=syntax,
                cache_dir=cache_dir,
                pandoc_cache=self._pandoc_cache,
            )

        def _done(result):
            if my_gen != self._preview_gen:
                return
            svg_bytes, status = result
            self.svg_widget.set_svg_bytes(svg_bytes, max_w=640, max_h=124, max_scale=1.6)
            self.preview_status_lbl.setText(status)

        def _err(err_msg: str):
            if my_gen != self._preview_gen:
                return
            self.svg_widget.set_svg_bytes(None)
            self.preview_status_lbl.setText(f"Vorschau-Hinweis: {err_msg}")

        if hasattr(self.ctx, "run_background"):
            self.ctx.run_background(_work, on_done=_done, on_error=_err)
        else:
            _done(_work())

    def _on_accept(self) -> None:
        djot = self.build_djot()
        if not djot:
            QMessageBox.warning(self, "Keine Formel", "Bitte gib zuerst einen Formel-Ausdruck ein.")
            return
        self.result_djot = djot
        self.config["mode"] = str(self.mode_combo.currentData() or "display")
        self.config["syntax"] = str(self.syntax_combo.currentData() or "latex")
        self.config["numbered"] = self.numbered_check.isChecked()
        self.ctx.save_config(self.config)
        self._cleanup_resources()
        self.accept()


# -----------------------------------------------------------------------------
# 5. Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def _describe_formel_capsule(raw_text: str, _span: Any) -> tuple[str, str]:
    m = _RE_FORMEL_BLOCK.match(raw_text.strip())
    if not m:
        return "∑ Formel", "Doppelklick zum Bearbeiten"
    data = parse_formel_block(m)
    lbl = f" ({data['label_name']})" if data["label_name"] else ""
    syn = "Typst" if data["syntax"] == "typst" else "LaTeX"
    short_expr = " ".join(data["expr"].split())
    if len(short_expr) > 46:
        short_expr = short_expr[:45] + "…"
    return f"∑ Formel{lbl}", f"{syn} · {short_expr or 'leer'}"


def _hover_formel_html(info: Any) -> str | None:
    if not isinstance(info, dict):
        return None
    raw = str(info.get("text", "")).strip()
    m = _RE_FORMEL_BLOCK.match(raw)
    if not m:
        return None
    data = parse_formel_block(m)
    title = f"∑ Formel ({html_lib.escape(data['label_name'])})" if data["label_name"] else "∑ Formel"
    expr_html = html_lib.escape(data["expr"][:160])
    extra = f"<br><i>{html_lib.escape(data['beschreibung'])}</i>" if data["beschreibung"] else ""
    return (
        f"<b>{title}</b><br>"
        f"<code>{expr_html}</code>{extra}<br>"
        "<span style='color:#777; font-size:11px;'>Doppelklick / Strg+Klick: In Formel-Werkstatt bearbeiten</span>"
    )


def register(ctx) -> None:
    """Einstiegspunkt der Formel-Werkstatt."""
    open_dialogs: list[FormulaEditorDialog] = []

    def open_formula_dialog(initial_text: str = "") -> None:
        sel = initial_text or ctx.get_selection().strip()
        dlg = FormulaEditorDialog(ctx, initial_text=sel, parent=ctx.window)
        open_dialogs.append(dlg)
        try:
            if dlg.exec() and dlg.result_djot:
                is_block = dlg.result_djot.startswith((":::", "$$"))
                snippet = f"\n\n{dlg.result_djot}\n\n" if is_block else dlg.result_djot
                if sel:
                    ctx.replace_selection(snippet)
                else:
                    ctx.insert_text(snippet)
                ctx.show_status("Formel eingefügt.", 3000)
        finally:
            if dlg in open_dialogs:
                open_dialogs.remove(dlg)

    def _edit_formel_element(info: Any) -> bool:
        if not isinstance(info, dict):
            return False
        raw_text = str(info.get("text", "")).strip()
        start = info.get("start")
        end = info.get("end")
        dlg = FormulaEditorDialog(ctx, initial_text=raw_text, parent=ctx.window)
        open_dialogs.append(dlg)
        try:
            if dlg.exec() and dlg.result_djot:
                editor = ctx.editor
                if isinstance(start, int) and isinstance(end, int) and end >= start:
                    cur = editor.textCursor()
                    doc_max = max(0, editor.document().characterCount() - 1)
                    lo = max(0, min(start, doc_max))
                    hi = max(lo, min(end, doc_max))
                    raw_slice = editor.toPlainText()
                    had_nl = hi > lo and hi <= len(raw_slice) and raw_slice[lo:hi].endswith("\n")
                    replacement = dlg.result_djot.strip() + ("\n" if had_nl else "")
                    cur.beginEditBlock()
                    cur.setPosition(lo)
                    cur.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
                    cur.insertText(replacement)
                    cur.endEditBlock()
                    editor.setTextCursor(cur)
                    analyzer = getattr(ctx, "analyzer", None)
                    if analyzer is not None:
                        analyzer.reparse_now()
                else:
                    ctx.replace_selection(f"\n{dlg.result_djot}\n")
                ctx.show_status("Formel aktualisiert.", 3000)
        finally:
            if dlg in open_dialogs:
                open_dialogs.remove(dlg)
        return True

    def _on_export_options(options: Any) -> None:
        fmt = str(getattr(options, "format_key", "") or "").lower()
        if fmt in ("", "pdf_book", "pdf_letter"):
            if hasattr(options, "typst_imports") and "formel_style.typ" not in options.typst_imports:
                options.typst_imports.append("formel_style.typ")
        elif fmt in ("epub", "html", "html_site"):
            if hasattr(options, "extra_css") and _HTML_FORMEL_CSS not in options.extra_css:
                options.extra_css.append(_HTML_FORMEL_CSS)

    ctx.on("on_export_options", _on_export_options)
    ctx.register_export_preprocessor(preprocess_formel_djot, priority=40)
    ctx.register_capsule_provider("formel", label_fn=_describe_formel_capsule, icon="∑")
    ctx.register_element_handler("div:formel", _edit_formel_element)
    ctx.register_hover_provider("div:formel", _hover_formel_html)

    ctx.add_command(
        title="Formel-Werkstatt öffnen…",
        callback=open_formula_dialog,
        shortcut="Ctrl+Alt+F",
        keywords="formel mathe gleichung latex typst bruch integral summe matrix chemie",
    )

    ctx.add_panel_button(
        "tools",
        "∑ Formel-Werkstatt…",
        open_formula_dialog,
        tooltip="Formel-Baukasten mit Offline-Live-Vorschau & nummerierten Gleichungen (Strg+Alt+F)",
    )

    def _on_context_menu(menu, _editor) -> None:
        act = QAction("∑ Formel-Werkstatt…", menu)
        act.triggered.connect(lambda: open_formula_dialog())
        menu.addAction(act)

    ctx.add_context_menu_hook(_on_context_menu)

    def _cleanup() -> None:
        for dlg in list(open_dialogs):
            try:
                dlg.close()
            except Exception:
                pass
        open_dialogs.clear()

    ctx.on_unload(_cleanup)
