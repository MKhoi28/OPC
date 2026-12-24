"""The trained Detector: zero-shot PhoWhisper-medium transcribes each window as in T2, and the
stage 1 heads read the decoder states of that transcript, built exactly as in training
(prompt_head(), then one word at a time). Kept out of detector.py so the stub runs without torch.
"""

from __future__ import annotations

import itertools
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from torch import Tensor
from transformers import WhisperForConditionalGeneration, WhisperProcessor
from transformers.modeling_outputs import BaseModelOutput

from data_gen.taxonomy import HOOKS
from scam_model.detector import SR, CallState, Detector, Flag, WindowResult, check_audio
from scam_model.net import SAMPLES_PER_FRAME, ScamWhisper
from scam_model.spike import MAX_NEW_TOKENS, PROMPT_WORDS, _decode_new, normalize_text
from scam_model.windows import prompt_head


def flags(words: list[str], probs: Tensor, word_of: Tensor) -> list[Flag]:
    """Runs of consecutive words with the same hook (not "none") -> Flags, in transcript order.
    probs: (tokens, hooks) hook probabilities; word_of: (tokens,) the word each token belongs to."""
    per_word = torch.zeros(len(words), len(HOOKS)).index_add_(0, word_of, probs)  # argmax = of mean
    out, i = [], 0
    for k, run in itertools.groupby(per_word.argmax(-1).tolist()):
        n = len(list(run))
        if k:  # HOOKS[0] is "none"
            toks = (word_of >= i) & (word_of < i + n)
            score = round(probs[toks, k].mean().item(), 3)
            out.append(Flag(" ".join(words[i : i + n]), HOOKS[k], score))
        i += n
    return out


def percent(logit: Tensor) -> int:
    return round(logit.sigmoid().item() * 100)


class ScamDetector(Detector):
    def __init__(self, net: ScamWhisper, proc: WhisperProcessor, device: str):
        self.net, self.proc, self.device = net, proc, device
        self.tok = proc.tokenizer
        self.tok.set_prefix_tokens(language="vi", task="transcribe", predict_timestamps=False)
        self.sot = self.tok.convert_tokens_to_ids("<|startoftranscript|>")

    @classmethod
    def load(cls, path: str, device: str = "auto") -> ScamDetector:
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        p = Path(path)
        ck = torch.load(p / "best.pt" if p.is_dir() else p, map_location="cpu")
        dtype = torch.float16 if device.startswith("cuda") else torch.float32
        tuned = (p if p.is_dir() else p.parent) / "backbone"  # a run with its own speech model
        backbone = tuned if tuned.is_dir() else ck["backbone"]
        whisper = WhisperForConditionalGeneration.from_pretrained(backbone, torch_dtype=dtype)
        net = ScamWhisper(whisper)  # the heads stay fp32, as in training
        net.acoustic = ck.get("acoustic", True)
        missing, unexpected = net.load_state_dict(ck["heads"], strict=False)
        bad = [k for k in missing if not k.startswith("whisper.")] + unexpected
        if bad:
            raise ValueError(f"{path} doesn't match the network's heads: {bad}")
        proc = WhisperProcessor.from_pretrained(backbone)
        return cls(net.to(device).eval(), proc, device)

    def transcribe(self, enc: Tensor, prev: tuple[str, ...]) -> list[str]:
        """T2's decoding (greedy, last 40 words as prompt) from the encoder output analyze() already
        has, so the encoder runs once per window."""
        prompt = self.tok.get_prompt_ids(" ".join(prev)) if prev else None
        out = self.net.whisper.generate(
            encoder_outputs=BaseModelOutput(last_hidden_state=enc),
            prompt_ids=None if prompt is None else torch.tensor(prompt, device=self.device),
            language="vi",
            task="transcribe",
            max_new_tokens=MAX_NEW_TOKENS,
        )
        words = normalize_text(_decode_new(self.tok, out[0], self.sot)).split()
        return [w for w in words if w != "unk"]  # PhoWhisper's <unk>: not a Vietnamese word

    @torch.inference_mode()
    def analyze(self, audio: np.ndarray, state: CallState) -> tuple[WindowResult, CallState]:
        check_audio(audio)
        whisper, dev = self.net.whisper, self.device
        mel = self.proc.feature_extractor(audio, sampling_rate=SR, return_tensors="pt")
        enc = whisper.model.encoder(mel.input_features.to(dev, whisper.dtype)).last_hidden_state
        words = self.transcribe(enc, state.words)
        head = prompt_head(list(state.words), self.tok)
        ids = [self.tok.encode(" " + w, add_special_tokens=False) for w in words]
        dec = torch.tensor([head + [t for x in ids for t in x]], device=dev)
        h = whisper.model.decoder(input_ids=dec, encoder_hidden_states=enc, use_cache=False)
        h = h.last_hidden_state[:, len(head) :].float()  # (1, own tokens, D): not the prompt
        real = enc[:, : -(-len(audio) // SAMPLES_PER_FRAME)].float()  # never the 30 s padding
        e = self.net.embed(
            real,
            torch.ones(real.shape[:2], dtype=torch.bool, device=dev),
            h,
            torch.ones(h.shape[:2], dtype=torch.bool, device=dev),
        )[:, None]  # (1, 1, EMB_DIM)
        alone, _ = self.net.call_memory(e)  # window_risk: this window's evidence on its own
        risk, memory = self.net.call_memory(e, state.memory)
        lengths = torch.tensor([len(x) for x in ids], dtype=torch.long)
        word_of = torch.arange(len(ids)).repeat_interleave(lengths)
        end = state.samples + len(audio)
        result = WindowResult(
            index=state.index,
            start_s=state.samples / SR,
            end_s=end / SR,
            transcript=" ".join(words),
            window_risk=percent(alone),
            call_risk=percent(risk),
            flags=flags(words, self.net.hook_head(h[0]).softmax(-1).cpu(), word_of),
        )
        prompt = (*state.words, *words)[-PROMPT_WORDS:]
        new = replace(state, index=state.index + 1, samples=end, words=prompt, memory=memory)
        return result, new
