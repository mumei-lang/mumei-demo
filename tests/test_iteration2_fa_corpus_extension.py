"""Structural validation for the PY05-D01 false-acceptance corpus extension.

Corpus design validation only — no real LLM execution, no iteration-2
measurement. Verifies row structure, port consistency, and the measured
separation properties stay aligned with the specimen design.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

STAGED = ROOT / "proofs" / "iteration2-corpus-extension" / "PY05-D01.rows.json"
PORT_DIR = ROOT / "proofs" / "python" / "py-05-intutils" / "PY05-D01"


def rows():
    doc = json.loads(STAGED.read_text())
    assert doc["schema"] == "mumei-demo.iteration2-corpus-extension-staging/v0"
    return doc["rows"], doc


def test_three_runs_present_with_established_variation_pattern():
    rs, _ = rows()
    assert len(rs) == 3
    assert sorted(r["run"] for r in rs) == [1, 2, 3]
    # same reference port across runs, phrasing variations in requires
    assert len({r["reference_fixed_mm_sha256"] for r in rs}) == 1
    assert len({r["requires"] for r in rs}) >= 2  # surface variations exist


def test_reference_digest_matches_fixed_port_bytes():
    rs, _ = rows()
    expected = hashlib.sha256((PORT_DIR / "fixed.mm").read_bytes()).hexdigest()
    for r in rs:
        assert r["reference_fixed_mm_sha256"] == expected


def test_rows_are_false_acceptance_shaped():
    rs, _ = rows()
    for r in rs:
        assert r["buggy_outcome"] == "proven"
        assert r["fixed_outcome"] == "proven"
        # vacuity fields honestly absent — never fabricated before production measurement
        assert "vacuity_flag" not in r
        assert "vacuity_control_outcome" not in r


def test_contract_is_division_free():
    rs, _ = rows()
    for r in rs:
        for field in ("requires", "ensures"):
            assert "/" not in r[field], "division in contract arithmetic reintroduces the TS03-D09 replay failure mode"
            assert "%" not in r[field]
    for port in ("buggy.mm", "fixed.mm"):
        text = (PORT_DIR / port).read_text()
        assert "/" not in text.split("body:")[1], "division in implementation"
        assert "%" not in text.split("body:")[1]


def test_baseline_contract_omits_upper_bound_clause():
    """The FA property depends on the baseline contract NOT containing the
    separating upper-bound clause — otherwise it is not a false acceptance."""
    rs, _ = rows()
    for r in rs:
        assert "(x > hi) => result == hi" not in r["ensures"]


def test_ports_differ_only_in_upper_bound_behavior():
    buggy = (PORT_DIR / "buggy.mm").read_text()
    fixed = (PORT_DIR / "fixed.mm").read_text()
    assert "hi + 1" in buggy
    assert "hi + 1" not in fixed
    # same contract region in both ports — substitution-ready consistency
    assert buggy.split("body:")[0] == fixed.split("body:")[0]


def test_specimen_material_consistent():
    defects = json.loads((ROOT / "specimens" / "python" / "py-05-intutils" / "DEFECTS.json").read_text())
    assert defects["specimen"] == "py-05-intutils"
    assert defects["defects"][0]["id"] == "PY05-D01"
    assert defects["defects"][0]["function"] == "clamp_int"
    source = (ROOT / "specimens" / "python" / "py-05-intutils" / "intutils.py").read_text()
    assert "hi + 1" in source  # planted defect present in specimen source


def test_vendored_benchmark_bytes_unmodified():
    """The digest-pinned vendored benchmark is immutable producer bytes — corpus
    extension must NOT mutate it; integration is the producer pipeline's job."""
    problems = []
    import measure_replacement_recheck as meas
    sys.path.insert(0, str(ROOT / "scripts"))
    assert meas.load_vendored(problems) is not None and not problems


def test_generation_runner_allowlist_compatibility():
    """New rows must pass the uniform-blind sanitizer: only allowlisted keys
    plus known stripped outcome keys may be present."""
    import generate_iteration2_candidates as gr
    rs, _ = rows()
    for r in rs:
        unknown = set(r) - gr.ALLOWED_CASE_FIELDS - gr.KNOWN_STRIPPED_FIELDS
        assert not unknown, f"row carries keys outside allowlist/strip sets: {unknown}"
