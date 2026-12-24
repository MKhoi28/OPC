import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from live_app.server import MAX_FRAME_BYTES, create_app
from scam_model import StubDetector

ORIGIN = "http://localhost:5173"
URL = "/ws/call?token=t"


def client(detector=None, **kw) -> TestClient:
    return TestClient(create_app(detector or StubDetector(), token="t", origins=[ORIGIN], **kw))


def tone(seconds: float, rate: int = 16_000) -> bytes:
    t = np.arange(round(seconds * rate)) / rate
    return (0.3 * np.sin(2 * np.pi * 300 * t) * 32767).astype("<i2").tobytes()


def send_audio(ws, data: bytes, frame: int = 4001) -> None:  # odd frame size on purpose
    for i in range(0, len(data), frame):
        ws.send_bytes(data[i : i + frame])


def until(ws, kind: str) -> list[dict]:
    """Receive messages up to and including the first one of `kind`."""
    msgs = [ws.receive_json()]
    while msgs[-1]["type"] != kind:
        msgs.append(ws.receive_json())
    return msgs


def assert_closed(ws) -> None:
    with pytest.raises(WebSocketDisconnect):
        ws.receive_json()


def test_health_and_docs():
    c = client()
    assert c.get("/health").json() == {
        "status": "ok", "model": "stub", "device": "cpu", "window_s": 2.0,
    }  # fmt: skip
    assert c.get("/docs").status_code == 200
    paths = c.get("/openapi.json").json()["paths"]
    assert "/health" in paths and "/calls/{call_id}" in paths


def test_full_call_flow_and_export():
    c = client()
    with c.websocket_connect(URL, headers={"origin": ORIGIN}) as ws:
        ws.send_json({"type": "start", "sample_rate": 48_000})
        call_id = ws.receive_json()["call_id"]
        send_audio(ws, tone(9.0, 48_000))
        ws.send_json({"type": "stop"})
        msgs = [m for m in until(ws, "summary") if m["type"] != "lag"]
        assert_closed(ws)

    kinds = [(m["type"], m.get("index")) for m in msgs]
    windows = [("window", i) for i in range(5)]  # 4 full windows + the 1 s tail
    assert kinds == [*windows[:4], ("alert", None), windows[4], ("summary", None)]
    assert msgs[3]["call_risk"] == 80 and msgs[4] == {"type": "alert", "at_s": 8.0, "call_risk": 80}
    assert msgs[5]["end_s"] == 9.0
    summ = msgs[-1]
    assert summ["call_id"] == call_id and summ["alert_at_s"] == 8.0 and len(summ["windows"]) == 5

    assert c.get(f"/calls/{call_id}?token=t").json() == summ
    assert c.get(f"/calls/{call_id}?token=wrong").status_code == 401
    assert c.get("/calls/c-nope?token=t").status_code == 404


@pytest.mark.parametrize(
    "url, headers, message",
    [
        ("/ws/call?token=wrong", {}, "bad token"),
        ("/ws/call", {}, "bad token"),
        (URL, {"origin": "https://evil.example"}, "origin not allowed"),
    ],
)
def test_rejected_connections(url, headers, message):
    with client().websocket_connect(url, headers=headers) as ws:
        assert ws.receive_json() == {"type": "error", "message": message}
        assert_closed(ws)


def test_malformed_messages_dont_end_the_call():
    with client().websocket_connect(URL) as ws:
        ws.send_bytes(tone(0.1))
        assert ws.receive_json()["message"] == "send start first"
        for bad in ("not json", "[1, 2]", '{"no": "type"}'):
            ws.send_text(bad)
            assert ws.receive_json() == {"type": "error", "message": "malformed message"}
        ws.send_json({"type": "dance"})
        assert ws.receive_json()["message"] == "unknown message type: dance"
        ws.send_json({"type": "start", "sample_rate": 96_000})
        assert "sample_rate" in ws.receive_json()["message"]
        ws.send_json({"type": "start", "sample_rate": 16_000})
        assert ws.receive_json()["type"] == "started"
        ws.send_json({"type": "start", "sample_rate": 16_000})
        assert ws.receive_json()["message"] == "call already started"
        ws.send_bytes(b"\0" * (MAX_FRAME_BYTES + 2))
        assert ws.receive_json()["message"].startswith("frame too large")
        send_audio(ws, tone(2.0))
        ws.send_json({"type": "stop"})
        msgs = until(ws, "summary")
        assert [m["status"] for m in msgs if m["type"] == "window"] == ["ok"]


def test_concurrent_call_limit():
    c = client(max_calls=1)
    with c.websocket_connect(URL) as first:
        first.send_json({"type": "start", "sample_rate": 16_000})
        assert first.receive_json()["type"] == "started"
        with c.websocket_connect(URL) as second:
            assert second.receive_json()["message"] == "server busy: 1 calls already running"
            assert_closed(second)
    with c.websocket_connect(URL) as third:  # the slot is free again after the first call left
        third.send_json({"type": "start", "sample_rate": 16_000})
        assert third.receive_json()["type"] == "started"


def test_audio_length_limit_ends_the_call_with_a_summary():
    with client(max_call_s=4.0).websocket_connect(URL) as ws:
        ws.send_json({"type": "start", "sample_rate": 16_000})
        ws.receive_json()
        send_audio(ws, tone(6.0))
        msgs = until(ws, "summary")
        assert {"type": "error", "message": "call limit reached (0.0666667 min)"} in msgs
        assert len(msgs[-1]["windows"]) >= 2
        assert_closed(ws)


def test_idle_connection_times_out():
    with client(max_call_s=0.2).websocket_connect(URL) as ws:
        assert ws.receive_json()["message"].startswith("call limit reached")
        assert_closed(ws)


class SlowStub(StubDetector):
    def analyze(self, audio, state):
        time.sleep(0.3)
        return super().analyze(audio, state)


def test_lag_reported_when_windows_queue_up():
    with client(SlowStub()).websocket_connect(URL) as ws:
        ws.send_json({"type": "start", "sample_rate": 16_000})
        ws.receive_json()
        send_audio(ws, tone(6.0), frame=len(tone(6.0)))  # 3 windows at once
        ws.send_json({"type": "stop"})
        msgs = until(ws, "summary")
        assert {"type": "lag", "behind_s": 4.0} in msgs
        assert [m["index"] for m in msgs if m["type"] == "window"] == [0, 1, 2]  # none dropped


def test_cors_allow_list():
    c = client()
    assert (
        c.get("/health", headers={"origin": ORIGIN}).headers["access-control-allow-origin"]
        == ORIGIN
    )
    assert (
        "access-control-allow-origin"
        not in c.get("/health", headers={"origin": "https://x.y"}).headers
    )


def test_token_redacted_from_uvicorn_log():
    import logging

    from live_app.__main__ import RedactToken

    record = logging.LogRecord(
        "uvicorn.error", logging.INFO, "", 0, '%s - "WebSocket %s" [accepted]',
        ("127.0.0.1:5000", "/ws/call?token=s3cr3t&x=1"), None,
    )  # fmt: skip
    assert RedactToken().filter(record)
    assert record.getMessage() == '127.0.0.1:5000 - "WebSocket /ws/call?token=***&x=1" [accepted]'


def test_call_list_metadata_and_caller_filter():
    c = client()
    for caller, callee in (("0900000001", "x"), ("0900000002", "y"), ("0900000001", "y")):
        with c.websocket_connect(URL) as ws:
            start = {"type": "start", "sample_rate": 16_000, "caller": caller, "callee": callee}
            ws.send_json(start)
            ws.receive_json()
            send_audio(ws, tone(8.0))
            ws.send_json({"type": "stop"})
            summ = until(ws, "summary")[-1]
            assert (summ["caller"], summ["callee"], summ["active"]) == (caller, callee, False)

    rows = c.get("/calls?token=t").json()
    assert [r["caller"] for r in rows] == ["0900000001", "0900000002", "0900000001"]  # newest first
    assert rows[0] == {
        "call_id": rows[0]["call_id"], "caller": "0900000001", "callee": "y", "active": False,
        "max_call_risk": 80, "alert_at_s": 8.0, "started_at": rows[0]["started_at"],
        "duration_s": 8.0, "hooks": rows[0]["hooks"], "reported": False, "decision": None,
    }  # fmt: skip
    assert len(c.get("/calls?token=t&caller=0900000001").json()) == 2
    assert [r["caller"] for r in c.get("/calls?token=t&callee=y").json()] == [
        "0900000001", "0900000002",
    ]  # fmt: skip
    assert len(c.get("/calls?token=t&caller=0900000001&callee=y").json()) == 1
    assert c.get("/calls?token=t&callee=nobody").json() == []
    assert c.get("/calls?token=nope").status_code == 401


def test_bad_caller_rejected_and_call_shows_active_while_running():
    c = client()
    with c.websocket_connect(URL) as ws:
        ws.send_json({"type": "start", "sample_rate": 16_000, "caller": 12345})
        assert "caller" in ws.receive_json()["message"]
        ws.send_json({"type": "start", "sample_rate": 16_000})
        call_id = ws.receive_json()["call_id"]
        assert c.get(f"/calls/{call_id}?token=t").json()["active"] is True
    assert c.get(f"/calls/{call_id}?token=t").json()["active"] is False  # left without stop


def test_report_and_decision_reach_the_other_app():
    c = client()
    with c.websocket_connect(URL) as ws:
        ws.send_json({"type": "start", "sample_rate": 16_000})
        call_id = ws.receive_json()["call_id"]
        ws.send_json({"type": "stop"})
        summ = until(ws, "summary")[-1]
    assert summ["reported"] is False and summ["decision"] is None

    path = f"/calls/{call_id}"
    assert c.post(f"{path}/report?token=t").json()["reported"] is True
    assert c.post(f"{path}/decision?token=t&value=escalated").json()["decision"] == "escalated"
    row = c.get("/calls?token=t").json()[0]
    assert row["reported"] is True and row["decision"] == "escalated"

    assert c.post(f"{path}/decision?token=t&value=blocked").status_code == 422
    assert c.post(f"{path}/report?token=wrong").status_code == 401
    assert c.post("/calls/c-nope/report?token=t").status_code == 404
