"""Tests for round-7 corpus extension authoring machinery."""

import json
from pathlib import Path

import pytest

from scripts.author_iteration2_round7_corpus_extension import (
    EXTENSION_DEFECTS,
    author_case,
    author_extension,
    author_run6,
    author_run7,
)

BASE_CASE = {
    "id": "GO03-D06", "run": 1, "language": "go", "specimen": "go-03-sessions",
    "function": "resetSessions",
    "requires": "true",
    "ensures": "result.sessions == 0",
    "params": [], "struct_defs": [],
    "reference_fixed_mm_sha256": "abc",
    "buggy_outcome": "proven", "fixed_outcome": "proven",
    "vacuity_control_outcome": "inconclusive", "vacuity_flag": "inconclusive",
}

MULTI_CASE = dict(BASE_CASE, ensures="result >= lo && ((x >= lo && x <= hi) => result == x)")


def test_run6_reversed_spaced_single_parens():
    assert author_run6("a && b && c") == "( c ) && ( b ) && ( a )"


def test_run7_original_order_spaced_double_parens():
    assert author_run7("a && b") == "(( a )) && (( b ))"


def test_single_conjunct_run6_distinct_from_base():
    case = author_case(BASE_CASE, 6)
    assert case["ensures"] != BASE_CASE["ensures"]
    assert case["ensures"] == "( result.sessions == 0 )"


def test_single_conjunct_run7_distinct_from_run4_shape():
    # run4 shape is tight single parens reversed — run7 is spaced double parens original
    case = author_case(BASE_CASE, 7)
    assert case["ensures"] == "(( result.sessions == 0 ))"


def test_byte_identical_transform_fails_closed():
    # if a transform ever reproduces the base bytes exactly, authoring refuses
    import scripts.author_iteration2_round7_corpus_extension as m

    original = m.author_run6
    m.author_run6 = lambda text: text
    try:
        with pytest.raises(ValueError):
            author_case(BASE_CASE, 6)
    finally:
        m.author_run6 = original


def test_extension_scope_exactly_confirmatory_auxiliary():
    assert sorted(EXTENSION_DEFECTS) == sorted([
        "GO03-D06", "RS01-D04", "SOL03-D08", "PY03-D03", "SOL01-D07", "TS03-D04",
    ])


def test_real_corpus_authors_12_cases_verified():
    bench = json.loads((Path("proofs/replacement_recheck/vendored/llm_contract_benchmark_round6_v2.json")).read_text())
    authored, report = author_extension(bench["cases"])
    assert len(authored) == 12
    assert report["schema"] == "mumei-demo.iteration2-round7-corpus-authoring/v0"
    # canonical equivalence and distinctness are fail-closed inside author_extension —
    # reaching here means both held for every case
    for case in authored:
        assert case["run"] in (6, 7)
        assert case["id"] in EXTENSION_DEFECTS
        # outcomes copied verbatim from base
        base = next(c for c in bench["cases"] if c["id"] == case["id"] and c["run"] == 1)
        for field in ("buggy_outcome", "fixed_outcome", "vacuity_control_outcome", "vacuity_flag"):
            assert case[field] == base[field]


def test_collision_with_existing_run_fails_closed():
    # a sibling already carrying the run6 transform output must block authoring
    bench = [dict(BASE_CASE), dict(BASE_CASE, run=2, ensures="( result.sessions == 0 )")]
    with pytest.raises(ValueError):
        author_extension(bench)
