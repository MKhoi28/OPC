import itertools

import numpy as np
import pytest

from data_gen.align import BLANK, SR, VOCAB, add_words, align_phrase, best_path, romanize, words

FRAME = 320  # 20 ms, like wav2vec2
QUIET, LOUD = np.log(0.1 / 30), np.log(0.9)


def fake_emit(placed: dict[int, str]):
    """Emissions that 'hear' each word's letters, one per frame, from the given frame on."""

    def emit(audio):
        logp = np.full((len(audio) // FRAME, 31), QUIET)
        logp[:, BLANK] = LOUD
        for start, w in placed.items():
            for k, c in enumerate(romanize(w)):
                logp[start + k] = QUIET
                logp[start + k, VOCAB[c]] = LOUD
        return logp

    return emit


def test_romanize_and_words():
    assert [romanize(w) for w in ["Đường", "ƯỚC", "nghiêng", "xxx", "0123"]] == [
        "duong",
        "uoc",
        "nghieng",
        "xxx",
        "",
    ]
    assert words("Alo, tôi là… “Hai” - 0123 xxx!") == ["Alo", "tôi", "là", "Hai", "0123", "xxx"]


def test_word_times_follow_the_audio():
    placed = {5: "anh", 12: "hai", 20: "tôi", 30: "là", 40: "Đường"}  # "anh hai": h, blank, h
    got = align_phrase(np.zeros(60 * FRAME), "Anh hai, tôi là Đường.", fake_emit(placed))
    assert [w["w"] for w in got] == ["Anh", "hai", "tôi", "là", "Đường"]
    for w, (f, text) in zip(got, placed.items(), strict=True):
        assert (w["start_s"], w["end_s"]) == pytest.approx(
            (f * 0.02, (f + len(romanize(text))) * 0.02)
        )


def test_words_without_letters_share_the_gap_and_times_are_absolute():
    audio = np.zeros(3 * SR)
    phrases = [
        {"start_s": 1.0, "end_s": 2.2, "text": "số 0123 nhé"},
        {"start_s": 1.0, "end_s": 2.2, "text": "123 456"},
    ]
    add_words(audio, phrases, fake_emit({0: "số", 50: "nhé"}))
    spans = [[(w["start_s"], w["end_s"]) for w in p["words"]] for p in phrases]
    assert spans[0] == pytest.approx([(1.0, 1.04), (1.04, 2.0), (2.0, 2.06)])
    assert spans[1] == pytest.approx([(1.0, 1.6), (1.6, 2.2)])  # no letters at all: split evenly


def test_too_little_audio_for_the_text_fails():
    with pytest.raises(ValueError, match="too few"):
        align_phrase(np.zeros(3 * FRAME), "nghiêng", fake_emit({}))


def collapse(labels):
    """CTC rule: merge repeats, then drop blanks."""
    return [s for i, s in enumerate(labels) if s != BLANK and (i == 0 or s != labels[i - 1])]


@pytest.mark.parametrize("tokens", [[4, 4], [4, 5, 4], [5]])  # a repeat needs a blank between
def test_best_path_is_the_best_valid_ctc_path(tokens):
    logp = np.log(np.random.default_rng(len(tokens)).dirichlet(np.ones(6), size=7))
    logp[:, BLANK] -= 3  # rare blanks tempt a wrong path that skips the blank between repeats
    best = max(
        logp[range(7), seq].sum()
        for seq in itertools.product([BLANK, *set(tokens)], repeat=7)
        if collapse(seq) == tokens
    )
    labels = [BLANK if k < 0 else tokens[k] for k in best_path(logp, tokens)]
    assert collapse(labels) == tokens
    assert logp[range(7), labels].sum() == pytest.approx(best)


def test_best_path_follows_a_long_phrase():
    # over 127 positions: on NumPy 2 the backward step overflowed int8 (Kaggle, 2026-12-23)
    tokens = [4 + i % 20 for i in range(100)]
    logp = np.full((200, 4 + len(VOCAB)), -9.0)
    logp[:, BLANK] = -1.0
    logp[np.arange(0, 200, 2), tokens] = 0.0
    assert best_path(logp, tokens)[::2].tolist() == list(range(100))
