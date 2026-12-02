# Implementation Plan: TraceOn Frontend

## Overview

Build the two Vue 3 frontend applications (in separate repositories) for the **TraceOn** live scam-call detector:

* **`traceon-mobile` (Vue 3 + Vite + Tauri):** Consumer mobile app enabling end-users to activate TraceOn protection, view analyzed call logs with scam indicators, receive active scam warnings when the carrier detects a high-risk call, and view detailed manipulation tactics (`flags` / `hooks`) per call.


* **`traceon-admin` (Vue 3 + Vite):** Web-based operator console for mobile carrier fraud administrators to monitor live call transcripts and risk gauges (`call_risk`), triage the review queue of alerted calls, inspect per-number history (`GET /calls?caller=`), export call summaries, and trigger demo audio streams (simulating the carrier audio feed).

## Architecture Decisions

* **Two Separate Vue 3 + Vite Repositories with Portable API Composables.** Because `traceon-mobile` (Tauri) and `traceon-admin` (Web) live in separate repos, write `src/composables/useTraceOnApi.ts` and `src/types/api.ts` cleanly in one repo and copy them directly into the second repo. Both apps talk to the exact same `live_app` FastAPI contract.


* **Runtime Server URL & Token Configuration (No Rebuilds).** The Kaggle demo server spins up behind a new `https://<random>.trycloudflare.com` URL and private token on every session start (max 12 h). Both Vue apps will read `baseUrl` and `token` from a reactive `localStorage` settings store (defaulting to `.env` values `[http://127.0.0.1:8000](http://127.0.0.1:8000)` and `dev`) with a small Settings modal in the UI so you never have to rebuild the Tauri APK or redeploy the web dashboard when Kaggle restarts.


* **Carrier Stream Simulation & Polling Split.**
* **Admin Dashboard (`traceon-admin`):** Includes the WebSocket client (`WS /ws/call`) + `AudioWorklet` (`pcm-worklet.js`) to stream `.m4a` sample calls (or mic) at 1× playback speed to stand in for the carrier network during the demo, plus REST polling (`GET /calls`, `GET /calls/{call_id}`) for the Review Queue and Per-Number History.


* **Consumer Mobile App (`traceon-mobile`):** Polls `GET /calls` and `GET /calls/{call_id}` while protection is toggled ON, updating the call log bottom sheet and popping up a live warning banner/modal when an active call (`active: true`) crosses the alert threshold or finishes with flags.




* **Event-Driven UI (Decoupled from Stub Timing).** The `--stub` server always alerts at window index 3 (8 s), whereas the real PhoWhisper model on Kaggle can alert late or stay low. All gauges (`call_risk`, `window_risk`) and transcript highlights render dynamically as windows arrive without assuming an alert will fire at a fixed timestamp.


* **Strict Scope Lock for Nov 21.** `POST /check/image` (message screenshot & QR code check) is explicitly descoped for the Nov 21 deadline so 100% of frontend time goes into the Live Call Detector across both apps.


* **Human-in-the-Loop Enforcement.** Neither app ever auto-blocks or hangs up a call. On `alert` (`call_risk >= 75`), the Admin Dashboard displays the exact required text `"High scam risk — escalate to administrator"` with UI-only `"Escalate"` / `"Mark Reviewed"` buttons.



## Dependency Graph

```
F0 Mobile UI Shell (Done) ───────────────────────────────────────────────────────────────┐
                                                                                         │
F1 Vue API Composable + Runtime Settings ──┬── F2 AudioWorklet Streamer + Stub Test ─────┤
   (portable across both Vue repos)        │                                             ▼
                                           │                              CHECKPOINT FE-A (Nov 15)
                                           │                         (6 items + stub report sent to BE)
                                           ├── F3 Admin: Live Monitor + Carrier Demo Player
                                           │                     │
                                           │                     ▼
                                           │   F4 Admin: Review Queue, Per-Number & Export
                                           │                     │
                                           └── F5 Mobile: Live API Binding, Call Detail & Alert Modal
                                                                 │
                                                                 ▼
                                                  CHECKPOINT FE-B (Nov 16–18 Rehearsals)
                                                                 │
                                                                 ▼
                                                  F6 Bug Fixes, CORS Lock & Backup Video
                                                                 │
                                                  CHECKPOINT FE-C (Nov 21 Deadline)

```

## Task List

### Phase 0: Foundation, Stub Integration & Nov 15 Deliverables (Nov 13 – Nov 15)

* [x] **F0: Consumer Mobile App Shell (`traceon-mobile`):** Vue + Vite + Tauri setup running on Android device; animated TraceOn protection toggle (*"Cuộc gọi của bạn sẽ được TraceOn phân tích và cảnh báo"* when ON / *"Bảo vệ cuộc gọi TraceOn hiện đang tạm tắt"* when OFF) and scrollable bottom-sheet call history list with status icons (`frontend_app_demo.mp4`, `frontend_app_sketch.png`).


* [ ] **F1: Shared Vue Types, REST Client & Runtime Config Store:**
* Define TypeScript interfaces for `HealthResponse`, `CallSummary`, `CallListItem`, `WindowMessage` (`ok` / `silent` / `error`), `AlertMessage`, `LagMessage`, and `Flag`.


* Map the 7 manipulation `hook` keys to Vietnamese UI badges (`authority_impersonation` → *Mạo danh cơ quan*, `urgency` → *Hối thúc*, `fear_of_loss` → *Đe dọa*, `credential_request` → *Đòi mã OTP / thông tin*, `money_transfer` → *Yêu cầu chuyển tiền*, `secrecy` → *Yêu cầu giữ bí mật*, `reward_lure` → *Dụ dỗ bằng quà / lợi nhuận*).


* Build a Runtime Config modal (accessible in both Admin Dashboard and Tauri Mobile hamburger menu) to set `BASE_URL` and `API_TOKEN` in `localStorage` without rebuilding.




* [ ] **F2: WebSocket & `AudioWorklet` Carrier Stream Simulator + Stub Verification:**
* Implement `public/pcm-worklet.js` and `useCallStream.ts` in `traceon-admin` to stream `.m4a`/`.wav` files (File Mode) or microphone audio (Mic Mode) as mono PCM16 over `WS /ws/call?token=<token>`.


* Run against local stub (`python -m live_app --stub --port 8000`, token `dev`): verify `started` → `window` → `alert` (at 8 s) → `stop` → `summary`, plus `GET /calls` and `GET /calls/{call_id}`.





**Checkpoint FE-A (Nov 15):** Send the 6 required items to @Minh Khoi (origins list, stub test confirmation + runtime URL/token switch confirmation, rehearsal slots, "No" on `POST /check/image`, and API sign-off).

### Phase 1: Admin Dashboard (`traceon-admin` — Vue 3 + Vite) (Nov 14 – Nov 16)

* [ ] **F3: Live Monitor & Carrier Demo Streamer View:**
* Top status bar polling `GET /health` to display server connection status, active model checkpoint (`stub` or PhoWhisper checkpoint name), and `window_s` (2.0 s).


* Carrier Feed Simulator panel (for demo): select `.m4a` sample call (or Mic), set `caller` and `callee` phone numbers, play audio and stream over WebSocket with seeking disabled.


* Live analysis panel: smooth `call_risk` (0–100) primary gauge, `window_risk` sub-indicator, real-time Vietnamese transcript with highlighted `flags[].phrase` substrings, hook badge, and confidence score (`score`).


* Alert banner: triggers once when `alert` arrives (`call_risk >= 75`) displaying exact required copy: `"High scam risk — escalate to administrator"`.


* Status handling for `silent` windows (`"…"`), `lag` messages (`behind_s`), 15-minute call cap warning, and server concurrency limit errors (when >2–4 simultaneous calls are rejected).




* [ ] **F4: Review Queue, Per-Number History & Summary Export:**
* **Review Queue:** Poll `GET /calls` every 3 s; pin `active` alerted and high-risk calls (`max_call_risk >= 75`) to the top. Clicking a call fetches `GET /calls/{call_id}` to display full transcript, flagged phrases, and risk-over-time chart.


* **Per-Number History:** Filter calls via `GET /calls?caller=<number>` to spot repeat offenders; include UI-only `"Escalate"` and `"Mark Reviewed"` action buttons.


* **Export:** Button to download the call `summary` JSON or trigger a clean `@media print` incident report view.





### Phase 2: Consumer Mobile App Completion (`traceon-mobile` — Vue 3 + Vite + Tauri) (Nov 15 – Nov 17)

* [ ] **F5: Connect Mobile App to Backend & Build Call Detail / Alert Views:**
* **Settings Drawer (Hamburger Menu):** Tap the top-left menu icon (`frontend_app_sketch.png`) to open a drawer where the Kaggle tunnel URL and token can be pasted at runtime on the phone.


* **Live Call Log Binding:** When the green protection toggle is ON, poll `GET /calls` every 3 s and merge live backend calls above the existing demo rows, mapping `max_call_risk` to the 3 status states shown in `frontend_app_sketch.png`:
* Green shield (`max_call_risk < 40`, `active: false`): *"Không có dấu hiệu bất thường"*


* Grey shield (`active: true` and `max_call_risk < 40`, or unanalyzed): *"Đang phân tích…"* / *"Chưa được phân tích"*


* Orange warning shield (`max_call_risk >= 40` or `alert_at_s !== null`): *"Có dấu hiệu bất thường"*




* **Active Call Warning Banner / Overlay:** When `GET /calls` shows an `active: true` call whose risk reaches alert level (`alert_at_s !== null` or `max_call_risk >= 75`), pop up a high-visibility scam alert banner on the phone screen warning the consumer in real time.


* **Call Detail Bottom Sheet / Modal:** Tapping any phone number row in the list fetches `GET /calls/{call_id}` and opens a detail view showing the caller number, maximum risk score gauge, detected scam hooks (*Mạo danh cơ quan*, *Yêu cầu chuyển tiền*, etc.), full transcript with highlighted scam phrases, and quick consumer action buttons (**Report to Carrier / Báo cáo nhà mạng**, **Notify Family / Báo người thân**).





**Checkpoint FE-B (Nov 16 – Nov 18):** Submit Demo Plan on Nov 16; run 2–3 one-hour rehearsals with backend on Kaggle using the chosen `.m4a` role-play recordings; screen-record a full backup run.

### Phase 3: Feature Freeze, Buffer & Rehearsal Fixes (Nov 19 – Nov 21)

* [ ] **F6: Bug Fixes & Demo Hardening:**
* Feature freeze from Nov 19; fix any CORS, WebSocket disconnect, or audio timing issues discovered during Kaggle rehearsals.


* Verify deployed Admin Dashboard URL and Tauri Android APK against the Kaggle Cloudflare tunnel.





**Checkpoint FE-C (Nov 21 Deadline):** Live demo ready across both Admin Dashboard and Consumer Mobile App, backed by a recorded rehearsal video.

## People Tracks

| Who | What | Needed by |
| --- | --- | --- |
| Frontend (You) | Complete `F1`–`F2`, verify against `--stub`, send 6 items to @Minh Khoi | **Nov 15, 2026** |
| Frontend (You) | Finish `F3`–`F4` (`traceon-admin`) and `F5` (`traceon-mobile`); submit Demo Plan (Item 3) | **Nov 16, 2026** |
| Backend (@Minh Khoi) | Provide `.m4a` sample calls, final concurrency limit (2–4), and Kaggle tunnel URL + token per session | **Nov 16–18, 2026** |
| Both (FE + BE) | Run 2–3 live rehearsals on Kaggle and record a full backup video | **Nov 16–18, 2026** |

## Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Kaggle URL and token change every time the server starts | High | In-app Settings modal stored in `localStorage` on both Vue Web and Tauri Mobile so URL/token changes take 5 seconds with zero rebuilds |
| Server blocks Tauri or deployed web app via CORS (`ALLOWED_ORIGINS`) | High | Register `http://localhost:5173`, `[http://tauri.localhost](http://tauri.localhost)`, `tauri://localhost`, and your deployed Vercel/Cloudflare URL with backend by Nov 15 |
| Separate Vue repos drift in API logic | Med | Keep all backend fetch/WebSocket logic in a single self-contained file (`src/composables/useTraceOnApi.ts`) that can be copied verbatim between repos |
| Real model latency (0.8–2.3 s) or tunnel drop during live pitch | Med | Display non-blocking `lag` indicator in UI and keep a screen-recorded rehearsal video from Nov 16–18 ready as backup |
| Concurrent call cap drops to 2–3 on Kaggle GPU | Low | Ensure `ws.close()` fires cleanly on stop/unmount and display the server's error message if a call is refused |

## Calendar (Sprint to Nov 21 Deadline)

| Dates | Tasks | Gate |
| --- | --- | --- |
| **Nov 13 – Nov 15** | `F1` (Shared Vue composable + runtime config), `F2` (`AudioWorklet` + full run on `--stub`); reply to Minh Khôi's 6 items | **Checkpoint FE-A (Nov 15)** |
| **Nov 15 – Nov 16** | `F3` & `F4` (`traceon-admin` complete), `F5` (`traceon-mobile` connected to live API); send Demo Plan | **Nov 16:** Demo plan & feature complete |
| **Nov 16 – Nov 18** | 2–3 rehearsal slots against real model on Kaggle GPU; screen-record backup run | **Checkpoint FE-B (Nov 18)** |
| **Nov 19 – Nov 20** | `F6`: Buffer & bug fixes only (no new features) | Feature freeze |
| **Nov 21** | **Final Live Demo** | **Checkpoint FE-C (Nov 21)** |

---