import numpy as np

from data_gen.align import SR
from data_gen.draft import MAX_PHRASE_S, phrases


def tone(s: float) -> np.ndarray:
    return 0.3 * np.sin(np.arange(int(s * SR)) / 5).astype(np.float32)


def gap(s: float) -> np.ndarray:
    return np.zeros(int(s * SR), np.float32)


def test_split_at_pauses_not_at_short_gaps():
    parts = [gap(0.5), tone(1.0), gap(0.1), tone(1.0), gap(0.6), tone(2.0), gap(0.3)]
    audio = np.concatenate(parts)
    spans = [(round(s / SR, 2), round(e / SR, 2)) for s, e in phrases(audio)]
    assert spans == [(0.5, 2.6), (3.2, 5.2)]  # the 0.1 s gap stays inside the first phrase


def test_long_speech_is_cut_for_whisper_and_clicks_dropped():
    audio = np.concatenate([tone(60.0), gap(1.0), tone(0.1)])
    spans = phrases(audio)
    assert len(spans) == 3 and all(e - s <= MAX_PHRASE_S * SR for s, e in spans)
    assert phrases(gap(2.0)) == [] and phrases(np.zeros(0, np.float32)) == []
