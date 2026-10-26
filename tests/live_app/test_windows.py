import numpy as np
import pytest

from live_app.windows import Windower, is_silent
from scam_model.detector import check_audio


def pcm16(seconds: float, rate: int, freq: float = 440.0, amp: float = 0.5) -> bytes:
    t = np.arange(round(seconds * rate)) / rate
    return (amp * np.sin(2 * np.pi * freq * t) * 32767).astype("<i2").tobytes()


def stream(w: Windower, data: bytes, frame_bytes: int) -> list[np.ndarray]:
    out = []
    for i in range(0, len(data), frame_bytes):
        out += w.push(data[i : i + frame_bytes])
    return out


@pytest.mark.parametrize(
    "rate, frame_bytes",  # odd sizes split samples across frames; 1 byte is slow, so one rate
    [(r, f) for r in (8_000, 16_000, 44_100, 48_000) for f in (999, 4096)] + [(8_000, 1)],
)
def test_windows_count_length_and_pitch(rate, frame_bytes):
    w = Windower(rate)
    windows = stream(w, pcm16(5.3, rate), frame_bytes)
    tail = w.flush()

    assert [len(x) for x in windows] == [32_000, 32_000]
    assert tail is not None and abs(len(tail) - 1.3 * 16_000) <= 1
    for x in [*windows, tail]:
        check_audio(x)  # float32, mono, 0.5–2.5 s: what Detector.analyze accepts
    spectrum = np.abs(np.fft.rfft(windows[1]))
    assert abs(np.argmax(spectrum) * 16_000 / len(windows[1]) - 440) <= 1  # resampled, not sped up
    assert 0.33 < np.sqrt(np.mean(windows[1] ** 2)) < 0.37  # amplitude 0.5 sine → RMS ≈ 0.354


def test_short_tail_dropped_and_flush_empties():
    w = Windower(48_000)
    assert len(w.push(pcm16(2.4, 48_000))) == 1
    assert w.flush() is None  # 0.4 s < 0.5 s
    assert w.flush() is None
    w.push(pcm16(0.5, 48_000))
    assert len(w.flush()) == 8_000  # exactly 0.5 s is kept


def test_custom_window_length():
    w = Windower(44_100, window_s=1.5)
    assert [len(x) for x in w.push(pcm16(3.1, 44_100))] == [24_000, 24_000]


def test_silence():
    assert is_silent(np.zeros(32_000, np.float32))
    noise = np.random.default_rng(0).normal(0, 10 ** (-60 / 20), 32_000).astype(np.float32)
    assert is_silent(noise)  # -60 dBFS room noise
    w = Windower(16_000)
    assert not is_silent(w.push(pcm16(2.0, 16_000, amp=0.03))[0])  # quiet speech level, ~-33 dBFS


@pytest.mark.parametrize("rate", [7_999, 48_001, 0, 44_100.0, "48000", True, None])
def test_bad_sample_rate_rejected(rate):
    with pytest.raises(ValueError):
        Windower(rate)
