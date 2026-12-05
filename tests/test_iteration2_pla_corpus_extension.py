"""Structural validation for the PY06-D01 conservation-violation corpus extension.

Corpus design validation only — no real LLM execution, no iteration-2
measurement. Verifies row structure, port consistency, and the measured
separation properties stay aligned with the specimen design
(docs/analysis/2026-12-05-pla-conservation-specimen-authoring-plan.md).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

STAGED = ROOT / "proofs" / "iteration2-corpus-extension" / "PY06-D01.rows.json"
PORT_DIR = ROOT / "proofs" / "python" / "py-06-payment-posting" / "PY06-D01"

CONSERVATION = "result.operating + result.merchant + result.fees == operating + merchant + fees"


def rows():
    doc = json.loads(STAGED.read_text())
    assert doc["schema"] == "mumei-demo.iteration2-corpus-extension-staging/v0"
    assert doc["status"] == "staged_design_only"
    return doc["rows"], doc


def test_three_runs_present_with_established_variation_pattern():
    rs, _ = rows()
    assert len(rs) == 3
    assert sorted(r["run"] for r in rs) == [1, 2, 3]
    # same reference port across runs, phrasing variations in requires/ensures
    assert len({r["reference_fixed_mm_sha256"] for r in rs}) == 1
    assert len({r["requires"] for r in rs}) >= 2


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


def test_division_only_by_constant_denominator():
    """The TS03-D09 vacuity failure was division by witness-controllable
    variables. The PL-A design admits division only by the constant 10000,
    which no witness can drive to zero."""
    rs, _ = rows()
    for r in rs:
        for field in ("requires", "ensures"):
            contract = r[field].replace(" ", "")
            for idx, ch in enumerate(contract):
                if ch == "/":
                    assert contract[idx:idx + 6] == "/10000", (
                        f"non-constant division in {field}: {contract[max(0, idx - 30):idx + 10]}"
                    )
    for port in ("buggy.mm", "fixed.mm"):
        body = (PORT_DIR / port).read_text().split("body:")[1]
        compact = body.replace(" ", "")
        for idx, ch in enumerate(compact):
            if ch == "/":
                assert compact[idx:idx + 6] == "/10000"


def test_baseline_contract_omits_conservation_clause():
    """The FA property depends on the baseline contract NOT containing the
    separating conservation equality — otherwise it is not a false acceptance."""
    rs, _ = rows()
    for r in rs:
        assert CONSERVATION not in r["ensures"]
        # conservation is the ONLY omitted separator: direction monotonicity
        # and fee correctness are present in the baseline
        assert "result.fees>=fees" in r["ensures"].replace(" ", "")


def test_ports_differ_only_in_fee_crediting():
    buggy = (PORT_DIR / "buggy.mm").read_text()
    fixed = (PORT_DIR / "fixed.mm").read_text()
    assert "fees: fees }" in buggy
    assert "fees: fees + amount_cents * fee_basis_points / 10000 }" in fixed
    # same contract region in both ports — substitution-ready consistency
    assert buggy.split("body:")[0] == fixed.split("body:")[0]


def test_struct_result_encoding_present():
    rs, _ = rows()
    for r in rs:
        assert any("struct Posting" in s for s in r["struct_defs"])
        assert "result.operating" in r["ensures"]
    for port in ("buggy.mm", "fixed.mm"):
        assert "struct Posting" in (PORT_DIR / port).read_text()


def test_overflow_cap_present_in_requires():
    """The i64-faithfulness cap is an honesty requirement: without it the
    multiplication amount_cents * fee_basis_points could overflow."""
    rs, _ = rows()
    for r in rs:
        compact = r["requires"].replace(" ", "")
        assert "operating+merchant+fees<=1000000000" in compact
        assert "fee_basis_points<=10000" in compact


def test_defect_witness_manifest_covers_pl01():
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    entries = [w for w in manifest["witnesses"] if w["defect_id"] == "PY06-D01"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["witness_provenance_classification"] == "mumei_counterexample_on_buggy"
    replay = (ROOT / entry["replay_path"]).read_bytes()
    assert hashlib.sha256(replay).hexdigest() == entry["sha256"]
    witness = json.loads(replay)
    values = witness["inputs"][0]["values"]
    # machine-derived witness must satisfy requires and destroy the fee:
    # fee = 19999 * 1 // 10000 = 1 cent destroyed
    fee = values["amount_cents"] * values["fee_basis_points"] // 10000
    assert fee > 0, "witness must exhibit nonzero fee destruction"
    assert values["amount_cents"] <= values["operating"]
    assert values["operating"] + values["merchant"] + values["fees"] <= 1000000000
