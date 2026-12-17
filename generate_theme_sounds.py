from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

RATE = 44100
OUT_DIR = Path(__file__).resolve().parent / "assets" / "sounds"


def save_wav(filename: str, samples: list[float]) -> None:
    """speichert als WAV-Audio ins /assets/sound"""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    peak = max((abs(s) for s in samples), default=1.0)
    scale = min(1.0, 0.90 / peak) if peak > 0 else 1.0
    frames = bytearray()
    for s in samples:
        val = max(-32767, min(32767, int(s * scale * 32767)))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(OUT_DIR / filename), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(bytes(frames))


def lowpass(samples: list[float], alpha: float) -> list[float]:
    """LOW-Pass Filter"""
    out: list[float] = []
    acc = 0.0
    for s in samples:
        acc += alpha * (s - acc)
        out.append(acc)
    return out


def make_buero() -> None:
    """Sound für das Büro-Theme: Sehr dezenter, weicher Laptop-/Bürotastatur-Klick + Sanfter, unaufdringlicher Büro-Ping"""
    # Sehr dezenter, weicher Laptop-/Bürotastatur-Klick
    rng = random.Random(10)
    n = int(RATE * 0.020)
    raw = [(rng.uniform(-1, 1) * 0.6 + math.sin(2 * math.pi * 420 * (i / RATE)) * 0.4) * math.exp(-(i / RATE) * 240) for i in range(n)]
    save_wav("buero_key.wav", [s * 0.35 for s in lowpass(raw, 0.25)])

    # Sanfter, unaufdringlicher Büro-Ping
    n = int(RATE * 0.14)
    bell = [0.30 * math.sin(2 * math.pi * 1046 * (i / RATE)) * math.exp(-(i / RATE) * 26) for i in range(n)]
    save_wav("buero_bell.wav", bell)


def make_historiker() -> None:
    """Sound für das Historiker-Theme: Trockener, klassischer mechanischer Anschlag (Erika / Olympia) + Helle, klare Messing-Klingel"""
    # Trockener, klassischer mechanischer Anschlag (Erika / Olympia)
    rng = random.Random(20)
    n = int(RATE * 0.036)
    raw = []
    for i in range(n):
        t = i / RATE
        thump = math.sin(2 * math.pi * 240 * t) * math.exp(-t * 130)
        clack = rng.uniform(-1, 1) * math.exp(-t * 170)
        metal = math.sin(2 * math.pi * 1450 * t) * math.exp(-t * 210)
        raw.append(0.45 * thump + 0.55 * clack + 0.25 * metal)
    save_wav("historiker_key.wav", lowpass(raw, 0.55))

    # Helle, klare Messing-Klingel
    n = int(RATE * 0.42)
    bell = [
        (0.65 * math.sin(2 * math.pi * 2120 * (i / RATE))
         + 0.25 * math.sin(2 * math.pi * 4260 * (i / RATE))
         + 0.10 * math.sin(2 * math.pi * 6350 * (i / RATE)))
        * math.exp(-(i / RATE) * 8.5)
        for i in range(n)
    ]
    save_wav("historiker_bell.wav", bell)


def make_steampunk() -> None:
    """Sound für das Steampunk-Theme: Schwerer, tiefer Messing-/Zahnrad-Anschlag + Dumpfe, warme Messingglocke"""
    # Schwerer, tiefer Messing-/Zahnrad-Anschlag
    rng = random.Random(30)
    n = int(RATE * 0.055)
    raw = []
    for i in range(n):
        t = i / RATE
        heavy = math.sin(2 * math.pi * 145 * t) * math.exp(-t * 85)
        brass = math.sin(2 * math.pi * 760 * t) * math.exp(-t * 95)
        gears = rng.uniform(-1, 1) * math.exp(-t * 120)
        raw.append(0.60 * heavy + 0.35 * brass + 0.40 * gears)
    save_wav("steampunk_key.wav", lowpass(raw, 0.42))

    # Dumpfe, warme Messingglocke
    n = int(RATE * 0.55)
    bell = [
        (0.60 * math.sin(2 * math.pi * 1180 * (i / RATE))
         + 0.28 * math.sin(2 * math.pi * 2390 * (i / RATE))
         + 0.12 * math.sin(2 * math.pi * 3260 * (i / RATE)))
        * math.exp(-(i / RATE) * 6.0)
        for i in range(n)
    ]
    save_wav("steampunk_bell.wav", bell)


def make_scifi() -> None:
    """Sound für das SciFy-Theme: Kurzer, trockener Laser-Zirp (Frequenz-Sweep von 2600 Hz -> 420 Hz) + Subtiler Raumschiff-Sonar-/Terminal-Doppelping für Enter"""
    # Kurzer, trockener Laser-Zirp (Frequenz-Sweep von 2600 Hz -> 420 Hz)
    n = int(RATE * 0.042)
    phase = 0.0
    samples = []
    for i in range(n):
        t = i / RATE
        freq = 420.0 + 2180.0 * math.exp(-t * 85.0)
        phase += 2.0 * math.pi * freq / RATE
        env = min(1.0, i / (RATE * 0.002)) * math.exp(-t * 75.0)
        val = (0.75 * math.sin(phase) + 0.25 * math.sin(phase * 2.0)) * env
        samples.append(val * 0.65)
    save_wav("scifi_key.wav", samples)

    # Subtiler Raumschiff-Sonar-/Terminal-Doppelping für Enter
    n = int(RATE * 0.32)
    bell = []
    for i in range(n):
        t = i / RATE
        p1 = math.sin(2 * math.pi * 880 * t) * math.exp(-t * 16.0)
        t2 = max(0.0, t - 0.065)
        p2 = (math.sin(2 * math.pi * 1320 * t2) * math.exp(-t2 * 12.0)) if t >= 0.065 else 0.0
        bell.append(0.45 * p1 + 0.55 * p2)
    save_wav("scifi_bell.wav", bell)


def make_krimi() -> None:
    """Sound für das Krimi-Theme: Harter, metallischer Noir-Anschlag + Scharfe, knackige Metallklingel"""
    # Harter, metallischer Noir-Anschlag
    rng = random.Random(50)
    n = int(RATE * 0.034)
    raw = []
    for i in range(n):
        t = i / RATE
        snap = rng.uniform(-1, 1) * math.exp(-t * 190)
        steel = math.sin(2 * math.pi * 2650 * t) * math.exp(-t * 150)
        body = math.sin(2 * math.pi * 310 * t) * math.exp(-t * 140)
        raw.append(0.65 * snap + 0.35 * steel + 0.40 * body)
    save_wav("krimi_key.wav", lowpass(raw, 0.78))

    # Scharfe, knackige Metallklingel
    n = int(RATE * 0.36)
    bell = [
        (0.65 * math.sin(2 * math.pi * 2520 * (i / RATE))
         + 0.35 * math.sin(2 * math.pi * 5080 * (i / RATE)))
        * math.exp(-(i / RATE) * 11.0)
        for i in range(n)
    ]
    save_wav("krimi_bell.wav", bell)


def make_daisywheel() -> None:
    """Schnelles elektrisches 80er-Typenrad-Klacken (kurzes Anlauf-Tick + präziser Hammer + Klassischer 80er-Jahre-Elektronik-Piep"""
    # Schnelles elektrisches 80er-Typenrad-Klacken (kurzes Anlauf-Tick + präziser Hammer)
    rng = random.Random(60)
    n = int(RATE * 0.032)
    raw = []
    for i in range(n):
        t = i / RATE
        spin = math.sin(2 * math.pi * 920 * t) * math.exp(-t * 220) * 0.35
        t_hit = t - 0.008
        hit = (
            (rng.uniform(-1, 1) * 0.7 + math.sin(2 * math.pi * 1850 * t_hit) * 0.4)
            * math.exp(-t_hit * 240)
            if t_hit >= 0
            else 0.0
        )
        raw.append(spin + hit)
    save_wav("daisywheel_key.wav", lowpass(raw, 0.65))

    # Klassischer 80er-Jahre-Elektronik-Piep
    n = int(RATE * 0.14)
    bell = []
    for i in range(n):
        t = i / RATE
        env = min(1.0, i / (RATE * 0.004)) * min(1.0, (n - i) / (RATE * 0.015))
        tone = math.sin(2 * math.pi * 1760 * t) + 0.20 * math.sin(2 * math.pi * 5280 * t)
        bell.append(0.35 * tone * env)
    save_wav("daisywheel_bell.wav", bell)


def make_christmas() -> None:
    """Sound für das Weihnachts-Theme: Klassischer mechanischer Schreibmaschinen-Anschlag + festliches Weihnachtsglöckchen."""
    # Echter zweistufiger Schreibmaschinen-Anschlag: kurzes Tastenhebel-Klick + knackiger Typen-Walzen-Aufschlag (nach 7 ms)
    rng = random.Random(2412)
    n = int(RATE * 0.036)
    raw = []
    for i in range(n):
        t = i / RATE
        # 1. Tastenhebel löst aus (sehr kurz & trocken)
        lever = (
            rng.uniform(-1, 1) * 0.55
            + math.sin(2 * math.pi * 1950 * t) * 0.25
        ) * math.exp(-t * 420)
        # 2. Type schlägt nach ~7 ms knackig auf Papier & Gummiwalze auf (kein dumpfer Holz-Sinus!)
        t2 = t - 0.007
        if t2 >= 0.0:
            platen_snap = rng.uniform(-1, 1) * math.exp(-t2 * 240)
            metal_clack = (
                0.60 * math.sin(2 * math.pi * 2350 * t2)
                + 0.40 * math.sin(2 * math.pi * 3480 * t2)
            ) * math.exp(-t2 * 260)
            impact = 0.78 * platen_snap + 0.34 * metal_clack
        else:
            impact = 0.0
        raw.append(0.38 * lever + 0.90 * impact)
    save_wav("christmas_key.wav", lowpass(raw, 0.86))

    # Festliches, silberhelles Weihnachtsglöckchen (sanfter Doppel-Bim-Klang mit feinen Glocken-Obertönen)
    n = int(RATE * 0.72)
    bell = []
    for i in range(n):
        t = i / RATE
        # Erster heller Silberglocken-Anschlag (E7 + G7 + feiner Oberton)
        env1 = min(1.0, t / 0.004) * math.exp(-t * 6.5)
        chime1 = (
            0.52 * math.sin(2 * math.pi * 2637.0 * t)
            + 0.30 * math.sin(2 * math.pi * 3136.0 * t)
            + 0.14 * math.sin(2 * math.pi * 3951.0 * t)
            + 0.10 * math.sin(2 * math.pi * 5274.0 * t)
        ) * env1

        # Zweiter zarter Glöckchen-Nachklang (nach 95 ms, eine kleine Terz höher schimmernd)
        t2 = t - 0.095
        if t2 >= 0.0:
            env2 = min(1.0, t2 / 0.004) * math.exp(-t2 * 5.8)
            chime2 = (
                0.48 * math.sin(2 * math.pi * 3136.0 * t2)
                + 0.28 * math.sin(2 * math.pi * 3951.0 * t2)
                + 0.16 * math.sin(2 * math.pi * 4698.6 * t2)
            ) * env2
        else:
            chime2 = 0.0

        bell.append(0.55 * chime1 + 0.45 * chime2)
    save_wav("christmas_bell.wav", lowpass(bell, 0.78))


if __name__ == "__main__":
    make_buero()
    make_historiker()
    make_steampunk()
    make_scifi()
    make_krimi()
    make_daisywheel()
    make_christmas()
    print(f"Alle 14 Theme-Sounds erfolgreich erzeugt in: {OUT_DIR}")