"""Word timings inside known phrase bounds by CTC forced alignment (SPEC-data-gen "Dataset format").

The acoustic model is the MMS-300M forced aligner (torchaudio's MMS_FA weights, loaded through
transformers because torchaudio removed forced_align in 2.9); the best path is found here in numpy.
Vietnamese is romanized for it (tone marks dropped, đ -> d), as uroman does for Latin scripts.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

import numpy as np

SR = 16_000
ALIGNER = "MahmoudAshraf/mms-300m-1130-forced-aligner"  # CC-BY-NC 4.0, like MMS_FA (see T22)
ALIGNER_REV = "49402e9577b1158620820667c218cd494cc44486"
BLANK = 0
VOCAB = {c: i for i, c in enumerate("aienoutsrmkldghybpwcvjzf'qx", start=4)}  # vocab.json @ REV

Emit = Callable[[np.ndarray], np.ndarray]  # 16 kHz audio -> log-probs [frames, vocab]


def words(text: str) -> list[str]:
    """Words as the transcript target has them: split on spaces, outer punctuation removed."""
    return [w for w in (re.sub(r"^\W+|\W+$", "", t) for t in text.split()) if w]


def romanize(word: str) -> str:
    """'Đường' -> 'duong'. Digits and symbols have no letters for the aligner: ''."""
    s = unicodedata.normalize("NFD", word.lower().replace("đ", "d"))
    return "".join(c for c in s if c in VOCAB)


def best_path(logp: np.ndarray, tokens: list[int]) -> np.ndarray:
    """Viterbi CTC alignment: for each frame, the index of the token it emits, or -1 (blank)."""
    ext = np.full(2 * len(tokens) + 1, BLANK)
    ext[1::2] = tokens
    can_skip = np.zeros(len(ext), bool)  # blank between two different tokens may be skipped
    can_skip[3::2] = ext[3::2] != ext[1:-2:2]
    score = np.full(len(ext), -np.inf)
    score[:2] = logp[0, ext[:2]]
    back = np.zeros((len(logp), len(ext)), np.int8)
    for t in range(1, len(logp)):
        step = np.concatenate([[-np.inf], score[:-1]])
        skip = np.where(can_skip, np.concatenate([[-np.inf, -np.inf], score[:-2]]), -np.inf)
        cand = np.stack([score, step, skip])
        back[t] = cand.argmax(axis=0)
        score = cand.max(axis=0) + logp[t, ext]
    s = len(ext) - 1 if score[-1] >= score[-2] else len(ext) - 2
    if not np.isfinite(score[s]):
        raise ValueError(f"{len(logp)} frames are too few for {len(tokens)} letters")
    path = np.empty(len(logp), int)
    for t in range(len(logp) - 1, -1, -1):
        path[t] = s
        s -= int(back[t, s])  # int8 minus a large index overflows on NumPy 2
    return np.where(path % 2 == 1, path // 2, -1)


def align_phrase(audio: np.ndarray, text: str, emit: Emit) -> list[dict]:
    """[{"w", "start_s", "end_s"}] relative to the start of `audio` (one phrase)."""
    ws = words(text)
    letters = [romanize(w) for w in ws]
    spans: list[tuple[float, float] | None] = [None] * len(ws)
    if any(letters):
        logp = emit(audio)
        sec = len(audio) / len(logp) / SR  # seconds per frame
        owner = np.array([i for i, r in enumerate(letters) for _ in r])  # token -> word
        token = best_path(logp, [VOCAB[c] for r in letters for c in r])
        word = np.where(token >= 0, owner[np.maximum(token, 0)], -1)  # frame -> word
        for i in np.unique(owner):
            f = np.flatnonzero(word == i)
            spans[i] = (f[0] * sec, (f[-1] + 1) * sec)
    dur, i = len(audio) / SR, 0
    while i < len(ws):  # words without letters share the gap between their neighbours evenly
        j = i
        while j < len(ws) and spans[j] is None:
            j += 1
        if j > i:
            a = spans[i - 1][1] if i else 0.0
            step = ((spans[j][0] if j < len(ws) else dur) - a) / (j - i)
            spans[i:j] = [(a + k * step, a + (k + 1) * step) for k in range(j - i)]
        i = j + 1
    return [{"w": w, "start_s": s, "end_s": e} for w, (s, e) in zip(ws, spans, strict=True)]


def add_words(audio: np.ndarray, phrases: list[dict], emit: Emit) -> None:
    """Fill each phrase's "words" from the call's clean 16 kHz audio (before augmentation)."""
    for p in phrases:
        a = round(p["start_s"] * SR)
        seg = audio[a : round(p["end_s"] * SR)]
        p["words"] = [
            {**w, "start_s": p["start_s"] + w["start_s"], "end_s": p["start_s"] + w["end_s"]}
            for w in align_phrase(seg, p["text"], emit)
        ]


def mms() -> Emit:
    import torch
    from transformers import AutoFeatureExtractor, AutoModelForCTC

    device = "cuda" if torch.cuda.is_available() else "cpu"
    fe = AutoFeatureExtractor.from_pretrained(ALIGNER, revision=ALIGNER_REV)
    model = AutoModelForCTC.from_pretrained(ALIGNER, revision=ALIGNER_REV).to(device).eval()

    @torch.inference_mode()
    def emit(audio: np.ndarray) -> np.ndarray:
        x = fe(audio, sampling_rate=SR, return_tensors="pt").input_values.to(device)
        return model(x).logits[0].float().log_softmax(-1).cpu().numpy()

    return emit
