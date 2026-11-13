"""Training windows and their targets, from meta.json word timings (SPEC-model "Training").

A word belongs to the window holding its midpoint. A call's risk target is "normal" until the window
with its first hook, and "scam" from there on, so risk rises as evidence appears. Speech without
a scam label (VietMed) is normal throughout (call_label).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

import soundfile as sf

from data_gen.taxonomy import HOOKS
from scam_model.spike import MIN_LAST_WINDOW_S, PROMPT_WORDS, normalize_text

WINDOW_S = 2.0
REAL_SHARE = 0.4  # at most this share of training windows is real speech (SPEC-data-gen)
IGNORE = -100


@dataclass
class Window:
    start_s: float
    end_s: float
    words: list[str]  # normalized like PhoWhisper's own output: lowercase, no punctuation
    hooks: list[str | None]  # per word; None = speech without hook labels
    risk: float  # 1 = scam, 0 = normal


def cut(meta: dict, duration_s: float, offset_s: float = 0.0) -> list[Window]:
    """2 s windows from offset_s on, plus a last partial one of at least 0.5 s."""
    windows: list[Window] = []
    start = offset_s
    while duration_s - start >= MIN_LAST_WINDOW_S:
        windows.append(Window(start, min(start + WINDOW_S, duration_s), [], [], 0.0))
        start += WINDOW_S
    first_hook = float("inf")
    for p in meta["phrases"]:
        for w in p["words"]:
            mid = (w["start_s"] + w["end_s"]) / 2
            if p["hook"] not in (None, "none"):
                first_hook = min(first_hook, mid)
            k = int((mid - offset_s) // WINDOW_S)
            if 0 <= k < len(windows) and (text := normalize_text(w["w"])):
                windows[k].words.append(text)
                windows[k].hooks.append(p["hook"])
    scam = call_label(meta) == "scam"
    for win in windows:
        win.risk = float(scam and first_hook < win.end_s)
    return windows


def call_label(meta: dict) -> str:
    """The call's label, scam or normal. Public speech has no label in the data contract but holds
    no scams (VietMed: doctors and patients), so it trains and scores as normal (T26)."""
    return meta["label"] or "normal"


def prompt_head(prev: list[str], tok) -> list[int]:
    """Decoder input before a window's own text, in the order generate() builds it: the last 40
    words as prompt, then the prefix. Shared by training and the Detector, so they can't drift.

    tok: a WhisperTokenizer set to language="vi", task="transcribe", predict_timestamps=False.
    """
    prev = prev[-PROMPT_WORDS:]
    return (tok.get_prompt_ids(" ".join(prev)).tolist() if prev else []) + list(tok.prefix_tokens)


def targets(windows: list[Window], k: int, tok) -> dict[str, list]:
    """Teacher-forced decoder input for window k and its targets per position: prompt_head(), then
    the window's text, one word at a time."""
    head = prompt_head([word for win in windows[:k] for word in win.words], tok)
    toks: list[int] = []
    hooks: list[int] = []
    for word, hook in zip(windows[k].words, windows[k].hooks, strict=True):
        ids = tok.encode(" " + word, add_special_tokens=False)
        toks += ids
        hooks += [IGNORE if hook is None else HOOKS.index(hook)] * len(ids)
    return {
        "dec_ids": head + toks,
        # each position predicts the next token; only the window's own text is a target
        "labels": [IGNORE] * (len(head) - 1) + toks + [tok.eos_token_id],
        # a token's hook sits on the state that reads that token (h_t in SPEC-model)
        "hooks": [IGNORE] * len(head) + hooks,
        "tok_mask": [False] * len(head) + [True] * len(toks),
    }


@dataclass
class Call:
    dir: Path
    meta: dict
    duration_s: float


def train_calls(roots: list[Path]) -> list[Call]:
    """Every call under <root>/train. Test folders are never read, so they can't be sampled."""
    calls = []
    for root in roots:
        for p in sorted((root / "train").glob("*/meta.json")):
            info = sf.info(str(p.parent / "audio.wav"))
            meta = json.loads(p.read_text(encoding="utf-8"))
            calls.append(Call(p.parent, meta, info.frames / info.samplerate))
    return calls


def sample_calls(calls: list[Call], n: int, rng: random.Random) -> list[Call]:
    """n calls, with real speech capped at REAL_SHARE of the windows. Below the cap real calls keep
    their natural share: repeating a few minutes of audio many times adds no new voices."""
    is_real = [c.meta["source"] != "synthetic" for c in calls]
    real = sum(c.duration_s for c, r in zip(calls, is_real, strict=True) if r)
    synthetic = sum(c.duration_s for c in calls) - real
    # a call adds windows in proportion to its length: real's share = w·real / (w·real + synthetic)
    w = min(1.0, REAL_SHARE * synthetic / ((1 - REAL_SHARE) * real)) if real else 1.0
    return rng.choices(calls, [w if r else 1.0 for r in is_real], k=n)
