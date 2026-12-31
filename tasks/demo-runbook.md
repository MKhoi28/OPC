# Demo runbook

The story, about 4 minutes: **the operator's console listens to a call → it flags the scam as it happens → the subscriber's phone warns them during the call → a human at the operator decides.** Then a normal call stays quiet.

Demo calls (`s4` on the laptop, 2026-12-24; check them again on the Kaggle T4):
- Scams: **rp-010** fake police (alerts at 4 s), **rp-015** relative emergency (22 s). Spare: rp-013 (20 s).
- Normals: **rp-001** (peak 11), rp-006 (9), rp-012 (33).
- Avoid: rp-007, rp-011 and rp-019 (false alarms); rp-008, rp-009, rp-014, rp-016 and **rp-017** (missed). `s4` misses both fake bank calls and both fake delivery calls, so don't offer to play one.

## The day before (and again 1 h before)
1. Kaggle quota: at least 3 h left this week.
2. `dataset1` is the latest bundle (`python notebooks/bundle.py` after any code change, then upload a new version).
3. Laptop on the venue Wi-Fi (or your phone's hotspot). Find its address: `ipconfig` → Wi-Fi → IPv4, e.g. `192.168.2.195`.
   `s4` brings its own speech model, so it needs no `HF_TOKEN`. On the laptop, start it with `python -m live_app --ckpt runs/s4 --device cuda` (`API_TOKEN` set).
4. Kaggle notebook: GPU T4, Internet on, `dataset1` + the output of the notebook that trained `s4` attached. One cell, with the laptop address:
   ```
   !ALLOWED_ORIGINS=http://localhost:1420,http://<laptop IP>:1420,http://tauri.localhost,tauri://localhost RUN=s4 bash $(find /kaggle/input -name serve.sh)
   ```
   Check the `origins:` line, then copy the base URL (the `health:` line without `/health`) and the token.
5. Laptop: open the TraceOn app. It shows two windows: the console and the subscriber's app. For a real phone, also run `pnpm dev --host` in `pre-frontend/`.
6. Console: the connection button, top right → URL + token → "Đã kết nối" with a green dot. The subscriber window on the laptop picks up the same settings.
7. Phone (same Wi-Fi): `http://<laptop IP>:1420` → "Cài đặt" → number `0987654321`, then "Kết nối máy chủ" → server, token → "Kiểm tra kết nối" → back to "Cuộc gọi", **protection off** (you turn it on during the demo).
8. **Warm-up:** stream one throwaway call (any sample) and let it finish. The first call after a start is slow.
9. Laptop sound on, volume up: the console plays the call aloud.
10. Close the connection panel on both screens. Nothing with a URL or token on screen.

## The demo
| # | Do | Say (the point) |
|---|---|---|
| 1 | Show the console | "This is what the operator's fraud team sees. The network sends us each call's audio; here we play a recorded call to stand in for it." |
| 2 | On the phone, turn the toggle on | "The subscriber opts in. TraceOn only analyses calls of people who agreed." |
| 3 | Console: pick `rp-010`, "Phát cuộc gọi" | "A fake police call. The transcript appears every 2 seconds." |
| 4 | Point at the highlights and the gauge | "Each highlighted phrase is a tactic: impersonating the police, threats, a transfer request. The risk is for the whole call, not one sentence." |
| 5 | Alert at about 4 s; hold up the phone (red, vibrates) | "The subscriber is warned **during** the call, with the reasons, before any money moves." |
| 6 | Phone: "Báo cáo cho nhà mạng"; the console shows the report. Console: "Chuyển xử lý" | "TraceOn never blocks or hangs up a call. A person at the operator decides." |
| 7 | Stream `rp-001` | "A normal call between friends: no alert, nothing on the phone." |
| 8 | Show the review queue, then the phone's call log | "Alerted calls queue up for review; the subscriber keeps a log of their analysed calls." |

## A real live call (speaker + laptop microphone)
Android gives other apps silence during a call, so the laptop listens instead. Tell the other person that the call is being analysed.
1. Do steps 5-10 above with `s4`. "Thuê bao nhận" in the console must be the number in the phone app's "Cài đặt"; protection on.
2. Take the call on a second phone, on **speaker**, 20-30 cm from the laptop, in a quiet room. Nothing else playing on the laptop.
   In the phone app, clear the "Mã truy cập" box before typing the code: it starts with `dev`, hidden. Since 2026-12-31 "Kiểm tra kết nối" also checks the code; an app installed before that needs reinstalling.
3. Console: "Dùng micro" when the call starts, "Kết thúc" when it ends. Alert in the console and on the phone app.

Checked 2026-12-31 with recordings made to sound like a phone on speaker, fed to Chrome as its microphone: rp-010 alerts at 4 s, rp-015 at 14 s, rp-001 and rp-012 stay quiet. **With a real phone on speaker (2026-12-31, one call, `s4` on the laptop):** a fake police call alerted 20 s after the caller began to speak, 2 s before they asked for money. The transcript had many wrong words. No real normal call of useful length yet: the only one was 6 s. On recorded role-play calls `s4` catches 5 of 10 scams and flags 3 of 10 normal calls, so rehearse the exact script.

## If something goes wrong
| Problem | Do |
|---|---|
| Console dot red / phone "Không kết nối được máy chủ" | Kaggle cell stopped, or the URL/token changed: restart step 4, re-enter both. Phone only: the laptop address changed, so it isn't in `ALLOWED_ORIGINS`: restart with the new one. |
| Venue network blocks the tunnel | Laptop and phone on your phone's hotspot; redo steps 3–7. |
| A demo scam does not alert | Say so plainly, then play rp-015 (it alerts later, at about 22 s). The model listens to the words, and a different word heard can change the result. |
| The server is slow ("Máy chủ đang chậm") | It catches up within a few windows; keep talking. If it keeps growing, it's a cold start: finish, then play the call again. |
| Kaggle down or out of quota | Play the backup screen recording (record it at the rehearsal). |
| Nothing works | Stub mode, said out loud as a mock-up: `python -m live_app --stub` on the laptop, URL `http://<laptop IP>:8000`, token `dev`. It alerts at 8 s on any audio. Never present it as the real model. |

## After
Stop the Kaggle cell (quota).
