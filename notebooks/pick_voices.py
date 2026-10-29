"""Make the T10 voice pool from Common Voice vi: one reference clip per speaker.

    python notebooks/pick_voices.py <cv-corpus>/vi --out data/voices

Per speaker, the best-voted validated clip of 4–8 s with no down-votes (invalidated clips are
often unintelligible, T7) becomes <voice_id>.wav; voices.tsv lists each voice's clip, gender and
sentence. Listen to a few and delete any bad one before rendering. Don't change the pool once the
full render has started: render.py makes every 10th voice (sorted) test-only, so a change moves
voices between train and test (check.py would then report a test speaker in train).
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

import soundfile as sf


def clip_seconds(path: Path) -> float:
    info = sf.info(str(path))
    return info.frames / info.samplerate


def pick(rows: list[dict], clips: Path) -> list[dict]:
    """One clip per speaker: the most up-voted one with ≥ 2 up-votes, no down-votes, 4–8 s."""
    picked: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: -int(r["up_votes"] or 0)):
        if (
            r["client_id"] not in picked
            and int(r["up_votes"] or 0) >= 2
            and int(r["down_votes"] or 0) == 0
            and 4 <= clip_seconds(clips / r["path"]) <= 8
        ):
            picked[r["client_id"]] = r
    return list(picked.values())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cv_dir", type=Path, help="the vi folder: has validated.tsv and clips/")
    ap.add_argument("--out", type=Path, default=Path("data/voices"))
    args = ap.parse_args()

    with open(args.cv_dir / "validated.tsv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    clips = args.cv_dir / "clips"
    picked = {f"cv-{r['client_id'][:8]}": r for r in pick(rows, clips)}
    assert len(picked) == len({r["client_id"] for r in picked.values()}), "voice id collision"

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "voices.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["voice_id", "clip", "gender", "seconds", "sentence"])
        for vid, r in sorted(picked.items()):
            audio, sr = sf.read(str(clips / r["path"]))
            sf.write(args.out / f"{vid}.wav", audio, sr)
            w.writerow([vid, r["path"], r.get("gender") or "?", f"{len(audio) / sr:.1f}",
                        r["sentence"].strip()])  # fmt: skip
    genders = Counter(r.get("gender") or "?" for r in picked.values())
    print(f"{len(picked)} voices in {args.out}: {dict(genders)}")


if __name__ == "__main__":
    main()
