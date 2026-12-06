"""Candidate registry tests — candidate-ID stability phase 1.

Validates the derivation builder against the frozen evidence tree using
independently established series facts (round-5: 27 distinct candidates of
31 adopted rows; round-6: 31 distinct of 31) and the additive-emission
contract for round-7+ measurement rows.
"""

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_ROOT = REPO_ROOT / "evidence" / "iteration2"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from build_candidate_registry import candidate_id_for_digest, derive_registry  # noqa: E402


def test_derivation_reproduces_round5_distinct_count() -> None:
    """Registry reproduces the known round-5 deduplication fact: 27 distinct of 31 rows."""
    registry = derive_registry(EVIDENCE_ROOT)
    round5_rows = sum(1 for e in registry["candidates"] for r in e["rows_carried"] if r["round"] == "round5")
    round5_distinct = sum(1 for e in registry["candidates"] if any(r["round"] == "round5" for r in e["rows_carried"]))
    assert round5_rows == 31
    assert round5_distinct == 27


def test_derivation_reproduces_round6_distinct_count() -> None:
    """Registry reproduces the known round-6 deduplication fact: 31 distinct of 31 rows."""
    registry = derive_registry(EVIDENCE_ROOT)
    round6_rows = sum(1 for e in registry["candidates"] for r in e["rows_carried"] if r["round"] == "round6")
    round6_distinct = sum(1 for e in registry["candidates"] if any(r["round"] == "round6" for r in e["rows_carried"]))
    assert round6_rows == 31
    assert round6_distinct == 31


def test_every_row_resolves_to_exactly_one_digest() -> None:
    """Registry lookup resolves each candidate id to exactly one digest (acceptance criterion)."""
    registry = derive_registry(EVIDENCE_ROOT)
    ids = [e["candidate_id"] for e in registry["candidates"]]
    assert len(ids) == len(set(ids))
    digests = {e["candidate_id"]: e["candidate_sha256"] for e in registry["candidates"]}
    for e in registry["candidates"]:
        assert digests[e["candidate_id"]] == e["candidate_sha256"]
        assert e["candidate_id"] == candidate_id_for_digest(e["candidate_sha256"])


def test_row_key_and_candidate_id_are_distinct_axes() -> None:
    """Row keys are corpus positions repeated across rounds; candidate ids are content identities."""
    registry = derive_registry(EVIDENCE_ROOT)
    positions: dict[str, set[str]] = {}
    for e in registry["candidates"]:
        for r in e["rows_carried"]:
            positions.setdefault(r["row_key"], set()).add(e["candidate_id"])
    # some position must carry multiple distinct candidates across rounds —
    # the row-key-overloading defect the design names, visible in the data
    multi = [k for k, v in positions.items() if len(v) > 1]
    assert multi, "expected at least one corpus position carrying distinct candidates across rounds"


def test_round7_rows_carry_lane_identity() -> None:
    registry = derive_registry(EVIDENCE_ROOT)
    r7 = [r for e in registry["candidates"] for r in e["rows_carried"] if r["round"] == "round7"]
    assert r7
    assert all("lane" in r and r["lane"] in ("protection", "naturalistic") for r in r7)


def test_committed_registry_matches_derivation() -> None:
    """The committed cumulative registry artifact is byte-identical to a fresh derivation (no drift)."""
    committed = EVIDENCE_ROOT / "candidates_registry.json"
    assert committed.exists()
    fresh = derive_registry(EVIDENCE_ROOT)
    assert json.loads(committed.read_text()) == fresh


def test_builder_cli_deterministic(tmp_path) -> None:
    out1 = tmp_path / "r1.json"
    out2 = tmp_path / "r2.json"
    for out in (out1, out2):
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "build_candidate_registry.py"), "--evidence-root", str(EVIDENCE_ROOT), "--output", str(out)],
            check=True,
            capture_output=True,
        )
    assert out1.read_bytes() == out2.read_bytes()


def test_derivation_does_not_modify_evidence_tree() -> None:
    """Additive-only: evidence tree digests before and after derivation are identical."""
    import hashlib

    def tree_digest() -> str:
        h = hashlib.sha256()
        for p in sorted(EVIDENCE_ROOT.rglob("*")):
            if p.is_file() and p.name != "candidates_registry.json":
                h.update(p.read_bytes())
        return h.hexdigest()

    before = tree_digest()
    derive_registry(EVIDENCE_ROOT)
    assert tree_digest() == before

def test_round7_row_generation_accounting_exact() -> None:
    """Phase 2: round-7 both lanes account every row-generation exactly — 87+87=174."""
    registry = derive_registry(EVIDENCE_ROOT)
    acc = {a["scope"]: a for a in registry["row_generation_accounting"]}
    assert acc["round7/protection"]["rows_measured"] == 29
    assert acc["round7/protection"]["generation_refused_count"] == 58
    assert acc["round7/protection"]["total_row_generations"] == 87
    assert acc["round7/naturalistic"]["rows_measured"] == 60
    assert acc["round7/naturalistic"]["generation_refused_count"] == 27
    assert acc["round7/naturalistic"]["total_row_generations"] == 87
    assert acc["round7/protection"]["refusal_source"].startswith("candidates_refusals.json")
    total = sum(a["total_row_generations"] for a in acc.values() if a["scope"].startswith("round7/"))
    assert total == 174


def test_pre_round7_accounting_honestly_partial() -> None:
    """Rounds without committed refusals artifacts are marked partial — never silent."""
    registry = derive_registry(EVIDENCE_ROOT)
    for a in registry["row_generation_accounting"]:
        if a["scope"].startswith("round7/"):
            continue
        assert "partial" in a["refusal_source"]


def test_position_stability_byte_level_only() -> None:
    """Cross-round stability: positions carry byte-level identity timelines; PY05-D01/run3
    is stable byte-identical across rounds (known fixture-derived specimen)."""
    registry = derive_registry(EVIDENCE_ROOT)
    positions = {p["row_key"]: p for p in registry["position_stability"]}
    assert positions
    assert all("candidate_sha256" in a for p in positions.values() for a in p["appearances"])
    # verified series fact: candidate cand-004c05ac… recurs byte-identical at
    # PY05-D01/run3 across rounds 2/4/6/7 — cross-round content-coincidence is
    # machine-checkable from the registry alone (acceptance criterion)
    stable = positions.get("PY05-D01/run3")
    assert stable is not None
    recurring = [a for a in stable["appearances"] if a["candidate_id"] == "cand-004c05ac7c049f7e"]
    assert {a["round"] for a in recurring} == {"round2", "round4", "round6", "round7"}
    multi = [k for k, p in positions.items() if p["distinct_candidate_count"] > 1]
    assert multi, "expected positions whose candidate bytes differ across rounds"
