"""mumei-demo#531: deterministic refinement-candidate evidence in the migration lanes.

Candidates are review prompts derived by the deterministic mumei-agent machinery —
never approval, never adoption, never correctness/adequacy evidence, never proof a
validation warning was resolved. These tests pin digest integrity, reproducibility,
vocabulary, fail-closed behavior and the absence of approval inference.

Import structure follows tests/test_reqlinked_validation.py: the evidence-contract CI
job checks out mumei-demo only, so mumei-agent symbols are imported lazily inside a
helper that skips agent-dependent tests when the checkout is absent. Artifact, digest,
path-scan and matrix tests run in every environment.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

LANES = {
    "easter3": ROOT / "scenarios" / "real_migration_easter3",
    "payment_ledger": ROOT / "scenarios" / "real_migration_payment_ledger",
    "ymd2ord": ROOT / "scenarios" / "real_migration_ymd2ord",
}


def load(lane_dir: Path) -> dict:
    return json.loads((lane_dir / "spec_refinement_candidates.json").read_text(encoding="utf-8"))


def _agent_repo() -> Path | None:
    candidates = []
    if os.environ.get("MUMEI_AGENT_REPO"):
        candidates.append(Path(os.environ["MUMEI_AGENT_REPO"]))
    candidates.append(ROOT.parent / "mumei-agent")
    for c in candidates:
        if (c / "agent" / "spec_refinement_candidates.py").exists():
            return c
    return None


def _agent_symbols() -> dict:
    agent_repo = _agent_repo()
    if agent_repo is None:
        pytest.skip("mumei-agent checkout not available")
    sys.path.insert(0, str(agent_repo))
    try:
        from agent.spec_refinement_candidates import (
            BOUNDARY,
            CANDIDATE_KINDS,
            SCHEMA,
            build_candidates_artifact,
            validate_candidates_artifact,
        )
    finally:
        sys.path.remove(str(agent_repo))
    return {
        "BOUNDARY": BOUNDARY,
        "CANDIDATE_KINDS": CANDIDATE_KINDS,
        "SCHEMA": SCHEMA,
        "build_candidates_artifact": build_candidates_artifact,
        "validate_candidates_artifact": validate_candidates_artifact,
    }


@pytest.mark.parametrize("lane", sorted(LANES))
def test_artifact_exists_with_pinned_schema(lane: str) -> None:
    artifact = load(LANES[lane])
    assert artifact["schema"] == "mumei-agent.spec-refinement-candidates/v1"
    assert artifact["generation_status"] in ("complete", "not_established")
    assert "boundary" in artifact


@pytest.mark.parametrize("lane", sorted(LANES))
def test_artifact_passes_canonical_structural_validation(lane: str) -> None:
    validate = _agent_symbols()["validate_candidates_artifact"]
    problems = validate(load(LANES[lane]))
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
    # the generator needs the mumei-agent machinery; the evidence-contract CI job
    # checks out mumei-demo only, so skip there — canonical regeneration coverage
    # runs in the demo job where the sibling checkout exists
    if _agent_repo() is None:
        pytest.skip("mumei-agent checkout not available — canonical reproduction runs in the demo job")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_refinement_candidates.py"), "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, f"--check must be clean: {result.stderr}"


def test_regeneration_is_byte_deterministic(tmp_path) -> None:
    build = _agent_symbols()["build_candidates_artifact"]
    lane_dir = LANES["easter3"]
    committed = (lane_dir / "spec_refinement_candidates.json").read_bytes()
    artifact = build(
        validation_path=lane_dir / "spec_validation_current_reqlinked.json",
        created_at="2026-12-03",
    )

    def strip_paths(node):
        if isinstance(node, dict):
            return {k: (None if k == "path" else strip_paths(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [strip_paths(x) for x in node]
        return node

    committed_doc = json.loads(committed)
    # candidate content must be identical modulo path relativization (absolute in the
    # raw build, repo-relative in the committed artifact); full byte equality including
    # paths is pinned by the --check reproduction test above
    assert strip_paths(artifact["candidates"]) == strip_paths(committed_doc["candidates"])
    assert artifact["generation_status"] == committed_doc["generation_status"]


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
    kinds = _agent_symbols()["CANDIDATE_KINDS"]
    for lane_dir in LANES.values():
        artifact = load(lane_dir)
        blob = json.dumps(artifact).lower()
        for smuggle in ('"adopted"', '"approved"', '"actor"', "implementation_correctness", "semantic_equivalence proof"):
            assert smuggle not in blob, f"approval/adoption smuggling in {lane_dir.name}"
        for cand in artifact["candidates"]:
            assert cand["kind"] in kinds
            assert cand["approval"] == {"state": "unreviewed"}
            assert set(cand["approval"]) == {"state"}, "approval.actor or deeper nesting is smuggling"


def test_boundary_text_pins_never_adopted_never_approval() -> None:
    boundary = _agent_symbols()["BOUNDARY"]
    for lane_dir in LANES.values():
        artifact = load(lane_dir)
        assert artifact["boundary"] == boundary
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
    build = _agent_symbols()["build_candidates_artifact"]
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    artifact = build(validation_path=bad, created_at="2026-12-03")
    assert artifact["generation_status"] == "not_established"
    assert artifact["candidates"] == []
    assert "fails closed" in artifact["generation_note"]


def test_missing_validation_fails_closed(tmp_path) -> None:
    build = _agent_symbols()["build_candidates_artifact"]
    artifact = build(validation_path=tmp_path / "absent.json", created_at="2026-12-03")
    assert artifact["generation_status"] == "not_established"
    assert artifact["candidates"] == []


def test_solver_limitation_never_produces_spec_edit(tmp_path) -> None:
    build = _agent_symbols()["build_candidates_artifact"]
    validation = tmp_path / "v.json"
    validation.write_text(json.dumps({
        "atoms": [{"atom": "a1", "checks": {"postcondition_vacuity": {"status": "not_checkable", "basis": "solver"}}}],
    }), encoding="utf-8")
    artifact = build(validation_path=validation, created_at="2026-12-03")
    kinds = [c["kind"] for c in artifact["candidates"]]
    assert kinds == ["solver_limitation_no_candidate"]
    assert all(c["proposed_clause_text"] is None for c in artifact["candidates"])


def test_vacuity_never_fabricates_clause_text(tmp_path) -> None:
    build = _agent_symbols()["build_candidates_artifact"]
    validation = tmp_path / "v.json"
    validation.write_text(json.dumps({
        "atoms": [{"atom": "a1", "checks": {"postcondition_vacuity": {"status": "warning", "basis": "solver"}}}],
    }), encoding="utf-8")
    artifact = build(validation_path=validation, created_at="2026-12-03")
    assert len(artifact["candidates"]) == 1
    cand = artifact["candidates"][0]
    assert cand["kind"] == "resolve_vacuity"
    assert cand["proposed_clause_text"] is None


def test_approval_smuggling_is_structural_failure() -> None:
    validate = _agent_symbols()["validate_candidates_artifact"]
    artifact = load(LANES["easter3"])
    smuggled = json.loads(json.dumps(artifact))
    if smuggled["candidates"]:
        smuggled["candidates"][0]["approval_actor"] = "human reviewer"
    else:
        smuggled["candidates"].append({
            "atom": "x", "kind": "resolve_vacuity", "approval": {"state": "unreviewed"},
            "approvedBy": "someone",
        })
    problems = validate(smuggled)
    assert problems, "approval smuggling must be a structural validation failure"


def test_wrong_approval_state_is_structural_failure() -> None:
    validate = _agent_symbols()["validate_candidates_artifact"]
    artifact = json.loads(json.dumps(load(LANES["easter3"])))
    artifact["candidates"].append({
        "atom": "x", "kind": "resolve_vacuity", "approval": {"state": "approved"},
    })
    problems = validate(artifact)
    assert any("unreviewed" in p for p in problems)


def test_out_of_vocabulary_kind_is_structural_failure() -> None:
    validate = _agent_symbols()["validate_candidates_artifact"]
    artifact = json.loads(json.dumps(load(LANES["easter3"])))
    artifact["candidates"].append({
        "atom": "x", "kind": "auto_fix", "approval": {"state": "unreviewed"},
    })
    problems = validate(artifact)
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


def test_workflow_wires_reproduction_into_agent_checkout_lane() -> None:
    # workflow-shape regression for #537: the post-#536 gap was that no CI lane both
    # checked out mumei-agent AND ran this file — the tests were silently CI-dead.
    # text-based structural assertions pin the wiring so it can never silently
    # become unwired again, without adding a yaml dependency for one test
    text = (ROOT / ".github" / "workflows" / "integration.yml").read_text(encoding="utf-8")
    lines = text.splitlines()

    # locate the demo job block (2-space indented job key at column 2, ends at next job key)
    def _job_block(name: str) -> list[str]:
        start_idx = next(i for i, line in enumerate(lines) if line == f"  {name}:")
        end = next(
            (i for i in range(start_idx + 1, len(lines)) if lines[i].startswith("  ") and not lines[i].startswith("   ") and lines[i].strip().endswith(":")),
            len(lines),
        )
        return lines[start_idx:end]

    demo = _job_block("demo")
    demo_text = "\n".join(demo)

    # 1. a step in the demo job runs this test file with pytest
    assert any(
        "test_refinement_candidates" in line and "pytest" in line for line in demo
    ), "no demo-job step runs tests/test_refinement_candidates.py — canonical reproduction would be CI-dead"

    # 2. the reproduction step binds MUMEI_AGENT_REPO within its env block —
    # structurally: MUMEI_AGENT_REPO appears between the step header and its run line
    step_idx = next(i for i, line in enumerate(demo) if "refinement-candidates reproduction" in line.lower())
    step_lines = demo[step_idx:step_idx + 15]
    env_idx = next((i for i, line in enumerate(step_lines) if "MUMEI_AGENT_REPO" in line), None)
    run_idx = next((i for i, line in enumerate(step_lines) if "test_refinement_candidates" in line), None)
    assert env_idx is not None and run_idx is not None and env_idx < run_idx, (
        "the reproduction step must bind MUMEI_AGENT_REPO before its pytest run or every agent-dependent test skips"
    )

    # 3. the demo job actually checks out mumei-agent somewhere upstream
    assert "mumei-agent" in demo_text and "checkout" in demo_text, (
        "demo job never checks out mumei-agent — MUMEI_AGENT_REPO would point at nothing"
    )

    # 4. evidence-contract must not claim this coverage while lacking the sibling checkout
    evidence = "\n".join(_job_block("evidence-contract"))
    evidence_checks_out_agent = "mumei-agent" in evidence and "checkout" in evidence
    assert not evidence_checks_out_agent, (
        "if evidence-contract ever checks out mumei-agent, the skip-by-design reasoning must be revisited"
    )
