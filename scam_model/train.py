"""Stage 1 training (decision 19): the backbone is frozen, so its outputs per window are cached once
and the heads train on the cache (SPEC-model "Training").

python -m scam_model.train --data data/synthetic data/roleplay --cache cache --out runs/s1

Step 1 caches every train call not cached yet: GPU, one file per call, so a stopped run resumes.
Step 2 trains the heads and resumes from <out>/last.pt. --limit N caches N calls and stops, to time
the backbone before the full run.
--backbone runs/asr1/backbone trains the heads for a fine-tuned speech model (finetune.py).
"""

from __future__ import annotations

import argparse
import csv
import random
import time
import zlib
from pathlib import Path

import soundfile as sf
import torch
from torch import Tensor
from torch.nn.utils.rnn import pad_sequence

from data_gen.taxonomy import HOOKS
from scam_model.net import BACKBONE, SAMPLES_PER_FRAME, ScamWhisper, risk_loss, token_loss
from scam_model.spike import SR
from scam_model.windows import IGNORE, Call, call_label, cut, sample_calls, targets, train_calls

VAL_PCT = 15  # SPEC-model: 85/15 train/val by call
BATCH_CALLS = 16
LAM, MU = 0.5, 1.0  # SPEC-model; no transcript loss: a frozen backbone has nothing to train
LR = 1e-3
ALERT = 75  # same threshold as live-app


def is_val(call_id: str) -> bool:
    """Fixed by the id, so calls added later (role-play) don't move the others."""
    return zlib.crc32(call_id.encode()) % 100 < VAL_PCT


# ---- step 1: cache ----------------------------------------------------------------------------


def cache_call(net: ScamWhisper, fe, tok, call: Call, batch: int = 8) -> dict:
    """Backbone outputs for every window of a call, at one random 0–1 s offset per call: the
    window's real encoder frames and the decoder states of its own tokens, fp16 on the CPU."""
    p = next(net.parameters())
    x, _ = sf.read(call.dir / "audio.wav", dtype="float32")
    ws = cut(call.meta, len(x) / SR, offset_s=random.Random(call.dir.name).uniform(0, 1))
    enc, h, hooks = [], [], []
    for i in range(0, len(ws), batch):
        ks = range(i, min(i + batch, len(ws)))
        audio = [x[round(ws[k].start_s * SR) : round(ws[k].end_s * SR)] for k in ks]
        mel = fe(audio, sampling_rate=SR, return_tensors="pt").input_features  # padded to 30 s
        ts = [targets(ws, k, tok) for k in ks]
        n = max(len(t["dec_ids"]) for t in ts)
        # right padding: the decoder is causal, so real positions never see it
        ids = [t["dec_ids"] + [tok.eos_token_id] * (n - len(t["dec_ids"])) for t in ts]
        with torch.inference_mode():
            e, hh, _ = net.backbone(mel.to(p.device, p.dtype), torch.tensor(ids, device=p.device))
        for j, (a, t) in enumerate(zip(audio, ts, strict=True)):
            own = torch.tensor(t["tok_mask"])
            enc.append(e[j, : -(-len(a) // SAMPLES_PER_FRAME)].half().cpu())
            h.append(hh[j, : len(own)][own].half().cpu())
            hooks.append(torch.tensor(t["hooks"])[own])
    return {
        "call_id": call.dir.name,
        "source": call.meta["source"],
        "label": call_label(call.meta),
        "duration_s": call.duration_s,
        "enc": enc,  # per window (frames, D)
        "h": h,  # per window (own tokens, D)
        "hooks": hooks,  # per window (own tokens,)
        "risk": torch.tensor([w.risk for w in ws], dtype=torch.float),
    }


def cache_dir(root: Path, backbone: str) -> Path:
    """Each speech model has its own cache: heads trained on another model's outputs are wrong.
    runs/asr1/backbone -> <root>/asr1."""
    return root if backbone == BACKBONE else root / Path(backbone).resolve().parent.name


def build_cache(calls: list[Call], cache: Path, device: str, backbone: str = BACKBONE) -> None:
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    proc = WhisperProcessor.from_pretrained(backbone)
    tok = proc.tokenizer
    tok.set_prefix_tokens(language="vi", task="transcribe", predict_timestamps=False)
    whisper = WhisperForConditionalGeneration.from_pretrained(backbone)
    net = ScamWhisper(whisper.half() if device == "cuda" else whisper).to(device).eval()
    cache.mkdir(parents=True, exist_ok=True)
    t0, done = time.monotonic(), 0
    for i, call in enumerate(calls, 1):
        c = cache_call(net, proc.feature_extractor, tok, call)
        tmp = cache / f"{call.dir.name}.pt.tmp"  # the .pt marks the call done: write it whole
        torch.save(c, tmp)
        tmp.replace(cache / f"{call.dir.name}.pt")
        done += len(c["enc"])
        rate = done / (time.monotonic() - t0)
        left = sum(x.duration_s for x in calls[i:]) / 2 / rate / 3600  # ~1 window per 2 s
        print(f"{i}/{len(calls)} {call.dir.name}: {len(c['enc'])} windows, {rate:.1f} windows/s,"
              f" about {left:.1f} h left", flush=True)  # fmt: skip


# ---- step 2: train the heads ------------------------------------------------------------------


def heads(config) -> ScamWhisper:
    """The network with a weightless backbone: training on the cache never runs it."""
    from transformers import WhisperForConditionalGeneration

    with torch.device("meta"):
        whisper = WhisperForConditionalGeneration(config)
    return ScamWhisper(whisper)  # the heads are built outside the meta context: real weights


def head_state(net: ScamWhisper) -> dict:
    return {k: v for k, v in net.state_dict().items() if not k.startswith("whisper.")}


def forward(net: ScamWhisper, calls: list[dict], device) -> tuple[Tensor, Tensor, Tensor, Tensor]:
    """Cached calls -> risk logits (B, W), risk targets (B, W), hook logits (N, T, H), hook targets
    (N, T); padding gets IGNORE targets. Same path as forward() in net.py, from the cache."""
    pad = lambda xs, v=0.0: pad_sequence(xs, batch_first=True, padding_value=v).to(device)  # noqa: E731
    enc = [w for c in calls for w in c["enc"]]
    h = [w for c in calls for w in c["h"]]
    hooks = pad([w for c in calls for w in c["hooks"]], IGNORE)
    lens = lambda xs: torch.tensor([len(x) for x in xs], device=device)  # noqa: E731
    enc_mask = torch.arange(max(map(len, enc)), device=device) < lens(enc)[:, None]
    tok_mask = torch.arange(hooks.shape[1], device=device) < lens(h)[:, None]
    h_pad = pad(h).float()
    e = net.embed(pad(enc).float(), enc_mask, h_pad, tok_mask)  # (N windows, EMB_DIM)
    e = pad(list(e.split([len(c["enc"]) for c in calls])))  # (B calls, W, EMB_DIM)
    risk, _ = net.call_memory(e)  # the GRU is causal: padding at the end changes nothing earlier
    return risk, pad([c["risk"] for c in calls], IGNORE), net.hook_head(h_pad), hooks


def hook_weights(calls: list[dict]) -> Tensor:
    """Square-root inverse frequency: "none" dominates, and full inverse frequency would make a
    rare hook worth dozens of "none" tokens."""
    y = torch.cat([w for c in calls for w in c["hooks"]])
    n = torch.bincount(y[y != IGNORE], minlength=len(HOOKS)).clamp(min=1).float()
    return (n.sum() / (len(HOOKS) * n)).sqrt()


def macro_f1(pred: Tensor, gold: Tensor) -> float:
    """Mean F1 over the hook classes that occur in gold."""
    f1 = []
    for k in gold.unique().tolist():
        tp = ((pred == k) & (gold == k)).sum().item()
        f1.append(2 * tp / ((pred == k).sum().item() + (gold == k).sum().item()))
    return sum(f1) / len(f1) if f1 else float("nan")


@torch.no_grad()
def evaluate(net: ScamWhisper, calls: list[dict], device) -> dict:
    """real_alarm_windows: share of windows on real-voice normal calls (VietMed val) with call risk
    >= 75. Only one VietMed call is in val, so a per-window rate says more than its one alert."""
    loss = n = 0.0
    preds, golds, alerted, real = [], [], {"scam": [], "normal": []}, []
    for i in range(0, len(calls), BATCH_CALLS):
        part = calls[i : i + BATCH_CALLS]
        risk, risk_t, hook, hook_t = forward(net, part, device)
        k = (risk_t != IGNORE).sum().item()
        loss, n = loss + risk_loss(risk, risk_t).item() * k, n + k
        known = hook_t != IGNORE
        preds.append(hook.argmax(-1)[known].cpu())
        golds.append(hook_t[known].cpu())
        for c, r, t in zip(part, risk, risk_t, strict=True):
            r = r[t != IGNORE]
            call_risk = r.sigmoid().max().item() * 100 if len(r) else 0.0  # max, as in live-app
            alerted[c["label"]].append(call_risk >= ALERT)
            if c["source"] != "synthetic" and c["label"] == "normal":
                real += (r.sigmoid() * 100 >= ALERT).tolist()
    rate = lambda xs: sum(xs) / len(xs) if xs else float("nan")  # noqa: E731
    return {
        "val_risk_loss": loss / max(n, 1),
        "hook_f1": macro_f1(torch.cat(preds), torch.cat(golds)),
        "recall": rate(alerted["scam"]),
        "false_alarms": rate(alerted["normal"]),
        "real_alarm_windows": rate(real),
    }


def fit(
    cache: Path,
    out: Path,
    config,
    steps: int,
    eval_every: int,
    device: str,
    seed: int = 0,
    acoustic: bool = True,
    backbone: str = BACKBONE,
    names: set[str] | None = None,
) -> None:
    """Train the heads; resume from <out>/last.pt. Saves last.pt and the lowest-val-risk-loss
    best.pt every eval_every steps. acoustic=False: words only (T26 ablation). names: the calls to
    use; a cache copied from an earlier run may hold others (None = all of them)."""
    files = [p for p in sorted(cache.glob("*.pt")) if names is None or p.stem in names]
    calls = [torch.load(p) for p in files]
    val = [c for c in calls if is_val(c["call_id"])]
    train = [c for c in calls if not is_val(c["call_id"])]
    pool = [Call(Path(c["call_id"]), c, c["duration_s"]) for c in train]
    print(f"{len(pool)} train calls, {len(val)} val calls", flush=True)
    torch.manual_seed(seed)
    net = heads(config)
    net.acoustic = acoustic
    for name, m in net.named_children():
        if name != "whisper":
            m.to(device)
    params = [p for n, p in net.named_parameters() if not n.startswith("whisper.")]
    opt = torch.optim.AdamW(params, lr=LR)
    weight = hook_weights(train).to(device)
    rng, step, best = random.Random(seed), 0, float("inf")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "last.pt").exists():
        s = torch.load(out / "last.pt", weights_only=False)
        net.load_state_dict(s["heads"], strict=False)
        opt.load_state_dict(s["opt"])
        rng.setstate(s["rng"])
        torch.set_rng_state(s["torch_rng"])
        step, best = s["step"], s["best"]
        print(f"resumed at step {step}", flush=True)
    log = out / "log.csv"
    if not log.exists():
        log.write_text(
            "step,train_loss,val_risk_loss,hook_f1,recall,false_alarms,real_alarm_windows\n"
        )
    total = 0.0
    while step < steps:
        batch = [c.meta for c in sample_calls(pool, BATCH_CALLS, rng)]
        risk, risk_t, hook, hook_t = forward(net, batch, device)
        loss = LAM * token_loss(hook, hook_t, weight) + MU * risk_loss(risk, risk_t)
        opt.zero_grad()
        loss.backward()
        opt.step()
        step += 1
        total += loss.item()
        if step % eval_every and step < steps:
            continue
        m = evaluate(net, val, device) if val else {}
        if m and m["val_risk_loss"] < best:
            best = m["val_risk_loss"]
            ckpt = {"backbone": backbone, "heads": head_state(net), "acoustic": acoustic,
                    "step": step, **m}  # fmt: skip
            torch.save(ckpt, out / "best.pt")
        train_loss = total / (step % eval_every or eval_every)
        total = 0.0
        with open(log, "a", newline="") as f:
            csv.writer(f).writerow([step, f"{train_loss:.4f}", *(f"{v:.4f}" for v in m.values())])
        shown = "  ".join(f"{k} {v:.3f}" for k, v in m.items())
        print(f"step {step}: train loss {train_loss:.4f}  {shown}", flush=True)
        state = {"heads": head_state(net), "opt": opt.state_dict(), "rng": rng.getstate(),
                 "torch_rng": torch.get_rng_state(), "step": step, "best": best}  # fmt: skip
        torch.save(state, out / "last.pt.tmp")
        (out / "last.pt.tmp").replace(out / "last.pt")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, nargs="+", required=True, help="roots; reads <root>/train")
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, help="cache N more calls and stop (timing run)")
    ap.add_argument("--steps", type=int, default=2000)
    ap.add_argument("--eval-every", type=int, default=100)
    ap.add_argument("--words-only", action="store_true", help="no acoustic pool (T26 ablation)")
    ap.add_argument("--backbone", default=BACKBONE, help="a finetune.py <out>/backbone folder")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    cache = cache_dir(args.cache, args.backbone)
    calls = train_calls(args.data)
    todo = [c for c in calls if not (cache / f"{c.dir.name}.pt").exists()]
    if todo[: args.limit]:
        build_cache(todo[: args.limit], cache, device, args.backbone)
    if args.limit:
        return
    from transformers import WhisperConfig

    config = WhisperConfig.from_pretrained(args.backbone)
    fit(cache, args.out, config, args.steps, args.eval_every, device,
        acoustic=not args.words_only, backbone=args.backbone,
        names={c.dir.name for c in calls})  # fmt: skip


if __name__ == "__main__":
    main()
