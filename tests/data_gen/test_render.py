import csv
import json
import random
import shutil

import numpy as np
import pytest
import soundfile as sf

from data_gen.align import words
from data_gen.augment import CODECS
from data_gen.render import (
    MAX_PAUSE_S,
    SR,
    TEMPO,
    TURN_GAP,
    assign,
    faster,
    render_all,
    render_call,
    shorten_pauses,
    trim,
)
from data_gen.scripts import plan
from data_gen.taxonomy import NORMAL_PATTERNS, SCAM_PATTERNS

TTS_SR = 48_000  # VieNeu's rate: resampling is part of what's tested
LEAD = 0.1  # silence the fake TTS puts around each phrase, like a real engine
WORD_S = 0.05


def fake_say(text: str, voice_id: str) -> np.ndarray:
    """A sine 'voice': 50 ms per word, pitch per voice, padded with silence."""
    t = np.arange(round(len(text.split()) * WORD_S * TTS_SR)) / TTS_SR
    tone = 0.5 * np.sin(2 * np.pi * (200 + 10 * len(voice_id)) * t)
    pad = np.zeros(round(LEAD * TTS_SR))
    return np.concatenate([pad, tone, pad]).astype(np.float32)


def script(call_id="syn-000000", label="scam") -> dict:
    speakers = ["caller", "caller", "callee", "caller", "callee", "callee"]
    phrases = [
        {"speaker": s, "text": " ".join(["chào"] * (i + 2)), "hook": "none"}
        for i, s in enumerate(speakers)
    ]
    phrases[0]["hook"] = "urgency"
    gen = {"model": "fake", "prompt_version": "test"}
    return {
        "call_id": call_id,
        "label": label,
        "pattern": "fake_bank",
        "phrases": phrases,
        "gen": gen,
    }


VOICES = {"caller": "va", "callee": "vbb"}


def flat_emit(audio):
    """An aligner that hears nothing in particular (5 ms frames, so the fast fake voice fits)."""
    return np.zeros((len(audio) // 80, 31))


def test_phrase_times_match_the_audio_exactly():
    audio, phrases = render_call(script(), fake_say, TTS_SR, VOICES, random.Random(0))
    assert len(audio) == round(phrases[-1]["end_s"] * SR)  # nothing after the last phrase
    for i, p in enumerate(phrases):
        a, b = round(p["start_s"] * SR), round(p["end_s"] * SR)
        # TTS silence trimmed, then sped up
        assert (b - a) / SR == pytest.approx((i + 2) * WORD_S / TEMPO, abs=0.011)
        assert np.abs(audio[a : a + 80]).max() > 0.1 and np.abs(audio[b - 80 : b]).max() > 0.1
        if i:
            gap = audio[round(phrases[i - 1]["end_s"] * SR) : a]
            assert np.abs(gap).max() < 0.02  # only resampler ringing in the pause
    assert [p["hook"] for p in phrases][:2] == ["urgency", "none"]  # script fields kept


def test_pauses_are_short_within_a_speaker_and_longer_at_turns():
    for seed in range(20):
        _, phrases = render_call(script(), fake_say, TTS_SR, VOICES, random.Random(seed))
        for prev, p in zip(phrases, phrases[1:], strict=False):
            gap = p["start_s"] - prev["end_s"]
            lo, hi = (0.05, 0.2) if p["speaker"] == prev["speaker"] else TURN_GAP
            assert lo - 1e-9 <= gap <= hi + 1e-9


def test_trim_rejects_silence():
    with pytest.raises(ValueError, match="silence"):
        trim(np.zeros(4800, dtype=np.float32), TTS_SR)


def tone(seconds, level=0.5):
    return level * np.sin(2 * np.pi * 200 * np.arange(round(seconds * TTS_SR)) / TTS_SR)


@pytest.mark.parametrize(
    ("pause", "kept"),
    [(0.1, 0.1), (MAX_PAUSE_S, MAX_PAUSE_S), (3.0, MAX_PAUSE_S)],
)
def test_only_long_pauses_are_shortened(pause, kept):
    gap = np.zeros(round(pause * TTS_SR))
    out = shorten_pauses(np.concatenate([tone(0.5), gap, tone(0.5)]), TTS_SR)
    assert len(out) / TTS_SR == pytest.approx(1.0 + kept, abs=0.011)
    # both ends of the speech are still there
    assert np.abs(out[:480]).max() > 0.1 and np.abs(out[-480:]).max() > 0.1


def test_a_quiet_word_is_not_a_pause():
    x = np.concatenate([tone(0.5), tone(1.0, level=0.05), tone(0.5)])  # 20 dB down, not 30
    assert len(shorten_pauses(x, TTS_SR)) == len(x)


def test_noise_in_a_pause_does_not_save_it():
    noise = np.random.default_rng(0).normal(0, 0.003, 2 * TTS_SR)  # about 41 dB down
    x = np.concatenate([tone(0.5), noise, tone(0.5)])
    assert len(shorten_pauses(x, TTS_SR)) / TTS_SR == pytest.approx(1.0 + MAX_PAUSE_S, abs=0.011)


def test_phrase_times_count_the_shortened_audio():
    def pausing_say(text, voice_id):
        return np.concatenate([tone(0.5), np.zeros(4 * TTS_SR), tone(0.5)]).astype(np.float32)

    audio, phrases = render_call(script(), pausing_say, TTS_SR, VOICES, random.Random(0))
    assert len(audio) == round(phrases[-1]["end_s"] * SR)
    for p in phrases:
        assert p["end_s"] - p["start_s"] == pytest.approx((1.0 + MAX_PAUSE_S) / TEMPO, abs=0.011)


def test_faster_keeps_the_pitch():
    out = faster(tone(1.0).astype(np.float32), TTS_SR)
    assert len(out) / TTS_SR == pytest.approx(1 / TEMPO, abs=0.011)
    mid = out[2400:-2400]  # away from the edges
    peak = np.fft.rfftfreq(len(mid), 1 / TTS_SR)[np.abs(np.fft.rfft(mid)).argmax()]
    assert peak == pytest.approx(200, abs=5)


def test_voice_pairs_rotate_and_test_voices_are_held_out():
    voices = [f"cv{i:03d}" for i in range(30)]
    plans = [assign(f"syn-{i:06d}", voices) for i in range(100)]
    test = [i for i, (split, _, _) in enumerate(plans) if split == "test"]
    assert len(test) == 10 and sum(i % 2 == 0 for i in test) == 5  # 10%, half scam
    used = {split: {v for s, *vs in plans if s == split for v in vs} for split in ("train", "test")}
    assert not used["train"] & used["test"]
    assert len({(c, e) for _, c, e in plans}) >= 2 and all(c != e for _, c, e in plans)
    assert assign("syn-000007", voices) == plans[7]  # same call, same voices on a resumed run


def test_test_split_has_every_pattern():
    voices = [f"cv{i:03d}" for i in range(30)]
    test = [p for i, (_, p) in enumerate(plan(1000)) if assign(f"syn-{i:06d}", voices)[0] == "test"]
    assert len(test) == 100 and set(test) == set(SCAM_PATTERNS) | set(NORMAL_PATTERNS)


def test_too_few_voices_fails_before_rendering(tmp_path):
    (tmp_path / "s").mkdir()
    for i in (0, 19):  # syn-000019 is a test call
        (tmp_path / "s" / f"syn-{i:06d}.json").write_text(json.dumps(script()), encoding="utf-8")
    calls = []
    with pytest.raises(ValueError, match="test voices"):
        render_all(tmp_path / "s", tmp_path / "o", calls.append, TTS_SR, ["a", "b"], flat_emit)
    assert calls == []


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_render_all_writes_the_dataset_and_resumes(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for i in range(3):
        s = script(f"syn-{i:06d}", "scam" if i % 2 == 0 else "normal")
        (scripts / f"{s['call_id']}.json").write_text(json.dumps(s), encoding="utf-8")
    calls = []

    def say(text, voice_id):
        calls.append(voice_id)
        if text == "boom":
            raise RuntimeError("CUDA out of memory")
        return fake_say(text, voice_id)

    voices = ["v1", "v2", "v3"]
    bad = script("syn-000003")
    bad["phrases"][2]["text"] = "boom"
    (scripts / "syn-000003.json").write_text(json.dumps(bad), encoding="utf-8")
    stale = tmp_path / "out" / "test" / "syn-000001"  # left by an older split rule
    stale.mkdir(parents=True)
    assert render_all(scripts, tmp_path / "out", say, TTS_SR, voices, flat_emit) == (3, 1)

    d = tmp_path / "out" / "train"
    meta = json.loads((d / "syn-000001" / "meta.json").read_text(encoding="utf-8"))
    assert (meta["label"], meta["source"], meta["split"]) == ("normal", "synthetic", "train")
    assert meta["gen"] == {"model": "fake", "prompt_version": "test", "tts": "vieneu-tts-v3-turbo"}
    assert meta["augment"]["codec"] in CODECS
    for p in meta["phrases"]:  # every word timed, in order, inside its phrase
        assert [w["w"] for w in p["words"]] == words(p["text"])
        times = [t for w in p["words"] for t in (w["start_s"], w["end_s"])]
        assert p["start_s"] <= times[0] and times == sorted(times) and times[-1] <= p["end_s"]
    assert set(meta["voices"].values()) <= set(voices) and len(set(meta["voices"].values())) == 2
    info = sf.info(str(d / "syn-000001" / "audio.wav"))
    assert (info.samplerate, info.channels, info.subtype) == (SR, 1, "PCM_16")
    assert info.frames == round(meta["phrases"][-1]["end_s"] * SR)
    assert not (d / "syn-000003" / "meta.json").exists()  # the failed call stays to-do
    assert not stale.exists()

    with open(d / "manifest.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["call_id"] for r in rows] == ["syn-000000", "syn-000001", "syn-000002"]
    assert float(rows[1]["duration_s"]) == pytest.approx(info.frames / SR, abs=0.01)
    assert rows[1]["voice_pair"] == f"{meta['voices']['caller']}+{meta['voices']['callee']}"

    calls.clear()
    again = render_all(scripts, tmp_path / "out", say, TTS_SR, voices, flat_emit)
    assert again == (0, 1)  # only the failed one
    assert len(calls) == 3  # it got as far as "boom" again; done calls weren't re-rendered
