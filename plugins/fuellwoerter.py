from __future__ import annotations

import re
from collections import Counter, deque
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

PLUGIN_META = {
    "name": "Stilprüfung (Füllwörter & Wiederholungen)",
    "version": "1.0",
    "description": "Findet Füllwörter, nahe Wortwiederholungen und doppelte Satzanfänge.",
}

DEFAULT_FILLER_WORDS: list[str] = [
    "aber", "allerdings", "also", "anscheinend", "auch", "auf jeden Fall",
    "bekanntlich", "bereits", "bestimmt", "bloß", "durchaus", "eben",
    "eigentlich", "einfach", "einigermaßen", "endlich", "etwa", "etwas",
    "fast", "förmlich", "freilich", "ganz", "gar", "gerade", "geradezu",
    "gewissermaßen", "gleichsam", "halt", "immerhin", "irgendwie", "irgendwo",
    "ja", "jedenfalls", "kaum", "lediglich", "leider", "mal", "manchmal",
    "möglichst", "natürlich", "nun", "nur", "offenbar", "offensichtlich",
    "oft", "plötzlich", "quasi", "recht", "relativ", "richtig", "ruhig",
    "schließlich", "schon", "sehr", "selbstverständlich", "sicher",
    "sicherlich", "so", "sogar", "sowieso", "sozusagen", "tatsächlich",
    "überhaupt", "übrigens", "unbedingt", "ungefähr", "vielleicht", "völlig",
    "vollkommen", "wahrlich", "wahrscheinlich", "weitgehend", "wirklich",
    "wohl", "ziemlich", "zudem", "zunächst", "zwar",
]

DEFAULT_STOP_WORDS: list[str] = [
    "aber", "alle", "allem", "allen", "aller", "alles", "als", "also", "am",
    "an", "ander", "andere", "anderem", "anderen", "anderer", "anderes",
    "auch", "auf", "aus", "bei", "beim", "bin", "bis", "bist", "da", "dabei",
    "dadurch", "dafür", "dagegen", "daher", "damit", "danach", "dann", "daran",
    "darauf", "daraus", "darin", "darüber", "darum", "das", "dass", "daß",
    "davon", "davor", "dazu", "dein", "deine", "deinem", "deinen", "deiner",
    "dem", "den", "denn", "der", "deren", "des", "dessen", "dich", "die",
    "dies", "diese", "diesem", "diesen", "dieser", "dieses", "dir", "doch",
    "dort", "du", "durch", "ein", "eine", "einem", "einen", "einer", "eines",
    "er", "es", "euch", "euer", "eure", "für", "gegen", "gewesen", "hab",
    "habe", "haben", "hat", "hatte", "hatten", "hier", "hin", "hinter", "ich",
    "ihm", "ihn", "ihnen", "ihr", "ihre", "ihrem", "ihren", "ihrer", "im",
    "in", "indem", "ins", "ist", "ja", "jede", "jedem", "jeden", "jeder",
    "jedes", "jetzt", "kann", "kein", "keine", "keinem", "keinen", "keiner",
    "können", "könnte", "machen", "man", "manche", "manchen", "mein", "meine",
    "meinem", "meinen", "meiner", "mich", "mir", "mit", "muss", "müssen",
    "nach", "nicht", "nichts", "noch", "nun", "nur", "ob", "oder", "ohne",
    "sehr", "sein", "seine", "seinem", "seinen", "seiner", "seit", "sich",
    "sie", "sind", "so", "solche", "soll", "sollen", "sollte", "sondern",
    "sonst", "über", "um", "und", "uns", "unser", "unsere", "unter", "viel",
    "vom", "von", "vor", "war", "waren", "warst", "was", "weg", "weil",
    "weiter", "welche", "welchem", "welchen", "welcher", "welches", "wenn",
    "wer", "werde", "werden", "wie", "wieder", "will", "wir", "wird", "wirst",
    "wo", "wollen", "wollte", "würde", "würden", "zu", "zum", "zur", "zwischen",
]

DEFAULT_CONFIG = {
    "filler_words": DEFAULT_FILLER_WORDS,
    "stop_words": DEFAULT_STOP_WORDS,
    "window_size": 30,
    "min_word_len": 4,
    "min_sentence_streak": 2,
}

# Djot-Bereiche, die nicht geprüft werden sollen (mit Leerzeichen gleicher Länge maskiert)
_DJOT_MASK_PATTERNS = [
    re.compile(r"```.*?```", re.DOTALL),      # Codeblöcke
    re.compile(r"\{%.*?%\}", re.DOTALL),      # Lektorats-Kommentare
    re.compile(r"`[^`\n]+`"),                 # Inline-Code
    re.compile(r"\{[^{}\n]*\}"),              # Attribute / Marker-Klammern
]

_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ]+(?:-[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ]+)?")
_SENTENCE_SPLIT_RE = re.compile(r"(?:[.!?…]+[\"'»«„“‚‘\)\]]*\s+|\n{2,})")


@dataclass
class StyleHit:
    word: str
    start: int
    length: int
    line: int
    info: str = ""


def _mask_djot(text: str) -> str:
    """Ersetzt Djot-Syntaxbereiche durch Leerzeichen gleicher Länge (Offsets bleiben exakt)."""
    chars = list(text)
    for pat in _DJOT_MASK_PATTERNS:
        for m in pat.finditer(text):
            for idx in range(m.start(), m.end()):
                if chars[idx] != "\n":
                    chars[idx] = " "
    return "".join(chars)


def _line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def find_fillers(text: str, filler_words: list[str]) -> list[StyleHit]:
    cleaned = _mask_djot(text)
    terms = sorted({w.strip() for w in filler_words if w.strip()}, key=len, reverse=True)
    if not terms:
        return []

    pattern = re.compile(
        r"(?<!\w)(" + "|".join(re.escape(t) for t in terms) + r")(?!\w)",
        re.IGNORECASE,
    )
    hits: list[StyleHit] = []
    for m in pattern.finditer(cleaned):
        hits.append(
            StyleHit(
                word=m.group(0),
                start=m.start(),
                length=m.end() - m.start(),
                line=_line_number_at(text, m.start()),
            )
        )
    return hits


def find_repetitions(
    text: str,
    window_size: int = 30,
    min_word_len: int = 4,
    stop_words: list[str] | None = None,
) -> list[StyleHit]:
    cleaned = _mask_djot(text)
    stops = {w.strip().lower() for w in (stop_words or []) if w.strip()}

    window: deque[tuple[str, int]] = deque(maxlen=max(2, window_size))
    hits: list[StyleHit] = []

    for idx, m in enumerate(_WORD_RE.finditer(cleaned)):
        raw = m.group(0)
        low = raw.lower()
        if len(low) >= min_word_len and low not in stops:
            prev_idx = next((i for w, i in reversed(window) if w == low), None)
            if prev_idx is not None:
                dist = idx - prev_idx
                hits.append(
                    StyleHit(
                        word=raw,
                        start=m.start(),
                        length=m.end() - m.start(),
                        line=_line_number_at(text, m.start()),
                        info=f"Abstand: {dist} Wörter",
                    )
                )
        window.append((low, idx))
    return hits


def find_sentence_starts(text: str, min_streak: int = 2) -> list[StyleHit]:
    cleaned = _mask_djot(text)
    starts: list[tuple[str, int, int]] = []

    pos = 0
    for m in _SENTENCE_SPLIT_RE.finditer(cleaned):
        segment = cleaned[pos : m.start()]
        wm = _WORD_RE.search(segment)
        if wm:
            abs_start = pos + wm.start()
            starts.append((wm.group(0), abs_start, wm.end() - wm.start()))
        pos = m.end()

    # Letzter Satz nach dem letzten Trenner
    tail = cleaned[pos:]
    wm = _WORD_RE.search(tail)
    if wm:
        abs_start = pos + wm.start()
        starts.append((wm.group(0), abs_start, wm.end() - wm.start()))

    hits: list[StyleHit] = []
    streak: list[tuple[str, int, int]] = []

    def _flush_streak():
        if len(streak) >= max(2, min_streak):
            count = len(streak)
            for idx, (word, st, ln) in enumerate(streak, start=1):
                hits.append(
                    StyleHit(
                        word=word,
                        start=st,
                        length=ln,
                        line=_line_number_at(text, st),
                        info=f"{idx}/{count}× in Folge am Satzanfang",
                    )
                )

    for entry in starts:
        if streak and streak[-1][0].lower() == entry[0].lower():
            streak.append(entry)
        else:
            _flush_streak()
            streak = [entry]
    _flush_streak()
    return hits


class StyleCheckDialog(QDialog):
    """Schwebendes, nicht-modales Werkzeugfenster für die Stilprüfung."""

    _TAB_COLORS = {
        0: "#F3E5AB",  # Füllwörter: sanftes Gelb
        1: "#F6C8B6",  # Wiederholungen: zartes Lachs/Orange
        2: "#C8DCF2",  # Satzanfänge: helles Blau
    }

    def __init__(self, ctx):
        super().__init__(ctx.window)
        self.ctx = ctx
        self.cfg = ctx.load_config(DEFAULT_CONFIG)

        self._hits_fillers: list[StyleHit] = []
        self._hits_reps: list[StyleHit] = []
        self._hits_starts: list[StyleHit] = []

        self.setWindowTitle("Stilprüfung — Füllwörter, Wiederholungen & Satzanfänge")
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.resize(440, 520)

        self._build_ui()
        self._load_settings_into_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Kopfzeile
        top_row = QHBoxLayout()
        self.btn_refresh = QPushButton("Neu prüfen")
        self.btn_refresh.clicked.connect(self.run_analysis)

        self.chk_highlight = QCheckBox("Im Text markieren")
        self.chk_highlight.setChecked(True)
        self.chk_highlight.toggled.connect(self._update_editor_highlights)

        top_row.addWidget(self.btn_refresh)
        top_row.addWidget(self.chk_highlight)
        top_row.addStretch()
        layout.addLayout(top_row)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(self._update_editor_highlights)
        layout.addWidget(self.tabs, stretch=1)

        # Tab 1: Füllwörter
        self.list_fillers = QListWidget()
        self.list_fillers.itemClicked.connect(self._jump_to_item)
        self.tabs.addTab(self.list_fillers, "Füllwörter")

        # Tab 2: Wortwiederholungen
        self.list_reps = QListWidget()
        self.list_reps.itemClicked.connect(self._jump_to_item)
        self.tabs.addTab(self.list_reps, "Wiederholungen")

        # Tab 3: Satzanfänge
        self.list_starts = QListWidget()
        self.list_starts.itemClicked.connect(self._jump_to_item)
        self.tabs.addTab(self.list_starts, "Satzanfänge")

        # Tab 4: Einstellungen
        self.settings_tab = self._build_settings_tab()
        self.tabs.addTab(self.settings_tab, "Einstellungen")

        # Fußzeile
        bottom_row = QHBoxLayout()
        self.lbl_summary = QLabel("Bereit.")
        btn_clear = QPushButton("Markierungen aus")
        btn_clear.clicked.connect(self._clear_highlights_clicked)
        bottom_row.addWidget(self.lbl_summary, stretch=1)
        bottom_row.addWidget(btn_clear)
        layout.addLayout(bottom_row)

    def _build_settings_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(6)

        form = QFormLayout()
        self.spin_window = QSpinBox()
        self.spin_window.setRange(5, 200)
        form.addRow("Suchfenster Wiederholungen (Wörter):", self.spin_window)

        self.spin_min_len = QSpinBox()
        self.spin_min_len.setRange(2, 15)
        form.addRow("Mindestwortlänge Wiederholungen:", self.spin_min_len)

        self.spin_streak = QSpinBox()
        self.spin_streak.setRange(2, 6)
        form.addRow("Gleiche Satzanfänge in Folge ab:", self.spin_streak)
        lay.addLayout(form)

        lay.addWidget(QLabel("Füllwörter (komma- oder zeilengetrennt):"))
        self.edit_fillers = QPlainTextEdit()
        self.edit_fillers.setFixedHeight(110)
        lay.addWidget(self.edit_fillers)

        lay.addWidget(QLabel("Stoppwörter für Wiederholungen (ignoriert):"))
        self.edit_stops = QPlainTextEdit()
        self.edit_stops.setFixedHeight(90)
        lay.addWidget(self.edit_stops)

        btn_row = QHBoxLayout()
        btn_reset = QPushButton("Standard wiederherstellen")
        btn_reset.clicked.connect(self._reset_defaults)
        btn_save = QPushButton("Speichern & neu prüfen")
        btn_save.clicked.connect(self._save_settings)
        btn_row.addWidget(btn_reset)
        btn_row.addStretch()
        btn_row.addWidget(btn_save)
        lay.addLayout(btn_row)
        return w

    def _load_settings_into_ui(self):
        self.spin_window.setValue(int(self.cfg.get("window_size", 30)))
        self.spin_min_len.setValue(int(self.cfg.get("min_word_len", 4)))
        self.spin_streak.setValue(int(self.cfg.get("min_sentence_streak", 2)))
        self.edit_fillers.setPlainText(", ".join(self.cfg.get("filler_words", DEFAULT_FILLER_WORDS)))
        self.edit_stops.setPlainText(", ".join(self.cfg.get("stop_words", DEFAULT_STOP_WORDS)))

    @staticmethod
    def _parse_word_list(raw: str) -> list[str]:
        parts = re.split(r"[,;\n]+", raw)
        return [p.strip() for p in parts if p.strip()]

    def _save_settings(self):
        self.cfg = {
            "window_size": self.spin_window.value(),
            "min_word_len": self.spin_min_len.value(),
            "min_sentence_streak": self.spin_streak.value(),
            "filler_words": self._parse_word_list(self.edit_fillers.toPlainText()),
            "stop_words": self._parse_word_list(self.edit_stops.toPlainText()),
        }
        self.ctx.save_config(self.cfg)
        self.ctx.show_status("Stilprüfungs-Einstellungen gespeichert.")
        self.run_analysis()

    def _reset_defaults(self):
        self.cfg = dict(DEFAULT_CONFIG)
        self._load_settings_into_ui()

    def run_analysis(self):
        text = self.ctx.get_text()
        self._hits_fillers = find_fillers(text, self.cfg.get("filler_words", DEFAULT_FILLER_WORDS))
        self._hits_reps = find_repetitions(
            text,
            window_size=int(self.cfg.get("window_size", 30)),
            min_word_len=int(self.cfg.get("min_word_len", 4)),
            stop_words=self.cfg.get("stop_words", DEFAULT_STOP_WORDS),
        )
        self._hits_starts = find_sentence_starts(
            text,
            min_streak=int(self.cfg.get("min_sentence_streak", 2)),
        )

        self._populate_fillers()
        self._populate_list(self.list_reps, self._hits_reps, "Keine nahen Wortwiederholungen gefunden.")
        self._populate_list(self.list_starts, self._hits_starts, "Keine doppelten Satzanfänge gefunden.")

        self.tabs.setTabText(0, f"Füllwörter ({len(self._hits_fillers)})")
        self.tabs.setTabText(1, f"Wiederholungen ({len(self._hits_reps)})")
        self.tabs.setTabText(2, f"Satzanfänge ({len(self._hits_starts)})")

        summary = (
            f"{len(self._hits_fillers)} Füllwörter · "
            f"{len(self._hits_reps)} Wiederholungen · "
            f"{len(self._hits_starts)} Satzanfänge"
        )
        self.lbl_summary.setText(summary)
        self.ctx.show_status(f"Stilprüfung: {summary}")
        self._update_editor_highlights()

    def _populate_fillers(self):
        self.list_fillers.clear()
        if not self._hits_fillers:
            empty = QListWidgetItem("Keine Füllwörter gefunden.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_fillers.addItem(empty)
            return

        counts = Counter(h.word.lower() for h in self._hits_fillers)
        for hit in self._hits_fillers:
            n = counts[hit.word.lower()]
            item = QListWidgetItem(f"Zeile {hit.line}:  „{hit.word}“  ({n}× im Text)")
            item.setData(Qt.ItemDataRole.UserRole, (hit.start, hit.length))
            self.list_fillers.addItem(item)

    def _populate_list(self, widget: QListWidget, hits: list[StyleHit], empty_msg: str):
        widget.clear()
        if not hits:
            empty = QListWidgetItem(empty_msg)
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            widget.addItem(empty)
            return

        for hit in hits:
            extra = f"  — {hit.info}" if hit.info else ""
            item = QListWidgetItem(f"Zeile {hit.line}:  „{hit.word}“{extra}")
            item.setData(Qt.ItemDataRole.UserRole, (hit.start, hit.length))
            widget.addItem(item)

    def _jump_to_item(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        start, length = data
        editor = self.ctx.editor
        cursor = editor.textCursor()
        doc_len = len(editor.toPlainText())
        cursor.setPosition(min(start, doc_len))
        cursor.setPosition(min(start + length, doc_len), QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        editor.setFocus()

    def _update_editor_highlights(self):
        if not self.chk_highlight.isChecked():
            self.ctx.clear_highlights()
            return

        idx = self.tabs.currentIndex()
        if idx == 0:
            hits = self._hits_fillers
        elif idx == 1:
            hits = self._hits_reps
        elif idx == 2:
            hits = self._hits_starts
        else:
            self.ctx.clear_highlights()
            return

        ranges = [(h.start, h.length) for h in hits]
        self.ctx.set_highlights(ranges, color=self._TAB_COLORS.get(idx, "#F3E5AB"))

    def _clear_highlights_clicked(self):
        self.chk_highlight.setChecked(False)
        self.ctx.clear_highlights()

    def closeEvent(self, event):
        self.ctx.clear_highlights()
        super().closeEvent(event)


def _attach_panel_button(ctx, on_open):
    """Hängt einen dezenten Öffnen-Button unten ins Lektorat-Panel (ohne Duplikate beim Neuladen)."""
    notes_panel = getattr(ctx.window, "notes_panel", None)
    if notes_panel is None or notes_panel.layout() is None:
        return

    btn_name = "pluginBtnFuellwoerter"
    existing = notes_panel.findChild(QPushButton, btn_name)
    if existing is not None:
        try:
            existing.clicked.disconnect()
        except RuntimeError:
            pass
        existing.clicked.connect(on_open)
        return

    btn = QPushButton("Stilprüfung (Füllwörter & Co.)…", notes_panel)
    btn.setObjectName(btn_name)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setToolTip("Öffnet das schwebende Fenster für Füllwörter, Wortwiederholungen und Satzanfänge (Strg+Alt+S)")
    btn.clicked.connect(on_open)
    notes_panel.layout().addWidget(btn)


def register(ctx):
    dialog_holder: dict[str, StyleCheckDialog | None] = {"dlg": None}

    def open_dialog():
        dlg = dialog_holder["dlg"]
        if dlg is None:
            dlg = StyleCheckDialog(ctx)
            dialog_holder["dlg"] = dlg
        dlg.run_analysis()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def clear_marks():
        ctx.clear_highlights()
        ctx.show_status("Stil-Markierungen ausgeblendet.")

    def on_doc_opened(_doc):
        ctx.clear_highlights()
        dlg = dialog_holder["dlg"]
        if dlg is not None and dlg.isVisible():
            dlg.run_analysis()

    ctx.add_command(
        title="Stilprüfung: Füllwörter & Wiederholungen…",
        callback=open_dialog,
        shortcut="Ctrl+Alt+S",
        keywords="stil fuellwoerter wiederholungen satzanfaenge lektorat",
    )
    ctx.add_command(
        title="Stil-Markierungen ausblenden",
        callback=clear_marks,
        keywords="stil markierung ausblenden clear",
    )
    def on_unload():
        dlg = dialog_holder["dlg"]
        if dlg is not None:
            dlg.close()
            dlg.deleteLater()
            dialog_holder["dlg"] = None
        ctx.clear_highlights()

    ctx.on("on_document_opened", on_doc_opened)
    ctx.on_unload(on_unload)
    _attach_panel_button(ctx, open_dialog)
