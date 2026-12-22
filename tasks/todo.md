# Tasks: Live Scam-Call Detector (backend)

Plan: [plan.md](plan.md). Sizes: S = 1–2 files, M = 3–5 files.
Every task also needs `pytest -q` and `ruff check .` to pass.

---

## Phase 0: Foundation and risk spikes

### T1: Repo skeleton
**Description:** Create the one-project layout from SPEC.md, with pyproject extras `[data]`, `[train]`, `[app]`, `[dev]`, ruff config (line length 100), a pytest config with a `live` marker, `.gitignore` (data/, runs/, .env, audio), `.env.example`, and `data_gen/taxonomy.py` (hooks + patterns, single source of truth).
**Acceptance criteria:**
- [ ] `pip install -e .[dev]` works on Windows ✅ and on Kaggle (T2 ran locally; verify at the first Kaggle run)
- [x] `pytest -q` runs (taxonomy test: 8 hooks, no duplicates)
- [x] `git init` done, nothing in `data/` or `runs/` tracked
**Verification:** `pip install -e .[dev]; pytest -q; ruff check .`
**Dependencies:** None
**Files:** `pyproject.toml`, `.gitignore`, `.env.example`, `data_gen/taxonomy.py`, `tests/data_gen/test_taxonomy.py`
**Size:** S

### T2: Spike: backbone × 2 s window × left context
**Description:** First inspect `vietkemmai/Data_voice_AI_human_scam` (full calls or utterances? how much human audio? labels?) and VietMed. Then on Kaggle GPU, transcribe ~30 min of VietMed test conversation in 2 s windows with PhoWhisper small, medium, and large: padded vs trimmed encoder, with and without 0.5 s left context, with previous-transcript prompt. Measure call-level WER against reference transcripts and latency per window. Record the table, the chosen backbone, and the dataset findings in SPEC.md.
**Acceptance criteria:**
- [x] WER + latency table in `runs/spike/report.md` (small, medium; large skipped, see result)
- [x] Chosen config = smallest model with best-WER config under 0.6 s/window (measured on an RTX 4060; T4 check in T20)
- [x] SPEC.md "Model choices" + SPEC-model.md updated with the decision
- [x] vietkemmai suitability as the interim real-voice test set recorded (fallback in plan.md risks)

**Result (2026-10-26):** PhoWhisper-medium, encoder input padded to 30 s, previous-transcript prompt, no left context: 15.4% WER, 395 / 549 ms (mean / p95) per window. Ran locally on an RTX 4060, not Kaggle (`notebooks/spike.ipynb` not written). Large skipped: 6 GB download at ~0.5 MB/s, and about 2× medium's compute would miss 0.6 s. Trimmed encoder: 304% WER zero-shot. 0.5 s left context: worse WER on both sizes.
**Verification:** Manual: report reviewed at Checkpoint A
**Dependencies:** T1
**Files:** `scam_model/spike.py`, `notebooks/spike.ipynb`, `SPEC.md`, `SPEC-model.md`
**Size:** M

### T3: Spike: script LLM + TTS trial
**Description:** Generate 10 scripts (5 scam, 5 normal) with the script LLM using the SPEC-data-gen JSON schema. Check for refusals. Render 2 calls with VieNeu-TTS and 2 with G-OmniVoice, using two cloned voices each. A native speaker rates them.
**Acceptance criteria:**
- [x] No refusals (or a prompt framing that avoids them is found)
- [x] ≥ 8/10 scripts rated natural and correctly labelled
- [x] Both TTS engines run on Kaggle; licenses re-checked on the model pages

**Result (2026-10-27):** gemini-3.5-flash-lite (free tier, 500 RPD): 0 refusals, 10/10 scripts natural and correctly labelled. TTS naturalness: G-OmniVoice 4/5 (RTF 0.43 on a T4), VieNeu 3/5 ("robotic pitch", RTF 0.15). Both: pauses and stops between phrases sound unnatural (fix in T6). G-OmniVoice's tokenizer is under the Boson Higgs Audio 2 Community License: no using its output "to improve any other large language model", and trained models must be named "Higgs Audio 2 …". Engine choice decided at Checkpoint A. Details: `runs/datagen-trial/notes.md`.
**Verification:** Manual: native-speaker ratings recorded in `runs/datagen-trial/notes.md`
**Dependencies:** T1
**Files:** `data_gen/scripts.py` (LLM step, local; reused by T5), `notebooks/tts_trial.py` (Kaggle), `runs/datagen-trial/notes.md`
**Size:** S

### T4: Detector API + StubDetector
**Description:** Implement the dataclasses (`Flag`, `WindowResult`, `CallState`) and the `Detector` interface from SPEC-model.md, plus `StubDetector`. The stub returns deterministic transcripts, flags on keywords, and a risk that climbs over windows. It unblocks the backend and the frontend.
**Acceptance criteria:**
- [x] `StubDetector.analyze` returns valid `WindowResult`s and carries `CallState`
- [x] `analyze` raises `ValueError` on wrong dtype, wrong shape, or a window longer than 2.5 s
- [x] The stub crosses call risk 75 after a known number of windows (for alert tests)

**Result (2026-10-26):** `scam_model/detector.py`. `CallState` is frozen (window index + sample count; T20 adds the prompt and GRU state). `analyze` also rejects windows shorter than 0.5 s, matching the spec's 0.5–2 s range. The stub reaches call risk 80 at window index 3 (+20 per window).
**Verification:** `pytest -q tests/scam_model/test_detector.py`
**Dependencies:** T1
**Files:** `scam_model/detector.py`, `tests/scam_model/test_detector.py`
**Size:** S

### ✅ Checkpoint A (human review)
- [x] Backbone decision recorded; WER gap to 10% known (15.4% on 2 s windows; closed by window fine-tuning in T17/T18, not a bigger model: large skipped, see T2)
- [x] Script + voice quality approved (10/10 scripts; VieNeu only, see T3)
- [ ] Detector API frozen, so backend and frontend can start

---

## Phase 1: Data (data-gen)

### T5: Script generation + validation
**Description:** `data_gen/scripts.py`: prompt + JSON schema, balanced sampling over patterns (50/50, ≥ 30% hard negatives), validation rules from SPEC-data-gen (phrase count and length, hook counts, fake-number regex), retry on invalid output, generator metadata.
**Acceptance criteria:**
- [x] Each validation rule has a passing and a failing test (fake LLM)
- [x] `--n 20` against the real LLM produces 20 valid scripts with balanced labels

**Result (2026-10-27):** gemini-3.5-flash-lite, prompt v3: 20/20 valid, 10 scam / 10 normal, all 13 patterns, 8/10 normals hard negatives, 20–45 phrases (avg 34), 0 refusals. 23 requests for 20 scripts: the 3 retries were all phrases over 12 words with no punctuation to split at. So T10's 1000 scripts need ~1150 requests ≈ 2.5 days of the 500/day free quota. The loop is now `generate()` (fake-LLM tests: retry, refusal, give-up, metadata, resume). `plan()` alternates scam/normal so `plan(k) == plan(n)[:k]`: `--n 1000` into the same `--out` keeps these 20 and stays balanced if stopped early; resume refuses a folder whose labels don't match the plan. The daily-quota 429 exits with "rerun later: it resumes".
**Verification:** `pytest -q tests/data_gen/test_scripts.py`; manual run `python -m data_gen.scripts --n 20`
**Dependencies:** Checkpoint A
**Files:** `data_gen/scripts.py`, `tests/data_gen/test_scripts.py`
**Size:** S

### T6: Phrase-by-phrase TTS rendering
**Description:** `data_gen/render.py`: render each phrase with the assigned voice (caller/callee, VieNeu-TTS), concatenate with natural pauses (150–600 ms), write `audio.wav` (16 kHz mono PCM16) + `meta.json` with phrase timings + `manifest.csv`.
**Acceptance criteria:**
- [x] Phrase timings match the concatenated audio exactly (tested with a fake sine-wave TTS)
- [x] Voice pairs rotate (≥ 2 distinct pairs per 100 calls)
- [x] Re-running skips calls that already exist (so Kaggle sessions can resume)
- [x] Natural pauses (T3 rating: gaps and stops sounded unnatural): trim each phrase's leading/trailing TTS silence; short gaps (≈ 50–200 ms) inside a speaker's run, longer (≈ 150–500 ms) at turn changes

**Result (2026-10-27):** `render_call` trims TTS silence (−40 dB of the phrase's loudest 10 ms), resamples 48 → 16 kHz, and counts phrase times in samples. Voices are seeded by `call_id`, so a resumed run assigns the same pair. Held-out voices: every 10th reference voice is test-only, and 1 scam + 1 normal call in every 20 ids goes to `out/test/` (≈ 100 of 1000), because the interim test set needs unseen voices and T10's render can't be redone cheaply. `meta.json` is written last, atomically (the resume marker); `manifest.csv` is rebuilt from all `meta.json` files; one failing call is logged and skipped. **Not yet heard:** the pauses are tested on a sine "voice" only; listen to `--limit 2` on Kaggle before T10. The voice pool (≥ 20 Common Voice speakers as `<voice_id>.wav`) is built in T10.
**Verification:** `pytest -q tests/data_gen/test_render.py`
**Dependencies:** T5
**Files:** `data_gen/render.py`, `tests/data_gen/test_render.py`
**Size:** S

### T7: Phone-line augmentation
**Description:** Add to rendering: 8 kHz band-limit (300–3400 Hz), codec simulation via ffmpeg (AMR/Opus round-trip), background noise at random SNR 5–25 dB, random gain. Parameters recorded in `meta.json`.
**Acceptance criteria:**
- [x] Length and sample rate unchanged; timings still valid
- [x] Augmentation parameters seeded and recorded

**Result (2026-10-27):** `data_gen/augment.py`, called by `render_all` for every call: colored noise (white to brown) at 5–25 dB SNR, then either the 300–3400 Hz band + AMR-NB at 4.75–12.2 kbps (network calls) or Opus at 12–24 kbps (app calls), then −12…0 dB gain. Parameters come from the call's seeded rng and go into `meta.json` as `augment`. The codec output is cut back to the input length; AMR shifts audio by ~5 ms. `render_all` checks ffmpeg's AMR-NB and Opus encoders before any TTS work. The augmented audio is the only copy, so T8 must align the clean audio inside `render_all`, before `augment()`. **Listening (2026-10-28):** 3 samples (AMR 20.7 dB, AMR 6.8 dB, Opus 20.2 dB) made from validated Common Voice clips were all clear.
**Verification:** `pytest -q tests/data_gen/test_augment.py`; listen to 3 samples
**Dependencies:** T6
**Files:** `data_gen/render.py` (or `data_gen/augment.py`), `tests/data_gen/test_augment.py`
**Size:** S

### T8: Word-level forced alignment
**Description:** Add word timings inside each phrase using CTC forced alignment (torchaudio MMS_FA; fall back to PhoWhisper word timestamps). Used for synthetic and real-speech data.
**Acceptance criteria:**
- [x] Every word gets start/end times inside its phrase bounds
- [ ] 10 calls checked by ear: timings within ±0.3 s
**Verification:** `pytest -q tests/data_gen/test_align.py` (synthetic tone fixture); manual check on 10 calls

**Result (2026-10-29):** `data_gen/align.py`. torchaudio removed `forced_align` in 2.9 (Kaggle's likely version), so the MMS_FA weights load from the HF copy `MahmoudAshraf/mms-300m-1130-forced-aligner` (pinned revision, ~1.2 GB, CC-BY-NC 4.0) through `transformers`, and the Viterbi path is numpy (tested against brute force over all CTC paths, including repeated letters). Each phrase is aligned on its own slice of the clean audio inside `render_all`, before `augment()`. Text is romanized (tone marks dropped, đ → d); digits have no letters, so such words share the gap between their neighbours. A call whose phrase is too short for its letters fails and is logged. **Real model, locally (2026-10-29):** `mms()` loads (28 s) and aligns 18.5 s of validated Common Voice speech (4 sentences, 2 speakers) in 0.95 s; each sentence's first word starts within 0.04 s of the audio onset. The ±0.3 s ear check on 10 synthetic calls happens in the T10 Kaggle test run.
**Dependencies:** T6
**Files:** `data_gen/align.py`, `data_gen/render.py`, `tests/data_gen/test_align.py`
**Size:** S

### T9: Public real-speech converter + dataset check
**Description:** `public.py`: convert VietMed into the dataset format (whole recordings stitched from utterances, 16 kHz wav, transcript, aligned words, `label: null`, `source: public:vietmed`); `Tel` test recordings = fixed WER test split. `check.py`: stats by label/pattern/voice/duration/source, integrity checks, test-split speaker-disjointness check. (Role-play converter: T23.)
**Acceptance criteria:**
- [x] Converter handles missing transcripts and bad audio with clear errors (fixture-based tests)
- [x] `check` fails if any test speaker appears in a train sample
- [x] VietMed converted and passing `check`
**Verification:** `pytest -q tests/data_gen/test_public.py tests/data_gen/test_check.py`

**Result (2026-10-29):** `public.py` makes one call per VietMed recording (utterances back to back in time order, as in T2, so WER stays comparable; 8 → 16 kHz; words aligned per utterance). An utterance without text, with unreadable audio, or that fails alignment is skipped and reported, not the whole recording. VietMed train + dev → `data/real/train` (15 calls, 9.8 h, 34 speakers); `Tel` test → `data/real/test` (2 calls, 65 min, 5 speakers, none in train or dev). 0 utterances skipped; `check data/real`: 0 problems. Converted locally on the RTX 4060 in 21 min; `data/real` is 1.2 GB. With stage 1 only (decision 19) training doesn't use it, so it never has to reach Kaggle: T19's WER test runs locally. Word spans cover 97–98% of each utterance (median); CTC spans are short (median 120 ms), so windowing should use word midpoints, as SPEC-model already does. `check.py` validates every call against the contract (audio format, folder/split, source/label/pattern, phrase order and bounds, speakers, hooks, words = text, word bounds), the manifest, and train/test speaker overlap.
**Dependencies:** T8
**Files:** `data_gen/public.py`, `data_gen/check.py`, two test files
**Size:** M

### T10: Bulk generation on Kaggle
**Description:** Generate 1000 scripts, render and align them on Kaggle (resumable), save as a Kaggle Dataset. Download Common Voice vi reference clips for voice cloning, from `validated.tsv` only with 0 down-votes (invalidated clips are often unintelligible: the first local T7 listening test used them by mistake). A native speaker reviews 20 random synthetic calls.
**Acceptance criteria:**
- [ ] 1000 synthetic calls + public real data pass `check`
- [ ] ≥ 16/20 synthetic calls rated acceptable
**Verification:** `python -m data_gen.check data/synthetic`; `python -m data_gen.check data/real`; review notes

**Progress (2026-10-30):** 1000 scripts done (500 scam / 500 normal, all 13 patterns, 20–51 phrases). Voice pool: `notebooks/pick_voices.py` takes each Common Voice speaker's best-voted validated clip (≥ 2 up-votes, 0 down-votes, 4–8 s): 174 voices (≈ 17 test-only), 45 male / 14 female / 115 unlabelled; median speech-to-background 49 dB; 3 clips clip (cv-353f059e, cv-877cec4e, cv-f5ea0cd5) and 1 is noisy (cv-509ae95a): listen to these first. T3's caller/callee moved to `data/voices/t3/`. Kaggle: `notebooks/bundle.py` zips code (HEAD) + scripts + voices (42 MB); `notebooks/datagen.sh` installs VieNeu, gets an ffmpeg with AMR-NB if Kaggle's lacks it, renders (`2` = test run with Audacity word labels), runs `check`. Each progress line now shows render time, so the test run gives the real speed. Open: gender of address words ("anh"/"chị") vs voice gender, decided after the test run and review.
**Test run (2026-10-30, Kaggle T4):** 2 calls, 0 failed; 84 s of audio in 21 s once warm (≈ 4× real time), so the ~25 h of audio takes ≈ 6–7 h (Kaggle's 12 h session limit leaves room; resume with `PREV=`). Kaggle's and Ubuntu's ffmpeg lack AMR-NB, so `datagen.sh` fetches BtbN's static build.
**Full run (2026-10-30/31):** 1000 rendered, 0 failed, `check` 0 problems: train 900 calls / 22.8 h / 157 voices, test 100 / 2.3 h / 17 voices. But test normals were only delivery, customer_service, work_call: a fixed test slot every 10 pairs aliases with the 6-pattern normal cycle, so the hard negatives bank_reminder and family were missing. Fixed in `render.assign` (normal test slot shifts every other block): 25 calls move each way and are re-rendered with `PREV=`; test now has every pattern (7–9 each); `check` flags a call in both splits.
**Final (notebook version 3):** `check` 0 problems; train 900 / 22.8 h / 157 voices (normal patterns 74–76 each), test 100 / 2.4 h / 17 voices with all 13 patterns. Native-speaker review set (10 scam + 10 normal, every pattern, `random.Random(2026)`): train/syn-000016 000083 000167 000181 000394 000428 000446 000487 000590 000613 000685 000742 000771 000785 000787 000790 000880 000990 000993, test/syn-000998.
**Review (2026-11-03):** the listener heard callees "in slow motion", with large gaps between words. Measured on the 20 review calls against the role-play recordings: word speed is the same (median 5.3 vs 5.2 syllables/s without pauses), silence inside lines is not (25% vs 9%). VieNeu leaves pauses inside a line, up to about 6 s; 12 of 711 lines take over 0.6 s per word, all in 4 calls, 11 of the 12 from cv-e114dc06 and cv-72fd65f4. It follows the voice, not the role: callees are slower in 10 of 20 calls, and cv-b7e75082 has the same pace in both roles. In those lines the aligner also puts every word before the gap, so their word times are wrong too. Fix: `render.shorten_pauses` cuts pauses inside a line to 0.2 s before alignment. Word speed and the voice pool are unchanged, so the split stays. Tried on the delivered audio, where noise hides some pauses: speakers under 3 syllables/s drop from 10 to 3 of 40; the median only moves from 3.64 to 3.82 (role-play 4.89 on word spans), because the many short pauses stay. **Second listen (2026-11-06): still "a bit unnatural".** Measured with the same aligner on both sets, the words themselves are longer than in the role-play calls (median 0.16 vs 0.10 s), and 59% of word gaps are over 80 ms vs 34%. So the earlier "same word speed" (an energy measure on noisy audio) was wrong. Added `render.faster`: each phrase is sped up by `TEMPO` with its pitch kept (ffmpeg `atempo`), after the pause cut. Of x1.2 and x1.3 on 3 calls, the reviewer picked **x1.3**. Line pace (aligner word spans, 10/50/90th percentile) goes from 3.4/4.3/5.3 syllables/s after the cut to about 4.5/5.6/6.8, inside the role-play range of 3.3/5.2/7.8. **Test run (2026-11-06, code at ec348c7, `datagen.sh 41`):** 41 rendered, 0 failed, `check` 0 problems. Against the old render and role-play (aligner measures): speaker pace median 5.21 syllables/s (old 3.99, role-play 4.89); speakers under 3.5 syllables/s 1 of 82 (old 11 of 40, role-play 2 of 40); word gaps over 80 ms 38% (old 59%, role-play 34%); syn-000016 117 s → 88 s. Left over: 3 of 1397 lines are far too long but loud all the way through, so this is extra TTS sound, not pauses, and the aligner squeezes the words into part of the line (syn-000040 caller at 16 s and 72 s, cv-e114dc06; syn-000008 at 62 s). **Full re-render (2026-11-07, ec348c7):** train 900 calls / 17.2 h, test 100 / 1.8 h (was 22.8 h / 2.4 h). Speaker pace 10/50/90th percentile 4.19/5.24/6.36 syllables/s; 25 of 2000 speakers under 3.5; word gaps over 80 ms 38%; lines over 0.6 s per word 26 of 34476. The same 20 review calls, re-rendered, are packed as `review-v2.zip` by a Kaggle cell. `check`: rendered 1000, failed 0, **0 problems**; train 900 / 157 voices (450 scam / 450 normal, every pattern 64–76), test 100 / 17 voices (50/50, every pattern 7–9). Render took 5.5 h on a T4. The 20 ratings and the T8 word-timing check are done on this render. Pre-flight: `datagen.sh 41` includes syn-000016 and syn-000040, which use two of the slowest voices.
**Dependencies:** T5–T9
**Files:** `notebooks/pick_voices.py`, `notebooks/bundle.py`, `notebooks/datagen.sh`
**Size:** S (code), long-running

### T23: Role-play recordings + converter
**Description:** Real human voices for the test set (the only real-voice scam test we can have: no public Vietnamese scam audio exists) and for training. Two parts:

**(a) Recordings: you, due 2026-11-01.** No code dependency; start now.
- **Who:** 2+ speakers. Each one agrees that their voice is used for training, testing and the demo (a written or recorded "yes" is enough). Use nicknames as speaker IDs, not full names.
- **How many:** 20 **test** calls (10 scam, 10 normal), made only by speakers who appear in no `train` call. Calls beyond those 20 are `train`.
- **How:** a real phone call, recorded on one phone (call recorder, or speakerphone recorded by a second phone), so the audio sounds like a phone line. 1–3 min each. Start from a T3/T5 script or improvise, but speak naturally. Invented names, numbers and organisations only.
- **Files** in `samples/` (git-ignored):
  - `samples/<id>.m4a` or `samples/<id>.mp4` (`<id>` like `rp-001`)
  - `samples/<id>.txt`: a **verbatim** transcript, corrected by listening (what was said, not the script), one phrase per line: `caller: [urgency] Anh phải chuyển tiền ngay.` or `callee: Dạ, em nghe.` (no bracket = `none`). Hooks: `none`, `authority_impersonation`, `urgency`, `fear_of_loss`, `credential_request`, `money_transfer`, `secrecy`, `reward_lure`.
  - `samples/labels.csv`: `call_id,label,pattern,split,speakers`, e.g. `rp-001,scam,fake_police,test,an;binh` (`speakers` = caller;callee). Patterns: scam `fake_police`, `fake_bank`, `fake_delivery_fee`, `prize_lottery`, `relative_emergency`, `fake_telco`, `investment_job`; normal `bank_reminder`, `delivery`, `family`, `customer_service`, `friend_chat`, `work_call`.
  - `samples/cuts.csv` (optional): `call_id,start_s,end_s,reason`, spans of a recording to drop (side talk, a take falling apart); `end_s` may be `end`. The recording itself stays untouched.

**(b) Converter: `data_gen/roleplay.py`.** Decode to 16 kHz mono (ffmpeg), drop the `cuts.csv` spans, word timings by forced alignment (T8), phrase times from their first and last word, write `data/roleplay/train/` and `data/roleplay/test/` in the dataset format (`source: "roleplay"`).
**Acceptance criteria:**
- [ ] (a) ≥ 20 calls in `samples/` by 2026-11-01: 10 scam + 10 normal marked `test`, no test speaker in any `train` call, a consent "yes" from every speaker
- [x] Converter rejects with a clear error: missing or extra `labels.csv` row, missing transcript, unknown hook/speaker/label/pattern/split (fixture tests)
- [x] All recordings converted; `check` passes on `data/roleplay`; test split speaker-disjoint (2026-11-10: 20 test calls, 0.3 h, 9 speakers, 0 problems; no train calls yet)
- [ ] 5 calls checked by ear: phrase timings within ±0.3 s

**Progress (2026-11-02):** 20 recordings in `samples/` (16 min, 25–77 s each, shorter than the 1–3 min asked for; stereo with identical channels). No transcripts came with them, so `samples/rp-*.txt`, `labels.csv` (10 scam / 10 normal, all `test`, `speakers` empty) and `cuts.csv` (6 spans, 55 s) are drafts: PhoWhisper-large (whole-file, pause-split and finer pause-split passes) merged by reading, not yet heard by anyone. `samples/review.md` lists the removed spans and the lines to check by ear. All 20 align to the cut audio with no failures, but the MMS frame score can't find wrong lines: lines every pass agrees on score as low as 0.01. All 10 normals are `friend_chat`, so the test set has no role-played hard negatives.
**Converter (2026-11-03):** `data_gen/roleplay.py` validates everything before touching audio and lists all problems at once. Beyond the list above it also rejects: a scam call with no hook tags (T12's risk target starts at the first hook), a mistyped tag that would count as spoken words, and output folders `labels.csv` no longer explains (a dropped or re-split call; it never deletes them itself). Every run reconverts every call, so corrected transcripts take effect. Tried on the real recordings in a scratch copy with placeholder speakers: 20 calls in 80 s on the RTX 4060, `check` 0 problems. `data/roleplay` is not written yet: the real `samples/` fails on purpose until the `speakers` column is filled.
**Verification:** `pytest -q tests/data_gen/test_roleplay.py`; `python -m data_gen.roleplay --src samples --out data/roleplay`; `python -m data_gen.check data/roleplay`
**Dependencies:** (a) none; (b) T8, T9
**Files:** `data_gen/roleplay.py`, `tests/data_gen/test_roleplay.py`, `.gitignore` (`samples/`)
**Size:** S (code) + recording time

### ✅ Checkpoint B (human review)
- [ ] Dataset stats reviewed (balance, durations, voices, real-speech share)
- [ ] Interim test splits confirmed and speaker-disjoint

---

## Phase 2: Model

### T11: ScamWhisper network
**Description:** `net.py`: load PhoWhisper-medium (T2) with encoder input padded to 30 s, add hook head, attention pools (acoustic pool masked to the window's real frames), projection, GRU call memory, risk head. A tiny random-init config for tests.
**Acceptance criteria:**
- [x] Forward pass works at 0.5 s and 2 s input; output shapes match SPEC; padding frames don't change the acoustic pool
- [x] Tiny model overfits 4 windows (total loss → near zero)
- [x] Loss masking: plain-speech batches contribute only transcript loss

**Result (2026-11-03):** `backbone()` (what T17 caches), `embed()`, `hook_head` and `call_memory()` are separate, and `forward()` chains them. `call_memory()` takes one window live or a whole call in training; both give the same result (tested). A window with no words pools to zeros instead of NaN. T20: `window_risk` is `call_memory()` from a new state, so it needs no extra head. **Real PhoWhisper-medium (RTX 4060):** logits equal Whisper's own, 3.2 GB peak; see T12 for the position check.
**Verification:** `pytest -q tests/scam_model/test_net.py`
**Dependencies:** Checkpoint A
**Files:** `scam_model/net.py`, `tests/scam_model/test_net.py`
**Size:** M

### T12: Training windows, targets, sampler
**Description:** `windows.py`: cut calls into 2 s windows (random offset), targets (words by midpoint, hook per token, risk label schedule from first hook), sampler giving real speech ≤ 40% of windows and the plain-speech share in stage 2. For the demo (decision 19), real speech means role-play train calls only, and there is no stage 2 share.
**Acceptance criteria:**
- [x] Word-midpoint and hook alignment tested on a hand-made meta.json
- [x] Risk label is "normal" before the first hook and "scam" after it
- [x] Sampler share within ±2% of target over 10k draws; test split never sampled

**Result (2026-11-03):** `cut` follows live-app's last-window rule and normalizes text like PhoWhisper's own output (lowercase, no punctuation), so teacher-forced states match what inference sees. `targets` gives a token's hook to the decoder state that reads that token. The sampler is call-level (the GRU needs a call's windows in order) and only caps real speech at 40%; below the cap, real calls keep their natural share. **Checked against the real model on 8 role-play calls (143 windows):** the decoder sequence is identical to `generate()`'s with a prompt, word-by-word tokens equal whole-string tokens, and teacher-forced next-token accuracy is 68.0% against 0.7% for a deliberate off-by-one control. **Today's real share is 0%:** all 20 role-play calls are `test`, so training never hears a real voice until extra `train` calls exist from other speakers. T17 still has to build the 85/15 split and collate windows.
**Verification:** `pytest -q tests/scam_model/test_windows.py`
**Dependencies:** T11, data format from T9
**Files:** `scam_model/windows.py`, `tests/scam_model/test_windows.py`
**Size:** S

### T17: Stage 1 training (heads only)
**Description:** `train.py` stage 1 with the backbone frozen; loss weights; logging; checkpoint + resume; Kaggle notebook. Decision 19 (deadline Nov 21): the backbone never trains, so its outputs per window (real encoder frames + teacher-forced decoder states, fp16, one random offset per call) are cached once on Kaggle (estimated ~5–7 GPU-h and ~10 GB for 1000 calls; time the first 100 windows before the full run). The heads then train on the cache for many epochs. Only labelled calls (synthetic + role-play train) are cached: VietMed has no loss in stage 1.
**Acceptance criteria:**
- [x] The cache is resumable (like render) and the heads give the same outputs from the cache as from the live backbone on a few windows
- [x] Resume after interruption continues from the same step
- [x] Validation risk loss decreases; hook F1 on val reported (2026-11-12: lowest at step 700, then rises; see Result)

**Code (2026-11-07):** `python -m scam_model.train --data <roots> --cache <dir> --out <dir>` caches each call not cached yet into one file (window's real encoder frames + its own tokens' decoder states, fp16; the prompt's states aren't needed), then trains hook head, pools, GRU and risk head with the backbone on PyTorch's `meta` device (no weights loaded). Val = 15% of calls fixed by a hash of the id, so role-play calls added later don't reshuffle it. Hook class weights: square-root inverse frequency. `last.pt` (with optimizer and RNG state) and `best.pt` (heads only, lowest val risk loss) are saved at each eval; `log.csv` adds val risk loss, hook macro-F1, alert recall and false alarms at 75. Tests: cached path = live `forward()` window by window (batches of 2, so padding is covered); 2 steps + resume to 4 = 4 straight, bit for bit. Kaggle: `notebooks/train.sh`. **Local run on the 41-call test render (RTX 4060, fp16):** 37 calls, 1256 windows at about 3.1 windows/s, 227 KB per window. So the full 900 calls are about 31k windows, ≈ 7 GB and ≈ 2.8 h here; the T4 timing run gives Kaggle's figure. Training ran (30 train / 7 val calls) but overfits at that size, so its numbers mean nothing yet.
**Result (2026-11-12, Kaggle T4, 2000 steps, `runs/s1/log.csv`):** val risk loss 0.162 at step 100, lowest 0.115 at step 700 (0.115–0.12 from step 200 to 700), then rises steadily to 0.222 at step 2000 while train loss stays near 0.60: the heads overfit after ~700. `best.pt` = step 700: synthetic val hook macro-F1 0.377, recall 100%, false alarms 1.3% (1 of 77 normal val calls). Synthetic val shares voices with training, so these are not real-world numbers (T19 has the real-voice test).
**Verification:** `pytest -q tests/scam_model/test_train.py` (tiny model, 2 steps + resume); Kaggle run log
**Dependencies:** T12, Checkpoint B
**Files:** `scam_model/train.py`, `notebooks/train.sh`, `tests/scam_model/test_train.py`
**Size:** M

### T18: Stage 2 training (LoRA joint): cut for the Nov 21 deadline (decision 19), after the demo
**Update (2026-12-22, decision 21): transcript-only fine-tuning, code done.** `scam_model/finetune.py` (LoRA r = 16 on the decoder's and the top 4 encoder layers' attention), `data_gen/youtube.py` (VietSuperSpeech clips PhoWhisper agrees with within 15% WER; 68% of the clips of the first 12 videos passed), `notebooks/finetune.sh` (data, training and WER report in one Kaggle job), `train.py --backbone`. Two problems found on the real model:
- 16 windows at once need about 14 GB: a batch now goes through in groups of 4 (4.9 GB).
- `targets()` as labels trained the text format, not the words: WER went from 9.6% to 17.6% in 50 steps (1 min of VietMed_009). Labels now follow PhoWhisper's own format, and the loss starts at 0.55 instead of 2.0.

**Pilot (2026-12-22, RTX 4060, 700 steps in 48 min, VietMed + 60 YouTube calls, no synthetic):** WER on VietMed_009 15.4% → 10.5% through `evaluate.py`; on its first 10 min 14.2% → 10.8% (step 350) → 10.3% (step 700). VietMed_009 is medical phone speech like most of the training data, so other calls may gain less.

The original plan (joint, with the hook and risk losses) stays below, not planned.

**Description:** Add stage 2: LoRA on decoder attention and top encoder layers, plain-speech mix (Common Voice vi), all three losses. Run it on Kaggle.
**Acceptance criteria:**
- [ ] Val WER not worse than the untuned backbone; val risk/hook metrics improve over stage 1
- [ ] Checkpoint saved as a Kaggle Dataset
**Verification:** Kaggle run log + val metrics in `runs/s2/`
**Dependencies:** T17
**Files:** `scam_model/train.py`, `notebooks/train.ipynb`
**Size:** S

### T19: Evaluation script
**Description:** `evaluate.py`: run calls window by window through the model (same path as inference), call-level WER (normalized), hook macro-F1, alert recall and false alarms at threshold 75, markdown report.
**Acceptance criteria:**
- [x] Metric functions tested on fake predictions with known answers
- [ ] Report covers synthetic val, real-speech val, and each interim test split, separately (code done: one row per dataset and split; the reports wait for T17's checkpoint)

**Code (2026-11-10):** `evaluate.py` streams each call through live-app's own `session.process` (2 s windows, last ≥ 0.5 s, silent windows skipped, failing windows counted, alert latched at 75), so it scores what the operator would see. WER: call-level over a dataset's calls (jiwer). Hook F1: macro (`train.macro_f1`) on the word pairs the WER alignment matches, so transcription errors count against it; each word's hook is read back from its window's flags. The report adds the missed scams and false alarms. It needs the real inference path, so T20's Detector came forward (see T20). Checked with random heads on the 4 held-out calls of the 41-call render: end to end, 0.42 s/window on the RTX 4060, zero-shot WER 24.1% on synthetic phone audio. The synthetic data is only on Kaggle, so `train.sh` writes `s1/report-val.md` and `s1/report-test.md` after training; VietMed and role-play run locally: `python -m scam_model.evaluate --ckpt runs/s1 --data data/real data/roleplay --split test --report runs/s1/report-real.md`.
**Real-voice test (2026-11-12, step-700 checkpoint, RTX 4060, ~1.2 windows/s with the GPU shared):** role-play 20 calls: scams alerted 7/10 (missed rp-004 fake_police max risk 44, rp-008 fake_delivery_fee 66, rp-014 fake_bank 49), normals alerted 2/10 (rp-019 96, rp-020 98, both friend_chat), alerts 2–52 s after the start (median 16 s), WER 38.4%, hook F1 0.259. VietMed Tel 2 calls / 65 min: WER 16.3% (T2: 15.4% on 30 min); both calls have no scam labels yet both reach risk 100 (alerts at 22 s and 4 s), so counted as normals 4 of 12 real non-scam calls would alert. Role-play WER can't be read yet: the references are unheard drafts (T23). Synthetic val/test reports: Kaggle run started 2026-11-12 with the rebundled code (cb9cf4b) and `PREV=` the T17 output.
**Verification:** `pytest -q tests/scam_model/test_evaluate.py`
**Dependencies:** T11 (can be written in parallel with T17/T18)
**Files:** `scam_model/evaluate.py`, `tests/scam_model/test_evaluate.py`
**Size:** S

### T20: Real Detector + latency bench
**Description:** Implement `Detector.load/new_call/analyze` on the trained checkpoint (transcript prompt, GRU state in `CallState`), and `bench.py`.
**Acceptance criteria:**
- [x] `analyze` over a call gives the same results as `evaluate.py` on that call (by construction: evaluate calls it)

**Detector (2026-11-10, written for T19):** `scam_model/infer.py`; `Detector.load(path)` returns it, so `detector.py` still imports no torch and the stub runs without it. Per window: the encoder once, `generate()` from its output (T2's decoding; same words as `spike.transcribe_stream` on 15 windows of syn-000018), then one decoder pass over `windows.prompt_head()` + the transcript one word at a time: the decoder input training cached (`prompt_head` is shared with `targets`). Flags: runs of words with the same argmax hook, score = mean token probability. `CallState` gains `words` (prompt) and `memory` (GRU state), additive. Left: `bench.py`, T4 latency, the concurrent-call cap.
**Bench (2026-11-13):** `bench.py` times `analyze()` on every full 2 s window of `--data`'s test calls, one call after another with its state carried, after 10 untimed warm-up windows; it prints mean/p50/p95/max, the cap ⌊2 s / p95⌋ and GPU-seconds per call-minute. Laptop smoke run (step-700 checkpoint, role-play, 40 windows): p95 2.7 s, but meaningless: the same windows take 0.2 s or 1.0 s with no link to transcript length (3–13 words, no repetition loops), so the shared laptop GPU sets the time. The T4 run decides.
**T4 bench (2026-11-14, s1, Tesla T4, 300 windows after 10 warm-up):** mean 0.486 s, p50 0.487 s, p95 0.628 s, max 0.785 s. Cap ⌊2 / 0.628⌋ = 3. GPU time 14.6 s per call-minute (upper bound). Through the tunnel (T21) p95 was 0.96 s, so the network adds about 0.3 s.
- [ ] ≤ 0.6 s per 2 s window on a Kaggle T4 (p95): **missed by 0.03 s** (0.628 s). The live 2 s target still holds (T21: p95 0.96 s end to end); it only costs a 4th concurrent call.
- [x] Pitch numbers from the bench: 3 concurrent calls per T4 (unbatched), 14.6 GPU-s per call-minute (≈ 24% of one T4 per call); the scale path is batching windows across calls
- [x] Set live-app's concurrent-call cap from the bench: `MAX_CALLS` 4 → 3 in `live_app/server.py` and SPEC-live-app. Frontend teammate told: pending.
**Verification:** `pytest -q tests/scam_model/test_detector.py` (tiny model); `python -m scam_model.bench --ckpt runs/s1 --data data/roleplay --device cuda`
**Dependencies:** T17, T19 (T18 cut, decision 19)
**Files:** `scam_model/detector.py`, `scam_model/bench.py`, `tests/scam_model/test_detector.py`, `tests/scam_model/test_bench.py`
**Size:** M

### T26: Real-voice false alarms (added 2026-11-13)
**Description:** The step-700 checkpoint alerts on both VietMed test calls (at 4 s and 22 s) and on 2/10 role-play normals. Its heads have only heard TTS voices. Stage 1 retrains in minutes on the cache, so:
- (a) VietMed train calls (no scams) train the risk as normal calls (`windows.call_label`), hook loss masked. That's 14 calls (8.7 h, ~15.7k windows, about 34% of training windows) plus VietMed_009 in val (65 min).
- (b) the same with `--words-only` (acoustic pool off), to see whether the sound causes the alarms.
- (c) drop PhoWhisper's `<unk>` from transcripts (0.2–0.7% of words in T2).

Risk: every real voice in training is normal, so the model may learn "real voice = safe" and miss role-play scams. Words-only can't take that shortcut; only role-play train calls with scams remove it.
**Result (2026-11-13, Kaggle T4, then role-play locally):** the risk above happened, and words-only didn't stop it.
- **Kaggle:** both runs' `best.pt` come from early steps (s2 at 500, s2-words at 600; val loss rises after). Both have `real_alarm_windows` 0 and synthetic val recall 100%, so the rule picks s2-words.
- **Kaggle reports:** VietMed val call alerted for s2 (max 78), not for s2-words. VietMed test alerted 1/2 for s2, 0/2 for s2-words (s1: 2/2). Synthetic val normal calls alerted: s2 6/77, s2-words 12/77, mostly `bank_reminder`. VietMed WER 15.4–15.6%.
- **Role-play test, current code (with the `<unk>` filter):** s2-words alerts on 1/10 scams (rp-010 only) and 1/10 normals. s1 alerts on 5/10 scams and 2/10 normals (on 11-12's code it was 7/10; it lost rp-009 and rp-018).
- **Cause:** real speech in training is only ever normal, so real conversational speech now scores low. The decoder states still carry the domain even without the acoustic pool, and val has no real-voice scams, so the rule couldn't see the failure.
- **Fix:** role-play train calls with scams, which are also the only possible real-voice val set. The checkpoint for the demo is the user's decision: choosing it from these 20 calls means they stop being a clean test.
- **Decision (user, 2026-11-14):** the demo stays on `s1` (decision 19), with the `<unk>` filter. Its role-play numbers (5/10 scams, 2/10 normals) are reported as "measured on the calls used to choose the model", never as accuracy. s2 and s2-words are not used.
**Acceptance criteria:**
- [ ] `data/real` on Kaggle; VietMed cached (~17.6k windows, ~4 GB; the whole cache in RAM ≈ 11 GB)
- [ ] `s2` and `s2-words` trained. Pick by val, rule fixed before any test number: lower `real_alarm_windows` (VietMed_009 windows at call risk ≥ 75), unless synthetic val recall drops more than 5 points; a tie goes to words-only.
- [ ] Chosen checkpoint: role-play test locally (milestone), VietMed test from the Kaggle report; numbers in the doc
**Verification:** `pytest -q tests/scam_model`; on Kaggle, `log.csv` and `report-val.md` of both runs
**Dependencies:** T17, T19
**Files:** `scam_model/windows.py`, `scam_model/train.py`, `scam_model/net.py`, `scam_model/infer.py`, `scam_model/evaluate.py`, `notebooks/train.sh`, `tests/scam_model/`
**Size:** S

### T27: Role-play training calls + retrain (added 2026-11-15)
**Dropped 2026-12-22 (decision 21):** no new recordings; detection stays at `s1`'s level.
**Description:** T26's fix: real-voice scams in training. 20 new calls from `tasks/recording-brief.md` (rp-021–040, 14 scam / 6 normal, `train`, speakers outside the 20 test calls). Originally due 2026-11-16; the team is recording them now (2026-12-02). Train the s1 recipe with them added, as `s3`.
**Selection rule (fixed 2026-11-15, before any s3 number):** `is_val` holds out rp-021 (fake_police), rp-029 (relative_emergency), rp-032 (fake_telco), all scam, and rp-039 (normal). The demo switches to s3 only if (1) s3 alerts on at least as many of those 3 val scams as s1, and no more of rp-039, and (2) its synthetic val false alarms rise by at most 5 points over s1's 1.3%. Otherwise the demo stays on s1. The 20 test calls are scored once, after the pick, and reported as the real-voice test.
**Runbook:**
1. Recordings into `samples/` + one `labels.csv` row each (`split` = `train`). Drafts: `python -m data_gen.draft samples` (PhoWhisper-large, ~1.3× real time on the RTX 4060 including loading; lines start `??:` so the converter refuses them until fixed).
2. Someone who was in each call fixes it by ear: `??` → caller/callee, words, `[hook]` tags (a scam call needs at least one).
3. `python -m data_gen.roleplay --src samples --out data/roleplay`, then `python -m data_gen.check data/roleplay`: 0 problems, and no "test speakers also in train".
4. Zip `data/roleplay` as `roleplay/` and upload as a new Kaggle dataset. Kaggle: bundle + `opc-synthesis` + the role-play dataset, `!PREV=/kaggle/input/<opc-4-2026 output> RUN=s3 bash $(find /kaggle/input -name train.sh)` ("Save Version"): only the new calls are cached; the reports cover synthetic and role-play val and test.
5. Apply the rule, fill in the result here, and if s3 wins: `serve.sh` with `RUN=s3`, re-pick the demo calls on the T4.
**Dry run (2026-11-15, scratch copy):** 2 fake train calls (copies of rp-010, rp-001) convert with the 20 test calls in 57 s, `check` 0 problems; a test speaker put in a train call is caught (`PROBLEM test speakers also in train: tuan`). `data_gen.draft` on a copy of rp-010: 22 lines in 85 s, turns split correctly at a 0.2 s pause; words close to the checked transcript, names sometimes wrong ("lý hùng kiệt").
**Acceptance criteria:**
- [ ] 20 calls in `samples/`, consent from every new speaker, `check` passes with no test speaker in train
- [ ] `s3` trained; rule applied and the result recorded (switch or stay on s1)
- [ ] Real-voice test on the 20 calls for the chosen model, scored once after the pick
**Dependencies:** recordings (team)
**Files:** `data_gen/draft.py`, `tests/data_gen/test_draft.py`
**Size:** S (code) + recording and listening time

### ✅ Checkpoint C (human review)
- [ ] Real-voice test: ≥ 80% scams alerted, ≤ 20% false alarms
- [ ] Call-level WER reported (zero-shot for the demo, decision 19; ≤ 10% needs stage 2)
- [ ] Latency within budget

---

## Phase 3a: Backend service (against StubDetector; can start right after T4)

### T13: Streaming windowing
**Description:** `live_app/windows.py`: PCM16 bytes → float32, resample any 8–48 kHz rate to 16 kHz, cut into 2 s windows across arbitrary frame sizes, flush a partial window ≥ 0.5 s on stop, RMS silence check.
**Acceptance criteria:**
- [x] Correct window count and length for 8/16/44.1/48 kHz input with odd frame sizes
- [x] Partial-window and silence behaviour as specified

**Result (2026-10-27):** `Windower(sample_rate, window_s)` buffers raw bytes (frames may split a sample), cuts windows at the input rate, and resamples each window alone with `resample_poly` (exact 32 000 samples per 2 s; < 1 ms edge ripple, marked as a shortcut). `flush()` keeps a tail of ≥ 8000 samples (Detector's own minimum). `is_silent`: RMS < -50 dBFS. A bad `sample_rate` raises `ValueError` (T15 turns it into an `error` message).
**Verification:** `pytest -q tests/live_app/test_windows.py`
**Dependencies:** T1
**Files:** `live_app/windows.py`, `tests/live_app/test_windows.py`
**Size:** S

### T14: Session state + registry
**Description:** `live_app/session.py`: results list, alert latch, messages built from results (`window`/`alert`), error windows keep the model memory but advance the clock (Checkpoint A), summary export, in-memory registry keeping the last 50 calls.
**Acceptance criteria:**
- [x] Alert is sent once, at the first window ≥ 75
- [x] Error window keeps model memory, advances `index`/`samples`, and the next window continues
- [x] Summary round-trips through JSON; registry evicts the oldest call

**Result (2026-10-27):** `process(session, detector, audio)` does the whole per-window flow (silence skip, `analyze`, error window, alert latch) and returns the messages to send, so `server.py` only has to run it in the worker under the `analyze()` lock. Sessions store window messages, not `WindowResult`s; the summary is built from them. `call_id` = `c-` + 8 hex chars.
**Verification:** `pytest -q tests/live_app/test_session.py`
**Dependencies:** T4
**Files:** `live_app/session.py`, `tests/live_app/test_session.py`
**Size:** S

### T15: FastAPI server
**Description:** `live_app/server.py` + `__main__.py`: `/health`, `WS /ws/call` (start/audio/stop protocol), per-call inference worker off the event loop, `lag` messages, `/calls/{id}`, `API_TOKEN` check, CORS allow-list, 4-call and 15-min caps, a max binary frame size (one huge frame would be windowed in a single call), `--stub` / `--ckpt` / `--window` flags.
**Acceptance criteria:**
- [x] `TestClient` full flow: start → audio → windows → alert → stop → summary
- [x] Bad token, malformed message, and over-limit calls are rejected cleanly
- [x] `/docs` shows the HTTP endpoints

**Result (2026-10-27):** `create_app(detector, token=..., origins=..., ...)` factory; one asyncio worker per call runs `session.process` via `asyncio.to_thread` under a shared lock. Also verified over a real socket (`websockets` client, 9 s streamed at real-time pace): windows 0–4, one alert at 8.0 s, summary, no growing lag. Found and fixed: uvicorn logs WebSocket URLs (with the token) even with `access_log=False`, so a log filter masks `token=`. `--ckpt` refuses to start without `API_TOKEN`. B2B follow-up (decision 16): optional `caller`/`callee` on `start`, kept in the summary; `active` flag; `GET /calls[?caller=]` for the operator console.
**Verification:** `pytest -q tests/live_app/test_server.py`; `python -m live_app --stub` then open `/health`
**Dependencies:** T13, T14
**Files:** `live_app/server.py`, `live_app/__main__.py`, `tests/live_app/test_server.py`
**Size:** M

### T16: Reference replay client
**Description:** `live_app/replay.py`: decode a file with ffmpeg, stream PCM16 at real-time pace over the WebSocket, print each result and the delay from window end to result. Doubles as a working example for the frontend teammate.
**Acceptance criteria:**
- [x] Against `--stub`, streams a test audio file and prints windows, alert, and summary
- [x] Reports average and max delay per window

**Result (2026-10-27):** decodes to 16 kHz mono with ffmpeg and sends 100 ms frames, each only once its audio "has been spoken", so delay = result arrival − end of that window's audio. `--token` defaults to `$API_TOKEN`, `--caller` tags the call for `GET /calls?caller=`. Manual run against `--stub`: 12 s m4a, piped output (Vietnamese prints on Windows), 6 windows, alert at 8.0 s, summary, delay avg 0.02 s / max 0.03 s; the call shows in `GET /calls` with its caller; the token never appears in the server log. Tests run a real uvicorn server on a free port (TestClient isn't a real socket).
**Verification:** `python -m live_app --stub` + `python -m live_app.replay samples/<file>.m4a --token dev`
**Dependencies:** T15
**Files:** `live_app/replay.py`
**Size:** S

### ✅ Checkpoint 3a (handoff to frontend teammate)
- [x] All `tests/live_app` pass against the stub
- [ ] Teammate has the SPEC-live-app API section and a running `--stub` server

---

## Phase 3b: Message and QR check (added 2026-10-29; CPU only, parallel with Phase 2)

**Built 2026-12-22** (they were cut for the Nov 21 demo): `POST /check/image` works end to end from both apps. Results and known weaknesses are in SPEC-msg-check.md "Behaviour". Still open: the criteria that need `samples/messages/`, which never arrived, and with them `msg_check.evaluate`. Don't quote accuracy for real screenshots until then.

A subscriber reports a suspicious message or QR code to the operator as an image (a screenshot or a photo). The backend says what any QR code in it really does, reads the message text, and scores it. This is separate from the call model: off-the-shelf OCR, a small text classifier and link/QR rules, served by the same FastAPI server.

### T24: QR code + link check
**Description:** New module `msg_check/`. Write `SPEC-msg-check.md` first (input, response, the rules below). `POST /check/image` on the same server takes a raw PNG/JPEG body (≤ 5 MiB; same token and CORS as `/calls`; raw bytes need no multipart dependency) and returns every QR code in the image with what it does and why it's risky:
- **Decode** every QR code (OpenCV, already installed; try the contrib WeChat detector if plain `QRCodeDetector` misses photos).
- **VietQR payment codes** (EMVCo format): bank (BIN → name table), account, amount, note. A wrong checksum (CRC) is flagged as hand-edited. The note goes through T25's text check once it exists.
- **Links** (from QR codes here, from message text in T25): flag APK/EXE downloads, URL shorteners, raw IP hosts, punycode, bank or government names on a domain that isn't the official one (short allowlist), and domains on the ChongLuaDao blocklist (CC0, mirrored by `vn-badsite-filter`; check it's still updated). The server never opens a link: fetching it could reach the internal network or tell the scammer the link was clicked.
- A blocklisted or APK link, or a broken VietQR checksum, alerts on its own.

**Test images: teammates, due 2026-11-10** (shared with T25), in `samples/messages/` (git-ignored):
- ≥ 40 message screenshots: 20 scam, 20 normal, from SMS, Zalo and Messenger. Scams: real scam messages the team or family received, or reposts from news and police warnings. Normals include scary-but-real ones (OTP, bank balance, delivery notices). Blur the recipient's name and number.
- ≥ 10 QR images: link QRs and VietQR payment QRs made with invented account numbers (never a real person's account), some photographed off a screen or paper.
- `labels.csv`: `id,label,kind,app`, e.g. `m-001,scam,message,zalo` or `q-001,scam,qr,`. For 15 of the screenshots, `<id>.txt` with the exact message text (for the T25 OCR spike).

**Acceptance criteria:**
- [ ] Every QR code in the team's test images is decoded, photos included
- [x] VietQR parsing and checksum tested on generated codes with invented accounts; each link rule has a passing and a failing test
- [x] Bad token, a non-image body and an oversized body are rejected cleanly; `/docs` shows the endpoint
**Verification:** `pytest -q tests/msg_check`; manual: `curl --data-binary @q-001.png -H "Content-Type: image/png" "http://localhost:8000/check/image?token=dev"`
**Dependencies:** T15
**Files:** `SPEC-msg-check.md`, `msg_check/qr.py`, `msg_check/links.py`, `live_app/server.py`, `tests/msg_check/test_qr.py`, `pyproject.toml` (`[msg]` extra, `msg_check*` package)
**Size:** M

### T25: Message screenshot OCR + text risk
**Description:** Extend `POST /check/image`: read the message text from the screenshot, score it, and check its links with T24's rules.
- **OCR spike first:** EasyOCR vs PaddleOCR (both already in `.venv`), Vietnamese, on CPU (the GPU serves calls), on the 15 screenshots with exact text: character error rate (CER) and seconds per image. Pick the better one.
- **Text risk:** TF-IDF character n-grams + logistic regression (scikit-learn, already in `.venv`), trained on vietkemmai `scamtext_dataset.txt` (11,430 messages labelled scam/normal; non-commercial, see T22), deduplicated, 20% held out. Character n-grams tolerate OCR's single-letter mistakes. Risk = scam probability × 100, alert at 75 like calls. Reasons = the phrases with the biggest weights, so the operator sees why, as with call flags. If the test targets are missed, fine-tuning PhoBERT comes after the Nov 21 deadline.
- The response fills `text`, `text_risk`, `reasons` and `links` (SPEC-msg-check.md); the overall `alert` is the text alert or any T24 alert.

**Acceptance criteria:**
- [ ] OCR spike table (CER, s/image) in `runs/ocr-spike/report.md`; the chosen engine takes ≤ 5 s per screenshot on CPU
- [ ] Team test screenshots: ≥ 80% of scams alerted, ≤ 20% false alarms (the call targets); held-out vietkemmai accuracy reported
- [x] Classifier tested on a tiny fixed training set, the pipeline with a fake OCR; the endpoint returns all fields
**Verification:** `pytest -q tests/msg_check`; `python -m msg_check.evaluate samples/messages`
**Dependencies:** T24, team test images
**Files:** `msg_check/ocr.py`, `msg_check/text.py` (train + score), `msg_check/evaluate.py`, `live_app/server.py`, `tests/msg_check/test_text.py`
**Size:** M

---

## Phase 3c: Deploy

### T21: Kaggle serving + end-to-end run
**Description:** `notebooks/serve.sh` (one cell, interactive Kaggle notebook, like `train.sh`; a script instead of a `.ipynb` so it is diffable and ships in the bundle): find `<RUN>/best.pt` in the attached output, start the server with the real `Detector` and a random `API_TOKEN` unless one is set, start a `cloudflared` quick tunnel, print the public URLs and token. Run `replay.py` through the tunnel on 2 scam and 2 normal real-voice test samples, and record a backup demo run.
**Local run (2026-11-13, RTX 4060, localhost, no tunnel, s1):**
- The real-model server path matches evaluate's path exactly on the same code: rp-009 has the same transcript and call risk in every window; rp-001 peaks at 10 on both.
- Delay per window: rp-009 avg 0.94 s, max 2.27 s; rp-001 avg 0.78 s, max 1.66 s (shared laptop GPU).
- Finding: T26's `<unk>` filter changes results a lot. With the old code, `<unk>` went into the next window's prompt and the transcripts differed ("ngân hàng" for "đơn hàng"); rp-009 peaked at 98 and alerted at 16 s. With the filter it peaks at 16 and doesn't alert. The filter stays: training read reference words, which never contain `unk`, so it is the consistent choice, decided before this result. The 11-12 role-play numbers (7/10, 2/10) belong to the old code, so the milestone re-runs s1 on the current code next to T26's pick. Risk follows a few words, so a different GPU (T4) can change which calls alert: rehearse on the Kaggle server itself.
**Kaggle run (2026-11-14, T4, cloudflared tunnel, s1, code b0b5850; outputs in `runs/t21/`):**
- Delay per window, end to end through the tunnel (inference + network): p95 0.96 s over 230 windows (the first call's first 3 windows left out as cold start: 4.9, 3.4, 1.9 s, one `lag` message). Other windows above 2 s: rp-004 one at 3.0 s, `long` two at 5.1 and 3.1 s (at 288 s; the next windows are back at 0.7 s).
- Lag over 5 min (`long.wav` = rp-004, 008, 009, 010, 013 joined, 308 s): per-minute average 0.67, 0.67, 0.71, 0.75, 1.01 (the spike), 0.72 s. No growing lag.
- Peak call risk: rp-009 5 (16 locally: the T4 changes words, as expected), rp-004 55, rp-001 10, rp-002 18. No single call alerts. `long` alerts at 158 s, in rp-009's part, only because earlier scam audio raised the call state: not a detection of rp-009.
- All 20 role-play calls, T4 through the tunnel (second server start): 5/10 scams alert (rp-010 at 6 s, rp-017 at 6 s, rp-016 at 16 s, rp-015 at 20 s, rp-013 at 36 s), 2/10 normals alert (rp-019 at 10 s, rp-020 at 22 s). The same counts as s1 locally on this code; measured on the calls used to choose the model, not accuracy. Each server start's first call has a cold start (rp-003: one `lag`).
- Demo set: scams rp-010, rp-017, rp-015; normals rp-001, rp-006, rp-012 (peaks 10, 7, 9). Send one throwaway call first after each server start to warm it up.
- Backup demo run = these outputs. T20's p95 needs `bench.py` on the T4 (model time without the tunnel); the 0.96 s here is an upper bound.
**Acceptance criteria:**
- [x] Results arrive ≤ 2 s after each window through the tunnel, with no growing lag over 3 min (p95 0.96 s; a cold start and 3 isolated windows of 3–5 s, all recovered)
- [x] Replay results match `evaluate.py` for the same calls (locally, same code; the tunnel only carries the bytes)
- [x] The frontend teammate connects to the URL successfully (2026-11-15, end to end with s1 on the Kaggle T4: console streams rp-010, a real phone turns red; rp-001 stays green. Earlier: the frontend now has a server connection: `pre-frontend/`, operator console `admin.html` + subscriber app; checked from Node against the stub, a whole call through the real `client.ts`. both pages render correctly in a browser against the stub (checked by the user, 2026-11-15). Still to do: against the Kaggle URL)
**Phone on Wi-Fi (demo setup, 2026-11-15):** `pnpm dev --host` in `pre-frontend/`, the phone opens `http://<laptop IP>:1420` on the same Wi-Fi, and that origin goes into `ALLOWED_ORIGINS` when starting `serve.sh` (the server refuses any page origin not listed: "Failed to fetch"). Settings are per browser: on the phone, menu → tap "TraceOn 0.1" 5 times. The laptop IP changes with the network: re-check it at the venue.
- [ ] `POST /check/image` works through the tunnel on 3 test screenshots and 2 QR images
**Verification:** Manual: replay delay report + teammate confirmation
**Dependencies:** T16, T20, T25, Checkpoint C
**Files:** `notebooks/serve.sh`
**Size:** S

### T22: Commercial-readiness license plan
**Description:** For the B2B pitch: list every model, dataset and API the product uses with its license, whether it allows commercial use by a telecom operator, and the replacement for each one that doesn't. Known so far: PhoWhisper (Apache 2.0 / BSD-3), VieNeu-TTS (Apache 2.0), VietMed (MIT), Common Voice (CC0) are fine; vietkemmai `scamtext_dataset.txt` (style examples in the script prompt) and Bud500 (if used) and the MMS forced-aligner weights (T8, CC-BY-NC 4.0; used only to time training data) are non-commercial; G-OmniVoice was dropped (Higgs license, > 100k users needs a separate deal); the Gemini free tier may use prompts to improve Google's products, so no client data goes into it (so no screenshots either). Message check (T24, T25): ChongLuaDao blocklist (CC0); vietkemmai `scamtext_dataset.txt` now also trains the message classifier (non-commercial); OCR engine, its weights and OpenCV still to check.
**Acceptance criteria:**
- [x] Table in SPEC.md ("Commercial readiness"): component, license, commercial OK?, replacement (draft 2026-11-14; rows marked "verify" still need the source page)
- [x] Each non-commercial component has a named replacement or removal plan
**Verification:** Manual: reviewed with the business lead before the pitch
**Dependencies:** None
**Files:** `SPEC.md`
**Size:** S

### ✅ Checkpoint D (complete)
- [ ] All success criteria in SPEC-data-gen, SPEC-model, SPEC-live-app, and SPEC-msg-check met
- [ ] Demo rehearsed end to end with the frontend
