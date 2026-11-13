"""T20: time Detector.analyze() on real 2 s windows the way live-app calls it (one window at a
time, each call's state carried over), and derive the numbers live-app and the pitch need.

    python -m scam_model.bench --ckpt runs/s1 --data data/roleplay --device cuda

Budget (SPEC-model): p95 <= 0.6 s per 2 s window on a Kaggle T4. analyze() is serialized across
calls (Checkpoint A), so one GPU keeps up with floor(2 s / p95) calls at once: live-app's cap.
"""

from __future__ import annotations

import argparse
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np
import soundfile as sf

from scam_model.detector import SR, Detector
from scam_model.windows import WINDOW_S

WIN = int(WINDOW_S * SR)
BUDGET_S = 0.6


def windows(paths: list[Path]) -> Iterator[tuple[bool, np.ndarray]]:
    """Every full 2 s window of each call in turn, with True on a call's first window."""
    for p in paths:
        audio, _ = sf.read(p, dtype="float32")  # 16 kHz mono (check.py)
        for i in range(0, len(audio) - WIN + 1, WIN):
            yield i == 0, audio[i : i + WIN]


def time_windows(
    detector: Detector, chunks: Iterable[tuple[bool, np.ndarray]], n: int, warmup: int
) -> list[float]:
    """Seconds per analyze() on n windows, after `warmup` untimed ones (CUDA start-up).
    analyze() returns plain numbers, so the GPU has finished when it returns."""
    times: list[float] = []
    state = None
    for k, (first, audio) in enumerate(chunks):
        if first:
            state = detector.new_call()
        t = time.perf_counter()
        _, state = detector.analyze(audio, state)
        if k >= warmup:
            times.append(time.perf_counter() - t)
            if len(times) == n:
                break
    return times


def summary(times: list[float]) -> dict:
    p95 = float(np.percentile(times, 95))
    mean = float(np.mean(times))
    return {
        "windows": len(times),
        "mean_s": mean,
        "p50_s": float(np.median(times)),
        "p95_s": p95,
        "max_s": max(times),
        "calls_per_gpu": int(WINDOW_S // p95),
        "gpu_s_per_call_min": mean * 60 / WINDOW_S,  # upper bound: live skips silent windows
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ckpt", required=True, help="stage 1 run folder (best.pt) or checkpoint file")
    ap.add_argument("--data", type=Path, nargs="+", required=True,
                    help="dataset roots; their test calls are the audio")  # fmt: skip
    ap.add_argument("--device", default="auto")
    ap.add_argument("--windows", type=int, default=300, help="windows to time")
    ap.add_argument("--warmup", type=int, default=10, help="untimed windows first")
    args = ap.parse_args()

    paths = sorted(p for root in args.data for p in (root / "test").glob("*/audio.wav"))
    if not paths:
        raise SystemExit(f"no test calls in {[str(d) for d in args.data]}")
    detector = Detector.load(args.ckpt, args.device)
    times = time_windows(detector, windows(paths), args.windows, args.warmup)
    if not times:
        raise SystemExit("not enough audio: every window went to the warm-up")
    s = summary(times)

    import torch  # only to name the GPU; Detector.load already needed it

    dev = getattr(detector, "device", args.device)
    gpu = f" ({torch.cuda.get_device_name()})" if str(dev).startswith("cuda") else ""
    verdict = "within" if s["p95_s"] <= BUDGET_S else "OVER"
    print(f"device {dev}{gpu}, checkpoint {args.ckpt}")
    print(f"{s['windows']} windows of {WINDOW_S:.0f} s timed after {args.warmup} warm-up")
    print(f"mean {s['mean_s']:.3f} s, p50 {s['p50_s']:.3f} s, p95 {s['p95_s']:.3f} s, "
          f"max {s['max_s']:.3f} s: p95 {verdict} the {BUDGET_S} s budget")  # fmt: skip
    print(f"concurrent calls per GPU, analyze() serialized: floor({WINDOW_S:.0f} s / p95) = "
          f"{s['calls_per_gpu']}")  # fmt: skip
    print(f"GPU time per call-minute: {s['gpu_s_per_call_min']:.1f} s "
          "(upper bound: live-app skips silent windows)")  # fmt: skip


if __name__ == "__main__":
    main()
