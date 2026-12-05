"""Structural validation for the round-4 corpus extension specimens.

PY07-D01 (replay-acceptance, PL-B), PY08-D01 (rounding-composition, PL-C),
TS04-D01 (multiplicative revision of ts-03-invoice-cli TS03-D09, extracted into measurement-only ts-04-invoice-discount). Corpus design validation
only — no real LLM execution, no iteration-2 measurement. Verifies row
structure, port consistency, and the measured separation properties stay
aligned with the specimen designs (docs/analysis/2026-12-05-authoring-ready-contract-drafts.md).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SPECIMENS = {
    "PY07-D01": {
        "specimen": "py-07-seq-posting",
        "port_dir": ROOT / "proofs" / "python" / "py-07-seq-posting" / "PY07-D01",
        "language": "python",
        "omitted_separator": "(posting_seq <= last_seq)",
    },
    "PY08-D01": {
        "specimen": "py-08-payout-split",
        "port_dir": ROOT / "proofs" / "python" / "py-08-payout-split" / "PY08-D01",
        "language": "python",
        "omitted_separator": "result.share * recipient_count <= amount_cents - result.fee",
    },
    "TS04-D01": {
        "specimen": "ts-04-invoice-discount",
        "port_dir": ROOT / "proofs" / "typescript" / "ts-04-invoice-discount" / "TS04-D01",
        "language": "typescript",
        "omitted_separator": "(percent < 0 || percent > 100)",
    },
}


def rows_for(defect_id):
    doc = json.loads((ROOT / "proofs" / "iteration2-corpus-extension" / f"{defect_id}.rows.json").read_text())
    assert doc["schema"] == "mumei-demo.iteration2-corpus-extension-staging/v0"
    assert doc["status"] == "staged_design_only"
    return doc["rows"], doc


def test_three_runs_per_specimen_with_variation():
    for did in SPECIMENS:
        rs, _ = rows_for(did)
        assert len(rs) == 3, f"{did}: expected 3 runs"
        assert sorted(r["run"] for r in rs) == [1, 2, 3]
        assert len({r["reference_fixed_mm_sha256"] for r in rs}) == 1
        assert len({r["requires"] for r in rs}) >= 2


def test_reference_digest_matches_fixed_port_bytes():
    for did, cfg in SPECIMENS.items():
        rs, _ = rows_for(did)
        expected = hashlib.sha256((cfg["port_dir"] / "fixed.mm").read_bytes()).hexdigest()
        for r in rs:
            assert r["reference_fixed_mm_sha256"] == expected, did


def test_rows_are_false_acceptance_shaped():
    for did in SPECIMENS:
        rs, _ = rows_for(did)
        for r in rs:
            assert r["buggy_outcome"] == "proven", did
            assert r["fixed_outcome"] == "proven", did
            assert "vacuity_flag" not in r
            assert "vacuity_control_outcome" not in r


def test_baseline_omits_separating_conjunct():
    """The FA property depends on the baseline contract NOT containing the
    defect-revealing conjunct — otherwise it is not a false acceptance."""
    for did, cfg in SPECIMENS.items():
        rs, _ = rows_for(did)
        for r in rs:
            assert cfg["omitted_separator"] not in r["ensures"], f"{did}: baseline must omit the separator"


def test_ports_differ_only_in_body():
    for did, cfg in SPECIMENS.items():
        buggy = (cfg["port_dir"] / "buggy.mm").read_text()
        fixed = (cfg["port_dir"] / "fixed.mm").read_text()
        assert buggy.split("body:")[0] == fixed.split("body:")[0], f"{did}: pre-body regions must be byte-identical"
        assert buggy.split("body:")[1] != fixed.split("body:")[1], f"{did}: bodies must differ"


def test_no_modulo_and_no_division_in_requires():
    """Round-3 replay/vacuity hazards (#653): modulo-guarded exactness and
    division in requires are forbidden in all round-4 rows."""
    for did in SPECIMENS:
        rs, _ = rows_for(did)
        for r in rs:
            assert "%" not in r["ensures"], f"{did} run{r['run']}: modulo in ensures"
            assert "%" not in r["requires"], f"{did} run{r['run']}: modulo in requires"
            assert "/" not in r["requires"], f"{did} run{r['run']}: division in requires"
            assert "=>" not in r["requires"], f"{did} run{r['run']}: implication in requires"


def test_overflow_caps_present():
    for did in SPECIMENS:
        rs, _ = rows_for(did)
        for r in rs:
            assert "1000000000" in r["requires"], f"{did}: constant overflow cap missing"


def test_defect_witness_manifest_covers_all_three():
    manifest = json.loads((ROOT / "proofs" / "replacement_recheck" / "baseline_defect_witnesses.json").read_text())
    for did, cfg in SPECIMENS.items():
        entries = [w for w in manifest["witnesses"] if w["defect_id"] == did]
        assert len(entries) == 1, f"{did}: exactly one witness entry"
        entry = entries[0]
        assert entry["witness_provenance_classification"] == "mumei_counterexample_on_buggy"
        replay = (ROOT / entry["replay_path"]).read_bytes()
        assert hashlib.sha256(replay).hexdigest() == entry["sha256"]


def test_machine_witnesses_demonstrate_defects():
    """Each machine-derived witness must be inside the requires domain and
    exhibit the defect mechanism it was derived from."""
    w07 = json.loads((SPECIMENS["PY07-D01"]["port_dir"] / "replay.json").read_text())["inputs"][0]["values"]
    assert w07["posting_seq"] <= w07["last_seq"], "PY07-D01 witness must be a replay input"
    w08 = json.loads((SPECIMENS["PY08-D01"]["port_dir"] / "replay.json").read_text())["inputs"][0]["values"]
    fee = w08["amount_cents"] * w08["fee_basis_points"] // 10000
    gross_share = w08["amount_cents"] // w08["recipient_count"]
    remainder = (w08["amount_cents"] - fee) - gross_share * w08["recipient_count"]
    assert remainder < 0 or gross_share * w08["recipient_count"] > w08["amount_cents"] - fee, (
        "PY08-D01 witness must violate share exactness or remainder non-negativity")
    w09 = json.loads((SPECIMENS["TS04-D01"]["port_dir"] / "replay.json").read_text())["inputs"][0]["values"]
    assert w09["percent"] < 0 or w09["percent"] > 100, "TS04-D01 witness must be out-of-range percent"


def test_ts03d09v2_is_versioned_row_not_edit():
    """History immutability: TS03-D09 rows are untouched vendored facts;
    TS04-D01 is a new versioned measurement row."""
    rs, _ = rows_for("TS04-D01")
    for r in rs:
        assert r["id"] == "TS04-D01"
    original = ROOT / "proofs" / "typescript" / "ts-03-invoice-cli" / "TS03-D09"
    assert (original / "fixed.mm").is_file(), "original TS03-D09 port must remain untouched"


def test_staging_now_vendored_post_chain():
    """Post-chain reality: the producer pipeline HAS emitted updated bytes and the
    re-vendoring (#669) is complete — the specimen rows MUST now appear in the
    digest-pinned vendored benchmark. This test originally asserted pre-vendoring
    staging hygiene (rows absent); it is intentionally inverted after the chain
    completed, and now guards against accidental benchmark regression."""
    vendored = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark.json"
    text = vendored.read_text()
    for did in SPECIMENS:
        assert f'"{did}"' in text, f"{did}: vendored benchmark regression — row missing after completed re-vendoring"
