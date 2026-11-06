"""Render scripts to audio, phrase by phrase, with natural pauses; time each word on the clean
audio (align.py), then make it sound like a phone line (augment.py). Output: SPEC-data-gen
"Dataset format".

python -m data_gen.render --scripts data/scripts --voices data/voices --out data/synthetic

Runs on a Kaggle GPU (VieNeu-TTS): pip install "vieneu[cuda]", then uninstall torchvision (see
notebooks/tts_trial.py); ffmpeg needs the AMR-NB and Opus encoders. Resumable: calls with a
meta.json are skipped. <voices> holds one reference clip per speaker (<voice_id>.wav, 3–8 s);
every 10th voice is test-only.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
import time
from collections.abc import Callable
from math import gcd
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from data_gen.align import Emit, add_words, mms
from data_gen.augment import augment, check_codecs, ffmpeg

SR = 16_000
TTS = "vieneu-tts-v3-turbo"
SAME_SPEAKER_GAP = (0.05, 0.2)  # T3: fixed long gaps sounded unnatural
TURN_GAP = (0.15, 0.5)
TRIM_DB = -40  # relative to the phrase's loudest 10 ms
PAUSE_DB = -30  # same reference; above TRIM_DB, as a quiet run must also outlast MAX_PAUSE_S
MAX_PAUSE_S = 0.2  # T10 review: TTS left up to 6 s inside a line, which sounded like slow motion
TEMPO = 1.3  # T10 review: lines still sounded slow without those; picked by ear over 1.2
TEST_EVERY = 10  # 1 in 10 voices is test-only; 1 scam + 1 normal call in 20 is a test call

Say = Callable[[str, str], np.ndarray]  # (text, voice_id) -> mono float audio at the engine's rate


def assign(call_id: str, voice_ids: list[str]) -> tuple[str, str, str]:
    """(split, caller voice, callee voice). Test calls only use test voices, so the interim test
    set has unseen voices (SPEC-model "Splits")."""
    idx = int(call_id.rsplit("-", 1)[1])
    pair = idx // 2  # ids alternate scam (even) and normal (odd)
    # normal test calls move 1 pair earlier every other block: the 6 normal patterns cycle with
    # the pair, and a fixed slot every 10 pairs only ever hit 3 of them
    slot = TEST_EVERY - 1 - idx % 2 * (pair // TEST_EVERY % 2)
    split = "test" if pair % TEST_EVERY == slot else "train"
    is_test = [i % TEST_EVERY == TEST_EVERY - 1 for i in range(len(voice_ids))]
    pool = [v for v, t in zip(sorted(voice_ids), is_test, strict=True) if t == (split == "test")]
    if len(pool) < 2:
        raise ValueError(
            f"{call_id} needs 2 {split} voices but the pool has {len(pool)}: add voices "
            f"(every {TEST_EVERY}th is test-only, so ≥ {2 * TEST_EVERY} are needed)"
        )
    caller, callee = random.Random(call_id).sample(pool, 2)
    return split, caller, callee


def frame_rms(audio: np.ndarray, frame: int) -> np.ndarray:
    n = len(audio) // frame
    return np.sqrt((audio[: n * frame].reshape(n, frame) ** 2).mean(axis=1))


def trim(audio: np.ndarray, sr: int) -> np.ndarray:
    """Cut the silence TTS leaves before and after a phrase (in 10 ms steps)."""
    frame = sr // 100
    rms = frame_rms(audio, frame)
    loud = np.flatnonzero(rms > rms.max(initial=0) * 10 ** (TRIM_DB / 20))
    if not len(loud):
        raise ValueError("TTS returned silence")
    return audio[loud[0] * frame : (loud[-1] + 1) * frame]


def shorten_pauses(audio: np.ndarray, sr: int) -> np.ndarray:
    """Cut every pause inside a phrase down to MAX_PAUSE_S, keeping both of its ends."""
    frame = sr // 100
    rms = frame_rms(audio, frame)
    quiet = (rms < rms.max(initial=0) * 10 ** (PAUSE_DB / 20)).astype(int)
    keep = round(MAX_PAUSE_S * 100) // 2  # frames on each side
    mask = np.ones(len(audio), dtype=bool)
    for a, b in np.flatnonzero(np.diff(quiet, prepend=0, append=0)).reshape(-1, 2):
        mask[(a + keep) * frame : max(a + keep, b - keep) * frame] = False
    return audio[mask]


def faster(audio: np.ndarray, sr: int) -> np.ndarray:
    """Speed a phrase up by TEMPO with its pitch kept (ffmpeg atempo)."""
    raw = ["-f", "f32le", "-ar", str(sr), "-ac", "1"]
    pcm = audio.astype("<f4").tobytes()
    return np.frombuffer(ffmpeg([*raw, "-i", "-", "-af", f"atempo={TEMPO}", *raw, "-"], pcm), "<f4")


def render_call(
    script: dict, say: Say, sr: int, voices: dict[str, str], rng: random.Random
) -> tuple[np.ndarray, list[dict]]:
    """16 kHz audio and the script's phrases with start_s/end_s, counted in samples."""
    g = gcd(SR, sr)
    parts, phrases, pos, prev = [], [], 0, None
    for p in script["phrases"]:
        if prev is not None:
            lo, hi = SAME_SPEAKER_GAP if p["speaker"] == prev else TURN_GAP
            parts.append(np.zeros(round(rng.uniform(lo, hi) * SR)))
            pos += len(parts[-1])
        speech = faster(shorten_pauses(trim(say(p["text"], voices[p["speaker"]]), sr), sr), sr)
        speech = resample_poly(speech, SR // g, sr // g)
        parts.append(speech)
        phrases.append({"start_s": pos / SR, "end_s": (pos + len(speech)) / SR, **p})
        pos += len(speech)
        prev = p["speaker"]
    audio = np.concatenate(parts)
    return audio / max(1.0, np.abs(audio).max()), phrases  # scale down only if it would clip


def render_all(
    scripts: Path,
    out: Path,
    say: Say,
    sr: int,
    voice_ids: list[str],
    emit: Emit,
    limit: int | None = None,
) -> tuple[int, int]:
    """Render every script not done yet; return (rendered, failed)."""
    todo = sorted(scripts.glob("syn-*.json"))[:limit]
    plans = {f.stem: assign(f.stem, voice_ids) for f in todo}  # fail before any GPU work
    check_codecs()
    rendered = failed = 0
    for f in todo:
        split, caller, callee = plans[f.stem]
        d = out / split / f.stem
        # a copy left in the other split by an older split rule has that split's voices
        shutil.rmtree(out / ("train" if split == "test" else "test") / f.stem, ignore_errors=True)
        if (d / "meta.json").exists():
            continue
        script = json.loads(f.read_text(encoding="utf-8"))
        voices = {"caller": caller, "callee": callee}
        t0 = time.monotonic()
        try:
            rng = random.Random(f.stem)
            audio, phrases = render_call(script, say, sr, voices, rng)
            add_words(audio, phrases, emit)
            audio, aug = augment(audio, rng)
        except Exception as e:  # one bad call must not end a multi-hour Kaggle run
            failed += 1
            print(f"{f.stem}: FAILED {type(e).__name__}: {e}", flush=True)
            continue
        d.mkdir(parents=True, exist_ok=True)
        sf.write(d / "audio.wav", audio, SR, subtype="PCM_16")
        meta = {
            "call_id": script["call_id"],
            "label": script["label"],
            "pattern": script["pattern"],
            "source": "synthetic",
            "split": split,
            "voices": voices,
            "gen": {**script["gen"], "tts": TTS},
            "augment": aug,
            "phrases": phrases,
        }
        tmp = d / "meta.json.tmp"  # meta.json marks the call done, so write it whole or not at all
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(d / "meta.json")
        rendered += 1
        print(
            f"{f.stem} {split} {script['label']}/{script['pattern']}: {len(audio) / SR:.0f} s"
            f" of audio in {time.monotonic() - t0:.0f} s",
            flush=True,
        )
    for split in ("train", "test"):
        if (out / split).exists():
            write_manifest(out / split)
    return rendered, failed


def write_manifest(d: Path) -> None:
    """Rebuilt from every meta.json, so it stays right across resumed runs."""
    with open(d / "manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["call_id", "label", "pattern", "duration_s", "voice_pair", "source"])
        for meta_path in sorted(d.glob("*/meta.json")):
            m = json.loads(meta_path.read_text(encoding="utf-8"))
            info = sf.info(str(meta_path.parent / "audio.wav"))
            dur = f"{info.frames / info.samplerate:.2f}"
            pair = "+".join(m["voices"].values())  # synthetic: caller+callee
            w.writerow([m["call_id"], m["label"], m["pattern"], dur, pair, m["source"]])


def vieneu(voices: Path) -> tuple[Say, int]:
    try:
        from vieneu import Vieneu
    except ImportError:
        raise SystemExit(
            "VieNeu-TTS is not installed. Rendering runs on a Kaggle GPU:"
            ' pip install "vieneu[cuda]" there (see the top of data_gen/render.py).'
        ) from None

    tts, added = Vieneu(), set()

    def say(text: str, voice_id: str) -> np.ndarray:
        if voice_id not in added:
            tts.add_voice(voice_id, str(voices / f"{voice_id}.wav"))
            added.add(voice_id)
        x = tts.infer(text, voice=voice_id)
        x = x.detach().float().cpu().numpy() if hasattr(x, "detach") else np.asarray(x)
        return x.astype(np.float32).reshape(-1)

    return say, 48_000  # v3 Turbo's documented rate; the SDK exposes no attribute for it


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scripts", type=Path, required=True)
    ap.add_argument("--voices", type=Path, required=True, help="one <voice_id>.wav per speaker")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, help="render only the first N scripts (listening check)")
    args = ap.parse_args()

    voice_ids = sorted(p.stem for p in args.voices.glob("*.wav"))
    say, sr = vieneu(args.voices)
    emit = mms()
    rendered, failed = render_all(args.scripts, args.out, say, sr, voice_ids, emit, args.limit)
    print(f"rendered: {rendered}, failed: {failed}")


if __name__ == "__main__":
    main()
