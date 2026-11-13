import numpy as np
import soundfile as sf

from scam_model import StubDetector
from scam_model.bench import WIN, summary, time_windows, windows


class Spy(StubDetector):
    def __init__(self):
        self.seen = []

    def analyze(self, audio, state):
        self.seen.append(state.index)
        return super().analyze(audio, state)


def test_windows_yields_full_windows_and_marks_each_call_start(tmp_path):
    paths = []
    for name, n in [("a.wav", WIN * 5 // 2), ("b.wav", WIN * 2)]:
        sf.write(tmp_path / name, np.zeros(n, dtype=np.float32), 16_000)
        paths.append(tmp_path / name)
    got = list(windows(paths))
    assert [first for first, _ in got] == [True, False, True, False]  # a's 0.5 s tail is dropped
    assert all(len(w) == WIN for _, w in got)


def test_time_windows_starts_each_call_fresh_and_skips_warmup():
    w = np.zeros(WIN, dtype=np.float32)
    chunks = [(True, w), (False, w), (False, w), (True, w), (False, w)]
    det = Spy()
    assert len(time_windows(det, chunks, n=10, warmup=1)) == 4
    assert det.seen == [0, 1, 2, 0, 1]

    det = Spy()
    assert len(time_windows(det, chunks, n=2, warmup=1)) == 2
    assert len(det.seen) == 3  # stops once n windows are timed


def test_summary_cap_and_gpu_time():
    s = summary([0.5] * 10)
    assert (s["p95_s"], s["calls_per_gpu"], s["gpu_s_per_call_min"]) == (0.5, 4, 15.0)
    assert summary([0.7] * 10)["calls_per_gpu"] == 2
