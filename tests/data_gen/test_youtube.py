import io
import json

import numpy as np
import pytest
import soundfile as sf

from data_gen import youtube
from data_gen.check import check

pytest.importorskip("jiwer")


def clip(video, seg, text):
    return {"source": video, "audio": f"audio/{video}_seg{seg:03d}.wav", "text": text}


def test_pick_takes_consecutive_clips_and_leaves_english_out():
    rows = [clip("a", i, "MÌNH NGHĨ LÀ ĐÚNG") for i in reversed(range(30))]
    rows += [clip("a", 30, "THE BEST OF THE ĐÓ"), clip("b", 0, "THANK YOU")]
    runs = youtube.pick(rows, clips=5)
    assert list(runs) == ["a"]
    segs = [int(r["audio"][-7:-4]) for r in runs["a"]]
    assert len(segs) == 5 and segs == list(range(segs[0], segs[0] + 5))
    assert youtube.pick(rows, clips=5) == runs  # a resumed run asks for the same clips


def test_only_clips_both_models_agree_on_become_a_call(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube, "augment", lambda x, rng: (x, {}))  # no ffmpeg needed
    buf = io.BytesIO()
    sf.write(buf, 0.3 * np.sin(np.arange(32_000) / 5), 16_000, format="WAV")
    videos = {
        "talk": [clip("talk", i, t) for i, t in enumerate(["XIN CHÀO", "SAI HẾT RỒI", "TẠM BIỆT"])],
        "noise": [clip("noise", 0, "KHÔNG AI HIỂU")],
        "gone": [clip("gone", 0, "MẤT RỒI"), clip("broken", 1, "HỎNG RỒI")],
    }

    def fetch(path):
        if "gone" in path:
            raise OSError("404")
        return b"not audio" if "broken" in path else buf.getvalue()

    def hear(clips):
        return ["Xin chào.", "một câu khác", "tạm biệt"][: len(clips)]

    def emit(audio):
        return np.zeros((len(audio) // 80, 31))

    run = lambda: youtube.convert(videos, tmp_path, fetch, hear, emit)  # noqa: E731
    assert run() == pytest.approx(4.0)  # 2 clips of 2 s; nothing from the others
    (d,) = [p for p in (tmp_path / "train").iterdir() if p.is_dir()]
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    assert [p["text"] for p in meta["phrases"]] == ["xin chào", "tạm biệt"]
    assert [p["start_s"] for p in meta["phrases"]] == [0.0, 2.0]
    assert meta["label"] is None and check(tmp_path) == []
    assert run() == 0  # done calls are skipped
