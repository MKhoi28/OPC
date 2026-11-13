"""T19: stream calls through the Detector with live-app's own per-window flow, then score them
(SPEC-model "Success Criteria"): call-level WER, hook macro-F1, scams alerted and false alarms.

    python -m scam_model.evaluate --ckpt runs/s1 --data data/real data/roleplay --split test \
        --report runs/s1/report-test.md

--split val: the 15% of <root>/train that training held out (train.is_val). Synthetic val calls
share voices with training, so their numbers are never real-world accuracy.
--split test: <root>/test.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import jiwer
import numpy as np
import soundfile as sf
import torch

from data_gen.taxonomy import HOOKS
from live_app.session import Session, new_session, process
from scam_model.detector import MIN_SAMPLES, SR, Detector
from scam_model.spike import normalize_text
from scam_model.train import is_val, macro_f1
from scam_model.windows import WINDOW_S, call_label

WIN = int(WINDOW_S * SR)


@dataclass
class Scored:
    call_id: str
    label: str  # "scam" or "normal" (call_label: public speech is normal)
    pattern: str | None
    seconds: float
    ref: list[str]
    ref_hooks: list[str | None]  # per reference word; None = no hook labels
    hyp: list[str]
    hyp_hooks: list[str]  # per transcript word
    max_risk: int
    alert_at: float | None
    errors: int  # windows where analyze() raised: live-app skips them, so they count here


def run_call(detector: Detector, audio: np.ndarray) -> Session:
    """live-app's flow on a 16 kHz call: 2 s windows and a last one of at least 0.5 s, silent and
    failing windows skipped, the alert latched at call risk 75."""
    s = new_session(detector)
    for i in range(0, len(audio), WIN):
        if len(audio) - i >= MIN_SAMPLES:
            process(s, detector, audio[i : i + WIN])
    return s


def word_hooks(transcript: str, flags: list[dict]) -> list[str]:
    """Each transcript word's hook, recovered from the window's flags (runs of words, in order)."""
    words = transcript.split()
    hooks, i = ["none"] * len(words), 0
    for f in flags:
        run = f["phrase"].split()
        while words[i : i + len(run)] != run:
            if i >= len(words):
                raise ValueError(f"flag {f['phrase']!r} is not in {transcript!r}")
            i += 1
        hooks[i : i + len(run)] = [f["hook"]] * len(run)
        i += len(run)
    return hooks


def score_call(call_id: str, meta: dict, s: Session, seconds: float) -> Scored:
    ref, ref_hooks = [], []
    for p in meta["phrases"]:
        for w in p["words"]:
            for x in normalize_text(w["w"]).split():
                ref.append(x)
                ref_hooks.append(p["hook"])
    ok = [m for m in s.windows if m["status"] == "ok"]
    return Scored(
        call_id=call_id,
        label=call_label(meta),
        pattern=meta.get("pattern"),
        seconds=seconds,
        ref=ref,
        ref_hooks=ref_hooks,
        hyp=[x for m in ok for x in m["transcript"].split()],
        hyp_hooks=[h for m in ok for h in word_hooks(m["transcript"], m["flags"])],
        max_risk=max((m["call_risk"] for m in s.windows), default=0),
        alert_at=s.alert_at,
        errors=sum(m["status"] == "error" for m in s.windows),
    )


def hook_pairs(c: Scored) -> list[tuple[str, str]]:
    """(gold, predicted) hook of each word pair the WER alignment matches (hits and substitutions).
    Deleted and inserted words have no partner; words without a gold hook are left out."""
    if not c.ref or not c.hyp:
        return []
    out = jiwer.process_words(" ".join(c.ref), " ".join(c.hyp))
    return [
        (c.ref_hooks[a.ref_start_idx + k], c.hyp_hooks[a.hyp_start_idx + k])
        for a in out.alignments[0]
        if a.type in ("equal", "substitute")
        for k in range(a.ref_end_idx - a.ref_start_idx)
        if c.ref_hooks[a.ref_start_idx + k] is not None
    ]


def metrics(calls: list[Scored]) -> dict:
    """WER over all calls' words; hook macro-F1; (alerted, total) for scam and for normal calls."""
    pairs = [p for c in calls for p in hook_pairs(c)]
    with_ref = [c for c in calls if c.ref]
    f1 = None
    if pairs:
        pred = torch.tensor([HOOKS.index(p) for _, p in pairs])
        f1 = macro_f1(pred, torch.tensor([HOOKS.index(g) for g, _ in pairs]))
    return {
        "wer": jiwer.wer([" ".join(c.ref) for c in with_ref], [" ".join(c.hyp) for c in with_ref])
        if with_ref
        else None,
        "hook_f1": f1,
        "scams": (sum(c.alert_at is not None for c in calls if c.label == "scam"),
                  sum(c.label == "scam" for c in calls)),
        "normals": (sum(c.alert_at is not None for c in calls if c.label == "normal"),
                    sum(c.label == "normal" for c in calls)),
    }  # fmt: skip


def _share(n: int, total: int) -> str:
    return f"{n}/{total} ({100 * n / total:.0f}%)" if total else "–"


def report(ckpt: str, split: str, results: dict[str, list[Scored]]) -> str:
    lines = [
        f"# Evaluation: {split}",
        "",
        f"Checkpoint `{ckpt}`. Each call is streamed through live-app's per-window flow (2 s "
        "windows, silent windows skipped) and alerts once its call risk reaches 75. WER: "
        "call-level, normalized. Hook F1: macro over the hook classes, on the word pairs the WER "
        "alignment matches, so transcription errors count against it.",
    ]
    if split == "val":
        lines += ["", "Synthetic val calls share voices with training: not real-world accuracy."]
    lines += [
        "",
        "| data | calls | minutes | WER | hook F1 | scams alerted | normal calls alerted "
        "| failed windows |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, calls in results.items():
        m = metrics(calls)
        wer = "–" if m["wer"] is None else f"{100 * m['wer']:.1f}%"
        f1 = "–" if m["hook_f1"] is None else f"{m['hook_f1']:.3f}"
        lines.append(
            f"| {name} | {len(calls)} | {sum(c.seconds for c in calls) / 60:.0f} | {wer} | {f1} "
            f"| {_share(*m['scams'])} | {_share(*m['normals'])} | {sum(c.errors for c in calls)} |"
        )
    for name, calls in results.items():
        wrong = [c for c in calls if (c.label == "scam") != (c.alert_at is not None)]
        if wrong:
            lines += ["", f"## {name}: missed scams and false alarms", ""]
            lines += [f"- {c.call_id} ({c.label}, {c.pattern}): max risk {c.max_risk}"
                      for c in wrong]  # fmt: skip
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ckpt", required=True, help="stage 1 run folder (best.pt) or checkpoint file")
    ap.add_argument("--data", type=Path, nargs="+", required=True, help="dataset roots")
    ap.add_argument("--split", choices=("val", "test"), default="test")
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()

    detector = Detector.load(args.ckpt)
    results: dict[str, list[Scored]] = {}
    for root in args.data:
        name = f"{root.name}/{args.split}"
        folder = root / ("train" if args.split == "val" else "test")
        metas = [
            p
            for p in sorted(folder.glob("*/meta.json"))
            if args.split == "test" or is_val(p.parent.name)
        ]
        results[name] = []
        for i, p in enumerate(metas, 1):
            audio, _ = sf.read(p.parent / "audio.wav", dtype="float32")  # 16 kHz mono (check.py)
            s = run_call(detector, audio)
            meta = json.loads(p.read_text(encoding="utf-8"))
            c = score_call(p.parent.name, meta, s, len(audio) / SR)
            results[name].append(c)
            alert = "no alert" if c.alert_at is None else f"alert at {c.alert_at:.0f} s"
            failed = next((", first failure: " + m["error"] for m in s.windows
                           if m["status"] == "error"), "")  # fmt: skip
            print(f"{name} {i}/{len(metas)} {c.call_id} ({c.label}): max risk {c.max_risk}, "
                  f"{alert}{failed}", flush=True)  # fmt: skip
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report(args.ckpt, args.split, results), encoding="utf-8")
    print(args.report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
