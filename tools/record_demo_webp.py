"""
Nimmt einen kurzen, animierten WebP-Demo-Film eines SchreibmaschinePY-Themes auf
(inkl. Live-Tippen, fliegender Typenhebel, Einschlag-Fünkchen, Lineal-Auswahl-Schieber
und Schreibtisch-Deko).

Voraussetzung: ffmpeg mit libwebp im PATH.
Beispiel:
    uv run python tools/record_demo_webp.py
    uv run python tools/record_demo_webp.py --theme scifi --out docs/demo_scifi.webp
"""
from __future__ import annotations

import argparse
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

# Projekt-Wurzel für direkte Ausführung via `uv run python tools/record_demo_webp.py`
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

import plugins.schreibtisch_deko as deco_mod
from core.plugins import AppContext, PluginManager
from core.themes import BUILTIN_THEMES, load_all_themes
from ui.editor import TypewriterEditor
from ui.ruler_widgets import RulerAction


def build_demo_editor(theme_key: str, width: int, height: int) -> tuple[TypewriterEditor, PluginManager]:
    themes = load_all_themes()
    theme = themes.get(theme_key, BUILTIN_THEMES["steampunk"])

    ed = TypewriterEditor()
    ed.setWindowFlags(Qt.WindowType.FramelessWindowHint)
    ed.set_font_size(13)
    ed.set_sound_enabled(False)
    ed.set_ghostwriter_enabled(False)
    ed.set_spellcheck_enabled(False)
    ed.set_typewriter_mode(True)
    ed.set_ruler_visible(True)
    ed.set_typebars_visible(True)
    ed.set_atmosphere_effects(True)
    ed.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    ed.apply_theme(theme)

    # 3+3 Standard-Endknöpfe registrieren
    core_btns = [
        ("bold", "B", "Fett", lambda: ed.smart_toggle_inline("strong", "*", "*")),
        ("italic", "I", "Kursiv", lambda: ed.smart_toggle_inline("emphasis", "_", "_")),
        ("heading_cycle", "H", "Überschrift", ed.cycle_heading_level),
        ("feinsatz.sperren", "S", "Gesperrt", lambda: None),
        ("feinsatz.kapitaelchen", "K", "Kapitälchen", lambda: None),
        ("footnote", "¹", "Fußnote", ed.insert_footnote),
    ]
    for aid, lbl, title, cb in core_btns:
        ed.register_core_ruler_action(RulerAction(aid, lbl, title, title, cb))
    ed.set_ruler_slots(
        {
            "left": ["bold", "italic", "heading_cycle"],
            "right": ["feinsatz.sperren", "feinsatz.kapitaelchen", "footnote"],
        }
    )

    # Schreibtisch- & Papier-Deko aktivieren (Chaos Stufe 2 für Kompass, Lupe & Taschenuhr)
    fake_win = SimpleNamespace(
        editor=ed,
        statusBar=lambda: None,
        theme=theme,
        project=None,
        current_doc=None,
    )
    pm = PluginManager(fake_win)
    ctx = AppContext(pm, "schreibtisch_deko", "Optik & UI")
    cfg = dict(deco_mod.DEFAULT_CONFIG)
    cfg.update({"enabled": True, "chaos_level": 2, "seed": 202612, "corner_deco": True})
    ctx.load_config = lambda default=None: dict(cfg)  # type: ignore[method-assign]
    ctx.save_config = lambda data: True  # type: ignore[method-assign]
    deco_mod.register(ctx)

    ed.resize(width, height)
    ed.show()
    QApplication.processEvents()
    ed.sync_ruler_caps_geometry()
    ed.setFocus()
    QApplication.processEvents()
    return ed, pm


def record_demo_webp(
    *,
    theme_key: str = "steampunk",
    headline: str = "# SchreibmaschinePY",
    line_text: str = "Developed by Gemini and a Human",
    footnote_text: str = "https://nonoma66-byte.github.io",
    out_path: Path = ROOT / "docs" / "screenshots" / "demo_steampunk.webp",
    width: int = 1280,
    height: int = 720,
    out_width: int = 960,
    fps: int = 20,
    quality: int = 74,
    preview_frame_out: Path | None = None,
) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg wurde nicht im PATH gefunden.")

    app = QApplication.instance() or QApplication([])
    ed, pm = build_demo_editor(theme_key, width, height)
    frame_dt = 1.0 / float(fps)
    rng = random.Random(2026)

    with tempfile.TemporaryDirectory(prefix="smpy_webp_") as tmpdir:
        tmp = Path(tmpdir)
        frame_idx = 0

        def capture_frames(duration_s: float) -> None:
            nonlocal frame_idx
            steps = max(1, int(round(duration_s * fps)))
            for _ in range(steps):
                t_start = time.perf_counter()
                ed.overlay._tick()
                app.processEvents()
                pm_grab = ed.grab()
                pm_grab.save(str(tmp / f"frame_{frame_idx:04d}.png"), "PNG")
                frame_idx += 1
                remain = frame_dt - (time.perf_counter() - t_start)
                if remain > 0.002:
                    time.sleep(remain)

        def type_text(text: str) -> None:
            for ch in text:
                cur = ed.textCursor()
                if ch == "\n":
                    cur.insertText("\n")
                    ed.setTextCursor(cur)
                    ed._align_cursor_to_platen()
                    ed.overlay.trigger_carriage_return()
                    capture_frames(0.42)
                else:
                    cur.insertText(ch)
                    ed.setTextCursor(cur)
                    ed._align_cursor_to_platen()
                    if not ch.isspace():
                        ed.overlay.trigger_strike(ch)
                        delay = rng.uniform(0.145, 0.195)
                    else:
                        delay = rng.uniform(0.20, 0.25)
                    capture_frames(delay)

        # 1. Sauberes leeres Pergamentblatt mit korrekt eingemessenen Rändern (0.6 s Auftakt)
        ed.setPlainText("")
        ed._update_document_margins()
        ed._align_cursor_to_platen()
        ed.sync_ruler_caps_geometry()
        app.processEvents()
        capture_frames(0.60)

        # 2. Überschrift & Hauptsatz in natürlichem Schreibmaschinen-Tempo
        if headline:
            type_text(headline)
            type_text("\n\n")
        type_text(line_text)

        # 3. Echte Djot-Fußnote ([^1]) einfügen & Ökosystem-URL eintragen
        if footnote_text:
            capture_frames(0.30)
            ed.insert_footnote()
            ed._align_cursor_to_platen()
            ed.overlay.trigger_carriage_return()
            capture_frames(0.45)
            type_text(footnote_text)

        # 4. Ausschwingen der letzten Messing-Fünkchen
        capture_frames(0.45)

        # 5. Auswahl-Schieber kurz auf "Gemini and a Human" zeigen
        full = ed.toPlainText()
        phrase = "Gemini and a Human"
        if phrase in full:
            pos = full.index(phrase)
            c = ed.textCursor()
            c.setPosition(pos)
            c.setPosition(pos + len(phrase), QTextCursor.MoveMode.KeepAnchor)
            ed.setTextCursor(c)
            capture_frames(0.95)
            c.clearSelection()
            c.movePosition(QTextCursor.MoveOperation.End)
            ed.setTextCursor(c)
            ed._align_cursor_to_platen()

        # 6. Ruhiges Schlussbild (1.6 s)
        capture_frames(1.60)

        if preview_frame_out is not None and frame_idx > 0:
            mid_idx = max(0, min(frame_idx - 1, frame_idx - int(fps * 1.2)))
            shutil.copy2(tmp / f"frame_{mid_idx:04d}.png", preview_frame_out)

        pm.clear_loaded()
        ed.close()
        app.processEvents()

        out_path.parent.mkdir(parents=True, exist_ok=True)
        vf = f"scale={out_width}:-2:flags=lanczos" if out_width and out_width < width else "null"
        cmd = [
            ffmpeg,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(tmp / "frame_%04d.png"),
            "-vf",
            vf,
            "-vcodec",
            "libwebp_anim",
            "-lossless",
            "0",
            "-compression_level",
            "4",
            "-q:v",
            str(quality),
            "-loop",
            "0",
            "-preset",
            "picture",
            "-an",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg-Fehler ({res.returncode}):\n{res.stderr}")

    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Erzeugt einen animierten WebP-Demo-Film eines Themes.")
    parser.add_argument("--theme", default="steampunk", help="Theme-Key (Standard: steampunk)")
    parser.add_argument("--headline", default="# SchreibmaschinePY", help="Optionale Überschrift (leer zum Weglassen)")
    parser.add_argument("--text", default="Developed by Gemini and a Human", help="Zu tippender Satz")
    parser.add_argument("--footnote", default="https://nonoma66-byte.github.io", help="Optionaler Fußnoten-Text (leer = aus)")
    parser.add_argument("--out", default="docs/screenshots/demo_steampunk.webp", help="Ausgabepfad (.webp)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--out-width", type=int, default=960, help="Zielbreite im WebP (kompakter für GitHub)")
    parser.add_argument("--fps", type=int, default=20)
    parser.add_argument("--quality", type=int, default=74)
    parser.add_argument("--preview-png", default="", help="Optionales Einzelbild-PNG zur Sichtprüfung")
    args = parser.parse_args()

    out = record_demo_webp(
        theme_key=args.theme,
        headline=args.headline,
        line_text=args.text,
        footnote_text=args.footnote,
        out_path=(ROOT / args.out) if not Path(args.out).is_absolute() else Path(args.out),
        width=args.width,
        height=args.height,
        out_width=args.out_width,
        fps=args.fps,
        quality=args.quality,
        preview_frame_out=Path(args.preview_png) if args.preview_png else None,
    )
    print(f"Animiertes WebP erstellt: {out} ({out.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
