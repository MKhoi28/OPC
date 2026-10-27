import json
import random

import pytest

from data_gen.scripts import (
    MAX_ATTEMPTS,
    N_STYLE_EXAMPLES,
    Phrase,
    Script,
    build_prompt,
    generate,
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
        (make(text=""), "empty phrase"),
    ],
)
def test_each_rule_flags(script, problem):
    assert any(p.startswith(problem) for p in validate_script(script))


def test_limits_themselves_pass():
    assert validate_script(make(n=80)) == []
    assert validate_script(make(text="một hai ba bốn năm sáu bảy tám chín mười mười một")) == []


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
    # --n 20 now, --n 1000 later into the same folder: the first 20 ids keep their labels
    assert plan(1000)[:20] == plan(20)
    assert sum(label == "scam" for label, _ in plan(1000)[:333]) == 167  # stopped early: balanced


EXAMPLES = ["normal alo shipper đây"] * N_STYLE_EXAMPLES


def reply(label: str) -> str:
    """What a well-behaved LLM returns for a call of this label."""
    hooks = ["urgency", "money_transfer"] if label == "scam" else []
    phrases = [
        {"speaker": "caller", "text": "Alo chị ơi", "hook": hooks[i] if i < len(hooks) else "none"}
        for i in range(20)
    ]
    return json.dumps({"phrases": phrases})


def fake_llm(*replies):
    """complete() that returns the given replies in order and records each prompt."""
    queue, prompts = list(replies), []

    def complete(prompt: str) -> str | None:
        prompts.append(prompt)
        return queue.pop(0)

    return complete, prompts


def test_generate_retries_bad_output_writes_metadata_and_resumes(tmp_path):
    complete, prompts = fake_llm(None, "not json", reply("scam"), reply("normal"))
    assert generate(2, tmp_path, complete, EXAMPLES, GEN, random.Random(0)) == (1, 0)
    assert len(prompts) == 4 and "SCAM" in prompts[2] and "NORMAL" in prompts[3]
    s = json.loads((tmp_path / "syn-000000.json").read_text(encoding="utf-8"))
    assert (s["label"], s["pattern"], s["gen"]) == ("scam", "fake_police", GEN)
    assert len(s["phrases"]) == 20
    log = (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["problems"][0][:9] for line in log[:2]] == ["refused", "malformed"]

    complete, prompts = fake_llm(reply("scam"))  # resume with a bigger --n: only the new id
    assert generate(3, tmp_path, complete, EXAMPLES, GEN, random.Random(0)) == (0, 0)
    assert len(prompts) == 1 and (tmp_path / "syn-000002.json").exists()


def test_generate_gives_up_after_max_attempts(tmp_path):
    hookless = [reply("normal")] * MAX_ATTEMPTS  # never valid for the scam slot
    complete, _ = fake_llm(*hookless, reply("normal"))
    assert generate(2, tmp_path, complete, EXAMPLES, GEN, random.Random(0)) == (0, 1)
    assert not (tmp_path / "syn-000000.json").exists()
    assert (tmp_path / "syn-000001.json").exists()


def test_resume_refuses_a_folder_made_by_another_plan(tmp_path):
    old = {"label": "normal", "pattern": "family"}  # old plan: normals after all scams
    (tmp_path / "syn-000000.json").write_text(json.dumps(old), encoding="utf-8")
    with pytest.raises(SystemExit, match="use a new --out"):
        generate(1, tmp_path, fake_llm()[0], EXAMPLES, GEN, random.Random(0))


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
