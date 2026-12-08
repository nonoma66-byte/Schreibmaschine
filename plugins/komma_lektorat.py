from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

PLUGIN_META = {
    "name": "Komma- & Satzanfang-Hinweise (80/20)",
    "version": "1.0",
    "category": "Lektorat",
    "description": (
        "Pragmatische 80/20-Hinweise (⚠) für fehlende Kommas vor eindeutigen Konjunktionen "
        "und Infinitivgruppen (um/ohne/statt … zu) sowie Kleinschreibung am Satzanfang — "
        "100 % offline und ohne stille Automatik."
    ),
}

DEFAULT_CONFIG: dict[str, bool] = {
    "rule_conjunctions": True,
    "rule_infinitive": True,
    "rule_sentence_case": True,
    "highlight_hits": True,
}

# Geschützte Djot-Bereiche (längentreu mit \x00 maskiert; Zeilenumbrüche bleiben erhalten)
_MASK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL),  # YAML-Frontmatter
    re.compile(r"```.*?```", re.DOTALL),                   # Codeblöcke
    re.compile(r"\{%.*?%\}", re.DOTALL),                   # Lektorats-Kommentare
    re.compile(r"`[^`\n]+`"),                              # Inline-Code
    re.compile(r"\{[^{}\n]*\}"),                           # Djot-Attribute & Marker
    re.compile(r"\]\([^\)\n]+\)"),                         # Linkziele inkl. Titel
    re.compile(r"https?://\S+"),                           # URLs
    re.compile(r"^[ \t]*#{1,6}[ \t]+.*$", re.MULTILINE),   # Überschriftenzeilen
    re.compile(r"^[ \t]*:{3,}.*$", re.MULTILINE),          # Container-Begrenzer
    re.compile(r"^[ \t]*-{3,}[ \t]*$", re.MULTILINE),      # Trennlinien
    re.compile(r"^[ \t]*\|.*\|[ \t]*$", re.MULTILINE),     # Tabellenzeilen
    re.compile(r"^\[\^[^\]]+\]:", re.MULTILINE),           # Fußnoten-Präfix
)

# Eindeutige Konjunktionen für Komma-Hinweise
_CONJUNCTIONS = (
    "weil",
    "obwohl",
    "obgleich",
    "obschon",
    "dass",
    "sodass",
    "zumal",
    "sondern",
    "jedoch",
    "wenngleich",
    "nachdem",
    "bevor",
    "sobald",
)

_RE_CONJUNCTION = re.compile(
    r"(?P<prev>[A-Za-zÄÖÜäöüß0-9]+)(?P<space>[ \t]+)"
    r"(?P<conj>" + "|".join(_CONJUNCTIONS) + r")\b"
)

# Wörter direkt vor einer Konjunktion, die typischerweise ohne Komma angebunden bleiben
_CONJ_PRECEDING_ALLOW = frozenset({
    "und", "oder", "aber", "denn", "doch", "sondern", "sowie",
    "nur", "nicht", "auch", "gerade", "eben", "erst", "schon",
    "kurz", "gleich", "wie", "selbst", "sogar", "besonders",
    "insbesondere", "allem", "allenfalls", "höchstens", "spätestens",
    "unmittelbar", "direkt", "genau", "etwa", "kaum", "sofern", "falls",
})

# Zusammengesetzte Fügungen mit "dass" (kein Komma zwischen den Bestandteilen)
_DASS_COMPOUND_PREV = frozenset({
    "so", "ohne", "als", "auf", "statt", "anstatt", "außer", "bis", "kaum",
})

# Häufige Adverbial-Stellungen von "jedoch" im Satzinneren ("Er war jedoch müde")
_JEDOCH_MID_CLAUSE_PREV = frozenset({
    "ist", "war", "hat", "kann", "wird", "muss", "soll", "darf", "will",
    "bleibt", "scheint", "gilt", "liegt", "steht", "geht", "kommt", "wurde",
    "hatte", "konnte", "wollte", "müsste", "dürfte", "könnte", "würde", "sollte",
    "sind", "waren", "haben", "werden", "können", "müssen", "sollen", "dürfen",
    "er", "sie", "es", "ich", "wir", "ihr", "man", "das", "dies", "dieses",
    "hier", "dort", "dabei", "damit", "dafür", "dagegen", "darum", "dazu",
    "nun", "dann", "heute", "noch", "oft", "meist", "stets", "immer", "nicht",
})

# Infinitivgruppen-Auslöser (um/ohne/statt/anstatt/außer ... zu)
_RE_INF_TRIGGER = re.compile(
    r"(?P<prev>[A-Za-zÄÖÜäöüß0-9]+)(?P<space>[ \t]+)"
    r"(?P<trigger>um|ohne|statt|anstatt|außer)\b"
)

_INF_PRECEDING_ALLOW = frozenset({
    "und", "oder", "aber", "nicht", "nur", "auch", "noch", "ganz",
    "völlig", "rund", "etwa", "gegen", "bis", "fast", "beinahe",
})

_RE_SENTENCE_BREAK = re.compile(r"[.!?;:\n]")
_RE_ZU_INFINITIVE = re.compile(
    r"\bzu[ \t]+(?:sein|tun|[a-zäöüß]{2,}(?:en|rn|ln))\b"
    r"|\b[a-zäöüß]{2,}zu[a-zäöüß]{2,}(?:en|rn|ln)\b"
)

# Kleinschreibung nach Satzende
_RE_SENTENCE_START_LOWER = re.compile(
    r"(?P<punct>[.!?])(?P<space>[ \t]+)(?P<word>[a-zäöüß][A-Za-zÄÖÜäöüß-]*)"
)

# Typische deutsche Abkürzungen mit Punkt (keine Satzenden)
_GERMAN_ABBREVS = frozenset({
    "bzw", "ca", "vgl", "nr", "bd", "bde", "abb", "tab", "anm", "kap",
    "art", "abs", "dr", "prof", "hrsg", "hg", "ed", "eds", "usw", "etc",
    "ff", "geb", "gest", "jh", "jhd", "mio", "mrd", "tsd", "str", "tel",
    "fax", "inkl", "exkl", "max", "min", "evtl", "ggf", "insb", "bsp",
    "bspw", "sog", "st", "jan", "feb", "mär", "apr", "jun", "jul", "aug",
    "sep", "sept", "okt", "nov", "dez", "mo", "di", "mi", "do", "fr",
    "sa", "so", "std", "sek", "az", "pos", "lt", "bzgl", "zzgl", "abzgl",
    "gem", "entspr", "urspr", "ehem", "eigtl", "dt", "engl", "frz", "lat",
    "gr", "griech", "chr", "aufl", "bearb", "erg", "erw", "verb", "überarb",
})


@dataclass(frozen=True)
class CommaHint:
    """Ein einzelner Lektorats-Hinweis (⚠) mit exakten Zeichen-Offsets."""

    rule_id: str          # "conjunction" | "infinitive" | "sentence_case"
    category: str         # Anzeige-Kategorie
    start: int
    end: int
    original: str
    replacement: str
    line: int
    reason: str
    context: str = ""

    @property
    def fingerprint(self) -> tuple[str, int, str]:
        """Schlüssel zum Ignorieren eines Hinweises innerhalb der aktuellen Sitzung."""
        return (self.rule_id, self.line, self.original)


def mask_protected_ranges(text: str) -> str:
    """Ersetzt geschützte Djot-Bereiche längentreu durch \\x00 (Zeilenumbrüche bleiben erhalten)."""
    chars = list(text)
    for pat in _MASK_PATTERNS:
        for match in pat.finditer(text):
            for idx in range(match.start(), match.end()):
                if chars[idx] != "\n":
                    chars[idx] = "\x00"
    return "".join(chars)


def _line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _extract_context(text: str, start: int, end: int, radius: int = 24) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    snippet = text[lo:hi].replace("\n", " ").strip()
    if lo > 0:
        snippet = "…" + snippet
    if hi < len(text):
        snippet = snippet + "…"
    return snippet


def _find_conjunction_commas(text: str, masked: str) -> list[CommaHint]:
    hits: list[CommaHint] = []
    for match in _RE_CONJUNCTION.finditer(masked):
        prev_word = match.group("prev")
        space = match.group("space")
        conj = match.group("conj")
        prev_low = prev_word.lower()

        if prev_low in _CONJ_PRECEDING_ALLOW:
            continue
        if conj == "dass" and prev_low in _DASS_COMPOUND_PREV:
            continue
        if conj in ("nachdem", "bevor", "sobald") and prev_low == "je":
            continue
        if conj == "jedoch" and prev_low in _JEDOCH_MID_CLAUSE_PREV:
            continue

        start, end = match.start(), match.end()
        original = text[start:end]
        replacement = f"{prev_word},{space}{conj}"
        hits.append(
            CommaHint(
                rule_id="conjunction",
                category="Komma (Konjunktion)",
                start=start,
                end=end,
                original=original,
                replacement=replacement,
                line=_line_number_at(text, start),
                reason=f"Fehlendes Komma vor „{conj}“ prüfen.",
                context=_extract_context(text, start, end),
            )
        )
    return hits


def _find_infinitive_commas(text: str, masked: str) -> list[CommaHint]:
    hits: list[CommaHint] = []
    for match in _RE_INF_TRIGGER.finditer(masked):
        prev_word = match.group("prev")
        space = match.group("space")
        trigger = match.group("trigger")
        prev_low = prev_word.lower()

        if prev_low in _INF_PRECEDING_ALLOW:
            continue

        # Im selben Satzteil nach einer "zu + Infinitiv"-Konstruktion suchen
        tail_start = match.end()
        tail_slice = masked[tail_start : min(len(masked), tail_start + 180)]
        brk = _RE_SENTENCE_BREAK.search(tail_slice)
        clause = tail_slice[: brk.start()] if brk else tail_slice

        # Bei bereits vorhandenem Komma vor dem "zu" liegt meist ein anderer Teilsatz dazwischen
        if not _RE_ZU_INFINITIVE.search(clause):
            continue

        start, end = match.start(), match.end()
        original = text[start:end]
        replacement = f"{prev_word},{space}{trigger}"
        hits.append(
            CommaHint(
                rule_id="infinitive",
                category="Komma (Infinitiv)",
                start=start,
                end=end,
                original=original,
                replacement=replacement,
                line=_line_number_at(text, start),
                reason=f"Infinitivgruppe mit „{trigger} … zu“ — Komma prüfen.",
                context=_extract_context(text, start, end),
            )
        )
    return hits


def _word_before_dot(masked: str, dot_pos: int) -> str:
    idx = dot_pos - 1
    while idx >= 0 and (masked[idx].isalnum() or masked[idx] in "ÄÖÜäöüß"):
        idx -= 1
    return masked[idx + 1 : dot_pos]


def _find_sentence_start_caps(text: str, masked: str) -> list[CommaHint]:
    hits: list[CommaHint] = []
    for match in _RE_SENTENCE_START_LOWER.finditer(masked):
        punct = match.group("punct")
        dot_pos = match.start("punct")
        word = match.group("word")

        if punct == ".":
            # Auslassungspunkte "..." überspringen
            if dot_pos > 0 and masked[dot_pos - 1] == ".":
                continue
            prev_token = _word_before_dot(masked, dot_pos)
            # Kein vorheriges Wort oder Ziffer (Ordinal-/Datumszahl wie "12. Mai", "3. abschnitt")
            if not prev_token or prev_token[-1].isdigit():
                continue
            # Einzelbuchstaben-Abkürzung (z. B., u. a., S., v. Chr.)
            if len(prev_token) == 1:
                continue
            if prev_token.lower() in _GERMAN_ABBREVS:
                continue

        start, end = match.start("word"), match.end("word")
        original = text[start:end]
        replacement = original[0].upper() + original[1:]
        hits.append(
            CommaHint(
                rule_id="sentence_case",
                category="Satzanfang",
                start=start,
                end=end,
                original=original,
                replacement=replacement,
                line=_line_number_at(text, start),
                reason=f"Kleinschreibung nach „{punct}“ am Satzanfang prüfen.",
                context=_extract_context(text, start, end),
            )
        )
    return hits


def analyze_text(text: str, config: dict[str, Any] | None = None) -> list[CommaHint]:
    """
    Prüft Djot-Text rein offline auf 80/20-Komma- und Satzanfang-Hinweise.
    Geschützte Djot-Bereiche bleiben vollständig unangetastet.
    """
    cfg = dict(DEFAULT_CONFIG)
    if isinstance(config, dict):
        cfg.update(config)

    masked = mask_protected_ranges(text)
    raw_hits: list[CommaHint] = []

    if cfg.get("rule_conjunctions", True):
        raw_hits.extend(_find_conjunction_commas(text, masked))
    if cfg.get("rule_infinitive", True):
        raw_hits.extend(_find_infinitive_commas(text, masked))
    if cfg.get("rule_sentence_case", True):
        raw_hits.extend(_find_sentence_start_caps(text, masked))

    raw_hits.sort(key=lambda h: (h.start, h.end))

    # Überlappungsfreie Deduplizierung
    deduped: list[CommaHint] = []
    last_end = -1
    for hit in raw_hits:
        if hit.start >= last_end:
            deduped.append(hit)
            last_end = hit.end
    return deduped


def _get_raw_editor_text(ctx) -> str:
    editor = getattr(ctx, "editor", None)
    if editor is not None and hasattr(editor, "toPlainText"):
        return editor.toPlainText()
    return ctx.get_text()


class KommaLektoratDialog(QDialog):
    """Nicht-modaler Lektorats-Dialog für 80/20-Komma- & Satzanfang-Hinweise (⚠)."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent or getattr(ctx, "window", None))
        self.ctx = ctx
        self._loading = False
        self._hits: list[CommaHint] = []
        self._ignored: set[tuple[str, int, str]] = set()
        self.cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
        saved = ctx.load_config() or {}
        if isinstance(saved, dict):
            self.cfg.update(saved)

        self.setWindowTitle("Lektorat: Komma- & Satzanfang-Hinweise (80/20)")
        self.resize(650, 460)
        self._build_ui()
        self._load_cfg_to_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        intro = QLabel(
            "Reine Hinweise (⚠) ohne stille Automatik — Djot-Kopf, Code, Attribute "
            "und Notizen bleiben geschützt."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # Regel-Auswahl
        rule_row = QHBoxLayout()
        self.chk_conj = QCheckBox("Konjunktionen (weil, dass, obwohl, sondern …)")
        self.chk_inf = QCheckBox("Infinitivgruppen (um/ohne/statt … zu)")
        self.chk_caps = QCheckBox("Satzanfang-Großschreibung")
        for chk in (self.chk_conj, self.chk_inf, self.chk_caps):
            chk.toggled.connect(self._on_rules_changed)
            rule_row.addWidget(chk)
        rule_row.addStretch()
        layout.addLayout(rule_row)

        opt_row = QHBoxLayout()
        self.chk_hl = QCheckBox("Hinweise im Editor farbig hervorheben")
        self.chk_hl.toggled.connect(self._on_rules_changed)
        opt_row.addWidget(self.chk_hl)
        opt_row.addStretch()
        self.btn_reset_ignored = QPushButton("Ignorierte zurücksetzen")
        self.btn_reset_ignored.setEnabled(False)
        self.btn_reset_ignored.clicked.connect(self._reset_ignored)
        opt_row.addWidget(self.btn_reset_ignored)
        layout.addLayout(opt_row)

        # Trefferliste
        self.list_widget = QListWidget()
        self.list_widget.itemClicked.connect(self._jump_to_item)
        self.list_widget.itemDoubleClicked.connect(self._apply_selected)
        layout.addWidget(self.list_widget, stretch=1)

        self.lbl_detail = QLabel("")
        self.lbl_detail.setWordWrap(True)
        self.lbl_detail.setStyleSheet("font-size: 11px; opacity: 0.85;")
        layout.addWidget(self.lbl_detail)

        # Aktionsleiste
        btn_row = QHBoxLayout()
        btn_rescan = QPushButton("Neu prüfen")
        btn_rescan.clicked.connect(self.run_analysis)
        self.btn_apply = QPushButton("Hinweis übernehmen")
        self.btn_apply.setDefault(True)
        self.btn_apply.clicked.connect(self._apply_selected)
        self.btn_ignore = QPushButton("Ignorieren")
        self.btn_ignore.clicked.connect(self._ignore_selected)
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.close)

        btn_row.addWidget(btn_rescan)
        btn_row.addWidget(self.btn_apply)
        btn_row.addWidget(self.btn_ignore)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

        self.lbl_status = QLabel("Bereit.")
        layout.addWidget(self.lbl_status)

    def _load_cfg_to_ui(self) -> None:
        self._loading = True
        try:
            self.chk_conj.setChecked(bool(self.cfg.get("rule_conjunctions", True)))
            self.chk_inf.setChecked(bool(self.cfg.get("rule_infinitive", True)))
            self.chk_caps.setChecked(bool(self.cfg.get("rule_sentence_case", True)))
            self.chk_hl.setChecked(bool(self.cfg.get("highlight_hits", True)))
        finally:
            self._loading = False

    def _on_rules_changed(self) -> None:
        if self._loading:
            return
        self.cfg = {
            "rule_conjunctions": self.chk_conj.isChecked(),
            "rule_infinitive": self.chk_inf.isChecked(),
            "rule_sentence_case": self.chk_caps.isChecked(),
            "highlight_hits": self.chk_hl.isChecked(),
        }
        self.ctx.save_config(self.cfg)
        self.run_analysis()

    def _reset_ignored(self) -> None:
        self._ignored.clear()
        self.btn_reset_ignored.setEnabled(False)
        self.run_analysis()

    def run_analysis(self) -> None:
        text = _get_raw_editor_text(self.ctx)
        all_hits = analyze_text(text, self.cfg)
        self._hits = [h for h in all_hits if h.fingerprint not in self._ignored]

        self.list_widget.clear()
        self.lbl_detail.setText("")

        if not self._hits:
            empty = QListWidgetItem("Keine offenen Komma- oder Satzanfang-Hinweise.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(empty)
        else:
            for idx, hit in enumerate(self._hits):
                label = (
                    f"⚠ Z. {hit.line} [{hit.category}]:  "
                    f"„{hit.original}“  →  „{hit.replacement}“"
                )
                item = QListWidgetItem(label)
                item.setToolTip(f"{hit.reason}\nKontext: {hit.context}")
                item.setData(Qt.ItemDataRole.UserRole, idx)
                self.list_widget.addItem(item)
            self.list_widget.setCurrentRow(0)
            self._show_hit_detail(self._hits[0])

        has_hits = bool(self._hits)
        self.btn_apply.setEnabled(has_hits)
        self.btn_ignore.setEnabled(has_hits)
        self.btn_reset_ignored.setEnabled(bool(self._ignored))

        ignored_note = f" ({len(self._ignored)} ignoriert)" if self._ignored else ""
        self.lbl_status.setText(f"{len(self._hits)} Hinweis(e) gefunden{ignored_note}.")
        self.ctx.show_status(f"Komma-Lektorat: {len(self._hits)} Hinweis(e){ignored_note}.")
        self._update_highlights()

    def _show_hit_detail(self, hit: CommaHint) -> None:
        self.lbl_detail.setText(f"{hit.reason}  |  Kontext: {hit.context}")

    def _update_highlights(self) -> None:
        if self.cfg.get("highlight_hits", True) and self._hits:
            ranges = [(h.start, h.end - h.start) for h in self._hits]
            self.ctx.set_highlights(ranges, color="#F6DFB8")
        else:
            self.ctx.clear_highlights()

    def _current_hit(self) -> CommaHint | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self._hits):
            return None
        return self._hits[idx]

    def _jump_to_item(self, item: QListWidgetItem) -> None:
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self._hits):
            return
        hit = self._hits[idx]
        self._show_hit_detail(hit)
        editor = self.ctx.editor
        doc_len = len(editor.toPlainText())
        cur = editor.textCursor()
        cur.setPosition(min(hit.start, doc_len))
        cur.setPosition(min(hit.end, doc_len), QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cur)
        editor.setFocus()

    def _apply_selected(self, _item=None) -> None:
        hit = self._current_hit()
        if hit is None:
            return
        editor = self.ctx.editor
        cur = editor.textCursor()
        cur.beginEditBlock()
        cur.setPosition(hit.start)
        cur.setPosition(hit.end, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(hit.replacement)
        cur.endEditBlock()

        self.ctx.show_status(f"Übernommen: „{hit.original}“ → „{hit.replacement}“ (Strg+Z macht rückgängig).")
        self.run_analysis()

    def _ignore_selected(self) -> None:
        hit = self._current_hit()
        if hit is None:
            return
        self._ignored.add(hit.fingerprint)
        self.run_analysis()

    def closeEvent(self, event) -> None:
        self.ctx.clear_highlights()
        super().closeEvent(event)


def register(ctx) -> None:
    state: dict[str, Any] = {"dlg": None}

    def open_dialog() -> None:
        dlg = state["dlg"]
        if dlg is None:
            dlg = KommaLektoratDialog(ctx)
            state["dlg"] = dlg
        dlg.run_analysis()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def on_doc_opened(_doc) -> None:
        ctx.clear_highlights()
        dlg = state["dlg"]
        if dlg is not None:
            dlg._ignored.clear()
            if dlg.isVisible():
                dlg.run_analysis()

    def on_unload() -> None:
        ctx.clear_highlights()
        dlg = state["dlg"]
        if dlg is not None:
            dlg.close()
            state["dlg"] = None

    ctx.add_command(
        title="Komma- & Satzanfang-Hinweise (⚠)…",
        callback=open_dialog,
        shortcut="Ctrl+Alt+K",
        keywords="komma lektorat zeichensetzung konjunktion infinitiv satzanfang grossschreibung",
    )
    ctx.add_panel_button(
        "notes",
        "Komma- & Satzanfang-Hinweise (⚠)…",
        open_dialog,
        tooltip="Prüft auf fehlende Kommas (weil, dass, obwohl, um … zu) und Kleinschreibung am Satzanfang (Strg+Alt+K)",
    )
    ctx.on("on_document_opened", on_doc_opened)
    ctx.on_unload(on_unload)
