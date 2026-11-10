import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("transformers")
pytest.importorskip("jiwer")

from data_gen.taxonomy import HOOKS  # noqa: E402
from scam_model import StubDetector  # noqa: E402
from scam_model.detector import Flag  # noqa: E402
from scam_model.evaluate import Scored, hook_pairs, metrics, run_call, score_call, word_hooks  # noqa: E402
from scam_model.infer import flags  # noqa: E402


def scored(ref, ref_hooks, hyp, hyp_hooks, label="scam", alert_at=None):
    return Scored("c", label, None, 10.0, ref.split(), ref_hooks, hyp.split(), hyp_hooks, 0,
                  alert_at, 0)  # fmt: skip


def test_metrics_on_known_answers():
    # "a b c d" -> "a x c": b substituted, d deleted
    one = scored("a b c d", ["none", "urgency", "urgency", "urgency"], "a x c",
                 ["none", "none", "urgency"], alert_at=6.0)  # fmt: skip
    missed = scored("e f", ["none", "secrecy"], "e f", ["none", "secrecy"])
    normal = scored("g h", ["none", "none"], "g h", ["none", "urgency"], "normal", alert_at=4.0)
    plain = scored("i j", [None, None], "i k", ["none", "urgency"], label=None)  # WER only

    assert hook_pairs(one) == [("none", "none"), ("urgency", "none"), ("urgency", "urgency")]
    assert hook_pairs(plain) == []
    m = metrics([one, missed, normal, plain])
    assert m["wer"] == pytest.approx(3 / 10)  # 2 + 0 + 0 + 1 errors over 4 + 2 + 2 + 2 words
    # F1: none 2*3/(4+4) = 0.75, urgency 2*1/(2+2) = 0.5, secrecy 1.0
    assert m["hook_f1"] == pytest.approx(0.75)
    assert m["scams"] == (1, 2) and m["normals"] == (1, 1)


def test_metrics_without_labels_or_words():
    m = metrics([scored("a", [None], "", [], label=None)])
    assert m["wer"] == 1.0 and m["hook_f1"] is None and m["scams"] == (0, 0)


def test_word_hooks_come_back_from_flags_in_order():
    fs = [{"phrase": "b c", "hook": "urgency"}, {"phrase": "b c", "hook": "secrecy"}]
    assert word_hooks("a b c d b c", fs) == ["none", "urgency", "urgency", "none", "secrecy",
                                             "secrecy"]  # fmt: skip
    with pytest.raises(ValueError):
        word_hooks("a b", [{"phrase": "c", "hook": "urgency"}])


def test_run_call_follows_live_app_and_scores_the_call():
    audio = np.full(116_800, 0.1, np.float32)  # 7.3 s
    audio[32_000:64_000] = 0  # window 1 is silent
    s = run_call(StubDetector(), audio)
    assert [(m["status"], m["start_s"], m["end_s"]) for m in s.windows] == [
        ("ok", 0.0, 2.0), ("silent", 2.0, 4.0), ("ok", 4.0, 6.0), ("ok", 6.0, 7.3)
    ]  # fmt: skip
    assert len(run_call(StubDetector(), audio[:99_200]).windows) == 3  # a 0.2 s tail is dropped

    meta = {
        "label": "scam",
        "pattern": "fake_police",
        "phrases": [
            {"hook": "none", "words": [{"w": "Alô,"}, {"w": "chào"}]},
            {"hook": "authority_impersonation", "words": [{"w": "công"}, {"w": "an."}]},
        ],
    }
    c = score_call("rp-001", meta, s, 7.3)
    assert c.ref == ["alô", "chào", "công", "an"]
    assert c.ref_hooks == ["none", "none", "authority_impersonation", "authority_impersonation"]
    assert len(c.hyp) == len(c.hyp_hooks) and "authority_impersonation" in c.hyp_hooks
    assert (c.alert_at, c.max_risk, c.errors) == (7.3, 80, 0)  # stub: risk 80 at window index 3


def test_flags_are_runs_of_word_hooks():
    u, s = HOOKS.index("urgency"), HOOKS.index("secrecy")
    probs = torch.zeros(5, len(HOOKS))
    probs[0, 0] = 1.0  # a
    probs[1, u], probs[1, 0] = 0.9, 0.1  # b, first token
    probs[2, u], probs[2, 0] = 0.3, 0.7  # b, second token: b's mean is still urgency
    probs[3, u], probs[3, 0] = 0.6, 0.4  # c
    probs[4, s] = 1.0  # d
    word_of = torch.tensor([0, 1, 1, 2, 3])
    got = flags(["a", "b", "c", "d"], probs, word_of)
    assert got == [Flag("b c", "urgency", 0.6), Flag("d", "secrecy", 1.0)]
    assert flags([], torch.zeros(0, len(HOOKS)), torch.zeros(0, dtype=torch.long)) == []
