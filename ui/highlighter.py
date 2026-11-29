from __future__ import annotations

import re

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from core.themes import BUILTIN_THEMES, Theme


_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ'-]{2,}")
_LANG_SPAN_RE = re.compile(r"\[([^\]]+)\]\{[^}]*\blang=([A-Za-z_-]+)[^}]*\}")
_SKIP_SPAN_RE = re.compile(r"(\{%.*?%\}|`[^`]+`|\[\^[^\]]+\]:?|\{[^}]*\})")


class DjotHighlighter(QSyntaxHighlighter):
    """Theme-fähiges Djot-Highlighting mit gestaffelten Überschriften, Lektorat, Mikrotypografie & spylls."""

    def __init__(
        self,
        document,
        theme: Theme | None = None,
        base_font_size: int = 12,
        spellchecker=None,
    ):
        super().__init__(document)
        self.theme: Theme = theme or BUILTIN_THEMES["papier"]
        self.base_font_size: int = base_font_size
        self.spellchecker = spellchecker
        self.spellcheck_enabled: bool = True
        self.default_lang: str = "de"
        self.show_special_spaces: bool = True

        self.simple_rules: list[tuple[QRegularExpression, QTextCharFormat]] = []
        self.delimited_rules: list[tuple[QRegularExpression, QTextCharFormat, list[int], int]] = []
        self.marker_fmt = QTextCharFormat()
        self.codeblock_fmt = QTextCharFormat()
        self.spell_fmt = QTextCharFormat()

        self._build_rules()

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

    def _fmt(
        self,
        color: str | None = None,
        bg: str | None = None,
        bold: bool = False,
        italic: bool = False,
        strikeout: bool = False,
        scale: float = 1.0,
    ) -> QTextCharFormat:
        fmt = QTextCharFormat()
        if color:
            fmt.setForeground(QColor(color))
        if bg:
            fmt.setBackground(QColor(bg))
        if bold:
            fmt.setFontWeight(QFont.Weight.Bold)
        if italic:
            fmt.setFontItalic(True)
        if strikeout:
            fmt.setFontStrikeOut(True)
        if scale != 1.0:
            fmt.setFontPointSize(max(8.0, self.base_font_size * scale))
        return fmt

    def _build_rules(self):
        t = self.theme
        self.marker_fmt = self._fmt(color=t.marker_fg)
        self.codeblock_fmt = self._fmt(color=t.code_fg, bg=t.code_bg)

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

        # Lektorat: Einfügen ({+neu+}) & Streichen ({-weg-}) – jetzt komplett aus dem Theme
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

        # Hoch- & Tiefstellung
        self.delimited_rules.append((
            QRegularExpression(r"(\{\^|\^|\{~|~)([^\s\^~}]+)(\^\}|\^|~\}|~)"),
            self._fmt(color=t.sup_sub_fg),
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

        # Fußnoten-Verweise [^name] und Definitionen [^name]:
        self.simple_rules.append((
            QRegularExpression(r"\[\^[^\]]+\]:?"),
            self._fmt(color=t.footnote_fg, bold=True),
        ))

        # Lektorats-Kommentare {% Notiz %}
        self.simple_rules.append((
            QRegularExpression(r"\{%.*?%\}"),
            self._fmt(color=t.comment_fg, italic=True),
        ))

        # Container-Grenzen (::: brief)
        self.simple_rules.append((
            QRegularExpression(r"^:{3,}.*$"),
            self._fmt(color=t.container_fg, bold=True),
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

    def highlightBlock(self, text: str):
        in_code = self.previousBlockState() == 1
        stripped = text.lstrip()

        if stripped.startswith("```"):
            self.setFormat(0, len(text), self.codeblock_fmt)
            self.setCurrentBlockState(0 if in_code else 1)
            return

        if in_code:
            self.setFormat(0, len(text), self.codeblock_fmt)
            self.setCurrentBlockState(1)
            return

        self.setCurrentBlockState(0)

        for regex, content_fmt, marker_groups, content_group in self.delimited_rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                m = it.next()
                for grp in marker_groups:
                    self.setFormat(m.capturedStart(grp), m.capturedLength(grp), self.marker_fmt)
                self.setFormat(m.capturedStart(content_group), m.capturedLength(content_group), content_fmt)

        for regex, fmt in self.simple_rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)

        # Rechtschreibprüfung mit spylls
        if self.spellcheck_enabled and self.spellchecker is not None:
            self._highlight_spelling(text)

    def _highlight_spelling(self, text: str):
        # Ausgeschlossene Bereiche (Kommentare, Inline-Code, Attribute) merken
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