"""Reference client: stream an audio file to the server like a live call and print every result.

python -m live_app.replay call.m4a --token dev
python -m live_app.replay call.m4a --url wss://<tunnel>.trycloudflare.com/ws/call  # $API_TOKEN

Also the working example of the protocol for the frontend: start, wait for started, binary PCM16
frames, stop, then read messages until the summary.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from urllib.parse import urlencode

import websockets

RATE = 16_000
FRAME_S = 0.1  # live sources send small frames; 100 ms is typical


def decode(path: str) -> bytes:
    """Any file ffmpeg reads -> 16 kHz mono PCM16 little-endian."""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


async def replay(url: str, token: str, pcm: bytes, caller: str | None = None) -> list[float]:
    """Stream 16 kHz PCM16 at real-time pace, print each message; return each window's delay.

    Delay = when the result arrived - when the last audio of that window was sent.
    """
    async with websockets.connect(f"{url}?{urlencode({'token': token})}") as ws:
        try:
            await ws.send(json.dumps({"type": "start", "sample_rate": RATE, "caller": caller}))
        except websockets.ConnectionClosed:
            pass  # rejected on connect (token, origin, busy): the reason is still queued below
        reply = json.loads(await ws.recv())
        print(show(reply))
        if reply["type"] != "started":
            return []
        t0 = time.monotonic()
        sender = asyncio.create_task(send_audio(ws, pcm, t0))
        delays = []
        try:
            async for raw in ws:
                msg = json.loads(raw)
                delay = None
                if msg["type"] == "window":
                    delay = time.monotonic() - t0 - msg["end_s"]
                    delays.append(delay)
                print(show(msg, delay))
                if msg["type"] == "summary":
                    break
        finally:
            sender.cancel()  # the server can end the call first (call limit)
            await asyncio.gather(sender, return_exceptions=True)
    if delays:
        avg = sum(delays) / len(delays)
        print(f"delay per window: avg {avg:.2f} s, max {max(delays):.2f} s ({len(delays)} windows)")
    return delays


async def send_audio(ws, pcm: bytes, t0: float) -> None:
    step = round(FRAME_S * RATE) * 2
    for i in range(0, len(pcm), step):
        chunk = pcm[i : i + step]
        # a live source can only send audio once it has been spoken
        await asyncio.sleep(t0 + (i + len(chunk)) / 2 / RATE - time.monotonic())
        await ws.send(chunk)
    await ws.send(json.dumps({"type": "stop"}))


def show(msg: dict, delay: float | None = None) -> str:
    kind = msg["type"]
    if kind == "window":
        line = (
            f"{msg['start_s']:6.1f}-{msg['end_s']:6.1f} s  {msg['status']:6}  "
            f"call_risk {msg['call_risk']:3}  +{delay:.2f} s"
        )
        if msg["status"] == "ok":
            line += f"  {msg['transcript']}"
            line += "".join(f"\n{'':16}! {f['hook']}: {f['phrase']}" for f in msg["flags"])
        return line + (f"  {msg['error']}" if "error" in msg else "")
    if kind == "alert":
        return f"ALERT at {msg['at_s']} s, call_risk {msg['call_risk']}"
    if kind == "summary":
        return (
            f"summary {msg['call_id']}: max_call_risk {msg['max_call_risk']}, "
            f"alert_at_s {msg['alert_at_s']}, {len(msg['windows'])} windows"
        )
    return json.dumps(msg, ensure_ascii=False)  # started, lag, error


def main() -> None:
    ap = argparse.ArgumentParser(description="Stream an audio file to the server like a live call.")
    ap.add_argument("file", help="any audio file ffmpeg reads (m4a, mp3, wav, ...)")
    ap.add_argument("--url", default="ws://127.0.0.1:8000/ws/call")
    ap.add_argument("--token", default=os.environ.get("API_TOKEN", "dev"), help="or $API_TOKEN")
    ap.add_argument("--caller", help="caller number to tag the call with, for GET /calls?caller=")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # Vietnamese transcripts; Windows pipes use cp1252
    try:
        pcm = decode(args.file)
    except FileNotFoundError:
        ap.error("ffmpeg not found on PATH")
    except subprocess.CalledProcessError as e:
        ap.error(e.stderr.decode(errors="replace").strip())
    asyncio.run(replay(args.url, args.token, pcm, args.caller))


if __name__ == "__main__":
    main()
