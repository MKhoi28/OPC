"""Real conversations for the speech fine-tuning: YouTube talk-show clips (HF
thanhnew2001/VietSuperSpeech) into the dataset format, as speech without scam labels.

python -m data_gen.youtube --out data/youtube               # every video, GPU
python -m data_gen.youtube --out data/youtube --videos 10   # quick trial

The transcripts there were written by another speech model (Zipformer), so a clip is kept only if
PhoWhisper, hearing the whole clip, agrees with its text. The kept clips of one video, back to back
in time order, become one call, which then goes through augment.py's phone line. Resumable: calls
with a meta.json are skipped.

For the transcript only. Never train detection on it: speech without a label counts as a normal
call, and real voices that are always normal teach "real voice = safe" (T26).
"""

from __future__ import annotations

import argparse
import io
import json
import random
import zlib
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import numpy as np
import soundfile as sf

from data_gen.align import SR, Emit, align_phrase, mms
from data_gen.augment import augment, check_codecs
from data_gen.render import write_manifest
from scam_model.spike import normalize_text

HUB = "https://huggingface.co/datasets/thanhnew2001/VietSuperSpeech/resolve/main/"
SOURCE = "public:vietsuperspeech"
CLIPS = 12  # consecutive clips per video, about 13 s each: many voices, and call-like context
MAX_WER = 0.15  # half of the clips pass; past it the differences stop being small slips
MAX_ASCII = 0.4  # words without a Vietnamese letter; above it (English talk) no clip ever agreed

Hear = Callable[[list[np.ndarray]], list[str]]  # 16 kHz clips -> their transcripts
Fetch = Callable[[str], bytes]  # path in the dataset -> file content


def pick(rows: list[dict], clips: int = CLIPS) -> dict[str, list[dict]]:
    """{video: a run of consecutive clips}, without the clips that are mostly English."""
    videos = defaultdict(list)
    for r in rows:
        ws = r["text"].split()
        if ws and sum(w.isascii() for w in ws) / len(ws) <= MAX_ASCII:
            videos[r["source"]].append(r)
    runs = {}
    for name in sorted(videos):
        run = sorted(videos[name], key=lambda r: r["audio"])  # file names end in _seg000, _seg001
        i = random.Random(name).randrange(max(1, len(run) - clips + 1))
        runs[name] = run[i : i + clips]
    return runs


def agrees(text: str, heard: str) -> bool:
    import jiwer

    text, heard = normalize_text(text), normalize_text(heard)
    return bool(text) and jiwer.wer(text, heard) <= MAX_WER


def convert(videos: dict[str, list[dict]], out: Path, fetch: Fetch, hear: Hear, emit: Emit) -> int:
    """Write one call per video to <out>/train; return the seconds of speech written."""
    folder = lambda name: out / "train" / f"yt-{zlib.crc32(name.encode()):08x}"  # noqa: E731
    todo = [(n, rows) for n, rows in videos.items() if not (folder(n) / "meta.json").exists()]
    total, files = 0.0, {}
    with ThreadPoolExecutor(8) as pool:
        for i, (name, rows) in enumerate(todo):
            for n, rs in todo[i : i + 3]:  # two videos ahead, so the GPU doesn't wait for them
                if n not in files:
                    files[n] = [pool.submit(fetch, r["audio"]) for r in rs]
            d = folder(name)
            clips, texts = [], []
            for r, f in zip(rows, files.pop(name), strict=True):
                try:
                    clips.append(sf.read(io.BytesIO(f.result()), dtype="float32")[0])
                except (OSError, sf.LibsndfileError) as e:  # one bad file mustn't cost the night
                    print(f"{r['audio']}: skipped, {e}", flush=True)
                    continue
                texts.append(normalize_text(r["text"]))
            parts, phrases, pos = [], [], 0
            for x, text, heard in zip(clips, texts, hear(clips) if clips else [], strict=True):
                if not agrees(text, heard):
                    continue
                try:
                    words = align_phrase(x, text, emit)
                except ValueError:  # too few frames for the text: a wrong transcript
                    continue
                start = pos / SR
                phrases.append(
                    {
                        "start_s": start,
                        "end_s": (pos + len(x)) / SR,
                        "speaker": "mixed",  # host and guests: the dataset has no speaker labels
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
            print(f"{i + 1}/{len(todo)} {d.name}: {len(phrases)} of {len(rows)} clips", flush=True)
            if not phrases:
                continue
            audio, params = augment(np.concatenate(parts), random.Random(name))
            d.mkdir(parents=True, exist_ok=True)
            sf.write(d / "audio.wav", audio, SR, subtype="PCM_16")
            meta = {
                "call_id": d.name,
                "label": None,
                "pattern": None,
                "source": SOURCE,
                "split": "train",
                "voices": {"mixed": "mixed"},
                "augment": params,
                "video": name,
                "phrases": phrases,
            }
            tmp = d / "meta.json.tmp"  # meta.json marks the call done (same as render)
            tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(d / "meta.json")
            total += pos / SR
    if (out / "train").exists():
        write_manifest(out / "train")
    return total


def hub() -> Fetch:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util import Retry

    # Hugging Face answers 429 past its request limit, with the time to wait in Retry-After
    retry = Retry(total=8, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=retry))

    def fetch(path: str) -> bytes:
        r = s.get(HUB + quote(path), timeout=60)
        r.raise_for_status()
        return r.content

    return fetch


def phowhisper() -> Hear:
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    from scam_model.net import BACKBONE

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    proc = WhisperProcessor.from_pretrained(BACKBONE)
    model = WhisperForConditionalGeneration.from_pretrained(BACKBONE, torch_dtype=dtype)
    model.to(device).eval()

    @torch.inference_mode()
    def hear(clips: list[np.ndarray]) -> list[str]:
        mel = proc.feature_extractor(clips, sampling_rate=SR, return_tensors="pt").input_features
        ids = model.generate(
            mel.to(device, dtype), language="vi", task="transcribe", max_new_tokens=200
        )
        return proc.batch_decode(ids, skip_special_tokens=True)

    return hear


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--videos", type=int, help="only N videos (trial)")
    args = ap.parse_args()
    check_codecs()  # before minutes of downloads and model loading
    fetch = hub()
    videos = pick(json.loads(fetch("train.json")))
    if args.videos:
        videos = dict(random.Random(0).sample(sorted(videos.items()), args.videos))
    seconds = convert(videos, args.out, fetch, phowhisper(), mms())
    print(f"written: {seconds / 3600:.1f} h of speech")


if __name__ == "__main__":
    main()
