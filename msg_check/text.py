"""How scam-like a message reads: character n-grams + logistic regression (SPEC-msg-check)."""

from __future__ import annotations

import unicodedata
from functools import cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline

# vietkemmai's messages: git-ignored, non-commercial (SPEC.md "Commercial readiness")
DATASET = Path(__file__).parents[1] / "data" / "scamtext_dataset.txt"
SCAM = "__label__scam"
PHRASE_WORDS = 4
MAX_REASONS = 3


def plain(text: str) -> str:
    """Lower case, no accents: scam SMS often have none, and OCR gets some wrong."""
    letters = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).split())


def load_messages(path: Path) -> list[tuple[str, bool]]:
    """(message, is scam), without repeats."""
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        label, _, text = line.strip().partition(" ")
        if text.strip():
            rows.setdefault(plain(text), (text, label == SCAM))
    return list(rows.values())


def train(rows: list[tuple[str, bool]], min_df: int = 2) -> Pipeline:
    tfidf = TfidfVectorizer(
        preprocessor=plain, analyzer="char_wb", ngram_range=(2, 5), min_df=min_df, sublinear_tf=True
    )
    model = make_pipeline(tfidf, LogisticRegression(C=10, max_iter=1000))
    return model.fit([t for t, _ in rows], [scam for _, scam in rows])


@cache
def model() -> Pipeline | None:
    """Trained on first use (under 1 s), so there is no model file to ship; None without data."""
    return train(load_messages(DATASET)) if DATASET.exists() else None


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
