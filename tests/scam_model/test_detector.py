import numpy as np
import pytest

from data_gen.taxonomy import HOOKS
from scam_model import CallState, StubDetector


def _audio(seconds: float, dtype=np.float32) -> np.ndarray:
    return np.zeros(int(seconds * 16_000), dtype=dtype)


def test_stub_carries_state_and_crosses_alert_threshold_at_index_3():
    det = StubDetector()
    state = det.new_call()
    results = []
    for seconds in [2.0, 2.0, 2.0, 2.0, 2.0, 0.7]:
        r, state = det.analyze(_audio(seconds), state)
        results.append(r)

    assert [r.index for r in results] == [0, 1, 2, 3, 4, 5]
    assert [(r.start_s, r.end_s) for r in results][-2:] == [(8.0, 10.0), (10.0, 10.7)]
    assert state == CallState(index=6, samples=171_200)
    risks = [r.call_risk for r in results]
    assert risks == sorted(risks) and all(0 <= x <= 100 for x in risks)
    assert next(r.index for r in results if r.call_risk >= 75) == 3
    flags = [f for r in results for f in r.flags]
    assert flags and all(f.hook in HOOKS and f.hook != "none" for f in flags)
    assert all(f.phrase in r.transcript for r in results for f in r.flags)


def test_analyze_leaves_input_state_untouched():
    det = StubDetector()
    state = det.new_call()
    first, _ = det.analyze(_audio(2.0), state)
    again, _ = det.analyze(_audio(2.0), state)
    assert state == CallState() and first == again


@pytest.mark.parametrize(
    "audio",
    [
        _audio(2.0, np.float64),
        _audio(2.0, np.int16),
        np.zeros((2, 32_000), dtype=np.float32),
        _audio(2.6),
        _audio(0.4),
        [0.0] * 32_000,
    ],
    ids=["float64", "int16", "stereo", "too-long", "too-short", "list"],
)
def test_analyze_rejects_bad_input(audio):
    det = StubDetector()
    with pytest.raises(ValueError):
        det.analyze(audio, det.new_call())
