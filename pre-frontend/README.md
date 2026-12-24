# TraceOn apps

One Tauri 2 app (Vue 3, TypeScript, Tailwind) with two pages. Both talk to the `live_app` server (`SPEC-live-app.md`, `SPEC-msg-check.md`).

| Page | For | What it does |
|---|---|---|
| `admin.html` | The operator's fraud team | Streams a recording or the microphone as a call, shows its risk, alert and transcript live, keeps the review queue, checks reported images |
| `index.html` | The subscriber | Consent switch, full-screen warning during a scam call, call log, report to the operator, image and QR check |

On a computer the app opens both, side by side, with one shared connection. On a phone it opens only the subscriber's page.

## Run
Start the server first, in the repo root: `python -m live_app --stub` (no GPU; replays a script and alerts at 8 s on any audio).

```
pnpm install
pnpm tauri dev      # the desktop app; needs Rust (rustup.rs) and, on Windows, the MSVC build tools
pnpm dev --host     # or in browsers: http://localhost:1420/admin.html and http://<this computer>:1420/ on a phone
pnpm test
```

In the console: choose an audio file, "Phát cuộc gọi". In the subscriber's page: turn protection on. "Thuê bao nhận" in the console must be the number in the subscriber's "Cài đặt" (both start as 0987654321).

For another server, enter its address and token under the connection button (console) or "Cài đặt", "Kết nối máy chủ" (subscriber). The server must list the page's origin in `ALLOWED_ORIGINS`; localhost:1420 and the Tauri app are there by default.

## Build
```
pnpm tauri build --bundles nsis     # Windows installer, in src-tauri/target/release/bundle/nsis/
```

Android needs JDK 17+, the Android SDK and its NDK (`JAVA_HOME`, `ANDROID_HOME`, `NDK_HOME`). The Android project is generated, not kept in git:
```
pnpm tauri android init
pnpm tauri icon public/icon.svg                   # puts our icon in the Android project
pnpm tauri android build --debug --apk            # a debug build may use http:// servers; a release build needs https://
```

## Code
- `src/shared/`: `types.ts` (the server's messages), `api.ts` (settings, HTTP), `stream.ts` (call audio over WebSocket), `format.ts` (words, queue order, highlighting), and the parts both pages use.
- `src/console/`, `src/phone/`: one folder per page.
- `src-tauri/`: opens the windows. It has no commands and grants the pages no system access.
