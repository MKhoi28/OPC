#!/usr/bin/env bash
# T21 on a Kaggle GPU: live-app with the trained Detector, public through a cloudflared quick tunnel
# (Kaggle allows no inbound connections, SPEC-live-app).
#
# Kaggle: an INTERACTIVE notebook (not "Save Version": the URL is read while it runs), GPU T4,
# internet on, with dataset1 (the bundle) and the training output holding <RUN>/best.pt attached.
# One cell. It runs for as long as the server does, so keep the tab open:
#   !RUN=s1 bash $(find /kaggle/input -name serve.sh)
# ALLOWED_ORIGINS: the frontend's origin(s), comma-separated (default: TraceOn-Frontend in dev and in the Tauri app).
# HF_TOKEN: needed if the run has no backbone/ of its own (PhoWhisper is gated): see finetune.sh.
# API_TOKEN: set it to keep one token across restarts; unset, a new random one is printed.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)  # the bundle: code/, scripts/, voices/
RUN=${RUN:-s1}
PORT=8000
LOGS=/kaggle/working  # server.log and tunnel.log, to read after a failure

CKPT=$(find /kaggle/input -path "*/$RUN/best.pt" | head -1)
if [ -z "$CKPT" ]; then
  echo "no $RUN/best.pt under /kaggle/input: attach the training output" >&2
  exit 1
fi
export API_TOKEN=${API_TOKEN:-$(python -c 'import secrets; print(secrets.token_urlsafe(16))')}
export ALLOWED_ORIGINS=${ALLOWED_ORIGINS:-http://localhost:1420,http://tauri.localhost,tauri://localhost}

pip install -q soundfile fastapi "uvicorn[standard]" websockets easyocr
CF=/tmp/cloudflared  # not in /kaggle/working: it would land in the notebook's output
if [ ! -x "$CF" ]; then
  wget -q -O "$CF" \
    https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
  chmod +x "$CF"
fi

cd "$ROOT/code"
python -m live_app --ckpt "$CKPT" --device cuda --port $PORT > "$LOGS/server.log" 2>&1 &
SERVER=$!
echo "loading $CKPT (PhoWhisper-medium downloads the first time: a few minutes)"
until curl -sf "localhost:$PORT/health" > /dev/null; do
  if ! kill -0 $SERVER 2> /dev/null; then
    cat "$LOGS/server.log"
    exit 1
  fi
  sleep 5
done

"$CF" tunnel --no-autoupdate --url "http://localhost:$PORT" > "$LOGS/tunnel.log" 2>&1 &
TUNNEL=$!
# quick tunnel names have hyphens; this skips api.trycloudflare.com in cloudflared's error messages
until URL=$(grep -oE 'https://[a-z0-9]+(-[a-z0-9]+)+\.trycloudflare\.com' "$LOGS/tunnel.log" | head -1); do
  if ! kill -0 $TUNNEL 2> /dev/null; then
    cat "$LOGS/tunnel.log"
    exit 1
  fi
  sleep 2
done

cat << EOF

=== serving $RUN ===
health:    $URL/health
websocket: ${URL/https:/wss:}/ws/call?token=$API_TOKEN
calls:     $URL/calls?token=$API_TOKEN
origins:   $ALLOWED_ORIGINS
replay:    python -m live_app.replay <file> --url ${URL/https:/wss:}/ws/call --token $API_TOKEN
The URL and token change on every start. Stop this cell to shut the server down.

EOF
tail -f "$LOGS/server.log"  # keeps the cell, and with it the server, running
