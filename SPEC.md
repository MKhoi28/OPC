# Capability Map: Live Scam-Call Detector

One model listens to a call in 2 s windows and, in a **single forward pass**, writes the transcript and scores scam risk, with the phrases that raised it. There's no separate speech-to-text model feeding a classifier, so no compounding errors or double cost.

| Module id | Responsibility | Depends on | Spec |
|---|---|---|---|
| `data-gen` | LLM-written scam/normal call scripts with hook labels → Vietnamese TTS audio (two voices) → phone-line augmentation → dataset with phrase and word timings. Also defines the format for the team's role-played test calls. | — | [SPEC-data-gen.md](SPEC-data-gen.md) |
| `model` | Two-head model (PhoWhisper encoder + transcript decoder + risk head + call memory), Colab/Kaggle training, evaluation, exported checkpoint with an `analyze()` interface | `data-gen` | [SPEC-model.md](SPEC-model.md) |
| `live-app` | **Backend service**: WebSocket audio stream → 2 s windows → inference → streamed results (transcript, risk, flags, alert at 75, summary export), hosted on Kaggle behind a tunnel. A teammate builds the frontend against its API contract. | `model` | [SPEC-live-app.md](SPEC-live-app.md) |
| `msg-check` | Reported images → every QR code decoded (links, VietQR payments) and checked; message screenshots → OCR text → scam risk with reasons. CPU only, served by `live-app` at `POST /check/image` (decision 18) | — | [SPEC-msg-check.md](SPEC-msg-check.md) |

**Build order:** `data-gen` → `model` → `live-app`. `live-app` can start early against a stub `analyze()`.

**Contracts at the boundaries:**
- `data-gen` → `model`: the dataset format, defined in SPEC-data-gen.md.
- `model` → `live-app`: the `Detector.analyze()` interface, defined in SPEC-model.md.

## Decisions log
| # | Decision | Date |
|---|---|---|
| 1 | Product: live scam-call detector prototype for the competition (from FirstMeetingDetails.docx) | 2026-10-26 |
| 2 | Own end-to-end model, **fine-tuned** from a pretrained Vietnamese speech model (not trained from scratch: far too little data) | 2026-10-26 |
| 3 | Windows of **2 s**, live | 2026-10-26 |
| 4 | Training data: **1000** synthetic calls (LLM + TTS) + role-played calls (≤ 40% of training windows). Test data: 20 held-out role-played calls, speaker-disjoint | 2026-10-26 |
| 5 | Targets: ≥ 8/10 role-played scam calls trigger the alert, ≤ 2/10 normal calls do | 2026-10-26 |
| 6 | Privacy and on-prem concerns skipped for the prototype | 2026-10-26 |
| 7 | Training **and demo** on Kaggle GPUs | 2026-10-26 |
| 8 | Human-in-the-loop: the system only alerts, never blocks | 2026-10-26 |
| 9 | Transcript target: call-level **WER ≤ 10%** on role-play test | 2026-10-26 |
| 10 | We build the **backend only**; a teammate builds the frontend | 2026-10-26 |
| 11 | ~~No role-play recordings for now.~~ Superseded by 17. Real human speech comes from public datasets (see below) until then | 2026-10-26 |
| 12 | ~~Deadline: 2 months → demo ready by 2026-12-21, buffer to 2026-12-26.~~ Superseded by 19 | 2026-10-26 |
| 13 | WER ≤ 10% is a target, not a gate: if unreachable, continue with the best result | 2026-10-26 |
| 14 | Backbone **PhoWhisper-medium**; encoder input padded to 30 s; previous-transcript prompt; no left context (T2 spike) | 2026-10-26 |
| 15 | **B2B for telecom operators** (Viettel, VNPT; FirstMeetingDetails.docx). The operator streams call audio from its network, so iOS/Android limits on third-party call audio don't apply. Demo = simulated call streams (file mode); the frontend is an **operator console** for the fraud team | 2026-10-27 |
| 16 | Optional `caller`/`callee` on each call + `GET /calls` (filter by caller) for per-number review; in memory only, no database | 2026-10-27 |
| 17 | **Role-play recordings by 2026-11-01** (T23): 20 speaker-disjoint test calls (10 scam, 10 normal) become the real-voice test set; extra calls go to training. Every speaker consents | 2026-10-27 |
| 18 | Scope widened (teammates): also check **message screenshots (OCR)** and **QR codes** that subscribers report as images. Separate from the call model (CPU, off-the-shelf OCR + a small text classifier + link/QR rules), same server: `POST /check/image` (module `msg-check`, T24, T25) | 2026-10-29 |
| 19 | **Deadline moved to 2026-11-21** (app finished; buffer Nov 19–21). To fit: stage 2 (LoRA, T18) is cut, so the backbone stays frozen and the transcript is zero-shot PhoWhisper-medium (~15% WER on phone windows, T2); the heads train on backbone outputs cached once (SPEC-model). Detection targets (decision 5) unchanged | 2026-10-29 |
| 20 | **Presentation date open** (the Nov 21 date no longer applies). The demo is ready on `s1` and stays frozen; improvements (T27 role-play training calls → `s3`, then stage 2 and message check) replace it only if they win under their fixed selection rules | 2026-12-02 |
| 21 | **Speech model fine-tuned on real conversations from YouTube** (VietSuperSpeech) and VietMed, transcript loss only. **No new role-play recordings**, so T27 and `s3` are dropped and detection stays at `s1`'s level | 2026-12-22 |
| 22 | **The demo runs on `s4`** (`s1`'s recipe on the fine-tuned speech model `asr1`) for its better transcript: WER on VietMed_009 15.4% → 10.1%. It misses the demo call rp-017, which `s1` catches, so that call leaves the demo. No better detection is claimed | 2026-12-25 |

**Open question (team):** the first meeting also lists **network/graph analysis** (e.g. one number making many outbound calls), which no spec covers yet. Options: a simulated demo on fake call records, or pitch-only. In the pitch it is the scale story: cheap graph signals pick the suspicious calls, the audio model confirms them.

## Model choices (checked 2026-10-26)
| Role | Pick | Why | Fallback |
|---|---|---|---|
| Speech backbone | **`vinai/PhoWhisper-medium`** (769M), chosen in T2 | Best published Vietnamese WER among open Whisper-family models (844 h of accented Vietnamese). T2, zero-shot on 30 min of VietMed `Tel` in 2 s windows: **medium 15.4% WER, 395 ms mean / 549 ms p95 per window** (RTX 4060, fp16) vs small 20.9% / 223 ms. Large not run: about 2× medium's compute would miss the 0.6 s budget. | `parakeet-ctc-0.6b-vi` (NVIDIA): faster for short windows, but NVIDIA Community License + NeMo toolkit. Switch only if PhoWhisper misses the latency target. |
| Script-writing LLM | **Gemini Flash-class** (config value) | Cheap, structured JSON output, good Vietnamese. No current Vietnamese LLM ranking found, so a 10-script trial decides. | Claude / GPT / Qwen |
| TTS | **VieNeu-TTS** (v3 Turbo) | Apache 2.0, voice cloning from a few seconds of audio; voice variety comes from many Common Voice speakers. T3: 3/5 naturalness, RTF 0.15 on a T4 | G-OmniVoice rated 4/5 but its tokenizer's Higgs Audio 2 license restricts training on its output and forces model naming (T3, Checkpoint A). Avoid F5-TTS-Vietnamese / viXTTS (non-commercial licenses) |

Licenses must be re-checked on each model's Hugging Face page before use. PhoWhisper's GitHub says Apache 2.0 while its HF card says BSD-3; both are permissive.

## Real-speech sources (interim, replacing role-play)
| Source | Use | License (verify on the dataset page) |
|---|---|---|
| `vietkemmai/Data_voice_AI_human_scam` (HF) | **Checked in T2: its audio is labelled human vs AI voice (deepfake), not scam.** Scam labels exist only in `scamtext_dataset.txt`: 11,430 short chat-style text utterances (`__label__scam` / `__label__normal`). Use: style examples for the script LLM; optionally TTS-rendered as extra short clips. **Not a real-voice scam test set.** | research / non-commercial |
| `leduckhai/VietMed` (HF) | Medical speech, 8 kHz, ~16 h labelled; conditions include **`Tel` (telephone, ~64 min in test)**. Utterance file names hold start/end times, so whole recordings can be stitched back together. → transcript head + **WER benchmark (`Tel`)** | MIT (confirmed on HF) |
| Common Voice vi (Mozilla) | Many speakers → voice-cloning references for TTS + plain-speech mix | CC0 |
| Bud500 (HF) | Extra spontaneous speech for the transcript head, if needed | CC BY-NC-SA 4.0 (research only) |
| `thanhnew2001/VietSuperSpeech` (HF) | YouTube talk shows (about 245 h of clips). Its transcripts were written by another speech model, so only clips PhoWhisper agrees with are used → speech fine-tuning | MIT on the card, but the uploader doesn't own the recordings: treat as research only |

Non-commercial licenses are acceptable for the competition prototype, but **must be replaced before any commercial use**.

## Commercial readiness (T22, draft 2026-11-14)
What the operator would ship, and what has to change first. "Verify" means the license comes from memory or an old note, not from the source page: check it before the pitch.

| Component | Role | License | Commercial OK? | Replacement / plan |
|---|---|---|---|---|
| `vinai/PhoWhisper-medium` | Speech backbone (in the shipped model) | BSD-3 (HF card) / Apache 2.0 (GitHub) | Yes | — |
| Trained checkpoint `s1` | The product model | Ours, but trained on data below | **Not yet** (inherits NC risk from the MMS timings and scamtext-styled scripts) | Retrain once both are replaced; same code, one Kaggle run |
| MMS-300M forced aligner (`MahmoudAshraf/mms-300m-1130-forced-aligner`) | Word timings for training data only (T8) | CC-BY-NC 4.0 | **No** | PhoWhisper word timestamps (cross-attention DTW, permissive); re-run T8's ±0.3 s check |
| vietkemmai `scamtext_dataset.txt` | Style examples in the script prompt | Research / non-commercial | **No** | Scripts styled from the operator's own reported-scam texts, or from no examples (taxonomy only) |
| VieNeu-TTS v3 Turbo | Renders synthetic calls | Apache 2.0 | Yes | — |
| Common Voice vi | Voice-cloning references | CC0 | Yes | — |
| `leduckhai/VietMed` | Real normal speech, WER benchmark | MIT (confirmed on HF) | Yes | — |
| `thanhnew2001/VietSuperSpeech` | Speech fine-tuning (only if `asr1` ships) | MIT on the card; the videos belong to their channels | **No** | The operator's own recorded calls, with consent; same code, one run |
| Bud500 | Listed as a fallback, not used | CC BY-NC-SA 4.0 | No | Stays unused |
| Team role-play recordings | Test set, demo | Ours; speakers consented to the competition | Only for what the consent covers | New consent wording before commercial use, or operator-recorded calls |
| Gemini API (`gemini-flash-latest`) | Writes synthetic scripts (offline, no client data) | Google API terms (verify: paid vs free tier, and the no-competing-models clause) | Yes on the paid tier; the free tier lets Google use prompts | Paid tier, or an open LLM (Qwen, Apache 2.0) |
| Python stack: torch, numpy, scipy, soundfile, uvicorn, websockets (BSD-3); transformers, peft, datasets, safetensors, jiwer, google-genai (Apache 2.0); fastapi (MIT) | Training and serving | Permissive (verify versions in the final build) | Yes | — |
| ffmpeg | Decodes files in the replay client and data converters only; not in the server | LGPL or GPL, depending on the build | Yes if not shipped; the operator's audio feed sends PCM | Ship none, or an LGPL build |
| Kaggle + cloudflared quick tunnel | Demo hosting only | Kaggle terms; cloudflared Apache 2.0 (quick tunnels are for testing, no SLA) | Demo only | Operator's own GPU servers inside their network; no tunnel |
| Message check: EasyOCR, OpenCV (Apache 2.0); scikit-learn (BSD-3); Pillow (HPND); ChongLuaDao blocklist (CC0) | Reads and checks reported images | Permissive (verify versions, and the EasyOCR model weights) | Yes | A live blocklist feed: this copy stopped in April 2025 |
| Message check: text classifier | Scores message text | Real SMS (CC BY 4.0, credit the authors), ViHSD comments (MIT), our own messages, synthetic calls | **Not yet**: the synthetic calls' scripts used scamtext style examples | Rewrite those scripts; better still, the operator's own reported messages |
| Apps: Tauri, Vue, Vite, Tailwind (MIT, Tauri also Apache 2.0), lucide (ISC), Be Vietnam Pro font (OFL 1.1) | Console and subscriber app | Permissive | Yes | — |

**Summary for the pitch:** the runtime stack (PhoWhisper, FastAPI, torch) is commercially clean. Two training-time inputs are non-commercial (MMS timings, scamtext style examples); both have a named permissive replacement, after which the model is retrained once. The message check's text classifier no longer uses the scamtext file, except through the synthetic call scripts (2026-12-31). The demo hosting is replaced by the operator's own servers.

**No public Vietnamese scam-call audio exists** (checked 2026-10-26). Until role-play is recorded, scam detection can only be measured on held-out synthetic calls, and real-voice accuracy is unknown.

## Shared repository layout
```
SPEC.md, SPEC-<module>.md
tasks/plan.md, tasks/todo.md
pyproject.toml          one project; extras: [data], [train], [app], [dev]
data_gen/               module data-gen
scam_model/             module model
live_app/               module live-app
notebooks/              Colab/Kaggle notebooks (thin: they call the packages)
tests/<module>/         offline tests per module
data/                   gitignored: synthetic/, roleplay/, voices/
runs/                   gitignored: checkpoints, eval reports
```

## Global boundaries
- **Always:** keep secrets in `.env`; run `pytest -q` and `ruff check .` before calling a task done; split data by *call*, never by window; keep the 20 role-play **test** calls out of training and tuning.
- **Ask first:** adding a dependency not listed in a module spec; changing a boundary contract; changing the 75 threshold or the detection targets; anything that costs money (paid API tiers, Colab Pro).
- **Never:** commit `.env`, keys, model weights, or audio; use real people's names, ID numbers, or account numbers in scripts; add automatic call blocking.
