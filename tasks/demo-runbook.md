# Demo runbook (Nov 21)

The story, about 4 minutes: **the operator's console listens to a call → it flags the scam as it happens → the subscriber's phone warns them during the call → a human at the operator decides.** Then a normal call stays quiet.

Demo calls (s1 on the Kaggle T4, 2026-11-14; re-pick if T27 switches to s3):
- Scams: **rp-010** fake police (alerts at 6 s), **rp-017** fake bank (6 s), rp-015 relative emergency (20 s).
- Normals: **rp-001** (peak 10), rp-006 (7), rp-012 (9).
- Avoid: rp-005 (climbs to 68), rp-019 and rp-020 (false alarms), rp-009 and rp-014 (missed).

## The day before (and again 1 h before)
1. Kaggle quota: at least 3 h left this week.
2. `dataset1` is the latest bundle (`python notebooks/bundle.py` after any code change, then upload a new version).
3. Laptop on the venue Wi-Fi (or your phone's hotspot). Find its address: `ipconfig` → Wi-Fi → IPv4, e.g. `192.168.2.195`.
4. Kaggle notebook: GPU T4, Internet on, `dataset1` + `opc-4-2026` attached. One cell, with the laptop address:
   ```
   !ALLOWED_ORIGINS=http://localhost:1420,http://<laptop IP>:1420,http://tauri.localhost,tauri://localhost RUN=s1 bash $(find /kaggle/input -name serve.sh)
   ```
   Check the `origins:` line, then copy the base URL (the `health:` line without `/health`) and the token.
5. Laptop: `cd pre-frontend`, `pnpm dev --host`.
6. Console (laptop): `http://localhost:1420/admin.html` → gear → URL + token → green dot.
7. Phone (same Wi-Fi): `http://<laptop IP>:1420` → menu → tap "TraceOn 0.1" 5 times → server, token, number `0987654321` → "Kiểm tra kết nối" says OK → close menu, **toggle off** (you turn it on during the demo).
8. **Warm-up:** stream one throwaway call (any sample) and let it finish. The first call after a start is slow.
9. Laptop sound on, volume up: the console plays the call aloud.
10. Close the developer menu and the console's settings panel. Nothing with a URL or token on screen.

## The demo
| # | Do | Say (the point) |
|---|---|---|
| 1 | Show the console | "This is what the operator's fraud team sees. The network sends us each call's audio; here we play a recorded call to stand in for it." |
| 2 | On the phone, turn the toggle on | "The subscriber opts in. TraceOn only analyses calls of people who agreed." |
| 3 | Console: pick `rp-010`, "Bắt đầu cuộc gọi" | "A fake police call. The transcript appears every 2 seconds." |
| 4 | Point at the highlights and the gauge | "Each highlighted phrase is a tactic: impersonating the police, threats, a transfer request. The risk is for the whole call, not one sentence." |
| 5 | Alert at about 6 s; hold up the phone (red, vibrates) | "The subscriber is warned **during** the call, with the reasons, before any money moves." |
| 6 | Console: "Chuyển xử lý" | "TraceOn never blocks or hangs up a call. A person at the operator decides." |
| 7 | Stream `rp-001` | "A normal call between friends: no alert, nothing on the phone." |
| 8 | Show the review queue, then the phone's call log | "Alerted calls queue up for review; the subscriber keeps a log of their analysed calls." |

## If something goes wrong
| Problem | Do |
|---|---|
| Console dot red / phone "Failed to fetch" | Kaggle cell stopped, or the URL/token changed: restart step 4, re-enter both. Phone only: the laptop address changed, so it isn't in `ALLOWED_ORIGINS`: restart with the new one. |
| Venue network blocks the tunnel | Laptop and phone on your phone's hotspot; redo steps 3–7. |
| A demo scam does not alert | Say so plainly, then play rp-017. The model listens to the words, and a different word heard can change the result. |
| The server is slow ("Máy chủ chậm") | It catches up within a few windows; keep talking. If it keeps growing, it's a cold start: finish, then play the call again. |
| Kaggle down or out of quota | Play the backup screen recording (record it at the rehearsal, Nov 19–20). |
| Nothing works | Stub mode, said out loud as a mock-up: `python -m live_app --stub` on the laptop, URL `http://<laptop IP>:8000`, token `dev`. It alerts at 8 s on any audio. Never present it as the real model. |

## After
Stop the Kaggle cell (quota).
