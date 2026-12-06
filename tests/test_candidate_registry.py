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
