# Spec: data-gen

## Objective
Produce the training and test data the `model` module needs. Real scam-call audio with labels doesn't exist for us, so we **synthesize** it:

1. An LLM writes Vietnamese phone-call scripts, scam and normal, split into short phrases, each labeled with a manipulation hook.
2. Vietnamese TTS reads each phrase in one of two voices (caller and callee).
3. The audio is made to sound like a phone call: 8 kHz band-limiting, codec artifacts, background noise, volume changes.
4. Word timings come from forced alignment, so `model` can cut fixed 2–3 s windows and know exactly which words and hooks fall in each.

This module also converts **public real-speech datasets** (see SPEC.md) into the same format. They are the interim source of human voices until the team can record role-play. It also defines the format for the team's **role-played calls**, for later. Role-played calls are real human voices. They are used for **training (up to 40% of training windows)** and for the **held-out test set** (20 calls: 10 scam, 10 normal, recorded by speakers who don't appear in the training calls).

### Acceptance criteria
- `python -m data_gen.scripts --n 1000` writes 1000 scripts: **50% scam, 50% normal**. Scam scripts cover at least 6 patterns. Normal calls include **≥ 30% hard negatives** (real bank reminder, delivery driver, family asking for money, customer service).
- Each script passes validation: 20–80 phrases, each phrase ≤ 12 words (≈ 2–3 s spoken), at least 2 hook phrases in every scam script, zero non-`none` hooks in normal scripts (except allowed hard-negative wording), and no real-looking ID, card, or account numbers. A regex flags any 9–16-digit run, and those must be replaced with obviously fake ones like `0123 xxx xxx`.
- `python -m data_gen.render` turns each script into `audio.wav` + `meta.json` (format below). Every phrase has start and end times, every word has a timing, and at least 2 distinct voice pairs are used per 100 calls.
- `python -m data_gen.roleplay` converts `samples/*.m4a` or `samples/*.mp4` + `samples/*.txt` (a **verbatim** transcript of what was actually said, corrected by listening, not the original script) + `samples/labels.csv` into the same format under `data/roleplay/`, including phrase and word timings from forced alignment. `labels.csv` has a `split` column (`train` or `test`) and a `speakers` column (`caller;callee` nicknames), so test speakers never appear in training calls. An optional `samples/cuts.csv` (`call_id,start_s,end_s,reason`; `end_s` may be `end`) lists spans dropped from the audio before alignment (side talk, a take falling apart), because the transcript must match the audio it is aligned to.
- `python -m data_gen.public <parquet>… --split train|test [--condition Tel] --out data/real` converts VietMed (each recording = one call, its utterances back to back in time order as in T2) into the dataset format (`source: "public:vietmed"`, `label`/`pattern`/`hook` null, `speaker` = VietMed speaker name, words aligned); it's used for transcript loss only. VietMed train + dev go to `train/`; the `Tel` test recordings go to `test/`, the fixed WER test split.
- The script LLM prompt includes ~20 random examples from vietkemmai's `scamtext_dataset.txt` (scam and normal), so scripts copy real chat-style wording (abbreviations like "tk nh", "ck", "đt").
- `python -m data_gen.check data/synthetic` reports counts by label, pattern, voice, and duration, and fails on any malformed call.

## Dataset format (contract with `model`)
```
data/<set>/<split>/<call_id>/audio.wav   16 kHz, mono, PCM16; <set> = synthetic | real | roleplay, <split> = train | test
data/<set>/<split>/<call_id>/meta.json
data/<set>/<split>/manifest.csv          call_id,label,pattern,duration_s,voice_pair,source
```
Synthetic test calls (1 scam + 1 normal in every 20 call ids, ~100 of 1000, covering every pattern) use only test voices (every 10th reference voice), so they are the interim held-out-voice test set. The 85/15 train/val split is made by `model` inside `train/`.
```json
{
  "call_id": "syn-000123",
  "label": "scam",                       // scam | normal
  "pattern": "fake_police",              // see taxonomy
  "source": "synthetic",                 // synthetic | roleplay
  "split": "train",                      // train | test
  "voices": {"caller": "cv-0042", "callee": "cv-0107"},
  "gen": {"model": "gemini-3.5-flash-lite", "prompt_version": "v3", "tts": "vieneu-tts-v3-turbo"},
  "augment": {"snr_db": 14.2, "noise_beta": 1.1, "codec": "amr_nb", "bitrate": "7.95k", "gain_db": -4.5},
  "phrases": [
    {"start_s": 0.00, "end_s": 2.31, "speaker": "caller",
     "text": "Alo, tôi là cán bộ công an quận Hai.",
     "hook": "authority_impersonation",
     "words": [{"w": "Alo", "start_s": 0.00, "end_s": 0.38}, "..."]}
  ]
}
```
`augment` (synthetic only) records the phone-line simulation baked into `audio.wav`: colored noise (`noise_beta` 0 white … 2 brown) at `snr_db`, then AMR-NB (300–3400 Hz, 8 kHz) or Opus, then `gain_db`. `render` adds `words` by forced alignment on the clean audio, phrase by phrase, before augmentation. `w` is the word without outer punctuation; words with no letters (digits) share the gap between their neighbours evenly. Role-played calls carry the same fields (`voices` = speaker nicknames). Speaker and hook per phrase are added by the recorder in the transcript file, one phrase per line: `caller: [urgency] text` or `callee: text` (no bracket = `none`). Timings come from forced alignment. Full recording format: tasks/todo.md T23.

**Hook taxonomy:** `none`, `authority_impersonation`, `urgency`, `fear_of_loss`, `credential_request` (OTP, password, ID photo), `money_transfer`, `secrecy` ("don't tell anyone"), `reward_lure` (prize, refund).

**Scam patterns:** `fake_police`, `fake_bank`, `fake_delivery_fee`, `prize_lottery`, `relative_emergency`, `fake_telco` (SIM lock), `investment_job`.
**Normal patterns:** `bank_reminder`, `delivery`, `family`, `customer_service`, `friend_chat`, `work_call`.

## Tech Stack
- Python 3.11, `google-genai` (script LLM; provider swappable via the `SCRIPT_LLM` env var, default Gemini Flash-class)
- VieNeu-TTS v3 Turbo (`pip install "vieneu[cuda]"`, Vietnamese TTS with voice cloning, Apache 2.0), on Kaggle GPU. G-OmniVoice was dropped at Checkpoint A: its tokenizer's Higgs Audio 2 license restricts training on its output.
- CTC forced alignment for word timings: the MMS_FA model (`MahmoudAshraf/mms-300m-1130-forced-aligner`, revision pinned, CC-BY-NC 4.0) loaded via `transformers`, with the best path computed in numpy, because torchaudio removed `forced_align` in 2.9. Vietnamese is romanized for it (tone marks dropped, đ → d).
- `numpy`, `soundfile`, `scipy.signal` for augmentation; `ffmpeg` for m4a decoding and codec simulation.
- Reference voices: team members (with consent) + Common Voice Vietnamese clips (CC0).

## Commands
```powershell
pip install -e .[data,dev]
python -m data_gen.scripts --n 10 --out data/scripts_trial      # LLM trial; a native speaker rates these
python -m data_gen.scripts --n 1000 --out data/scripts
python notebooks/pick_voices.py <cv-corpus>/vi --out data/voices  # voice pool: 1 clip per speaker
python notebooks/bundle.py                                        # Kaggle input zip; then notebooks/datagen.sh there
python -m data_gen.render  --scripts data/scripts --out data/synthetic --voices data/voices
python -m data_gen.public data/raw/vietmed/train.parquet data/raw/vietmed/dev.parquet --split train --out data/real
python -m data_gen.public data/raw/vietmed/test.parquet --split test --condition Tel --out data/real
python -m data_gen.roleplay --src samples --out data/roleplay
python -m data_gen.check   data/synthetic        # and data/real, data/roleplay
pytest -q tests/data_gen
```

## Project Structure
```
data_gen/
  scripts.py     prompt + JSON schema for the LLM; validation of each script
  render.py      phrase-by-phrase TTS, concatenation with natural pauses, augmentation, alignment, meta.json
  public.py      convert VietMed into the dataset format (stitched recordings, label null)
  youtube.py     YouTube conversations for the speech fine-tuning: keeps clips PhoWhisper agrees with
  roleplay.py    convert team recordings into the dataset format (used once recordings exist)
  check.py       dataset stats and integrity checks
  taxonomy.py    hook and pattern lists (single source of truth, imported by scam_model)
tests/data_gen/
```

## Code Style
Plain functions + dataclasses, type hints, `ruff format` (line length 100). Validate LLM output at the boundary:
```python
def validate_script(s: Script) -> list[str]:
    """Return a list of problems; empty means the script is usable."""
    problems = []
    if not 20 <= len(s.phrases) <= 80:
        problems.append(f"{len(s.phrases)} phrases")
    if s.label == "scam" and sum(p.hook != "none" for p in s.phrases) < 2:
        problems.append("scam with < 2 hooks")
    problems += [f"long phrase: {p.text[:30]}" for p in s.phrases if len(p.text.split()) > 12]
    return problems
```

## Testing Strategy
- pytest, offline. The LLM and TTS are faked: canned JSON and a sine-wave "voice".
- Unit tests: script validation (each rule), phrase concatenation produces correct timings, augmentation keeps length and sample rate, `meta.json` round-trips, the role-play converter handles a missing or extra label row.
- Manual: a native speaker listens to 20 random synthetic calls and rates naturalness and label correctness. **≥ 16/20 acceptable** before bulk generation.

## Boundaries
- **Always:** invented names, numbers, and organisations only; balanced labels; record the generator model and prompt version in each `meta.json` (`"gen": {...}`).
- **Ask first:** paid API usage beyond the free tier; adding a third TTS engine; changing the taxonomy (it's part of the contract with `model`).
- **Never:** clone a real person's voice without consent; put role-played calls in `data/synthetic`; commit generated audio.

## Success Criteria
1. 1000 validated synthetic calls (≈ 25–35 h of audio) and all role-played calls converted, `check` passes on both, with the 20-call test split speaker-disjoint from training.
2. Hook and word timings are accurate within ±0.3 s on 10 manually checked calls.
3. The native-speaker review passes (≥ 16/20).
4. `pytest -q tests/data_gen` and `ruff check .` pass.

## Decisions (answered 2026-10-26)
1. If the script LLM refuses, change the prompt framing ("anti-fraud training data"), then switch provider.
2. 1000 synthetic calls.
3. The team records the role-play **by 2026-11-01** (T23, SPEC.md decision 17). Until then, real speech comes from public datasets. Real speech (public + role-play) makes up at most 40% of training windows, applied as a sampling weight.
4. Voice-cloning references come from many Common Voice vi speakers (CC0), so synthetic calls cover hundreds of voices.

## Open Questions
None. (T2 found that vietkemmai has no scam-labelled audio, only scam-labelled text, which is used as style examples.)
