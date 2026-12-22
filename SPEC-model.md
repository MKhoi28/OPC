# Spec: model

## Objective
One neural network that, for each **2 s** audio window of a live call, produces in **one forward pass**:
1. **Transcript** of the window (head 1)
2. **Hook tag for each word** (head 2), which is how it explains its score
3. **Call-level risk 0–100**, using a small memory that carries context across windows

Training and the demo both run on **Kaggle GPUs** (T4 ×2 or P100, 16 GB). The output is a checkpoint plus a small Python API used by `live-app`.

## Architecture
```
2 s window (16 kHz) ─► log-mel, padded to 30 s ─► PhoWhisper-medium ENCODER
                                                 │ enc frames (~50/s)
                    ┌────────────────────────────┴──────────────────────────┐
                    ▼                                                       ▼
   HEAD 1  PhoWhisper DECODER (+ previous transcript as prompt)     attention-pool(enc) → a (acoustic: tone, pace)
           → tokens of the transcript                                       │
           → decoder hidden states h_t (meaning of each token)              │
                    │                                                       │
                    ├─► HEAD 2a  Linear(h_t) → hook tag per token (8 classes)
                    │                                                       │
                    └─► attention-pool(h_t) → s (semantic) ──► concat[a, s] → window embedding e (256-d)
                                                                            │
                                         CALL MEMORY  GRU(e, state) → state' → Linear → call risk (sigmoid ×100)
```
- **Backbone: `PhoWhisper-medium`** (T2, `runs/spike/report.md`). Zero-shot on 30 min of VietMed `Tel`:

  | size | whole utterances | 2 s windows + prompt | ms per window (mean / p95, RTX 4060) |
  |---|---|---|---|
  | small | 12.4% | 20.9% | 223 / 312 |
  | medium | 10.9% | 15.4% | 395 / 549 |

  Cutting audio into 2 s windows costs ~4.5 WER points on medium; fine-tuning on 2 s windows has to win most of that back to approach 10%.
- **Encoder input padded to 30 s** (Whisper's default). Trimming it to the window (slicing the positional embeddings) broke zero-shot decoding in T2: 304% WER from repetition loops. Medium fits the latency budget padded, so we keep it. Costs: every training window pays for a full 30 s encoder pass, and the acoustic attention pool must cover only the window's real frames (50 per second of audio), not the padding. Trimming is retried, with fine-tuning, only if training is too slow on Kaggle.
- **Window boundaries:** 2 s cuts often split words. The decoder is prompted with the previous transcript (last 40 words), and the target covers only words whose midpoint lies in the window. A 0.5 s left context was tried in T2 and dropped: it raised WER (medium 15.4% → 19.3%) and latency, because the decoder re-transcribes or invents words in the overlap.
- **Word-level explanations:** each token's hook tag maps back to the words in the transcript, so the UI can highlight e.g. *"chuyển tiền vào tài khoản an toàn"* → `money_transfer`.

## Training
**Windows:** each training call is cut into 2 s windows with a random 0–1 s offset. Targets per window, taken from `meta.json` word timings:
- transcript = words whose midpoint falls in the new 2 s
- hook per token = hook of the phrase the word came from
- call label = scam / normal, applied to the call memory's output at every window from the first hook onward (and "normal" before it), so risk *rises as evidence appears*

**Data mix:** synthetic calls (1000) + **real speech** (public datasets now, role-play later), sampled at **up to 40% of training windows**, because real voices close the gap between TTS and humans. Real speech without scam labels (public datasets) contributes transcript loss, and risk loss as a normal call: public datasets hold no scams (T26). It has no hook loss. Separately, 20% of each batch in stage 2 is plain Vietnamese speech (Common Voice vi, CC0) with only `L_transcript`.

**Loss:** `L = L_transcript + λ·L_hook + μ·L_risk`. Start with λ = 0.5, μ = 1.0 and tune on validation.
- `L_transcript`: token cross-entropy (standard Whisper loss)
- `L_hook`: token cross-entropy over the 8 hook classes, with class weights since `none` dominates
- `L_risk`: binary cross-entropy on call-memory output per window

**Stage 1 (heads only):** encoder and decoder frozen. Train head 2a, pooling, GRU, and risk layer.
**Stage 2 (joint):** LoRA (r = 16) on decoder attention and the top encoder layers, plus all heads. **Not in the current demo (decisions 19, 20).**
**Transcript first (decision 21, `finetune.py`):** instead of the joint stage 2, LoRA trains with the transcript loss only, on 70% real speech (VietMed + YouTube conversations) and 30% synthetic calls; the 40% cap above protects the risk heads, which don't train here. Labels follow PhoWhisper's own format (no space before the first word, a full stop at the end). The merged model then replaces the backbone, and stage 1 retrains the heads on it (`train.py --backbone`).
**Demo (decision 19): stage 1 only.** Since nothing in the backbone trains, its outputs per window (the window's real encoder frames + teacher-forced decoder states, fp16) are computed once on Kaggle and cached, with one random offset per call; the heads then train on the cache for many epochs in minutes. The transcript is zero-shot PhoWhisper-medium (T2: 15.4% WER on 2 s phone windows). VietMed train calls train the risk as normal calls, with no hook loss (T26, 2026-11-13: the first checkpoint, trained on TTS voices only, alerted on both VietMed test calls). Its test calls stay the WER test.
Kaggle sessions cap at 12 h and ~30 GPU-h/week, so `train.py` checkpoints every N steps and can resume.

**Splits:** synthetic 85/15 train/val by call and script. **Interim test set** (until role-play exists): VietMed `Tel` test (WER on real phone audio) + 100 synthetic calls with held-out voices (scam detection). No public real-voice scam audio exists, so real-voice scam accuracy can only be measured once role-play is recorded. Test data is **never used to train or tune**. Role-play test calls replace or extend this once recorded.

## Inference API (contract with `live-app`)
**Frozen 2026-10-27 (Checkpoint A):** additive changes only (new optional fields, e.g. T20's
`CallState` prompt and GRU state). Renaming or removing anything needs both sides to agree.

```python
@dataclass
class Flag:
    phrase: str          # words from this window's transcript
    hook: str            # taxonomy value from data_gen.taxonomy
    score: float         # mean token probability of that hook

@dataclass
class WindowResult:
    index: int
    start_s: float
    end_s: float
    transcript: str
    window_risk: int     # 0–100, this window's evidence alone
    call_risk: int       # 0–100, from call memory
    flags: list[Flag]

@dataclass(frozen=True)
class CallState:         # immutable: analyze() returns a new one, so an error keeps the old state
    index: int = 0       # index of the next window
    samples: int = 0     # 16 kHz samples seen so far = start of the next window
    # T20 adds the transcript prompt and GRU state
    # skipping a silent window or an analyze() error: replace(state, index=state.index + 1,
    #   samples=state.samples + n), so the clock advances and the model memory is kept

class Detector:          # one instance for all calls; not thread-safe: one analyze() at a time
    @classmethod
    def load(cls, path: str, device: str = "auto") -> "Detector": ...
    def new_call(self) -> "CallState": ...
    def analyze(self, audio: np.ndarray, state: "CallState") -> tuple[WindowResult, "CallState"]:
        """audio: float32 mono 16 kHz, 0.5–2 s (last window may be short). CallState keeps the
        transcript prompt and GRU state. Raises ValueError on bad input."""

class StubDetector(Detector): ...   # deterministic fake for live-app development and tests
```

## Tech Stack
- Python 3.11, `torch`, `transformers`, `peft` (LoRA), `datasets`, `safetensors`, `jiwer` (WER)
- Base: `vinai/PhoWhisper-medium` (chosen in T2). Fallback: `parakeet-ctc-0.6b-vi`
- Kaggle T4 / P100, fp16. Checkpoints saved as Kaggle Datasets (versioned) so the demo notebook can attach them.

## Commands
```powershell
pip install -e .[train,dev]
python -m scam_model.spike --parquet data/raw/vietmed/test.parquet --condition Tel --minutes 30 --sizes small,medium --out runs/spike   # T2; parquet = VietMed test split from HF
python -m scam_model.train --data data/synthetic data/roleplay --cache cache --out runs/s1   # stage 1: cache, then heads
python -m scam_model.finetune --data data/synthetic data/real data/youtube --out runs/asr1   # speech model (decision 21); Kaggle: notebooks/finetune.sh
python -m scam_model.train --data data/synthetic --backbone runs/asr1/backbone --cache cache --out runs/s4   # heads for it; never with data/youtube or data/real (T26)
python -m scam_model.evaluate --ckpt runs/s1 --data data/real data/roleplay --split test --report runs/s1/report-real.md   # synthetic: on Kaggle, end of train.sh
python -m scam_model.bench --ckpt runs/s1 --data data/roleplay --device cuda   # latency per 2 s window (test calls of --data)
pytest -q tests/scam_model
```
`notebooks/train.sh` (Kaggle) only installs and runs the commands above.

## Project Structure
```
scam_model/
  net.py         ScamWhisper module: PhoWhisper-medium encoder + decoder, hook head, pooling, GRU, risk head
  windows.py     cut calls into training windows + targets; role-play/synthetic sampler
  train.py       stage 1: cache the backbone's outputs, train the heads, checkpoint + resume
  finetune.py    LoRA on the transcript only, val WER, merge into a normal PhoWhisper folder
  evaluate.py    call-level WER, hook F1, recall/false-alarm at threshold 75, report
  bench.py       latency benchmark
  spike.py       T2 backbone comparison (WER + latency); kept to reproduce the decision
  detector.py    Detector, CallState, WindowResult, StubDetector (public API, no torch import)
  infer.py       the trained Detector that Detector.load() returns
tests/scam_model/
notebooks/train.sh
```

## Code Style
Same as the rest of the repo (plain functions, dataclasses, type hints, `ruff`). Tensor shapes go in a comment where they change:
```python
def window_embedding(enc: Tensor, dec_h: Tensor, enc_pool: AttnPool, dec_pool: AttnPool) -> Tensor:
    a = enc_pool(enc)            # (B, T_enc, D) -> (B, D)
    s = dec_pool(dec_h)          # (B, T_tok, D) -> (B, D)
    return proj(torch.cat([a, s], dim=-1))   # (B, 256)
```

## Testing Strategy
- pytest, offline, with a **tiny random-init** network of the same architecture (no download) so tests run on CPU in seconds.
- Unit tests: window and target cutting (word midpoints, offsets, hook alignment), role-play sampling share, forward at 0.5 / 2 s input, acoustic pool ignores padding frames, loss masking for plain-speech batches, `CallState` carries over between `analyze` calls, `analyze` rejects bad input, `StubDetector` matches the API.
- Overfit test: the tiny model drives the loss to near zero on 4 windows (proves the wiring is right).
- Evaluation (manual, on Kaggle): `evaluate.py` report on synthetic val, role-play val, and role-play test.

## Boundaries
- **Always:** log loss curves and eval reports per run in `runs/<name>/`; fix random seeds; evaluate on the role-play test split only at milestones.
- **Ask first:** switching away from PhoWhisper (e.g. to Parakeet); paid GPU; changing the `Detector` API.
- **Never:** train or tune on the 20 test calls; commit weights to git; report synthetic-val numbers as real-world accuracy.

## Success Criteria
1. On held-out synthetic calls (unseen voices) now, and on role-play once recorded: **≥ 80% of scam calls** reach call risk ≥ 75, **≤ 20% of normal calls** do.
2. **Call-level WER ≤ 10% (target, best effort)** on the VietMed `Tel` test set (and role-play later): windows concatenated, text normalized (lowercase, no punctuation). Reported alongside the untuned backbone's WER (T2: 15.4%). If unreachable, continue with the best result.
3. Hook-tag macro-F1 on synthetic + role-play val reported (no fixed target; used to judge the explanations).
4. Latency: `analyze()` on a 2 s window ≤ **0.6 s on a Kaggle T4**, so results arrive well inside the next window.
5. `pytest -q tests/scam_model` and `ruff check .` pass.

## Decisions (answered 2026-10-26)
1. Demo runs on Kaggle (GPU available at inference).
2. WER target ≤ 10%, which is why the backbone may grow beyond `small`.
3. 2 s windows.

## Open Questions
None. (Decided: if ≤ 10% WER is not reached, continue with the best result.)
