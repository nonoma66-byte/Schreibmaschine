from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect

from core.themes import get_app_root


class TypewriterSound:
    """Spielt Tippgeräusche und Wagenrücklauf-Klingel ab (inkl. Live-Soundwechsel pro Theme)."""

    def __init__(self, parent=None, enabled: bool = False):
        self.enabled: bool = enabled
        self._sounds_dir = get_app_root() / "assets" / "sounds"
        self._default_key = self._sounds_dir / "key.wav"
        self._default_bell = self._sounds_dir / "bell.wav"
        self._ensure_default_sounds()

        self._key_effect = QSoundEffect(parent)
        self._key_effect.setVolume(0.45)

        self._bell_effect = QSoundEffect(parent)
        self._bell_effect.setVolume(0.50)

        self.set_sounds(None, None)

    def set_sounds(self, key_path: Path | None = None, bell_path: Path | None = None):
        """Schaltet Tipp- und Klingel-Sound live um (None = Standard-WAV)."""
        kp = key_path if (key_path and key_path.exists()) else self._default_key
        bp = bell_path if (bell_path and bell_path.exists()) else self._default_bell

        if kp.exists():
            self._key_effect.setSource(QUrl.fromLocalFile(str(kp.resolve())))
        if bp.exists():
            self._bell_effect.setSource(QUrl.fromLocalFile(str(bp.resolve())))

    def play_key(self):
        if self.enabled and self._key_effect.source().isValid():
            self._key_effect.play()
            
    def play_return(self):
        if self.enabled and self._bell_effect.source().isValid():
            self._bell_effect.play()

    def play_bell(self):
        if self.enabled and self._bell_effect.source().isValid():
            self._bell_effect.play()

    def stop(self):
        """Stoppt laufende Sound-Effekte sauber (z. B. beim Beenden der App)."""
        self._key_effect.stop()
        self._bell_effect.stop()

    def _ensure_default_sounds(self):
        """Erzeugt beim ersten Start einfache Standard-WAVs, falls keine eigenen vorhanden sind."""
        try:
            self._sounds_dir.mkdir(parents=True, exist_ok=True)
            if not self._default_key.exists():
                self._write_click_wav(self._default_key)
            if not self._default_bell.exists():
                self._write_bell_wav(self._default_bell)
        except OSError:
            # In schreibgeschütztem Programmordner (Inno Setup) sind die WAVs bereits gebündelt
            pass

    @staticmethod
    def _write_click_wav(path: Path):
        rate = 22050
        duration = 0.032
        n_samples = int(rate * duration)
        frames = bytearray()
        for i in range(n_samples):
            t = i / rate
            env = math.exp(-t * 140.0)
            val = (
                0.55 * math.sin(2 * math.pi * 1150 * t)
                + 0.35 * math.sin(2 * math.pi * 2400 * t)
            ) * env
            sample = max(-32767, min(32767, int(val * 22000)))
            frames.extend(struct.pack("<h", sample))

        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(frames))

    @staticmethod
    def _write_bell_wav(path: Path):
        rate = 22050
        duration = 0.35
        n_samples = int(rate * duration)
        frames = bytearray()
        for i in range(n_samples):
            t = i / rate
            env = math.exp(-t * 9.5)
            val = (
                0.65 * math.sin(2 * math.pi * 2150 * t)
                + 0.35 * math.sin(2 * math.pi * 4320 * t)
            ) * env
            sample = max(-32767, min(32767, int(val * 18000)))
            frames.extend(struct.pack("<h", sample))

        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(frames))