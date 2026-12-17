from __future__ import annotations

import configparser
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from core.settings import get_app_base_dir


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


def _read_app_version() -> str:
    """Liest die Projektversion defensiv aus `snap_config.ini` (Nuitka-sicher)."""
    for base in (get_app_base_dir(), Path(__file__).resolve().parent.parent):
        ini = base / "snap_config.ini"
        if ini.is_file():
            try:
                cp = configparser.ConfigParser()
                cp.read(ini, encoding="utf-8")
                ver = (
                    cp.get("Projekt", "version", fallback="").strip()
                    or cp.get("Settings", "version", fallback="").strip()
                )
                if ver:
                    return ver
            except Exception:
                pass
    return ""


def _build_gemini_medallion(size: int = 96) -> QPixmap:
    """Zeichnet ein rundes Sternbild-Gemini-Medaillon (Zwillinge: Castor & Pollux) per QPainter."""
    scale = 2  # HiDPI-Supersampling für gestochen scharfe Linien & Sterne
    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margin = 3.0 * scale
    circle = QRectF(margin, margin, px - 2 * margin, px - 2 * margin)

    # Nachthimmel-Verlauf im Kreis
    clip = QPainterPath()
    clip.addEllipse(circle)
    p.save()
    p.setClipPath(clip)

    grad = QRadialGradient(QPointF(px * 0.42, px * 0.32), px * 0.65)
    grad.setColorAt(0.0, QColor("#223A6B"))
    grad.setColorAt(0.55, QColor("#121E3D"))
    grad.setColorAt(1.0, QColor("#090F22"))
    p.fillRect(circle, QBrush(grad))

    # Feine Hintergrund-Sterne
    bg_stars = [
        (0.18, 0.24, 1.0), (0.82, 0.20, 1.1), (0.14, 0.56, 0.9),
        (0.86, 0.62, 1.0), (0.50, 0.14, 0.9), (0.48, 0.84, 0.8),
        (0.24, 0.82, 1.0), (0.78, 0.84, 0.9), (0.52, 0.46, 0.8),
    ]
    p.setPen(Qt.PenStyle.NoPen)
    for sx, sy, sr in bg_stars:
        p.setBrush(QColor(215, 228, 255, 130))
        p.drawEllipse(QPointF(px * sx, px * sy), sr * scale, sr * scale)

    # Sternbild Zwillinge (Castor & Pollux oben, verbundene Zwillingsfiguren nach unten)
    stars: dict[str, tuple[float, float, float, bool]] = {
        "castor":  (0.36, 0.24, 3.3, True),   # α Gem
        "pollux":  (0.64, 0.28, 3.7, True),   # β Gem (hellster Stern)
        "mebsuta": (0.29, 0.46, 2.0, False),  # ε Gem
        "wasat":   (0.55, 0.50, 2.1, False),  # δ Gem
        "mekbuda": (0.68, 0.56, 2.0, False),  # ζ Gem
        "tejat":   (0.26, 0.72, 2.2, False),  # μ Gem
        "propus":  (0.38, 0.75, 1.8, False),  # η Gem
        "alhena":  (0.60, 0.78, 2.8, False),  # γ Gem
        "kappa":   (0.75, 0.42, 1.6, False),  # κ Gem
    }
    edges = [
        ("castor", "pollux"),
        ("castor", "mebsuta"),
        ("mebsuta", "tejat"),
        ("mebsuta", "propus"),
        ("mebsuta", "wasat"),
        ("pollux", "wasat"),
        ("pollux", "kappa"),
        ("wasat", "mekbuda"),
        ("mekbuda", "alhena"),
    ]

    # Zarte gold-blaue Verbindungslinien
    line_pen = QPen(QColor(225, 200, 130, 155), 1.35 * scale)
    line_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(line_pen)
    for a, b in edges:
        ax, ay, _, _ = stars[a]
        bx, by, _, _ = stars[b]
        p.drawLine(QPointF(px * ax, px * ay), QPointF(px * bx, px * by))

    # Sterne mit sanftem Lichthof zeichnen
    for name, (sx, sy, rad, is_twin_head) in stars.items():
        pt = QPointF(px * sx, px * sy)
        halo_r = rad * (3.0 if is_twin_head else 2.2) * scale
        halo = QRadialGradient(pt, halo_r)
        if name == "pollux":
            halo.setColorAt(0.0, QColor(255, 232, 165, 235))
            halo.setColorAt(0.45, QColor(255, 210, 115, 95))
        else:
            halo.setColorAt(0.0, QColor(235, 245, 255, 235))
            halo.setColorAt(0.45, QColor(150, 195, 255, 90))
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(pt, halo_r, halo_r)

        p.setBrush(QColor("#FFF8E1") if is_twin_head else QColor("#EEF4FF"))
        p.drawEllipse(pt, rad * 0.85 * scale, rad * 0.85 * scale)

        # Feiner 4-strahlige Sternfunken für Castor & Pollux
        if is_twin_head:
            sp_pen = QPen(QColor(255, 246, 215, 210), 1.0 * scale)
            p.setPen(sp_pen)
            arm = rad * 2.3 * scale
            p.drawLine(QPointF(pt.x() - arm, pt.y()), QPointF(pt.x() + arm, pt.y()))
            p.drawLine(QPointF(pt.x(), pt.y() - arm), QPointF(pt.x(), pt.y() + arm))

    p.restore()

    # Edler Messing-/Goldring
    ring_pen = QPen(QColor("#C9A24B"), 2.4 * scale)
    p.setPen(ring_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(circle)
    p.end()

    pm.setDevicePixelRatio(scale)
    return pm


def _build_human_avatar_medallion(size: int = 96) -> QPixmap:
    """Lädt den lokalen GitHub-Avatar offline aus `assets/about_avatar_human.png` als rundes Medaillon."""
    scale = 2
    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)

    avatar_path: Path | None = None
    for base in (get_app_base_dir(), Path(__file__).resolve().parent.parent):
        cand = base / "assets" / "about_avatar_human.png"
        if cand.is_file():
            avatar_path = cand
            break

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    margin = 3.0 * scale
    circle = QRectF(margin, margin, px - 2 * margin, px - 2 * margin)

    clip = QPainterPath()
    clip.addEllipse(circle)
    p.save()
    p.setClipPath(clip)

    loaded = QPixmap(str(avatar_path)) if avatar_path is not None else QPixmap()
    if not loaded.isNull():
        # Leicht einzoomen (1.06x), damit eventuelle runde Bild-Ecken komplett sauber im Kreis liegen
        inner_size = int(circle.width() * 1.08)
        scaled = loaded.scaled(
            inner_size,
            inner_size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        dx = circle.center().x() - scaled.width() / 2.0
        dy = circle.center().y() - scaled.height() / 2.0
        p.drawPixmap(QPointF(dx, dy), scaled)
    else:
        grad = QRadialGradient(QPointF(px * 0.4, px * 0.35), px * 0.65)
        grad.setColorAt(0.0, QColor("#3A4B63"))
        grad.setColorAt(1.0, QColor("#1D2736"))
        p.fillRect(circle, QBrush(grad))
        f = QFont("Georgia", 26 * scale, QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#F2E6C9"))
        p.drawText(circle, Qt.AlignmentFlag.AlignCenter, "H")

    p.restore()

    ring_pen = QPen(QColor("#C9A24B"), 2.4 * scale)
    p.setPen(ring_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(circle)
    p.end()

    pm.setDevicePixelRatio(scale)
    return pm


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
    """„Über SchreibmaschinePY“-Dialog mit Sternbild Gemini, GitHub-Avatar & Leitspruch."""

    MOTTO = "„Developed by Gemini and a Human“"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Über SchreibmaschinePY")
        self.setFixedWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        # Titel & Version
        ver = _read_app_version()
        title_txt = f"SchreibmaschinePY" + (f"  <span style='font-size:12px; font-weight:normal; opacity:0.75;'>v{ver}</span>" if ver else "")
        title = QLabel(title_txt)
        title.setTextFormat(Qt.TextFormat.RichText)
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        layout.addWidget(title)

        # Dual-Medaillon: Sternbild Gemini  ✦  GitHub-Avatar Human (sauberes 2-Zeilen-Grid)
        duo_grid = QGridLayout()
        duo_grid.setContentsMargins(6, 6, 6, 6)
        duo_grid.setHorizontalSpacing(22)
        duo_grid.setVerticalSpacing(6)
        duo_grid.setColumnStretch(0, 1)
        duo_grid.setColumnStretch(4, 1)

        lbl_gemini_icon = QLabel()
        lbl_gemini_icon.setFixedSize(96, 96)
        lbl_gemini_icon.setPixmap(_build_gemini_medallion(96))
        lbl_gemini_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_amp = QLabel("✦")
        lbl_amp.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_amp.setStyleSheet("font-size: 22px; color: #C9A24B;")

        lbl_human_icon = QLabel()
        lbl_human_icon.setFixedSize(96, 96)
        lbl_human_icon.setPixmap(_build_human_avatar_medallion(96))
        lbl_human_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_gemini_name = QLabel(
            "<b>Gemini</b><br><span style='font-size:11px; opacity:0.8;'>KI-Co-Pilot</span>"
        )
        lbl_gemini_name.setTextFormat(Qt.TextFormat.RichText)
        lbl_gemini_name.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        lbl_human_name = QLabel(
            "<b>Human</b><br><span style='font-size:11px; opacity:0.8;'>nonoma66-byte</span>"
        )
        lbl_human_name.setTextFormat(Qt.TextFormat.RichText)
        lbl_human_name.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        duo_grid.addWidget(lbl_gemini_icon, 0, 1, alignment=Qt.AlignmentFlag.AlignCenter)
        duo_grid.addWidget(lbl_amp, 0, 2, alignment=Qt.AlignmentFlag.AlignCenter)
        duo_grid.addWidget(lbl_human_icon, 0, 3, alignment=Qt.AlignmentFlag.AlignCenter)
        duo_grid.addWidget(lbl_gemini_name, 1, 1, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        duo_grid.addWidget(lbl_human_name, 1, 3, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        duo_grid.setRowMinimumHeight(0, 100)
        duo_grid.setRowMinimumHeight(1, 36)
        layout.addLayout(duo_grid)

        # Leitspruch
        motto = QLabel(self.MOTTO)
        motto.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        motto.setStyleSheet(
            "font-family: Georgia, serif; font-size: 14px; font-style: italic; "
            "color: #B08A32; padding: 2px 0 6px 0;"
        )
        layout.addWidget(motto)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(sep)

        desc = QLabel(
            "Ablenkungsarmer Djot-Editor und modulare Buch-, Schreib- und Briefwerkstatt "
            "mit Schreibmaschinen-Atmosphäre, Typografie-Profilen, Offline-Diktat, lokalem "
            "Text-Analyse-Paket (text_core) und professionellem Satz über Pandoc & Typst."
        )
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        desc.setStyleSheet("font-size: 12px;")
        layout.addWidget(desc)

        credits = QLabel(
            "<b>Auszeichnung:</b> Djot &nbsp;·&nbsp; <b>Satz:</b> Typst &amp; Pandoc &nbsp;·&nbsp; "
            "<b>Lizenz:</b> MIT<br>"
            "<b>Projekt:</b> <a href='https://github.com/nonoma66-byte/Schreibmaschine'>"
            "github.com/nonoma66-byte/Schreibmaschine</a>"
        )
        credits.setTextFormat(Qt.TextFormat.RichText)
        credits.setWordWrap(True)
        credits.setOpenExternalLinks(True)
        credits.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        credits.setStyleSheet("font-size: 11.5px; padding-top: 2px;")
        layout.addWidget(credits)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_ok = QPushButton("OK")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)
