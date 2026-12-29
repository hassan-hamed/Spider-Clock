"""Procedural mechanical watch sound synthesizer (tick-tock, hourly chime, alarm)."""

from __future__ import annotations

import numpy as np
import pygame


class SoundEngine:
    """Synthesizes mechanical watch sounds with NumPy and plays them via pygame.mixer.

    Gracefully disables itself if audio hardware or mixer initialization is unavailable.
    """

    def __init__(self, muted: bool = False, sample_rate: int = 22050) -> None:
        self.muted: bool = muted
        self.available: bool = False
        self.sample_rate: int = sample_rate
        self._tick: pygame.mixer.Sound | None = None
        self._tock: pygame.mixer.Sound | None = None
        self._chime: pygame.mixer.Sound | None = None
        self._alarm: pygame.mixer.Sound | None = None
        self._twitch: pygame.mixer.Sound | None = None

        self._init_mixer()

    def _init_mixer(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=self.sample_rate, size=-16, channels=2, buffer=512)
            init_info = pygame.mixer.get_init()
            if not init_info:
                return
            freq, _fmt, channels = init_info
            self.sample_rate = freq
            self._tick = self._make_tick(2450.0, 0.032, 0.18, channels)
            self._tock = self._make_tick(1950.0, 0.036, 0.16, channels)
            self._chime = self._make_bell([523.25, 1046.5, 1567.98], 0.95, 0.25, channels)
            self._alarm = self._make_alarm_pulse(channels)
            self._twitch = self._make_tick(1400.0, 0.055, 0.20, channels)
            self.available = True
        except Exception:
            self.available = False

    def _to_sound(self, mono: np.ndarray, channels: int) -> pygame.mixer.Sound:
        pcm = np.clip(mono * 32767.0, -32768, 32767).astype(np.int16)
        if channels > 1:
            pcm = np.ascontiguousarray(np.tile(pcm[:, None], (1, channels)))
        return pygame.sndarray.make_sound(pcm)

    def _make_tick(
        self, freq: float, duration: float, volume: float, channels: int
    ) -> pygame.mixer.Sound:
        n = int(self.sample_rate * duration)
        t = np.linspace(0.0, duration, n, endpoint=False)
        env = np.exp(-t * 140.0)
        rng = np.random.default_rng(int(freq))
        click = rng.normal(0.0, 0.45, n) * np.exp(-t * 320.0)
        tone = np.sin(2.0 * np.pi * freq * t) + 0.4 * np.sin(2.0 * np.pi * freq * 1.72 * t)
        wave = (tone * env + click) * volume
        return self._to_sound(wave, channels)

    def _make_bell(
        self, freqs: list[float], duration: float, volume: float, channels: int
    ) -> pygame.mixer.Sound:
        n = int(self.sample_rate * duration)
        t = np.linspace(0.0, duration, n, endpoint=False)
        wave = np.zeros(n, dtype=np.float64)
        for idx, f in enumerate(freqs):
            amp = 1.0 / (idx + 1)
            decay = 3.2 + idx * 1.5
            wave += amp * np.sin(2.0 * np.pi * f * t) * np.exp(-t * decay)
        attack = np.minimum(1.0, t / 0.008)
        return self._to_sound(wave * attack * volume, channels)

    def _make_alarm_pulse(self, channels: int) -> pygame.mixer.Sound:
        duration = 0.55
        n = int(self.sample_rate * duration)
        t = np.linspace(0.0, duration, n, endpoint=False)
        env = (np.sin(np.pi * t / duration) ** 2) * (
            0.6 + 0.4 * np.sin(2.0 * np.pi * 12.0 * t)
        )
        wave = (
            0.6 * np.sin(2.0 * np.pi * 784.0 * t)
            + 0.4 * np.sin(2.0 * np.pi * 1174.66 * t)
        ) * env * 0.28
        return self._to_sound(wave, channels)

    def toggle_mute(self) -> bool:
        """Toggle mute flag and return new muted state."""
        self.muted = not self.muted
        return self.muted

    def play_tick(self, second: int) -> None:
        """Play alternating mechanical tick/tock on each second."""
        if self.muted or not self.available:
            return
        snd = self._tick if (second % 2 == 0) else self._tock
        if snd is not None:
            snd.play()

    def play_chime(self) -> None:
        """Play hourly resonant chime."""
        if self.muted or not self.available or self._chime is None:
            return
        self._chime.play()

    def play_alarm(self) -> None:
        """Play pulsing alarm chime."""
        if self.muted or not self.available or self._alarm is None:
            return
        self._alarm.play()

    def play_twitch(self) -> None:
        """Play subtle mechanical click when clicking the spider."""
        if self.muted or not self.available or self._twitch is None:
            return
        self._twitch.play()
