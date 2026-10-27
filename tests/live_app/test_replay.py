import asyncio
import shutil
import threading
import time

import numpy as np
import pytest
import uvicorn
from scipy.io import wavfile

from live_app.replay import RATE, decode, replay
from live_app.server import create_app
from scam_model import StubDetector


@pytest.fixture(scope="module")
def url():
    """A real server on a free port: the client speaks real WebSockets, which TestClient doesn't."""
    app = create_app(StubDetector(), token="t", origins=[])
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"ws://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/ws/call"
    server.should_exit = True
    thread.join()


def tone(seconds: float) -> bytes:
    t = np.arange(round(seconds * RATE)) / RATE
    return (0.3 * np.sin(2 * np.pi * 300 * t) * 32767).astype("<i2").tobytes()


def test_streams_at_real_time_pace_and_reports_delay(url, capsys):
    began = time.monotonic()
    delays = asyncio.run(replay(url, "t", tone(2.5), caller="0900000001"))
    assert time.monotonic() - began >= 2.5  # paced like a live call, not sent all at once
    assert len(delays) == 2 and max(delays) < 1.0  # one full window + the 0.5 s tail
    out = capsys.readouterr().out
    assert "summary c-" in out and "delay per window: avg" in out


def test_rejected_call_prints_the_error(url, capsys):
    assert asyncio.run(replay(url, "wrong", b"")) == []
    assert "bad token" in capsys.readouterr().out


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_decode_turns_any_file_into_16k_mono(tmp_path):
    path = tmp_path / "stereo-48k.wav"
    wavfile.write(path, 48_000, np.zeros((48_000, 2), dtype=np.int16))
    assert len(decode(str(path))) == RATE * 2  # 1 s of 16 kHz mono PCM16
