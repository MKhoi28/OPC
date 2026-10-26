import io
import unicodedata

import numpy as np
import pytest

from scam_model.spike import load_vietmed, merge_overlap, normalize_text, set_encoder_seconds


def test_normalize_text_handles_decomposed_diacritics_case_and_punctuation():
    nfd = unicodedata.normalize("NFD", "Chuyển tiền, NGAY! (gấp)")
    assert normalize_text(nfd) == "chuyển tiền ngay gấp"


def test_merge_overlap_drops_repeated_head():
    assert merge_overlap(["a", "b", "c"], ["b", "c", "d"]) == ["d"]
    assert merge_overlap(["a", "b"], ["x", "y"]) == ["x", "y"]
    assert merge_overlap([], ["x"]) == ["x"]
    assert merge_overlap(["c"], ["c", "c", "d"]) == ["c", "d"]


def test_set_encoder_seconds_accepts_short_input_and_restores_30s():
    torch = pytest.importorskip("torch")
    tf = pytest.importorskip("transformers")
    cfg = tf.WhisperConfig(
        vocab_size=100,
        d_model=16,
        encoder_layers=1,
        decoder_layers=1,
        encoder_attention_heads=2,
        decoder_attention_heads=2,
        encoder_ffn_dim=32,
        decoder_ffn_dim=32,
        max_target_positions=32,
        pad_token_id=0,
        bos_token_id=1,
        eos_token_id=2,
        decoder_start_token_id=3,
    )
    model = tf.WhisperForConditionalGeneration(cfg).eval()
    full = model.get_encoder().embed_positions.weight.detach().clone()

    set_encoder_seconds(model, 2.5, full)
    out = model.get_encoder()(torch.zeros(1, 80, 250)).last_hidden_state
    assert out.shape == (1, 125, 16)
    assert torch.equal(model.get_encoder().embed_positions.weight, full[:125])

    set_encoder_seconds(model, 30.0, full)
    assert model.get_encoder()(torch.zeros(1, 80, 3000)).last_hidden_state.shape[1] == 1500


def _wav(seconds: float, sr: int = 8000) -> bytes:
    sf = pytest.importorskip("soundfile")
    buf = io.BytesIO()
    sf.write(buf, np.zeros(int(seconds * sr), dtype=np.float32), sr, format="WAV")
    return buf.getvalue()


def test_load_vietmed_orders_by_start_filters_condition_and_resamples(tmp_path):
    pd = pytest.importorskip("pandas")
    rows = [
        ("rec1", "Tel", "10.0000_12.0000.wav", 2.0, "Thứ hai."),
        ("rec1", "Tel", "0.0000_1.0000.wav", 1.0, "Thứ NHẤT"),
        ("rec2", "News", "0.0000_3.0000.wav", 3.0, "bỏ qua"),
    ]
    df = pd.DataFrame(
        {
            "audio_name": [r[0] for r in rows],
            "rec_condition": [r[1] for r in rows],
            "audio": [{"bytes": _wav(r[3]), "path": r[2]} for r in rows],
            "text": [r[4] for r in rows],
        }
    )
    path = tmp_path / "test.parquet"
    df.to_parquet(path)

    [stream] = load_vietmed(path, "Tel", minutes=10)
    assert stream.reference == "thứ nhất thứ hai"
    assert len(stream.audio) == 3 * 16_000
    assert [len(s) for s in stream.segments] == [16_000, 32_000]
