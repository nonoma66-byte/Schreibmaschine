from __future__ import annotations

import re

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from core.themes import BUILTIN_THEMES, Theme


_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ'-]{2,}")
_LANG_SPAN_RE = re.compile(r"\[([^\]]+)\]\{[^}]*\blang=([A-Za-z_-]+)[^}]*\}")
_SKIP_SPAN_RE = re.compile(r"(\{%.*?%\}|`[^`]+`|\[\^[^\]]+\]:?|\[@[^\]]+\]|\]\([^)]+\)|\{[^}]*\}|\\(?:vfill|hfill|dotfill)(?![A-Za-z]))")


_RAW_FENCE_START_RE = re.compile(r"^`{3,}\s*=")

# Block-Zustände für mehrzeilige Code- und Roh-Export-Blöcke
_STATE_NORMAL = 0
_STATE_CODE = 1
_STATE_RAW = 2


def _blend_color(fg_hex: str, bg_hex: str, toward_bg: float) -> QColor:
    """Mischt eine Vordergrundfarbe sanft in Richtung Papierfarbe (funktioniert in hellen & dunklen Themes)."""
    fg = QColor(fg_hex)
    bg = QColor(bg_hex)
    if not fg.isValid():
        return bg
    if not bg.isValid():
        return fg
    r = max(0.0, min(1.0, toward_bg))
    return QColor(
        int(round(fg.red() * (1.0 - r) + bg.red() * r)),
        int(round(fg.green() * (1.0 - r) + bg.green() * r)),
        int(round(fg.blue() * (1.0 - r) + bg.blue() * r)),
    )


class DjotHighlighter(QSyntaxHighlighter):
    """
    Theme-fähiges Djot-Highlighting mit optischer Beruhigung (Block F1):
    - Minimiert Djot-Marker (#, *, _, ^, ~, {=}, {+}, {-}, {%}, Spans), Div-Rahmen (:::)
      und rohe Export-Einsprengsel (```=typst ... ```) in inaktiven Zeilen.
    - Expandiert die aktive Cursor-Zeile (und den aktiven Roh-Block) automatisch auf volle Größe.
    - Stellt Inline-Fußnoten ([^1]) und Zitate ([@key]) in inaktiven Zeilen dezent hochgestellt dar.
    - Zeigt Feinsatz-Klassen (.sperren, .versalien, .kapitaelchen, .eng) direkt visuell an.
    """

    def __init__(
        self,
        document,
        theme: Theme | None = None,
        base_font_size: int = 12,
        spellchecker=None,
    ):
        super().__init__(document)
        self.theme: Theme = theme or BUILTIN_THEMES["papier"]
        doc_pt = document.defaultFont().pointSizeF() if document is not None else 0.0
        self.base_font_size: int = int(round(doc_pt)) if doc_pt > 0 else base_font_size
        self.spellchecker = spellchecker
        self.spellcheck_enabled: bool = True
        self.default_lang: str = "de"
        self.show_special_spaces: bool = True
        self.quiet_mode: bool = True

        self._active_block_num: int = -1
        self._active_raw_range: tuple[int, int] | None = None
        self._rehighlighting_active: bool = False
        self._editor_ref = None

        self.simple_rules: list[tuple[QRegularExpression, QTextCharFormat]] = []
        self.delimited_rules: list[tuple[QRegularExpression, QTextCharFormat, list[int], int]] = []

        self.marker_fmt = QTextCharFormat()
        self.quiet_marker_fmt = QTextCharFormat()
        self.quiet_sup_marker_fmt = QTextCharFormat()
        self.quiet_sub_marker_fmt = QTextCharFormat()

        self.codeblock_fmt = QTextCharFormat()
        self.code_fence_quiet_fmt = QTextCharFormat()
        self.raw_active_fmt = QTextCharFormat()
        self.raw_quiet_fmt = QTextCharFormat()

        self.div_active_fmt = QTextCharFormat()
        self.div_quiet_fmt = QTextCharFormat()

        self.footnote_def_fmt = QTextCharFormat()
        self.footnote_ref_active_fmt = QTextCharFormat()
        self.footnote_ref_quiet_fmt = QTextCharFormat()
        self.cite_active_fmt = QTextCharFormat()
        self.cite_quiet_fmt = QTextCharFormat()

        self.img_alt_fmt = QTextCharFormat()
        self.img_meta_active_fmt = QTextCharFormat()
        self.img_meta_quiet_fmt = QTextCharFormat()

        self.span_sperren_fmt = QTextCharFormat()
        self.span_versalien_fmt = QTextCharFormat()
        self.span_kap_fmt = QTextCharFormat()
        self.span_eng_fmt = QTextCharFormat()
        self.span_nowrap_fmt = QTextCharFormat()
        self.span_default_fmt = QTextCharFormat()

        self.spell_fmt = QTextCharFormat()

        # Vorkompilierte Spezial-Regexes
        self._re_fn_def = QRegularExpression(r"^(\[\^[^\]\n]+\]:)")
        self._re_fn_ref = QRegularExpression(r"(\[\^)([^\]\n]+)(\])(?!:)")
        self._re_cite = QRegularExpression(r"(\[)(@[^\]\n]+)(\])")
        self._re_image = QRegularExpression(r"(!\[)([^\]\n]*)(\])(\([^\)\n]+\)(?:\{[^}\n]*\})?)")
        self._re_attr_span = QRegularExpression(r"(?<!!)(\[)(?!\^|@)([^\]\n]+)(\])(\{[^}\n]+\})")
        self._re_layout_cmd = QRegularExpression(r"\\(?:vfill|hfill|dotfill)(?![A-Za-z])")

        self._build_rules()
        self._attach_to_editor(document)

    def _attach_to_editor(self, document):
        """Verbindet sich automatisch mit cursorPositionChanged des QTextEdit (falls vorhanden)."""
        if document is None:
            return
        parent = document.parent()
        if parent is not None and hasattr(parent, "cursorPositionChanged") and hasattr(parent, "textCursor"):
            self._editor_ref = parent
            try:
                parent.cursorPositionChanged.connect(self._on_editor_cursor_moved)
                self._active_block_num = parent.textCursor().blockNumber()
            except Exception:
                self._editor_ref = None

    def set_quiet_mode(self, enabled: bool):
        """Aktiviert oder deaktiviert die optische Beruhigung inaktiver Zeilen."""
        val = bool(enabled)
        if val != self.quiet_mode:
            self.quiet_mode = val
            self.rehighlight()

    def toggle_quiet_mode(self) -> bool:
        self.set_quiet_mode(not self.quiet_mode)
        return self.quiet_mode

    def set_active_block(self, block_number: int):
        """Erlaubt explizites Nachführen der aktiven Zeile (falls kein Editor-Parent existiert)."""
        self._update_active_block(block_number)

    def _on_editor_cursor_moved(self):
        if self._editor_ref is None:
            return
        try:
            block_num = self._editor_ref.textCursor().blockNumber()
        except Exception:
            return
        self._update_active_block(block_num)

    def _find_raw_block_range(self, block_num: int) -> tuple[int, int] | None:
        """Ermittelt Anfangs- und Endzeile eines ```=typst ... ```-Blocks, falls block_num darin liegt."""
        doc = self.document()
        if doc is None or block_num < 0:
            return None
        blk = doc.findBlockByNumber(block_num)
        if not blk.isValid():
            return None

        state = blk.userState()
        prev = blk.previous()
        is_closing_raw = (
            state == _STATE_NORMAL
            and prev.isValid()
            and prev.userState() == _STATE_RAW
            and blk.text().lstrip().startswith("```")
        )
        if state != _STATE_RAW and not is_closing_raw:
            return None

        # Nach oben bis zum Öffnungs-Fence (max. 120 Zeilen)
        start_blk = prev if is_closing_raw else blk
        steps = 0
        while steps < 120:
            p = start_blk.previous()
            if not p.isValid() or p.userState() != _STATE_RAW:
                break
            start_blk = p
            steps += 1

        # Nach unten bis zum Schließ-Fence (max. 120 Zeilen)
        end_blk = blk
        steps = 0
        if not is_closing_raw:
            while steps < 120:
                nxt = end_blk.next()
                if not nxt.isValid():
                    break
                if nxt.userState() == _STATE_RAW:
                    end_blk = nxt
                    steps += 1
                    continue
                if nxt.text().lstrip().startswith("```"):
                    end_blk = nxt
                break

        return (start_blk.blockNumber(), end_blk.blockNumber())

    def _update_active_block(self, new_block_num: int):
        if self._rehighlighting_active:
            return
        new_raw_range = self._find_raw_block_range(new_block_num) if self.quiet_mode else None
        if new_block_num == self._active_block_num and new_raw_range == self._active_raw_range:
            return

        old_block_num = self._active_block_num
        old_raw_range = self._active_raw_range
        self._active_block_num = new_block_num
        self._active_raw_range = new_raw_range

        if not self.quiet_mode:
            return

        doc = self.document()
        if doc is None:
            return

        to_refresh: set[int] = set()
        if old_block_num >= 0:
            to_refresh.add(old_block_num)
        if new_block_num >= 0:
            to_refresh.add(new_block_num)
        for rng in (old_raw_range, new_raw_range):
            if rng is not None:
                a, b = rng
                if b - a <= 120:
                    to_refresh.update(range(a, b + 1))

        self._rehighlighting_active = True
        try:
            for bnum in sorted(to_refresh):
                blk = doc.findBlockByNumber(bnum)
                if blk.isValid():
                    self.rehighlightBlock(blk)
        finally:
            self._rehighlighting_active = False

    def _is_current_block_active(self) -> bool:
        if not self.quiet_mode:
            return True
        bnum = self.currentBlock().blockNumber()
        if bnum == self._active_block_num:
            return True
        if self._active_raw_range is not None:
            a, b = self._active_raw_range
            if a <= bnum <= b:
                return True
        return False

    # ------------------------------------------------------------------
    # Öffentliche Setter (100 % abwärtskompatibel)
    # ------------------------------------------------------------------
    def set_theme(self, theme: Theme):
        self.theme = theme
        self._build_rules()
        self.rehighlight()

    def apply_theme(self, theme: Theme):
        self.set_theme(theme)

    def refresh_font_scale(self):
        base_pt = self.document().defaultFont().pointSizeF()
        if base_pt > 0:
            self.base_font_size = int(round(base_pt))
        self._build_rules()
        self.rehighlight()

    def set_base_font_size(self, size: int):
        self.base_font_size = max(8, size)
        self._build_rules()
        self.rehighlight()

    def set_spellchecker(self, spellchecker):
        self.spellchecker = spellchecker
        self.rehighlight()

    def set_spellcheck_enabled(self, enabled: bool):
        self.spellcheck_enabled = enabled
        self.rehighlight()

    def set_default_language(self, lang: str):
        self.default_lang = lang or "de"
        self.rehighlight()

    def set_show_special_spaces(self, enabled: bool):
        self.show_special_spaces = enabled
        self._build_rules()
        self.rehighlight()

    # ------------------------------------------------------------------
    # Format-Fabrik & Regelaufbau
    # ------------------------------------------------------------------
    def _fmt(
        self,
        color: str | QColor | None = None,
        bg: str | QColor | None = None,
        bold: bool = False,
        italic: bool = False,
        strikeout: bool = False,
        scale: float = 1.0,
        min_pt: float = 8.0,
        valign: QTextCharFormat.VerticalAlignment | None = None,
    ) -> QTextCharFormat:
        fmt = QTextCharFormat()
        if color is not None:
            fmt.setForeground(color if isinstance(color, QColor) else QColor(color))
        if bg is not None:
            fmt.setBackground(bg if isinstance(bg, QColor) else QColor(bg))
        if bold:
            fmt.setFontWeight(QFont.Weight.Bold)
        if italic:
            fmt.setFontItalic(True)
        if strikeout:
            fmt.setFontStrikeOut(True)
        if scale != 1.0:
            fmt.setFontPointSize(max(min_pt, self.base_font_size * scale))
        if valign is not None:
            fmt.setVerticalAlignment(valign)
        return fmt

    def _build_rules(self):
        t = self.theme
        paper = t.paper_bg

        # Marker-Formate (aktiv vs. beruhigt minimiert)
        self.marker_fmt = self._fmt(color=t.marker_fg)
        quiet_marker_col = _blend_color(t.marker_fg, paper, 0.45)
        self.quiet_marker_fmt = self._fmt(color=quiet_marker_col, scale=0.45, min_pt=4.5)
        self.quiet_sup_marker_fmt = self._fmt(
            color=quiet_marker_col,
            scale=0.42,
            min_pt=4.0,
            valign=QTextCharFormat.VerticalAlignment.AlignSuperScript,
        )
        self.quiet_sub_marker_fmt = self._fmt(
            color=quiet_marker_col,
            scale=0.42,
            min_pt=4.0,
            valign=QTextCharFormat.VerticalAlignment.AlignSubScript,
        )

        # Code- & Roh-Typst-Blöcke
        self.codeblock_fmt = self._fmt(color=t.code_fg, bg=t.code_bg)
        self.code_fence_quiet_fmt = self._fmt(
            color=_blend_color(t.code_fg, paper, 0.45),
            bg=_blend_color(t.code_bg, paper, 0.55),
            scale=0.68,
            min_pt=6.5,
        )
        self.raw_active_fmt = self._fmt(color=t.code_fg, bg=t.code_bg)
        self.raw_quiet_fmt = self._fmt(
            color=_blend_color(t.code_fg, paper, 0.48),
            bg=_blend_color(t.code_bg, paper, 0.58),
            italic=True,
            scale=0.65,
            min_pt=6.5,
        )

        # Div-Rahmenzeilen (::: zentriert, ::: beitrag, ::: leerzeile, :::)
        self.div_active_fmt = self._fmt(color=t.container_fg, bold=True)
        self.div_quiet_fmt = self._fmt(
            color=_blend_color(t.container_fg, paper, 0.52),
            italic=True,
            scale=0.68,
            min_pt=6.5,
        )

        # Fußnoten & Zitate
        self.footnote_def_fmt = self._fmt(color=t.footnote_fg, bold=True)
        self.footnote_ref_active_fmt = self._fmt(color=t.footnote_fg, bold=True)
        self.footnote_ref_quiet_fmt = self._fmt(
            color=t.footnote_fg,
            bold=True,
            valign=QTextCharFormat.VerticalAlignment.AlignSuperScript,
        )
        self.cite_active_fmt = self._fmt(color=t.footnote_fg)
        self.cite_quiet_fmt = self._fmt(
            color=_blend_color(t.footnote_fg, paper, 0.15),
            valign=QTextCharFormat.VerticalAlignment.AlignSuperScript,
        )

        # Bilder
        self.img_alt_fmt = self._fmt(color=t.container_fg, italic=True)
        self.img_meta_active_fmt = self._fmt(color=t.marker_fg)
        self.img_meta_quiet_fmt = self._fmt(
            color=_blend_color(t.marker_fg, paper, 0.40),
            scale=0.65,
            min_pt=6.0,
        )

        # Feinsatz-Spans ([Text]{.sperren}, {.versalien}, {.kapitaelchen}, {.eng}, {.kein-umbruch})
        self.span_sperren_fmt = QTextCharFormat()
        self.span_sperren_fmt.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        self.span_sperren_fmt.setFontLetterSpacing(118.0)

        self.span_versalien_fmt = self._fmt(scale=0.92, min_pt=7.5)
        self.span_versalien_fmt.setFontCapitalization(QFont.Capitalization.AllUppercase)
        self.span_versalien_fmt.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        self.span_versalien_fmt.setFontLetterSpacing(106.0)

        self.span_kap_fmt = QTextCharFormat()
        self.span_kap_fmt.setFontCapitalization(QFont.Capitalization.SmallCaps)
        self.span_kap_fmt.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        self.span_kap_fmt.setFontLetterSpacing(105.0)

        self.span_eng_fmt = QTextCharFormat()
        self.span_eng_fmt.setFontLetterSpacingType(QFont.SpacingType.PercentageSpacing)
        self.span_eng_fmt.setFontLetterSpacing(96.0)

        self.span_nowrap_fmt = QTextCharFormat()
        self.span_nowrap_fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.DotLine)
        self.span_nowrap_fmt.setUnderlineColor(_blend_color(t.container_fg, paper, 0.45))

        self.span_default_fmt = QTextCharFormat()

        # Rechtschreibprüfung
        self.spell_fmt = QTextCharFormat()
        self.spell_fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
        self.spell_fmt.setUnderlineColor(QColor(t.spellcheck_fg))

        self.simple_rules.clear()
        self.delimited_rules.clear()

        # Gestaffelte Überschriften (# bis ######)
        heading_scales = {1: 1.45, 2: 1.25, 3: 1.12, 4: 1.06, 5: 1.03, 6: 1.00}
        for level, scale in heading_scales.items():
            self.delimited_rules.append((
                QRegularExpression(rf"^(#{{{level}}}\s+)(.*)$"),
                self._fmt(color=t.heading_fg, bold=True, scale=scale),
                [1],
                2,
            ))

        # Fett (*text*)
        self.delimited_rules.append((
            QRegularExpression(r"(?<!\*)(\*)(?!\s)([^\*\n]+?)(?<!\s)(\*)(?!\*)"),
            self._fmt(bold=True),
            [1, 3],
            2,
        ))

        # Kursiv (_text_)
        self.delimited_rules.append((
            QRegularExpression(r"(?<!_)(_)(?!\s)([^_\n]+?)(?<!\s)(_)(?!_)"),
            self._fmt(italic=True),
            [1, 3],
            2,
        ))

        # Textmarker ({=markiert=})
        self.delimited_rules.append((
            QRegularExpression(r"(\{=)(.*?)(=\})"),
            self._fmt(bg=t.highlight_bg),
            [1, 3],
            2,
        ))

        # Lektorat: Einfügen ({+neu+}) & Streichen ({-weg-})
        self.delimited_rules.append((
            QRegularExpression(r"(\{\+)(.*?)(\+\})"),
            self._fmt(color=t.insert_fg),
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{-)(.*?)(-\})"),
            self._fmt(color=t.delete_fg, strikeout=True),
            [1, 3],
            2,
        ))

        # Hoch- & Tiefstellung (echte vertikale Ausrichtung!)
        self.delimited_rules.append((
            QRegularExpression(r"(\{\^|\^)([^\s\^}\n]+)(\^\}|\^)"),
            self._fmt(color=t.sup_sub_fg, valign=QTextCharFormat.VerticalAlignment.AlignSuperScript),
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{~|~)([^\s~}\n]+)(~\}|~)"),
            self._fmt(color=t.sup_sub_fg, valign=QTextCharFormat.VerticalAlignment.AlignSubScript),
            [1, 3],
            2,
        ))

        # Inline-Code (`code`) & Formeln ($`...`)
        self.delimited_rules.append((
            QRegularExpression(r"(\${0,2}`)([^`]+)(`)"),
            self._fmt(color=t.code_fg, bg=t.code_bg),
            [1, 3],
            2,
        ))

        # Lektorats-Kommentare {% Notiz %}
        self.delimited_rules.append((
            QRegularExpression(r"(\{%)(.*?)(%\})"),
            self._fmt(color=t.comment_fg, italic=True),
            [1, 3],
            2,
        ))

        # Mikrotypografie: Feste (NBSP) und schmale Leerzeichen (NNBSP / Thin Space)
        if self.show_special_spaces:
            self.simple_rules.append((
                QRegularExpression("\u00A0"),
                self._fmt(bg=t.nbsp_bg),
            ))
            self.simple_rules.append((
                QRegularExpression("[\u202F\u2009]"),
                self._fmt(bg=t.thinspace_bg),
            ))

    def _span_format_for_attrs(self, attr_text: str) -> QTextCharFormat:
        if ".sperren" in attr_text:
            return self.span_sperren_fmt
        if ".versalien" in attr_text:
            return self.span_versalien_fmt
        if ".kapitaelchen" in attr_text:
            return self.span_kap_fmt
        if ".eng" in attr_text:
            return self.span_eng_fmt
        if ".kein-umbruch" in attr_text:
            return self.span_nowrap_fmt
        return self.span_default_fmt

    # ------------------------------------------------------------------
    # Zeilenweise Hervorhebung
    # ------------------------------------------------------------------
    def highlightBlock(self, text: str):
        prev_state = self.previousBlockState()
        stripped = text.lstrip()
        is_active = self._is_current_block_active()
        m_fmt = self.marker_fmt if is_active else self.quiet_marker_fmt

        # 1. Mehrzeilige Code- & Roh-Export-Blöcke (``` bzw. ```=typst)
        if stripped.startswith("```"):
            if prev_state == _STATE_RAW:
                self.setFormat(0, len(text), self.raw_active_fmt if is_active else self.raw_quiet_fmt)
                self.setCurrentBlockState(_STATE_NORMAL)
                return
            if prev_state == _STATE_CODE:
                self.setFormat(0, len(text), self.codeblock_fmt if is_active else self.code_fence_quiet_fmt)
                self.setCurrentBlockState(_STATE_NORMAL)
                return
            # Neuer Block öffnet sich
            if _RAW_FENCE_START_RE.match(stripped):
                self.setFormat(0, len(text), self.raw_active_fmt if is_active else self.raw_quiet_fmt)
                self.setCurrentBlockState(_STATE_RAW)
            else:
                self.setFormat(0, len(text), self.codeblock_fmt if is_active else self.code_fence_quiet_fmt)
                self.setCurrentBlockState(_STATE_CODE)
            return

        if prev_state == _STATE_RAW:
            self.setFormat(0, len(text), self.raw_active_fmt if is_active else self.raw_quiet_fmt)
            self.setCurrentBlockState(_STATE_RAW)
            return

        if prev_state == _STATE_CODE:
            self.setFormat(0, len(text), self.codeblock_fmt)
            self.setCurrentBlockState(_STATE_CODE)
            return

        self.setCurrentBlockState(_STATE_NORMAL)

        # 2. Container-Grenzen (::: zentriert, ::: beitrag, ::: leerzeile, :::)
        if stripped.startswith(":::"):
            self.setFormat(0, len(text), self.div_active_fmt if is_active else self.div_quiet_fmt)
            return

        # 3. Begrenzte Standard-Regeln (Überschriften, Fett, Kursiv, Lektorat, Hoch/Tief, Code, Kommentare)
        for regex, content_fmt, marker_groups, content_group in self.delimited_rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                m = it.next()
                cur_m_fmt = m_fmt
                if not is_active:
                    va = content_fmt.verticalAlignment()
                    if va == QTextCharFormat.VerticalAlignment.AlignSuperScript:
                        cur_m_fmt = self.quiet_sup_marker_fmt
                    elif va == QTextCharFormat.VerticalAlignment.AlignSubScript:
                        cur_m_fmt = self.quiet_sub_marker_fmt
                for grp in marker_groups:
                    self.setFormat(m.capturedStart(grp), m.capturedLength(grp), cur_m_fmt)
                self.setFormat(m.capturedStart(content_group), m.capturedLength(content_group), content_fmt)

        # 4. Feinsatz- & Attribut-Spans ([Text]{.sperren}, [Wort]{lang=fr} ...)
        it = self._re_attr_span.globalMatch(text)
        while it.hasNext():
            m = it.next()
            attr_str = m.captured(4)
            span_fmt = self._span_format_for_attrs(attr_str)
            self.setFormat(m.capturedStart(1), m.capturedLength(1), m_fmt)
            if span_fmt != self.span_default_fmt:
                self.setFormat(m.capturedStart(2), m.capturedLength(2), span_fmt)
            self.setFormat(m.capturedStart(3), m.capturedLength(3), m_fmt)
            self.setFormat(m.capturedStart(4), m.capturedLength(4), m_fmt)

        # 5. Bilder (![Alt](pfad){...})
        it = self._re_image.globalMatch(text)
        while it.hasNext():
            m = it.next()
            meta_fmt = self.img_meta_active_fmt if is_active else self.img_meta_quiet_fmt
            self.setFormat(m.capturedStart(1), m.capturedLength(1), meta_fmt)
            self.setFormat(m.capturedStart(2), m.capturedLength(2), self.img_alt_fmt)
            self.setFormat(m.capturedStart(3), m.capturedLength(3), meta_fmt)
            self.setFormat(m.capturedStart(4), m.capturedLength(4), meta_fmt)

        # 6. Fußnoten-Definitionen am Zeilenanfang ([^1]:)
        m_def = self._re_fn_def.match(text)
        if m_def.hasMatch():
            self.setFormat(m_def.capturedStart(1), m_def.capturedLength(1), self.footnote_def_fmt)

        # 7. Inline-Fußnoten-Verweise ([^1]) -> hochgestellt in inaktiven Zeilen
        it = self._re_fn_ref.globalMatch(text)
        while it.hasNext():
            m = it.next()
            if is_active:
                self.setFormat(m.capturedStart(), m.capturedLength(), self.footnote_ref_active_fmt)
            else:
                self.setFormat(m.capturedStart(1), m.capturedLength(1), self.quiet_sup_marker_fmt)
                self.setFormat(m.capturedStart(2), m.capturedLength(2), self.footnote_ref_quiet_fmt)
                self.setFormat(m.capturedStart(3), m.capturedLength(3), self.quiet_sup_marker_fmt)

        # 8. BibTeX-Zitate ([@key]) -> hochgestellt in inaktiven Zeilen
        it = self._re_cite.globalMatch(text)
        while it.hasNext():
            m = it.next()
            if is_active:
                self.setFormat(m.capturedStart(1), m.capturedLength(1), self.marker_fmt)
                self.setFormat(m.capturedStart(2), m.capturedLength(2), self.cite_active_fmt)
                self.setFormat(m.capturedStart(3), m.capturedLength(3), self.marker_fmt)
            else:
                self.setFormat(m.capturedStart(1), m.capturedLength(1), self.quiet_sup_marker_fmt)
                self.setFormat(m.capturedStart(2), m.capturedLength(2), self.cite_quiet_fmt)
                self.setFormat(m.capturedStart(3), m.capturedLength(3), self.quiet_sup_marker_fmt)

        # 8b. Layout-Befehle (\vfill, \hfill, \dotfill) – aktiv fett in Container-Farbe, inaktiv beruhigt
        it = self._re_layout_cmd.globalMatch(text)
        while it.hasNext():
            m = it.next()
            self.setFormat(
                m.capturedStart(),
                m.capturedLength(),
                self.div_active_fmt if is_active else self.div_quiet_fmt,
            )
        
        # 9. Einfache Zusatzregeln (geschützte Leerzeichen)
        for regex, fmt in self.simple_rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)

        # 10. Rechtschreibprüfung mit spylls
        if self.spellcheck_enabled and self.spellchecker is not None:
            self._highlight_spelling(text)

    def _highlight_spelling(self, text: str):
        skip_ranges = [(m.start(), m.end()) for m in _SKIP_SPAN_RE.finditer(text)]
        lang_spans = [(m.start(1), m.end(1), m.group(2)) for m in _LANG_SPAN_RE.finditer(text)]

        for match in _WORD_RE.finditer(text):
            start, end = match.start(), match.end()
            if any(s <= start < e for s, e in skip_ranges):
                continue

            word = match.group(0).strip("'-")
            if len(word) < 2:
                continue

            lang = self.default_lang
            for ls, le, span_lang in lang_spans:
                if ls <= start < le:
                    lang = span_lang
                    break

            try:
                is_ok = self.spellchecker.is_correct(word, lang=lang)
            except TypeError:
                is_ok = self.spellchecker.is_correct(word)

            if not is_ok:
                existing = self.format(start)
                merged = QTextCharFormat(existing)
                merged.setUnderlineStyle(self.spell_fmt.underlineStyle())
                merged.setUnderlineColor(self.spell_fmt.underlineColor())
                self.setFormat(start, end - start, merged)
