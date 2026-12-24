# Spec: sprint to Friday 2026-12-25

**For:** BE (backend and model) and FE (frontend). **Runs:** Tue 22 Dec midday → Fri 25 Dec 18:00.

> **Changed on Tue 22 Dec (this overrides the text below):**
> - **One person does both roles.** FE's review (F1) and approval steps no longer apply.
> - **No new recordings.** S1, B5 and `s3` are dropped, so objective 3 (better detection) is too: only real-voice scam calls could move it. Detection stays on `s1`. **Rule 3** decides whether `s4` (`s1`'s recipe on `asr1`) replaces it for a better transcript, with no new claim about detection.
> - **Real speech for the fine-tuning comes from YouTube conversations instead** (`data_gen/youtube.py`), next to VietMed. B3 below is updated. These clips are never used to train detection: without scams among them, they would teach "real voice = safe" again (T26).
> - The branch is `rebuild-tauri-app`, not `sprint-dec25`.
> - **Fri 25 Dec, 00:07: the demo runs on `s4`.** The user chose it, after the Thu 22:00 freeze. `asr1` passed rule 1 (VietMed_009 WER 15.4% → 10.1%, synthetic val 28.3% → 12.0%). For rule 3, synthetic val recall is 76/76 and false alarms are 2.6% in the training log (`s1` 1.3%) and 6/77 in the full report (`s1` 10/77). **One demo call fails:** `s4` never alerts on rp-017 (fake bank, peak 40), which `s1` catches at 6 s. So rp-017 leaves the demo. No better detection is claimed.
**Module details stay in their own specs:** [SPEC-msg-check.md](SPEC-msg-check.md), [SPEC-live-app.md](SPEC-live-app.md), [SPEC-model.md](SPEC-model.md). This file says what to finish, who does it, by when, and how we decide it is good enough.

## Objective
By Friday 18:00:
1. **QR and links:** a subscriber or an operator checks a real screenshot or QR photo in the app and gets a correct answer. Measured on our own test images.
2. **Speech recognition:** PhoWhisper is fine-tuned on 2 s phone windows, and we know whether it beats the untuned model (15.4% word error rate, WER).
3. **Scam detection:** the model is retrained with real-voice scam calls, and we know whether it beats `s1` (5/10 scams alerted, 2/10 false alarms).
4. One rehearsed demo, one backup video, and docs that match what was measured.

For 2 and 3, the promise is a trained model and an honest comparison. A better number is the goal, not something we can guarantee. If the new model loses, the demo stays on `s1`.

## Where we are (Tue 22 Dec)
| Part | State | Missing |
|---|---|---|
| QR, links, message text (`msg_check/`) | Built today, tests pass. **Not committed** | Never measured on real images. 2 of 6 hand-written normal official messages raised a false alarm (an OTP notice, a Viettel plan reminder) |
| Apps (`pre-frontend/`) | Rebuilt today as one Tauri app with the image check in both pages. **Not committed; it replaces FE's 10 Dec version** | FE's review; an Android build; a test on a real phone |
| Speech recognition | Untuned PhoWhisper-medium: WER 15.4% (VietMed phone speech) | Stage 2 has no code yet |
| Detection | `s1`: 5/10 and 2/10 on 20 role-play calls | The training calls rp-021 to rp-040 were never recorded |
| Kaggle | Works | PhoWhisper is now gated on Hugging Face: training and serving need an `HF_TOKEN` |

**The biggest risk is the recordings.** The model has only heard real voices in normal calls, so it learned "real voice = safe". Speech fine-tuning does not fix that. Without new real-voice scam calls by **Wed 18:00**, we can't expect or prove better detection.

## Gates
| When | Gate | If it fails |
|---|---|---|
| **Tue 22:00** | Work is on a branch; FE has reviewed the new app; the Kaggle timing run is done | FE lists what must come back from the old app, and we port only that |
| **Wed 12:00** | Speech fine-tuning finished; WER known | Untuned speech model stays (rule 1) |
| **Wed 18:00** | ≥ 12 recordings (the minimum set) and all test images delivered | No detection claim this sprint; `s1` stays unless rule 3 allows a switch |
| **Thu 16:00** | Demo model chosen by the rules below | `s1` stays |
| **Thu 22:00** | **Freeze:** bug fixes only | Unfinished work moves to after the sprint |
| **Fri 18:00** | Rehearsed, video recorded, docs updated, merged to `main` | |

## Tasks

### Shared: people work, start today
**S1. Recordings (both; due Wed 18:00).** Follow [tasks/recording-brief.vi.md](tasks/recording-brief.vi.md); only its dates are out of date.
- [ ] ≥ 4 **new** speakers, 2 found by each of us. Nobody from the test calls: an, khang, khoa, khoi, linh, ngan, nguyen, phu, tuan.
- [ ] Every speaker's consent, in writing or recorded.
- [ ] Record the **minimum set of 12 first**, then the other 8:
  - Scam: rp-021, 022, 023, 024, 025, 029, 030, 032, 033
  - Normal: rp-035, 037, 039
- rp-021, 029, 032 and 039 are the validation calls (fixed by their IDs). Without them the model can't be chosen fairly, so **don't renumber or skip them**.

**S2. Test images (both, half each; due Wed 18:00).** In `samples/messages/` (git-ignored, so send them privately).
- [ ] 20 scam and 20 normal message screenshots from SMS, Zalo and Messenger. Blur the recipient's name and number.
- [ ] At least 8 of the normal ones are official messages: OTP, bank balance, data plan, delivery. That is the known weak spot.
- [ ] 10 QR images: links and VietQR payments with **invented** accounts, at least 5 photographed from a screen or paper.
- [ ] `labels.csv` with `id,label,kind,app`, e.g. `m-001,scam,message,zalo` or `q-001,scam,qr,`.
- [ ] For each QR image, `<id>.txt` with the exact content of its code.

### BE: backend and model
**B1. Commit and push (Tue, first).** Everything else waits for this: FE can't see the new app, and the Kaggle bundle only contains committed code.
- [ ] `pytest -q`, `ruff check .` and `pnpm test` pass; the work is on branch `sprint-dec25`, with a pull request for FE.

**B2. Kaggle access (Tue).**
- [ ] PhoWhisper's terms accepted on Hugging Face; `HF_TOKEN` stored as a Kaggle secret, never in a file or notebook cell.
- [ ] At least 20 GPU-hours left this week (see the budget below).

**B3. Fine-tune speech recognition → `asr1` (code Tue, training Tue night).** New file `scam_model/finetune.py`.
- Trains LoRA (r = 16) on the decoder's attention and the top 4 encoder layers, with **transcript loss only**. Then merges it and saves a normal PhoWhisper folder, `asr1/backbone/`, with its processor.
- Data: synthetic train calls, VietMed train, and YouTube conversations (`data_gen/youtube.py`, about 15 h). Real speech is **70%** of windows: the 40% cap protects the risk heads, which don't train here.
- Labels are written as PhoWhisper writes: no space before the first word, a full stop at the end. `targets()` from `windows.py` has neither; with it, the first 50 steps made WER worse (9.6% → 17.6% on 1 min).
- Saves a checkpoint every 500 steps, resumes, and stops itself after 5 h, so that the whole job (about 9 h) fits Kaggle's 12 h session. Every 500 steps it measures WER on the first 10 min of VietMed_009 and keeps the best.
- [x] Test with the tiny model: loss falls on 4 windows, resume works, and the merged model gives the same logits as the LoRA model.
- [x] Pilot on the laptop (RTX 4060, 48 min, 10 h of real speech, no synthetic calls): WER on all of VietMed_009 **15.4% → 10.5%** (`runs/asr-pilot`). The synthetic half of rule 1 is still open: that data is only on Kaggle.
- [x] A 200-step timing run before the long one: `finetune.sh 200`.
- [x] WER of `asr1` on all of VietMed_009 and on synthetic val: `finetune.sh` ends with it (`asr1/report-wer-val.md`). Read **only the WER**: it runs with `s1`'s heads, which don't fit the new speech model.

**B4. Let the heads use the new speech model (Tue–Wed).**
- [x] `train.py --backbone <folder>` (default: today's PhoWhisper), with a **separate cache folder** per speech model. Old cached outputs are wrong for a new one.
- [x] `infer.py` uses `<run>/backbone/` when it exists, so `s1` still loads as before.
- [x] `fit()` trains only on calls listed under `--data`. Today it takes every file in the cache, so leftover VietMed calls would silently change the recipe.
- [x] `train.sh` takes `ASR=asr1`, passes it on and copies `backbone/` into the run folder. `HF_TOKEN` comes from the notebook's environment (first cell in `finetune.sh`).

**B5. Prepare the recordings (Wed evening).** Runbook: T27 in [tasks/todo.md](tasks/todo.md).
- [ ] Drafts made with `python -m data_gen.draft samples`, then every call corrected by ear, best by someone who was in it (about 5 min per call; FE helps).
- [ ] `python -m data_gen.check data/roleplay` reports 0 problems and no test speaker in train. Uploaded as a Kaggle dataset.

**B6. Retrain detection (Wed–Thu).** Synthetic calls + the new recordings; do **not** attach VietMed, which made detection worse (T26).
- [ ] `s3`: untuned speech model. `s4`: `asr1`.
- Cache the synthetic calls for `s4` during Wednesday. Only the recordings then remain, and the heads train in minutes.
- [ ] Choose by the rules below, write the choice down, and **only then** score the 20 test calls, once.

**B7. Measure and fix the image check (Wed–Thu).**
- [x] `python -m msg_check.evaluate samples/messages` prints QR codes read, scams alerted, false alarms, and the misses.
- [x] Add our own written examples of official messages (normal and fake) to the text classifier's training data. Never use the test images for this.
- [ ] If scam QR codes are missed because `brand_mismatch` doesn't alert, make it alert, provided no normal image then alerts. Tell FE and update the flag table.

**B8. Serve and check speed (Thu evening).**
- [ ] The chosen model and `/check/image` both work through the Kaggle tunnel; `bench.py` p95 ≤ 0.65 s on a T4 (`s1`: 0.63 s).
- [ ] Demo calls picked again on that server: 2–3 scams that alert, 2–3 normal calls that stay quiet.

### FE: frontend
**F1. Review the new app (Tue).** It replaces your 10 Dec version, so check it before building on it.
- [ ] Run it with `python -m live_app --stub` and `pnpm dev`, and try both pages.
- [ ] List what must come back. Known differences: no print view in the console, no all/warning/safe filter in the subscriber's call log.
- [ ] Approve the pull request or comment on it. Your old version stays in git at `7964925`.

**F2. Finish the image check screens (Wed).** `src/shared/ImageCheck.vue`, `LinkFinding.vue`.
- [ ] Right words and colours for: payment code, link code, other code, several codes in one image, all 8 flag codes, text without a score, nothing found.
- [ ] Errors 401, 413, 415, 503 and "no connection" each show a message that says what to do.
- [ ] A link found by the check is **never clickable or opened**; it is plain text.
- [ ] Readable at 360 px wide; usable with a keyboard and a screen reader.

**F3. Android app (Wed–Thu).** Yours because BE's laptop has no JDK 17 or NDK. Steps in [pre-frontend/README.md](pre-frontend/README.md).
- [ ] A debug APK runs on a real phone and connects to the Kaggle `https://` address.
- [ ] Image check works from **both** the gallery and the camera, including a large camera photo.
- [ ] During `rp-010` the warning appears and vibrates; "Báo cáo cho nhà mạng" then shows in the console.
- **Fallback, decided Thu 12:00:** use the phone's browser (`pnpm dev --host`), which already works.

**F4. Try the test images in the app (Thu).**
- [ ] All 50 go through the real server. Send BE every wrong or confusing answer.

**F5. Backup video (Fri).**
- [ ] A screen recording of the whole demo with the final model, including one QR code and one scam message.

### Both: Friday
- [ ] Two full rehearsals from [tasks/demo-runbook.md](tasks/demo-runbook.md), on the Kaggle server and the phone's hotspot (campus Wi-Fi blocks phone to laptop). Add the image check as a demo step.
- [ ] `tasks/pitch-numbers.md` updated: new numbers in, and "Message or QR checks: not built" removed.
- [ ] `SPEC.md` decisions log, `SPEC-model.md`, `tasks/plan.md` and `tasks/todo.md` updated with results; pull request merged.

## Rules for choosing the model (fixed now, before any result)
**Rule 1, speech.** `asr1` is accepted only if its WER on VietMed_009 is at least 1 point lower than the untuned model's 15.4%, and its synthetic val WER is no more than 1 point above 28.3%. If it fails, `s4` is dropped.

**Rule 2, detection, with recordings.** A new model must pass T27's rule against `s1`:
- it alerts on at least as many of rp-021, 029 and 032, and no more often on rp-039;
- its synthetic val false alarms are at most 5 points above `s1`'s 1.3%.

If both `s3` and `s4` pass, take the one that alerts on more of the 3 scams, then the one with fewer false alarms. If still tied, take `s4` for its better transcript.

**Rule 3, detection, without recordings.** There is no `s3`, and `s4` has no real-voice validation. It may replace `s1` for its **transcript only**, if synthetic val recall stays ≥ 95%, false alarms rise by at most 5 points, and the demo calls still behave. We then claim nothing new about detection.

**Always:**
- The 20 test calls (rp-001 to 020) are never used for training, tuning or choosing. They were already used once to pick `s1`, so say so when quoting them.
- With only 4 validation calls, one call can decide. Report counts ("3 of 3"), never percentages.
- VietMed WER is medical phone speech. Quote role-play WER only once someone has checked the test transcripts by ear.
- The 75 threshold does not change.

## Targets
| What | Now | Target |
|---|---|---|
| QR codes read, 10 test images | not measured | 10 of 10 |
| Scam screenshots alerted | not measured | ≥ 16 of 20 |
| Normal screenshots falsely alerted | not measured | ≤ 4 of 20 |
| Image check time | about 3.3 s of OCR per screenshot (laptop) | ≤ 5 s |
| WER, VietMed test calls | 15.6% | ≤ 10% is the long-term target; this sprint, any gain that passes rule 1 |
| Role-play scams alerted | 5 of 10 | ≥ 8 of 10 |
| Role-play false alarms | 2 of 10 | ≤ 2 of 10 |

## Kaggle budget (estimates; the timing run corrects them)
| Run | GPU-hours |
|---|---|
| Timing run and WER checks | 2 |
| Speech fine-tuning (hard stop) | 8 |
| New cache for `s4` | 3 |
| Reports for `s3` and `s4` | 4 |
| Serving, bench and rehearsals | 3 |
| **Total** | **about 20 of the weekly 30** |

## If we run late, cut in this order
1. The last 8 recordings (keep the minimum set of 12)
2. The Android APK (use the phone's browser)
3. `s3`, if `asr1` passed rule 1 (train only `s4`)
4. Speech fine-tuning (train only `s3`)

Never cut: the minimum recordings, the test images, the rehearsals, the backup video.

## Not in this sprint
- Pasting a link or message as text; for now, check a screenshot of it.
- Hook and risk losses during speech fine-tuning (the joint stage 2 in SPEC-model). Separate steps reuse the existing trainer and show which change helped.
- Common Voice in the fine-tuning mix: it still needs converting to our format.
- A newer scam-site list: our copy ends in April 2025.
- iOS, a database, automatic blocking, detecting cloned voices.

## Boundaries
- **Always:** work on `sprint-dec25`; run the tests before pushing; tell each other before changing an API field.
- **Ask first:** new dependencies (`peft` is already approved), changing the threshold or the targets, anything that costs money.
- **Never:** commit audio, test images, weights or tokens; use real people's names or account numbers; open a link found in an image; switch the demo model after Thu 22:00.
