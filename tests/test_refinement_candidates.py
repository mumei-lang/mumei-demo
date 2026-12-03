"""mumei-demo#531: deterministic refinement-candidate evidence in the migration lanes.

Candidates are review prompts derived by the deterministic mumei-agent machinery —
never approval, never adoption, never correctness/adequacy evidence, never proof a
validation warning was resolved. These tests pin digest integrity, reproducibility,
vocabulary, fail-closed behavior and the absence of approval inference.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _find_agent_repo() -> Path:
    import os
    candidates = []
    if os.environ.get("MUMEI_AGENT_REPO"):
        candidates.append(Path(os.environ["MUMEI_AGENT_REPO"]))
    candidates.append(ROOT.parent / "mumei-agent")
    for c in candidates:
        if (c / "agent" / "spec_refinement_candidates.py").exists():
            return c
    raise RuntimeError("mumei-agent checkout not found — set MUMEI_AGENT_REPO")


AGENT_REPO = _find_agent_repo()
sys.path.insert(0, str(AGENT_REPO))
try:
    from agent.spec_refinement_candidates import (
        BOUNDARY,
        CANDIDATE_KINDS,
        SCHEMA,
        build_candidates_artifact,
        validate_candidates_artifact,
    )
finally:
    sys.path.remove(str(AGENT_REPO))

LANES = {
    "easter3": ROOT / "scenarios" / "real_migration_easter3",
    "payment_ledger": ROOT / "scenarios" / "real_migration_payment_ledger",
    "ymd2ord": ROOT / "scenarios" / "real_migration_ymd2ord",
}


def load(lane_dir: Path) -> dict:
    return json.loads((lane_dir / "spec_refinement_candidates.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("lane", sorted(LANES))
def test_artifact_exists_with_pinned_schema(lane: str) -> None:
    artifact = load(LANES[lane])
    assert artifact["schema"] == "mumei-agent.spec-refinement-candidates/v1"
    assert artifact["generation_status"] in ("complete", "not_established")
    assert "boundary" in artifact


@pytest.mark.parametrize("lane", sorted(LANES))
def test_artifact_passes_canonical_structural_validation(lane: str) -> None:
    problems = validate_candidates_artifact(load(LANES[lane]))
    assert problems == [], f"{lane}: {problems}"


@pytest.mark.parametrize("lane", sorted(LANES))
def test_pack_digest_binding_is_current(lane: str) -> None:
    lane_dir = LANES[lane]
    pack = json.loads((lane_dir / "evidence" / "pack.json").read_text(encoding="utf-8"))
    entry = next(a for a in pack["artifacts"] if a["id"] == "spec_refinement_candidates")
    actual = hashlib.sha256((lane_dir / "spec_refinement_candidates.json").read_bytes()).hexdigest()
    assert entry["sha256"] == actual, "pack digest stale — editing without re-pinning is tampering"
    assert entry["edge_class"] == "content_identity"
    assert entry["producer_classification"] == "content_identity"


@pytest.mark.parametrize("lane", sorted(LANES))
def test_input_refs_are_repo_relative_and_digest_bound(lane: str) -> None:
    artifact = load(LANES[lane])
    ref = artifact["inputs"]["validation"]
    assert not ref["path"].startswith("/"), "absolute paths are not stable across checkouts"
    assert ref["path"].startswith("scenarios/")
    assert len(ref["sha256"]) == 64 and all(c in "0123456789abcdef" for c in ref["sha256"])
    bound = ROOT / ref["path"]
    assert bound.exists(), f"referenced input {ref['path']} must resolve"
    assert hashlib.sha256(bound.read_bytes()).hexdigest() == ref["sha256"], \
        "input ref digest must bind the exact bytes consumed"


def test_committed_artifacts_reproduce_exactly() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_refinement_candidates.py"), "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, f"--check must be clean: {result.stderr}"


def test_regeneration_is_byte_deterministic(tmp_path) -> None:
    lane_dir = LANES["easter3"]
    committed = (lane_dir / "spec_refinement_candidates.json").read_bytes()
    target = tmp_path / "out.json"
    sys.path.insert(0, str(AGENT_REPO))
    try:
        artifact = build_candidates_artifact(
            validation_path=lane_dir / "spec_validation_current_reqlinked.json",
            created_at="2026-12-03",
        )
    finally:
        sys.path.remove(str(AGENT_REPO))
    target.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    def strip_paths(node):
        if isinstance(node, dict):
            return {k: (None if k == "path" else strip_paths(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [strip_paths(x) for x in node]
        return node

    committed_doc = json.loads(committed)
    regenerated_doc = json.loads(target.read_bytes())
    # candidate content must be identical modulo path relativization (absolute in the
    # raw build, repo-relative in the committed artifact); full byte equality including
    # paths is pinned by the --check reproduction test above
    assert strip_paths(regenerated_doc["candidates"]) == strip_paths(committed_doc["candidates"])
    assert regenerated_doc["generation_status"] == committed_doc["generation_status"]


def test_easter3_vacuity_candidate_is_honest_review_prompt() -> None:
    artifact = load(LANES["easter3"])
    vacuity = [c for c in artifact["candidates"] if c["kind"] == "resolve_vacuity"]
    assert len(vacuity) == 1, "the easter3 vacuity warning must surface exactly one review prompt"
    cand = vacuity[0]
    assert cand["atom"] == "easter3_month_day"
    assert cand["proposed_clause_text"] is None, "no clause text may be guessed — the fix is a human decision"
    assert cand["approval"] == {"state": "unreviewed"}
    assert "never" in cand["expected_impact"]


def test_payment_and_ymd2ord_empty_is_explicit_absence() -> None:
    for lane in ("payment_ledger", "ymd2ord"):
        artifact = load(LANES[lane])
        assert artifact["candidates"] == [], f"{lane}: valid validation yields no candidates"
        assert artifact["generation_status"] == "complete", "empty is a complete derivation — explicit absence"


def test_candidates_never_carry_approval_inference() -> None:
    for lane_dir in LANES.values():
        artifact = load(lane_dir)
        blob = json.dumps(artifact).lower()
        for smuggle in ('"adopted"', '"approved"', '"actor"', "implementation_correctness", "semantic_equivalence proof"):
            assert smuggle not in blob, f"approval/adoption smuggling in {lane_dir.name}"
        for cand in artifact["candidates"]:
            assert cand["kind"] in CANDIDATE_KINDS
            assert cand["approval"] == {"state": "unreviewed"}
            assert set(cand["approval"]) == {"state"}, "approval.actor or deeper nesting is smuggling"


def test_boundary_text_pins_never_adopted_never_approval() -> None:
    for lane_dir in LANES.values():
        artifact = load(lane_dir)
        assert artifact["boundary"] == BOUNDARY
        assert "never automatic rewrites" in artifact["boundary"]
        assert "never approval" in artifact["boundary"]


def test_warning_not_hidden_by_candidate_presence() -> None:
    # the vacuity candidate is a review prompt — the warning itself must stay
    # visible in the validation artifact; candidacy never resolves anything
    validation = json.loads(
        (LANES["easter3"] / "spec_validation_current_reqlinked.json").read_text(encoding="utf-8"))
    statuses = [a.get("status") for a in validation.get("atoms", [])]
    assert "warning" in statuses or validation.get("summary", {}).get("status") == "warning", \
        "the vacuity warning must remain visible — candidates are prompts, not resolutions"


def test_malformed_validation_fails_closed(tmp_path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    sys.path.insert(0, str(AGENT_REPO))
    try:
        artifact = build_candidates_artifact(validation_path=bad, created_at="2026-12-03")
    finally:
        sys.path.remove(str(AGENT_REPO))
    assert artifact["generation_status"] == "not_established"
    assert artifact["candidates"] == []
    assert "fails closed" in artifact["generation_note"]


def test_missing_validation_fails_closed(tmp_path) -> None:
    sys.path.insert(0, str(AGENT_REPO))
    try:
        artifact = build_candidates_artifact(validation_path=tmp_path / "absent.json", created_at="2026-12-03")
    finally:
        sys.path.remove(str(AGENT_REPO))
    assert artifact["generation_status"] == "not_established"
    assert artifact["candidates"] == []


def test_solver_limitation_never_produces_spec_edit(tmp_path) -> None:
    validation = tmp_path / "v.json"
    validation.write_text(json.dumps({
        "atoms": [{"atom": "a1", "checks": {"postcondition_vacuity": {"status": "not_checkable", "basis": "solver"}}}],
    }), encoding="utf-8")
    sys.path.insert(0, str(AGENT_REPO))
    try:
        artifact = build_candidates_artifact(validation_path=validation, created_at="2026-12-03")
    finally:
        sys.path.remove(str(AGENT_REPO))
    kinds = [c["kind"] for c in artifact["candidates"]]
    assert kinds == ["solver_limitation_no_candidate"]
    assert all(c["proposed_clause_text"] is None for c in artifact["candidates"])


def test_vacuity_never_fabricates_clause_text(tmp_path) -> None:
    validation = tmp_path / "v.json"
    validation.write_text(json.dumps({
        "atoms": [{"atom": "a1", "checks": {"postcondition_vacuity": {"status": "warning", "basis": "solver"}}}],
    }), encoding="utf-8")
    sys.path.insert(0, str(AGENT_REPO))
    try:
        artifact = build_candidates_artifact(validation_path=validation, created_at="2026-12-03")
    finally:
        sys.path.remove(str(AGENT_REPO))
    assert len(artifact["candidates"]) == 1
    cand = artifact["candidates"][0]
    assert cand["kind"] == "resolve_vacuity"
    assert cand["proposed_clause_text"] is None


def test_approval_smuggling_is_structural_failure() -> None:
    artifact = load(LANES["easter3"])
    smuggled = json.loads(json.dumps(artifact))
    if smuggled["candidates"]:
        smuggled["candidates"][0]["approval_actor"] = "human reviewer"
    else:
        smuggled["candidates"].append({
            "atom": "x", "kind": "resolve_vacuity", "approval": {"state": "unreviewed"},
            "approvedBy": "someone",
        })
    problems = validate_candidates_artifact(smuggled)
    assert problems, "approval smuggling must be a structural validation failure"


def test_wrong_approval_state_is_structural_failure() -> None:
    artifact = json.loads(json.dumps(load(LANES["easter3"])))
    artifact["candidates"].append({
        "atom": "x", "kind": "resolve_vacuity", "approval": {"state": "approved"},
    })
    problems = validate_candidates_artifact(artifact)
    assert any("unreviewed" in p for p in problems)


def test_out_of_vocabulary_kind_is_structural_failure() -> None:
    artifact = json.loads(json.dumps(load(LANES["easter3"])))
    artifact["candidates"].append({
        "atom": "x", "kind": "auto_fix", "approval": {"state": "unreviewed"},
    })
    problems = validate_candidates_artifact(artifact)
    assert any("vocabulary" in p for p in problems)


def _walk_path_refs(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "path" and isinstance(v, str):
                out.append(v)
            else:
                _walk_path_refs(v, out)
    elif isinstance(node, list):
        for x in node:
            _walk_path_refs(x, out)


@pytest.mark.parametrize("lane", sorted(LANES))
def test_all_path_refs_recursive_are_repo_relative_and_stable(lane: str) -> None:
    # every path reference anywhere in the artifact — inputs AND candidates[*].evidence_refs —
    # must be repo-relative: absolute paths break across checkouts, traversal escapes the repo
    artifact = load(LANES[lane])
    paths: list[str] = []
    _walk_path_refs(artifact, paths)
    assert paths, "artifact must carry at least the input binding ref"
    for p in paths:
        assert not p.startswith("/"), f"absolute path ref {p} is not stable across checkouts"
        assert ".." not in p.split("/"), f"traversal in path ref {p}"
        assert "/tmp" not in p and "staging" not in p, f"ephemeral path ref {p}"
        assert p.startswith("scenarios/"), f"path ref {p} must be repo-relative under scenarios/"
        assert (ROOT / p).exists(), f"referenced path {p} must resolve"


def test_reqlinked_derived_candidates_never_claim_contemporaneity() -> None:
    # matrix strict distinction: post-hoc regeneration input means derived candidate
    # evidence is never contemporaneous — the cell must inherit the regeneration provenance
    sys.path.insert(0, str(ROOT))
    try:
        import scripts.evidence_completeness_matrix as matrix_mod  # type: ignore
    except ImportError:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "evidence_completeness_matrix", ROOT / "scripts" / "evidence_completeness_matrix.py")
        matrix_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(matrix_mod)
    matrix = matrix_mod.build_matrix()
    for lane in ("easter3", "payment_ledger", "ymd2ord"):
        cell = matrix["lanes"][lane]["refinement_candidates"]
        assert cell["status"] == "producer_declared"
        assert cell["contemporaneity"] != "contemporaneous", \
            f"{lane}: reqlinked-derived candidates must not claim contemporaneity — inputs are post-hoc regenerations"
        assert "post_hoc" in cell["contemporaneity"] or cell["contemporaneity"] == "not_applicable"
