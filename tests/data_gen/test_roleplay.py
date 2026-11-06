import json
import shutil
import unicodedata

import numpy as np
import pytest
import soundfile as sf

from data_gen.check import check
from data_gen.roleplay import SOURCE, apply_cuts, convert

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")

HEADER = "call_id,label,pattern,split,speakers\n"
SCAM_ROW = "rp-001,scam,fake_police,test,an;binh\n"
NORMAL_ROW = "rp-002,normal,family,train,cuong;dung\n"
SCAM_TEXT = "caller: [urgency] Anh chuyển tiền ngay.\ncallee: Dạ, em nghe.\n\ncaller: Vậy nha.\n"


def flat_emit(audio):
    return np.zeros((len(audio) // 80, 31))  # an aligner that hears nothing in particular


def recording(path, seconds=4.0, sr=44_100):
    """Stereo at the phones' rate. A WAV under .m4a: ffmpeg goes by content, not the name."""
    x = 0.3 * np.sin(np.arange(int(seconds * sr)) / 5)
    sf.write(path, np.stack([x, x], axis=1), sr, format="WAV")


@pytest.fixture
def src(tmp_path):
    d = tmp_path / "samples"
    d.mkdir()
    recording(d / "rp-001.m4a")
    recording(d / "rp-002.mp4", seconds=3.0)
    (d / "rp-001.txt").write_text(SCAM_TEXT, encoding="utf-8")
    (d / "rp-002.txt").write_text("caller: Alo mẹ.\ncallee: Ừ con.\n", encoding="utf-8")
    (d / "labels.csv").write_text(HEADER + SCAM_ROW + NORMAL_ROW, encoding="utf-8")
    return d


def meta(out, split, cid):
    return json.loads((out / split / cid / "meta.json").read_text(encoding="utf-8"))


def test_converts_calls_into_a_dataset_that_passes_check(src, tmp_path):
    out = tmp_path / "out"
    (src / "cuts.csv").write_text(
        "call_id,start_s,end_s,reason\nrp-001,0,1.0,side talk\nrp-001,3.5,end,chatter\n",
        encoding="utf-8",
    )
    assert convert(src, out, flat_emit) == 2

    m = meta(out, "test", "rp-001")
    assert (m["label"], m["pattern"], m["source"], m["split"]) == (
        "scam",
        "fake_police",
        SOURCE,
        "test",
    )
    assert m["voices"] == {"caller": "an", "callee": "binh"}
    assert [(p["speaker"], p["hook"], p["text"]) for p in m["phrases"]] == [
        ("caller", "urgency", "Anh chuyển tiền ngay."),
        ("callee", "none", "Dạ, em nghe."),
        ("caller", "none", "Vậy nha."),
    ]
    for p in m["phrases"]:
        assert (p["start_s"], p["end_s"]) == (p["words"][0]["start_s"], p["words"][-1]["end_s"])
    info = sf.info(str(out / "test" / "rp-001" / "audio.wav"))
    assert (info.samplerate, info.channels, info.frames) == (16_000, 1, 40_000)  # 4 s - 1.5 s cut

    assert meta(out, "train", "rp-002")["voices"] == {"caller": "cuong", "callee": "dung"}
    assert check(out) == []


def test_cuts_use_original_times_and_may_overlap():
    x = np.arange(16_000 * 4, dtype=np.float32)
    y = apply_cuts(x, [(2.0, 3.0), (0.0, 1.0), (0.5, 1.5)])
    assert np.array_equal(y, np.concatenate([x[24_000:32_000], x[48_000:]]))


@pytest.mark.parametrize(
    ("spans", "message"),
    [([(9.0, float("inf"))], "past the"), ([(0.0, float("inf"))], "whole recording")],
)
def test_impossible_cuts_are_rejected(spans, message):
    with pytest.raises(ValueError, match=message):
        apply_cuts(np.zeros(16_000 * 4, np.float32), spans)


def test_rerun_replaces_earlier_output(src, tmp_path):
    out = tmp_path / "out"
    convert(src, out, flat_emit)
    (src / "rp-002.txt").write_text("caller: Đã sửa.\ncallee: Ừ con.\n", encoding="utf-8")
    assert convert(src, out, flat_emit) == 2
    assert meta(out, "train", "rp-002")["phrases"][0]["text"] == "Đã sửa."


def test_rejects_output_the_labels_no_longer_explain(src, tmp_path):
    out = tmp_path / "out"
    convert(src, out, flat_emit)
    (src / "labels.csv").write_text(
        HEADER + SCAM_ROW + NORMAL_ROW.replace("train", "test"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="delete it"):
        convert(src, out, flat_emit)
    assert (out / "train" / "rp-002").exists()  # never deleted for you


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("labels.csv", HEADER + SCAM_ROW, "rp-002: recording has no labels.csv row"),
        (
            "labels.csv",
            HEADER + SCAM_ROW + NORMAL_ROW + "rp-003,normal,family,test,a;b\n",
            "rp-003: labels.csv row has no recording",
        ),
        ("labels.csv", HEADER + SCAM_ROW + SCAM_ROW + NORMAL_ROW, "more than one labels.csv row"),
        ("labels.csv", "call_id,label\nrp-001,scam\n", "lacks columns: pattern, speakers, split"),
        (
            "labels.csv",
            HEADER + SCAM_ROW.replace("scam", "spam") + NORMAL_ROW,
            "unknown label 'spam'",
        ),
        (
            "labels.csv",
            HEADER + SCAM_ROW.replace("fake_police", "family") + NORMAL_ROW,
            "pattern 'family' doesn't fit label 'scam'",
        ),
        (
            "labels.csv",
            HEADER + SCAM_ROW.replace("test", "val") + NORMAL_ROW,
            "unknown split 'val'",
        ),
        ("labels.csv", HEADER + "rp-001,scam,fake_police,test,\n" + NORMAL_ROW, "two nicknames"),
        ("labels.csv", HEADER + "rp-001,scam,fake_police,test,an\n" + NORMAL_ROW, "two nicknames"),
        (
            "labels.csv",
            HEADER + "rp-001,scam,fake_police,test,an;an\n" + NORMAL_ROW,
            "two nicknames",
        ),
        ("rp-001.txt", "caller: [urgent] Anh nghe.\ncaller: [urgency] Ngay.\n", "unknown hook"),
        ("rp-001.txt", "caller: [urgency]Anh nghe.\n", "stray bracket"),
        ("rp-001.txt", "scammer: [urgency] Anh nghe.\n", "expected 'caller: "),
        ("rp-001.txt", "caller: [urgency] ...\n", "no words"),
        ("rp-001.txt", "\n", "no phrases"),
        ("rp-001.txt", "caller: Anh nghe.\ncallee: Dạ.\n", "scam call with no hook tags"),
        ("cuts.csv", "call_id,start_s,end_s,reason\nrp-009,0,1,x\n", "unknown call 'rp-009'"),
        ("cuts.csv", "call_id,start_s,end_s,reason\nrp-001,abc,1,x\n", "bad times"),
        ("cuts.csv", "call_id,start_s,end_s,reason\nrp-001,2,1,x\n", "bad span"),
    ],
)
def test_rejects_bad_input_before_writing(src, tmp_path, name, text, message):
    (src / name).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message.replace("[", r"\[")):
        convert(src, tmp_path / "out", flat_emit)
    assert not (tmp_path / "out").exists()


def test_rejects_missing_transcript_and_duplicate_recording(src, tmp_path):
    (src / "rp-001.txt").unlink()
    recording(src / "rp-002.m4a")
    with pytest.raises(ValueError) as e:
        convert(src, tmp_path / "out", flat_emit)
    assert "rp-001: no transcript" in str(e.value)  # every problem is listed, not just the first
    assert "two recordings share an id" in str(e.value)


def test_rejects_a_transcript_that_is_not_utf8(src, tmp_path):
    (src / "rp-001.txt").write_bytes(b"caller: [urgency] Chuy\xe9n")  # ANSI, as Notepad can save
    with pytest.raises(ValueError, match="not UTF-8"):
        convert(src, tmp_path / "out", flat_emit)


def test_too_little_audio_for_the_text_names_the_call(src, tmp_path):
    (src / "rp-002.txt").write_text("caller: " + "dài " * 300 + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="rp-002: .*too few"):
        convert(src, tmp_path / "out", flat_emit)


def test_accepts_what_windows_editors_save_and_normalizes_accents(src, tmp_path):
    out = tmp_path / "out"
    decomposed = unicodedata.normalize("NFD", "caller: [urgency] Chuyển ngay.\ncallee: Dạ.\n")
    (src / "rp-001.txt").write_bytes(b"\xef\xbb\xbf" + decomposed.encode("utf-8"))
    (src / "labels.csv").write_bytes(
        b"\xef\xbb\xbf" + (HEADER + SCAM_ROW + NORMAL_ROW).replace("\n", "\r\n").encode("utf-8")
    )
    assert convert(src, out, flat_emit) == 2
    assert meta(out, "test", "rp-001")["phrases"][0]["text"] == "Chuyển ngay."
