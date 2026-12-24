# Live Scam-Call Detector

A B2B product for Vietnamese telecom operators: the operator streams call audio to this service, and every 2 seconds it returns the transcript, a scam-risk score, and the exact phrases that look manipulative (urgency, fake authority, OTP requests, …). When a call's risk reaches 75 it raises one alert for the operator's fraud team. It never blocks a call: a human decides. It also checks images that subscribers report: QR codes, links and message screenshots.

One fine-tuned model (PhoWhisper-medium) writes the transcript and scores the risk in a single pass, so there is no separate speech-to-text step feeding a classifier. It is trained on synthetic calls: LLM-written scam and normal scripts, read aloud by Vietnamese TTS.

**Status:** competition prototype; the demo works end to end (model `s1` on a Kaggle T4, operator console + subscriber app in `pre-frontend/`, one Tauri app). Presentation date not set yet. Next: retrain with real-voice role-play scams (T27). Progress: [tasks/plan.md](tasks/plan.md); demo: [tasks/demo-runbook.md](tasks/demo-runbook.md).

## Quick start: the backend with a stub model

For frontend work. Needs Python 3.11+.

```powershell
pip install -e .[app,msg]
python -m live_app --stub --port 8000
```

- Health check: http://127.0.0.1:8000/health; HTTP docs: http://127.0.0.1:8000/docs
- WebSocket: `ws://127.0.0.1:8000/ws/call?token=dev`
- Allowed browser origins: `http://localhost:1420` (`pnpm dev` in `pre-frontend/`), `http://tauri.localhost`, `tauri://localhost` (the Tauri app) (set `ALLOWED_ORIGINS` to a comma-separated list for others)

To see a call end to end, stream an audio file of your own (m4a, mp3, wav, …; 10 s or more so the stub's alert shows; needs `ffmpeg` on PATH) in a second terminal. It prints each window, the alert, the summary, and the delay per window:

```powershell
python -m live_app.replay path\to\your-call.m4a --token dev
```

[live_app/replay.py](live_app/replay.py) is also the smallest working client for the protocol. The stub ignores what the audio says and replays a scripted scam call whose risk climbs 20 points per 2 s window, so the alert fires about 8 s into a call. The API is in [SPEC-live-app.md](SPEC-live-app.md).

The image check is real even with the stub. It scores message text only if `data/scamtext_dataset.txt` is there (the address is `STYLE_URL` in `data_gen/scripts.py`); the first start downloads the OCR models (about 100 MB).

Then start the apps: [pre-frontend/README.md](pre-frontend/README.md).

## Repository

| Path | What it is |
|---|---|
| [SPEC.md](SPEC.md) | Product, architecture, decisions log, model and data choices |
| [SPEC-data-gen.md](SPEC-data-gen.md), [SPEC-model.md](SPEC-model.md), [SPEC-live-app.md](SPEC-live-app.md), [SPEC-msg-check.md](SPEC-msg-check.md) | One spec per module, including the contracts between them |
| [tasks/](tasks/) | Plan (`plan.md`) and task details with results (`todo.md`) |
| `data_gen/` | Script generation (Gemini) and, later, TTS rendering, augmentation, alignment |
| `scam_model/` | Detector API and stub (`detector.py`), backbone spike; training and evaluation later |
| `live_app/` | FastAPI server: windowing, per-call sessions, WebSocket protocol |
| `msg_check/` | Reported images: QR codes, VietQR payments, links, message text |
| `pre-frontend/` | The Tauri app: operator console and subscriber app |
| `landing/` | The public landing page (static site, English) |
| `notebooks/` | Scripts run on Kaggle (TTS trial) and helpers (reference voices) |
| `tests/` | Offline tests per module |

`data/` and `runs/` hold generated data, audio and checkpoints. They are git-ignored and never committed.

## Development

```powershell
pip install -e .[app,msg,data,dev]    # add [train] for model work
pytest -q
ruff check .
```

Secrets go in `.env` (copy `.env.example`): `GEMINI_API_KEY` and `GEMINI_MODEL` for script generation, `HF_TOKEN` for Hugging Face. Never commit `.env`; ask a teammate for the values. The server does **not** read `.env`: set `API_TOKEN` and `ALLOWED_ORIGINS` in the shell (`$env:API_TOKEN="..."`) or as Kaggle secrets.

Generate call scripts (uses the Gemini free tier, ~500 requests/day). It resumes, so a bigger `--n` into the same folder only asks for the new ones:

```powershell
python -m data_gen.scripts --n 20 --out data/scripts
```

GPU work (TTS rendering, training, the demo server) runs on Kaggle; see the task notes in [tasks/todo.md](tasks/todo.md).
