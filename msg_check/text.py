"""How scam-like a message reads: character n-grams + logistic regression (SPEC-msg-check)."""

from __future__ import annotations

import json
import random
import re
import unicodedata
from functools import cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline

# vietkemmai's messages: git-ignored, non-commercial (SPEC.md "Commercial readiness")
DATASET = Path(__file__).parents[1] / "data" / "scamtext_dataset.txt"
# what vietkemmai lacks: bank, telco and delivery messages, real-style and fake; written by us
OFFICIAL = Path(__file__).parent / "official.txt"
# and long two-sided conversations: our synthetic calls (git-ignored)
SCRIPTS = DATASET.parent / "scripts"
SCAM = "__label__scam"
PHRASE_WORDS = 4
MAX_REASONS = 3
# common English words that no Vietnamese word looks like, even without accents ("the" is "thẻ")
ENGLISH = frozenset("you your and is are of for we our us this with have has will from or".split())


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


def load_messages(path: Path) -> list[tuple[str, bool]]:
    """(message, is scam), without repeats."""
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        label, _, text = line.strip().partition(" ")
        if text.strip():
            rows.setdefault(plain(text), (text, label == SCAM))
    return list(rows.values())


def load_conversations(folder: Path) -> list[tuple[str, bool]]:
    """One screenshot-sized part (4-14 lines) of each synthetic call. [] without the folder."""
    rng, rows = random.Random(0), []
    for path in sorted(folder.glob("syn-*.json")):
        call = json.loads(path.read_text(encoding="utf-8"))
        lines = [p["text"] for p in call["phrases"]]
        n = min(len(lines), rng.randint(4, 14))
        start = rng.randrange(len(lines) - n + 1)
        rows.append((" ".join(lines[start : start + n]), call["label"] == "scam"))
    return rows


def train(rows: list[tuple[str, bool]], min_df: int = 2) -> Pipeline:
    tfidf = TfidfVectorizer(
        preprocessor=plain, analyzer="char_wb", ngram_range=(2, 5), min_df=min_df, sublinear_tf=True
    )
    model = make_pipeline(tfidf, LogisticRegression(C=10, max_iter=1000))
    return model.fit([t for t, _ in rows], [scam for _, scam in rows])


@cache
def model() -> Pipeline | None:
    """Trained on first use (seconds), so there is no model file to ship; None without data."""
    if not DATASET.exists():
        return None
    return train(load_messages(DATASET) + load_messages(OFFICIAL) + load_conversations(SCRIPTS))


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
