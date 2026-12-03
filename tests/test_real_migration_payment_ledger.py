"""Tests for the payment/ledger migration golden-path fixture (mumei-demo#498)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_payment_ledger"
CONTRACT = FIXTURE / "mumei" / "payment_ledger.mm"
MUMEI_BIN = os.environ.get("MUMEI_BIN") or str(ROOT.parent / "mumei" / "target" / "debug" / "mumei")


def _mumei() -> str | None:
    if Path(MUMEI_BIN).is_file() and os.access(MUMEI_BIN, os.X_OK):
        return MUMEI_BIN
    for suffix in ("release", "debug"):
        candidate = ROOT.parent / "mumei" / "target" / suffix / "mumei"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _verify(path: Path) -> str:
    binary = _mumei()
    assert binary
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [binary, "verify", str(path), "--json"],
            capture_output=True, text=True, cwd=tmp, timeout=300,
        )
    try:
        return json.loads(proc.stdout).get("status", "unparseable")
    except json.JSONDecodeError:
        return "unparseable"


solver_required = pytest.mark.skipif(_mumei() is None, reason="mumei binary unavailable")


def test_pack_digests_are_current() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    assert pack["schema"] == "mumei-demo.payment-ledger-evidence-pack/v0"
    assert len(pack["artifacts"]) == 6
    for artifact in pack["artifacts"]:
        actual = hashlib.sha256((ROOT / artifact["path"]).read_bytes()).hexdigest()
        assert actual == artifact["sha256"], artifact["id"]


def test_never_established_boundaries_present() -> None:
    pack = json.loads((FIXTURE / "evidence" / "pack.json").read_text(encoding="utf-8"))
    boundaries = set(pack["never_established"])
    assert "host_semantic_equivalence" in boundaries
    assert "business_domain_adequacy" in boundaries
    assert "production_payment_behavior" in boundaries


def test_business_decision_rows_stay_needs_review() -> None:
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    statuses = {r["id"]: r["status"] for r in reqs["requirements"]}
    # laundering check: business-decision rows must never be formalized/approved away
    for rid in ("P6", "P7", "L2", "L6"):
        assert statuses[rid] == "needs_review", f"{rid} laundered to {statuses[rid]}"
    for rid in ("L3", "L5"):
        assert statuses[rid] == "unformalized"
    for rid in ("X1", "X2", "X3", "X4"):
        assert statuses[rid] == "rejected"


def test_traceability_business_rows_unreviewed() -> None:
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    assert doc["provenance"]["kind"] == "reviewer-curated"
    for req in doc["requirements"]:
        if req["requirement_id"] in ("REQ-P6", "REQ-P7", "REQ-L2", "REQ-L6"):
            assert req["approval"]["state"] == "unreviewed", req["requirement_id"]
            assert req["status"] == "needs_review"


def test_traceability_links_target_real_atoms() -> None:
    import re
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    atoms = set(re.findall(r"atom\s+([A-Za-z_][A-Za-z0-9_]*)", CONTRACT.read_text(encoding="utf-8")))
    for req in doc["requirements"]:
        for link in req["linked_clauses"]:
            assert link["atom"] in atoms


def test_traceability_covers_all_requirement_rows() -> None:
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    doc = json.loads((FIXTURE / "agent_traceability.json").read_text(encoding="utf-8"))
    row_ids = {r["id"] for r in reqs["requirements"] if not r["id"].startswith("X")}
    trace_ids = {r["requirement_id"].replace("REQ-", "") for r in doc["requirements"]}
    assert row_ids == trace_ids, f"dropped or invented rows: {row_ids ^ trace_ids}"


def test_host_observations_match_real_fixture() -> None:
    sys.path.insert(0, str(ROOT.parent / "mumei-audit-consumer-pilot" / "src"))
    try:
        import payment_ledger as pl
    except ImportError:
        pytest.skip("consumer-pilot fixture checkout unavailable")
    reqs = json.loads((FIXTURE / "requirements.json").read_text(encoding="utf-8"))
    funcs = {"split_cents": pl.split_cents, "fee_cents": pl.fee_cents, "payout_summary": pl.payout_summary}
    for row in reqs["host_observations"]:
        spec = dict(row["input"])
        fn = funcs[spec.pop("function")]
        assert fn(**spec) == row["output"], row


@solver_required
def test_reviewed_contract_verifies() -> None:
    assert _verify(CONTRACT) == "success"


@solver_required
def test_mutation_controls_match_expected(tmp_path) -> None:
    matrix = json.loads((FIXTURE / "mutation_controls.json").read_text(encoding="utf-8"))
    base = CONTRACT.read_text(encoding="utf-8")
    mismatches = []
    for mutation in matrix["mutations"]:
        old, new = mutation["old"], mutation["new"]
        assert base.count(old) == 1, f"{mutation['id']}: target text not atom-unique ({base.count(old)} occurrences)"
        mutated = tmp_path / f"{mutation['id']}.mm"
        mutated.write_text(base.replace(old, new, 1))
        outcome = "accepted" if _verify(mutated) == "success" else "rejected"
        if outcome != mutation["expected"]:
            mismatches.append(f"{mutation['id']}: expected {mutation['expected']}, observed {outcome}")
    assert not mismatches, "; ".join(mismatches)


@solver_required
def test_template_provenance_is_weaker_than_reviewed_contract(tmp_path) -> None:
    """The vendored template verifies too — it is not wrong — but it is
    provenance only: it lacks the overflow bound and carries no provenance.
    This test pins the honest relationship: both verify, only one is reviewed."""
    template = FIXTURE / "template_split_cents_provenance.mm"
    assert _verify(template) == "success"
    reviewed = CONTRACT.read_text(encoding="utf-8")
    assert "1000000000" in reviewed  # overflow domain bound absent from template
    assert "1000000000" not in template.read_text(encoding="utf-8")
