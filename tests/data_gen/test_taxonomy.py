from data_gen.taxonomy import (
    HARD_NEGATIVE_PATTERNS,
    HOOKS,
    LABELS,
    NORMAL_PATTERNS,
    SCAM_PATTERNS,
)


def test_hooks_are_the_eight_classes_with_none_first():
    assert len(HOOKS) == 8
    assert len(set(HOOKS)) == 8
    assert HOOKS[0] == "none"


def test_patterns_are_unique_and_disjoint():
    assert len(set(SCAM_PATTERNS)) == len(SCAM_PATTERNS)
    assert len(set(NORMAL_PATTERNS)) == len(NORMAL_PATTERNS)
    assert not set(SCAM_PATTERNS) & set(NORMAL_PATTERNS)
    assert len(SCAM_PATTERNS) >= 6  # SPEC-data-gen: scam scripts cover at least 6 patterns


def test_hard_negatives_are_normal_patterns():
    assert set(HARD_NEGATIVE_PATTERNS) <= set(NORMAL_PATTERNS)


def test_labels():
    assert LABELS == ("scam", "normal")
