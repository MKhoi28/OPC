"""T2 spike: which PhoWhisper size and input setup gets closest to 10% WER on 2 s windows, how fast.

Measurement script for the backbone decision (SPEC-model.md, result in runs/spike/report.md).
normalize_text moves into evaluate.py (T19); set_encoder_seconds and merge_overlap only serve the
trimmed and left-context variants that T2 rejected.

    python -m scam_model.spike --sizes small,medium --trim-sizes small --minutes 30
"""

from __future__ import annotations

import argparse
import io
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SR = 16_000
POS_PER_S = 50  # Whisper encoder positions per second: 100 mel frames/s, conv stride 2
PROMPT_WORDS = 40  # ≈ 100 tokens of previous transcript as the decoder prompt
MAX_NEW_TOKENS = 64
MIN_LAST_WINDOW_S = 0.5  # same flush rule as live-app: shorter tails are dropped
WARMUP_WINDOWS = 3  # excluded from latency stats (CUDA init, kernel autotune)

# (encoder input, left context s, previous-transcript prompt); "full" = whole utterances, the
# no-windowing upper bound. Trimmed is zero-shot here (not fine-tuned), so it only runs for
# --trim-sizes as a diagnostic.
VARIANTS = [
    ("full", 0.0, False),
    ("padded", 0.0, True),
    ("padded", 0.5, True),
    ("padded", 0.5, False),
    ("trimmed", 0.5, True),
    ("trimmed", 0.5, False),
]


@dataclass
class Stream:
    name: str
    audio: np.ndarray  # float32 mono 16 kHz, utterances back to back
    reference: str  # normalized
    segments: list[np.ndarray] = field(repr=False, default_factory=list)


def normalize_text(s: str) -> str:
    """WER normalization from SPEC-model.md: NFC, lowercase, no punctuation."""
    # NFC first: \w doesn't match the combining marks of decomposed Vietnamese diacritics
    s = unicodedata.normalize("NFC", s).lower()
    return " ".join(re.sub(r"[^\w\s]|_", " ", s).split())


def merge_overlap(prev: list[str], new: list[str], max_k: int = 8) -> list[str]:
    """Drop the head of `new` that repeats the tail of `prev` (left context is heard twice)."""
    for k in range(min(max_k, len(prev), len(new)), 0, -1):
        if prev[-k:] == new[:k]:
            return new[k:]
    return new


def set_encoder_seconds(model, seconds: float, full_pos) -> None:
    """Make the encoder take `seconds` of audio instead of Whisper's fixed 30 s.

    Slices the sinusoidal position table; WhisperEncoder.forward's length check and generate()'s
    short-form detection both read config.max_source_positions.
    """
    import torch

    n = int(round(seconds * POS_PER_S))
    enc = model.get_encoder()
    emb = torch.nn.Embedding(n, full_pos.shape[1], device=full_pos.device, dtype=full_pos.dtype)
    emb.weight.data.copy_(full_pos[:n])
    emb.requires_grad_(False)
    enc.embed_positions = emb
    enc.max_source_positions = n
    enc.config.max_source_positions = n
    model.config.max_source_positions = n


def load_vietmed(parquet: Path, condition: str, minutes: float) -> list[Stream]:
    """Rebuild whole recordings from VietMed utterances (file names hold start_end seconds)."""
    import pandas as pd
    import soundfile as sf
    from scipy.signal import resample_poly

    df = pd.read_parquet(parquet)
    df = df[df.rec_condition == condition].copy()
    df["start"] = df.audio.map(lambda a: float(Path(a["path"]).stem.split("_")[0]))
    streams, total_s = [], 0.0
    for name, g in sorted(df.groupby("audio_name"), key=lambda kv: kv[0]):
        segs, texts = [], []
        for a, text in zip(g.sort_values("start").audio, g.sort_values("start").text, strict=True):
            x, sr = sf.read(io.BytesIO(a["bytes"]), dtype="float32")
            if x.ndim > 1:
                x = x.mean(axis=1)
            if sr != SR:
                x = resample_poly(x, SR, sr).astype(np.float32)
            segs.append(x)
            texts.append(normalize_text(text))
            total_s += len(x) / SR
            if total_s >= minutes * 60:
                break
        streams.append(Stream(name, np.concatenate(segs), " ".join(texts), segs))
        if total_s >= minutes * 60:
            break
    return streams


def _features(processor, audio: np.ndarray, seconds: float, model):
    fe = processor.feature_extractor
    f = fe(audio, sampling_rate=SR, max_length=int(round(seconds * SR)), return_tensors="pt")
    return f.input_features.to(model.device, model.dtype)


def _decode_new(tokenizer, ids, sot_id: int) -> str:
    # generate() echoes the prompt in some transformers versions; keep what follows the last SOT
    ids = ids.tolist()
    if sot_id in ids:
        ids = ids[len(ids) - ids[::-1].index(sot_id) :]
    return tokenizer.decode(ids, skip_special_tokens=True)


def _generate(model, processor, feats, prompt_words: list[str]):
    import torch

    prompt = None
    if prompt_words:
        prompt = processor.get_prompt_ids(" ".join(prompt_words), return_tensors="pt")
        prompt = prompt.to(model.device)
    with torch.inference_mode():
        out = model.generate(
            feats,
            prompt_ids=prompt,
            language="vi",
            task="transcribe",
            max_new_tokens=MAX_NEW_TOKENS,
        )
    sot_id = processor.tokenizer.convert_tokens_to_ids("<|startoftranscript|>")
    return normalize_text(_decode_new(processor.tokenizer, out[0], sot_id)).split()


def _sync(model) -> None:
    import torch

    if model.device.type == "cuda":
        torch.cuda.synchronize()


def transcribe_stream(model, processor, audio, window_s, context_s, encoder_s, prompt=True):
    """Live-style pass: fixed windows in order, previous transcript as prompt.

    Returns the transcript and per-window latencies.
    """
    win, ctx = int(window_s * SR), int(context_s * SR)
    words: list[str] = []
    latencies = []
    for start in range(0, len(audio), win):
        if start and len(audio) - start < MIN_LAST_WINDOW_S * SR:
            break
        t0 = time.perf_counter()
        feats = _features(processor, audio[max(0, start - ctx) : start + win], encoder_s, model)
        new = _generate(model, processor, feats, words[-PROMPT_WORDS:] if prompt else [])
        _sync(model)
        latencies.append(time.perf_counter() - t0)
        words += merge_overlap(words, new) if start and ctx else new
    return " ".join(words), latencies


def transcribe_utterances(model, processor, segments):
    """Upper bound: each whole utterance, padded to 30 s, no prompt."""
    words, latencies = [], []
    for seg in segments:
        t0 = time.perf_counter()
        words += _generate(model, processor, _features(processor, seg, 30.0, model), [])
        _sync(model)
        latencies.append(time.perf_counter() - t0)
    return " ".join(words), latencies


def run_variant(model, processor, streams, full_pos, mode, context_s, prompt, window_s) -> dict:
    import jiwer

    encoder_s = 30.0 if mode in ("full", "padded") else window_s + context_s
    set_encoder_seconds(model, encoder_s, full_pos)
    hyps, lat = [], []
    for s in streams:
        if mode == "full":
            text, ls = transcribe_utterances(model, processor, s.segments)
        else:
            text, ls = transcribe_stream(
                model, processor, s.audio, window_s, context_s, encoder_s, prompt
            )
        hyps.append(text)
        lat += ls[WARMUP_WINDOWS:] if len(ls) > WARMUP_WINDOWS else ls
    refs = [s.reference for s in streams]
    audio_s = sum(len(s.audio) for s in streams) / SR
    return {
        "mode": mode,
        "context_s": context_s,
        "prompt": prompt,
        "encoder_s": encoder_s,
        "wer": jiwer.wer(refs, hyps),
        "mean_ms": 1000 * float(np.mean(lat)),
        "p95_ms": 1000 * float(np.percentile(lat, 95)),
        "rtf": float(np.sum(lat)) / audio_s,
        "hyps": hyps,
    }


def write_report(records: list[dict], streams: list[Stream], out: Path) -> None:
    audio_min = sum(len(s.audio) for s in streams) / SR / 60
    lines = [
        "# T2 spike report",
        "",
        f"Data: VietMed test, `Tel` condition, {len(streams)} recordings, {audio_min:.1f} min, "
        "8 kHz phone audio resampled to 16 kHz. WER is call-level, normalized (NFC, lowercase, "
        "no punctuation). Latency = features + generate per window (per utterance for `full`), "
        f"fp16, first {WARMUP_WINDOWS} windows excluded. Window = 2 s.",
        "",
        "| size | input | left ctx | prompt | encoder s | WER | mean ms | p95 ms | RTF |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        lines.append(
            f"| {r['size']} | {r['mode']} | {r['context_s']:.1f} | "
            f"{'yes' if r['prompt'] else 'no'} | {r['encoder_s']:.1f} | "
            f"{100 * r['wer']:.1f}% | {r['mean_ms']:.0f} | {r['p95_ms']:.0f} | {r['rtf']:.2f} |"
        )
    lines += ["", "## Sample (first recording, first 60 words)", ""]
    lines.append(f"- **reference:** {_head(streams[0].reference)}")
    for r in records:
        label = f"{r['size']} / {r['mode']} / ctx {r['context_s']} / prompt {r['prompt']}"
        lines.append(f"- **{label}:** {_head(r['hyps'][0])}")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _head(text: str, n: int = 60) -> str:
    return " ".join(text.split()[:n])


def main() -> None:
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parquet", type=Path, default=Path("data/raw/vietmed/test.parquet"))
    ap.add_argument("--condition", default="Tel")
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--sizes", default="small,medium,large")
    ap.add_argument("--trim-sizes", default="small", help="sizes that also run trimmed variants")
    ap.add_argument("--window", type=float, default=2.0)
    ap.add_argument("--out", type=Path, default=Path("runs/spike"))
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    args.out.mkdir(parents=True, exist_ok=True)
    results_path = args.out / "results.jsonl"
    done = []  # resume: variants already in results.jsonl are skipped
    if results_path.exists():
        done = [json.loads(line) for line in results_path.open(encoding="utf-8")]

    streams = load_vietmed(args.parquet, args.condition, args.minutes)
    audio_min = sum(len(s.audio) for s in streams) / SR / 60
    print(f"{len(streams)} recordings, {audio_min:.1f} min, device={device}", flush=True)

    for size in args.sizes.split(","):
        todo = [
            v
            for v in VARIANTS
            if (v[0] != "trimmed" or size in args.trim_sizes.split(","))
            and not any(_same(d, size, v) for d in done)
        ]
        if not todo:
            continue
        name = f"vinai/PhoWhisper-{size}"
        model = WhisperForConditionalGeneration.from_pretrained(name, torch_dtype=dtype).to(device)
        model.eval()
        processor = WhisperProcessor.from_pretrained(name)
        full_pos = model.get_encoder().embed_positions.weight.detach().clone()
        for mode, ctx, prompt in todo:
            r = run_variant(model, processor, streams, full_pos, mode, ctx, prompt, args.window)
            r = {"size": size, **r}
            done.append(r)
            with results_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(
                f"{size:6s} {mode:7s} ctx={ctx:.1f} prompt={prompt!s:5s} WER={100 * r['wer']:.1f}% "
                f"mean={r['mean_ms']:.0f}ms p95={r['p95_ms']:.0f}ms",
                flush=True,
            )
            write_report(done, streams, args.out)
        del model
        torch.cuda.empty_cache()
    write_report(done, streams, args.out)


def _same(record: dict, size: str, variant: tuple[str, float, bool]) -> bool:
    key = (record["size"], record["mode"], record["context_s"], record.get("prompt"))
    return key == (size, *variant)


if __name__ == "__main__":
    main()
