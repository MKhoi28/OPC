"""Convert the team's role-played calls into the dataset format (SPEC-data-gen, T23).

python -m data_gen.roleplay --src samples --out data/roleplay

Reads <id>.m4a or <id>.mp4, <id>.txt (one phrase per line: "caller: [urgency] Anh chuyển ngay."
or "callee: Dạ."), labels.csv (call_id,label,pattern,split,speakers = caller;callee) and an optional
cuts.csv (call_id,start_s,end_s,reason; end_s may be "end"; times in the original recording).
Everything is validated before any audio is touched, and all problems are reported together.

The whole transcript is aligned to the whole cut recording (align.py), so phrase times come from
their first and last word. No resume: corrected transcripts must replace the earlier output.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter
from math import inf
from pathlib import Path

import numpy as np
import soundfile as sf

from data_gen.align import SR, Emit, align_phrase, mms, words
from data_gen.augment import ffmpeg
from data_gen.check import PATTERNS, SPLITS
from data_gen.render import write_manifest
from data_gen.taxonomy import HOOKS, LABELS

AUDIO = (".m4a", ".mp4")
SOURCE = "roleplay"
LINE = re.compile(r"(caller|callee): (?:\[(\w+)\] )?(\S.*)")


def read_csv(path: Path, columns: tuple[str, ...]) -> list[dict]:
    # utf-8-sig and restval: Excel adds a BOM, and short rows must read as empty, not None
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f, restval="")
        if missing := set(columns) - set(r.fieldnames or ()):
            raise ValueError(f"{path.name} lacks columns: {', '.join(sorted(missing))}")
        return list(r)


def read_transcript(path: Path) -> tuple[list[dict], list[str]]:
    """(phrases, problems) of one transcript file."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return [], [f"{path.name}: not UTF-8, save it as UTF-8"]
    phrases, bad = [], []
    # NFC: some Vietnamese keyboards type decomposed accents, which tokenize differently
    for n, line in enumerate(unicodedata.normalize("NFC", text).splitlines(), 1):
        if not line.strip():
            continue
        at = f"{path.name}:{n}"
        if not (m := LINE.fullmatch(line.strip())):
            bad.append(f"{at}: expected 'caller: [hook] text' or 'callee: text', got {line!r}")
            continue
        hook = m[2] or "none"
        if hook not in HOOKS:
            bad.append(f"{at}: unknown hook {hook!r}")
        if "[" in m[3] or "]" in m[3]:  # a mistyped tag would otherwise count as spoken words
            bad.append(f"{at}: stray bracket in the text: {m[3]!r}")
        if not words(m[3]):
            bad.append(f"{at}: no words in {m[3]!r}")
        phrases.append({"speaker": m[1], "text": m[3], "hook": hook})
    return phrases, bad if phrases or bad else [f"{path.name}: no phrases"]


def read_cuts(src: Path, ids: list[str]) -> tuple[dict[str, list[tuple[float, float]]], list[str]]:
    """({call_id: [(start_s, end_s)]}, problems); end_s is inf for "end"."""
    if not (src / "cuts.csv").exists():
        return {}, []
    cuts: dict[str, list[tuple[float, float]]] = {}
    bad = []
    for n, r in enumerate(read_csv(src / "cuts.csv", ("call_id", "start_s", "end_s")), 2):
        at = f"cuts.csv:{n}"
        if r["call_id"] not in ids:
            bad.append(f"{at}: unknown call {r['call_id']!r}")
        try:
            span = float(r["start_s"]), inf if r["end_s"] == "end" else float(r["end_s"])
        except ValueError:
            bad.append(f"{at}: bad times {r['start_s']!r}, {r['end_s']!r}")
            continue
        if not 0 <= span[0] < span[1]:
            bad.append(f"{at}: bad span {r['start_s']} to {r['end_s']}")
        cuts.setdefault(r["call_id"], []).append(span)
    return cuts, bad


def load(src: Path, out: Path) -> tuple[list[dict], dict]:
    """labels.csv rows with their recording and phrases, plus the cuts. ValueError lists every
    problem, and also output folders the labels no longer explain (dropped or re-split calls)."""
    rows = read_csv(src / "labels.csv", ("call_id", "label", "pattern", "split", "speakers"))
    ids = [r["call_id"] for r in rows]
    files = [p for p in src.iterdir() if p.suffix.lower() in AUDIO]
    recordings = {p.stem: p for p in files}
    bad = []
    if len(recordings) != len(files):
        bad.append("two recordings share an id: keep one of <id>.m4a and <id>.mp4")
    bad += [f"{i}: more than one labels.csv row" for i, n in Counter(ids).items() if n > 1]
    bad += [f"{i}: recording has no labels.csv row" for i in sorted(recordings.keys() - set(ids))]
    for r in rows:
        cid, label = r["call_id"], r["label"]
        r["recording"] = recordings.get(cid)
        r["phrases"] = []
        if not r["recording"]:
            bad.append(f"{cid}: labels.csv row has no recording (.m4a or .mp4)")
        if label not in LABELS:
            bad.append(f"{cid}: unknown label {label!r}")
        elif r["pattern"] not in PATTERNS[label]:
            bad.append(f"{cid}: pattern {r['pattern']!r} doesn't fit label {label!r}")
        if r["split"] not in SPLITS:
            bad.append(f"{cid}: unknown split {r['split']!r}")
        r["nicknames"] = [s.strip() for s in r["speakers"].split(";")]
        if len(set(r["nicknames"])) != 2 or "" in r["nicknames"]:
            bad.append(f"{cid}: speakers must be two nicknames, caller;callee: {r['speakers']!r}")
        if (src / f"{cid}.txt").exists():
            r["phrases"], problems = read_transcript(src / f"{cid}.txt")
            bad += problems
            # T12's risk target starts at the first hook, so an untagged scam would train as normal
            if label == "scam" and r["phrases"] and {p["hook"] for p in r["phrases"]} == {"none"}:
                bad.append(f"{cid}: scam call with no hook tags")
        else:
            bad.append(f"{cid}: no transcript ({cid}.txt)")
    cuts, problems = read_cuts(src, ids)
    bad += problems
    wanted = {(r["split"], r["call_id"]) for r in rows}
    for split in SPLITS:
        for d in (out / split).glob("*"):
            if d.is_dir() and (split, d.name) not in wanted:
                bad.append(f"{d} isn't in labels.csv for {split}: delete it, then rerun")
    if bad:
        raise ValueError("\n".join(bad))
    return rows, cuts


def apply_cuts(x: np.ndarray, spans: list[tuple[float, float]]) -> np.ndarray:
    """Drop spans given in original-recording times, so several spans can't shift each other."""
    dur = len(x) / SR
    keep = np.ones(len(x), bool)
    for start, end in spans:
        if start >= dur:
            raise ValueError(f"cut at {start} s is past the {dur:.1f} s recording")
        keep[round(start * SR) : round(min(end, dur) * SR)] = False
    if not keep.any():
        raise ValueError("cuts remove the whole recording")
    return x[keep]


def decode(path: Path) -> np.ndarray:
    raw = ffmpeg(["-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"], b"")
    return np.frombuffer(raw, "<i2").astype(np.float32) / 32768


def convert(src: Path, out: Path, emit: Emit) -> int:
    """Write every call in labels.csv; return how many. ValueError says what to fix."""
    rows, cuts = load(src, out)
    for r in rows:
        cid = r["call_id"]
        try:
            x = apply_cuts(decode(r["recording"]), cuts.get(cid, []))
            ws = align_phrase(x, " ".join(p["text"] for p in r["phrases"]), emit)
        except (ValueError, RuntimeError) as e:  # RuntimeError: ffmpeg can't read the recording
            raise ValueError(f"{cid}: {e}") from e
        phrases, i = [], 0
        for p in r["phrases"]:
            n = len(words(p["text"]))
            chunk = ws[i : i + n]
            i += n
            phrases.append(
                {"start_s": chunk[0]["start_s"], "end_s": chunk[-1]["end_s"], **p, "words": chunk}
            )
        d = out / r["split"] / cid
        d.mkdir(parents=True, exist_ok=True)
        sf.write(d / "audio.wav", x, SR, subtype="PCM_16")
        meta = {
            "call_id": cid,
            "label": r["label"],
            "pattern": r["pattern"],
            "source": SOURCE,
            "split": r["split"],
            "voices": dict(zip(("caller", "callee"), r["nicknames"], strict=True)),
            "phrases": phrases,
        }
        tmp = d / "meta.json.tmp"  # meta.json appears only when complete (same as render)
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(d / "meta.json")
        print(f"{cid} {r['split']}: {len(phrases)} phrases, {len(x) / SR:.1f} s", flush=True)
    for split in SPLITS:
        if (out / split).exists():
            write_manifest(out / split)
    return len(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("samples"))
    ap.add_argument("--out", type=Path, default=Path("data/roleplay"))
    args = ap.parse_args()
    try:
        load(args.src, args.out)  # before the slow model load, so typos fail in a second
        print(f"calls written: {convert(args.src, args.out, mms())}")
    except (ValueError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
