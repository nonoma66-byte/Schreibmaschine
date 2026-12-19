"""
Block-Folding & Theme-konforme Kapseln (`CapsuleManager`) für `TypewriterEditor` (`QTextEdit`).

Klappt komplexe, mehrzeilige Djot-Blöcke (`raw_block` mit `=typst`, `::: bildreihe`)
sowie alleinstehende Bildzeilen (`![Alt](pfad){...}`) rein optisch auf eine ruhige,
Theme-konforme Kapsel-Zeile ein, ohne den zugrunde liegenden `.dj`-Plaintext jemals
zu verändern (Artikel 1 der Verfassung).

Funktionen:
- Block-Folding via `QTextBlock.setVisible(False)` + sauberer Layout-Invalidierung
- Auf-/Zuklappen einzelner Kapseln zum Rohtext-Bearbeiten (`Strg+Umschalt+K` oder Badge-Klick)
- Globales Ein-/Ausschalten der Kapseln (`set_enabled`)
- Pfeiltasten-Navigation überspringt eingeklappte Zeilen sauber
- Atomares Löschen per Backspace/Entf in einem einzigen Undo-Schritt (`Strg+Z`)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QTextCursor

from core.djot_engine import span_classes, span_has_class

_RE_TYPST_CAPTION = re.compile(r"caption\s*:\s*\[([^\]]{1,80})\]")
_RE_TYPST_COLS_INT = re.compile(r"columns\s*:\s*(\d+)")
_RE_TYPST_COLS_TUPLE = re.compile(r"columns\s*:\s*\(([^)]+)\)")
_RE_IMAGE_MD = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_RE_LEGACY_IMG_ROW_START = re.compile(r"^:::[ \t]*bildreihe[ \t]*\{[^}]*\}[ \t]*$")
_RE_DIV_FENCE_END = re.compile(r"^:::[ \t]*$")


def _blend_color(c1_hex: str, c2_hex: str, ratio: float) -> QColor:
    c1 = QColor(c1_hex)
    c2 = QColor(c2_hex)
    if not c1.isValid():
        return c2
    if not c2.isValid():
        return c1
    r = max(0.0, min(1.0, ratio))
    return QColor(
        int(round(c1.red() * (1.0 - r) + c2.red() * r)),
        int(round(c1.green() * (1.0 - r) + c2.green() * r)),
        int(round(c1.blue() * (1.0 - r) + c2.blue() * r)),
    )


@dataclass
class CapsuleItem:
    """Repräsentiert eine einzelne Block- oder Bild-Kapsel im Editor."""

    key: str
    kind: str  # "typst_table" | "typst_block" | "image_row" | "image"
    start_pos: int
    end_pos: int
    start_block: int
    end_block: int
    label: str
    subtitle: str
    span: Any
    folded: bool = True

    @property
    def line_count(self) -> int:
        return max(1, self.end_block - self.start_block + 1)

    @property
    def is_multiline(self) -> bool:
        return self.end_block > self.start_block


class CapsuleManager(QObject):
    """Verwaltet eingeklappte Djot-Kapseln für einen `TypewriterEditor` (`QTextEdit`)."""

    capsulesChanged = Signal(list)

    def __init__(self, editor, analyzer=None, parent: QObject | None = None):
        super().__init__(parent if parent is not None else editor)
        self._editor = editor
        self._analyzer = analyzer
        self._enabled: bool = True
        self._capsules: list[CapsuleItem] = []
        self._expanded_keys: set[str] = set()
        self._plugin_providers: dict[str, dict[str, Any]] = {}
        self._badge_rects: dict[str, QRectF] = {}
        self._capsule_rects: dict[str, QRectF] = {}
        self._applying_visibility: bool = False

        if analyzer is not None and hasattr(analyzer, "spans_updated"):
            analyzer.spans_updated.connect(self._on_spans_updated)

    # ------------------------------------------------------------------
    # Öffentliche Properties & Steuerung
    # ------------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def capsules(self) -> list[CapsuleItem]:
        return list(self._capsules)

    def set_enabled(self, enabled: bool) -> None:
        val = bool(enabled)
        if val == self._enabled:
            return
        self._enabled = val
        if not val:
            self._unfold_all_blocks()
            self._capsules = []
            self._badge_rects.clear()
            self._capsule_rects.clear()
            self._editor.viewport().update()
            self.capsulesChanged.emit([])
        else:
            self.rebuild_from_analyzer()

    def toggle_enabled(self) -> bool:
        self.set_enabled(not self._enabled)
        return self._enabled

    def set_plugin_providers(self, providers: dict[str, dict[str, Any]]) -> None:
        """Registriert Plugin-Kapsel-Provider für beliebige `::: <klasse>`-Divs (z. B. `einblendung`, `rezept`)."""
        self._plugin_providers = {
            str(k).strip().lstrip(".").lower(): dict(v)
            for k, v in (providers or {}).items()
            if str(k).strip()
        }
        if self._enabled:
            self.rebuild_from_analyzer()

    def set_analyzer(self, analyzer) -> None:
        if self._analyzer is analyzer:
            return
        if self._analyzer is not None:
            try:
                self._analyzer.spans_updated.disconnect(self._on_spans_updated)
            except Exception:
                pass
        self._analyzer = analyzer
        if analyzer is not None and hasattr(analyzer, "spans_updated"):
            analyzer.spans_updated.connect(self._on_spans_updated)
            self.rebuild_from_analyzer()

    def _on_spans_updated(self, spans: list) -> None:
        if not self._enabled or self._applying_visibility:
            return
        self.rebuild(spans)

    def rebuild_from_analyzer(self) -> None:
        if not self._enabled or self._analyzer is None:
            return
        self.rebuild(self._analyzer.spans)

    # ------------------------------------------------------------------
    # Kapsel-Erkennung & Block-Sichtbarkeit
    # ------------------------------------------------------------------
    def _extract_raw_text(self, start_pos: int, end_pos: int) -> str:
        cur = QTextCursor(self._editor.document())
        doc_len = self._editor.document().characterCount() - 1
        lo = max(0, min(start_pos, doc_len))
        hi = max(lo, min(end_pos, doc_len))
        cur.setPosition(lo)
        cur.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
        return cur.selectedText().replace("\u2029", "\n")

    def _describe_typst_block(self, raw_text: str, line_count: int) -> tuple[str, str, str]:
        is_table = "#table(" in raw_text or "#with-table-style(" in raw_text
        if is_table:
            cap_m = _RE_TYPST_CAPTION.search(raw_text)
            cap = cap_m.group(1).strip() if cap_m else ""
            cols_info = ""
            m_int = _RE_TYPST_COLS_INT.search(raw_text)
            if m_int:
                cols_info = f"{m_int.group(1)} Sp."
            else:
                m_tup = _RE_TYPST_COLS_TUPLE.search(raw_text)
                if m_tup:
                    n_cols = len([p for p in m_tup.group(1).split(",") if p.strip()])
                    if n_cols > 0:
                        cols_info = f"{n_cols} Sp."

            title = f"⊞ Typst-Tabelle: „{cap}“" if cap else "⊞ Typst-Tabelle"
            if cols_info:
                title = f"{title} ({cols_info})"
            return "typst_table", title, f"{line_count} Zeilen"

        return "typst_block", "⌘ Typst-Block", f"{line_count} Zeilen"

    def _describe_image_row(self, raw_text: str, line_count: int) -> tuple[str, str]:
        imgs = _RE_IMAGE_MD.findall(raw_text)
        n = len(imgs)
        label = f"🖼 Bildreihe ({n} Bilder)" if n > 0 else "🖼 Bildreihe"
        return label, f"{line_count} Zeilen"

    def _describe_single_image(self, span: Any, line_text: str) -> tuple[str, str]:
        url = str((span.attrs or {}).get("url", "")).strip()
        alt = ""
        m = _RE_IMAGE_MD.search(line_text)
        if m:
            alt = m.group(1).strip()
            if not url:
                url = m.group(2).strip()
        short_url = url.rsplit("/", 1)[-1] if "/" in url else url
        if alt and short_url:
            label = f"🖼 Bild: „{alt[:36]}“ — {short_url}"
        elif short_url:
            label = f"🖼 Bild: {short_url}"
        elif alt:
            label = f"🖼 Bild: „{alt[:42]}“"
        else:
            label = "🖼 Bild"
        return label, ""

    def _make_capsule_key(self, kind: str, start_block: int, first_line: str) -> str:
        return f"{kind}:{start_block}:{first_line.strip()[:40]}"

    def rebuild(self, spans: list[Any]) -> None:
        """Berechnet alle Kapseln aus den aktuellen Spans und setzt die Block-Sichtbarkeit."""
        doc = self._editor.document()
        if not self._enabled or not spans:
            self._unfold_all_blocks()
            self._capsules = []
            self._badge_rects.clear()
            self._capsule_rects.clear()
            self.capsulesChanged.emit([])
            return

        doc_char_max = max(0, doc.characterCount() - 1)
        cursor_blk_num = self._editor.textCursor().blockNumber()

        candidates: list[CapsuleItem] = []
        covered_blocks: set[int] = set()
        protected_blocks: set[int] = set()

        # 1. Mehrzeilige Blöcke zuerst (raw_block =typst, ::: bildreihe, Plugin-Div-Kapseln)
        for sp in spans:
            kind = getattr(sp, "kind", "")
            attrs = getattr(sp, "attrs", None) or {}

            if kind in ("code_block", "raw_block", "frontmatter"):
                p_s = doc.findBlock(max(0, min(sp.start, doc_char_max)))
                p_e = doc.findBlock(max(0, min(max(sp.start, sp.end - 1), doc_char_max)))
                if p_s.isValid() and p_e.isValid():
                    protected_blocks.update(range(p_s.blockNumber(), p_e.blockNumber() + 1))

            is_typst_raw = kind == "raw_block" and str(attrs.get("format", "")).strip().lower() == "typst"
            is_img_row = kind == "div" and span_has_class(sp, "bildreihe")
            plugin_div_cls = ""
            if kind == "div" and not is_img_row and self._plugin_providers:
                for cls_tok in span_classes(sp):
                    if cls_tok.lower() in self._plugin_providers:
                        plugin_div_cls = cls_tok.lower()
                        break

            if not (is_typst_raw or is_img_row or plugin_div_cls):
                continue

            s_pos = max(0, min(sp.start, doc_char_max))
            e_pos = max(s_pos, min(sp.end, doc_char_max))
            s_blk = doc.findBlock(s_pos)
            # Wenn Span auf '\n' endet, gehört das Zeichen vor dem '\n' zum letzten Block
            e_probe = max(s_pos, e_pos - 1)
            e_blk = doc.findBlock(e_probe)
            if not s_blk.isValid() or not e_blk.isValid():
                continue

            sb_num = s_blk.blockNumber()
            eb_num = e_blk.blockNumber()
            if eb_num <= sb_num:
                continue  # Nur mehrzeilige Blöcke falten

            raw_text = self._extract_raw_text(s_pos, e_pos)
            line_count = eb_num - sb_num + 1
            if is_typst_raw:
                cap_kind, label, sub = self._describe_typst_block(raw_text, line_count)
            elif is_img_row:
                cap_kind = "image_row"
                label, sub = self._describe_image_row(raw_text, line_count)
            else:
                cap_kind = f"div:{plugin_div_cls}"
                prov = self._plugin_providers.get(plugin_div_cls, {})
                icon = str(prov.get("icon", "◆") or "◆")
                label = f"{icon} {plugin_div_cls.capitalize()}"
                sub = f"{line_count} Zeilen"
                label_fn = prov.get("label_fn")
                if callable(label_fn):
                    try:
                        res = label_fn(raw_text, sp)
                        if isinstance(res, tuple) and len(res) >= 2:
                            label = str(res[0]) or label
                            sub = str(res[1])
                        elif isinstance(res, str) and res.strip():
                            label = res.strip()
                    except Exception:
                        pass

            key = self._make_capsule_key(cap_kind, sb_num, s_blk.text())
            # Steht der Cursor aktuell auf einer inneren Zeile des Blocks -> nicht unter den Fingern zuklappen!
            cursor_inside_body = sb_num < cursor_blk_num <= eb_num
            folded = (key not in self._expanded_keys) and (not cursor_inside_body)
            if cursor_inside_body:
                self._expanded_keys.add(key)

            candidates.append(
                CapsuleItem(
                    key=key,
                    kind=cap_kind,
                    start_pos=s_pos,
                    end_pos=e_pos,
                    start_block=sb_num,
                    end_block=eb_num,
                    label=label,
                    subtitle=sub,
                    span=sp,
                    folded=folded,
                )
            )
            covered_blocks.update(range(sb_num, eb_num + 1))

        # 1b. Legacy-Fallback für bestehende Dateien mit `::: bildreihe {hoehe=...}`
        # (jotdown erkennt nur natives `{...}\n::: bildreihe` oder `::: bildreihe` als div-Span)
        blk = doc.begin()
        while blk.isValid():
            sb_num = blk.blockNumber()
            if (
                sb_num not in covered_blocks
                and sb_num not in protected_blocks
                and _RE_LEGACY_IMG_ROW_START.match(blk.text().strip())
            ):
                end_blk = blk.next()
                matched_end = None
                while end_blk.isValid():
                    eb_num = end_blk.blockNumber()
                    if eb_num in covered_blocks or eb_num in protected_blocks:
                        break
                    if _RE_DIV_FENCE_END.match(end_blk.text().strip()):
                        matched_end = end_blk
                        break
                    end_blk = end_blk.next()
                if matched_end is not None:
                    eb_num = matched_end.blockNumber()
                    s_pos = blk.position()
                    end_text_pos = matched_end.position() + len(matched_end.text())
                    e_pos = min(doc_char_max, end_text_pos + (1 if end_text_pos < doc_char_max else 0))
                    raw_text = self._extract_raw_text(s_pos, e_pos)
                    line_count = eb_num - sb_num + 1
                    label, sub = self._describe_image_row(raw_text, line_count)
                    key = self._make_capsule_key("image_row", sb_num, blk.text())
                    cursor_inside_body = sb_num < cursor_blk_num <= eb_num
                    folded = (key not in self._expanded_keys) and (not cursor_inside_body)
                    if cursor_inside_body:
                        self._expanded_keys.add(key)
                    candidates.append(
                        CapsuleItem(
                            key=key,
                            kind="image_row",
                            start_pos=s_pos,
                            end_pos=e_pos,
                            start_block=sb_num,
                            end_block=eb_num,
                            label=label,
                            subtitle=sub,
                            span=None,
                            folded=folded,
                        )
                    )
                    covered_blocks.update(range(sb_num, eb_num + 1))
                    blk = matched_end.next()
                    continue
            blk = blk.next()

        # 2. Alleinstehende Einzelbilder (einzelne Zeile, nicht innerhalb einer Bildreihe)
        for sp in spans:
            if getattr(sp, "kind", "") != "image":
                continue
            s_pos = max(0, min(sp.start, doc_char_max))
            e_pos = max(s_pos, min(sp.end, doc_char_max))
            s_blk = doc.findBlock(s_pos)
            if not s_blk.isValid():
                continue
            sb_num = s_blk.blockNumber()
            if sb_num in covered_blocks:
                continue

            line_text = s_blk.text()
            # Nur alleinstehende Bildzeilen als Kapsel darstellen (keine Inline-Icons mitten im Satz)
            blk_start = s_blk.position()
            blk_end = blk_start + len(line_text)
            before_img = line_text[: max(0, s_pos - blk_start)].strip()
            after_img = line_text[max(0, e_pos - blk_start) :].strip()
            if before_img or after_img:
                continue

            label, sub = self._describe_single_image(sp, line_text)
            key = self._make_capsule_key("image", sb_num, line_text)
            # Einzelbildzeile: bei aktivem Aufklappen als Rohtext sichtbar, sonst als Kapsel
            folded = key not in self._expanded_keys

            # Gesamte Zeile inkl. optionalem trailing '\n' als Löschbereich erfassen
            full_end = min(doc_char_max, blk_end + (1 if blk_end < doc_char_max else 0))
            candidates.append(
                CapsuleItem(
                    key=key,
                    kind="image",
                    start_pos=blk_start,
                    end_pos=full_end,
                    start_block=sb_num,
                    end_block=sb_num,
                    label=label,
                    subtitle=sub,
                    span=sp,
                    folded=folded,
                )
            )
            covered_blocks.add(sb_num)

        candidates.sort(key=lambda c: c.start_block)
        # Verwaiste expanded_keys aufräumen
        valid_keys = {c.key for c in candidates}
        self._expanded_keys.intersection_update(valid_keys)

        self._capsules = candidates
        self._apply_block_visibility()
        self.capsulesChanged.emit(list(self._capsules))

    def _apply_block_visibility(self) -> None:
        doc = self._editor.document()
        hidden_blocks: set[int] = set()
        for cap in self._capsules:
            if cap.folded and cap.is_multiline:
                hidden_blocks.update(range(cap.start_block + 1, cap.end_block + 1))

        self._applying_visibility = True
        changed_min: int | None = None
        changed_max: int = 0
        try:
            blk = doc.begin()
            while blk.isValid():
                bnum = blk.blockNumber()
                want_visible = bnum not in hidden_blocks
                if blk.isVisible() != want_visible:
                    blk.setVisible(want_visible)
                    pos = blk.position()
                    if changed_min is None:
                        changed_min = pos
                    changed_max = max(changed_max, pos + blk.length())
                blk = blk.next()
        finally:
            self._applying_visibility = False

        if changed_min is not None:
            doc.markContentsDirty(changed_min, max(1, changed_max - changed_min))
            layout = doc.documentLayout()
            if layout is not None and hasattr(layout, "documentSizeChanged"):
                self._editor.updateGeometry()
        self._editor.viewport().update()

    def _unfold_all_blocks(self) -> None:
        doc = self._editor.document()
        self._applying_visibility = True
        changed_min: int | None = None
        changed_max: int = 0
        try:
            blk = doc.begin()
            while blk.isValid():
                if not blk.isVisible():
                    blk.setVisible(True)
                    pos = blk.position()
                    if changed_min is None:
                        changed_min = pos
                    changed_max = max(changed_max, pos + blk.length())
                blk = blk.next()
        finally:
            self._applying_visibility = False

        if changed_min is not None:
            doc.markContentsDirty(changed_min, max(1, changed_max - changed_min))
            self._editor.updateGeometry()

    # ------------------------------------------------------------------
    # Abfragen & Auf-/Zuklappen
    # ------------------------------------------------------------------
    def capsule_at_block(self, block_num: int) -> CapsuleItem | None:
        for cap in self._capsules:
            if cap.start_block <= block_num <= cap.end_block:
                return cap
        return None

    def capsule_ending_before(self, block_num: int) -> CapsuleItem | None:
        for cap in self._capsules:
            if cap.folded and cap.end_block + 1 == block_num:
                return cap
        return None

    def capsule_at_point(self, viewport_pos: QPointF) -> CapsuleItem | None:
        for cap in self._capsules:
            rect = self._capsule_rects.get(cap.key)
            if rect is not None and rect.contains(viewport_pos):
                return cap
        return None

    def toggle_capsule(self, cap: CapsuleItem) -> bool:
        """Schaltet eine einzelne Kapsel zwischen eingeklappt (True) und Quelltext (False) um."""
        if cap.folded:
            self._expanded_keys.add(cap.key)
            cap.folded = False
        else:
            self._expanded_keys.discard(cap.key)
            cap.folded = True
            # Cursor ggf. auf die sichtbare Kopfzeile holen, falls er im eingeklappten Body stand
            cur = self._editor.textCursor()
            if cap.start_block < cur.blockNumber() <= cap.end_block:
                head_blk = self._editor.document().findBlockByNumber(cap.start_block)
                if head_blk.isValid():
                    cur.setPosition(head_blk.position())
                    self._editor.setTextCursor(cur)

        self._apply_block_visibility()
        self.capsulesChanged.emit(list(self._capsules))
        return cap.folded

    def toggle_at_cursor(self) -> bool | None:
        """Klappt die Kapsel an der aktuellen Cursor-Position auf oder zu (z. B. Strg+Umschalt+K)."""
        if not self._enabled:
            return None
        bnum = self._editor.textCursor().blockNumber()
        cap = self.capsule_at_block(bnum)
        if cap is None:
            return None
        return self.toggle_capsule(cap)

    def handle_mouse_press(self, viewport_pos: QPointF) -> bool:
        """Behandelt Klick auf das `[▸ Quelltext]` / `[▾ Einklappen]`-Badge einer Kapsel."""
        if not self._enabled:
            return False
        for cap in self._capsules:
            badge_rect = self._badge_rects.get(cap.key)
            if badge_rect is not None and badge_rect.contains(viewport_pos):
                self.toggle_capsule(cap)
                return True
        return False

    # ------------------------------------------------------------------
    # Atomares Löschen & Pfeiltasten-Navigation
    # ------------------------------------------------------------------
    def delete_capsule_atomically(self, cap: CapsuleItem) -> bool:
        """Löscht den gesamten Quelltext-Span einer Kapsel in einem einzigen Undo-Schritt."""
        doc = self._editor.document()
        doc_max = max(0, doc.characterCount() - 1)
        lo = max(0, min(cap.start_pos, doc_max))
        hi = max(lo, min(cap.end_pos, doc_max))
        if hi <= lo:
            return False

        # Erst ggf. versteckte Blöcke sichtbar machen, damit Qt beim Undo nichts unsichtbar hinterlässt
        if cap.is_multiline and cap.folded:
            self._applying_visibility = True
            try:
                for bnum in range(cap.start_block + 1, cap.end_block + 1):
                    blk = doc.findBlockByNumber(bnum)
                    if blk.isValid():
                        blk.setVisible(True)
            finally:
                self._applying_visibility = False

        cur = self._editor.textCursor()
        cur.beginEditBlock()
        cur.setPosition(lo)
        cur.setPosition(hi, QTextCursor.MoveMode.KeepAnchor)
        cur.removeSelectedText()
        cur.endEditBlock()
        self._editor.setTextCursor(cur)

        if self._analyzer is not None:
            self._analyzer.reparse_now()
        return True

    def handle_key_press(self, event) -> bool:
        """Fängt Navigation & atomares Löschen rund um eingeklappte Kapseln ab.

        Gibt True zurück, wenn das Ereignis vollständig behandelt wurde.
        """
        if not self._enabled or not self._capsules:
            return False

        key = event.key()
        mods = event.modifiers()
        shift_held = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        ctrl_or_alt = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier))

        # Strg+Umschalt+K: Kapsel am Cursor auf-/zuklappen
        if (
            key == Qt.Key.Key_K
            and (mods & Qt.KeyboardModifier.ControlModifier)
            and (mods & Qt.KeyboardModifier.ShiftModifier)
        ):
            return self.toggle_at_cursor() is not None

        if ctrl_or_alt:
            return False

        cur = self._editor.textCursor()
        bnum = cur.blockNumber()
        has_sel = cur.hasSelection()
        doc = self._editor.document()
        cap_here = self.capsule_at_block(bnum)

        # 1. Atomares Löschen (Backspace / Entf ohne aktive Auswahl)
        if not has_sel and key == Qt.Key.Key_Delete:
            if cap_here is not None and cap_here.folded and bnum == cap_here.start_block:
                return self.delete_capsule_atomically(cap_here)

        if not has_sel and key == Qt.Key.Key_Backspace:
            if cap_here is not None and cap_here.folded and bnum == cap_here.start_block:
                return self.delete_capsule_atomically(cap_here)
            if cur.positionInBlock() == 0:
                prev_cap = self.capsule_ending_before(bnum)
                if prev_cap is not None and prev_cap.folded:
                    return self.delete_capsule_atomically(prev_cap)

        # 2. Pfeiltasten überspringen eingeklappte Folgezeilen
        move_mode = QTextCursor.MoveMode.KeepAnchor if shift_held else QTextCursor.MoveMode.MoveAnchor

        if key == Qt.Key.Key_Down:
            if cap_here is not None and cap_here.folded and cap_here.is_multiline and bnum == cap_here.start_block:
                nxt = doc.findBlockByNumber(cap_here.end_block + 1)
                if nxt.isValid():
                    cur.setPosition(nxt.position(), move_mode)
                    self._editor.setTextCursor(cur)
                    return True
                # Kapsel ist am Dokumentende -> Cursor auf Kopfzeile halten
                return True

        if key == Qt.Key.Key_Up:
            prev_cap = self.capsule_ending_before(bnum)
            if prev_cap is not None and prev_cap.folded and prev_cap.is_multiline:
                head = doc.findBlockByNumber(prev_cap.start_block)
                if head.isValid():
                    cur.setPosition(head.position(), move_mode)
                    self._editor.setTextCursor(cur)
                    return True

        if key == Qt.Key.Key_Right:
            if cap_here is not None and cap_here.folded and cap_here.is_multiline and bnum == cap_here.start_block:
                if cur.atBlockEnd():
                    nxt = doc.findBlockByNumber(cap_here.end_block + 1)
                    if nxt.isValid():
                        cur.setPosition(nxt.position(), move_mode)
                        self._editor.setTextCursor(cur)
                    return True

        if key == Qt.Key.Key_Left:
            if cur.positionInBlock() == 0:
                prev_cap = self.capsule_ending_before(bnum)
                if prev_cap is not None and prev_cap.folded and prev_cap.is_multiline:
                    head = doc.findBlockByNumber(prev_cap.start_block)
                    if head.isValid():
                        cur.setPosition(head.position() + len(head.text()), move_mode)
                        self._editor.setTextCursor(cur)
                        return True

        # 3. Enter auf einer eingeklappten Kapsel fügt sauber eine Zeile davor/danach ein statt die Syntax zu brechen
        if not has_sel and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if cap_here is not None and cap_here.folded and bnum == cap_here.start_block:
                cur.beginEditBlock()
                if cur.positionInBlock() == 0:
                    cur.setPosition(cap_here.start_pos)
                    cur.insertText("\n")
                    cur.setPosition(cap_here.start_pos)
                else:
                    doc_max = max(0, doc.characterCount() - 1)
                    insert_at = min(cap_here.end_pos, doc_max)
                    cur.setPosition(insert_at)
                    if insert_at > 0 and self._extract_raw_text(insert_at - 1, insert_at) != "\n":
                        cur.insertText("\n")
                    else:
                        cur.insertText("\n")
                cur.endEditBlock()
                self._editor.setTextCursor(cur)
                if self._analyzer is not None:
                    self._analyzer.reparse_now()
                return True

        return False

    # ------------------------------------------------------------------
    # Theme-konformes Kapsel-Rendering im Viewport
    # ------------------------------------------------------------------
    def paint_capsules(self, painter: QPainter, paper_left: float, paper_w: float) -> None:
        """Zeichnet eingeklappte Kapseln (und dezente Randlinien für aufgeklappte Blöcke)."""
        self._badge_rects.clear()
        self._capsule_rects.clear()
        if not self._enabled or not self._capsules:
            return

        doc = self._editor.document()
        theme = self._editor.theme
        vh = float(self._editor.viewport().height())
        cur_blk = self._editor.textCursor().blockNumber()

        pad_x = max(24.0, float(getattr(self._editor, "PAPER_TEXT_PADDING", 56)) - 10.0)
        box_left = paper_left + pad_x
        box_w = max(140.0, paper_w - 2.0 * pad_x)

        base_font = QFont(self._editor.font())
        label_font = QFont(base_font)
        label_font.setPointSizeF(max(9.0, base_font.pointSizeF() * 0.88))
        label_font.setWeight(QFont.Weight.DemiBold)

        badge_font = QFont(base_font)
        badge_font.setPointSizeF(max(8.0, base_font.pointSizeF() * 0.78))

        bg_folded = _blend_color(theme.code_bg, theme.toolbar_bg, 0.45)
        bg_folded.setAlpha(255)
        border_normal = QColor(theme.toolbar_border)
        border_active = QColor(theme.heading_fg)
        accent_typst = QColor(theme.heading_fg)
        accent_img = QColor(theme.container_fg)
        fg_label = QColor(theme.text_fg)
        fg_sub = QColor(theme.comment_fg)
        badge_bg = QColor(theme.paper_bg)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        for cap in self._capsules:
            head_blk = doc.findBlockByNumber(cap.start_block)
            if not head_blk.isValid() or not head_blk.isVisible():
                continue

            head_cur = QTextCursor(head_blk)
            c_rect = self._editor.cursorRect(head_cur)
            if c_rect.bottom() < -24 or c_rect.top() > vh + 24:
                continue

            is_selected = cap.start_block <= cur_blk <= cap.end_block
            accent = accent_img if (cap.kind in ("image", "image_row") or cap.kind.startswith("div:")) else accent_typst

            if cap.folded:
                row_h = max(22.0, float(c_rect.height()) + 2.0)
                box_rect = QRectF(box_left, float(c_rect.top()) - 1.0, box_w, row_h)
                self._capsule_rects[cap.key] = box_rect

                # Opaker Theme-Kasten (verdeckt die rohe ```=typst / ![...]-Zeile sauber)
                painter.setPen(QPen(border_active if is_selected else border_normal, 1.5 if is_selected else 1.0))
                painter.setBrush(bg_folded)
                painter.drawRoundedRect(box_rect, 6.0, 6.0)

                # Linker Farb-Akzentstreifen
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(accent)
                painter.drawRoundedRect(
                    QRectF(box_rect.left() + 1.0, box_rect.top() + 3.0, 3.5, box_rect.height() - 6.0),
                    1.5,
                    1.5,
                )

                # Rechtes Toggle-Badge ("▸ Quelltext")
                painter.setFont(badge_font)
                fm_b = QFontMetricsF(badge_font)
                badge_txt = "▸ Quelltext"
                badge_w = fm_b.horizontalAdvance(badge_txt) + 14.0
                badge_h = min(row_h - 4.0, fm_b.height() + 4.0)
                badge_rect = QRectF(
                    box_rect.right() - badge_w - 6.0,
                    box_rect.center().y() - badge_h / 2.0,
                    badge_w,
                    badge_h,
                )
                self._badge_rects[cap.key] = badge_rect

                painter.setPen(QPen(border_normal, 0.8))
                painter.setBrush(badge_bg)
                painter.drawRoundedRect(badge_rect, 4.0, 4.0)
                painter.setPen(fg_sub)
                painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_txt)

                # Optionaler Untertitel links neben dem Badge
                right_limit = badge_rect.left() - 8.0
                if cap.subtitle:
                    sub_w = fm_b.horizontalAdvance(cap.subtitle) + 6.0
                    if right_limit - sub_w > box_rect.left() + 120.0:
                        sub_rect = QRectF(right_limit - sub_w, box_rect.top(), sub_w, box_rect.height())
                        painter.setPen(fg_sub)
                        painter.drawText(
                            sub_rect,
                            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                            cap.subtitle,
                        )
                        right_limit = sub_rect.left() - 8.0

                # Hauptlabel links
                painter.setFont(label_font)
                fm_l = QFontMetricsF(label_font)
                avail_w = max(40.0, right_limit - (box_rect.left() + 12.0))
                elided = fm_l.elidedText(cap.label, Qt.TextElideMode.ElideRight, avail_w)
                lbl_rect = QRectF(box_rect.left() + 12.0, box_rect.top(), avail_w, box_rect.height())
                painter.setPen(fg_label)
                painter.drawText(
                    lbl_rect,
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    elided,
                )
            else:
                # Aufgeklappte Kapsel: dezente linke Randlinie + kleines "▾ Einklappen"-Badge rechts
                end_blk = doc.findBlockByNumber(cap.end_block)
                end_rect = self._editor.cursorRect(QTextCursor(end_blk)) if end_blk.isValid() else c_rect
                line_x = box_left - 4.0
                painter.setPen(QPen(accent, 2.0))
                painter.drawLine(
                    QPointF(line_x, float(c_rect.top()) + 2.0),
                    QPointF(line_x, float(end_rect.bottom()) - 2.0),
                )

                painter.setFont(badge_font)
                fm_b = QFontMetricsF(badge_font)
                badge_txt = "▾ Einklappen"
                badge_w = fm_b.horizontalAdvance(badge_txt) + 14.0
                badge_h = min(max(18.0, float(c_rect.height())), fm_b.height() + 4.0)
                badge_rect = QRectF(
                    box_left + box_w - badge_w - 4.0,
                    float(c_rect.top()) + (float(c_rect.height()) - badge_h) / 2.0,
                    badge_w,
                    badge_h,
                )
                self._badge_rects[cap.key] = badge_rect
                painter.setPen(QPen(border_normal, 0.8))
                painter.setBrush(bg_folded)
                painter.drawRoundedRect(badge_rect, 4.0, 4.0)
                painter.setPen(fg_sub)
                painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_txt)

        painter.restore()
