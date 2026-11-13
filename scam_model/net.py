"""ScamWhisper: PhoWhisper plus a hook head, attention pools and a call memory (SPEC-model).

Stage 1 caches backbone() once and trains embed(), hook_head and call_memory() on the cache, so
those are separate methods; forward() is the same path in one call. A window's own risk (window_risk
in the API) is call_memory() from a new state, so it needs no extra head.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch
import torch.nn.functional as F
from torch import Tensor, nn
from transformers import WhisperForConditionalGeneration

from data_gen.taxonomy import HOOKS
from scam_model.windows import IGNORE

BACKBONE = "vinai/PhoWhisper-medium"
EMB_DIM = 256
SAMPLES_PER_FRAME = 320  # mel hop 160 x encoder stride 2: 50 encoder frames per second


def frame_mask(samples: Tensor, frames: int) -> Tensor:
    """(B,) audio lengths -> (B, frames), True on encoder frames that hold real audio."""
    n = (samples + SAMPLES_PER_FRAME - 1) // SAMPLES_PER_FRAME
    return torch.arange(frames, device=samples.device) < n[:, None]


class AttnPool(nn.Module):
    """Learned weighted mean over the masked steps. No steps (a window without words) -> zeros."""

    def __init__(self, dim: int):
        super().__init__()
        self.score = nn.Linear(dim, 1)

    def forward(self, x: Tensor, mask: Tensor) -> Tensor:
        hide = ~mask & mask.any(-1, keepdim=True)  # hiding every step would make softmax NaN
        w = self.score(x).squeeze(-1).masked_fill(hide, -torch.inf).softmax(-1) * mask
        return (w.unsqueeze(-1) * x).sum(1)  # (B, T, D) -> (B, D)


@dataclass
class Output:
    logits: Tensor  # (B, T_tok, vocab): next token at each position
    hook_logits: Tensor  # (B, T_tok, len(HOOKS))
    risk_logit: Tensor  # (B,): sigmoid x 100 = call risk
    state: Tensor  # (1, B, EMB_DIM): call memory after this window


class ScamWhisper(nn.Module):
    def __init__(self, whisper: WhisperForConditionalGeneration):
        super().__init__()
        d = whisper.config.d_model
        self.whisper = whisper
        self.hook_head = nn.Linear(d, len(HOOKS))
        self.enc_pool = AttnPool(d)
        self.dec_pool = AttnPool(d)
        self.proj = nn.Linear(2 * d, EMB_DIM)
        self.memory = nn.GRU(EMB_DIM, EMB_DIM, batch_first=True)
        self.risk_head = nn.Linear(EMB_DIM, 1)
        self.acoustic = True  # False: the embedding ignores the sound, words only (T26 ablation)

    def backbone(self, mel: Tensor, dec_ids: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        """(B, mels, 2 x frames), (B, T_tok) -> enc (B, frames, D), h (B, T_tok, D), logits."""
        out = self.whisper.model(input_features=mel, decoder_input_ids=dec_ids, use_cache=False)
        h = out.last_hidden_state
        return out.encoder_last_hidden_state, h, self.whisper.proj_out(h)

    def embed(self, enc: Tensor, enc_mask: Tensor, h: Tensor, tok_mask: Tensor) -> Tensor:
        a = self.enc_pool(enc, enc_mask) * self.acoustic  # real frames only, never the padding
        s = self.dec_pool(h, tok_mask)  # semantic: this window's tokens, not the prompt
        return self.proj(torch.cat([a, s], dim=-1))  # (B, EMB_DIM)

    def call_memory(self, e: Tensor, state: Tensor | None = None) -> tuple[Tensor, Tensor]:
        """(B, W, EMB_DIM) windows in call order -> risk logits (B, W), state. None = new call."""
        out, state = self.memory(e, state)
        return self.risk_head(out).squeeze(-1), state

    def forward(
        self,
        mel: Tensor,
        samples: Tensor,
        dec_ids: Tensor,
        tok_mask: Tensor,
        state: Tensor | None = None,
    ) -> Output:
        enc, h, logits = self.backbone(mel, dec_ids)
        e = self.embed(enc, frame_mask(samples, enc.shape[1]), h, tok_mask)
        risk, state = self.call_memory(e[:, None], state)
        return Output(logits, self.hook_head(h), risk[:, 0], state)


def token_loss(logits: Tensor, target: Tensor, weight: Tensor | None = None) -> Tensor:
    """Mean cross-entropy over targets != IGNORE (transcript and hook losses)."""
    if not (target != IGNORE).any():  # plain speech: cross_entropy over no targets would be NaN
        return logits.sum() * 0
    return F.cross_entropy(logits.flatten(0, 1), target.flatten(), weight, ignore_index=IGNORE)


def risk_loss(logits: Tensor, target: Tensor) -> Tensor:
    """Binary cross-entropy over targets != IGNORE, for call-memory outputs of any shape."""
    known = target != IGNORE
    if not known.any():
        return logits.sum() * 0
    return F.binary_cross_entropy_with_logits(logits[known], target[known])


def total_loss(
    out: Output,
    labels: Tensor,
    hooks: Tensor,
    risk: Tensor,
    lam: float = 0.5,
    mu: float = 1.0,
    hook_weight: Tensor | None = None,
) -> Tensor:
    """L = L_transcript + lam * L_hook + mu * L_risk (SPEC-model); unlabelled parts add nothing."""
    return (
        token_loss(out.logits, labels)
        + lam * token_loss(out.hook_logits, hooks, hook_weight)
        + mu * risk_loss(out.risk_logit, risk)
    )
