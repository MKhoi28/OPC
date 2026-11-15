"""Draft transcripts for new role-play recordings, to be corrected by ear (T23, recording brief).

python -m data_gen.draft samples rp-021 rp-022 ...   # or no ids: every recording without a .txt

Splits each recording at pauses and writes samples/<id>.txt with one phrase per line as
"??: <text>". The "??" is on purpose: roleplay.py refuses the file until someone who was in the call
sets each line to caller/callee, fixes the words and adds the [hook] tags. An existing .txt is
never overwritten.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np

from data_gen.align import SR
from data_gen.render import frame_rms
from data_gen.roleplay import AUDIO, decode

MODEL = "vinai/PhoWhisper-large"
FRAME = SR // 100  # 10 ms
MIN_PAUSE_S = 0.2  # a gap this long ends a phrase: short, since turns on a call follow fast
# (joining two lines by ear is easy, finding where one line splits is not)
MAX_PHRASE_S = 25.0  # Whisper reads at most 30 s
QUIET_DB = 30.0  # quieter than the loud frames by this much = silence
FLOOR_DB = -50.0  # and anything under this is silence, even in a recording of only silence


def phrases(audio: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) sample spans of speech, split at pauses and at MAX_PHRASE_S."""
    db = 20 * np.log10(frame_rms(audio, FRAME) + 1e-9)
    if not len(db):
        return []
    loud = (db > np.percentile(db, 95) - QUIET_DB) & (db > FLOOR_DB)
    spans, start, quiet = [], None, 0
    for i, on in enumerate(loud):
        if on:
            start = i if start is None else start
            quiet = 0
        elif start is not None:
            quiet += 1
            if quiet * FRAME >= MIN_PAUSE_S * SR:
                spans.append((start, i - quiet + 1))
                start, quiet = None, 0
    if start is not None:
        spans.append((start, len(loud) - quiet))
    out = []
    step = int(MAX_PHRASE_S * 100)
    for s, e in spans:
        out += [(a * FRAME, min(e, a + step) * FRAME) for a in range(s, e, step)]
    return [(s, e) for s, e in out if e - s >= SR // 5]  # drop clicks under 0.2 s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src", type=Path)
    ap.add_argument("ids", nargs="*", help="default: every recording without a transcript")
    args = ap.parse_args()

    recordings = {p.stem: p for p in args.src.iterdir() if p.suffix.lower() in AUDIO}
    ids = args.ids or sorted(i for i in recordings if not (args.src / f"{i}.txt").exists())
    todo = []
    for i in ids:
        if i not in recordings:
            raise SystemExit(f"{i}: no {i}.m4a or {i}.mp4 in {args.src}")
        if (args.src / f"{i}.txt").exists():
            print(f"{i}: has a transcript, skipped")
        else:
            todo.append(i)
    if not todo:
        return

    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    processor = WhisperProcessor.from_pretrained(MODEL)
    model = WhisperForConditionalGeneration.from_pretrained(MODEL, torch_dtype=dtype).to(device)
    for i in todo:
        audio = decode(recordings[i])
        lines = []
        for s, e in phrases(audio):
            feats = processor(audio[s:e], sampling_rate=SR, return_tensors="pt").input_features
            with torch.inference_mode():
                ids_ = model.generate(feats.to(device, dtype), language="vi", task="transcribe")
            text = processor.batch_decode(ids_, skip_special_tokens=True)[0]
            # drop PhoWhisper's <unk>, as T26 does for live transcripts
            text = re.sub(r"\s+", " ", re.sub(r"<?\bunk\b>?", "", text)).strip()
            if text:
                lines.append(f"??: {text}")
        (args.src / f"{i}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{i}: {len(lines)} phrases, {len(audio) / SR:.0f} s")


if __name__ == "__main__":
    main()
