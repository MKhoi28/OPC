"""Dataset stats and integrity checks (SPEC-data-gen acceptance criteria).

python -m data_gen.check data/synthetic        # or data/real, data/roleplay

Prints counts by split, label, pattern, source, voices and hours; exits 1 on any malformed call,
a stale manifest, or a test speaker who also appears in training.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import soundfile as sf

from data_gen.align import words
from data_gen.taxonomy import HOOKS, NORMAL_PATTERNS, SCAM_PATTERNS

SR = 16_000
SPLITS = ("train", "test")
EPS = 1e-6  # word ends are phrase start + offset, which can round past the phrase end
PATTERNS = {"scam": SCAM_PATTERNS, "normal": NORMAL_PATTERNS, None: (None,)}


def check_call(d: Path, split: str) -> tuple[list[str], dict | None, float]:
    """(problems, meta, duration_s) for one call folder."""
    try:
        m = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        info = sf.info(str(d / "audio.wav"))
    except (OSError, ValueError, RuntimeError) as e:  # missing or unreadable file
        return [f"{type(e).__name__}: {e}"], None, 0.0
    dur = info.frames / info.samplerate
    bad = []
    if (info.samplerate, info.channels, info.subtype) != (SR, 1, "PCM_16"):
        bad.append(f"audio is {info.samplerate} Hz, {info.channels} ch, {info.subtype}")
    if (m.get("call_id"), m.get("split")) != (d.name, split):
        bad.append(f"call_id/split {m.get('call_id')}/{m.get('split')} don't match the folder")
    public = str(m.get("source")).startswith("public:")
    if m.get("source") not in ("synthetic", "roleplay") and not public:
        bad.append(f"unknown source {m.get('source')!r}")
    if m.get("label") is None and not public:
        bad.append("label is null but the source isn't public")
    if m.get("pattern") not in PATTERNS.get(m.get("label"), ()):
        bad.append(f"pattern {m.get('pattern')!r} doesn't fit label {m.get('label')!r}")
    if not m.get("phrases"):
        bad.append("no phrases")
    prev_end = 0.0
    for i, p in enumerate(m.get("phrases", [])):
        at = f"phrase {i}"
        if not prev_end <= p["start_s"] < p["end_s"] <= dur + 1 / SR:
            bad.append(
                f"{at}: {p['start_s']:.3f}-{p['end_s']:.3f} s out of order or past the audio"
            )
        prev_end = p["end_s"]
        if p.get("speaker") not in m.get("voices", {}):
            bad.append(f"{at}: speaker {p.get('speaker')!r} not in voices")
        if p.get("hook") not in (HOOKS if m.get("label") else (None,)):
            bad.append(f"{at}: hook {p.get('hook')!r}")
        ws = p.get("words", [])
        if [w["w"] for w in ws] != words(p["text"]):
            bad.append(f"{at}: words don't match the text")
        times = [t for w in ws for t in (w["start_s"], w["end_s"])]
        if times and not (p["start_s"] - EPS <= times[0] and times == sorted(times)):
            bad.append(f"{at}: word times out of order or before the phrase")
        elif times and times[-1] > p["end_s"] + EPS:
            bad.append(f"{at}: word times past the phrase")
    return bad, m, dur


def check(root: Path) -> list[str]:
    """Print the dataset's stats; return its problems (empty means usable)."""
    problems, voices, names = [], {}, {}
    for split in SPLITS:
        calls = sorted(p for p in (root / split).glob("*") if p.is_dir())
        if not calls:
            continue
        names[split] = {d.name for d in calls}
        metas, hours = [], 0.0
        for d in calls:
            try:
                bad, m, dur = check_call(d, split)
            except (KeyError, TypeError, AttributeError) as e:
                bad, m, dur = [f"malformed meta.json ({type(e).__name__}: {e})"], None, 0.0
            problems += [f"{split}/{d.name}: {b}" for b in bad]
            if m:
                metas.append(m)
                hours += dur / 3600
        try:
            with open(root / split / "manifest.csv", encoding="utf-8", newline="") as f:
                listed = [r["call_id"] for r in csv.DictReader(f)]
        except OSError:
            listed = []
        if listed != [d.name for d in calls if (d / "meta.json").exists()]:
            problems.append(f"{split}/manifest.csv doesn't list exactly the calls on disk")
        voices[split] = {v for m in metas for v in m.get("voices", {}).values()}
        print(f"{split}: {len(metas)} calls, {hours:.1f} h, {len(voices[split])} voices")
        for key in ("label", "pattern", "source"):
            counts = Counter(str(m.get(key)) for m in metas)
            print(f"  {key}: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))
    if shared := voices.get("train", set()) & voices.get("test", set()):
        problems.append(f"test speakers also in train: {', '.join(sorted(shared))}")
    if both := names.get("train", set()) & names.get("test", set()):
        problems.append(f"calls in both train and test: {', '.join(sorted(both))}")
    if not voices:
        problems.append(f"no calls under {root}/train or {root}/test")
    return problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path, help="e.g. data/synthetic")
    problems = check(ap.parse_args().root)
    for p in problems:
        print("PROBLEM", p)
    print(f"{len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
