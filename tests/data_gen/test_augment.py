import random
import shutil

import numpy as np
import pytest
from scipy.signal import correlate

from data_gen.augment import CODECS, SR, add_noise, augment, check_codecs, codec

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def burst(seconds=3.0, at=1.0) -> np.ndarray:
    """Silence with a 0.5 s voice-like burst (tone + noise) starting at `at` seconds."""
    x = np.zeros(round(seconds * SR), np.float32)
    n = SR // 2
    t = np.arange(n) / SR
    noise = np.random.default_rng(0).standard_normal(n)
    x[round(at * SR) : round(at * SR) + n] = (
        np.sin(2 * np.pi * 700 * t) * 0.5 + noise * 0.1
    ) * np.hanning(n)
    return x


def envelope(x: np.ndarray) -> np.ndarray:
    """10 ms RMS: low-bitrate codecs keep the loudness over time, not the waveform."""
    n = len(x) // (SR // 100)
    return np.sqrt((x[: n * (SR // 100)].reshape(n, -1) ** 2).mean(axis=1))


@pytest.mark.parametrize("name", sorted(CODECS))
def test_codec_keeps_length_and_timing(name):
    x = burst()
    y = codec(x, name, CODECS[name][1][0])  # lowest bitrate: the worst case
    assert len(y) == len(x)
    lag_ms = (correlate(envelope(y), envelope(x)).argmax() - (len(envelope(x)) - 1)) * 10
    assert abs(lag_ms) <= 30  # far inside the ±0.3 s timing budget
    if name == "amr_nb":
        spec = np.abs(np.fft.rfft(y)) ** 2
        assert spec[np.fft.rfftfreq(len(y), 1 / SR) > 4000].sum() < 1e-3 * spec.sum()  # 8 kHz


@pytest.mark.parametrize("beta", [0, 1, 2])
def test_noise_hits_the_target_snr(beta):
    x = burst()
    noise = add_noise(x, 10, beta, np.random.default_rng(1)) - x
    assert 10 * np.log10(np.mean(x**2) / np.mean(noise**2)) == pytest.approx(10, abs=0.01)


def test_augment_is_seeded_keeps_length_and_records_params():
    x = burst()
    seen = set()
    for seed in range(8):
        a, params = augment(x, random.Random(seed))
        b, again = augment(x, random.Random(seed))
        assert params == again and np.array_equal(a, b)  # a resumed run gives the same call
        assert len(a) == len(x) and a.dtype == np.float32 and np.abs(a).max() <= 1
        assert 5 <= params["snr_db"] <= 25 and -12 <= params["gain_db"] <= 0
        assert params["bitrate"] in CODECS[params["codec"]][1]
        seen.add(params["codec"])
    assert seen == set(CODECS)


def test_missing_encoder_fails_before_rendering(monkeypatch):
    monkeypatch.setitem(CODECS, "amr_nb", (["-c:a", "no_such_encoder", "-f", "amr"], ["8k"]))
    with pytest.raises(RuntimeError, match="no_such_encoder"):
        check_codecs()
