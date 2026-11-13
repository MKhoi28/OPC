import json
import random

import numpy as np
import pytest
import soundfile as sf

from data_gen.taxonomy import HOOKS
from scam_model.windows import IGNORE, Call, cut, sample_calls, targets, train_calls


def word(w, start, end):
    return {"w": w, "start_s": start, "end_s": end}


def meta(label="scam"):
    hook = None if label is None else "urgency"
    none = None if label is None else "none"
    return {
        "label": label,
        "phrases": [
            {
                "hook": none,
                "words": [word("Alo", 0.1, 0.3), word("chào", 1.0, 1.4), word("anh", 2.3, 2.9)],
            },
            {"hook": hook, "words": [word("CHUYỂN", 3.0, 3.4), word("ngay", 4.4, 4.8)]},
        ],
    }


def test_words_go_to_the_window_holding_their_midpoint():
    ws = cut(meta(), 6.7, offset_s=0.5)
    assert [(w.start_s, w.end_s) for w in ws] == [(0.5, 2.5), (2.5, 4.5), (4.5, 6.5)]
    # "Alo" is before the offset; "anh" straddles 2.5 s, its midpoint is 2.6; text is lowercased
    assert [w.words for w in ws] == [["chào"], ["anh", "chuyển"], ["ngay"]]
    assert [w.hooks for w in ws] == [["none"], ["none", "urgency"], ["urgency"]]


@pytest.mark.parametrize(
    ("duration", "ends"),
    [(4.4, [2.0, 4.0]), (4.5, [2.0, 4.0, 4.5]), (0.4, [])],
)
def test_last_partial_window_needs_half_a_second(duration, ends):
    assert [w.end_s for w in cut(meta(), duration)] == ends


@pytest.mark.parametrize(
    ("label", "risk"),
    # None: public speech (VietMed), no label but no scams either (T26)
    [("scam", [0.0, 1.0, 1.0]), ("normal", [0.0, 0.0, 0.0]), (None, [0.0, 0.0, 0.0])],
)
def test_risk_is_normal_before_the_first_hook_and_scam_from_its_window_on(label, risk):
    # the first hook word's midpoint is 3.2 s, in the second window
    assert [w.risk for w in cut(meta(label), 6.7, offset_s=0.5)] == risk


def test_unlabelled_speech_has_no_hook_targets():
    assert {h for w in cut(meta(None), 6.7) for h in w.hooks} == {None}


class FakeTok:
    """The WhisperTokenizer calls targets() uses; every word is two tokens."""

    prefix_tokens = (50, 51)
    eos_token_id = 99
    ids = {" anh": [1, 2], " chuyển": [3, 4], " ngay": [5, 6]}

    def encode(self, text, add_special_tokens):
        assert not add_special_tokens
        return self.ids[text]

    def get_prompt_ids(self, text):
        return np.array([70, *[v for t in text.split() for v in self.ids[" " + t]]])


def test_first_window_has_no_prompt_and_hooks_cover_every_token_of_a_word():
    ws = cut(meta(), 6.7, offset_s=2.5)  # windows: [anh chuyển], [ngay]
    u = HOOKS.index("urgency")
    assert targets(ws, 0, FakeTok()) == {
        "dec_ids": [50, 51, 1, 2, 3, 4],
        "labels": [IGNORE, 1, 2, 3, 4, 99],
        "hooks": [IGNORE, IGNORE, 0, 0, u, u],
        "tok_mask": [False, False, True, True, True, True],
    }


def test_later_windows_take_earlier_words_as_prompt_and_no_targets_from_it():
    ws = cut(meta(), 6.7, offset_s=2.5)
    u = HOOKS.index("urgency")
    head = [70, 1, 2, 3, 4, 50, 51]
    assert targets(ws, 1, FakeTok()) == {
        "dec_ids": [*head, 5, 6],
        "labels": [IGNORE] * 6 + [5, 6, 99],
        "hooks": [IGNORE] * 7 + [u, u],
        "tok_mask": [False] * 7 + [True, True],
    }


def test_a_window_without_words_only_predicts_the_end_of_text():
    ws = cut({"label": "normal", "phrases": []}, 2.0)
    assert targets(ws, 0, FakeTok()) == {
        "dec_ids": [50, 51],
        "labels": [IGNORE, 99],
        "hooks": [IGNORE, IGNORE],
        "tok_mask": [False, False],
    }


def calls(n_real, n_synthetic, seconds=60.0):
    return [Call(f"real-{i}", {"source": "roleplay"}, seconds + i % 7) for i in range(n_real)] + [
        Call(f"syn-{i}", {"source": "synthetic"}, seconds + i % 11) for i in range(n_synthetic)
    ]


def real_share(drawn):
    real = sum(c.duration_s for c in drawn if c.meta["source"] != "synthetic")
    return real / sum(c.duration_s for c in drawn)


@pytest.mark.parametrize(
    ("n_real", "n_synthetic"),
    [
        (75, 25),  # plenty of real speech: capped
        (40, 60),  # exactly at the cap
        (10, 90),  # below the cap: not repeated to reach it
        (0, 100),  # today's data: every role-play call is in the test split
    ],
)
def test_real_speech_is_capped_at_40_percent_of_windows(n_real, n_synthetic):
    pool = calls(n_real, n_synthetic)
    drawn = sample_calls(pool, 10_000, random.Random(0))
    assert abs(real_share(drawn) - min(0.4, real_share(pool))) < 0.02


def test_test_split_is_never_loaded(tmp_path):
    for root, split, cid, source in [
        ("synthetic", "train", "syn-1", "synthetic"),
        ("synthetic", "test", "syn-2", "synthetic"),
        ("roleplay", "train", "rp-1", "roleplay"),
        ("roleplay", "test", "rp-2", "roleplay"),
    ]:
        d = tmp_path / root / split / cid
        d.mkdir(parents=True)
        sf.write(d / "audio.wav", np.zeros(16_000 * 3), 16_000, subtype="PCM_16")
        (d / "meta.json").write_text(json.dumps({"source": source}), encoding="utf-8")
    loaded = train_calls([tmp_path / "synthetic", tmp_path / "roleplay"])
    assert sorted(c.dir.name for c in loaded) == ["rp-1", "syn-1"]
    assert loaded[0].duration_s == 3.0
    drawn = sample_calls(loaded, 1000, random.Random(0))
    assert {c.dir.name for c in drawn} == {"rp-1", "syn-1"}
