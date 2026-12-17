from __future__ import annotations

import hashlib
import math
import random
import struct
import tempfile
import wave
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect

from core.settings import get_user_data_dir
from core.themes import get_app_root

try:
    import audio_core as _audio_core
except ImportError:
    _audio_core = None

VALID_AMBIENCE_PRESETS: tuple[str, ...] = (
    "rain",
    "fireplace",
    "scifi_hum",
    "clock_room",
    "clockwork_steam",
    "soft_room",
)

AMBIENCE_PRESET_LABELS: dict[str, str] = {
    "rain": "Regen (Krimi / Noir)",
    "fireplace": "Kaminfeuer (Weihnachten)",
    "scifi_hum": "Orbital-Brummen (Sci-Fi)",
    "clock_room": "Standuhr & Archiv (Historiker)",
    "clockwork_steam": "Uhrwerk & Dampf (Steampunk)",
    "soft_room": "Sanfte Raumruhe",
}

_KEY_VARIATION_COUNT = 6
_AMBIENCE_CACHE_VERSION = "v3"
_AMBIENCE_DURATION_SEC = 24.0  # Gerade Dauer: passt exakt in den 2-s-Pendelzyklus der Standuhr!


def has_audio_core_synth() -> bool:
    """Prüft, ob das optionale Rust-Modul `audio_core` mit Feature `synth` verfügbar ist."""
    if _audio_core is None:
        return False
    try:
        return "synth" in _audio_core.capabilities()
    except Exception:
        return False


def get_sound_cache_dir() -> Path:
    """Liefert den beschreibbaren Sound-Cache-Ordner (Benutzer- bzw. Portable-Verzeichnis, Artikel 4)."""
    try:
        cache_dir = get_user_data_dir() / "cache" / "sounds"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "schreibmaschine_sounds"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


class TypewriterSound:
    """Spielt Tippgeräusche (mit optionalem Rust-Variations-Pool), Klingel und Theme-Ambience ab."""

    def __init__(self, parent=None, enabled: bool = False):
        self._parent = parent
        self.enabled: bool = enabled
        self._sounds_dir = get_app_root() / "assets" / "sounds"
        self._default_key = self._sounds_dir / "key.wav"
        self._default_bell = self._sounds_dir / "bell.wav"
        self._ensure_default_sounds()

        self._key_effect = QSoundEffect(parent)
        self._key_effect.setVolume(0.45)

        # Pool aus QSoundEffect-Instanzen für organische Tipp-Variationen (kein Abschneiden bei schnellem Tippen)
        self._key_pool: list[QSoundEffect] = []
        self._last_pool_idx: int = -1
        self._rng = random.Random()

        self._bell_effect = QSoundEffect(parent)
        self._bell_effect.setVolume(0.50)

        # Prozedurale Theme-Ambience (Loop.Infinite, erst on-demand generiert)
        self._ambience_effect = QSoundEffect(parent)
        self._ambience_effect.setLoopCount(int(QSoundEffect.Loop.Infinite.value))
        self._ambience_volume: float = 0.25
        self._ambience_effect.setVolume(self._ambience_volume)
        self._ambience_enabled: bool = False
        self._atmosphere_allowed: bool = True
        self._office_mode: bool = False
        self._ambience_preset: str = ""
        self._loaded_ambience_preset: str = ""

        self.set_sounds(None, None)

    # ------------------------------------------------------------------
    # Tipp- & Klingel-Sounds
    # ------------------------------------------------------------------
    def _ensure_key_variations(self, key_path: Path) -> list[Path]:
        """Generiert (oder liest aus dem Cache) 6 deterministische Tipp-Variationen via `audio_core`."""
        if not has_audio_core_synth() or not key_path.is_file():
            return []
        try:
            st = key_path.stat()
            sig_raw = f"{key_path.name}|{st.st_size}|{int(st.st_mtime)}|{_KEY_VARIATION_COUNT}"
            sig = hashlib.sha1(sig_raw.encode("utf-8")).hexdigest()[:10]
            out_dir = get_sound_cache_dir() / "keys" / f"{key_path.stem}_{sig}"
            expected = [out_dir / f"{key_path.stem}_v{i}.wav" for i in range(_KEY_VARIATION_COUNT)]
            if all(p.is_file() and p.stat().st_size > 100 for p in expected):
                return expected
            created = _audio_core.generate_key_variations(  # type: ignore[union-attr]
                str(key_path),
                str(out_dir),
                _KEY_VARIATION_COUNT,
                0.03,
                42,
            )
            paths = [Path(p) for p in created if Path(p).is_file()]
            return paths
        except Exception:
            return []

    def _clear_key_pool(self) -> None:
        for eff in self._key_pool:
            try:
                eff.stop()
                eff.deleteLater()
            except Exception:
                pass
        self._key_pool.clear()
        self._last_pool_idx = -1

    def set_sounds(
        self,
        key_path: Path | None = None,
        bell_path: Path | None = None,
        *,
        ambience_preset: str | None = None,
    ):
        """Schaltet Tipp-, Klingel- und optional Ambience-Sound live um (None = Standard-WAV)."""
        kp = key_path if (key_path and key_path.exists()) else self._default_key
        bp = bell_path if (bell_path and bell_path.exists()) else self._default_bell

        if kp.exists():
            self._key_effect.setSource(QUrl.fromLocalFile(str(kp.resolve())))
            # Variations-Pool via audio_core aufbauen (stiller Fallback auf einzelnes _key_effect)
            self._clear_key_pool()
            var_paths = self._ensure_key_variations(kp)
            for vp in var_paths:
                eff = QSoundEffect(self._parent)
                eff.setVolume(0.45)
                eff.setSource(QUrl.fromLocalFile(str(vp.resolve())))
                self._key_pool.append(eff)

        if bp.exists():
            self._bell_effect.setSource(QUrl.fromLocalFile(str(bp.resolve())))

        if ambience_preset is not None:
            self.set_ambience_preset(ambience_preset)

    def play_key(self):
        if not self.enabled:
            return
        if self._key_pool:
            n = len(self._key_pool)
            if n == 1:
                idx = 0
            else:
                idx = self._rng.randrange(n)
                if idx == self._last_pool_idx:
                    idx = (idx + 1 + self._rng.randrange(n - 1)) % n
            self._last_pool_idx = idx
            eff = self._key_pool[idx]
            if eff.source().isValid():
                eff.play()
                return
        if self._key_effect.source().isValid():
            self._key_effect.play()

    def play_return(self):
        if self.enabled and self._bell_effect.source().isValid():
            self._bell_effect.play()

    def play_bell(self):
        if self.enabled and self._bell_effect.source().isValid():
            self._bell_effect.play()

    # ------------------------------------------------------------------
    # Prozedurale Theme-Ambience (Loop.Infinite via audio_core)
    # ------------------------------------------------------------------
    @property
    def ambience_enabled(self) -> bool:
        return self._ambience_enabled

    @property
    def ambience_volume(self) -> float:
        return self._ambience_volume

    @property
    def ambience_preset(self) -> str:
        return self._ambience_preset

    @property
    def is_ambience_active(self) -> bool:
        """True, wenn Ambience aktuell tatsächlich hörbar laufen darf."""
        return (
            has_audio_core_synth()
            and self._ambience_enabled
            and self._atmosphere_allowed
            and not self._office_mode
            and self._ambience_preset in VALID_AMBIENCE_PRESETS
        )

    def set_ambience_preset(self, preset: str | None) -> None:
        clean = (preset or "").strip().lower()
        if clean not in VALID_AMBIENCE_PRESETS:
            clean = ""
        if clean == self._ambience_preset:
            self._sync_ambience_playback()
            return
        self._ambience_preset = clean
        self._sync_ambience_playback()

    def set_ambience_enabled(self, enabled: bool) -> None:
        self._ambience_enabled = bool(enabled)
        self._sync_ambience_playback()

    def set_ambience_volume(self, volume: float) -> None:
        self._ambience_volume = max(0.0, min(1.0, float(volume)))
        self._ambience_effect.setVolume(self._ambience_volume)

    def set_atmosphere_allowed(self, allowed: bool) -> None:
        """Koppelt Ambience an den globalen Ruhe-Schalter 'Atmosphäre-Effekte'."""
        self._atmosphere_allowed = bool(allowed)
        self._sync_ambience_playback()

    def set_office_mode(self, is_office: bool) -> None:
        """Deaktiviert Ambience im Büro-Modus (`BriefmaschinePY`) vollständig."""
        self._office_mode = bool(is_office)
        self._sync_ambience_playback()

    def _ensure_ambience_wav(self, preset: str) -> Path | None:
        if not has_audio_core_synth() or preset not in VALID_AMBIENCE_PRESETS:
            return None
        try:
            amb_dir = get_sound_cache_dir() / "ambience"
            amb_dir.mkdir(parents=True, exist_ok=True)
            wav_path = amb_dir / f"ambience_{preset}_{_AMBIENCE_CACHE_VERSION}.wav"
            if wav_path.is_file() and wav_path.stat().st_size > 10_000:
                return wav_path
            _audio_core.generate_ambience(  # type: ignore[union-attr]
                preset,
                str(wav_path),
                _AMBIENCE_DURATION_SEC,
                44100,
                42,
            )
            return wav_path if wav_path.is_file() else None
        except Exception:
            return None

    def _sync_ambience_playback(self) -> None:
        if not self.is_ambience_active:
            if self._ambience_effect.isPlaying():
                self._ambience_effect.stop()
            return

        if self._loaded_ambience_preset != self._ambience_preset:
            wav_path = self._ensure_ambience_wav(self._ambience_preset)
            if wav_path is None:
                self._ambience_effect.stop()
                return
            self._ambience_effect.stop()
            self._ambience_effect.setSource(QUrl.fromLocalFile(str(wav_path.resolve())))
            self._ambience_effect.setLoopCount(int(QSoundEffect.Loop.Infinite.value))
            self._loaded_ambience_preset = self._ambience_preset

        self._ambience_effect.setVolume(self._ambience_volume)
        if self._ambience_effect.source().isValid() and not self._ambience_effect.isPlaying():
            self._ambience_effect.play()

    def stop(self):
        """Stoppt laufende Sound-Effekte und Ambience-Loop sauber (z. B. beim Beenden der App)."""
        self._key_effect.stop()
        for eff in self._key_pool:
            try:
                eff.stop()
            except Exception:
                pass
        self._bell_effect.stop()
        self._ambience_effect.stop()

    # ------------------------------------------------------------------
    # Standard-WAV-Fallback (ohne audio_core / ohne Assets)
    # ------------------------------------------------------------------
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
