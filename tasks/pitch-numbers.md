# Pitch numbers: what we can claim

Every number here is measured, with where it comes from. If a number is not on this page, don't say it on stage. Update this page if T27 switches the demo to s3.

## Speed and cost (solid)
| Claim | Number | Source |
|---|---|---|
| Time to analyse 2 s of call audio, Kaggle T4 | mean 0.49 s, p95 0.63 s | T20 bench, 300 windows |
| Result reaches the screen, through the internet tunnel | p95 0.96 s after each 2 s of speech | T21, 230 windows; no growing lag over a 5-minute call |
| Calls one T4 GPU handles at once | 3 (unbatched) | ⌊2 s / 0.63 s⌋ |
| GPU time per call-minute | 14.6 s, about a quarter of one T4 per call | T20 bench (upper bound: silent windows are skipped live) |
| Scale path | batch windows from many calls per GPU pass; route only suspicious calls to the model | not built |

## Accuracy (say it carefully)
| Claim | Number | How to say it |
|---|---|---|
| Role-played calls, real voices, 20 calls | 5 of 10 scams alerted, 2 of 10 normal calls falsely alerted | "On our 20 role-played calls, measured on the same calls we used to choose the model." Never "50% accuracy". |
| Fastest alerts | 6 s into the call (fake police, fake bank) | rp-010, rp-017 on the T4 |
| Synthetic test calls | 100% of scams caught, 1.3% false alarms (1 of 77) | "On our synthetic calls." They share voices with training, so this is not real-world. |
| Speech recognition, phone-quality Vietnamese | 15.4% word error rate | VietMed telephone test, 2 s windows, zero-shot |

Why the real-voice number is low, if asked: the model has heard real voices only in normal calls, so it learned "real voice = safe". The fix is real-voice scam calls in training (T27, in progress).

## Data
- No public Vietnamese scam-call audio exists (checked 2026-10-26), so we built our own:
  - 1000 synthetic calls, about 25 h, covering 7 scam types and 6 kinds of normal call.
  - 8 scam tactics labelled phrase by phrase.
- Real speech: VietMed (MIT, about 10 h) and 20 role-played calls by 9 speakers who gave consent.

## Product facts
- The model never blocks or ends a call: it alerts, and a person at the operator decides.
- The subscriber opts in; the phone shows only their own calls.
- Runs on the operator's own GPUs; the demo uses Kaggle only because we have no server.
- Licenses: the runtime stack is commercially clean. Two training inputs are non-commercial and each has a named replacement, after which the model is retrained once (SPEC.md, "Commercial readiness").

## Don't claim
- **An accuracy percentage on real calls.** We have no independent real-voice test.
- **Deepfake or voice-clone detection.** Not built.
- **Message or QR checks.** Cut for Nov 21; roadmap only.
- **Blocking numbers, or reporting to the operator.** The buttons are UI-only.
- **Speaker identity or "the voice matches a profile".** Not built.
