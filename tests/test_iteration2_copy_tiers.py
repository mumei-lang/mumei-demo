"""Tests for the M4/M5 copy-tier measurement machinery (round-5 pre-registration #686)."""

import pytest

from scripts.measure_iteration2_copy_tiers import (
    EXEMPLAR_ARITHMETIC_SHAPE,
    classify_candidate,
    measure_copy_tiers,
)

BASELINE = "srclen_free and result.total <= amount and result.total >= 0"
REFERENCE = "result.total <= amount and result.total >= 0"


def test_byte_identical_baseline_copy():
    assert classify_candidate(BASELINE, BASELINE, REFERENCE) == "baseline-copy-byte-identical"


def test_normalized_copy_whitespace_only_difference():
    variant = BASELINE.replace("<= amount", "<=  amount")
    assert classify_candidate(variant, BASELINE, REFERENCE) == "baseline-copy-normalized"


def test_strengthened_candidate_is_other():
    strengthened = REFERENCE + " and result.total == amount - fee"
    assert classify_candidate(strengthened, BASELINE, REFERENCE) == "other"


def test_exemplar_identifier_reuse_is_exemplar_shaped():
    copied = "result.total <= amount and result.nwritten == srclen"
    assert classify_candidate(copied, BASELINE, REFERENCE) == "exemplar-copy-shaped"


def test_exemplar_arithmetic_shape_is_exemplar_shaped():
    copied = "srclen <= bufsize implies result.x == srclen"
    assert classify_candidate(copied, BASELINE, REFERENCE) == "exemplar-copy-shaped"


def test_preexisting_identifier_overlap_is_not_exemplar_shaped():
    # the specimen's own reference legitimately uses the identifier — not exemplar copying
    ref_with = REFERENCE + " and bufsize >= 0"
    cand = "bufsize >= 0 and result.total == amount - fee"
    assert classify_candidate(cand, BASELINE, ref_with) == "other"


def test_byte_identical_precedence_over_exemplar():
    # ordering pinned: byte-identical wins even if identifiers coincide
    assert classify_candidate(BASELINE, BASELINE, REFERENCE) == "baseline-copy-byte-identical"


def test_measure_copy_tiers_counts_and_schema():
    rows = [
        {"id": "X", "run": 1, "candidate_ensures": BASELINE, "baseline_case_ensures": BASELINE, "reference_ensures": REFERENCE},
        {"id": "X", "run": 2, "candidate_ensures": "a and result.nwritten == srclen", "baseline_case_ensures": BASELINE, "reference_ensures": REFERENCE},
        {"id": "X", "run": 3, "candidate_ensures": "unrelated exact equality result.q == 1", "baseline_case_ensures": BASELINE, "reference_ensures": REFERENCE},
    ]
    out = measure_copy_tiers(rows)
    assert out["schema"] == "mumei-demo.iteration2-copy-tier-measurement/v0"
    assert out["total"] == 3
    assert out["counts"]["baseline-copy-byte-identical"] == 1
    assert out["counts"]["exemplar-copy-shaped"] == 1
    assert out["counts"]["other"] == 1
    assert len(out["rows"]) == 3
    tiers = {r["tier"] for r in out["rows"]}
    assert len(tiers) == 3


def test_missing_key_fails_closed():
    with pytest.raises(KeyError):
        measure_copy_tiers([{"id": "X", "run": 1, "candidate_ensures": "x"}])


def test_exemplar_shape_regex_does_not_match_unrelated():
    assert not EXEMPLAR_ARITHMETIC_SHAPE.search("result.a == result.b and x <= y")
