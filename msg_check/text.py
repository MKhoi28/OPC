"""How scam-like a message reads: character n-grams + logistic regression (SPEC-msg-check)."""

from __future__ import annotations

import csv
import json
import random
import re
import unicodedata
from functools import cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline

# real messages, git-ignored, from Hugging Face: sms_train.csv and sms_test.csv (2,991 SMS labelled
# by people, CC BY 4.0, trannguyenthaituan/vietnamese_sms_dataset) and comments.csv (ViHSD's
# train.csv, MIT, htdung167/ViHSD): how people really write ("t", "k", "đc"), never scams.
# Not vietkemmai's: it labels harmless lines of scam calls as scam, so every real chat alerted.
DATASET = Path(__file__).parents[1] / "data" / "messages"
# written by us: bank, telco and delivery messages, and chats; real-style and fake
OWN = [Path(__file__).with_name(name) for name in ("official.txt", "chats.txt")]
# and long two-sided conversations: our synthetic calls (git-ignored)
SCRIPTS = DATASET.parent / "scripts"
COMMENT_CHATS = 1500
# puts the alert line of 75 where about 1 in 25 real normal SMS alerts (measured 2026-12-31)
SCAM_WEIGHT = 8
SCAM = "__label__scam"
PHRASE_WORDS = 4
MAX_REASONS = 3
# common English words that no Vietnamese word looks like, even without accents ("the" is "thẻ")
ENGLISH = frozenset("you your and is are of for we our us this with have has will from or".split())

# A person asking for money or a code. The classifier mostly learned business SMS: it finds "chuyển
# em 10 triệu" normal. Nearly the booth game's patterns, which also explain the other tactics.
MONEY = (
    r"\b(chuyển|nạp|nộp|đóng|ck)( \w+){0,3} (tiền|phí|khoản|\d[\d.,]*)"
    r"|\b(mượn|vay)( \w+){0,3} (tiền|\d[\d.,]*)|\b(stk|số tài khoản|đặt cọc)\b"
)
CODE = (
    r"(?<!không )(?<!đừng )(?<!chớ )"
    r"\b(gửi|đọc|cung cấp|nhập|xin|đưa|nhắn|cho (xin|em|anh|chị|tôi|mình|tui|tao|t|con))\b"
    r"[^.!?]{0,25}\b(otp|mã pin|mã xác (nhận|thực|minh)|mật khẩu|mk|số thẻ|cvv|cccd|căn cước)\b"
)
# A real OTP message carries its code; a scammer asks for it.
HAS_CODE = r"\b\d{4,8}\b"
# Banks and telcos write about money all day, and the classifier knows their SMS. Without this,
# 32 of 429 normal held-out SMS would be marked; with it none (2027-01-02). No accents in here.
COMPANY = (
    r"\b(quy khach|quy vi|thue bao|khuyen mai|km|soan|hotline|so du|sd|gd|tktt)\b|\(qc|\bqc\)"
    r"|\b(vnd|tai khoan|tk) ?[+-]|[+-] ?\d[\d.,]*(d|vnd)?\b"
)


def plain(text: str) -> str:
    """Lower case, no accents: scam SMS often have none, and OCR gets some wrong."""
    letters = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).split())


def is_english(text: str) -> bool:
    """The classifier only learned Vietnamese, so its score for English text means nothing."""
    # shortcut: knows only English, add a language detector if other languages turn up
    words = re.findall(r"\w+", text.lower())
    english = sum(w in ENGLISH for w in words)
    accented = sum(plain(w) != w for w in words)
    return english > max(accented, 0.08 * len(words))


def asks(message: str) -> bool:
    """Whether a person asks for money or a code. MessageAnalyzer.kt does the same."""
    line = " ".join(unicodedata.normalize("NFC", message).lower().split())
    bare = plain(line)
    if re.search(COMPANY, bare):
        return False
    money, code = (plain(p) if bare == line else p for p in (MONEY, CODE))
    return bool(re.search(money, line) or (not re.search(HAS_CODE, line) and re.search(code, line)))


def load_messages(path: Path) -> list[tuple[str, bool]]:
    """(message, is scam), without repeats."""
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        label, _, text = line.strip().partition(" ")
        if text.strip():
            rows.setdefault(plain(text), (text, label == SCAM))
    return list(rows.values())


def load_sms(path: Path) -> list[tuple[str, bool]]:
    """(message, is scam). The dataset hides numbers as [MONEY], [PHONE]: put made-up ones back."""
    rng = random.Random(0)

    def number(m: re.Match) -> str:
        shape = {"PHONE": "09########", "MONEY": "###.000d", "TIME": "1#:3#", "DATE": "1#/1#"}
        return re.sub("#", lambda _: str(rng.randrange(10)), shape.get(m[1], "######"))

    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return [(re.sub(r"\[([A-Z_]+)\]", number, r["message"]), r["label"] == "1") for r in rows]


def load_comments(path: Path) -> list[tuple[str, bool]]:
    """Social media comments, 1-10 joined as if they were one chat; none is a scam."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = [r["free_text"] for r in csv.DictReader(f) if r["free_text"].strip()]
    rng, rows, i = random.Random(0), [], 0
    rng.shuffle(lines)
    while i < len(lines) and len(rows) < COMMENT_CHATS:
        n = rng.randint(1, 10)
        rows.append((" ".join(lines[i : i + n]), False))
        i += n
    return rows


def load_conversations(folder: Path) -> list[tuple[str, bool]]:
    """Parts of each synthetic call: a screenshot (4-14 lines, both sides) and three pieces of a
    live chat (up to 10 lines, only the other side's). [] without the folder."""
    rng, rows = random.Random(0), []

    def part(lines: list[str], least: int, most: int) -> str:
        n = min(len(lines), rng.randint(least, most))
        start = rng.randrange(len(lines) - n + 1)
        return " ".join(lines[start : start + n])

    for path in sorted(folder.glob("syn-*.json")):
        call = json.loads(path.read_text(encoding="utf-8"))
        scam = call["label"] == "scam"
        rows.append((part([p["text"] for p in call["phrases"]], 4, 14), scam))
        received = [p["text"] for p in call["phrases"] if p["speaker"] == "caller"]
        # one or two lines of a scam call can be harmless ("Alo, chào anh"): don't call them scam
        rows += [(part(received, 3 if scam else 1, 10), scam) for _ in range(3) if received]
    return rows


def train(rows: list[tuple[str, bool]], min_df: int = 2) -> Pipeline:
    tfidf = TfidfVectorizer(
        preprocessor=plain, analyzer="char_wb", ngram_range=(2, 5), min_df=min_df, sublinear_tf=True
    )
    weight = {False: 1, True: SCAM_WEIGHT}
    model = make_pipeline(tfidf, LogisticRegression(C=3, class_weight=weight, max_iter=2000))
    return model.fit([t for t, _ in rows], [scam for _, scam in rows])


@cache
def model() -> Pipeline | None:
    """Trained on first use (seconds), so there is no model file to ship; None without data."""
    if not DATASET.exists():
        return None
    rows = [row for path in OWN for row in load_messages(path)] + load_conversations(SCRIPTS)
    rows += load_sms(DATASET / "sms_train.csv") + load_comments(DATASET / "comments.csv")
    return train(rows)


def score(text: str, clf: Pipeline) -> tuple[int, list[dict]]:
    """(risk 0-100, the phrases that raise it most, strongest first)."""
    words = text.split()
    spans = range(max(1, len(words) - PHRASE_WORDS + 1))
    without = [" ".join(words[:i] + words[i + PHRASE_WORDS :]) for i in spans]
    risk = round(100 * float(clf.predict_proba([text])[0, 1]))
    # a phrase's score is how far the model's log-odds fall when the phrase is removed
    drops = clf.decision_function([text])[0] - clf.decision_function(without)
    reasons, used = [], set()
    for i in sorted(spans, key=lambda i: -drops[i]):
        span = set(range(i, i + PHRASE_WORDS))
        if drops[i] <= 0 or len(reasons) == MAX_REASONS:
            break
        if not span & used:
            used |= span
            phrase = " ".join(words[i : i + PHRASE_WORDS])
            reasons.append({"phrase": phrase, "score": round(float(drops[i]), 2)})
    return risk, reasons
