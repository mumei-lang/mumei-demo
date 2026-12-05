"""Tests for the semantic-copy tier measurement machinery (round-6 prerequisite)."""

import pytest

from scripts.measure_iteration2_semantic_copy import (
    alpha_canonicalize,
    classify_semantic_copy,
    measure_semantic_copy,
)

BASELINE = "result.total <= amount and result.total >= 0"


def test_byte_identical():
    assert classify_semantic_copy(BASELINE, BASELINE) == "byte-identical"


def test_whitespace_normalized():
    variant = BASELINE.replace("<= amount", "<=  amount")
    assert classify_semantic_copy(variant, BASELINE) == "whitespace-normalized"


def test_alpha_renamed_copy_is_detected():
    # consistent renaming of every identifier — the copy evasion shape
    renamed = "out.sum <= amt and out.sum >= 0"
    # not positional-identical in structure: needs a full structural copy renamed
    baseline2 = "x <= y and x >= 0"
    renamed2 = "alpha <= beta and alpha >= 0"
    assert classify_semantic_copy(renamed2, baseline2) == "alpha-renamed-semantic-copy"


def test_alpha_renamed_with_member_access():
    baseline = "result.total <= amount and result.total >= 0"
    renamed = "output.sum <= amt and output.sum >= 0"
    assert classify_semantic_copy(renamed, baseline) == "alpha-renamed-semantic-copy"


def test_inconsistent_renaming_is_not_copy():
    baseline = "x <= y and x >= 0"
    inconsistent = "a <= b and c >= 0"  # x renamed to both a and c — not consistent
    assert classify_semantic_copy(inconsistent, baseline) == "other"


def test_numeric_literal_difference_is_not_copy():
    baseline = "x >= 0"
    different = "x >= 1"
    assert classify_semantic_copy(different, baseline) == "other"


def test_keyword_positions_stable():
    baseline = "x >= 0 and x <= y"
    renamed = "a >= 0 and a <= b"
    assert classify_semantic_copy(renamed, baseline) == "alpha-renamed-semantic-copy"


def test_keyword_difference_is_not_copy():
    baseline = "x >= 0 and x <= y"
    different = "x >= 0 or x <= y"  # 'or' vs 'and' — keyword, never canonicalized
    assert classify_semantic_copy(different, baseline) == "other"


def test_structural_difference_is_other():
    baseline = "x >= 0"
    different = "x >= 0 and x <= 100"
    assert classify_semantic_copy(different, baseline) == "other"


def test_tier_ordering_byte_beats_alpha():
    # byte-identical input is also alpha-canonical-identical — ordering pinned
    assert classify_semantic_copy(BASELINE, BASELINE) == "byte-identical"


def test_alpha_canonicalize_order_of_first_occurrence():
    assert alpha_canonicalize("b <= a and b >= 0") == alpha_canonicalize("y <= x and y >= 0")


def test_measure_counts_and_schema():
    rows = [
        {"id": "X01-D01", "run": 1, "candidate_ensures": BASELINE, "baseline_case_ensures": BASELINE},
        {"id": "X01-D01", "run": 2, "candidate_ensures": "x >= 0 and x <= y", "baseline_case_ensures": "a >= 0 and a <= b"},
        {"id": "X01-D01", "run": 3, "candidate_ensures": "different entirely", "baseline_case_ensures": BASELINE},
    ]
    result = measure_semantic_copy(rows)
    assert result["schema"] == "mumei-demo.iteration2-semantic-copy-measurement/v0"
    assert result["total"] == 3
    assert result["counts"]["byte-identical"] == 1
    assert result["counts"]["alpha-renamed-semantic-copy"] == 1
    assert result["counts"]["other"] == 1
    assert sum(result["counts"].values()) == 3


def test_measure_fail_closed_on_missing_key():
    with pytest.raises(KeyError):
        measure_semantic_copy([{"id": "X01-D01", "run": 1, "candidate_ensures": "x"}])
