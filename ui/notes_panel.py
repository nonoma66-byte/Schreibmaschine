from __future__ import annotations

import re
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.themes import BUILTIN_THEMES, Theme


@dataclass
class _EditorialItem:
    kind: str  # "insert" | "delete" | "mark" | "note"
    content: str
    line: int
    start: int
    end: int


_EDITORIAL_RE = re.compile(
    r"\{\+(?P<insert>.*?)\+\}"
    r"|\{-(?P<delete>.*?)-\}"
    r"|\{=(?P<mark>.*?)=\}"
    r"|\{%(?P<note>.*?)%\}",
    re.DOTALL,
)

_KIND_BADGE = {
    "insert": "✚ Einfügen",
    "delete": "✖ Streichen",
    "mark": "✎ Marker",
    "note": "💬 Notiz",
}


class NotesPanel(QWidget):
    """Lektorats-Tab: Farbige Lektorats-Buttons + Liste aller Marker inkl. Annehmen/Verwerfen."""

    jumpRequested = Signal(int, int)            # (start, end)
    resolveRequested = Signal(int, int, str)    # (start, end, replacement)
    wrapRequested = Signal(str, str)            # (left_delim, right_delim)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[_EditorialItem] = []
        self._last_text = ""
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._build_ui()
        self.apply_theme(BUILTIN_THEMES["papier"])

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # --- Farbige Lektorats-Buttons ---
        btn_grid = QGridLayout()
        btn_grid.setSpacing(6)

        self.btn_insert = QPushButton("✚ Einfügen {+}")
        self.btn_insert.setObjectName("btnEdInsert")
        self.btn_insert.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_insert.clicked.connect(lambda: self.wrapRequested.emit("{+", "+}"))

        self.btn_delete = QPushButton("✖ Streichen {-}")
        self.btn_delete.setObjectName("btnEdDelete")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.clicked.connect(lambda: self.wrapRequested.emit("{-", "-}"))

        self.btn_mark = QPushButton("✎ Marker {=}")
        self.btn_mark.setObjectName("btnEdMark")
        self.btn_mark.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mark.clicked.connect(lambda: self.wrapRequested.emit("{=", "=}"))

        self.btn_note = QPushButton("💬 Notiz {%}")
        self.btn_note.setObjectName("btnEdNote")
        self.btn_note.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_note.clicked.connect(lambda: self.wrapRequested.emit("{% ", " %}"))

        btn_grid.addWidget(self.btn_insert, 0, 0)
        btn_grid.addWidget(self.btn_delete, 0, 1)
        btn_grid.addWidget(self.btn_mark, 1, 0)
        btn_grid.addWidget(self.btn_note, 1, 1)
        layout.addLayout(btn_grid)

        # --- Filter ---
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.count_label = QLabel("0 Einträge")
        self.count_label.setObjectName("notesSub")
        self.filter_combo = QComboBox()
        self.filter_combo.addItem("Alle anzeigen", userData="all")
        self.filter_combo.addItem("✚ Einfügen", userData="insert")
        self.filter_combo.addItem("✖ Streichen", userData="delete")
        self.filter_combo.addItem("✎ Marker", userData="mark")
        self.filter_combo.addItem("💬 Notizen", userData="note")
        self.filter_combo.currentIndexChanged.connect(self._render_list)
        filter_row.addWidget(self.count_label, stretch=1)
        filter_row.addWidget(self.filter_combo)
        layout.addLayout(filter_row)

        # --- Chronologische Liste ---
        self.list_widget = QListWidget()
        self.list_widget.setWordWrap(True)
        self.list_widget.itemClicked.connect(self._on_clicked)
        layout.addWidget(self.list_widget, stretch=1)

        # --- Annehmen / Verwerfen ---
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.btn_accept = QPushButton("✓ Annehmen")
        self.btn_accept.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_accept.clicked.connect(self._on_accept)

        self.btn_reject = QPushButton("✕ Verwerfen / Auflösen")
        self.btn_reject.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reject.clicked.connect(self._on_reject)

        act_row.addWidget(self.btn_accept)
        act_row.addWidget(self.btn_reject)
        layout.addLayout(act_row)

    def apply_theme(self, theme: Theme):
        from core.themes import wcag_contrast_ratio

        btn_bg = theme.button_bg
        ed_ins_fg = theme.insert_fg if wcag_contrast_ratio(btn_bg, theme.insert_fg) >= 3.2 else theme.toolbar_fg
        ed_del_fg = theme.delete_fg if wcag_contrast_ratio(btn_bg, theme.delete_fg) >= 3.2 else theme.toolbar_fg
        ed_mrk_fg = theme.heading_fg if wcag_contrast_ratio(btn_bg, theme.heading_fg) >= 3.2 else theme.toolbar_fg
        ed_not_fg = theme.footnote_fg if wcag_contrast_ratio(btn_bg, theme.footnote_fg) >= 3.2 else theme.toolbar_fg
        self.setStyleSheet(f"""
            NotesPanel {{
                background-color: {theme.toolbar_bg};
                color: {theme.toolbar_fg};
            }}
            QLabel#notesSub {{
                color: {theme.comment_fg};
                font-size: 11px;
            }}
            QPushButton#btnEdInsert {{
                background-color: {btn_bg};
                color: {ed_ins_fg};
                border: 1px solid {theme.toolbar_border};
                border-left: 3px solid {theme.insert_fg};
                border-radius: 4px;
                padding: 5px 6px;
                font-weight: bold;
                font-size: 11.5px;
            }}
            QPushButton#btnEdInsert:hover {{ background-color: {theme.button_hover}; }}

            QPushButton#btnEdDelete {{
                background-color: {btn_bg};
                color: {ed_del_fg};
                border: 1px solid {theme.toolbar_border};
                border-left: 3px solid {theme.delete_fg};
                border-radius: 4px;
                padding: 5px 6px;
                font-weight: bold;
                font-size: 11.5px;
            }}
            QPushButton#btnEdDelete:hover {{ background-color: {theme.button_hover}; }}

            QPushButton#btnEdMark {{
                background-color: {btn_bg};
                color: {ed_mrk_fg};
                border: 1px solid {theme.toolbar_border};
                border-left: 3px solid {theme.heading_fg};
                border-radius: 4px;
                padding: 5px 6px;
                font-weight: bold;
                font-size: 11.5px;
            }}
            QPushButton#btnEdMark:hover {{ background-color: {theme.button_hover}; }}

            QPushButton#btnEdNote {{
                background-color: {btn_bg};
                color: {ed_not_fg};
                border: 1px solid {theme.toolbar_border};
                border-left: 3px solid {theme.footnote_fg};
                border-radius: 4px;
                padding: 5px 6px;
                font-weight: bold;
                font-size: 11.5px;
            }}
            QPushButton#btnEdNote:hover {{ background-color: {theme.button_hover}; }}

            QComboBox {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 3px 6px;
                font-size: 11px;
            }}
            QListWidget {{
                background-color: {theme.input_bg};
                color: {theme.input_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 4px;
                font-size: 12px;
            }}
            QListWidget::item {{
                padding: 6px 4px;
                border-bottom: 1px solid {theme.toolbar_border};
            }}
            QListWidget::item:selected {{
                background-color: {theme.button_checked};
                color: {theme.toolbar_fg};
            }}
            QPushButton {{
                background-color: {btn_bg};
                color: {theme.toolbar_fg};
                border: 1px solid {theme.toolbar_border};
                border-radius: 4px;
                padding: 5px 8px;
                font-size: 11.5px;
            }}
            QPushButton:hover {{ background-color: {theme.button_hover}; }}
        """)

    def update_from_text(self, text: str):
        self._last_text = text
        self._items.clear()
        for m in _EDITORIAL_RE.finditer(text):
            kind = m.lastgroup or "note"
            content = (m.group(kind) or "").strip()
            line = text.count("\n", 0, m.start()) + 1
            self._items.append(
                _EditorialItem(kind=kind, content=content, line=line, start=m.start(), end=m.end())
            )
        self._render_list()

    def _render_list(self):
        self.list_widget.clear()
        active_filter = self.filter_combo.currentData() or "all"
        visible = [
            it for it in self._items if active_filter == "all" or it.kind == active_filter
        ]
        self.count_label.setText(f"{len(visible)} Eintrag/Einträge")
        for it in visible:
            preview = it.content.replace("\n", " ")
            if len(preview) > 85:
                preview = preview[:82] + "…"
            badge = _KIND_BADGE.get(it.kind, it.kind)
            item = QListWidgetItem(f"{badge} (Z. {it.line}):\n{preview}")
            item.setData(Qt.ItemDataRole.UserRole, it)
            self.list_widget.addItem(item)

    def _selected_editorial(self) -> _EditorialItem | None:
        item = self.list_widget.currentItem()
        if not item:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, _EditorialItem) else None

    def _on_clicked(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, _EditorialItem):
            self.jumpRequested.emit(data.start, data.end)

    def _on_accept(self):
        it = self._selected_editorial()
        if not it:
            return
        if it.kind == "insert":
            self.resolveRequested.emit(it.start, it.end, it.content)
        elif it.kind == "delete":
            self.resolveRequested.emit(it.start, it.end, "")
        elif it.kind == "mark":
            self.resolveRequested.emit(it.start, it.end, it.content)
        elif it.kind == "note":
            self.resolveRequested.emit(it.start, it.end, "")

    def _on_reject(self):
        it = self._selected_editorial()
        if not it:
            return
        if it.kind == "insert":
            self.resolveRequested.emit(it.start, it.end, "")
        elif it.kind == "delete":
            self.resolveRequested.emit(it.start, it.end, it.content)
        elif it.kind == "mark":
            self.resolveRequested.emit(it.start, it.end, it.content)
        elif it.kind == "note":
            self.resolveRequested.emit(it.start, it.end, "")