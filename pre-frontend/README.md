# TraceOn Frontend

Two pages in one Vite app, both talking to the `live_app` server (OPC repo, `SPEC-live-app.md` "API contract"):

- `index.html`: the subscriber app (what Tauri ships). Polls `GET /calls?callee=<my number>` every 2 s and shows a full-screen warning while a call to this number has alerted.
- `admin.html`: the operator console. Streams an audio file over `WS /ws/call` at real-time pace (standing in for the network's audio feed), shows the live transcript with flagged phrases, the risk gauge and the alert, and a review queue from `GET /calls`.

Shared code is in `src/api/`: `types.ts` (the server contract), `client.ts` (settings, REST, WebSocket), `audio.ts` (file to 16 kHz PCM16), `mapping.ts` (server data to the screens' types, hook labels).

## Run against the stub backend (no GPU)
In the OPC repo: `python -m live_app --stub` (http://127.0.0.1:8000, token `dev`, alerts at 8 s on any audio). Then here:

```
pnpm install
pnpm dev        # http://localhost:1420/ (phone) and http://localhost:1420/admin.html (console)
pnpm test       # src/api/mapping.test.ts
```

Turn the phone's toggle on. In the console, pick an audio file and set "Thuê bao nhận" to the phone's number (default `0987654321` on both).

## Against the Kaggle server
`notebooks/serve.sh` prints a `https://<words>.trycloudflare.com` URL and a token; both change on every start.
- Console: the gear icon, top right.
- Phone: open the menu, tap "TraceOn 0.1" five times (developer menu), set server, token and the subscriber number, then "Kiểm tra kết nối".

Allowed origins by default: `http://localhost:1420`, `http://tauri.localhost`, `tauri://localhost`. Anything else (a deployed console) needs `ALLOWED_ORIGINS` on the server. The server takes 3 calls at once.

`src/data/mockCalls.ts` is no longer used by the app; its extra fields (deepfake score, carrier, community reports) are things the backend does not measure, so don't show them in the demo.
