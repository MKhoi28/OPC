import json
import shutil

import numpy as np
import pytest
import soundfile as sf

from data_gen.check import check
from data_gen.render import write_manifest

SR = 16_000


def make_call(root, split, call_id, voices=("v1", "v2"), mutate=lambda m: None):
    d = root / split / call_id
    d.mkdir(parents=True)
    sf.write(d / "audio.wav", np.zeros(2 * SR, np.float32), SR, subtype="PCM_16")
    alo = [("Alo", 0.0, 0.2), ("công", 0.2, 0.4), ("an", 0.4, 0.6), ("đây", 0.6, 0.9)]
    phrases = [
        {"start_s": 0.0, "end_s": 0.9, "speaker": "caller", "text": "Alo, công an đây.",
         "hook": "authority_impersonation",
         "words": [{"w": w, "start_s": a, "end_s": b} for w, a, b in alo]},
        {"start_s": 1.0, "end_s": 1.8, "speaker": "callee", "text": "Dạ?", "hook": "none",
         "words": [{"w": "Dạ", "start_s": 1.0, "end_s": 1.3}]},
    ]  # fmt: skip
    meta = {
        "call_id": call_id,
        "label": "scam",
        "pattern": "fake_police",
        "source": "synthetic",
        "split": split,
        "voices": {"caller": voices[0], "callee": voices[1]},
        "phrases": phrases,
    }
    mutate(meta)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    write_manifest(root / split)
    return d


def test_clean_dataset_passes_and_reports_stats(tmp_path, capsys):
    make_call(tmp_path, "train", "syn-000000")
    make_call(tmp_path, "test", "syn-000019", voices=("v3", "v4"))
    assert check(tmp_path) == []
    out = capsys.readouterr().out
    assert "train: 1 calls, 0.0 h, 2 voices" in out and "pattern: fake_police 1" in out


def test_test_speaker_in_train_fails(tmp_path):
    make_call(tmp_path, "train", "syn-000000")
    make_call(tmp_path, "test", "syn-000019", voices=("v1", "v9"))
    assert check(tmp_path) == ["test speakers also in train: v1"]


def test_call_in_both_splits_fails(tmp_path):
    make_call(tmp_path, "train", "syn-000019")
    make_call(tmp_path, "test", "syn-000019", voices=("v3", "v4"))
    assert check(tmp_path) == ["calls in both train and test: syn-000019"]


@pytest.mark.parametrize(
    "mutate, problem",
    [
        (lambda m: m["phrases"][0]["words"][3].update(end_s=1.5), "past the phrase"),
        (lambda m: m["phrases"][1].update(start_s=0.5), "out of order"),
        (lambda m: m["phrases"][0].update(hook="greed"), "hook 'greed'"),
        (lambda m: m["phrases"][1]["words"].clear(), "words don't match"),
        (lambda m: m["phrases"][1].update(speaker="bystander"), "not in voices"),
        (lambda m: m.update(label=None, pattern=None), "label is null"),
        (lambda m: m.update(label="normal"), "doesn't fit label"),
        (lambda m: m.update(split="test"), "don't match the folder"),
        (lambda m: m["phrases"][0].pop("text"), "malformed meta.json"),
    ],
)
def test_malformed_call_is_reported(tmp_path, mutate, problem):
    make_call(tmp_path, "train", "syn-000000", mutate=mutate)
    problems = check(tmp_path)
    assert any(problem in p for p in problems)
    assert all(p.startswith("train/syn-000000: ") for p in problems)


def test_bad_audio_incomplete_call_and_stale_manifest_are_reported(tmp_path):
    d = make_call(tmp_path, "train", "syn-000000")
    sf.write(d / "audio.wav", np.zeros(SR), 8_000, subtype="PCM_16")
    make_call(tmp_path, "train", "syn-000001")
    (tmp_path / "train" / "syn-000002").mkdir()  # a render that died before meta.json
    shutil.rmtree(make_call(tmp_path, "train", "syn-000003"))  # gone, but still in the manifest
    problems = check(tmp_path)
    assert len(problems) == 3
    assert "8000 Hz" in problems[0] and "syn-000002: FileNotFoundError" in problems[1]
    assert problems[2] == "train/manifest.csv doesn't list exactly the calls on disk"
