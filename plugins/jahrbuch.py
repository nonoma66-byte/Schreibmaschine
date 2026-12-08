from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

PLUGIN_META = {
    "name": "Jahrbuch & Sammelband",
    "version": "1.1",
    "category": "Werkzeuge",
    "modes": ["publication"],
    "description": (
        "Beitragsköpfe (::: beitrag), 2er-/3er-Bildreihen (::: bildreihe), "
        "Korrespondenzanschrift, Reihen-Einstellungen (projekt.yaml) und "
        "LaTeX-Import (.tex -> .dj) für Jahrbücher und Sammelbände."
    ),
}

_RUBRIKEN = ("Aufsätze", "Quellen", "Rezensionen", "Chronik", "Vorwort", "Miszellen")

_FRAC_MAP = {
    ("1", "2"): "½",
    ("1", "3"): "⅓",
    ("2", "3"): "⅔",
    ("1", "4"): "¼",
    ("3", "4"): "¾",
    ("1", "6"): "⅙",
    ("5", "6"): "⅚",
}


def _typst_str(val: str) -> str:
    """Escaped einen Python-String sicher für Typst-Anführungszeichen."""
    return (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\n")
        .strip()
    )


def _typst_markup(val: str) -> str:
    """Bereitet Text für Typst-Markup-Blöcke [...] vor."""
    return val.strip().replace("\n", " \\\n  ")


def _is_typst_book_export(options: Any) -> bool:
    if options is None:
        return True
    fmt = str(getattr(options, "format_key", "") or "").lower()
    return fmt in ("", "pdf_book")


def _is_jahrbuch_template(options: Any) -> bool:
    """True, wenn explizit eine Jahrbuch- oder Mitteilungen-Typst-Vorlage gewählt ist."""
    tpl = getattr(options, "template_path", None)
    if not tpl:
        return False
    name = Path(str(tpl)).name.lower()
    return "jahrbuch" in name or "mitteilungen" in name


# -----------------------------------------------------------------------------
# 1. Export-Preprocessor: ::: beitrag, ::: bildreihe, ::: korrespondenz
#    Typst-Premiumpfad für pdf_book + sauberer Djot-Fallback für ePub/HTML/ODT
# -----------------------------------------------------------------------------
_RE_BEITRAG = re.compile(
    r"^:::\s*beitrag\s*\n(.*?)\n:::\s*$",
    re.MULTILINE | re.DOTALL,
)

_RE_BILDREIHE = re.compile(
    r"^:::\s*bildreihe(?:\s*\{([^}]*)\})?\s*\n(.*?)\n:::\s*$",
    re.MULTILINE | re.DOTALL,
)

_RE_KORRESP = re.compile(
    r"^:::\s*korrespondenz\s*\n(.*?)\n:::\s*$",
    re.MULTILINE | re.DOTALL,
)

_RE_IMG_LINE = re.compile(r"^!\[(.*?)\]\(([^)]+)\)\s*$")


def _parse_kv_lines(body: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in body.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip().lower()] = v.strip()
    return data


def _convert_beitrag_typst(match: re.Match) -> str:
    data = _parse_kv_lines(match.group(1))
    rubrik = _typst_str(data.get("rubrik", "Aufsätze"))
    autor = _typst_str(data.get("autor", ""))
    autor_sort = _typst_str(data.get("autor_sort", autor))
    ort = _typst_str(data.get("ort", ""))
    titel = _typst_str(data.get("titel", ""))
    untertitel = _typst_str(data.get("untertitel", ""))

    return (
        "```=typst\n"
        "#beitrag(\n"
        f'  rubrik: "{rubrik}",\n'
        f'  autor: "{autor}",\n'
        f'  autor_sort: "{autor_sort}",\n'
        f'  ort: "{ort}",\n'
        f'  titel: "{titel}",\n'
        f'  untertitel: "{untertitel}",\n'
        ")\n"
        "```"
    )


def _convert_beitrag_fallback(match: re.Match) -> str:
    data = _parse_kv_lines(match.group(1))
    lines: list[str] = []
    if data.get("rubrik"):
        lines.append(f"_{data['rubrik']}_\n")
    if data.get("titel"):
        lines.append(f"# {data['titel']}")
    if data.get("untertitel"):
        lines.append(f"\n## {data['untertitel']}")
    if data.get("autor"):
        ort = f", {data['ort']}" if data.get("ort") else ""
        lines.append(f"\n_Von {data['autor']}{ort}_")
    return "\n".join(lines).strip()


def _parse_bildreihe(match: re.Match):
    attrs_raw = match.group(1) or ""
    body = match.group(2)

    hoehe = "4.5cm"
    buchstaben = "true"
    m_h = re.search(r"hoehe\s*=\s*([0-9.]+(?:cm|mm|pt))", attrs_raw)
    if m_h:
        hoehe = m_h.group(1)
    if re.search(r"buchstaben\s*=\s*false", attrs_raw, re.IGNORECASE):
        buchstaben = "false"

    images: list[tuple[str, str]] = []
    text_lines: list[str] = []
    quelle_lines: list[str] = []

    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_img = _RE_IMG_LINE.match(line)
        if m_img:
            sub, path = m_img.group(1).strip(), m_img.group(2).strip()
            images.append((path, sub))
        elif re.match(r"^(Quellen?|Fotos?|Abbildungsnachweis)\s*:", line, re.IGNORECASE):
            quelle_lines.append(line)
        else:
            text_lines.append(line)

    return images, text_lines, quelle_lines, hoehe, buchstaben


def _convert_bildreihe_typst(match: re.Match) -> str:
    images, text_lines, quelle_lines, hoehe, buchstaben = _parse_bildreihe(match)
    if not images:
        return match.group(0)

    eintraege = "\n".join(
        f'    ("{_typst_str(p)}", "{_typst_str(s)}"),'
        for p, s in images
    )
    cap_txt = _typst_markup("\n".join(text_lines))
    quelle_txt = _typst_markup("\n".join(quelle_lines))
    quelle_arg = f"  quelle: [{quelle_txt}],\n" if quelle_txt else ""

    return (
        "```=typst\n"
        "#bildreihe(\n"
        "  (\n"
        f"{eintraege}\n"
        "  ),\n"
        f"  [{cap_txt}],\n"
        f"{quelle_arg}"
        f"  hoehe: {hoehe},\n"
        f"  buchstaben: {buchstaben},\n"
        ")\n"
        "```"
    )


def _convert_bildreihe_fallback(match: re.Match) -> str:
    images, text_lines, quelle_lines, _hoehe, _buchstaben = _parse_bildreihe(match)
    if not images:
        return match.group(0)
    out = [f"![{sub}]({path})" for path, sub in images]
    if text_lines:
        out.append("\n_" + " ".join(text_lines) + "_")
    if quelle_lines:
        out.append(" ".join(quelle_lines))
    return "\n\n".join(out)


def _convert_korresp_typst(match: re.Match) -> str:
    lines = [ln.strip() for ln in match.group(1).splitlines() if ln.strip()]
    if not lines:
        return ""
    args = ",\n".join(f'  "{_typst_str(ln)}"' for ln in lines)
    return f"```=typst\n#korrespondenz(\n{args},\n)\n```"


def _convert_korresp_fallback(match: re.Match) -> str:
    lines = [ln.strip() for ln in match.group(1).splitlines() if ln.strip()]
    if not lines:
        return ""
    return "*Korrespondenzanschrift:*\\\n" + "\\\n".join(lines)


def preprocess_jahrbuch_djot(djot_text: str, options: Any = None) -> str:
    """Wandelt Jahrbuch-Container vor Pandoc in Typst (PDF) oder Standard-Djot (ePub/HTML/ODT) um."""
    if _is_typst_book_export(options):
        text = _RE_BEITRAG.sub(_convert_beitrag_typst, djot_text)
        text = _RE_BILDREIHE.sub(_convert_bildreihe_typst, text)
        text = _RE_KORRESP.sub(_convert_korresp_typst, text)
        return text
    text = _RE_BEITRAG.sub(_convert_beitrag_fallback, djot_text)
    text = _RE_BILDREIHE.sub(_convert_bildreihe_fallback, text)
    text = _RE_KORRESP.sub(_convert_korresp_fallback, text)
    return text


# -----------------------------------------------------------------------------
# 2. Dialog: Projektweite Jahrbuch-Einstellungen (gespeichert in projekt.yaml)
# -----------------------------------------------------------------------------
class _JahrbuchConfigDialog(QDialog):
    def __init__(self, cfg: dict[str, Any], project_root: Path | None, parent=None):
        super().__init__(parent)
        self.project_root = project_root
        self.setWindowTitle("Jahrbuch: Reihen- & Band-Einstellungen (projekt.yaml)")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.series_title = QLineEdit(str(cfg.get("series_title", "")))
        self.series_title.setPlaceholderText("z. B. Jahrbuch für Regionalgeschichte")

        self.volume = QLineEdit(str(cfg.get("volume", "")))
        self.volume.setPlaceholderText("z. B. 35")

        self.year = QLineEdit(str(cfg.get("year", "")))
        self.year.setPlaceholderText("z. B. 2026")

        self.editor = QLineEdit(str(cfg.get("editor", "")))
        self.editor.setPlaceholderText("z. B. Herausgegeben von ...")

        self.imprint = QLineEdit(str(cfg.get("imprint", "")))
        self.imprint.setPlaceholderText("z. B. Ort 2026")

        self.issn = QLineEdit(str(cfg.get("issn", "")))
        self.isbn = QLineEdit(str(cfg.get("isbn", "")))

        signet_row = QHBoxLayout()
        self.signet = QLineEdit(str(cfg.get("signet", "")))
        self.signet.setPlaceholderText("Optional: Pfad zu Logo/Signet (z. B. bilder/signet.png)")
        btn_signet = QPushButton("Wählen…")
        btn_signet.clicked.connect(self._pick_signet)
        signet_row.addWidget(self.signet, stretch=1)
        signet_row.addWidget(btn_signet)

        self.publisher_info = QTextEdit()
        self.publisher_info.setPlainText(str(cfg.get("publisher_info", "")))
        self.publisher_info.setPlaceholderText("Impressum-Text (Herausgeber, Kontakt, Druckerei, Förderung)")
        self.publisher_info.setMaximumHeight(95)

        self.margin_mode = QComboBox()
        self.margin_mode.addItem("Automatisch (170×240 klassisch / sonst KOMA-DIV)", userData="auto")
        self.margin_mode.addItem("Immer KOMA-DIV-Satzspiegel", userData="div")
        self.margin_mode.addItem("Manuelle Ränder aus Export-Dialog", userData="manual")
        idx_m = self.margin_mode.findData(str(cfg.get("margin_mode", "auto")))
        if idx_m >= 0:
            self.margin_mode.setCurrentIndex(idx_m)

        div_row = QHBoxLayout()
        self.div_spin = QDoubleSpinBox()
        self.div_spin.setRange(6.0, 16.0)
        self.div_spin.setSingleStep(0.5)
        self.div_spin.setValue(float(cfg.get("div", 10.0)))
        self.bcor_spin = QDoubleSpinBox()
        self.bcor_spin.setRange(0.0, 20.0)
        self.bcor_spin.setSingleStep(1.0)
        self.bcor_spin.setSuffix(" mm")
        self.bcor_spin.setValue(float(cfg.get("bcor", 4.0)))
        div_row.addWidget(self.div_spin)
        div_row.addWidget(QLabel("  Bindekorrektur (BCOR):"))
        div_row.addWidget(self.bcor_spin)
        div_row.addStretch()

        self.chk_frontmatter = QCheckBox("Titelei (Schmutztitel, Haupttitel, Impressum & Verzeichnisse) erzeugen")
        self.chk_frontmatter.setChecked(bool(cfg.get("frontmatter", False)))

        self.chk_frame_images = QCheckBox("Abbildungen mit feinem 0,4-pt-Rahmen einfassen")
        self.chk_frame_images.setChecked(bool(cfg.get("frame_images", True)))

        self.chk_footnote_relax = QCheckBox("Schusterjungen-/Hurenkinder-Schutz in sehr langen Fußnoten lockern")
        self.chk_footnote_relax.setChecked(bool(cfg.get("footnote_relax", False)))

        form.addRow("Reihentitel:", self.series_title)
        form.addRow("Band / Jahrgang:", self.volume)
        form.addRow("Erscheinungsjahr:", self.year)
        form.addRow("Herausgeber / Mitwirkung:", self.editor)
        form.addRow("Ort / Jahr (Titelblatt):", self.imprint)
        form.addRow("ISSN:", self.issn)
        form.addRow("ISBN:", self.isbn)
        form.addRow("Signet / Logo:", signet_row)
        form.addRow("Impressum:", self.publisher_info)
        form.addRow("Satzspiegel:", self.margin_mode)
        form.addRow("KOMA-DIV-Faktor:", div_row)
        form.addRow("", self.chk_frontmatter)
        form.addRow("", self.chk_frame_images)
        form.addRow("", self.chk_footnote_relax)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _pick_signet(self) -> None:
        start_dir = str(self.project_root) if self.project_root else ""
        path, _ = QFileDialog.getOpenFileName(
            self, "Signet / Logo wählen", start_dir, "Bilder (*.png *.jpg *.jpeg *.svg);;Alle Dateien (*)"
        )
        if not path:
            return
        p = Path(path)
        if self.project_root:
            try:
                p = p.relative_to(self.project_root)
            except ValueError:
                pass
        self.signet.setText(str(p).replace("\\", "/"))

    def values(self) -> dict[str, Any]:
        return {
            "series_title": self.series_title.text().strip(),
            "volume": self.volume.text().strip(),
            "year": self.year.text().strip(),
            "editor": self.editor.text().strip(),
            "imprint": self.imprint.text().strip(),
            "issn": self.issn.text().strip(),
            "isbn": self.isbn.text().strip(),
            "signet": self.signet.text().strip(),
            "publisher_info": self.publisher_info.toPlainText().strip(),
            "margin_mode": str(self.margin_mode.currentData() or "auto"),
            "div": self.div_spin.value(),
            "bcor": self.bcor_spin.value(),
            "frontmatter": self.chk_frontmatter.isChecked(),
            "frame_images": self.chk_frame_images.isChecked(),
            "footnote_relax": self.chk_footnote_relax.isChecked(),
        }


# -----------------------------------------------------------------------------
# 3. Dialog: Beitragskopf & Korrespondenzanschrift einfügen
# -----------------------------------------------------------------------------
class _BeitragDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Jahrbuch: Beitragskopf einfügen")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.rubrik = QComboBox()
        self.rubrik.addItems(_RUBRIKEN)
        self.rubrik.setEditable(True)

        self.autor = QLineEdit()
        self.autor.setPlaceholderText("z. B. Vorname Nachname")
        self.autor_sort = QLineEdit()
        self.autor_sort.setPlaceholderText("z. B. Nachname, Vorname (wird automatisch vorgeschlagen)")
        self.autor.textChanged.connect(self._auto_sort)

        self.ort = QLineEdit()
        self.ort.setPlaceholderText("z. B. Musterstadt")

        self.titel = QLineEdit()
        self.untertitel = QLineEdit()

        self.korresp = QTextEdit()
        self.korresp.setPlaceholderText("Optional: Korrespondenzanschrift (Name, Straße, PLZ Ort, E-Mail)")
        self.korresp.setMaximumHeight(85)

        form.addRow("Rubrik:", self.rubrik)
        form.addRow("Autor(en):", self.autor)
        form.addRow("Sortiername:", self.autor_sort)
        form.addRow("Ort:", self.ort)
        form.addRow("Titel:", self.titel)
        form.addRow("Untertitel:", self.untertitel)
        form.addRow("Anschrift:", self.korresp)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _auto_sort(self, text: str) -> None:
        parts = [p for p in text.strip().split() if p]
        if len(parts) >= 2 and not self.autor_sort.isModified():
            self.autor_sort.setText(f"{parts[-1]}, {' '.join(parts[:-1])}")

    def build_djot(self) -> str:
        block = (
            "::: beitrag\n"
            f"rubrik: {self.rubrik.currentText().strip()}\n"
            f"autor: {self.autor.text().strip()}\n"
            f"autor_sort: {self.autor_sort.text().strip()}\n"
            f"ort: {self.ort.text().strip()}\n"
            f"titel: {self.titel.text().strip()}\n"
            f"untertitel: {self.untertitel.text().strip()}\n"
            ":::\n\n"
        )
        adr = self.korresp.toPlainText().strip()
        if adr:
            block += f"\n\n::: korrespondenz\n{adr}\n:::\n"
        return block


# -----------------------------------------------------------------------------
# 4. LaTeX-Import (.tex -> .dj) für bestehende Jahrbuch-Beiträge
# -----------------------------------------------------------------------------
def _split_caption_quelle(raw: str) -> tuple[str, str]:
    """Trennt Bildunterschrift und {\\scriptsize Quelle: ...} aus LaTeX-Captions."""
    txt = raw.strip().lstrip("\\").strip()
    m = re.search(r"\{\\(?:scriptsize|footnotesize)\s*(.*?)\}\s*$", txt, re.DOTALL)
    quelle = ""
    if m:
        quelle = m.group(1).strip()
        txt = txt[: m.start()].rstrip(" \\\n")
    txt = re.sub(r"\\\\\s*", "\n", txt).strip()
    quelle = re.sub(r"\\\\\s*", " ", quelle).strip()
    quelle = re.sub(r"\\url\{([^}]+)\}", r"\1", quelle)
    return txt, quelle


def _clean_tex_path(p: str) -> str:
    return re.sub(r"^(\.\.?/)+", "", p.strip())


def _import_jahrbuch_latex(ctx) -> None:
    file_path, _ = QFileDialog.getOpenFileName(
        ctx.window,
        "Jahrbuch: LaTeX-Beitrag (.tex) importieren",
        "",
        "LaTeX-Dateien (*.tex);;Alle Dateien (*)",
    )
    if not file_path:
        return

    try:
        tex = Path(file_path).read_text(encoding="utf-8")
    except OSError as exc:
        QMessageBox.warning(ctx.window, "Import-Fehler", str(exc))
        return

    placeholders: dict[str, str] = {}

    def _stash(djot_block: str) -> str:
        token = f"JBBLOCKPLACEHOLDER{len(placeholders)}END"
        placeholders[token] = djot_block
        return f"\n\n{token}\n\n"

    # 1. \Kapitel{Rubrik}{Autor}{Ort}{Titel}{Untertitel}
    def _rep_kapitel(m: re.Match) -> str:
        rub, aut, ort, tit, sub = (g.strip() for g in m.groups())
        parts = aut.split()
        asort = f"{parts[-1]}, {' '.join(parts[:-1])}" if len(parts) >= 2 else aut
        return _stash(
            "::: beitrag\n"
            f"rubrik: {rub}\n"
            f"autor: {aut}\n"
            f"autor_sort: {asort}\n"
            f"ort: {ort}\n"
            f"titel: {tit}\n"
            f"untertitel: {sub}\n"
            ":::"
        )

    tex = re.sub(
        r"\\Kapitel\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}\{([^}]*)\}",
        _rep_kapitel,
        tex,
    )

    # 2. \ZweiBilder[hoehe]{p1}{c1}{p2}{c2} innerhalb figure + \caption{...}
    def _rep_zwei(m: re.Match) -> str:
        hoehe = (m.group(1) or "4.4cm").strip()
        p1, c1 = _clean_tex_path(m.group(2)), m.group(3).strip()
        p2, c2 = _clean_tex_path(m.group(4)), m.group(5).strip()
        cap, quelle = _split_caption_quelle(m.group(6))
        lines = [f"::: bildreihe {{hoehe={hoehe}}}", f"![{c1}]({p1})", f"![{c2}]({p2})", ""]
        if cap:
            lines.append(cap)
        if quelle:
            lines.append(quelle)
        lines.append(":::")
        return _stash("\n".join(lines))

    tex = re.sub(
        r"\\begin\{figure\*?\}(?:\[[^\]]*\])?.*?\\ZweiBilder(?:\[([^\]]*)\])?"
        r"\s*\{([^}]*)\}\s*\{([^}]*)\}\s*\{([^}]*)\}\s*\{([^}]*)\}.*?"
        r"\\caption\{(.*?)\}\s*\\end\{figure\*?\}",
        _rep_zwei,
        tex,
        flags=re.DOTALL,
    )

    # 3. Einzelbild \Bild[opt]{width}{path}{caption}
    def _rep_bild(m: re.Match) -> str:
        w_raw = m.group(1).strip()
        pfad = _clean_tex_path(m.group(2))
        cap, quelle = _split_caption_quelle(m.group(3))
        width = "100%"
        m_w = re.match(r"([0-9.]+)\\textwidth", w_raw)
        if m_w:
            width = f"{int(float(m_w.group(1)) * 100)}%"
        elif w_raw.endswith(("cm", "mm")):
            width = w_raw
        q_arg = f", quelle: [{_typst_markup(quelle)}]" if quelle else ""
        return _stash(
            "```=typst\n"
            f'#bild("{_typst_str(pfad)}", [{_typst_markup(cap)}]{q_arg}, width: {width})\n'
            "```"
        )

    tex = re.sub(
        r"\\Bild(?:\[[^\]]*\])?\{([^}]*)\}\{([^}]*)\}\{((?:[^{}]|\{[^{}]*\})*)\}",
        _rep_bild,
        tex,
        flags=re.DOTALL,
    )

    # 4. Korrespondenzanschrift am Ende
    def _rep_korr(m: re.Match) -> str:
        raw = re.sub(r"\\url\{([^}]+)\}", r"\1", m.group(1))
        lines = [ln.strip(" {}") for ln in re.split(r"\\\\|\n", raw) if ln.strip(" {}")]
        return _stash("::: korrespondenz\n" + "\n".join(lines) + "\n:::")

    tex = re.sub(
        r"\\vfill\s*\\noindent\{?\\underline\{Korrespondenzanschrift:\}(?:\\\\)?\s*(.*?)\}?\s*$",
        _rep_korr,
        tex,
        flags=re.DOTALL,
    )

    # 5. Typische LaTeX-Reste glätten
    tex = re.sub(
        r"\\nicefrac\{(\d+)\}\{(\d+)\}",
        lambda m: _FRAC_MAP.get((m.group(1), m.group(2)), f"{m.group(1)}/{m.group(2)}"),
        tex,
    )
    tex = re.sub(r"\\hypertarget\{[^}]*\}\{%?\s*", "", tex)
    tex = re.sub(r"\\texorpdfstring\{(?:\\textbf\{)?([^}]*)\}?\}\{[^}]*\}", r"\1", tex)

    # 6. Pandoc: LaTeX -> Djot
    settings = getattr(ctx.window, "settings", None)
    pandoc = ""
    if settings is not None:
        pandoc = (getattr(settings, "tool_paths", {}) or {}).get("pandoc", "").strip()
    pandoc = pandoc or shutil.which("pandoc") or "pandoc"

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [pandoc, "-f", "latex", "-t", "djot", "--wrap=none"],
            input=tex,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            creationflags=creationflags,
        )
        djot = proc.stdout
    except Exception as exc:
        QMessageBox.warning(ctx.window, "Pandoc-Fehler", f"Konvertierung fehlgeschlagen:\n{exc}")
        return

    # 7. Geschützte Jahrbuch-Blöcke wieder einsetzen
    for token, block in placeholders.items():
        djot = djot.replace(token, block)

    ctx.insert_text(djot.strip() + "\n")
    ctx.show_status(f"LaTeX-Beitrag importiert: {Path(file_path).name}")


# -----------------------------------------------------------------------------
# 5. Plugin-Registrierung (API v2.1)
# -----------------------------------------------------------------------------
def register(ctx) -> None:
    ctx.register_metadata_schema(
        schema_id="jahrbuch",
        title="Jahrbuch-Beitrag",
        fields=[
            {"key": "jb_rubrik", "label": "Rubrik", "type": "choice", "options": list(_RUBRIKEN)},
            {"key": "jb_autor", "label": "Autor(en)", "type": "str"},
            {"key": "jb_ort", "label": "Ort", "type": "str"},
            {"key": "jb_titel", "label": "Beitragstitel", "type": "str"},
            {"key": "jb_untertitel", "label": "Untertitel", "type": "str"},
        ],
    )

    def _on_export_options(options: Any) -> None:
        if not _is_typst_book_export(options):
            return

        # Modulare Bausteine automatisch in content.typ importierbar machen (Etappe 1)
        if hasattr(options, "typst_imports") and "jahrbuch_bausteine.typ" not in options.typst_imports:
            options.typst_imports.append("jahrbuch_bausteine.typ")

        # Jahrbuch-Spezial-Styling & Reihen-Metadaten nur bei gewählter Jahrbuch-/Mitteilungen-Vorlage anwenden
        if not _is_jahrbuch_template(options):
            return

        # Projektbezogene Reihen- & Band-Daten aus projekt.yaml durchreichen
        cfg = ctx.load_project_config() or {}
        if not isinstance(cfg, dict):
            return

        extra = getattr(options, "typst_extra_inputs", None)
        if not isinstance(extra, dict):
            return

        str_keys = (
            "series_title",
            "volume",
            "year",
            "editor",
            "imprint",
            "issn",
            "isbn",
            "margin_mode",
        )
        for k in str_keys:
            val = str(cfg.get(k, "") or "").strip()
            if val:
                extra[k] = val

        if cfg.get("publisher_info"):
            extra["publisher_info"] = str(cfg["publisher_info"]).replace("\n", "\\n")
        if "div" in cfg:
            extra["div"] = f"{float(cfg['div']):g}"
        if "bcor" in cfg:
            extra["bcor"] = f"{float(cfg['bcor']):g}"
        if "frontmatter" in cfg:
            extra["frontmatter"] = "true" if cfg["frontmatter"] else "false"
        if "frame_images" in cfg:
            extra["frame_images"] = "true" if cfg["frame_images"] else "false"
        if "footnote_relax" in cfg:
            extra["footnote_relax"] = "true" if cfg["footnote_relax"] else "false"

        # Optionales Signet/Logo mit in den Typst-Temp-Ordner geben
        signet_raw = str(cfg.get("signet", "") or "").strip()
        if signet_raw:
            signet_path = Path(signet_raw)
            if not signet_path.is_absolute() and ctx.project is not None:
                proj_root = getattr(ctx.project, "root_dir", ctx.project.root)
                signet_path = proj_root / signet_raw
            if signet_path.exists():
                if hasattr(options, "extra_typst_files"):
                    options.extra_typst_files.append(signet_path)
                extra["signet"] = signet_path.name

    ctx.on("on_export_options", _on_export_options)
    ctx.register_export_preprocessor(preprocess_jahrbuch_djot, priority=40)

    def _open_config():
        if ctx.project is None:
            QMessageBox.information(
                ctx.window,
                "Jahrbuch-Einstellungen",
                "Bitte öffne zuerst ein Buchprojekt, damit die Reihen-Daten in projekt.yaml gespeichert werden können.",
            )
            return
        proj_root = getattr(ctx.project, "root_dir", ctx.project.root)
        cfg = ctx.load_project_config() or {}
        dlg = _JahrbuchConfigDialog(cfg, proj_root, ctx.window)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            ctx.save_project_config(dlg.values())
            ctx.show_status("Jahrbuch-Einstellungen in projekt.yaml gespeichert.")

    def _insert_beitrag():
        dlg = _BeitragDialog(ctx.window)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            ctx.insert_text(dlg.build_djot())
            ctx.show_status("Jahrbuch-Beitragskopf eingefügt.")

    def _insert_bildreihe():
        snippet = (
            "::: bildreihe {hoehe=4.5cm}\n"
            "![Bildunterschrift a](bilder/bild1.jpg)\n"
            "![Bildunterschrift b](bilder/bild2.jpg)\n\n"
            "Gemeinsame Abbildungsunterschrift\n"
            "Quelle: Archiv\n"
            ":::\n"
        )
        ctx.insert_text(snippet)
        ctx.show_status("Bildreihe eingefügt.")

    ctx.add_command(
        title="Jahrbuch: Reihen- & Band-Einstellungen…",
        callback=_open_config,
        keywords="jahrbuch reihe band isbn issn impressum titelei satzspiegel",
    )
    ctx.add_command(
        title="Jahrbuch: Beitragskopf einfügen…",
        callback=_insert_beitrag,
        keywords="jahrbuch sammelband beitrag kopf rubrik",
    )
    ctx.add_command(
        title="Jahrbuch: Bildreihe (2–3 Bilder) einfügen",
        callback=_insert_bildreihe,
        keywords="jahrbuch bildreihe galerie bilder nebeneinander",
    )
    ctx.add_command(
        title="Jahrbuch: LaTeX-Beitrag (.tex) importieren…",
        callback=lambda: _import_jahrbuch_latex(ctx),
        keywords="jahrbuch latex tex import",
    )
