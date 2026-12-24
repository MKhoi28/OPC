import json
import random
import zlib

import numpy as np
import pytest
import soundfile as sf

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

from data_gen.taxonomy import HOOKS  # noqa: E402
from scam_model.infer import ScamDetector  # noqa: E402
from scam_model.net import BACKBONE, ScamWhisper, frame_mask  # noqa: E402
from scam_model.train import (  # noqa: E402
    cache_call,
    cache_dir,
    fit,
    forward,
    heads,
    is_val,
    macro_f1,
)
from scam_model.windows import Call, cut, targets  # noqa: E402

VOCAB = 64
D = 16


def config():
    return transformers.WhisperConfig(
        vocab_size=VOCAB,
        num_mel_bins=80,
        d_model=D,
        encoder_layers=1,
        encoder_attention_heads=2,
        encoder_ffn_dim=2 * D,
        decoder_layers=1,
        decoder_attention_heads=2,
        decoder_ffn_dim=2 * D,
        max_source_positions=1500,
        max_target_positions=128,  # room for a 40-word prompt
        pad_token_id=0,
        bos_token_id=1,
        eos_token_id=2,
        decoder_start_token_id=1,
        begin_suppress_tokens=None,
        suppress_tokens=None,
    )


class FakeTok:
    """The WhisperTokenizer calls targets() uses; one token per word."""

    prefix_tokens = (3, 4)
    eos_token_id = 2

    def encode(self, text, add_special_tokens):
        return [5 + zlib.crc32(text.encode()) % (VOCAB - 5)]

    def get_prompt_ids(self, text):
        return np.array([1, *(self.encode(" " + w, False)[0] for w in text.split())])


def fake_call(tmp_path, seconds=7.0):
    words = [
        {"w": f"w{i}", "start_s": 0.3 * i + 0.1, "end_s": 0.3 * i + 0.3}
        for i in range(int(seconds / 0.3) - 1)
    ]
    meta = {
        "label": "scam",
        "source": "synthetic",
        "phrases": [
            {"hook": "none", "words": words[:8]},
            {"hook": "urgency", "words": words[8:]},
        ],
    }
    d = tmp_path / "syn-000001"
    d.mkdir()
    audio = np.random.default_rng(0).normal(0, 0.1, int(seconds * 16_000)).astype(np.float32)
    sf.write(d / "audio.wav", audio, 16_000, subtype="PCM_16")
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return Call(d, meta, seconds)


def test_heads_on_the_cache_match_the_live_network(tmp_path):
    torch.manual_seed(0)
    net = ScamWhisper(transformers.WhisperForConditionalGeneration(config())).eval()
    fe, tok, call = transformers.WhisperFeatureExtractor(), FakeTok(), fake_call(tmp_path)
    cached = cache_call(net, fe, tok, call, batch=2)  # batches of 2: padding must not leak
    with torch.no_grad():
        risk, risk_t, hook, _ = forward(net, [cached], "cpu")

    x, _ = sf.read(call.dir / "audio.wav", dtype="float32")
    ws = cut(call.meta, len(x) / 16_000, offset_s=random.Random(call.dir.name).uniform(0, 1))
    assert len(ws) == len(cached["enc"]) == risk.shape[1] >= 3
    assert risk_t[0].tolist() == [w.risk for w in ws]
    state = None
    for k, w in enumerate(ws):
        a = x[round(w.start_s * 16_000) : round(w.end_s * 16_000)]
        t = targets(ws, k, tok)
        mel = fe(a, sampling_rate=16_000, return_tensors="pt").input_features
        own = torch.tensor([t["tok_mask"]])
        with torch.no_grad():
            out = net(mel, torch.tensor([len(a)]), torch.tensor([t["dec_ids"]]), own, state)
        state = out.state
        n = own.sum().item()
        assert cached["enc"][k].shape[0] == frame_mask(torch.tensor([len(a)]), 1500).sum()
        assert torch.allclose(out.risk_logit[0], risk[0, k], atol=2e-2)  # fp16 cache
        assert torch.allclose(out.hook_logits[0][own[0]], hook[k, :n], atol=2e-2)


def fake_cache(d, n_calls=8):
    """Cached calls with random features; at least one of them is a val call."""
    g = torch.Generator().manual_seed(0)
    ids = [f"syn-{i:06d}" for i in range(200)]
    ids = [i for i in ids if not is_val(i)][: n_calls - 2] + [i for i in ids if is_val(i)][:2]
    d.mkdir()
    for i, cid in enumerate(ids):
        w = 4 + i % 3
        toks = [int(torch.randint(0, 6, (1,), generator=g)) for _ in range(w)]
        torch.save(
            {
                "call_id": cid,
                "source": "synthetic",
                "label": "scam" if i % 2 else "normal",
                "duration_s": 2.0 * w,
                "enc": [torch.randn(25 + 25 * (k % 4), D, generator=g).half() for k in range(w)],
                "h": [torch.randn(n, D, generator=g).half() for n in toks],
                "hooks": [torch.randint(0, len(HOOKS), (n,), generator=g) for n in toks],
                "risk": torch.tensor([float(i % 2 and k >= 2) for k in range(w)]),
            },
            d / f"{cid}.pt",
        )


def test_resume_continues_from_the_same_step(tmp_path):
    fake_cache(tmp_path / "cache")
    fit(tmp_path / "cache", tmp_path / "straight", config(), 4, 2, "cpu")
    fit(tmp_path / "cache", tmp_path / "resumed", config(), 2, 2, "cpu")  # stopped at step 2
    fit(tmp_path / "cache", tmp_path / "resumed", config(), 4, 2, "cpu")

    a = torch.load(tmp_path / "straight" / "last.pt", weights_only=False)
    b = torch.load(tmp_path / "resumed" / "last.pt", weights_only=False)
    assert a["step"] == b["step"] == 4
    assert all(torch.equal(a["heads"][k], b["heads"][k]) for k in a["heads"])
    log = (tmp_path / "resumed" / "log.csv").read_text().splitlines()
    assert [r.split(",")[0] for r in log] == ["step", "2", "4"]
    best = torch.load(tmp_path / "straight" / "best.pt", weights_only=False)
    assert set(best["heads"]) == set(a["heads"])
    assert not any(k.startswith("whisper.") for k in best["heads"])
    # the saved heads load into a full network
    ScamWhisper(transformers.WhisperForConditionalGeneration(config())).load_state_dict(
        best["heads"], strict=False
    )


def test_words_only_run_saves_the_switch_and_logs_real_voice_alarms(tmp_path):
    fake_cache(tmp_path / "cache")
    p = next(p for p in sorted((tmp_path / "cache").glob("*.pt")) if is_val(p.stem))
    c = torch.load(p)  # make it a VietMed val call: normal throughout (call_label)
    torch.save({**c, "source": "public:vietmed", "label": "normal", "risk": c["risk"] * 0}, p)
    fit(tmp_path / "cache", tmp_path / "run", config(), 2, 2, "cpu", acoustic=False)

    best = torch.load(tmp_path / "run" / "best.pt", weights_only=False)
    assert best["acoustic"] is False
    assert 0 <= best["real_alarm_windows"] <= 1  # not nan: the real call is counted
    header = (tmp_path / "run" / "log.csv").read_text().splitlines()[0]
    assert header.endswith(",false_alarms,real_alarm_windows")


def test_only_the_named_calls_train(tmp_path, capsys):
    fake_cache(tmp_path / "cache")
    names = {p.stem for p in (tmp_path / "cache").glob("*.pt")}
    left_over = next(n for n in sorted(names) if not is_val(n))
    fit(tmp_path / "cache", tmp_path / "run", config(), 1, 1, "cpu", names=names - {left_over})
    assert "5 train calls, 2 val calls" in capsys.readouterr().out  # 6 are cached


def test_each_speech_model_has_its_own_cache(tmp_path):
    assert cache_dir(tmp_path, BACKBONE) == tmp_path  # caches made before stay valid
    assert cache_dir(tmp_path, "runs/asr1/backbone") == tmp_path / "asr1"
    assert cache_dir(tmp_path, "/kaggle/input/x/asr2/backbone/") == tmp_path / "asr2"


def test_a_run_with_its_own_speech_model_loads_it(tmp_path, monkeypatch):
    fake_cache(tmp_path / "cache")
    run = tmp_path / "run"
    fit(tmp_path / "cache", run, config(), 1, 1, "cpu", backbone="somewhere/asr1/backbone")
    assert torch.load(run / "best.pt")["backbone"] == "somewhere/asr1/backbone"
    asked = []

    def load(path, **kwargs):
        asked.append(str(path))
        return transformers.WhisperForConditionalGeneration(config())

    monkeypatch.setattr("scam_model.infer.WhisperForConditionalGeneration.from_pretrained", load)
    monkeypatch.setattr("scam_model.infer.WhisperProcessor.from_pretrained", lambda p: None)
    monkeypatch.setattr(ScamDetector, "__init__", lambda self, net, proc, device: None)
    ScamDetector.load(str(run), "cpu")
    (run / "backbone").mkdir()
    ScamDetector.load(str(run), "cpu")
    ScamDetector.load(str(run / "best.pt"), "cpu")  # serve.sh passes the file
    assert asked == ["somewhere/asr1/backbone", str(run / "backbone"), str(run / "backbone")]


def test_weightless_backbone_keeps_real_heads():
    net = heads(config())
    assert next(net.whisper.parameters()).is_meta
    assert not any(p.is_meta for n, p in net.named_parameters() if not n.startswith("whisper."))


def test_val_split_is_fixed_by_the_call_id():
    ids = [f"syn-{i:06d}" for i in range(1000)]
    share = sum(map(is_val, ids)) / len(ids)
    assert 0.12 < share < 0.18
    assert [is_val(i) for i in ids] == [is_val(i) for i in ids]


def test_macro_f1_on_known_answers():
    # class 0: precision 1/2, recall 1/1 -> 2/3; class 1: precision 2/2, recall 2/3 -> 0.8
    assert macro_f1(torch.tensor([0, 0, 1, 1]), torch.tensor([0, 1, 1, 1])) == pytest.approx(
        (2 / 3 + 0.8) / 2
    )
