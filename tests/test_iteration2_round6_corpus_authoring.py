"""Tests for round-6 corpus extension authoring machinery."""

import pytest

from scripts.author_iteration2_round6_corpus_extension import (
    author_case,
    author_run4,
    author_run5,
    canonical_conjunct_set,
    split_top_level_conjuncts,
    verify_logical_equivalence,
)

BASE_CASE = {
    "id": "PY05-D01", "run": 1, "language": "python", "specimen": "py-05-intutils",
    "function": "clamp_int",
    "requires": "lo >= 0 && hi >= lo && hi <= 1000 && x >= 0 && x <= 2000",
    "ensures": "result >= lo && ((x >= lo && x <= hi) => result == x)",
    "params": [{"name": "x", "type": "i64"}],
    "struct_defs": [],
    "reference_fixed_mm_sha256": "abc",
    "buggy_outcome": "proven", "fixed_outcome": "proven",
    "vacuity_control_outcome": "inconclusive", "vacuity_flag": "inconclusive",
}


def test_top_level_split_respects_parens():
    parts = split_top_level_conjuncts("a && (b && c) && d")
    assert parts == ["a", "(b && c)", "d"]


def test_unbalanced_parens_fail_closed():
    with pytest.raises(ValueError):
        split_top_level_conjuncts("a && (b")


def test_canonical_equivalence_reordering():
    verify_logical_equivalence("a && b", "b && a")


def test_canonical_equivalence_parenthesization():
    verify_logical_equivalence("a && b", "(a) && (b)")


def test_canonical_inequality_detected():
    with pytest.raises(ValueError):
        verify_logical_equivalence("a && b", "a && c")


def test_run4_reversed_single_parenthesized():
    out = author_run4("a && b && c")
    assert out == "(c) && (b) && (a)"


def test_run5_double_parenthesized():
    out = author_run5("a && b")
    assert out == "((b)) && ((a))"


def test_single_conjunct_still_distinct_surface():
    assert author_run4("n >= 3") == "(n >= 3)"
    assert author_run5("n >= 3") == "((n >= 3))"


def test_author_case_preserves_outcomes_verbatim():
    case = author_case(BASE_CASE, 4)
    assert case["buggy_outcome"] == "proven"
    assert case["fixed_outcome"] == "proven"
    assert case["run"] == 4
    verify_logical_equivalence(BASE_CASE["requires"], case["requires"])
    verify_logical_equivalence(BASE_CASE["ensures"], case["ensures"])


def test_author_case_missing_outcome_fails_closed():
    broken = dict(BASE_CASE)
    del broken["buggy_outcome"]
    with pytest.raises(ValueError):
        author_case(broken, 4)


def test_nested_implication_not_split():
    # the ensures implication inner && must never be treated as top-level
    parts = split_top_level_conjuncts(BASE_CASE["ensures"])
    assert len(parts) == 2
