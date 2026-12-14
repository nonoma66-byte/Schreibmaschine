from __future__ import annotations

import math
import os
import random
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QTransform,
)

TILE_SIZE = 256
APP_ROOT = Path(__file__).resolve().parent
PAPER_DIR = APP_ROOT / "assets" / "textures" / "paper"
DESK_DIR = APP_ROOT / "assets" / "textures" / "desk"
DECO_DIR = APP_ROOT / "assets" / "deco"


def _smoothstep(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _make_periodic_grid(grid_size: int, seed: int) -> list[list[float]]:
    rng = random.Random(seed)
    return [[rng.random() for _ in range(grid_size)] for _ in range(grid_size)]


def _sample_periodic(grid: list[list[float]], x: int, y: int, tile: int = TILE_SIZE) -> float:
    """Bilineares, mathematisch nahtloses Torus-Sampling auf einem periodischen Gitter."""
    g = len(grid)
    fx = ((x % tile) / float(tile)) * g
    fy = ((y % tile) / float(tile)) * g
    x0 = int(math.floor(fx)) % g
    y0 = int(math.floor(fy)) % g
    x1 = (x0 + 1) % g
    y1 = (y0 + 1) % g
    tx = _smoothstep(fx - math.floor(fx))
    ty = _smoothstep(fy - math.floor(fy))

    v00 = grid[y0][x0]
    v10 = grid[y0][x1]
    v01 = grid[y1][x0]
    v11 = grid[y1][x1]

    top = v00 + (v10 - v00) * tx
    bot = v01 + (v11 - v01) * tx
    return top + (bot - top) * ty


def _fbm_field(octaves: list[tuple[int, float, int]], tile: int = TILE_SIZE) -> list[float]:
    """Erzeugt ein periodisches 2D-Rauschfeld in [0.0, 1.0] über mehrere Oktaven."""
    grids = [(_make_periodic_grid(gs, sd), w) for gs, w, sd in octaves]
    total_w = sum(w for _, w in grids) or 1.0
    out = [0.0] * (tile * tile)
    for y in range(tile):
        row_off = y * tile
        for x in range(tile):
            acc = 0.0
            for grid, w in grids:
                acc += _sample_periodic(grid, x, y, tile) * w
            out[row_off + x] = acc / total_w
    return out


def _save_rgba_tile(path: Path, buf: bytearray, size: int = TILE_SIZE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(bytes(buf), size, size, size * 4, QImage.Format.Format_RGBA8888)
    ok = img.save(str(path), "PNG")
    if not ok:
        raise RuntimeError(f"Konnte Textur nicht speichern: {path}")
    return path


def _set_pixel_blend(buf: bytearray, x: int, y: int, gray: int, alpha: int, size: int = TILE_SIZE) -> None:
    px = x % size
    py = y % size
    idx = (py * size + px) * 4
    old_a = buf[idx + 3]
    if alpha >= old_a:
        buf[idx] = gray
        buf[idx + 1] = gray
        buf[idx + 2] = gray
        buf[idx + 3] = min(255, alpha)


def make_paper_buetten(out_dir: Path = PAPER_DIR) -> Path:
    """Feines Bütten-/Archivpapier mit dezentem Korn und zarten eingestreuten Fasern (6–11 % Alpha)."""
    field = _fbm_field([(16, 0.45, 101), (64, 0.35, 102), (128, 0.20, 103)])
    rng = random.Random(104)
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)

    for i, v in enumerate(field):
        centered = (v - 0.5) * 2.0  # -1..1
        gray = 235 if centered >= 0 else 42
        alpha = int(min(28, max(0, abs(centered) * 24 + rng.randint(0, 4))))
        off = i * 4
        buf[off] = gray
        buf[off + 1] = gray
        buf[off + 2] = gray
        buf[off + 3] = alpha

    # 55 zarte, nahtlos umgebrochene Papierfasern
    for _ in range(55):
        fx = rng.uniform(0, TILE_SIZE)
        fy = rng.uniform(0, TILE_SIZE)
        angle = rng.uniform(0, math.tau)
        length = rng.randint(10, 26)
        curve = rng.uniform(-0.04, 0.04)
        gray = 60 if rng.random() < 0.65 else 240
        alpha = rng.randint(14, 24)
        for step in range(length):
            a = angle + curve * step
            fx += math.cos(a)
            fy += math.sin(a)
            _set_pixel_blend(buf, int(round(fx)), int(round(fy)), gray, alpha)

    return _save_rgba_tile(out_dir / "paper_buetten.png", buf)


def make_paper_pergament(out_dir: Path = PAPER_DIR) -> Path:
    """Weich wolkiges Pergamentkorn (7–13 % Alpha)."""
    field = _fbm_field([(8, 0.55, 201), (24, 0.30, 202), (96, 0.15, 203)])
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for i, v in enumerate(field):
        centered = (v - 0.5) * 2.0
        gray = 240 if centered >= 0 else 48
        alpha = int(min(33, max(0, abs(centered) * 32)))
        off = i * 4
        buf[off] = gray
        buf[off + 1] = gray
        buf[off + 2] = gray
        buf[off + 3] = alpha
    return _save_rgba_tile(out_dir / "paper_pergament.png", buf)


def make_paper_akte(out_dir: Path = PAPER_DIR) -> Path:
    """Raues Akten-/Recyclingpapier mit feinem Korn und zarten Sprenkeln (7–14 % Alpha)."""
    field = _fbm_field([(32, 0.35, 301), (128, 0.65, 302)])
    rng = random.Random(303)
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for i, v in enumerate(field):
        centered = (v - 0.5) * 2.0
        gray = 230 if centered >= 0 else 36
        alpha = int(min(34, max(0, abs(centered) * 28 + rng.randint(0, 5))))
        off = i * 4
        buf[off] = gray
        buf[off + 1] = gray
        buf[off + 2] = gray
        buf[off + 3] = alpha

    # Kleine Aktenpapier-Sprenkel
    for _ in range(180):
        sx = rng.randint(0, TILE_SIZE - 1)
        sy = rng.randint(0, TILE_SIZE - 1)
        _set_pixel_blend(buf, sx, sy, 32, rng.randint(20, 35))

    return _save_rgba_tile(out_dir / "paper_akte.png", buf)


def make_paper_techgrid(out_dir: Path = PAPER_DIR) -> Path:
    """Hauchfeines technisches Koordinatenraster für Sci-Fi / Notizen (6–11 % Alpha)."""
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for y in range(TILE_SIZE):
        for x in range(TILE_SIZE):
            off = (y * TILE_SIZE + x) * 4
            on_major = (x % 32 == 0) or (y % 32 == 0)
            on_minor = (x % 8 == 0) or (y % 8 == 0)
            if (x % 32 == 0) and (y % 32 == 0):
                gray, alpha = 210, 28
            elif on_major:
                gray, alpha = 195, 19
            elif on_minor:
                gray, alpha = 175, 9
            else:
                gray, alpha = 0, 0
            buf[off] = gray
            buf[off + 1] = gray
            buf[off + 2] = gray
            buf[off + 3] = alpha
    return _save_rgba_tile(out_dir / "paper_techgrid.png", buf)


def make_desk_filz(out_dir: Path = DESK_DIR) -> Path:
    """Gewebter Archiv-Filz mit feiner Textilstruktur (7–13 % Alpha)."""
    field = _fbm_field([(16, 0.45, 401), (64, 0.55, 402)])
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for y in range(TILE_SIZE):
        for x in range(TILE_SIZE):
            i = y * TILE_SIZE + x
            weave = 0.5 + 0.5 * math.sin(x * math.tau / 4.0) * math.cos(y * math.tau / 4.0)
            v = 0.68 * field[i] + 0.32 * weave
            centered = (v - 0.5) * 2.0
            gray = 235 if centered >= 0 else 24
            alpha = int(min(33, max(0, abs(centered) * 30)))
            off = i * 4
            buf[off] = gray
            buf[off + 1] = gray
            buf[off + 2] = gray
            buf[off + 3] = alpha
    return _save_rgba_tile(out_dir / "desk_filz.png", buf)


def make_desk_holz(out_dir: Path = DESK_DIR) -> Path:
    """Nahtlose dunkle Werkbank-/Holzmaserung (8–14 % Alpha)."""
    warp = _fbm_field([(8, 0.65, 501), (32, 0.35, 502)])
    fine = _fbm_field([(64, 1.0, 503)])
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for y in range(TILE_SIZE):
        for x in range(TILE_SIZE):
            i = y * TILE_SIZE + x
            # Periodische waagerechte Maserung entlang y mit sanfter Welle
            ring = math.sin((y / float(TILE_SIZE)) * math.tau * 10.0 + warp[i] * 5.2)
            grain = 0.5 + 0.5 * ring
            v = 0.78 * grain + 0.22 * fine[i]
            centered = (v - 0.5) * 2.0
            gray = 225 if centered >= 0 else 20
            alpha = int(min(36, max(0, abs(centered) * 34)))
            off = i * 4
            buf[off] = gray
            buf[off + 1] = gray
            buf[off + 2] = gray
            buf[off + 3] = alpha
    return _save_rgba_tile(out_dir / "desk_holz.png", buf)


def make_desk_schiefer(out_dir: Path = DESK_DIR) -> Path:
    """Feine Beton-/Schiefer-Oberfläche (7–13 % Alpha)."""
    field = _fbm_field([(8, 0.40, 601), (32, 0.35, 602), (128, 0.25, 603)])
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for i, v in enumerate(field):
        # Leichte mineralische Kantenbetonung
        ridged = 1.0 - abs(v * 2.0 - 1.0)
        centered = (0.55 * (v - 0.5) * 2.0) + (0.45 * (ridged - 0.5) * 2.0)
        gray = 230 if centered >= 0 else 18
        alpha = int(min(34, max(0, abs(centered) * 32)))
        off = i * 4
        buf[off] = gray
        buf[off + 1] = gray
        buf[off + 2] = gray
        buf[off + 3] = alpha
    return _save_rgba_tile(out_dir / "desk_schiefer.png", buf)


def make_desk_carbon(out_dir: Path = DESK_DIR) -> Path:
    """Nahtloses diagonales Carbon-Köpergewebe (8–14 % Alpha)."""
    buf = bytearray(TILE_SIZE * TILE_SIZE * 4)
    for y in range(TILE_SIZE):
        for x in range(TILE_SIZE):
            off = (y * TILE_SIZE + x) * 4
            phase = (x + y) % 8
            sub = (x - y) % 8
            if phase < 4:
                shade = 1.0 - abs(phase - 1.5) / 2.5
                gray = 220
                alpha = int(16 + shade * 16)
            else:
                shade = 1.0 - abs(sub - 3.5) / 4.0
                gray = 24
                alpha = int(14 + shade * 16)
            buf[off] = gray
            buf[off + 1] = gray
            buf[off + 2] = gray
            buf[off + 3] = min(36, alpha)
    return _save_rgba_tile(out_dir / "desk_carbon.png", buf)


def _ensure_gui_app() -> None:
    if QGuiApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication

            QApplication([])
        except Exception:
            QGuiApplication([])


def _save_corner_quad(
    base_tl: QImage,
    deco_dir: Path,
    prefix: str,
    *,
    overwrite_existing: bool = False,
) -> list[Path]:
    """Speichert eine 256×256 Oben-Links-Ecke sowie die exakt gespiegelten Varianten tr/bl/br."""
    deco_dir.mkdir(parents=True, exist_ok=True)
    variants = (
        ("tl", base_tl),
        ("tr", base_tl.transformed(QTransform().scale(-1.0, 1.0))),
        ("bl", base_tl.transformed(QTransform().scale(1.0, -1.0))),
        ("br", base_tl.transformed(QTransform().scale(-1.0, -1.0))),
    )
    saved: list[Path] = []
    for suffix, img in variants:
        target = deco_dir / f"deco_{prefix}_{suffix}.png"
        if target.exists() and not overwrite_existing:
            saved.append(target)
            continue
        if not img.save(str(target), "PNG"):
            raise RuntimeError(f"Konnte Eckendeko nicht speichern: {target}")
        saved.append(target)
    return saved


def _make_corner_historiker() -> QImage:
    """Klassische Messing-Buchecke mit doppelter Zierlinie & Eckrosette (256×256 RGBA, oben links)."""
    img = QImage(TILE_SIZE, TILE_SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Weicher Schlagschatten unter der Messing-Ecke
    plate = QPainterPath()
    plate.moveTo(14.0, 14.0)
    plate.lineTo(188.0, 14.0)
    plate.lineTo(164.0, 34.0)
    plate.lineTo(54.0, 34.0)
    plate.quadTo(34.0, 34.0, 34.0, 54.0)
    plate.lineTo(34.0, 164.0)
    plate.lineTo(14.0, 188.0)
    plate.closeSubpath()

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(10, 8, 5, 70))
    p.drawPath(plate.translated(4.0, 5.0))

    # Antik-Messing-Füllung
    grad = QLinearGradient(14.0, 14.0, 175.0, 175.0)
    grad.setColorAt(0.0, QColor("#E4C47C"))
    grad.setColorAt(0.45, QColor("#B98E42"))
    grad.setColorAt(1.0, QColor("#7B5A23"))
    p.setBrush(QBrush(grad))
    p.setPen(QPen(QColor("#4F3712"), 2.0))
    p.drawPath(plate)

    # Feine innere Doppellinie (Buchbinder-Filigran)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#F7E4B0"), 1.5))
    p.drawLine(QPointF(24.0, 24.0), QPointF(170.0, 24.0))
    p.drawLine(QPointF(24.0, 24.0), QPointF(24.0, 170.0))

    # Zarte ornamentale Ecklinie + Rosette
    p.setPen(QPen(QColor(218, 182, 108, 175), 1.6))
    p.drawLine(QPointF(46.0, 46.0), QPointF(132.0, 46.0))
    p.drawLine(QPointF(46.0, 46.0), QPointF(46.0, 132.0))

    rosette = QPointF(30.0, 30.0)
    p.setBrush(QBrush(QColor("#F3D998")))
    p.setPen(QPen(QColor("#5C4015"), 1.6))
    p.drawEllipse(rosette, 7.0, 7.0)
    p.setBrush(QBrush(QColor("#7B2428")))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(rosette, 2.8, 2.8)

    # Kleine Messing-Endpunkte
    p.setBrush(QBrush(QColor("#DFBA6C")))
    p.setPen(QPen(QColor("#5C4015"), 1.2))
    p.drawEllipse(QPointF(136.0, 46.0), 3.6, 3.6)
    p.drawEllipse(QPointF(46.0, 136.0), 3.6, 3.6)

    p.end()
    return img


def _make_corner_steampunk() -> QImage:
    """Genietete Messing-Eckplatte mit ineinandergreifendem Zahnrad (256×256 RGBA, oben links)."""
    img = QImage(TILE_SIZE, TILE_SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    def _gear_path(cx: float, cy: float, r_outer: float, r_inner: float, teeth: int) -> QPainterPath:
        gp = QPainterPath()
        for i in range(teeth):
            a0 = (i / teeth) * math.tau
            a1 = ((i + 0.30) / teeth) * math.tau
            a2 = ((i + 0.50) / teeth) * math.tau
            a3 = ((i + 0.80) / teeth) * math.tau
            pts = [
                QPointF(cx + math.cos(a0) * r_inner, cy + math.sin(a0) * r_inner),
                QPointF(cx + math.cos(a1) * r_outer, cy + math.sin(a1) * r_outer),
                QPointF(cx + math.cos(a2) * r_outer, cy + math.sin(a2) * r_outer),
                QPointF(cx + math.cos(a3) * r_inner, cy + math.sin(a3) * r_inner),
            ]
            if i == 0:
                gp.moveTo(pts[0])
            else:
                gp.lineTo(pts[0])
            for pt in pts[1:]:
                gp.lineTo(pt)
        gp.closeSubpath()
        return gp

    # 1. Zahnrad im Hintergrund
    gear1 = _gear_path(78.0, 78.0, 56.0, 45.0, 12)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 78))
    p.drawPath(gear1.translated(4.0, 5.0))

    g_grad = QRadialGradient(QPointF(68.0, 68.0), 60.0)
    g_grad.setColorAt(0.0, QColor("#E4BD6C"))
    g_grad.setColorAt(0.7, QColor("#A67C35"))
    g_grad.setColorAt(1.0, QColor("#674A1C"))
    p.setBrush(QBrush(g_grad))
    p.setPen(QPen(QColor("#3C290D"), 2.0))
    p.drawPath(gear1)

    # Achsloch & Speichen-Andeutung
    p.setBrush(QBrush(QColor(24, 22, 18, 170)))
    p.setPen(QPen(QColor("#D8B05E"), 2.0))
    p.drawEllipse(QPointF(78.0, 78.0), 15.0, 15.0)

    # 2. Zweites kleines Kupfer-Zahnrad
    gear2 = _gear_path(142.0, 44.0, 28.0, 21.0, 9)
    p.setBrush(QBrush(QColor("#B4693E")))
    p.setPen(QPen(QColor("#492512"), 1.6))
    p.drawPath(gear2)
    p.setBrush(QBrush(QColor("#E3C27A")))
    p.drawEllipse(QPointF(142.0, 44.0), 6.0, 6.0)

    # 3. Genietete Messing-Winkelschiene davor
    bracket = QPainterPath()
    bracket.moveTo(12.0, 12.0)
    bracket.lineTo(176.0, 12.0)
    bracket.lineTo(164.0, 32.0)
    bracket.lineTo(44.0, 32.0)
    bracket.lineTo(32.0, 44.0)
    bracket.lineTo(32.0, 164.0)
    bracket.lineTo(12.0, 176.0)
    bracket.closeSubpath()

    b_grad = QLinearGradient(12.0, 12.0, 160.0, 160.0)
    b_grad.setColorAt(0.0, QColor("#EBD08A"))
    b_grad.setColorAt(0.55, QColor("#B68A3E"))
    b_grad.setColorAt(1.0, QColor("#73521E"))
    p.setBrush(QBrush(b_grad))
    p.setPen(QPen(QColor("#3E2B0D"), 2.0))
    p.drawPath(bracket)

    # Nieten auf der Schiene
    for rx, ry in ((24.0, 24.0), (88.0, 22.0), (146.0, 22.0), (22.0, 88.0), (22.0, 146.0)):
        p.setPen(QPen(QColor("#3E2B0D"), 1.2))
        p.setBrush(QBrush(QColor("#F6DF9F")))
        p.drawEllipse(QPointF(rx, ry), 4.0, 4.0)

    p.end()
    return img


def _make_corner_scifi() -> QImage:
    """Cyan-HUD-Eckmodul mit Doppelkontur, Ticks und Status-Punkt (256×256 RGBA, oben links)."""
    img = QImage(TILE_SIZE, TILE_SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    cyan = QColor("#3CE4FF")
    cyan_dim = QColor(60, 228, 255, 95)
    cyan_glow = QColor(60, 228, 255, 42)
    panel = QColor(14, 38, 56, 155)

    # Halbtransparentes HUD-Eckfeld
    hud_box = QPainterPath()
    hud_box.moveTo(14.0, 14.0)
    hud_box.lineTo(180.0, 14.0)
    hud_box.lineTo(162.0, 32.0)
    hud_box.lineTo(50.0, 32.0)
    hud_box.lineTo(32.0, 50.0)
    hud_box.lineTo(32.0, 162.0)
    hud_box.lineTo(14.0, 180.0)
    hud_box.closeSubpath()

    p.setPen(QPen(cyan_glow, 7.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(hud_box)

    p.setBrush(QBrush(panel))
    p.setPen(QPen(cyan, 2.0))
    p.drawPath(hud_box)

    # Innere Ziel-Klammern & feine Skalen-Ticks
    p.setPen(QPen(cyan_dim, 1.4))
    p.drawLine(QPointF(52.0, 44.0), QPointF(144.0, 44.0))
    p.drawLine(QPointF(44.0, 52.0), QPointF(44.0, 144.0))
    for step in range(60, 145, 16):
        p.drawLine(QPointF(float(step), 38.0), QPointF(float(step), 44.0))
        p.drawLine(QPointF(38.0, float(step)), QPointF(44.0, float(step)))

    # Rotes Orbital-Statuslicht in der Ecke
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 51, 85, 85))
    p.drawEllipse(QPointF(26.0, 26.0), 8.0, 8.0)
    p.setBrush(QColor("#FF3355"))
    p.drawEllipse(QPointF(26.0, 26.0), 3.6, 3.6)

    p.end()
    return img


def _make_corner_krimi() -> QImage:
    """Dunkle Akten-/Fotoecke mit karmesinrotem Dossier-Streifen (256×256 RGBA, oben links)."""
    img = QImage(TILE_SIZE, TILE_SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Klassische schwarze Foto-/Aktenecke (Dreiecks-Tasche)
    tri = QPainterPath()
    tri.moveTo(16.0, 16.0)
    tri.lineTo(148.0, 16.0)
    tri.lineTo(16.0, 148.0)
    tri.closeSubpath()

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 92))
    p.drawPath(tri.translated(4.0, 5.0))

    grad = QLinearGradient(16.0, 16.0, 120.0, 120.0)
    grad.setColorAt(0.0, QColor("#363940"))
    grad.setColorAt(1.0, QColor("#1D1F24"))
    p.setBrush(QBrush(grad))
    p.setPen(QPen(QColor("#5C616B"), 1.8))
    p.drawPath(tri)

    # Karmesinroter Akten-Signalstreifen diagonal + Rahmenlinie
    p.setPen(QPen(QColor("#C62828"), 3.2))
    p.drawLine(QPointF(16.0, 128.0), QPointF(128.0, 16.0))

    p.setPen(QPen(QColor(198, 40, 40, 175), 1.6))
    p.drawLine(QPointF(16.0, 164.0), QPointF(16.0, 204.0))
    p.drawLine(QPointF(164.0, 16.0), QPointF(204.0, 16.0))

    # Kleiner Metall-Pin
    p.setBrush(QBrush(QColor("#B8BEC8")))
    p.setPen(QPen(QColor("#1A1C20"), 1.5))
    p.drawEllipse(QPointF(42.0, 42.0), 5.5, 5.5)

    p.end()
    return img


def generate_theme_corner_decos(deco_dir: Path = DECO_DIR) -> list[Path]:
    """Erzeugt 4 themenspezifische 4-Ecken-Sets (je tl/tr/bl/br, 256×256 RGBA-PNG)."""
    _ensure_gui_app()
    out: list[Path] = []
    out.extend(_save_corner_quad(_make_corner_historiker(), deco_dir, "historiker"))
    out.extend(_save_corner_quad(_make_corner_steampunk(), deco_dir, "steampunk"))
    out.extend(_save_corner_quad(_make_corner_scifi(), deco_dir, "scifi"))
    out.extend(_save_corner_quad(_make_corner_krimi(), deco_dir, "krimi"))
    return out


def generate_all_textures(
    paper_dir: Path = PAPER_DIR,
    desk_dir: Path = DESK_DIR,
    deco_dir: Path = DECO_DIR,
) -> list[Path]:
    """Erzeugt alle 8 Start-Texturen sowie die 4 themenspezifischen 4-Ecken-Deko-Sets."""
    generated = [
        make_paper_buetten(paper_dir),
        make_paper_pergament(paper_dir),
        make_paper_akte(paper_dir),
        make_paper_techgrid(paper_dir),
        make_desk_filz(desk_dir),
        make_desk_holz(desk_dir),
        make_desk_schiefer(desk_dir),
        make_desk_carbon(desk_dir),
    ]
    generate_theme_corner_decos(deco_dir)
    deco_dir.mkdir(parents=True, exist_ok=True)
    readme = deco_dir / "README.txt"
    readme.write_text(
        "Schreibtisch-Ecken & Requisiten (PNG mit transparentem Hintergrund)\n"
        "===================================================================\n\n"
        "1. 4-Ecken-Schreibtisch-Deko (Theme-Felder desk_deco_tl / tr / bl / br):\n"
        "   - Empfohlene Größe: 256x256 px, RGBA-PNG (transparenter Hintergrund).\n"
        "   - Ausrichtung: Das Motiv sollte in der jeweiligen Ecke liegen:\n"
        "       *_tl.png = oben links,  *_tr.png = oben rechts,\n"
        "       *_bl.png = unten links, *_br.png = unten rechts.\n"
        "   - Beispiele liegen direkt hier: deco_historiker_*.png, deco_steampunk_*.png,\n"
        "     deco_scifi_*.png, deco_krimi_*.png (erzeugt via generate_textures.py).\n\n"
        "2. Freie Schreibtisch-Requisiten (z. B. Lupe, Brille, Kompass, Tannenzweig):\n"
        "   - Freigestellte PNGs einfach in %APPDATA%\\SchreibmaschinePY\\themes\\deco\\ ablegen\n"
        "     (im Portable-Modus: themes\\deco\\ neben portable.flag).\n"
        "   - Im Theme-Studio (Reiter 2) lassen sich eigene Bilder auch direkt per Button hinzufügen.\n",
        encoding="utf-8",
    )
    return generated


if __name__ == "__main__":
    files = generate_all_textures()
    for f in files:
        print(f"Erzeugt: {f.relative_to(APP_ROOT)}")
