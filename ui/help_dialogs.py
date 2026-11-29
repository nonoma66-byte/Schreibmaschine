from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)


SYNTAX_HELP_HTML = """
<h3>Djot — Schnelle Spickzettel-Hilfe</h3>

<p><b>Zeichenformatierung &amp; Kürzel</b></p>
<ul>
  <li><code>*fett*</code> → <b>Strg+B</b> &nbsp;|&nbsp; <code>_kursiv_</code> → <b>Strg+I</b></li>
  <li><code>^hoch^</code> → <b>Strg+Alt+H</b> &nbsp;|&nbsp; <code>~tief~</code> → <b>Strg+Alt+T</b></li>
  <li><code>`Inline-Code`</code> &nbsp;|&nbsp; <code>$`E = mc^2`</code> (Formel) &nbsp;|&nbsp; <code>[Text]{lang=la}</code> (Sprach-Tag)</li>
  <li>Überschriften <code>#</code> bis <code>######</code> → <b>Strg+1</b> bis <b>Strg+6</b> (nochmal drücken entfernt sie)</li>
  <li>Fußnote <code>[^1]</code> → <b>Strg+Umschalt+F</b> &nbsp;|&nbsp; Glyphen (<code>ø, α, ∗, †</code>) → <b>Strg+G</b></li>
</ul>

<p><b>Blöcke &amp; Struktur</b></p>
<ul>
  <li><code>::: brief</code> … <code>:::</code> → Container für Briefe, Hinweise, Exkurse</li>
  <li><code>```python</code> … <code>```</code> → Mehrzeiliger Codeblock</li>
  <li><code>&gt; Zitat</code> → Zitatblock &nbsp;|&nbsp; <code>---</code> → Szenenwechsel / Trennlinie</li>
  <li><code>: Begriff</code> + eingerückte Zeile → Definitionsliste / Glossar</li>
</ul>

<p><b>Lektorat &amp; Redigieren</b></p>
<ul>
  <li><code>{+eingefügt+}</code> → <b>Strg+Umschalt+E</b></li>
  <li><code>{-gestrichen-}</code> → <b>Strg+Umschalt+X</b></li>
  <li><code>{=markiert=}</code> → <b>Strg+Umschalt+M</b></li>
  <li><code>{% Notiz %}</code> (unsichtbar im Export) → <b>Strg+Umschalt+N</b></li>
</ul>

<p><b>Ansicht, Suche &amp; Navigation</b></p>
<ul>
  <li><b>Strg+P</b>: Befehlspalette &nbsp;|&nbsp; <b>Strg+,</b>: Programmeinstellungen &nbsp;|&nbsp; <b>Strg+M</b>: Menüleiste</li>
  <li><b>F6</b>: Lineal &nbsp;|&nbsp; <b>F7</b>: Typenwerk &nbsp;|&nbsp; <b>F8</b>: Fokus &nbsp;|&nbsp; <b>F9</b>: Walze</li>
  <li><b>F10</b>: Projektbaum &nbsp;|&nbsp; <b>F11</b>: Rechtes Panel &nbsp;|&nbsp; <b>F12</b>: Lektorats-Tab</li>
  <li><b>Strg+F</b>: Suchen/Ersetzen &nbsp;|&nbsp; <b>Strg+Umschalt+H</b>: Projektsuche &nbsp;|&nbsp; <b>Strg+ / − / 0</b>: Zoom</li>
</ul>
"""


class SyntaxHelpDialog(QDialog):
    """Kompakte Djot-Syntax- und Shortcut-Referenz (F1)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Djot-Syntax & Tastenkürzel (F1)")
        self.resize(540, 440)

        layout = QVBoxLayout(self)
        browser = QTextBrowser()
        browser.setHtml(SYNTAX_HELP_HTML)
        browser.setStyleSheet("QTextBrowser { padding: 8px; }")
        layout.addWidget(browser, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)


class AboutDialog(QDialog):
    """„Über die App“-Dialog mit Entwickler-Nennung."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Über SchreibmaschinePY")
        self.setFixedWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title = QLabel("SchreibmaschinePY")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)

        desc = QLabel(
            "Ablenkungsarmer Djot-Editor und Buchprojekt-Werkstatt mit "
            "Schreibmaschinen-Optik, Typografie-Profilen und Export über "
            "Pandoc & Typst."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 12px;")
        layout.addWidget(desc)

        credits = QLabel(
            "<b>Entwicklung &amp; Konzeption:</b> Du &amp; Gemini<br>"
            "<b>Auszeichnungssprache:</b> Djot<br>"
            "<b>Satz &amp; Konvertierung:</b> Typst &amp; Pandoc"
        )
        credits.setTextFormat(Qt.TextFormat.RichText)
        credits.setStyleSheet("font-size: 12px;")
        layout.addWidget(credits)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_ok = QPushButton("OK")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)