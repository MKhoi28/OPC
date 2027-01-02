# Spec: live-app (backend service)

## Objective
A **backend service** that takes a live audio stream, runs it through the `model` detector in 2 s windows, and streams results back: transcript, risk, flagged phrases, and alerts. **A teammate builds the frontend.** This module owns the API contract, the server, and a reference command-line client. It does not build any UI.

### What the frontend can do with it
The product is **B2B for telecom operators** (SPEC.md decision 15): the operator's network streams call audio to this service, so phone OS limits don't apply. The frontend is an **operator console** for the operator's fraud team, plus demo inputs that stand in for the network:
1. **Live monitor:** calls being analyzed, with transcript, call risk and flags updating every 2 s (WebSocket results).
2. **Review queue:** recent calls, alerted and high-risk first (`GET /calls`); open one for its full summary (`GET /calls/{call_id}`).
3. **Per-number history:** `GET /calls?caller=...` lists one number's calls, so a human can judge a repeat offender. Blocking is the operator's decision, never automatic.
4. **Alert:** the server sends an `alert` message once, when call risk first reaches ≥ 75. Wording for the UI: *"High scam risk — escalate to administrator"*. The backend never blocks or ends a call.
5. **Explanations:** every window result includes its flags (phrase, hook, score).
6. **Demo inputs (file mode, mic mode):** the console streams a sample call file at play speed (synced playback via `start_s`/`end_s`), or the mic, over the same WebSocket the operator's telephony system would use. The backend has only one streaming path.

## API contract (for the frontend teammate)
**`GET /health`** → `{"status":"ok","model":"<ckpt name>","device":"cuda","window_s":2.0}`

**`WS /ws/call?token=<API_TOKEN>`**

Client → server:
| Message | Format |
|---|---|
| start | text JSON `{"type":"start","sample_rate":48000,"caller":"0901234567","callee":"0987654321"}`: any rate 8–48 kHz, mono; `caller`/`callee` optional strings ≤ 64 chars (numbers, or the operator's hashed IDs) |
| audio | **binary** frames, PCM16 little-endian mono at `sample_rate`, any frame size |
| stop | text JSON `{"type":"stop"}` |

Server → client (text JSON):
```json
{"type":"started","call_id":"c-7f3a"}
{"type":"window","status":"ok","index":4,"start_s":8.0,"end_s":10.0,
 "transcript":"anh phải chuyển tiền vào tài khoản an toàn ngay",
 "window_risk":82,"call_risk":77,
 "flags":[{"phrase":"chuyển tiền vào tài khoản an toàn","hook":"money_transfer","score":0.91}]}
{"type":"window","status":"silent","index":5,"start_s":10.0,"end_s":12.0,"call_risk":77}
{"type":"window","status":"error","index":6,"start_s":12.0,"end_s":14.0,"call_risk":77,"error":"..."}
{"type":"alert","at_s":10.0,"call_risk":77}
{"type":"lag","behind_s":4.0}
{"type":"summary","call_id":"c-7f3a","caller":"0901234567","callee":"0987654321","active":false,"max_call_risk":91,"alert_at_s":10.0,"transcript":"...","windows":[...]}
{"type":"error","message":"bad token"}                // then the socket closes
```

**`GET /calls?token=...[&caller=...][&callee=...]`** → recent calls, newest first: `[{"call_id","caller","callee","active","max_call_risk","alert_at_s","started_at","duration_s","hooks","reported","decision"}, ...]` (`started_at` unix seconds; `duration_s` audio analysed so far; `hooks` the distinct flagged hooks in order of first flag; `reported` and `decision` come from the two endpoints below); `caller` filters to one number's outgoing calls (operator console), `callee` to one subscriber's incoming calls (the phone app polls with its own number); both together must both match.

**`GET /calls/{call_id}?token=...`** → the `summary` JSON (also for a call still running: `active` is true). Calls are kept in memory only; the most recent 50 are retained.

**`POST /calls/{call_id}/report?token=...`** → the call's row, with `reported: true`. The subscriber's app sends it; the console shows it in the review queue.

**`POST /calls/{call_id}/decision?token=...&value=escalated|reviewed`** → the call's row, with `decision` set. It records what the fraud team decided; nothing is blocked or hung up.

**`POST /check/image?token=...`**: a reported screenshot or QR photo, and **`POST /check/link?token=...`**: a link to open in a sandbox. See [SPEC-msg-check.md](SPEC-msg-check.md).

 Persistence (a database) is out of scope for the prototype.

Endpoints are also documented automatically at `/docs` (FastAPI OpenAPI page). The WebSocket protocol above is the source of truth for the stream.

## Tech Stack
- Python 3.11, `fastapi`, `uvicorn[standard]` (WebSockets), `numpy`, `scipy.signal.resample_poly` (resampling)
- `scam_model.Detector` (or `StubDetector` before the model exists)
- Demo hosting: Kaggle notebook (GPU) + **`cloudflared` quick tunnel** for a public `https://…trycloudflare.com` URL. Kaggle allows no inbound connections, so a tunnel is required.
- Reference client: `websockets` (app extra), `ffmpeg` on PATH for decoding files

## Commands
```powershell
pip install -e .[app,dev]
python -m live_app --stub --port 8000                       # API with fake detector, for frontend development
python -m live_app --ckpt runs/s4 --port 8000               # real model (the demo's, decision 22)
python -m live_app.replay samples/rp-001.m4a --token dev   # --url defaults to ws://127.0.0.1:8000/ws/call; --caller optional
pytest -q tests/live_app
```
`notebooks/serve.sh` (Kaggle, one cell in an interactive notebook, like `train.sh`): finds `<RUN>/best.pt` in the attached training output, starts the server with a random `API_TOKEN` unless one is set, starts `cloudflared`, and prints the public URLs and the token.

## Project Structure
```
live_app/
  __main__.py    CLI args, load Detector or StubDetector, run uvicorn
  server.py      FastAPI app: /health, /ws/call, /calls/{id}; token check; CORS; inference worker
  windows.py     PCM16 bytes → float32, resample to 16 kHz, cut into 2 s windows; silence check
  session.py     per-call state: CallState, results, alert latch, summary export, call registry
  replay.py      reference client: streams a file at real-time pace and prints results
tests/live_app/
notebooks/serve.sh
```

## Behaviour details
- **Windowing:** frames are converted, resampled to 16 kHz, and cut into 2 s windows (`--window`, default 2). On `stop`, a partial window ≥ 0.5 s is analyzed; shorter ones are dropped. Silent windows (RMS below threshold) skip the model.
- **Keeping up:** one inference worker per call, processing windows in order (none dropped). All calls share one `Detector`, which is not thread-safe, so `analyze()` runs one window at a time across calls. The server sends `lag` when more than one window is queued.
- **Errors:** an exception in `analyze()` produces a `status:"error"` window, keeps the model memory of the previous `CallState` but advances its clock as for a silent window (so the next window's `index` and `start_s` don't repeat), and continues. A malformed client message gets an `error` reply but doesn't kill the call.
- **Alert:** latched the first time `call_risk ≥ 75`, sent once.
- **Security (public tunnel):** `API_TOKEN` from env is required on WS and `/calls` (`--stub` falls back to `dev`; `--ckpt` refuses to start without it). CORS is allowed only for origins in `ALLOWED_ORIGINS`, and the WebSocket rejects a browser `Origin` outside that list (CLI clients send none). Each call is capped at 15 min, counted both as wall-clock time and as audio received; binary frames at 1 MiB; the server at 3 concurrent calls, to protect the single GPU (⌊2 s / T4 p95 0.63 s⌋, T20). uvicorn's logs never show the token.

## Code Style
Same as the repo. `server.py` stays thin: logic lives in `windows.py` and `session.py`, which can be tested without a server.
```python
def add_result(s: Session, r: WindowResult) -> list[dict]:
    """Record a result; return the messages to send."""
    s.results.append(r)
    msgs = [window_msg(r)]
    if r.call_risk >= ALERT_THRESHOLD and s.alert_at is None:
        s.alert_at = r.end_s
        msgs.append({"type": "alert", "at_s": r.end_s, "call_risk": r.call_risk})
    return msgs
```

## Testing Strategy
- pytest, offline, with `StubDetector`.
- Unit tests: PCM conversion and resampling (8/16/44.1/48 kHz), windowing with odd frame sizes, partial last window, silence skip, alert latches once, error window keeps state, summary round-trips, call registry keeps only the last 50.
- API tests with FastAPI `TestClient`: full start → audio → stop flow, bad token rejected, malformed message, `/calls/{id}` returns the summary, concurrent-call limit.
- Manual: `replay.py` over the Kaggle tunnel on 2 scam and 2 normal real-voice test calls; measure delay from window end to result.

## Boundaries
- **Always:** include flags in every `ok` window; keep the escalation wording in the alert docs; require the token on the public URL.
- **Ask first:** changing the WebSocket protocol after the frontend teammate starts on it; saving audio to disk; adding a database.
- **Never:** auto-block or auto-hang-up; log raw audio or full transcripts to stdout on the public deployment; build frontend UI in this module.

## Success Criteria
1. Through the Kaggle tunnel, each window's result arrives **≤ 2 s after that window's audio was sent**, with no growing lag over a 3-minute call.
2. `replay.py` on a real-voice test call gives the same transcript and risks as `scam_model.evaluate` on that call.
3. The alert arrives exactly once per call, at the first window with call risk ≥ 75.
4. One failing window doesn't stop the call. A bad token or malformed message is rejected cleanly.
5. The frontend teammate can build against `--stub` using only this spec's API section.
6. `pytest -q tests/live_app` and `ruff check .` pass.

## Decisions (answered 2026-10-26)
1. File mode plays audio in sync. The frontend streams the file at play speed, and the backend exposes `start_s`/`end_s`.
2. 2 s windows.
3. Backend only; the frontend is built by a teammate.
