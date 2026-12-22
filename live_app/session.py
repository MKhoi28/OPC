"""Per-call state and the messages built from it (SPEC-live-app: API contract, Behaviour details).

server.py only moves bytes and messages; everything a window turns into is decided here.
"""

from __future__ import annotations

import secrets
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, field, replace

import numpy as np

from live_app.windows import is_silent
from scam_model.detector import SR, CallState, Detector

ALERT_THRESHOLD = 75
KEEP_CALLS = 50
MAX_NUMBER_CHARS = 64  # caller/callee: phone numbers, or the operator's hashed IDs


@dataclass
class Session:
    call_id: str
    state: CallState
    caller: str | None = None  # optional call metadata from the operator, for per-number reports
    callee: str | None = None
    active: bool = True
    windows: list[dict] = field(default_factory=list)  # window messages in order, for the summary
    alert_at: float | None = None
    call_risk: int = 0  # latest model value; silent and error windows repeat it
    started_at: float = field(default_factory=time.time)  # unix seconds, for the phone's call log
    reported: bool = False  # by the subscriber, from the app
    decision: str | None = None  # by the fraud team: "escalated" or "reviewed"


def new_session(
    detector: Detector, caller: str | None = None, callee: str | None = None
) -> Session:
    for value in (caller, callee):
        if value is not None and (not isinstance(value, str) or len(value) > MAX_NUMBER_CHARS):
            raise ValueError(
                f"caller and callee must be strings of at most {MAX_NUMBER_CHARS} chars"
            )
    return Session(f"c-{secrets.token_hex(4)}", detector.new_call(), caller, callee)


def process(s: Session, detector: Detector, audio: np.ndarray) -> list[dict]:
    """Analyze one 16 kHz window, or skip it if silent; return the messages to send."""
    if is_silent(audio):
        return [_skip(s, len(audio), "silent")]
    try:
        r, s.state = detector.analyze(audio, s.state)
    except Exception as e:  # one failing window must not end the call
        return [_skip(s, len(audio), "error", error=f"{type(e).__name__}: {e}")]
    s.call_risk = r.call_risk
    msgs = [{"type": "window", "status": "ok", **asdict(r)}]
    s.windows.append(msgs[0])
    if r.call_risk >= ALERT_THRESHOLD and s.alert_at is None:
        s.alert_at = r.end_s
        msgs.append({"type": "alert", "at_s": r.end_s, "call_risk": r.call_risk})
    return msgs


def _skip(s: Session, n: int, status: str, **extra) -> dict:
    """A window the model didn't score: keep its memory, advance only the clock."""
    msg = {
        "type": "window",
        "status": status,
        "index": s.state.index,
        "start_s": s.state.samples / SR,
        "end_s": (s.state.samples + n) / SR,
        "call_risk": s.call_risk,
        **extra,
    }
    s.state = replace(s.state, index=s.state.index + 1, samples=s.state.samples + n)
    s.windows.append(msg)
    return msg


def summary(s: Session) -> dict:
    return {
        "type": "summary",
        **brief(s),
        "transcript": " ".join(w["transcript"] for w in s.windows if w["status"] == "ok"),
        "windows": s.windows,
    }


def brief(s: Session) -> dict:
    """One row of GET /calls: what an operator console needs to list and triage calls."""
    return {
        "call_id": s.call_id,
        "caller": s.caller,
        "callee": s.callee,
        "active": s.active,
        "max_call_risk": max((w["call_risk"] for w in s.windows), default=0),
        "alert_at_s": s.alert_at,
        "started_at": s.started_at,
        "duration_s": s.windows[-1]["end_s"] if s.windows else 0.0,
        # distinct hooks in order of first flag: the reasons a list can show without the summary
        "hooks": list(dict.fromkeys(f["hook"] for w in s.windows for f in w.get("flags", []))),
        "reported": s.reported,
        "decision": s.decision,
    }


class Registry:
    """In-memory calls for GET /calls/{id}; only the most recent KEEP_CALLS are kept."""

    def __init__(self, keep: int = KEEP_CALLS):
        self._calls: OrderedDict[str, Session] = OrderedDict()
        self._keep = keep

    def add(self, s: Session) -> None:
        self._calls[s.call_id] = s
        while len(self._calls) > self._keep:
            self._calls.popitem(last=False)

    def get(self, call_id: str) -> Session | None:
        return self._calls.get(call_id)

    def recent(self) -> list[Session]:
        """Newest first."""
        return list(reversed(self._calls.values()))
