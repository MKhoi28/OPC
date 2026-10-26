"""T3 TTS trial on Kaggle GPU: render the same trial calls with one engine and two cloned voices.

Self-contained (no repo import), so it can be uploaded or pasted on its own. Run once per engine,
each in a fresh Kaggle session, because their torch/transformers pins differ:

    !pip install -q "vieneu[cuda]"      # VieNeu-TTS v3 Turbo (Apache 2.0), 48 kHz
    !pip uninstall -y torchvision       # Kaggle's build no longer matches the new torch
    !python tts_trial.py --engine vieneu --scripts <dir> --voices <dir> --calls <ids>

    !pip install -q omnivoice           # G-OmniVoice: accept the HF gate, set HF_TOKEN; 24 kHz
    !python tts_trial.py --engine omnivoice --scripts <dir> --voices <dir> --calls <ids>

<scripts>: output of `python -m data_gen.scripts --n 10 --out data/scripts_trial`.
<voices>: caller.wav + caller.txt, callee.wav + callee.txt: a 3–8 s clip of a consenting speaker
and its exact transcript (OmniVoice needs the transcript). <ids>: e.g. syn-000000,syn-000005.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import soundfile as sf


def _np(x) -> np.ndarray:
    x = x.detach().float().cpu().numpy() if hasattr(x, "detach") else np.asarray(x)
    return x.astype(np.float32).reshape(-1)


def load_engine(name: str, voices: Path):
    refs = {
        s: (str(voices / f"{s}.wav"), (voices / f"{s}.txt").read_text(encoding="utf-8").strip())
        for s in ("caller", "callee")
    }
    if name == "vieneu":
        from vieneu import Vieneu

        tts = Vieneu()
        for speaker, (wav, _) in refs.items():
            tts.add_voice(speaker, wav)
        # 48 kHz is v3 Turbo's documented rate; the SDK exposes no attribute for it
        return (lambda text, speaker: _np(tts.infer(text, voice=speaker))), 48_000

    import torch
    from omnivoice import OmniVoice

    model = OmniVoice.from_pretrained(
        "g-group-ai-lab/g-omnivoice", device_map="cuda:0", dtype=torch.float16
    )

    def say(text: str, speaker: str) -> np.ndarray:
        wav, ref_text = refs[speaker]
        return _np(model.generate(text=text, ref_audio=wav, ref_text=ref_text)[0])

    return say, 24_000


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=("vieneu", "omnivoice"), required=True)
    ap.add_argument("--scripts", type=Path, required=True)
    ap.add_argument("--voices", type=Path, required=True)
    ap.add_argument(
        "--calls", required=True, help="comma-separated call ids, e.g. 1 scam + 1 normal"
    )
    ap.add_argument("--out", type=Path, default=Path("tts_trial"))
    args = ap.parse_args()

    say, sr = load_engine(args.engine, args.voices)
    rng = random.Random(0)
    out = args.out / args.engine
    out.mkdir(parents=True, exist_ok=True)
    for call_id in args.calls.split(","):
        script = json.loads((args.scripts / f"{call_id}.json").read_text(encoding="utf-8"))
        parts, t0 = [], time.perf_counter()
        for p in script["phrases"]:
            parts += [say(p["text"], p["speaker"]), np.zeros(int(sr * rng.uniform(0.15, 0.6)))]
        synth_s = time.perf_counter() - t0
        audio = np.concatenate(parts).astype(np.float32)
        sf.write(out / f"{call_id}.wav", audio, sr)
        dur = len(audio) / sr
        # RTF sizes the T10 bulk run: 1000 calls ≈ 30 h of audio
        print(
            f"{args.engine} {call_id} ({script['label']}/{script['pattern']}): "
            f"{dur:.0f} s audio in {synth_s:.0f} s, RTF {synth_s / dur:.2f}"
        )


if __name__ == "__main__":
    main()
