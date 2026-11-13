import numpy as np
import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

from data_gen.taxonomy import HOOKS  # noqa: E402
from scam_model.net import (  # noqa: E402
    EMB_DIM,
    AttnPool,
    ScamWhisper,
    frame_mask,
    risk_loss,
    token_loss,
    total_loss,
)
from scam_model.windows import IGNORE  # noqa: E402

VOCAB = 32


def tiny(frames=1500, d_model=16):
    """Same architecture, random weights, no download."""
    torch.manual_seed(0)
    config = transformers.WhisperConfig(
        vocab_size=VOCAB,
        num_mel_bins=80,
        d_model=d_model,
        encoder_layers=1,
        encoder_attention_heads=2,
        encoder_ffn_dim=2 * d_model,
        decoder_layers=1,
        decoder_attention_heads=2,
        decoder_ffn_dim=2 * d_model,
        max_source_positions=frames,
        max_target_positions=16,
        pad_token_id=0,
        bos_token_id=1,
        eos_token_id=2,
        decoder_start_token_id=1,
        begin_suppress_tokens=None,
        suppress_tokens=None,
    )
    return ScamWhisper(transformers.WhisperForConditionalGeneration(config))


@pytest.mark.parametrize(("seconds", "real_frames"), [(0.5, 25), (2.0, 100)])
def test_forward_at_half_and_full_window_gives_the_spec_shapes(seconds, real_frames):
    n = int(seconds * 16_000)
    audio = [np.random.default_rng(i).normal(size=n).astype(np.float32) for i in range(2)]
    mel = transformers.WhisperFeatureExtractor()(
        audio, sampling_rate=16_000, return_tensors="pt"
    ).input_features  # padded to 30 s
    assert mel.shape == (2, 80, 3000)
    samples = torch.tensor([n, n])
    dec_ids = torch.randint(3, VOCAB, (2, 5))
    tok_mask = torch.tensor([[False, False, True, True, True]] * 2)

    with torch.inference_mode():
        out = tiny()(mel, samples, dec_ids, tok_mask)

    assert out.logits.shape == (2, 5, VOCAB)
    assert out.hook_logits.shape == (2, 5, len(HOOKS))
    assert out.risk_logit.shape == (2,)
    assert out.state.shape == (1, 2, EMB_DIM)
    assert frame_mask(samples, 1500).sum(1).tolist() == [real_frames] * 2


def test_padding_frames_do_not_change_the_acoustic_pool():
    pool = AttnPool(8)
    x = torch.randn(1, 10, 8)
    mask = torch.tensor([[True] * 4 + [False] * 6])
    other = x.clone()
    other[:, 4:] = 1000.0
    assert torch.equal(pool(x, mask), pool(other, mask))
    other[:, 0] = 1000.0
    assert not torch.equal(pool(x, mask), pool(other, mask))  # real frames do count


def test_words_only_embedding_ignores_the_sound():
    net = tiny()
    h, tok_mask = torch.randn(1, 3, 16), torch.ones(1, 3, dtype=torch.bool)
    enc_mask = torch.ones(1, 10, dtype=torch.bool)
    a, b = torch.randn(1, 10, 16), torch.randn(1, 10, 16)
    assert not torch.equal(net.embed(a, enc_mask, h, tok_mask), net.embed(b, enc_mask, h, tok_mask))
    net.acoustic = False
    assert torch.equal(net.embed(a, enc_mask, h, tok_mask), net.embed(b, enc_mask, h, tok_mask))


def test_pool_over_a_window_without_words_is_zero_and_trains_without_nan():
    pool = AttnPool(8)
    x = torch.randn(2, 5, 8, requires_grad=True)
    mask = torch.tensor([[False] * 5, [True] * 5])
    y = pool(x, mask)
    assert torch.equal(y[0], torch.zeros(8))
    y.sum().backward()
    assert torch.isfinite(x.grad).all()
    assert torch.isfinite(pool.score.weight.grad).all()


def test_call_memory_one_window_at_a_time_equals_the_whole_call():
    model = tiny(frames=50).eval()
    e = torch.randn(2, 3, EMB_DIM)
    whole, _ = model.call_memory(e)
    state, steps = None, []
    for t in range(3):
        risk, state = model.call_memory(e[:, t : t + 1], state)
        steps.append(risk)
    assert torch.allclose(whole, torch.cat(steps, dim=1), atol=1e-6)
    alone, _ = model.call_memory(e[:, 2:3])
    assert not torch.allclose(alone, whole[:, 2:3], atol=1e-3)  # memory does matter


def batch(frames=50):
    torch.manual_seed(1)
    mel = torch.randn(4, 80, 2 * frames)
    samples = torch.tensor([8_000, 16_000, 16_000, 16_000])
    seq = torch.randint(3, VOCAB, (4, 7))
    dec_ids, labels = seq[:, :-1], seq[:, 1:].clone()
    labels[:, 0] = IGNORE  # the prefix isn't a target
    tok_mask = torch.tensor([[False, True, True, True, True, True]] * 4)
    hooks = torch.randint(0, len(HOOKS), (4, 6))
    hooks[:, 0] = IGNORE
    risk = torch.tensor([0.0, 1.0, 0.0, 1.0])
    return mel, samples, dec_ids, tok_mask, labels, hooks, risk


def test_tiny_model_overfits_four_windows():
    model = tiny(frames=50, d_model=32).train()
    mel, samples, dec_ids, tok_mask, labels, hooks, risk = batch()
    opt = torch.optim.Adam(model.parameters(), lr=3e-3)
    for _ in range(300):
        loss = total_loss(model(mel, samples, dec_ids, tok_mask), labels, hooks, risk)
        if loss.item() < 0.05:
            break
        opt.zero_grad()
        loss.backward()
        opt.step()
    assert loss.item() < 0.05


def test_plain_speech_contributes_only_transcript_loss():
    model = tiny(frames=50)
    mel, samples, dec_ids, tok_mask, labels, *_ = batch()
    out = model(mel, samples, dec_ids, tok_mask)
    no_hooks = torch.full(labels.shape, IGNORE)
    no_risk = torch.full((4,), float(IGNORE))

    assert token_loss(out.hook_logits, no_hooks).item() == 0  # not NaN
    assert risk_loss(out.risk_logit, no_risk).item() == 0
    loss = total_loss(out, labels, no_hooks, no_risk)
    assert loss.item() == pytest.approx(token_loss(out.logits, labels).item())
    loss.backward()
    assert model.whisper.proj_out.weight.grad.abs().sum() > 0
    assert model.hook_head.weight.grad.abs().sum() == 0
    assert model.risk_head.weight.grad.abs().sum() == 0


def test_a_plain_speech_window_in_a_mixed_batch_does_not_affect_hook_or_risk_loss():
    model = tiny(frames=50)
    mel, samples, dec_ids, tok_mask, labels, hooks, risk = batch()
    out = model(mel, samples, dec_ids, tok_mask)
    hooks[0], risk[0] = IGNORE, IGNORE
    assert risk_loss(out.risk_logit, risk).item() == pytest.approx(
        risk_loss(out.risk_logit[1:], risk[1:]).item()
    )
    assert token_loss(out.hook_logits, hooks).item() == pytest.approx(
        token_loss(out.hook_logits[1:], hooks[1:]).item()
    )


def test_hook_class_weights_are_applied():
    logits = torch.tensor([[[5.0, 0.0], [5.0, 0.0]]])
    target = torch.tensor([[0, 1]])  # the first is easy (loss ~0), the second is wrong (loss ~5)
    assert token_loss(logits, target).item() == pytest.approx(2.507, abs=1e-3)
    weighted = token_loss(logits, target, torch.tensor([1.0, 3.0]))
    assert weighted.item() == pytest.approx(3.757, abs=1e-3)
