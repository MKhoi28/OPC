"""Fine-tune PhoWhisper's transcript on 2 s phone windows with LoRA (SPEC-model stage 2, transcript
loss only; the heads are trained afterwards by train.py --backbone).

python -m scam_model.finetune --data data/synthetic data/real data/youtube --out runs/asr1
python -m scam_model.finetune --data ... --out runs/timing --steps 200   # timing run

Every ROUND steps it measures WER on the first 10 min of the VietMed val call, streamed as in the
live app, and keeps the best LoRA weights. It stops after --hours of training (all runs of <out>
together) or --steps, then writes <out>/backbone/, a normal PhoWhisper folder with the best weights
merged in. A stopped run resumes from <out>/last.pt.
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
import time
from pathlib import Path

import jiwer
import numpy as np
import soundfile as sf
import torch
from torch import Tensor
from torch.nn.utils.rnn import pad_sequence

from scam_model.net import BACKBONE, token_loss
from scam_model.spike import SR, transcribe_stream
from scam_model.train import is_val
from scam_model.windows import IGNORE, WINDOW_S, Call, Window, cut, prompt_head, train_calls

RANK = 16
TOP_ENCODER_LAYERS = 4  # plus every decoder layer; below them the encoder needs no gradients
BATCH = 16
MICRO = 4  # windows on the GPU at once: 4.8 GB. All 16 would need about 14, too near a T4's 15
LR = 3e-4
WARMUP = 200
ROUND = 500  # steps between WER checks and checkpoints
# Higher than windows.REAL_SHARE: that cap protects the risk heads, for which real voices are only
# ever normal. There is no risk loss here, and real speech is what the transcript gets wrong.
REAL_SHARE = 0.7
VAL_S = 600


def add_lora(whisper):
    """The model with LoRA on the attention of the decoder and of the top encoder layers. `whisper`
    itself is changed in place, so it keeps working with generate()."""
    from peft import LoraConfig, get_peft_model

    n = whisper.config.encoder_layers
    top = "|".join(str(i) for i in range(max(0, n - TOP_ENCODER_LAYERS), n))
    attention = r"(self_attn|encoder_attn)\.(q_proj|k_proj|v_proj|out_proj)"
    where = rf".*(decoder\.layers\.\d+|encoder\.layers\.({top}))\.{attention}"
    return get_peft_model(
        whisper, LoraConfig(r=RANK, lora_alpha=2 * RANK, lora_dropout=0.05, target_modules=where)
    )


Item = tuple[Call, list[Window], int]  # window k of a call's windows


def windows(calls: list[Call], rng: random.Random) -> tuple[list[Item], list[Item]]:
    """Every window of every call, (real, synthetic), at a new random 0–2 s offset per call."""
    real, synthetic = [], []
    for c in calls:
        ws = cut(c.meta, c.duration_s, rng.uniform(0, WINDOW_S))
        kind = synthetic if c.meta["source"] == "synthetic" else real
        kind += [(c, ws, k) for k in range(len(ws))]
    return real, synthetic


def draw(real: list[Item], synthetic: list[Item], n: int, rng: random.Random) -> list[Item]:
    share = REAL_SHARE if real and synthetic else float(bool(real))
    return [rng.choice(real if rng.random() < share else synthetic) for _ in range(n)]


def example(ws: list[Window], k: int, tok) -> tuple[list[int], list[int]]:
    """Decoder input and labels for window k, written the way PhoWhisper itself writes: no space
    before the first word and a full stop at the end. windows.targets() has neither, which is fine
    for the heads' inputs, but as labels it would train the format instead of the words."""
    head = prompt_head([w for win in ws[:k] for w in win.words], tok)
    own = tok.encode(" ".join(ws[k].words) + ".", add_special_tokens=False)
    # each position predicts the next token; the prompt is no target
    return head + own, [IGNORE] * (len(head) - 1) + own + [tok.eos_token_id]


def collate(items: list[Item], fe, tok) -> tuple[Tensor, Tensor, Tensor]:
    """-> mel (B, mels, 3000), decoder input ids (B, T), labels (B, T; IGNORE = no loss)."""
    audio, ids, labels = [], [], []
    for call, ws, k in items:
        a, b = round(ws[k].start_s * SR), round(ws[k].end_s * SR)
        audio.append(sf.read(call.dir / "audio.wav", start=a, stop=b, dtype="float32")[0])
        x, y = example(ws, k, tok)
        ids.append(torch.tensor(x))
        labels.append(torch.tensor(y))
    mel = fe(audio, sampling_rate=SR, return_tensors="pt").input_features  # padded to 30 s
    # right padding: the decoder is causal, so real positions never see it
    return (
        mel,
        pad_sequence(ids, batch_first=True, padding_value=tok.eos_token_id),
        pad_sequence(labels, batch_first=True, padding_value=IGNORE),
    )


def loss_on(model, batch: tuple[Tensor, Tensor, Tensor], device: str) -> Tensor:
    mel, ids, labels = (t.to(device) for t in batch)
    with torch.autocast(device, torch.float16, enabled=device == "cuda"):
        logits = model(input_features=mel, decoder_input_ids=ids, use_cache=False).logits
    return token_loss(logits.float(), labels)


def val_clip(calls: list[Call]) -> tuple[np.ndarray, str] | None:
    """The first VAL_S seconds of the VietMed val call, and its words."""
    for c in calls:
        if is_val(c.dir.name) and c.meta["source"] == "public:vietmed":
            audio, _ = sf.read(c.dir / "audio.wav", stop=VAL_S * SR, dtype="float32")
            return audio, " ".join(w for win in cut(c.meta, len(audio) / SR) for w in win.words)
    return None


def wer(whisper, proc, clip: tuple[np.ndarray, str]) -> float:
    whisper.eval()
    text, _ = transcribe_stream(whisper, proc, clip[0], WINDOW_S, 0.0, 30.0)
    whisper.train()
    return jiwer.wer(clip[1], " ".join(w for w in text.split() if w != "unk"))  # as in infer.py


def lora_state(model) -> dict:
    return {k: p.detach().cpu().clone() for k, p in model.named_parameters() if p.requires_grad}


def fit(whisper, proc, calls: list[Call], out: Path, steps: int, hours: float, device: str,
        every: int = ROUND, batch: int = BATCH, seed: int = 0) -> None:  # fmt: skip
    """Train the LoRA weights; best.pt keeps the ones with the lowest val WER."""
    clip = val_clip(calls)
    train = [c for c in calls if not is_val(c.dir.name)]
    hours_of = lambda xs: sum(c.duration_s for c in xs) / 3600  # noqa: E731
    real = [c for c in train if c.meta["source"] != "synthetic"]
    print(f"{len(train)} train calls, {hours_of(train):.1f} h, {hours_of(real):.1f} h of it real;"
          f" val clip: {'yes' if clip else 'none, so the last weights are kept'}",
          flush=True)  # fmt: skip
    torch.manual_seed(seed)
    model = add_lora(whisper).to(device).train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=LR)
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")
    rng, step, spent, best = random.Random(seed), 0, 0.0, float("inf")
    out.mkdir(parents=True, exist_ok=True)
    log = out / "log.csv"
    if (out / "last.pt").exists():
        s = torch.load(out / "last.pt", weights_only=False)
        model.load_state_dict(s["lora"], strict=False)
        opt.load_state_dict(s["opt"])
        scaler.load_state_dict(s["scaler"])
        rng.setstate(s["rng"])
        torch.set_rng_state(s["torch_rng"])
        step, spent, best = s["step"], s["spent"], s["best"]
        print(f"resumed at step {step}, {spent:.1f} h", flush=True)
    else:
        start = wer(whisper, proc, clip) if clip else float("nan")
        log.write_text(f"step,hours,train_loss,val_wer\n0,0.00,,{start:.4f}\n")
        print(f"untuned: val WER {100 * start:.1f}%", flush=True)

    def progress() -> float:  # 0 -> 1, by whichever limit comes first
        return max(step / steps, spent / hours)

    while progress() < 1:
        pool, total, n = windows(train, rng), 0.0, 0
        while n < every and progress() < 1:
            t0 = time.monotonic()
            for g in opt.param_groups:  # warm-up, then linear decay to 0 at the end of the budget
                g["lr"] = LR * min((step + 1) / WARMUP, 1 - progress())
            items = draw(*pool, batch, rng)
            opt.zero_grad()
            for i in range(0, batch, MICRO):
                part = collate(items[i : i + MICRO], proc.feature_extractor, proc.tokenizer)
                loss = loss_on(model, part, device) * len(part[0]) / batch
                scaler.scale(loss).backward()
                total += loss.item()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt)
            scaler.update()
            step, n, spent = step + 1, n + 1, spent + (time.monotonic() - t0) / 3600
            if n % 50 == 0:
                left = (1 / progress() - 1) * spent
                print(f"step {step}: loss {total / n:.3f}, {spent / step * 3600:.2f} s/step,"
                      f" about {left:.1f} h left", flush=True)  # fmt: skip
        w = wer(whisper, proc, clip) if clip else float("nan")
        print(f"step {step}: train loss {total / n:.3f}, val WER {100 * w:.1f}%", flush=True)
        state = lora_state(model)
        if not clip or w < best:
            best = w
            torch.save({"lora": state, "step": step, "val_wer": w}, out / "best.pt.tmp")
            (out / "best.pt.tmp").replace(out / "best.pt")
        torch.save({"lora": state, "opt": opt.state_dict(), "scaler": scaler.state_dict(),
                    "rng": rng.getstate(), "torch_rng": torch.get_rng_state(),
                    "step": step, "spent": spent, "best": best}, out / "last.pt.tmp")  # fmt: skip
        (out / "last.pt.tmp").replace(out / "last.pt")
        with open(log, "a", newline="") as f:
            csv.writer(f).writerow([step, f"{spent:.2f}", f"{total / n:.4f}", f"{w:.4f}"])


def processor_files() -> list[Path]:
    """PhoWhisper's own tokenizer and feature extractor files. Training doesn't change them, and
    transformers 5 would save them in a layout that 4.x can't load (Kaggle trains, a laptop serves).
    """
    from huggingface_hub import snapshot_download

    names = ["preprocessor_config.json", "tokenizer*.json", "special_tokens_map.json",
             "added_tokens.json", "normalizer.json", "vocab.json", "merges.txt"]  # fmt: skip
    folder = Path(snapshot_download(BACKBONE, allow_patterns=names))
    return [p for n in names for p in folder.glob(n)]


def export(whisper, files: list[Path], out: Path) -> None:
    """best.pt merged into a fresh fp32 `whisper` -> <out>/backbone/, fp16 as the live app runs."""
    model = add_lora(whisper)
    lora = torch.load(out / "best.pt")["lora"]
    if missing := {k for k, p in model.named_parameters() if p.requires_grad} ^ lora.keys():
        raise ValueError(f"{out / 'best.pt'} doesn't match the model: {sorted(missing)[:3]}")
    model.load_state_dict(lora, strict=False)
    model.merge_and_unload().half().save_pretrained(out / "backbone")
    for p in files:
        shutil.copy(p, out / "backbone")


def main() -> None:
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, nargs="+", required=True, help="roots; reads <root>/train")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--steps", type=int, default=20_000)
    ap.add_argument("--hours", type=float, default=5.0, help="training time, WER checks excluded")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    load = WhisperForConditionalGeneration.from_pretrained
    files = processor_files()
    proc = WhisperProcessor.from_pretrained(BACKBONE)
    proc.tokenizer.set_prefix_tokens(language="vi", task="transcribe", predict_timestamps=False)
    whisper = load(BACKBONE, torch_dtype=dtype)  # frozen in fp16; peft keeps LoRA in fp32
    calls = train_calls(args.data)
    fit(whisper, proc, calls, args.out, args.steps, args.hours, device)
    del whisper
    export(load(BACKBONE, torch_dtype=torch.float32), files, args.out)
    print(f"best weights merged into {args.out / 'backbone'}")


if __name__ == "__main__":
    main()
