from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from core.themes import BUILTIN_THEMES, Theme


_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ'-]{2,}")
_LANG_SPAN_RE = re.compile(r"\[([^\]]+)\]\{[^}]*\blang=([A-Za-z_-]+)[^}]*\}")
_SKIP_SPAN_RE = re.compile(
    r"(\{%.*?%\}|`[^`]+`|\[\^[^\]]+\]:?|\[@[^\]]+\]|\]\([^)]+\)|\{[^}]*\}|\\(?:vfill|hfill|dotfill)(?![A-Za-z]))"
)

_RAW_FENCE_START_RE = re.compile(r"^`{3,}\s*=")

# Block-Zustände für den Legacy-Regex-Fallback (ohne djot_core)
_STATE_NORMAL = 0
_STATE_CODE = 1
_STATE_RAW = 2

# Span-Typen, in denen keine Rechtschreibprüfung stattfinden soll
_SPELL_SKIP_KINDS: frozenset[str] = frozenset(
    {
        "frontmatter",
        "code_block",
        "raw_block",
        "verbatim",
        "inline_math",
        "display_math",
        "raw_inline",
        "footnote_ref",
        "thematic_break",
    }
)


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
    Theme-fähiges Djot-Highlighting mit optischer Beruhigung (Spec 005 Phase 2 / Block F1):
    - Nutzt bei angebundenem `DocumentAnalyzer` + `djot_core` die exakten `jotdown`-Spans
      inkl. mehrzeiliger Formatierungen, präzisem Syntax-Concealing (Marker-Grenzen)
      und effizientem Block-Diff-Rehighlighting.
    - Fällt ohne `djot_core` oder während eines laufenden Debounce-Tipps nahtlos auf
      die bewährten Zeilen-Regex-Regeln zurück.
    - Erhält Feinsatz-Klassen (.sperren, .versalien, .kapitaelchen, .eng, .kein-umbruch),
      hochgestellte Fußnoten & BibTeX-Zitate, Sonder-Leerzeichen und `spylls`-Rechtschreibung.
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
        self._analyzer = None
        self._block_span_sigs: dict[int, tuple] = {}

        self.simple_rules: list[tuple[QRegularExpression, QTextCharFormat]] = []
        self.delimited_rules: list[tuple[QRegularExpression, QTextCharFormat, list[int], int]] = []

        self.marker_fmt = QTextCharFormat()
        self.quiet_marker_fmt = QTextCharFormat()
        self.quiet_sup_marker_fmt = QTextCharFormat()
        self.quiet_sub_marker_fmt = QTextCharFormat()

        self.heading_fmts: dict[int, QTextCharFormat] = {}
        self.strong_fmt = QTextCharFormat()
        self.emphasis_fmt = QTextCharFormat()
        self.mark_fmt = QTextCharFormat()
        self.insert_fmt = QTextCharFormat()
        self.delete_fmt = QTextCharFormat()
        self.sup_fmt = QTextCharFormat()
        self.sub_fmt = QTextCharFormat()
        self.inline_code_fmt = QTextCharFormat()
        self.comment_fmt = QTextCharFormat()
        self.blockquote_fmt = QTextCharFormat()
        self.frontmatter_active_fmt = QTextCharFormat()
        self.frontmatter_quiet_fmt = QTextCharFormat()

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
        self.link_text_fmt = QTextCharFormat()

        self.span_sperren_fmt = QTextCharFormat()
        self.span_versalien_fmt = QTextCharFormat()
        self.span_kap_fmt = QTextCharFormat()
        self.span_eng_fmt = QTextCharFormat()
        self.span_nowrap_fmt = QTextCharFormat()
        self.span_default_fmt = QTextCharFormat()

        self.spell_fmt = QTextCharFormat()

        # Vorkompilierte Spezial-Regexes (Overlay & Legacy-Fallback)
        self._re_fn_def = QRegularExpression(r"^(\[\^[^\]\n]+\]:)")
        self._re_fn_ref = QRegularExpression(r"(\[\^)([^\]\n]+)(\])(?!:)")
        self._re_cite = QRegularExpression(r"(\[)(@[^\]\n]+)(\])")
        self._re_image = QRegularExpression(r"(!\[)([^\]\n]*)(\])(\([^\)\n]+\)(?:\{[^}\n]*\})?)")
        self._re_attr_span = QRegularExpression(r"(?<!!)(\[)(?!\^|@)([^\]\n]+)(\])(\{[^}\n]+\})")
        self._re_layout_cmd = QRegularExpression(r"\\(?:vfill|hfill|dotfill)(?![A-Za-z])")
        self._re_comment = QRegularExpression(r"(\{%)(.*?)(%\})")

        self._build_rules()
        self._attach_to_editor(document)

    # ------------------------------------------------------------------
    # Anbindung an Editor & DocumentAnalyzer
    # ------------------------------------------------------------------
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

    def set_analyzer(self, analyzer) -> None:
        """Verbindet den Highlighter mit einem `DocumentAnalyzer` für AST-basiertes Highlighting."""
        if self._analyzer is analyzer:
            return
        if self._analyzer is not None:
            try:
                self._analyzer.spans_updated.disconnect(self._on_analyzer_spans_updated)
            except Exception:
                pass
        self._analyzer = analyzer
        self._block_span_sigs.clear()
        if analyzer is not None:
            ed = getattr(analyzer, "editor", None)
            if (
                self._editor_ref is None
                and ed is not None
                and hasattr(ed, "cursorPositionChanged")
                and hasattr(ed, "textCursor")
            ):
                self._editor_ref = ed
                try:
                    ed.cursorPositionChanged.connect(self._on_editor_cursor_moved)
                    self._active_block_num = ed.textCursor().blockNumber()
                except Exception:
                    self._editor_ref = None
            if hasattr(analyzer, "spans_updated"):
                analyzer.spans_updated.connect(self._on_analyzer_spans_updated)
                if analyzer.is_native and not analyzer.is_dirty:
                    self._refresh_changed_blocks()

    @property
    def uses_native_spans(self) -> bool:
        return bool(self._analyzer is not None and getattr(self._analyzer, "is_native", False))

    def _on_analyzer_spans_updated(self, _spans: list) -> None:
        if not self.uses_native_spans or self._rehighlighting_active:
            return
        # Aktiven Raw-Block-Bereich ggf. aktualisieren
        if self._active_block_num >= 0:
            self._active_raw_range = self._find_raw_block_range(self._active_block_num) if self.quiet_mode else None
        self._refresh_changed_blocks()

    def _block_signature(self, blk_pos: int, blk_end: int, spans: list[Any]) -> tuple:
        """Erzeugt eine kompakte, relative Signatur der Spans eines Blocks fürs Diff-Rehighlighting."""
        sig: list[tuple] = []
        for s in spans:
            cls = (s.attrs or {}).get("class", "") if s.attrs else ""
            fmt = (s.attrs or {}).get("format", "") if s.attrs else ""
            lang = (s.attrs or {}).get("lang", "") if s.attrs else ""
            sig.append(
                (
                    s.kind,
                    max(0, s.start - blk_pos),
                    min(blk_end - blk_pos, s.end - blk_pos),
                    max(0, s.content_start - blk_pos),
                    min(blk_end - blk_pos, s.content_end - blk_pos),
                    cls,
                    fmt,
                    lang,
                )
            )
        return tuple(sig)

    def _refresh_changed_blocks(self) -> None:
        """Rehighlightet nach einem Analyzer-Update nur Blöcke mit veränderten Spans."""
        doc = self.document()
        if doc is None or self._analyzer is None:
            return

        new_sigs: dict[int, tuple] = {}
        changed_blocks = []

        blk = doc.begin()
        while blk.isValid():
            bnum = blk.blockNumber()
            bpos = blk.position()
            blen = len(blk.text())
            bend = bpos + blen
            spans = self._analyzer.spans_in_range(bpos, max(bend, bpos + 1)) if blen > 0 else []
            sig = self._block_signature(bpos, bend, spans)
            new_sigs[bnum] = sig
            if self._block_span_sigs.get(bnum) != sig:
                changed_blocks.append(blk)
            blk = blk.next()

        self._block_span_sigs = new_sigs
        if not changed_blocks:
            return

        self._rehighlighting_active = True
        try:
            for blk in changed_blocks:
                if blk.isValid():
                    self.rehighlightBlock(blk)
        finally:
            self._rehighlighting_active = False

    def _invalidate_and_rehighlight(self) -> None:
        self._block_span_sigs.clear()
        self.rehighlight()

    def set_quiet_mode(self, enabled: bool):
        """Aktiviert oder deaktiviert die optische Beruhigung inaktiver Zeilen."""
        val = bool(enabled)
        if val != self.quiet_mode:
            self.quiet_mode = val
            self._invalidate_and_rehighlight()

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
        """Ermittelt Anfangs- und Endzeile eines ```=typst ... ```- oder Frontmatter-Blocks."""
        doc = self.document()
        if doc is None or block_num < 0:
            return None
        blk = doc.findBlockByNumber(block_num)
        if not blk.isValid():
            return None

        # AST-Pfad über DocumentAnalyzer (exakt, auch > 120 Zeilen)
        if self.uses_native_spans and not self._analyzer.is_dirty:
            probe_pos = blk.position()
            for kind in ("raw_block", "frontmatter"):
                sp = self._analyzer.find_enclosing(probe_pos, kind)
                if sp is not None:
                    start_blk = doc.findBlock(sp.start)
                    end_pos = max(sp.start, sp.end - 1)
                    end_blk = doc.findBlock(end_pos)
                    if start_blk.isValid() and end_blk.isValid():
                        return (start_blk.blockNumber(), end_blk.blockNumber())
            return None

        # Legacy-Pfad über QTextBlock.userState()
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

        start_blk = prev if is_closing_raw else blk
        steps = 0
        while steps < 120:
            p = start_blk.previous()
            if not p.isValid() or p.userState() != _STATE_RAW:
                break
            start_blk = p
            steps += 1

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
                if b - a <= 200:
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
        self._invalidate_and_rehighlight()

    def apply_theme(self, theme: Theme):
        self.set_theme(theme)

    def refresh_font_scale(self):
        base_pt = self.document().defaultFont().pointSizeF()
        if base_pt > 0:
            self.base_font_size = int(round(base_pt))
        self._build_rules()
        self._invalidate_and_rehighlight()

    def set_base_font_size(self, size: int):
        self.base_font_size = max(8, size)
        self._build_rules()
        self._invalidate_and_rehighlight()

    def set_spellchecker(self, spellchecker):
        self.spellchecker = spellchecker
        self._invalidate_and_rehighlight()

    def set_spellcheck_enabled(self, enabled: bool):
        self.spellcheck_enabled = enabled
        self._invalidate_and_rehighlight()

    def set_default_language(self, lang: str):
        self.default_lang = lang or "de"
        self._invalidate_and_rehighlight()

    def set_show_special_spaces(self, enabled: bool):
        self.show_special_spaces = enabled
        self._build_rules()
        self._invalidate_and_rehighlight()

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

        # Standard-Inhaltsformate (gemeinsam für AST- und Regex-Pfad)
        heading_scales = {1: 1.45, 2: 1.25, 3: 1.12, 4: 1.06, 5: 1.03, 6: 1.00}
        self.heading_fmts = {
            lvl: self._fmt(color=t.heading_fg, bold=True, scale=scale)
            for lvl, scale in heading_scales.items()
        }
        self.strong_fmt = self._fmt(bold=True)
        self.emphasis_fmt = self._fmt(italic=True)
        self.mark_fmt = self._fmt(bg=t.highlight_bg)
        self.insert_fmt = self._fmt(color=t.insert_fg)
        self.delete_fmt = self._fmt(color=t.delete_fg, strikeout=True)
        self.sup_fmt = self._fmt(
            color=t.sup_sub_fg,
            valign=QTextCharFormat.VerticalAlignment.AlignSuperScript,
        )
        self.sub_fmt = self._fmt(
            color=t.sup_sub_fg,
            valign=QTextCharFormat.VerticalAlignment.AlignSubScript,
        )
        self.inline_code_fmt = self._fmt(color=t.code_fg, bg=t.code_bg)
        self.comment_fmt = self._fmt(color=t.comment_fg, italic=True)
        self.blockquote_fmt = self._fmt(color=_blend_color(t.text_fg, paper, 0.22), italic=True)
        self.frontmatter_active_fmt = self._fmt(color=t.comment_fg)
        self.frontmatter_quiet_fmt = self._fmt(
            color=_blend_color(t.comment_fg, paper, 0.35),
            scale=0.82,
            min_pt=7.5,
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

        # Bilder & Links
        self.img_alt_fmt = self._fmt(color=t.container_fg, italic=True)
        self.img_meta_active_fmt = self._fmt(color=t.marker_fg)
        self.img_meta_quiet_fmt = self._fmt(
            color=_blend_color(t.marker_fg, paper, 0.40),
            scale=0.65,
            min_pt=6.0,
        )
        self.link_text_fmt = self._fmt(color=t.footnote_fg)
        self.link_text_fmt.setFontUnderline(True)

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

        # Gestaffelte Überschriften (# bis ######) — Legacy-Fallback
        for level, h_fmt in self.heading_fmts.items():
            self.delimited_rules.append((
                QRegularExpression(rf"^(#{{{level}}}\s+)(.*)$"),
                h_fmt,
                [1],
                2,
            ))

        self.delimited_rules.append((
            QRegularExpression(r"(?<!\*)(\*)(?!\s)([^\*\n]+?)(?<!\s)(\*)(?!\*)"),
            self.strong_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(?<!_)(_)(?!\s)([^_\n]+?)(?<!\s)(_)(?!_)"),
            self.emphasis_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{=)(.*?)(=\})"),
            self.mark_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{\+)(.*?)(\+\})"),
            self.insert_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{-)(.*?)(-\})"),
            self.delete_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{\^|\^)([^\s\^}\n]+)(\^\}|\^)"),
            self.sup_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\{~|~)([^\s~}\n]+)(~\}|~)"),
            self.sub_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            QRegularExpression(r"(\${0,2}`)([^`]+)(`)"),
            self.inline_code_fmt,
            [1, 3],
            2,
        ))
        self.delimited_rules.append((
            self._re_comment,
            self.comment_fmt,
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
        if "sperren" in attr_text:
            return self.span_sperren_fmt
        if "versalien" in attr_text:
            return self.span_versalien_fmt
        if "kapitaelchen" in attr_text:
            return self.span_kap_fmt
        if "eng" in attr_text:
            return self.span_eng_fmt
        if "kein-umbruch" in attr_text:
            return self.span_nowrap_fmt
        return self.span_default_fmt

    def _span_format_for_class_list(self, classes_str: str) -> QTextCharFormat:
        tokens = {tok.lstrip(".") for tok in (classes_str or "").split() if tok.strip()}
        if "sperren" in tokens:
            return self.span_sperren_fmt
        if "versalien" in tokens:
            return self.span_versalien_fmt
        if "kapitaelchen" in tokens:
            return self.span_kap_fmt
        if "eng" in tokens:
            return self.span_eng_fmt
        if "kein-umbruch" in tokens:
            return self.span_nowrap_fmt
        return self.span_default_fmt

    def _merge_range_format(self, start: int, length: int, extra_fmt: QTextCharFormat) -> None:
        """Mischt ein Format in einen Zeilenbereich, ohne bestehende Attribute (z. B. Fett + Kursiv) zu löschen."""
        if length <= 0:
            return
        idx = start
        end = start + length
        while idx < end:
            base = self.format(idx)
            run_end = idx + 1
            while run_end < end and self.format(run_end) == base:
                run_end += 1
            merged = QTextCharFormat(base)
            merged.merge(extra_fmt)
            self.setFormat(idx, run_end - idx, merged)
            idx = run_end

    def _clip_to_block(self, start: int, end: int, blk_pos: int, blk_len: int) -> tuple[int, int]:
        """Projiziert Dokument-Offsets auf lokale Block-Indizes `[0..blk_len]`."""
        lo = max(0, start - blk_pos)
        hi = min(blk_len, end - blk_pos)
        if hi <= lo:
            return (0, 0)
        return (lo, hi - lo)

    # ------------------------------------------------------------------
    # Zeilenweise Hervorhebung (AST-gestützt mit Legacy-Fallback)
    # ------------------------------------------------------------------
    def highlightBlock(self, text: str):
        if self.uses_native_spans and not self._analyzer.is_dirty:
            self._highlight_block_from_spans(text)
        else:
            self._highlight_block_legacy(text)

    def _highlight_block_from_spans(self, text: str) -> None:
        blk = self.currentBlock()
        blk_pos = blk.position()
        blk_len = len(text)
        is_active = self._is_current_block_active()
        m_fmt = self.marker_fmt if is_active else self.quiet_marker_fmt

        if blk_len == 0:
            self.setCurrentBlockState(_STATE_NORMAL)
            return

        spans = self._analyzer.spans_in_range(blk_pos, blk_pos + blk_len)
        extra_spell_skips: list[tuple[int, int]] = []
        extra_lang_spans: list[tuple[int, int, str]] = []

        # 1. Vollzeilen-Sonderblöcke (Frontmatter, Raw-Block, Code-Block)
        for sp in spans:
            kind = sp.kind
            if kind == "frontmatter":
                self.setFormat(
                    0,
                    blk_len,
                    self.frontmatter_active_fmt if is_active else self.frontmatter_quiet_fmt,
                )
                self.setCurrentBlockState(_STATE_NORMAL)
                return

            if kind == "raw_block":
                self.setFormat(0, blk_len, self.raw_active_fmt if is_active else self.raw_quiet_fmt)
                self.setCurrentBlockState(_STATE_RAW)
                return

            if kind == "code_block":
                # Öffnungs-/Schließ-Fence bei quiet_mode beruhigen, Inhalt als Code formatieren
                in_open = sp.start <= blk_pos < sp.content_start
                in_close = sp.content_end <= blk_pos < sp.end
                if (in_open or in_close) and not is_active:
                    self.setFormat(0, blk_len, self.code_fence_quiet_fmt)
                else:
                    self.setFormat(0, blk_len, self.codeblock_fmt)
                self.setCurrentBlockState(_STATE_CODE)
                return

        self.setCurrentBlockState(_STATE_NORMAL)

        # 2. Block- und Inline-Spans in außen->innen-Reihenfolge anwenden
        for sp in spans:
            kind = sp.kind
            attrs = sp.attrs or {}

            if kind == "div":
                # Nur die äußeren Rahmenzeilen (::: klasse / {.cls} / :::) formatieren
                o_s, o_l = self._clip_to_block(sp.start, sp.content_start, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, self.div_active_fmt if is_active else self.div_quiet_fmt)
                    extra_spell_skips.append((o_s, o_s + o_l))
                c_s, c_l = self._clip_to_block(sp.content_end, sp.end, blk_pos, blk_len)
                if c_l > 0:
                    self.setFormat(c_s, c_l, self.div_active_fmt if is_active else self.div_quiet_fmt)
                    extra_spell_skips.append((c_s, c_s + c_l))
                continue

            if kind == "thematic_break":
                s_lo, s_len = self._clip_to_block(sp.start, sp.end, blk_pos, blk_len)
                if s_len > 0:
                    self.setFormat(s_lo, s_len, self.div_active_fmt if is_active else self.div_quiet_fmt)
                    extra_spell_skips.append((s_lo, s_lo + s_len))
                continue

            if kind == "blockquote":
                # Nur das führende '>' am Zeilenanfang als Marker behandeln
                stripped_offset = len(text) - len(text.lstrip(" "))
                if text[stripped_offset:].startswith(">"):
                    q_len = 2 if text[stripped_offset:].startswith("> ") else 1
                    self.setFormat(stripped_offset, q_len, m_fmt)
                    if stripped_offset + q_len < blk_len:
                        self._merge_range_format(
                            stripped_offset + q_len,
                            blk_len - (stripped_offset + q_len),
                            self.blockquote_fmt,
                        )
                continue

            if kind.startswith("heading_"):
                try:
                    lvl = int(kind.split("_", 1)[1])
                except ValueError:
                    lvl = 1
                h_fmt = self.heading_fmts.get(lvl, self.heading_fmts[1])
                # Bei Überschriften umfasst der Marker "# " (inkl. Leerzeichen nach '#')
                m_end = sp.content_start
                if m_end < blk_pos + blk_len:
                    rel_after_hash = m_end - blk_pos
                    if 0 <= rel_after_hash < blk_len and text[rel_after_hash] == " ":
                        m_end += 1
                o_s, o_l = self._clip_to_block(sp.start, m_end, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, m_fmt)
                c_s, c_l = self._clip_to_block(m_end, sp.content_end, blk_pos, blk_len)
                if c_l > 0:
                    self._merge_range_format(c_s, c_l, h_fmt)
                continue

            if kind == "footnote_def":
                o_s, o_l = self._clip_to_block(sp.start, sp.content_start, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, self.footnote_def_fmt)
                    extra_spell_skips.append((o_s, o_s + o_l))
                continue

            if kind == "footnote_ref":
                s_lo, s_len = self._clip_to_block(sp.start, sp.end, blk_pos, blk_len)
                if s_len > 0:
                    extra_spell_skips.append((s_lo, s_lo + s_len))
                    if is_active:
                        self.setFormat(s_lo, s_len, self.footnote_ref_active_fmt)
                    elif s_len >= 4 and text[s_lo : s_lo + 2] == "[^" and text[s_lo + s_len - 1] == "]":
                        self.setFormat(s_lo, 2, self.quiet_sup_marker_fmt)
                        self.setFormat(s_lo + 2, s_len - 3, self.footnote_ref_quiet_fmt)
                        self.setFormat(s_lo + s_len - 1, 1, self.quiet_sup_marker_fmt)
                    else:
                        self.setFormat(s_lo, s_len, self.footnote_ref_quiet_fmt)
                continue

            if kind == "image":
                meta_fmt = self.img_meta_active_fmt if is_active else self.img_meta_quiet_fmt
                o_s, o_l = self._clip_to_block(sp.start, sp.content_start, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, meta_fmt)
                    extra_spell_skips.append((o_s, o_s + o_l))
                c_s, c_l = self._clip_to_block(sp.content_start, sp.content_end, blk_pos, blk_len)
                if c_l > 0:
                    self._merge_range_format(c_s, c_l, self.img_alt_fmt)
                t_s, t_l = self._clip_to_block(sp.content_end, sp.end, blk_pos, blk_len)
                if t_l > 0:
                    self.setFormat(t_s, t_l, meta_fmt)
                    extra_spell_skips.append((t_s, t_s + t_l))
                continue

            if kind == "link":
                o_s, o_l = self._clip_to_block(sp.start, sp.content_start, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, m_fmt)
                c_s, c_l = self._clip_to_block(sp.content_start, sp.content_end, blk_pos, blk_len)
                if c_l > 0:
                    self._merge_range_format(c_s, c_l, self.link_text_fmt)
                t_s, t_l = self._clip_to_block(sp.content_end, sp.end, blk_pos, blk_len)
                if t_l > 0:
                    self.setFormat(t_s, t_l, self.img_meta_active_fmt if is_active else self.img_meta_quiet_fmt)
                    extra_spell_skips.append((t_s, t_s + t_l))
                continue

            if kind == "span":
                o_s, o_l = self._clip_to_block(sp.start, sp.content_start, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, m_fmt)
                    extra_spell_skips.append((o_s, o_s + o_l))
                c_s, c_l = self._clip_to_block(sp.content_start, sp.content_end, blk_pos, blk_len)
                if c_l > 0:
                    span_fmt = self._span_format_for_class_list(attrs.get("class", ""))
                    if span_fmt != self.span_default_fmt:
                        self._merge_range_format(c_s, c_l, span_fmt)
                    if attrs.get("lang"):
                        extra_lang_spans.append((c_s, c_s + c_l, attrs["lang"]))
                t_s, t_l = self._clip_to_block(sp.content_end, sp.end, blk_pos, blk_len)
                if t_l > 0:
                    self.setFormat(t_s, t_l, m_fmt)
                    extra_spell_skips.append((t_s, t_s + t_l))
                continue

            # Standard-Inline-Container mit exakten Marker-Grenzen
            inline_fmt_map = {
                "strong": (self.strong_fmt, m_fmt),
                "emphasis": (self.emphasis_fmt, m_fmt),
                "mark": (self.mark_fmt, m_fmt),
                "insert": (self.insert_fmt, m_fmt),
                "delete": (self.delete_fmt, m_fmt),
                "superscript": (self.sup_fmt, m_fmt if is_active else self.quiet_sup_marker_fmt),
                "subscript": (self.sub_fmt, m_fmt if is_active else self.quiet_sub_marker_fmt),
                "verbatim": (self.inline_code_fmt, m_fmt),
                "inline_math": (self.inline_code_fmt, m_fmt),
                "display_math": (self.inline_code_fmt, m_fmt),
                "raw_inline": (self.inline_code_fmt, m_fmt),
            }
            if kind in inline_fmt_map:
                content_fmt, cur_m_fmt = inline_fmt_map[kind]
                o_s, o_l = self._clip_to_block(sp.start, sp.content_start, blk_pos, blk_len)
                if o_l > 0:
                    self.setFormat(o_s, o_l, cur_m_fmt)
                c_s, c_l = self._clip_to_block(sp.content_start, sp.content_end, blk_pos, blk_len)
                if c_l > 0:
                    self._merge_range_format(c_s, c_l, content_fmt)
                t_s, t_l = self._clip_to_block(sp.content_end, sp.end, blk_pos, blk_len)
                if t_l > 0:
                    self.setFormat(t_s, t_l, cur_m_fmt)
                if kind in _SPELL_SKIP_KINDS:
                    s_lo, s_len = self._clip_to_block(sp.start, sp.end, blk_pos, blk_len)
                    if s_len > 0:
                        extra_spell_skips.append((s_lo, s_lo + s_len))

        # 3. Ergänzende Overlays, die jotdown nicht als eigene Container emittiert:
        #    Lektorats-Kommentare ({% ... %}), BibTeX-Zitate ([@key]), Layout-Befehle, Sonder-Leerzeichen
        self._apply_djot_overlays(text, is_active, m_fmt, extra_spell_skips)

        # 4. Rechtschreibprüfung mit spylls (unter Auslassung aller AST-Code-/Attribut-Bereiche)
        if self.spellcheck_enabled and self.spellchecker is not None:
            self._highlight_spelling(
                text,
                extra_skip_ranges=extra_spell_skips,
                extra_lang_spans=extra_lang_spans,
            )

    def _apply_djot_overlays(
        self,
        text: str,
        is_active: bool,
        m_fmt: QTextCharFormat,
        extra_spell_skips: list[tuple[int, int]],
    ) -> None:
        # Lektorats-Kommentare {% Notiz %}
        it = self._re_comment.globalMatch(text)
        while it.hasNext():
            m = it.next()
            self.setFormat(m.capturedStart(1), m.capturedLength(1), m_fmt)
            self.setFormat(m.capturedStart(2), m.capturedLength(2), self.comment_fmt)
            self.setFormat(m.capturedStart(3), m.capturedLength(3), m_fmt)
            extra_spell_skips.append((m.capturedStart(), m.capturedStart() + m.capturedLength()))

        # BibTeX-Zitate ([@key]) -> hochgestellt in inaktiven Zeilen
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
            extra_spell_skips.append((m.capturedStart(), m.capturedStart() + m.capturedLength()))

        # Layout-Befehle (\vfill, \hfill, \dotfill)
        it = self._re_layout_cmd.globalMatch(text)
        while it.hasNext():
            m = it.next()
            self.setFormat(
                m.capturedStart(),
                m.capturedLength(),
                self.div_active_fmt if is_active else self.div_quiet_fmt,
            )
            extra_spell_skips.append((m.capturedStart(), m.capturedStart() + m.capturedLength()))

        # Mikrotypografie: Feste (NBSP) und schmale Leerzeichen
        for regex, fmt in self.simple_rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self._merge_range_format(m.capturedStart(), m.capturedLength(), fmt)

    def _highlight_block_legacy(self, text: str) -> None:
        """Bewährter Zeilen-Regex-Pfad als 100 %-Fallback (ohne djot_core oder während Debounce)."""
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

        # 3. Begrenzte Standard-Regeln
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

        # 4. Feinsatz- & Attribut-Spans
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

        # 5. Bilder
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

        # 7. Inline-Fußnoten-Verweise ([^1])
        it = self._re_fn_ref.globalMatch(text)
        while it.hasNext():
            m = it.next()
            if is_active:
                self.setFormat(m.capturedStart(), m.capturedLength(), self.footnote_ref_active_fmt)
            else:
                self.setFormat(m.capturedStart(1), m.capturedLength(1), self.quiet_sup_marker_fmt)
                self.setFormat(m.capturedStart(2), m.capturedLength(2), self.footnote_ref_quiet_fmt)
                self.setFormat(m.capturedStart(3), m.capturedLength(3), self.quiet_sup_marker_fmt)

        # 8. BibTeX-Zitate, Layout-Befehle, Sonder-Leerzeichen
        self._apply_djot_overlays(text, is_active, m_fmt, [])

        # 9. Rechtschreibprüfung
        if self.spellcheck_enabled and self.spellchecker is not None:
            self._highlight_spelling(text)

    def _highlight_spelling(
        self,
        text: str,
        *,
        extra_skip_ranges: list[tuple[int, int]] | None = None,
        extra_lang_spans: list[tuple[int, int, str]] | None = None,
    ):
        skip_ranges = [(m.start(), m.end()) for m in _SKIP_SPAN_RE.finditer(text)]
        if extra_skip_ranges:
            skip_ranges.extend(extra_skip_ranges)

        lang_spans = [(m.start(1), m.end(1), m.group(2)) for m in _LANG_SPAN_RE.finditer(text)]
        if extra_lang_spans:
            lang_spans = list(extra_lang_spans) + lang_spans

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
