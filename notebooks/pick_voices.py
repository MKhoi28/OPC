"""Make the T3 reference voices from Common Voice vi: caller.wav/.txt and callee.wav/.txt.

Without --clips it picks a well-voted male and female clip of 4–8 s; listen to both, and rerun
with --clips to swap one you don't like (first = caller, second = callee).

    python notebooks/pick_voices.py <cv-corpus>/vi --out data/voices
    python notebooks/pick_voices.py <cv-corpus>/vi --out data/voices --clips a.mp3,b.mp3
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import soundfile as sf


def clip_seconds(path: Path) -> float:
    info = sf.info(str(path))
    return info.frames / info.samplerate


def auto_pick(rows: list[dict], clips: Path) -> list[dict]:
    picked: list[dict] = []
    for gender in ("male", "female"):  # newer releases write "male_masculine"
        for r in rows:
            if (
                r.get("gender", "").startswith(gender)
                and int(r["up_votes"] or 0) >= 2
                and int(r["down_votes"] or 0) == 0
                and all(r["client_id"] != p["client_id"] for p in picked)
                and 4 <= clip_seconds(clips / r["path"]) <= 8
            ):
                picked.append(r)
                break
        else:
            raise SystemExit(f"no {gender} clip matched; pass --clips")
    return picked


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cv_dir", type=Path, help="the vi folder: has validated.tsv and clips/")
    ap.add_argument("--out", type=Path, default=Path("data/voices"))
    ap.add_argument("--clips", help="two clip file names: caller,callee")
    args = ap.parse_args()

    with open(args.cv_dir / "validated.tsv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    clips = args.cv_dir / "clips"
    if args.clips:
        by_path = {r["path"]: r for r in rows}
        names = args.clips.split(",")
        missing = [n for n in names if n not in by_path]
        if len(names) != 2 or missing:
            raise SystemExit(f"need 2 clip names from validated.tsv; not found: {missing}")
        picked = [by_path[n] for n in names]
    else:
        picked = auto_pick(rows, clips)

    args.out.mkdir(parents=True, exist_ok=True)
    for role, r in zip(("caller", "callee"), picked, strict=True):
        audio, sr = sf.read(str(clips / r["path"]))
        sf.write(args.out / f"{role}.wav", audio, sr)
        (args.out / f"{role}.txt").write_text(r["sentence"].strip(), encoding="utf-8")
        print(
            f"{role}: {r['path']} ({r.get('gender') or '?'}, {len(audio) / sr:.1f} s) "
            f"{r['sentence']}"
        )


if __name__ == "__main__":
    main()
