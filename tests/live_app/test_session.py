import json
from dataclasses import replace

import numpy as np
import pytest

from live_app.session import Registry, new_session, process, summary
from scam_model import StubDetector

TONE = (0.3 * np.sin(np.arange(32_000) / 5)).astype(np.float32)  # 2 s, clearly not silent
SILENCE = np.zeros(32_000, np.float32)


class FailOnce(StubDetector):
    """Raises on window index 1, like a CUDA error mid-call."""

    def analyze(self, audio, state):
        if state.index == 1:
            raise RuntimeError("boom")
        return super().analyze(audio, state)


def run(detector, windows):
    s = new_session(detector)
    msgs = [m for w in windows for m in process(s, detector, w)]
    return s, msgs


def test_alert_once_at_first_window_over_threshold():
    s, msgs = run(StubDetector(), [TONE] * 6)
    risks = [m["call_risk"] for m in msgs if m["type"] == "window"]
    assert risks == [20, 40, 60, 80, 100, 100]
    alerts = [m for m in msgs if m["type"] == "alert"]
    assert alerts == [{"type": "alert", "at_s": 8.0, "call_risk": 80}]
    assert msgs.index(alerts[0]) == 4  # right after window 3's message
    assert s.alert_at == 8.0


def test_ok_window_message_matches_protocol():
    _, msgs = run(StubDetector(), [TONE])
    m = msgs[0]
    assert list(m) == [
        "type", "status", "index", "start_s", "end_s", "transcript", "window_risk", "call_risk",
        "flags",
    ]  # fmt: skip
    assert (m["status"], m["index"], m["start_s"], m["end_s"]) == ("ok", 0, 0.0, 2.0)
    assert m["flags"][0] == {"phrase": "công an", "hook": "authority_impersonation", "score": 0.9}


def test_silent_window_skips_model_and_advances_clock():
    s, msgs = run(StubDetector(), [TONE, SILENCE, TONE])
    silent, after = msgs[1], msgs[2]
    assert silent == {
        "type": "window", "status": "silent", "index": 1, "start_s": 2.0, "end_s": 4.0,
        "call_risk": 20,
    }  # fmt: skip
    assert (after["index"], after["start_s"]) == (2, 4.0)
    assert s.state.index == 3 and s.state.samples == 96_000


def test_error_window_keeps_memory_advances_clock_and_call_continues():
    det = FailOnce()
    s = new_session(det)
    process(s, det, TONE)
    before = s.state
    [err] = process(s, det, TONE)
    assert err["status"] == "error" and err["error"] == "RuntimeError: boom"
    assert (err["index"], err["start_s"], err["end_s"], err["call_risk"]) == (1, 2.0, 4.0, 20)
    assert s.state == replace(before, index=2, samples=64_000)
    [ok] = process(s, det, TONE)
    assert (ok["status"], ok["index"], ok["start_s"]) == ("ok", 2, 4.0)


def test_bad_audio_becomes_an_error_window():
    s = new_session(StubDetector())
    [err] = process(s, StubDetector(), TONE.astype(np.float64))
    assert err["status"] == "error" and err["error"].startswith("ValueError")


def test_summary_round_trips_through_json():
    s, _ = run(StubDetector(), [TONE, SILENCE, TONE, TONE, TONE])
    out = summary(s)
    assert json.loads(json.dumps(out, ensure_ascii=False)) == out
    # the silent window still advances the stub's index: risks 20, -, 60, 80, 100
    assert out["call_id"] == s.call_id and out["alert_at_s"] == 8.0
    assert out["max_call_risk"] == 100
    assert out["duration_s"] == 10.0 and out["started_at"] > 1.7e9
    # script lines 0, (silent skips 1), 2, 3, 0: police, transfer + urgency, secrecy, police again
    assert out["hooks"] == ["authority_impersonation", "money_transfer", "urgency", "secrecy"]
    assert [w["status"] for w in out["windows"]] == ["ok", "silent", "ok", "ok", "ok"]
    assert "công an" in out["transcript"] and out["transcript"].count("  ") == 0


def test_empty_call_summary():
    s = new_session(StubDetector())
    assert summary(s) == {
        "type": "summary", "call_id": s.call_id, "caller": None, "callee": None, "active": True,
        "max_call_risk": 0, "alert_at_s": None, "started_at": s.started_at, "duration_s": 0.0,
        "hooks": [], "reported": False, "decision": None, "transcript": "", "windows": [],
    }  # fmt: skip


def test_call_metadata_is_validated_and_kept():
    s = new_session(StubDetector(), caller="0901234567", callee="hash:ab12")
    assert (summary(s)["caller"], summary(s)["callee"]) == ("0901234567", "hash:ab12")
    for bad in (901234567, "9" * 65, ["x"]):
        with pytest.raises(ValueError):
            new_session(StubDetector(), caller=bad)


def test_registry_keeps_only_the_latest():
    reg = Registry(keep=50)
    sessions = [new_session(StubDetector()) for _ in range(51)]
    for s in sessions:
        reg.add(s)
    assert reg.get(sessions[0].call_id) is None
    assert reg.get(sessions[1].call_id) is sessions[1]
    assert reg.get(sessions[-1].call_id) is sessions[-1]
    assert reg.get("c-unknown") is None
