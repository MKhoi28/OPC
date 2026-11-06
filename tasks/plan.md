# Implementation Plan: Live Scam-Call Detector (backend)

## Overview
Build the backend of a live scam-call detector:
- **`data-gen`** produces the training data: 1000 synthetic calls plus real Vietnamese speech from public datasets (role-play is added later, when the team can record).
- **`model`** is one PhoWhisper network that, every 2 s, outputs the transcript, per-word hook tags, and a call-level risk. For the Nov 21 deadline, the backbone stays frozen and only the heads train (decision 19).
- **`live-app`** is a FastAPI WebSocket service on Kaggle that streams results to the frontend your teammate builds.
- **`msg-check`** (added 2026-10-29) checks images a subscriber reports: QR codes (what they really do, risky links) and message screenshots (OCR → scam risk). CPU only, served by the same server.

Specs: [SPEC.md](../SPEC.md), [SPEC-data-gen.md](../SPEC-data-gen.md), [SPEC-model.md](../SPEC-model.md), [SPEC-live-app.md](../SPEC-live-app.md). Task details are in [todo.md](todo.md).

## Architecture Decisions
- **Spikes first.** The two biggest unknowns are (1) whether PhoWhisper can hit ≤ 10% WER on 2 s windows within the latency budget, and (2) whether the script LLM and TTS produce usable Vietnamese calls. Both are tested in Phase 0, before any pipeline code is built.
- **Contract first, then three parallel tracks.** `Detector` API + `StubDetector` (Task 4) and the WebSocket protocol (in SPEC-live-app) are fixed early. After that, data-gen, the backend service, and the teammate's frontend proceed in parallel.
- **One streaming path.** File mode is the frontend streaming a file at play speed over the same WebSocket as the mic, so the backend has no separate upload path and playback stays in sync for free.
- **Kaggle for everything heavy.** TTS rendering, training (resumable, because of the 12 h session cap), and the demo server behind a `cloudflared` tunnel.
- **Real-speech share is a sampling weight** (≤ 40% of training windows), so public data now and role-play later slot in without code changes.
- **Deadline 2026-11-21 (decision 19):** stage 2 (T18) is cut. The frozen backbone's outputs are cached once on Kaggle, so T17 trains the heads in minutes instead of paying a full 30 s encoder pass per window per epoch.
- **Interim test set:** VietMed `Tel` (WER on real phone audio) + held-out synthetic voices (scam detection). No public real-voice scam audio exists (T2), so real-voice scam accuracy waits for role-play: recordings arrive 2026-11-01 (T23), and their 20 test calls become the real-voice test set.

## Dependency Graph
```
T1 skeleton ──┬── T2 backbone spike (public real speech) ──────────────┐
              ├── T3 data-gen trial ──────────────────────────────────┤
              │                                                       ▼
              │                                              CHECKPOINT A (human)
              ├── T4 Detector API + Stub ──┬── T13 windows ── T14 session ── T15 server ── T16 replay
              │                            │                                  │
              │                            │                     (teammate starts frontend on --stub)
              ▼                            │
   T5 scripts ── T6 render ── T7 augment ── T8 align ── T9 public+check ── T10 bulk run
   T23 role-play recordings (you, Nov 1) + converter (T8, T9) ────────┤
                                                                      │
                                                            CHECKPOINT B (human)
                                                                      ▼
                 T11 net ── T12 train windows ── T17 stage 1 (cached features)   [T18 stage 2: after Nov 21]
                                                                      │
                                                    T19 evaluate ── T20 real Detector + bench
                                                                      │
                                                            CHECKPOINT C (human)
                                                                      ▼
                                                T21 Kaggle serve + tunnel ── CHECKPOINT D (handoff)
                                                  ▲
   T15 server ── T24 QR + links ── T25 screenshot OCR + text risk
   team test images (Nov 22) ──────┘
```

## Task List
### Phase 0: Foundation and risk spikes
- [x] T1: Repo skeleton (pyproject, extras, ruff, pytest, taxonomy)
- [x] T2: Spike: backbone size × 2 s trimmed encoder × left context → WER + latency. **Picked PhoWhisper-medium, padded 30 s input, prompt, no left context: 15.4% WER, 549 ms p95**
- [x] T3: Spike: script LLM trial (10 scripts) + TTS trial (2 calls, both engines)
- [x] T4: `Detector` API types + `StubDetector`

**Checkpoint A:** backbone chosen and recorded in SPEC.md; WER ≤ 10% looks reachable; script and voice quality approved by a native speaker.

### Phase 1: Data (data-gen) — in parallel with Phase 3a
- [x] T5: Script generation + validation
- [x] T6: Phrase-by-phrase TTS rendering → audio.wav + meta.json
- [x] T7: Phone-line augmentation
- [ ] T8: Word-level forced alignment (code done; real-model run and ear check in the T10 test run)
- [x] T9: Public real-speech converter + dataset check
- [ ] T10: Bulk run on Kaggle (1000 calls) + native-speaker review
- [ ] T23: Role-play recordings (you, by 2026-11-01: 20 test calls + extras for training) + `roleplay.py` converter

**Checkpoint B:** `check` passes on synthetic and real data; test splits are speaker-disjoint; ≥ 16/20 synthetic calls rated acceptable.

### Phase 2: Model
- [ ] T11: ScamWhisper network (tiny-config tests + overfit test)
- [x] T12: Training windows, targets, and real-speech sampler
- [ ] T17: Stage 1 training (heads only) on Kaggle: cache backbone outputs once, train heads on the cache
- [ ] ~~T18: Stage 2 training (LoRA joint) on Kaggle~~ cut for the Nov 21 deadline (decision 19); after the demo
- [ ] T19: Evaluation script + report
- [ ] T20: Real `Detector.load/analyze` + latency bench

**Checkpoint C:** real-voice test ≥ 80% scams alerted, ≤ 20% false alarms; WER reported (zero-shot; ≤ 10% needs stage 2, after the demo); ≤ 0.6 s per window on T4. Human review before deploying.

### Phase 3a: Backend service (built against `StubDetector`, parallel with Phases 1–2)
- [x] T13: Streaming windowing (PCM16 → 16 kHz → 2 s windows, silence)
- [x] T14: Session state, alert latch, summary, call registry
- [x] T15: FastAPI server: WebSocket protocol, worker, token, CORS, limits
- [x] T16: Reference replay client

**Checkpoint 3a:** `python -m live_app --stub` passes all API tests. Hand the stub URL and the SPEC-live-app API section to the frontend teammate.

### Phase 3b: Message and QR check (added 2026-10-29; CPU only, parallel with Phase 2)
- [ ] T24: QR code + link check (`msg_check/`, `SPEC-msg-check.md`, `POST /check/image`)
- [ ] T25: Message screenshot OCR + text risk

**Checkpoint 3b:** team test images: every QR decoded; ≥ 80% scam screenshots alerted, ≤ 20% false alarms. Hand the `/check/image` contract to the frontend teammate.

### Phase 3c: Deploy
- [ ] T21: Kaggle serve notebook + cloudflared tunnel + end-to-end run on real-voice test samples
- [ ] T22: Commercial-readiness license plan (B2B pitch)

**Checkpoint D (complete):** all success criteria in the five specs are met; the frontend teammate is connected to the real model.

## People tracks
| Who | What | Needed by |
|---|---|---|
| You + teammates (role-play) | record ≥ 20 role-play calls with transcripts and `labels.csv` (T23 format) | 2026-11-01 |
| Native speaker | rate 10 scripts + 2 calls (T3), 20 calls (T10) | T3, 2026-11-04 |
| Teammates (message check) | ≥ 40 message screenshots + ≥ 10 QR images with `labels.csv` (T24 format) | 2026-11-10 |
| Teammate (frontend) | build the UI against `--stub` now; an image-upload view against `POST /check/image`; switch to the Kaggle URL | stub now; upload view from 2026-11-08; Kaggle URL from 2026-11-16 |

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| ≤ 10% WER not reachable on 2 s conversational phone audio | Med | Decided: continue with best result. T2 baseline: medium 15.4% on 2 s windows vs 10.9% on whole utterances. **Accepted for the Nov 21 demo** (decision 19: no fine-tuning, so ~15%); stage 2 afterwards |
| Frozen backbone misses the 80/20 detection targets on real voices | High | Stage 1 sees role-play train calls; if T19 misses, the report says so at Checkpoint C and the team decides (no time for stage 2 before Nov 21) |
| Kaggle GPU quota (~30 h/week): render (T10) and feature cache (T17) both in week 2, estimated ~5–7 h each | Med | Both resumable; T10's `--limit 2` run and T17's first 100 windows measure the real time before the full runs |
| ~~Trimmed 2 s encoder hurts accuracy~~ **Happened (T2):** 304% WER zero-shot | High | Encoder input stays padded to 30 s |
| Padded 30 s input makes each training window a full encoder pass | Med | Stage 1 pays it once: backbone outputs are cached (~10 GB estimated at fp16; if too big for Kaggle's disk, cache every other window) |
| Medium's p95 (549 ms on an RTX 4060) is close to the 0.6 s budget; a T4 may be slower | Med | Measured in T20; if over, cap generated tokens (2 s of speech is ~10 words; the spike allowed 64 tokens) and shorten the prompt |
| Model learns TTS voices, fails on real voices | High | Real speech ≤ 40% of training windows, hundreds of cloned Common Voice voices, two TTS engines, phone augmentation, real-voice test set |
| ~~vietkemmai data unsuitable~~ **Happened (T2):** no scam-labelled audio | Med | Fallback in use: VietMed `Tel` for WER, held-out synthetic voices for risk; vietkemmai text used as script style examples; role-play when possible |
| Non-commercial dataset licenses (vietkemmai, Bud500) | Low now / High for B2B | Fine for the competition; replace before commercial use (noted in SPEC.md) |
| Script LLM refuses scam content | Med | Change prompt framing, then switch provider (T3) |
| Kaggle 12 h session / weekly GPU quota | Med | Resumable checkpoints, stage 1 is cheap, checkpoints stored as Kaggle Datasets |
| Tunnel latency or drop during demo | Med | Measured in T21; keep a recorded backup run of the demo; GPU inference ≤ 0.6 s leaves room |
| Public tunnel URL abused | Low | Token, CORS allow-list, concurrency and duration caps |
| Message check takes time from the call model | Med | CPU only, no GPU training; built in weeks 4–6 while Kaggle trains; PhoBERT upgrade only if the simple classifier misses |
| vietkemmai text or OCR mistakes don't match real SMS/Zalo screenshots | Med | Measured on the team's screenshots (T25); OCR spike first; if it misses, add Gemini-written messages after T10's scripts are done |

## Calendar (deadline 2026-11-21, decision 19; replanned 2026-10-29)
Done by Oct 29: T1–T9, T13–T16.

| Dates | Tasks (Kaggle / human items in bold) | Gate |
|---|---|---|
| Oct 29 – Nov 1 | finish 1000 scripts (Gemini quota, ~2 more days) · **T10 `--limit 2` test run: listening, ear check, AMR in Kaggle's ffmpeg** · voice pool (≥ 20 validated Common Voice clips) · hand the stub to the frontend · **T23 recordings (Nov 1)** | Checkpoint 3a |
| Nov 2 – Nov 4 | **T10 bulk render (~5–7 GPU-h)** · T23 converter · T11 net · T12 windows · **native speaker rates 20 calls (Nov 4)** | Checkpoint B |
| Nov 5 – Nov 8 | **T17: cache backbone outputs (~5–7 GPU-h), train heads** · T19 evaluate · T24 QR + links | |
| Nov 9 – Nov 12 | T19 report · T20 real Detector + bench · T25 OCR + text risk (**team test images Nov 10**) · T22 license table | Checkpoint C, Checkpoint 3b |
| Nov 13 – Nov 15 | T21 Kaggle serve + tunnel, end-to-end on real-voice test calls and test images | |
| Nov 16 – Nov 18 | rehearsal with the frontend on the Kaggle URL, backup demo recording | Checkpoint D |
| Nov 19 – Nov 21 | buffer | **Deadline** |

## Open Questions
None blocking. (Role-play: recorded by 2026-11-01, T23. Deadline: 2026-11-21, decision 19. WER: zero-shot for the demo.)
