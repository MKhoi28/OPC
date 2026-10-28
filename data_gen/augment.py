"""Make a rendered call sound like a phone line (SPEC-data-gen step 3): background noise, the
300–3400 Hz phone band, a codec round trip through ffmpeg, and a random volume. Length and sample
rate stay the same, so phrase timings stay valid (AMR shifts audio by ~5 ms)."""

from __future__ import annotations

import random
import subprocess

import numpy as np
from scipy.signal import butter, sosfilt

SR = 16_000
SNR_DB = (5, 25)
NOISE_BETA = (0, 2)  # noise color: 0 white, 1 pink, 2 brown
# shortcut: generated noise only, no recorded street/café noise; add a noise set if T19's
# real-voice test shows errors in noisy calls
GAIN_DB = (-12, 0)
CODECS = {  # name -> (ffmpeg encoder args, bitrates)
    "amr_nb": (  # 2G/3G voice calls: 8 kHz narrowband
        ["-ar", "8000", "-c:a", "libopencore_amrnb", "-f", "amr"],
        ["4.75k", "5.9k", "7.95k", "12.2k"],
    ),
    "opus": (["-c:a", "libopus", "-f", "ogg"], ["12k", "16k", "24k"]),  # app calls (Zalo)
}
PHONE_BAND = butter(4, [300, 3400], btype="band", fs=SR, output="sos")


def augment(audio: np.ndarray, rng: random.Random) -> tuple[np.ndarray, dict]:
    """The phone-line version of a 16 kHz call and the parameters used (for meta.json)."""
    name = rng.choice(sorted(CODECS))
    params = {
        "snr_db": round(rng.uniform(*SNR_DB), 1),
        "noise_beta": round(rng.uniform(*NOISE_BETA), 2),
        "codec": name,
        "bitrate": rng.choice(CODECS[name][1]),
        "gain_db": round(rng.uniform(*GAIN_DB), 1),
    }
    nrng = np.random.default_rng(rng.getrandbits(32))
    x = add_noise(audio, params["snr_db"], params["noise_beta"], nrng)
    x = x / max(1.0, np.abs(x).max())
    if name == "amr_nb":
        x = sosfilt(PHONE_BAND, x)
    x = codec(x, name, params["bitrate"]) * 10 ** (params["gain_db"] / 20)
    return np.clip(x, -1, 1).astype(np.float32), params


def add_noise(x: np.ndarray, snr_db: float, beta: float, nrng: np.random.Generator) -> np.ndarray:
    """Add colored noise snr_db below the call's average power (pauses included)."""
    spec = np.fft.rfft(nrng.standard_normal(len(x)))
    f = np.fft.rfftfreq(len(x))
    noise = np.fft.irfft(spec / np.maximum(f, f[1]) ** (beta / 2), len(x))
    return x + noise * np.sqrt(np.mean(x**2) / np.mean(noise**2) / 10 ** (snr_db / 10))


def codec(x: np.ndarray, name: str, bitrate: str) -> np.ndarray:
    """Encode and decode with a phone codec; cut or padded back to the input length."""
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    raw = ["-f", "s16le", "-ar", str(SR), "-ac", "1"]
    enc = ffmpeg([*raw, "-i", "-", *CODECS[name][0], "-b:a", bitrate, "-"], pcm)
    y = np.frombuffer(ffmpeg(["-i", "-", *raw, "-"], enc), "<i2").astype(np.float32) / 32768
    return np.pad(y[: len(x)], (0, max(0, len(x) - len(y))))


def check_codecs() -> None:
    """Fail before hours of TTS if this ffmpeg build lacks an encoder."""
    for name, (_, bitrates) in CODECS.items():
        codec(np.zeros(SR // 10, np.float32), name, bitrates[0])


def ffmpeg(args: list[str], data: bytes) -> bytes:
    r = subprocess.run(["ffmpeg", "-v", "error", *args], input=data, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout
