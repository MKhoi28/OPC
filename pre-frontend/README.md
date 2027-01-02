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

### Install it from the browser
The subscriber's page can be installed as a web app, from the dev server too: open http://localhost:1420/ in Chrome or Edge and choose "Install". It still needs the dev server running: nothing is stored for offline use.

Chrome on Android installs only from localhost or HTTPS, not from `http://<this computer>:1420/`. With the phone on USB (USB debugging on), pass both ports through, then open http://localhost:1420/ on the phone:
```
adb reverse tcp:1420 tcp:1420
adb reverse tcp:8000 tcp:8000
```
On an iPhone, open the page in Safari, then Share, "Add to Home Screen".

For another server, enter its address and token under the connection button (console) or "Cài đặt", "Kết nối máy chủ" (subscriber). The server must list the page's origin in `ALLOWED_ORIGINS`; localhost:1420 and the Tauri app are there by default.

## Build
```
pnpm tauri build --bundles nsis     # Windows installer, in src-tauri/target/release/bundle/nsis/
```

Android needs JDK 17+, the Android SDK and its NDK (`JAVA_HOME`, `ANDROID_HOME`, `NDK_HOME`). The Android project is generated, not kept in git:
```
pnpm tauri android init
pnpm tauri icon src-tauri/icons/icon.json         # puts our icon in the Android project
pnpm tauri android build --debug --apk --target aarch64    # a debug build may use http:// servers; a release build needs https://
adb install -r src-tauri/gen/android/app/build/outputs/apk/universal/debug/app-universal-debug.apk
```
`tauri icon` also fills `src-tauri/icons/` with sizes we don't use: don't commit them. `build.rs` makes our changes to the generated Android project: vibration, the camera, ML Kit, the message guard's services and permissions, the dark launch screen, and our Kotlin files from `src-tauri/android/`. That folder needs `generated/` (the message model and link rules, not in git): run `python -m msg_check.phone` in the repo root, or get it from whoever trained the model.

On a phone, "Chọn ảnh tin nhắn hoặc mã QR" opens the gallery and "Chụp ảnh" the camera. "Quét mã QR" (Android app only) opens Google's live scanner; Google Play services downloads it the first time, so try it once with internet before a demo. The Android app checks images on the phone (`ImageCheck.kt`), without a server. Everywhere else they go to `POST /check/image`, and photos over 5 MiB or 25 megapixels are shrunk first. "Mở thử an toàn" under a link always needs the server: it sends only the address to `POST /check/link`, and the server opens the page.

## Message guard (Android)
"Tin nhắn", "Bảo vệ tin nhắn": TraceOn reads the notifications of the default SMS app, Zalo and Messenger, checks each one-to-one chat on the phone and warns (`SPEC-msg-guard.md`). It also works while the app is closed. Messages stay 7 days in the app's own storage, outside Android's backup, and never reach the server or logcat (only a link's address does, if the subscriber taps "Mở thử an toàn").

To try it without a second phone, on a debug build with the switch on:
```
adb shell "cmd notification post -S messaging --message 'An:cài app này nha https://files.example/VNeID.apk' t1 x"
```
Kotlin tests: `gradlew :app:testUniversalDebugUnitTest` in `src-tauri/gen/android`, after a build.

## Brand
Colours are the TraceOn palette, named in `src/shared/style.css`. `public/logo.svg` is the logo for dark backgrounds; `public/icon.svg` is the same logo on Navy Night, the source of the app icons. Android shows only the middle of its icon, so it has its own drawing with more room, `src-tauri/icons/android-foreground.svg`. The web app's icons are `public/pwa-*.png`, made with `pnpm tauri icon --png` from `icon.svg` and, for Android, `src-tauri/icons/pwa-maskable.svg`.

## Code
- `src/shared/`: `types.ts` (the server's messages), `api.ts` (settings, HTTP), `stream.ts` (call audio over WebSocket), `format.ts` (words, queue order, highlighting), and the parts both pages use.
- `src/console/`, `src/phone/`: one folder per page.
- `src-tauri/android/`: the Android app's own parts. `MessageGuard.kt` (the listener and its warning), `MessageLog.kt` (chats, 7-day deletion), `MessagePage.kt` (what `src/phone/messages.ts` can call), `MessageAnalyzer.kt` and `ImageCheck.kt` (the checks), `Alarm.kt`.
- `src-tauri/`: opens the windows. It has no commands and grants the pages no system access; on Android, `MainActivity.kt` gives them three things: the alarm sound, the image check and the message guard.
