# Recording brief: role-play training calls (due Sun 2026-11-16, 22:00)

**Why:** the model has heard real voices only in normal calls, so it learned "real voice = safe" and misses half the role-play scams. These calls teach it what a scam sounds like in a real voice. They are for **training**; the 20 calls we already have stay the test set.

## The one hard rule: new speakers only
Nobody who is in the 20 test calls may speak in these calls, not even as the callee: **an, khang, khoa, khoi, linh, ngan, nguyen, phu, tuan**. If one of them speaks, the test is no longer clean and we lose the only honest real-voice number we can pitch.
- At least **4 new speakers**, more is better (more voices = less memorising). Mix men and women, and accents if you can.
- Every speaker gives a **consent "yes"** (a text message or a recorded line is enough) that their voice is used for training, testing and the demo.
- Use a nickname as the speaker ID, not a full name. Tell me each nickname and their consent.

## What to record: 20 calls
| IDs | Label | Pattern | Count |
|---|---|---|---|
| rp-021–022 | scam | `fake_police` | 2 |
| rp-023–024 | scam | `fake_bank` | 2 |
| rp-025–026 | scam | `fake_delivery_fee` | 2 |
| rp-027–028 | scam | `prize_lottery` | 2 |
| rp-029–030 | scam | `relative_emergency` | 2 |
| rp-031–032 | scam | `fake_telco` | 2 |
| rp-033–034 | scam | `investment_job` | 2 |
| rp-035–036 | normal | `bank_reminder` (a real bank reminding about a bill, no transfer asked) | 2 |
| rp-037–038 | normal | `delivery` (a real shipper asking for the address, COD only) | 2 |
| rp-039–040 | normal | `customer_service` or `family` | 2 |

The normal calls matter: they sound like scams but aren't, so the model learns the difference instead of "money word = alert".

## How
- **A real phone call**, recorded on one phone (call recorder, or speakerphone recorded by a second phone): the same way as the first 20, so it sounds like a phone line.
- **1–3 minutes** each (the first 20 were 25–77 s, too short).
- **Speak naturally.** Start from an idea, not a script you read aloud. Scammers in real life are calm and polite, not cartoon villains. Sometimes the callee believes it and asks what to do; sometimes they get suspicious.
- **Spread the tactics through the call**: who they claim to be, urgency, a threat, asking for an OTP/account number, asking for a transfer, "don't tell anyone". Not everything in the first sentence.
- **Invented** names, phone numbers, account numbers and organisations only.
- If you laugh or break character, keep going or redo the call. Side talk before or after is fine; tell me the times and I'll cut it.

## Files to send
- `rp-0NN.m4a` (or `.mp4`), one file per call.
- One line per call in a message or sheet: `rp-021, scam, fake_police, <caller nickname>;<callee nickname>`.
- Transcripts are **optional**. If you skip them, I'll draft them with PhoWhisper-large and tag the tactics; then someone who was in the call checks them by ear (about 5 min per call).

## After that (me)
Convert with `data_gen/roleplay.py` as `train`, retrain the s1 recipe on Kaggle with them added, and compare against s1 on val and on the 20 test calls (once, after the pick). Target: new model by Tue 11-18, rehearsal on 11-19/20.
