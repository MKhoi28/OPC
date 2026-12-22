"""Run the live-app server.

python -m live_app --stub --port 8000            # fake detector, token "dev" unless API_TOKEN
python -m live_app --ckpt runs/s2 --port 8000    # real model; API_TOKEN must be set
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import threading

import uvicorn

from live_app.server import create_app
from scam_model.detector import Detector, StubDetector

# pre-frontend: Vite dev (fixed port 1420), the Tauri app on Android/Windows, iOS/macOS
ORIGINS = "http://localhost:1420,http://tauri.localhost,tauri://localhost"
TOKEN_IN_URL = re.compile(r"token=[^&\s\"]+")


class RedactToken(logging.Filter):
    """uvicorn logs each WebSocket URL, token included, even with access_log off."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if "token=" in msg:
            record.msg, record.args = TOKEN_IN_URL.sub("token=***", msg), ()
        return True


def warm_up_images() -> None:
    """Load the image check's models in the background, and say so if a part is missing."""
    try:
        from msg_check import check, text

        check.warm_up()
    except ImportError as e:
        print(f"image check is off ({e}): pip install -e .[msg]")
        return
    scoring = "" if text.model() else f" without text scoring: {text.DATASET} is missing"
    print(f"image check ready{scoring}")


def main() -> None:
    ap = argparse.ArgumentParser()
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--stub", action="store_true", help="fake detector for frontend work")
    which.add_argument("--ckpt", help="trained checkpoint directory")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--window", type=float, default=2.0, help="window length in seconds")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()

    if not 0.5 <= args.window <= 2.5:
        ap.error("--window must be 0.5–2.5 s (Detector input range)")
    token = os.environ.get("API_TOKEN") or ("dev" if args.stub else None)
    if token is None:
        ap.error("set API_TOKEN: --ckpt is the public deployment")  # never run it on "dev"
    origins = [
        o.strip() for o in os.environ.get("ALLOWED_ORIGINS", ORIGINS).split(",")
    ]

    if args.stub:
        detector, model, device = StubDetector(), "stub", "cpu"
    else:
        detector, model, device = Detector.load(args.ckpt, args.device), args.ckpt, args.device
    app = create_app(
        detector, token=token, origins=[o for o in origins if o], model=model, device=device,
        window_s=args.window,
    )  # fmt: skip
    # access_log off: it would print the token from every /calls/...?token=... URL
    config = uvicorn.Config(app, host=args.host, port=args.port, access_log=False)
    logging.getLogger("uvicorn.error").addFilter(RedactToken())  # after Config sets up logging
    threading.Thread(target=warm_up_images, daemon=True).start()
    uvicorn.Server(config).run()


if __name__ == "__main__":
    main()
