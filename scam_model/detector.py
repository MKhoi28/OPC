"""Inference API, the contract with live-app (SPEC-model.md "Inference API").

Detector.load() returns the trained network (scam_model/infer.py); StubDetector is the fake for
live-app and frontend work. This module imports no torch, so the stub runs without it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

SR = 16_000
MIN_SAMPLES = SR // 2  # 0.5 s: live-app drops shorter tails
MAX_SAMPLES = SR * 5 // 2  # 2.5 s: a 2 s window plus slack


@dataclass
class Flag:
    phrase: str  # words from this window's transcript
    hook: str  # taxonomy value from data_gen.taxonomy
    score: float  # mean token probability of that hook


@dataclass
class WindowResult:
    index: int
    start_s: float
    end_s: float
    transcript: str
    window_risk: int  # 0–100, this window's evidence alone
    call_risk: int  # 0–100, from call memory
    flags: list[Flag]


@dataclass(frozen=True)
class CallState:
    """Immutable, so a failed analyze() leaves the caller's state usable.

    A caller that skips a silent window, or gets an exception from analyze(), advances the clock
    itself (the model memory stays as it was):
    replace(state, index=state.index + 1, samples=state.samples + len(window)).
    """

    index: int = 0  # index of the next window
    samples: int = 0  # 16 kHz samples seen so far = start of the next window
    words: tuple[str, ...] = ()  # the transcript's last 40 words: the next window's prompt
    memory: Any = field(default=None, compare=False, repr=False)  # GRU state; None = new call


def check_audio(audio: np.ndarray) -> None:
    """Raise ValueError unless audio is a float32 mono window of 0.5–2.5 s at 16 kHz."""
    if not isinstance(audio, np.ndarray) or audio.dtype != np.float32:
        got = getattr(audio, "dtype", type(audio))
        raise ValueError(f"audio must be a float32 ndarray, got {got}")
    if audio.ndim != 1:
        raise ValueError(f"audio must be mono (1-D), got shape {audio.shape}")
    if not MIN_SAMPLES <= len(audio) <= MAX_SAMPLES:
        raise ValueError(f"window must be 0.5–2.5 s at 16 kHz, got {len(audio) / SR:.2f} s")


class Detector:
    """One instance serves every call. Not thread-safe: callers run one analyze() at a time."""

    @classmethod
    def load(cls, path: str, device: str = "auto") -> Detector:
        """path: a stage 1 checkpoint, or the run folder holding best.pt."""
        from scam_model.infer import ScamDetector  # torch and transformers only for the real model

        return ScamDetector.load(path, device)

    def new_call(self) -> CallState:
        return CallState()

    def analyze(self, audio: np.ndarray, state: CallState) -> tuple[WindowResult, CallState]:
        """audio: float32 mono 16 kHz, 0.5–2 s (last window may be short). Raises ValueError on
        bad input."""
        raise NotImplementedError("use Detector.load() or StubDetector")


STUB_SCRIPT = (
    "alô chào anh em gọi từ công an quận ba",
    "tài khoản của anh liên quan đến một vụ rửa tiền",
    "anh phải chuyển tiền vào tài khoản an toàn ngay",
    "không được nói với ai kể cả người nhà",
)
STUB_KEYWORDS = {
    "công an": "authority_impersonation",
    "rửa tiền": "fear_of_loss",
    "chuyển tiền vào tài khoản an toàn": "money_transfer",
    "ngay": "urgency",
    "không được nói với ai": "secrecy",
}
STUB_RISK_STEP = 20  # call risk 20, 40, 60, 80, ...: first ≥ 75 at window index 3


class StubDetector(Detector):
    """Deterministic fake for live-app and frontend work: ignores the audio content, cycles through
    a scripted scam call, flags keywords, and raises call risk by a fixed step per window."""

    def analyze(self, audio: np.ndarray, state: CallState) -> tuple[WindowResult, CallState]:
        check_audio(audio)
        text = STUB_SCRIPT[state.index % len(STUB_SCRIPT)]
        flags = [Flag(k, hook, 0.9) for k, hook in STUB_KEYWORDS.items() if k in text]
        end = state.samples + len(audio)
        result = WindowResult(
            index=state.index,
            start_s=state.samples / SR,
            end_s=end / SR,
            transcript=text,
            window_risk=min(100, 10 + 40 * len(flags)),
            call_risk=min(100, STUB_RISK_STEP * (state.index + 1)),
            flags=flags,
        )
        return result, replace(state, index=state.index + 1, samples=end)
