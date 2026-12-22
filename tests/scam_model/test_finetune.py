import json
import random
import re
import zlib
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")
pytest.importorskip("peft")

from scam_model import finetune  # noqa: E402
from scam_model.train import is_val  # noqa: E402
from scam_model.windows import IGNORE, Window, train_calls  # noqa: E402

VOCAB, D = 64, 16


def whisper():
    torch.manual_seed(1)
    return transformers.WhisperForConditionalGeneration(
        transformers.WhisperConfig(
            vocab_size=VOCAB, num_mel_bins=80, d_model=D, encoder_layers=6, decoder_layers=2,
            encoder_attention_heads=2, decoder_attention_heads=2, encoder_ffn_dim=2 * D,
            decoder_ffn_dim=2 * D, max_source_positions=1500, max_target_positions=128,
            pad_token_id=0, bos_token_id=1, eos_token_id=2, decoder_start_token_id=1,
            begin_suppress_tokens=None, suppress_tokens=None,
            init_std=0.3,  # the default 0.02 leaves a tiny random model no range in its logits
        )
    )  # fmt: skip


class FakeTok:
    """The WhisperTokenizer calls example() uses; one token per word."""

    prefix_tokens = (3, 4)
    eos_token_id = 2

    def encode(self, text, add_special_tokens):
        return [5 + zlib.crc32(w.encode()) % (VOCAB - 5) for w in text.split()]

    def get_prompt_ids(self, text):
        return np.array([1, *self.encode(text, False)])


PROC = SimpleNamespace(
    feature_extractor=transformers.WhisperFeatureExtractor(),
    tokenizer=FakeTok(),
)


def calls(root, names, seconds=7.0):
    """One short call per (name, source), read back the way main() does."""
    for name, source in names:
        d = root / "train" / name
        d.mkdir(parents=True)
        words = [{"w": f"w{i}", "start_s": 0.3 * i, "end_s": 0.3 * i + 0.2}
                 for i in range(int(seconds / 0.3))]  # fmt: skip
        meta = {"label": None, "source": source, "phrases": [{"hook": None, "words": words}]}
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        audio = np.random.default_rng(len(name)).normal(0, 0.1, int(seconds * 16_000))
        sf.write(d / "audio.wav", audio, 16_000, subtype="PCM_16")
    return train_calls([root])


TRAIN = [(i, "synthetic") for i in ("syn-000001", "syn-000002", "syn-000003") if not is_val(i)]


def test_loss_falls_and_only_lora_weights_train(tmp_path):
    base = whisper()
    before = {k: v.clone() for k, v in base.state_dict().items()}
    model = finetune.add_lora(base)
    names = [n for n, p in model.named_parameters() if p.requires_grad]
    assert names and all("lora_" in n for n in names)
    layers = {re.search(r"(en|de)coder\.layers\.\d", n)[0] for n in names}
    top = {f"encoder.layers.{i}" for i in (2, 3, 4, 5)}  # of 6
    assert layers == top | {"decoder.layers.0", "decoder.layers.1"}

    real, synthetic = finetune.windows(calls(tmp_path, TRAIN), random.Random(0))
    batch = finetune.collate(synthetic[:4], PROC.feature_extractor, PROC.tokenizer)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-2)
    losses = []
    for _ in range(30):
        loss = finetune.loss_on(model, batch, "cpu")
        opt.zero_grad()
        loss.backward()
        opt.step()
        losses.append(loss.item())
    assert losses[-1] < 0.8 * losses[0]
    after = {k.replace(".base_layer", ""): v for k, v in base.state_dict().items()}
    assert all(torch.equal(v, after[k]) for k, v in before.items())


def test_a_stopped_run_resumes_to_the_same_weights(tmp_path, monkeypatch):
    data = calls(tmp_path / "data", TRAIN)
    run = lambda out: finetune.fit(whisper(), PROC, data, out, 4, 1e9, "cpu", every=2, batch=2)  # noqa: E731
    run(tmp_path / "straight")

    save, rounds = finetune.lora_state, []

    def stop_in_round_two(model):
        rounds.append(1)
        if len(rounds) == 2:
            raise KeyboardInterrupt
        return save(model)

    monkeypatch.setattr(finetune, "lora_state", stop_in_round_two)
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path / "resumed")
    monkeypatch.undo()
    run(tmp_path / "resumed")

    a, b = (torch.load(tmp_path / d / "last.pt", weights_only=False)
            for d in ("straight", "resumed"))  # fmt: skip
    assert a["step"] == b["step"] == 4
    assert all(torch.equal(a["lora"][k], b["lora"][k]) for k in a["lora"])
    log = (tmp_path / "resumed" / "log.csv").read_text().splitlines()
    assert [r.split(",")[0] for r in log] == ["step", "0", "2", "4"]


def test_the_exported_model_gives_the_lora_models_logits(tmp_path):
    model = finetune.add_lora(whisper())
    with torch.no_grad():
        for n, p in model.named_parameters():
            if "lora_B" in n:
                p.normal_(0, 0.05)  # zero at the start: the export would match without merging
    torch.save({"lora": finetune.lora_state(model)}, tmp_path / "best.pt")
    (tmp_path / "vocab.json").write_text("{}")
    finetune.export(whisper(), [tmp_path / "vocab.json"], tmp_path)
    assert (tmp_path / "backbone" / "vocab.json").exists()

    load = transformers.WhisperForConditionalGeneration.from_pretrained
    merged = load(tmp_path / "backbone", torch_dtype=torch.float32).eval()
    mel, ids = torch.randn(1, 80, 3000), torch.tensor([[1, 3, 4, 9, 12]])
    with torch.no_grad():
        want = model.eval()(input_features=mel, decoder_input_ids=ids).logits
        untuned = whisper().eval()(input_features=mel, decoder_input_ids=ids).logits
        got = merged(input_features=mel, decoder_input_ids=ids).logits
    assert torch.allclose(got, want, atol=5e-3)  # stored in fp16
    assert not torch.allclose(untuned, want, atol=5e-3)


def test_labels_cover_only_the_windows_own_words(tmp_path):
    (call,) = calls(tmp_path, TRAIN[:1])
    _, synthetic = finetune.windows([call], random.Random(0))
    _, ids, labels = finetune.collate(synthetic[:3], PROC.feature_extractor, PROC.tokenizer)
    for (_, ws, k), row in zip(synthetic[:3], labels, strict=True):
        want = PROC.tokenizer.encode(" ".join(ws[k].words) + ".", False)
        assert row[row != IGNORE].tolist() == [*want, FakeTok.eos_token_id]
    assert ids.shape == labels.shape


@pytest.mark.live
def test_labels_are_what_the_untuned_model_writes():
    """With the real PhoWhisper (cached): targets in another format cost it a loss near 2."""
    from scam_model.net import BACKBONE

    proc = transformers.WhisperProcessor.from_pretrained(BACKBONE)
    tok = proc.tokenizer
    tok.set_prefix_tokens(language="vi", task="transcribe", predict_timestamps=False)
    words = "xin chào anh em gọi từ ngân hàng".split()
    ws = [Window(0, 2, words[:4], [None] * 4, 0.0), Window(2, 4, words[4:], [None] * 4, 0.0)]
    ids, labels = finetune.example(ws, 1, tok)
    assert tok.decode([i for i in labels if i != IGNORE]) == "gọi từ ngân hàng.<|endoftext|>"
    assert tok.decode(ids).startswith("<|startofprev|> xin chào anh em<|startoftranscript|>")
    assert ids[-1] == labels[-2]  # shifted by one


def test_real_speech_share_and_the_held_out_clip(tmp_path):
    data = calls(tmp_path, [*TRAIN, ("vietmed-VietMed_009", "public:vietmed")])
    audio, ref = finetune.val_clip(data)
    assert len(audio) == 7 * 16_000 and ref.split()[:2] == ["w0", "w1"]
    assert finetune.val_clip([c for c in data if c.meta["source"] == "synthetic"]) is None

    real, synthetic = finetune.windows(data, random.Random(0))
    drawn = finetune.draw(real, synthetic, 2000, random.Random(0))
    share = sum(c.meta["source"] != "synthetic" for c, _, _ in drawn) / 2000
    assert abs(share - finetune.REAL_SHARE) < 0.05
    only_real = finetune.draw(real, [], 5, random.Random(0))
    assert len(only_real) == 5
