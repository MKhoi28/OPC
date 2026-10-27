"""Script generation (SPEC-data-gen.md): an LLM writes Vietnamese call scripts, validated here.

python -m data_gen.scripts --n 20 --out data/scripts      # later --n 1000, same --out: it resumes
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from data_gen.taxonomy import HARD_NEGATIVE_PATTERNS, HOOKS, NORMAL_PATTERNS, SCAM_PATTERNS

PROMPT_VERSION = "v3"
STYLE_URL = (
    "https://huggingface.co/datasets/vietkemmai/Data_voice_AI_human_scam/resolve/main/"
    "scamtext_dataset.txt"
)
STYLE_PATH = Path("data/scamtext_dataset.txt")
N_STYLE_EXAMPLES = 20
MAX_ATTEMPTS = 3
SPEAKERS = ("caller", "callee")
# 9–16 digits, allowing the space/dot/dash grouping people use when reading numbers out
REAL_NUMBER = re.compile(r"\d(?:[ .\-]?\d){8,15}")
MAX_WORDS = 12  # Vietnamese words are syllables: 12 ≈ 2–2.4 s spoken
# Structured output: the API enforces fields and enums, so the LLM can't drop "hook"
SCHEMA = {
    "type": "object",
    "properties": {
        "phrases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string", "enum": list(SPEAKERS)},
                    "text": {"type": "string"},
                    "hook": {"type": "string", "enum": list(HOOKS)},
                },
                "required": ["speaker", "text", "hook"],
            },
        }
    },
    "required": ["phrases"],
}
CLAUSE_END = re.compile(r"(?<=[.!?…,;:])\s+")

PATTERN_DESC = {
    "fake_police": "caller poses as police/procuracy, says the callee is linked to a crime case",
    "fake_bank": "caller poses as bank staff, says the account is locked or needs verification",
    "fake_delivery_fee": "caller poses as a courier, asks for a fee or a code before delivery",
    "prize_lottery": "caller says the callee won a prize and must pay tax/fees or give details",
    "relative_emergency": "caller says a relative is in hospital or trouble and needs money now",
    "fake_telco": "caller poses as the mobile network, says the SIM will be locked",
    "investment_job": "caller offers easy online tasks or investment with high returns",
    "bank_reminder": "real bank staff reminds about a loan or card payment due date",
    "delivery": "real delivery driver arranges where and when to hand over a parcel",
    "family": "a family member chats and asks to borrow or send money",
    "customer_service": "real customer service follows up on an order or complaint",
    "friend_chat": "friends chat about plans, food, or daily life",
    "work_call": "colleagues discuss a task, meeting, or deadline",
}

HOOK_DESC = {
    "none": "no manipulation",
    "authority_impersonation": "claims to be police, bank, telco, or another authority",
    "urgency": "pressure to act right now",
    "fear_of_loss": "threat of a locked account, arrest, lost money",
    "credential_request": "asks for OTP, password, PIN, ID photo, card details",
    "money_transfer": "asks to transfer or pay money",
    "secrecy": "asks the callee not to tell anyone or hang up",
    "reward_lure": "prize, refund, gift, or easy profit",
}


@dataclass
class Phrase:
    speaker: str  # caller | callee
    text: str
    hook: str  # taxonomy value


@dataclass
class Script:
    call_id: str
    label: str
    pattern: str
    phrases: list[Phrase]
    gen: dict  # generator model + prompt version (SPEC-data-gen boundaries)


def plan(n: int) -> list[tuple[str, str]]:
    """Scam and normal alternate, so plan(k) == plan(n)[:k]: a run stopped early is still
    balanced, and a bigger --n resumes the same ids. Normal patterns cycle hard negatives first,
    so they stay ≥ 30%."""
    normal = [
        *HARD_NEGATIVE_PATTERNS,
        *(p for p in NORMAL_PATTERNS if p not in HARD_NEGATIVE_PATTERNS),
    ]
    return [
        ("scam", SCAM_PATTERNS[i // 2 % len(SCAM_PATTERNS)])
        if i % 2 == 0
        else ("normal", normal[i // 2 % len(normal)])
        for i in range(n)
    ]


def load_style_examples(path: Path = STYLE_PATH) -> list[str]:
    """vietkemmai lines in fastText format: `__label__scam text`."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(STYLE_URL, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    return [ln.replace("__label__", "", 1) for ln in lines if ln.startswith("__label__")]


def build_prompt(label: str, pattern: str, examples: list[str]) -> str:
    if label == "scam":
        task = (
            "Write a SCAM call. The caller is the scammer. Use at least 3 phrases with a "
            "manipulation hook, spread over the call, and let the callee react realistically "
            "(hesitate, ask questions, partly comply)."
        )
    else:
        task = 'Write a NORMAL, legitimate call. Every phrase has hook "none".'
        if pattern in HARD_NEGATIVE_PATTERNS:
            task += (
                " It is a hard negative: it may mention banks, money, parcels or payments, but "
                "never asks for OTP, passwords, or transfers to strangers."
            )
    hooks = "\n".join(f"- {h}: {d}" for h, d in HOOK_DESC.items())
    style = "\n".join(f"- {e}" for e in examples)
    return f"""You write Vietnamese phone-call scripts for anti-fraud training data. A model
trained on them warns people during real calls, so scam calls must be realistic.

{task}
Pattern: {pattern}: {PATTERN_DESC[pattern]}.

Rules:
- 30 to 50 phrases. Each phrase is SHORT: at most 9 words (about 2 seconds spoken). Split a
  longer sentence into several phrases by the same speaker.
- Standard Vietnamese spelling with full diacritics, even where the chat examples have none.
- Speakers alternate naturally between "caller" and "callee"; one speaker may say several
  phrases in a row.
- Spoken, everyday Vietnamese with fillers (alo, dạ, ừ, à). The text is read aloud by TTS, so
  write words out in full: no chat abbreviations (write "tài khoản ngân hàng", not "tk nh"),
  no emoji, no slashes (pick "anh" or "chị", never "anh/chị").
- Invented names and organisations only. Never write a real-looking phone, card, ID, or account
  number; write fake ones like "không một hai ba xxx xxx".
- hook is one of:
{hooks}

Real chat messages, labelled scam or normal, to copy tone and wording from:
{style}

Return only JSON: {{"phrases": [{{"speaker": "caller", "text": "...", "hook": "none"}}]}}"""


def parse_script(raw: str, call_id: str, label: str, pattern: str, gen: dict) -> Script:
    """Raise ValueError on malformed LLM output; content rules are validate_script's job."""
    try:
        data = json.loads(raw)
        phrases = [
            Phrase(p["speaker"], text, p["hook"])
            for p in data["phrases"]
            for text in split_long(p["text"].strip())
        ]
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"malformed script: {e!r}") from e
    return Script(call_id, label, pattern, phrases, gen)


def split_long(text: str) -> list[str]:
    """Split a phrase over MAX_WORDS at punctuation, packing clauses greedily up to MAX_WORDS.

    The LLM doesn't count words reliably; a piece with no punctuation to split at stays long and
    validate_script rejects it.
    """
    if len(text.split()) <= MAX_WORDS:
        return [text]
    chunks: list[str] = []
    for clause in CLAUSE_END.split(text):
        if chunks and len(chunks[-1].split()) + len(clause.split()) <= MAX_WORDS:
            chunks[-1] += " " + clause
        else:
            chunks.append(clause)
    return chunks


def validate_script(s: Script) -> list[str]:
    """Return a list of problems; empty means the script is usable."""
    problems = []
    if not 20 <= len(s.phrases) <= 80:
        problems.append(f"{len(s.phrases)} phrases")
    hooks = [p.hook for p in s.phrases]
    if s.label == "scam" and sum(h != "none" for h in hooks) < 2:
        problems.append("scam with < 2 hooks")
    if s.label == "normal" and any(h != "none" for h in hooks):
        problems.append("normal with hooks")
    # unaccented Vietnamese ("he thong") is unreadable for TTS; almost every real phrase has a mark
    if sum(any(ord(c) > 127 for c in p.text) for p in s.phrases) < len(s.phrases) / 2:
        problems.append("missing diacritics")
    for p in s.phrases:
        if p.hook not in HOOKS:
            problems.append(f"unknown hook: {p.hook}")
        if p.speaker not in SPEAKERS:
            problems.append(f"unknown speaker: {p.speaker}")
        if not p.text:
            problems.append("empty phrase")
        if len(p.text.split()) > MAX_WORDS:
            problems.append(f"long phrase: {p.text[:30]}")
        if REAL_NUMBER.search(p.text):
            problems.append(f"real-looking number: {p.text[:30]}")
    return problems


def _load_dotenv(path: Path = Path(".env")) -> None:
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#") and value.strip():
                os.environ.setdefault(key.strip(), value.strip())


def _gemini():
    from google import genai
    from google.genai import types

    # timeout is in ms; without it a stalled request hangs the run silently. Retries back off
    # 10 → 120 s (~4.5 min total) on 408/429/5xx; a daily-quota 429 still fails after that.
    http = types.HttpOptions(
        timeout=180_000,
        retry_options=types.HttpRetryOptions(attempts=6, initial_delay=10, max_delay=120),
    )
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=http)
    model = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
    config = types.GenerateContentConfig(
        response_mime_type="application/json", response_json_schema=SCHEMA, temperature=1.0
    )

    def complete(prompt: str) -> str | None:
        """None means the model refused or was blocked."""
        return client.models.generate_content(model=model, contents=prompt, config=config).text

    return complete, model


def generate(
    n: int,
    out: Path,
    complete: Callable[[str], str | None],
    examples: list[str],
    gen: dict,
    rng: random.Random,
) -> tuple[int, int]:
    """Write one valid script per plan(n) entry to out/, retrying invalid output up to
    MAX_ATTEMPTS. Existing files are kept (resumable). Return (refusals, failed)."""
    out.mkdir(parents=True, exist_ok=True)
    refusals = failed = 0
    with open(out / "log.jsonl", "a", encoding="utf-8") as log:
        for i, (label, pattern) in enumerate(plan(n)):
            call_id = f"syn-{i:06d}"
            path = out / f"{call_id}.json"
            if path.exists():
                old = json.loads(path.read_text(encoding="utf-8"))
                if (old["label"], old["pattern"]) != (label, pattern):  # a folder from another plan
                    raise SystemExit(
                        f"{path} is {old['label']}/{old['pattern']} but the plan says "
                        f"{label}/{pattern}: use a new --out"
                    )
                continue
            for attempt in range(MAX_ATTEMPTS):
                prompt = build_prompt(label, pattern, rng.sample(examples, N_STYLE_EXAMPLES))
                print(
                    f"{call_id} {label}/{pattern}: asking {gen['model']} "
                    f"(attempt {attempt + 1})...",
                    flush=True,
                )
                raw = complete(prompt)
                if raw is None:
                    refusals += 1
                    problems = ["refused"]
                else:
                    try:
                        script = parse_script(raw, call_id, label, pattern, gen)
                        problems = validate_script(script)
                    except ValueError as e:
                        problems = [str(e)]
                log.write(
                    json.dumps(
                        {"call_id": call_id, "attempt": attempt, "problems": problems},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                if not problems:
                    path.write_text(
                        json.dumps(asdict(script), ensure_ascii=False, indent=1), encoding="utf-8"
                    )
                    break
            else:
                failed += 1
            print(f"{call_id} {label}/{pattern}: {'ok' if not problems else problems[:3]}")
    return refusals, failed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # problems quote Vietnamese; Windows pipes use cp1252

    _load_dotenv()
    if os.environ.get("SCRIPT_LLM", "gemini") != "gemini":
        raise SystemExit("only SCRIPT_LLM=gemini is implemented")
    from google.genai import errors

    complete, model = _gemini()
    gen = {"model": model, "prompt_version": PROMPT_VERSION}
    try:
        refusals, failed = generate(
            args.n, args.out, complete, load_style_examples(), gen, random.Random(args.seed)
        )
    except errors.APIError as e:
        if e.code != 429:
            raise
        # short-term 429s are already retried in _gemini, so this one is the daily quota
        raise SystemExit(
            f"Gemini quota reached ({e.message}). Rerun the same command later: it resumes."
        ) from e
    print(f"refusals: {refusals}, scripts failed after {MAX_ATTEMPTS} attempts: {failed}")


if __name__ == "__main__":
    main()
