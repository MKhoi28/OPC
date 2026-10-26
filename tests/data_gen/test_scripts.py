import json

import pytest

from data_gen.scripts import (
    Phrase,
    Script,
    build_prompt,
    parse_script,
    plan,
    split_long,
    validate_script,
)
from data_gen.taxonomy import HARD_NEGATIVE_PATTERNS, SCAM_PATTERNS

GEN = {"model": "fake", "prompt_version": "test"}


def make(label="scam", hooks=("urgency", "money_transfer"), n=20, text="Alo chị ơi") -> Script:
    phrases = [Phrase("caller", text, "none") for _ in range(n)]
    for i, h in enumerate(hooks):
        phrases[i].hook = h
    return Script("syn-000000", label, "fake_bank", phrases, GEN)


def test_valid_scripts_pass():
    assert validate_script(make()) == []
    assert validate_script(make("normal", hooks=())) == []


@pytest.mark.parametrize(
    "script, problem",
    [
        (make(n=19), "19 phrases"),
        (make(n=81), "81 phrases"),
        (make(hooks=("urgency",)), "scam with < 2 hooks"),
        (make("normal", hooks=("urgency",)), "normal with hooks"),
        (make(hooks=("urgency", "bribery")), "unknown hook: bribery"),
        (make(text="một hai ba bốn năm sáu bảy tám chín mười mười một mười hai"), "long phrase"),
        (make(text="số tài khoản 0912 345 678"), "real-looking number"),
        (make(text="thẻ 4111-1111-1111-1111"), "real-looking number"),
    ],
)
def test_each_rule_flags(script, problem):
    assert any(p.startswith(problem) for p in validate_script(script))


def test_fake_and_short_numbers_pass():
    assert validate_script(make(text="số 0123 xxx xxx nha")) == []
    assert validate_script(make(text="mã 123456 đó")) == []  # 6-digit OTP-style code


def test_unknown_speaker_flagged():
    s = make()
    s.phrases[0].speaker = "narrator"
    assert "unknown speaker: narrator" in validate_script(s)


def test_parse_round_trip_and_malformed():
    raw = json.dumps({"phrases": [{"speaker": "caller", "text": " Alo ", "hook": "none"}]})
    s = parse_script(raw, "syn-1", "normal", "family", GEN)
    assert s.phrases == [Phrase("caller", "Alo", "none")]
    for bad in ("not json", '{"phrases": [{"text": "x"}]}', '["x"]'):
        with pytest.raises(ValueError):
            parse_script(bad, "syn-1", "normal", "family", GEN)


def test_plan_balance_and_coverage():
    p = plan(1000)
    assert sum(label == "scam" for label, _ in p) == 500
    assert {pat for label, pat in p if label == "scam"} == set(SCAM_PATTERNS)
    normals = [pat for label, pat in p if label == "normal"]
    assert sum(pat in HARD_NEGATIVE_PATTERNS for pat in normals) >= 0.3 * len(normals)
    assert len(plan(10)) == 10


def test_prompt_contains_pattern_and_examples():
    prompt = build_prompt("normal", "delivery", ["normal alo shipper đây"])
    assert "delivery" in prompt and "alo shipper" in prompt and "hard negative" in prompt


def test_split_long_packs_clauses_and_keeps_hooks():
    text = "Alo, chào chị ạ. Em là Minh bên ngân hàng Đông Á, gọi để xác minh tài khoản của chị."
    pieces = split_long(text)
    assert " ".join(pieces) == text
    assert len(pieces) > 1 and all(len(p.split()) <= 12 for p in pieces)
    assert split_long("Alo chị ơi") == ["Alo chị ơi"]
    raw = json.dumps({"phrases": [{"speaker": "caller", "text": text, "hook": "urgency"}]})
    s = parse_script(raw, "syn-1", "scam", "fake_bank", GEN)
    assert {(p.speaker, p.hook) for p in s.phrases} == {("caller", "urgency")}


def test_unsplittable_long_phrase_still_rejected():
    words = "một hai ba bốn năm sáu bảy tám chín mười mười một mười hai"
    assert split_long(words) == [words]


def test_unaccented_script_rejected():
    assert "missing diacritics" in validate_script(make(text="he thong ben em bao loi"))
