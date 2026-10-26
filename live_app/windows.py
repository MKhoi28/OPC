"""Client audio stream → 16 kHz float32 windows for Detector.analyze (SPEC-live-app "Windowing").

Frames are PCM16 little-endian mono at the rate the client sent in `start`, any size (even odd
byte counts). Raw bytes are buffered and cut into windows at the input rate, then each window is
resampled on its own.
"""

from __future__ import annotations

from math import gcd

import numpy as np
from scipy.signal import resample_poly

from scam_model.detector import MIN_SAMPLES, SR

MIN_RATE, MAX_RATE = 8_000, 48_000
SILENCE_RMS = 10 ** (-50 / 20)  # -50 dBFS: quieter than any speech, louder than digital silence


class Windower:
    def __init__(self, sample_rate: int, window_s: float = 2.0):
        # sample_rate comes from the client's start message: validate it here, at the boundary
        if type(sample_rate) is not int or not MIN_RATE <= sample_rate <= MAX_RATE:
            raise ValueError(f"sample_rate must be an int from {MIN_RATE} to {MAX_RATE} Hz")
        g = gcd(SR, sample_rate)
        self._up, self._down = SR // g, sample_rate // g
        self._window_bytes = round(window_s * sample_rate) * 2
        self._buf = bytearray()

    def push(self, frame: bytes) -> list[np.ndarray]:
        """Add a frame; return the full windows it completes (often none)."""
        self._buf += frame
        windows = []
        while len(self._buf) >= self._window_bytes:
            windows.append(self._to_16k(self._buf[: self._window_bytes]))
            del self._buf[: self._window_bytes]
        return windows

    def flush(self) -> np.ndarray | None:
        """On stop: the partial last window, or None if it's shorter than 0.5 s."""
        tail = self._to_16k(self._buf[: len(self._buf) // 2 * 2])
        self._buf.clear()
        return tail if len(tail) >= MIN_SAMPLES else None

    def _to_16k(self, pcm: bytes | bytearray) -> np.ndarray:
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        if self._up == self._down:
            return audio
        # shortcut: each window is resampled alone, so the filter sees zeros past its edges
        # (< 1 ms of ripple); stream the filter state if window edges ever show up in WER.
        return resample_poly(audio, self._up, self._down).astype(np.float32)


def is_silent(audio: np.ndarray) -> bool:
    return float(np.sqrt(np.mean(audio**2))) < SILENCE_RMS
