"""Convert VietMed (HF leduckhai/VietMed parquet files) into the dataset format (SPEC-data-gen).

python -m data_gen.public data/raw/vietmed/train.parquet data/raw/vietmed/dev.parquet \
    --split train --out data/real
python -m data_gen.public data/raw/vietmed/test.parquet --split test --condition Tel --out data/real

Each recording becomes one call: its utterances back to back in time order (as in the T2 spike,
so WER stays comparable), 8 -> 16 kHz, words aligned (align.py), label null (transcript loss
only). Utterances without text, with unreadable audio, or that fail alignment are skipped and
reported. Resumable: calls with a meta.json are skipped.
"""

from __future__ import annotations

import argparse
import io
import json
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from data_gen.align import Emit, align_phrase, mms
from data_gen.render import write_manifest

SR = 16_000
SOURCE = "public:vietmed"


def utterance(row) -> tuple[np.ndarray, str]:
    """16 kHz mono audio and text of one parquet row; ValueError says why it can't be used."""
    if not isinstance(row.text, str) or not row.text.strip():
        raise ValueError("no transcript")
    try:
        x, sr = sf.read(io.BytesIO(row.audio["bytes"]), dtype="float32")
    except Exception as e:  # soundfile raises LibsndfileError, TypeError, ... on bad bytes
        raise ValueError(f"unreadable audio ({e})") from None
    x = x.mean(axis=1) if x.ndim > 1 else x
    if not len(x):
        raise ValueError("empty audio")
    g = gcd(SR, sr)
    return resample_poly(x, SR // g, sr // g).astype(np.float32), row.text.strip()


def convert(
    parquets: list[Path], split: str, out: Path, emit: Emit, condition: str | None = None
) -> tuple[int, int]:
    """Write one call per recording; return (calls written, utterances skipped)."""
    import pandas as pd

    df = pd.concat([pd.read_parquet(p) for p in parquets], ignore_index=True)
    if condition:
        df = df[df.rec_condition == condition]
    df = df.assign(start=df.audio.map(lambda a: float(Path(a["path"]).stem.split("_")[0])))
    written = skipped = 0
    for name, g in sorted(df.groupby("audio_name"), key=lambda kv: kv[0]):
        d = out / split / f"vietmed-{name}"
        if (d / "meta.json").exists():
            continue
        parts, phrases, pos = [], [], 0
        for row in g.sort_values("start").itertuples():
            try:
                x, text = utterance(row)
                words = align_phrase(x, text, emit)
            except ValueError as e:
                skipped += 1
                print(f"{name} {Path(row.audio['path']).name}: skipped, {e}", flush=True)
                continue
            start = pos / SR
            phrases.append(
                {
                    "start_s": start,
                    "end_s": (pos + len(x)) / SR,
                    "speaker": row.speaker_name,
                    "text": text,
                    "hook": None,
                    "words": [
                        {**w, "start_s": start + w["start_s"], "end_s": start + w["end_s"]}
                        for w in words
                    ],
                }
            )
            parts.append(x)
            pos += len(x)
        if not phrases:
            print(f"{name}: no usable utterances, not written", flush=True)
            continue
        d.mkdir(parents=True, exist_ok=True)
        sf.write(d / "audio.wav", np.concatenate(parts), SR, subtype="PCM_16")
        meta = {
            "call_id": d.name,
            "label": None,
            "pattern": None,
            "source": SOURCE,
            "split": split,
            "voices": {s: s for s in dict.fromkeys(p["speaker"] for p in phrases)},
            "phrases": phrases,
        }
        tmp = d / "meta.json.tmp"  # meta.json marks the call done (same as render)
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(d / "meta.json")
        written += 1
        print(f"{d.name} {split}: {len(phrases)} utterances, {pos / SR / 60:.1f} min", flush=True)
    if (out / split).exists():
        write_manifest(out / split)
    return written, skipped


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("parquets", type=Path, nargs="+")
    ap.add_argument("--split", choices=("train", "test"), required=True)
    ap.add_argument("--condition", help="keep one rec_condition only, e.g. Tel")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    written, skipped = convert(args.parquets, args.split, args.out, mms(), args.condition)
    print(f"calls written: {written}, utterances skipped: {skipped}")


if __name__ == "__main__":
    main()
