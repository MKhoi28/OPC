import io
import json

import numpy as np
import pytest
import soundfile as sf

from data_gen.check import check
from data_gen.public import SOURCE, convert

pd = pytest.importorskip("pandas")


def wav(seconds: float, sr: int = 8_000) -> bytes:
    """VietMed's format: 8 kHz mono."""
    buf = io.BytesIO()
    sf.write(buf, 0.3 * np.sin(np.arange(int(seconds * sr)) / 5), sr, format="WAV")
    return buf.getvalue()


def flat_emit(audio):
    return np.zeros((len(audio) // 80, 31))  # an aligner that hears nothing in particular


ROWS = [  # audio_name, rec_condition, file name (start_end), audio, text, speaker
    ("rec1", "Tel", "10.0000_12.0000.wav", wav(2.0), "Thứ hai.", "rec1_b"),
    ("rec1", "Tel", "0.0000_1.0000.wav", wav(1.0), "Thứ NHẤT", "rec1_a"),
    ("rec1", "Tel", "5.0000_6.0000.wav", wav(1.0), "  ", "rec1_a"),
    ("rec1", "Tel", "7.0000_8.0000.wav", b"not audio", "hỏng", "rec1_a"),
    ("rec1", "Tel", "20.0000_21.0000.wav", wav(1.0), "dài " * 80, "rec1_a"),  # 240 letters, 1 s
    ("rec2", "News", "0.0000_3.0000.wav", wav(3.0), "bỏ qua", "rec2_a"),
]


def parquet(tmp_path) -> list:
    df = pd.DataFrame(
        {
            "audio_name": [r[0] for r in ROWS],
            "rec_condition": [r[1] for r in ROWS],
            "audio": [{"bytes": r[3], "path": r[2]} for r in ROWS],
            "text": [r[4] for r in ROWS],
            "speaker_name": [r[5] for r in ROWS],
        }
    )
    df.to_parquet(tmp_path / "test.parquet")
    return [tmp_path / "test.parquet"]


def test_converts_recordings_in_time_order_and_skips_bad_utterances(tmp_path, capsys):
    out = tmp_path / "real"
    assert convert(parquet(tmp_path), "test", out, flat_emit, condition="Tel") == (1, 3)
    log = capsys.readouterr().out
    assert "no transcript" in log and "unreadable audio" in log and "too few" in log

    d = out / "test" / "vietmed-rec1"
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    assert (meta["label"], meta["pattern"], meta["source"]) == (None, None, SOURCE)
    assert [p["text"] for p in meta["phrases"]] == ["Thứ NHẤT", "Thứ hai."]
    assert [(p["start_s"], p["end_s"]) for p in meta["phrases"]] == [(0.0, 1.0), (1.0, 3.0)]
    assert meta["voices"] == {"rec1_a": "rec1_a", "rec1_b": "rec1_b"}
    info = sf.info(str(d / "audio.wav"))
    assert (info.samplerate, info.frames, info.subtype) == (16_000, 48_000, "PCM_16")
    assert not (out / "test" / "vietmed-rec2").exists()  # not Tel

    assert check(out) == []  # the converter's output passes the dataset check
    assert convert(parquet(tmp_path), "test", out, flat_emit, condition="Tel") == (0, 0)  # resumes
