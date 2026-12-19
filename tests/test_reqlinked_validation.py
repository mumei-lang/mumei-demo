"""Requirement-linked validation regeneration tests (mumei-demo#521).

Pins the honesty invariants of the additive ``*_reqlinked.json`` artifacts:
digest integrity, roll-up presence, fail-closed unlinked requirements, warning
and basis preservation against the untouched originals, no approval inference,
pack wiring, consumer-facing metadata honesty, and matrix consistency. Negative
controls exercise the fail-closed validator behavior on mutated copies — the
committed artifacts themselves are never mutated.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

LANES = {
    "easter3": {
        "dir": ROOT / "scenarios" / "real_migration_easter3",
        "original": "spec_validation_current.json",
        "reqlinked": "spec_validation_current_reqlinked.json",
        "pack_artifact_id": "spec_validation_current_reqlinked",
    },
    "payment_ledger": {
        "dir": ROOT / "scenarios" / "real_migration_payment_ledger",
        "original": "spec_validation_current.json",
        "reqlinked": "spec_validation_current_reqlinked.json",
        "pack_artifact_id": "spec_validation_current_reqlinked",
    },
    "ymd2ord": {
        "dir": ROOT / "scenarios" / "real_migration_ymd2ord",
        "original": "spec_validation_after_epoch_refinement.json",
        "reqlinked": "spec_validation_after_epoch_refinement_reqlinked.json",
        "pack_artifact_id": "spec_validation_after_epoch_refinement_reqlinked",
    },
}

PROVENANCE_KIND = "regeneration_with_traceability"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


R10_APPLICATION = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization" / "application.json"
R7_TRACE_AFTER = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r7-formalization" / "traceability.after.json"
R10_TRACE_BEFORE = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization" / "traceability.before.json"
R10_TRACE_AFTER = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization" / "traceability.after.json"


def validation_trace_input_path(lane_name: str) -> Path:
    """Resolve the byte-state the pinned validation artifacts measured.

    Once the R10 application advances live ymd2ord traceability, the immutable
    R7-era validation artifacts remain bound to their exact post-R7/pre-R10
    input bytes. The path member in those historical artifacts names the
    logical traceability input, not a demand that the advanced live file rewind.
    """
    if lane_name == "ymd2ord" and R10_APPLICATION.is_file():
        return R7_TRACE_AFTER
    return LANES[lane_name]["dir"] / "agent_traceability.json"


def lane(lane_name: str) -> dict:
    cfg = LANES[lane_name]
    return {
        **cfg,
        "original_doc": load(cfg["dir"] / cfg["original"]),
        "reqlinked_doc": load(cfg["dir"] / cfg["reqlinked"]),
        "pack": load(cfg["dir"] / "evidence" / "pack.json"),
    }


def _agent_repo() -> Path | None:
    candidates = []
    if os.environ.get("MUMEI_AGENT_REPO"):
        candidates.append(Path(os.environ["MUMEI_AGENT_REPO"]))
    candidates.append(ROOT.parent / "mumei-agent")
    for candidate in candidates:
        if (candidate / "agent" / "spec_validation.py").is_file():
            return candidate
    return None


def _validate_with_agent(doc: dict) -> list[str]:
    agent_repo = _agent_repo()
    if agent_repo is None:
        pytest.skip("mumei-agent checkout not available")
    sys.path.insert(0, str(agent_repo))
    try:
        from agent.spec_validation import validate_spec_validation_artifact

        return validate_spec_validation_artifact(doc, expect_requirements=True)
    finally:
        sys.path.remove(str(agent_repo))


# --- presence, schema validation and roll-up shape -------------------------


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_reqlinked_artifact_validates_with_requirements(lane_name):
    doc = lane(lane_name)["reqlinked_doc"]
    errors = _validate_with_agent(doc)
    assert errors == [], f"reqlinked artifact must pass the mumei-agent validator: {errors}"


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_rollup_present_and_counts_consistent(lane_name):
    doc = lane(lane_name)["reqlinked_doc"]
    reqs = doc.get("requirements")
    assert reqs, "requirement roll-up must be present"
    summary = doc.get("requirements_summary", {})
    assert summary.get("total") == len(reqs)
    counted = sum(v for k, v in summary.items() if k != "total")
    assert counted == len(reqs), "summary counts must add up to the total"


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_unlinked_requirements_fail_closed_not_established(lane_name):
    doc = lane(lane_name)["reqlinked_doc"]
    unlinked = [r for r in doc["requirements"] if not r.get("linked_atoms")]
    assert unlinked, "lanes have unformalized requirements — the honesty case must be exercised"
    for req in unlinked:
        assert req["validation_rollup"] == "not_established", (
            f"{req['requirement_id']}: a requirement without linked clauses must never silently pass"
        )
        assert "not meaningful" in req.get("note", "")


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_linked_requirements_reference_present_atoms(lane_name):
    doc = lane(lane_name)["reqlinked_doc"]
    atom_names = {a["atom"] for a in doc["atoms"]}
    for req in doc["requirements"]:
        for atom in req.get("linked_atoms", []):
            assert atom in atom_names, f"dangling link {atom} would be an inconsistent evidence chain"
    # and no linked requirement is invalid — the committed chain is consistent
    invalid = [r["requirement_id"] for r in doc["requirements"] if r["validation_rollup"] == "invalid"]
    assert invalid == [], f"committed roll-up must not carry invalid requirements: {invalid}"


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_atom_traceability_statuses_honest(lane_name):
    doc = lane(lane_name)["reqlinked_doc"]
    req_ids = {r["requirement_id"] for r in doc["requirements"]}
    linked_req_atoms = set()
    for req in doc["requirements"]:
        linked_req_atoms.update(req.get("linked_atoms", []))
    for atom in doc["atoms"]:
        trace = atom.get("traceability", {})
        if atom["atom"] in linked_req_atoms:
            assert trace.get("status") == "linked"
            for req_id in trace.get("requirement_ids", []):
                assert req_id in req_ids, "atom must only reference existing requirements"
        else:
            assert trace.get("status") == "not_linked", (
                "atoms no requirement claims must stay honestly unlinked"
            )


# --- preservation against the untouched originals ---------------------------


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_atoms_identical_modulo_traceability(lane_name):
    ctx = lane(lane_name)
    original_atoms = ctx["original_doc"]["atoms"]
    new_atoms = ctx["reqlinked_doc"]["atoms"]
    assert len(original_atoms) == len(new_atoms)
    for old, new in zip(original_atoms, new_atoms):
        old_stripped = {k: v for k, v in old.items() if k != "traceability"}
        new_stripped = {k: v for k, v in new.items() if k != "traceability"}
        assert json.dumps(old_stripped, sort_keys=True) == json.dumps(new_stripped, sort_keys=True), (
            "solver/deterministic evidence must reproduce exactly — statuses are recomputed, never rewritten"
        )


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_summary_adequacy_extraction_limitations_preserved(lane_name):
    ctx = lane(lane_name)
    for key in ("summary", "adequacy", "extraction_limitations"):
        assert json.dumps(ctx["original_doc"].get(key), sort_keys=True) == json.dumps(
            ctx["reqlinked_doc"].get(key), sort_keys=True
        ), f"{key} must be preserved exactly — no warning suppression, no basis laundering"


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_original_artifact_untouched(lane_name):
    ctx = lane(lane_name)
    # the original keeps its contemporaneous/reconstruction provenance — no rewrite
    original_kind = ctx["original_doc"]["validation_provenance"]["kind"]
    assert original_kind in {"contemporaneous", "historical_reconstruction"}
    # and the pack digest of the original still matches its committed bytes
    original_id = ctx["pack_artifact_id"].replace("_reqlinked", "")
    entry = next(a for a in ctx["pack"]["artifacts"] if a["id"] == original_id)
    digest = hashlib.sha256((ROOT / entry["path"]).read_bytes()).hexdigest()
    assert digest == entry["sha256"], "original artifact bytes must be untouched"


def test_easter3_warning_preserved_in_rollup():
    doc = lane("easter3")["reqlinked_doc"]
    statuses = {a["status"] for a in doc["atoms"]}
    assert "warning" in statuses, "the vacuity warning must survive regeneration"
    warning_reqs = [r for r in doc["requirements"] if r["validation_rollup"] == "warning"]
    assert warning_reqs, "formally linked requirements must roll up the warning, not launder it"
    for req in warning_reqs:
        assert req["validation_rollup"] != "valid"


# --- approval inference prohibition -----------------------------------------


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_no_approval_inference(lane_name):
    ctx = lane(lane_name)
    doc = ctx["reqlinked_doc"]
    curated = load(validation_trace_input_path(lane_name))
    curated_rows = {r["requirement_id"]: r for r in curated["requirements"]}
    for req in doc["requirements"]:
        row = curated_rows[req["requirement_id"]]
        # approval state is echoed from the curated input, never inferred
        assert req.get("approval_state") == row.get("approval", {}).get("state")
        assert req.get("traceability_status") == row.get("status")
    # unreviewed requirements stay unreviewed even when validation is clean
    for req in doc["requirements"]:
        if req.get("approval_state") == "unreviewed":
            assert req["validation_rollup"] in {"valid", "warning", "unknown", "not_established"}, (
                "validation outcome must never upgrade approval — the roll-up vocabulary has no approval state"
            )


def test_ymd2ord_historical_validation_input_is_exact_disclosed_chain_state():
    assert R10_APPLICATION.is_file()
    assert R10_TRACE_BEFORE.read_bytes() == R7_TRACE_AFTER.read_bytes()
    live = LANES["ymd2ord"]["dir"] / "agent_traceability.json"
    assert live.read_bytes() == R10_TRACE_AFTER.read_bytes()
    assert validation_trace_input_path("ymd2ord") == R7_TRACE_AFTER

    app = load(R10_APPLICATION)
    binding = app["validation_chain"]["historical_traceability_input_binding"]
    historical_sha256 = hashlib.sha256(R7_TRACE_AFTER.read_bytes()).hexdigest()
    assert binding["path_semantics"] == "logical_input_name"
    assert binding["sha256_semantics"] == "exact_validation_time_input_bytes"
    assert binding["byte_state_sha256"] == historical_sha256
    affected = {entry["path"]: entry for entry in binding["affected_validation_artifacts"]}
    primary = LANES["ymd2ord"]["reqlinked"]
    adjacent = "spec_validation_r7_adjacent_reqlinked.json"
    for artifact_name in (primary, adjacent):
        artifact_rel = f"scenarios/real_migration_ymd2ord/{artifact_name}"
        artifact = LANES["ymd2ord"]["dir"] / artifact_name
        assert artifact_rel in affected
        assert affected[artifact_rel]["sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
        trace_ref = load(artifact)["validation_provenance"]["inputs"]["traceability"]
        assert trace_ref["path"] == "scenarios/real_migration_ymd2ord/agent_traceability.json"
        assert trace_ref["sha256"] == historical_sha256


def test_missing_historical_byte_state_does_not_rebind_regeneration_to_live(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("reqlinked_generator_for_chain_state_test", ROOT / "scripts" / "generate_reqlinked_validation.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    r10_application = tmp_path / "proofs/human-decision-application/ymd2ord-r10-formalization/application.json"
    r10_application.parent.mkdir(parents=True)
    r10_application.write_text("{}\n")
    lane_dir = tmp_path / "scenarios/real_migration_ymd2ord"
    lane_dir.mkdir(parents=True)
    live = lane_dir / "agent_traceability.json"
    live.write_text("{}\n")
    monkeypatch.setattr(module, "ROOT", tmp_path)
    resolved = module._ymd2ord_r7_chain_trace_input(lane_dir)
    assert resolved == tmp_path / "proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json"
    assert resolved != live
    assert not resolved.is_file(), "the missing byte-state path must surface as a read failure instead of silently using live bytes"


# --- provenance honesty ------------------------------------------------------


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_regeneration_provenance_explicit(lane_name):
    ctx = lane(lane_name)
    prov = ctx["reqlinked_doc"].get("validation_provenance", {})
    assert prov.get("kind") == PROVENANCE_KIND
    note = prov.get("note", "")
    assert "post-hoc" in note and "never hand-authored" in note
    assert "internal-consistency evidence only" in note
    inputs = prov.get("inputs", {})
    for key in ("spec", "traceability", "original_validation"):
        assert key in inputs, f"provenance must pin the {key} input"
        pinned = inputs[key]
        input_path = validation_trace_input_path(lane_name) if key == "traceability" else ROOT / pinned["path"]
        actual = hashlib.sha256(input_path.read_bytes()).hexdigest()
        assert actual == pinned["sha256"], f"{key} digest binding must match the resolved validation input bytes"


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_spec_source_path_repo_relative(lane_name):
    doc = lane(lane_name)["reqlinked_doc"]
    path = doc["spec_source"]["path"]
    assert not path.startswith("/"), "machine-absolute paths are not portable evidence"
    assert path.startswith("scenarios/")
    assert (ROOT / path).is_file()


# --- pack wiring and consumer-facing honesty --------------------------------


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_reqlinked_wired_in_pack(lane_name):
    ctx = lane(lane_name)
    entry = next((a for a in ctx["pack"]["artifacts"] if a["id"] == ctx["pack_artifact_id"]), None)
    assert entry is not None, "reqlinked artifact must be wired into the pack"
    assert entry["edge_class"] == "content_identity"
    assert entry["producer_classification"] == "content_identity"
    digest = hashlib.sha256((ROOT / entry["path"]).read_bytes()).hexdigest()
    assert digest == entry["sha256"]
    note = entry.get("producer_metadata_note", "")
    assert "internal-consistency" in note and "never approval" in note, (
        "consumer-facing metadata must bound the claim honestly"
    )


@pytest.mark.parametrize("lane_name", sorted(LANES))
def test_pack_orders_reqlinked_after_original(lane_name):
    ctx = lane(lane_name)
    ids = [a["id"] for a in ctx["pack"]["artifacts"]]
    original_id = ctx["pack_artifact_id"].replace("_reqlinked", "")
    assert ids.index(ctx["pack_artifact_id"]) == ids.index(original_id) + 1


# --- negative controls on mutated copies -------------------------------------


def _mutated(doc: dict, mutate) -> dict:
    copy = json.loads(json.dumps(doc))
    mutate(copy)
    return copy


def test_dangling_atom_link_is_invalid_at_generation():
    # the fail-closed guarantee for dangling links lives in the mumei-agent
    # roll-up construction: links pointing at atoms absent from the validation
    # input must roll up invalid, never silent
    agent_repo = _agent_repo()
    if agent_repo is None:
        pytest.skip("mumei-agent checkout not available")
    sys.path.insert(0, str(agent_repo))
    try:
        from agent.spec_validation import _apply_traceability
    finally:
        sys.path.remove(str(agent_repo))
    atom_entries = [{"atom": "real_atom", "status": "valid", "traceability": {"status": "not_linked"}}]
    artifact: dict = {}
    traceability = {
        "schema": "mumei-agent.requirement-traceability/v1",
        "requirements": [
            {
                "requirement_id": "REQ-X",
                "status": "approved",
                "linked_clauses": [{"atom": "nonexistent_atom"}],
            }
        ],
    }
    _apply_traceability(atom_entries, artifact, traceability)
    req = artifact["requirements"][0]
    assert req["validation_rollup"] == "invalid", "dangling links must fail closed as invalid"
    assert "absent from validation input" in req.get("note", "")
    # the real atom must not be linked to a requirement whose only link dangled
    assert atom_entries[0]["traceability"]["status"] == "not_linked"


def test_artifact_validator_rejects_inconsistent_rollup_shape():
    doc = lane("easter3")["reqlinked_doc"]

    def corrupt(copy):
        copy["requirements"] = "not-a-list"

    errors = _validate_with_agent(_mutated(doc, corrupt))
    assert errors, "malformed roll-up shape must fail validation"


def test_missing_rollup_rejected_when_traceability_present():
    doc = lane("easter3")["reqlinked_doc"]

    def strip(copy):
        copy.pop("requirements", None)
        copy.pop("requirements_summary", None)

    errors = _validate_with_agent(_mutated(doc, strip))
    assert any("roll-up" in e for e in errors), "linked atoms without a roll-up must be rejected"


def test_unknown_atom_status_rejected():
    doc = lane("payment_ledger")["reqlinked_doc"]

    def corrupt(copy):
        copy["atoms"][0]["status"] = "approved"  # approval vocabulary must never enter validation

    errors = _validate_with_agent(_mutated(doc, corrupt))
    assert errors, "approval vocabulary smuggled into atom status must fail closed"


def test_unlinked_requirement_cannot_claim_valid():
    # even if a mutated artifact claims valid for a clause-less requirement,
    # the committed artifacts themselves must never exhibit that shape
    for lane_name in sorted(LANES):
        doc = lane(lane_name)["reqlinked_doc"]
        for req in doc["requirements"]:
            if not req.get("linked_atoms"):
                assert req["validation_rollup"] != "valid"


def test_terminal_absence_classes_not_in_atom_statuses():
    for lane_name in sorted(LANES):
        doc = lane(lane_name)["reqlinked_doc"]
        for atom in doc["atoms"]:
            assert atom["status"] in {"valid", "warning", "unknown", "not_checkable", "invalid"}


# --- matrix consistency -------------------------------------------------------


def test_matrix_still_loads_lane_cells():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import evidence_completeness_matrix as matrix
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    for lane_name, dir_name in [("easter3", "real_migration_easter3"), ("ymd2ord", "real_migration_ymd2ord")]:
        cells = matrix.lane_cells(ROOT / "scenarios" / dir_name)
        cell = cells["specification_validation"]
        assert cell["status"] == "established_finite", (
            f"{lane_name}: the validation cell must stay live after adding reqlinked artifacts"
        )


# --- reproducibility ----------------------------------------------------------


def test_generator_check_mode_reproduces_committed_artifacts():
    if os.environ.get("REQLINKED_REPRODUCE") != "1":
        pytest.skip("slow solver re-execution — opt in with REQLINKED_REPRODUCE=1")
    if _agent_repo() is None:
        pytest.skip("mumei-agent checkout not available")
    import subprocess

    result = subprocess.run(
        [sys.executable, "scripts/generate_reqlinked_validation.py", "--check"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"committed artifacts must reproduce exactly: {result.stderr[-400:]}"


# --- documentation -------------------------------------------------------------


def test_decision_document_covers_before_epoch_gap():
    doc = (ROOT / "docs" / "analysis" / "2026-12-04-requirement-linked-validation-regeneration.md").read_text(
        encoding="utf-8"
    )
    assert "additive regeneration" in doc
    assert "fabricate" in doc, "the before-epoch fabrication hazard must be documented"
    assert "internal-consistency evidence only" in doc
    # ymd2ord before-epoch has no reqlinked artifact — documented as permanent
    before_reqlinked = LANES["ymd2ord"]["dir"] / "spec_validation_before_epoch_refinement_reqlinked.json"
    assert not before_reqlinked.exists(), "before-spec bytes are unrecoverable — regeneration would fabricate input"
    assert "never retained" in doc or "unrecoverable" in doc


# --- scoped adjacent-date validation for REQ-R7 (mumei-demo#961) --------------

ADJACENT_REQLINKED = LANES["ymd2ord"]["dir"] / "spec_validation_r7_adjacent_reqlinked.json"


def load_adjacent() -> dict:
    return load(ADJACENT_REQLINKED)


def test_adjacent_reqlinked_validates_exact_req_r7_scope():
    doc = load_adjacent()
    errors = _validate_with_agent(doc)
    assert errors == [], f"adjacent scoped artifact must pass the mumei-agent validator: {errors}"
    assert [atom["atom"] for atom in doc["atoms"]] == ["adjacent_epoch_day"]
    assert doc["atoms"][0]["status"] == "valid"
    assert doc["atoms"][0]["traceability"]["status"] == "linked"
    assert [req["requirement_id"] for req in doc["requirements"]] == ["REQ-R7"]
    assert doc["requirements"][0]["validation_rollup"] == "valid"
    assert doc["requirements_summary"] == {"total": 1, "valid": 1}


def test_primary_ymd2ord_scopes_req_r7_out_with_machine_readable_coverage():
    doc = lane("ymd2ord")["reqlinked_doc"]
    assert all(req["requirement_id"] != "REQ-R7" for req in doc["requirements"])
    scope = doc["validation_provenance"]["inputs"]["traceability_scope"]
    assert scope["kind"] == "atom_subset_matching_validation_input"
    excluded = {item["requirement_id"]: item for item in scope["excluded_requirements"]}
    assert excluded["REQ-R7"]["reason"] == "linked atoms outside validation input: adjacent_epoch_day"
    assert excluded["REQ-R7"]["covered_by"] == "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json"


def test_adjacent_scoped_provenance_pins_validation_basis():
    doc = load_adjacent()
    prov = doc["validation_provenance"]
    assert prov["kind"] == "scoped_validation_with_traceability"
    assert "never hand-authored" in prov["note"]
    assert "not approval" in prov["note"] and "host semantic equivalence" in prov["note"]
    inputs = prov["inputs"]
    for key in (
        "spec", "traceability", "formalization_candidate", "dependency_contract",
        "dependency_proof_certificate", "adjacent_proof_certificate",
    ):
        assert key in inputs
        input_path = validation_trace_input_path("ymd2ord") if key == "traceability" else ROOT / inputs[key]["path"]
        actual = hashlib.sha256(input_path.read_bytes()).hexdigest()
        assert actual == inputs[key]["sha256"], f"{key} digest binding must match resolved validation input bytes"
    assert inputs["traceability_scope"]["included_requirement_ids"] == ["REQ-R7"]


def test_adjacent_reqlinked_pack_entry_after_primary():
    ctx = lane("ymd2ord")
    ids = [a["id"] for a in ctx["pack"]["artifacts"]]
    primary = ids.index("spec_validation_after_epoch_refinement_reqlinked")
    adjacent = ids.index("spec_validation_r7_adjacent_reqlinked")
    assert adjacent == primary + 1
    entry = ctx["pack"]["artifacts"][adjacent]
    digest = hashlib.sha256((ROOT / entry["path"]).read_bytes()).hexdigest()
    assert digest == entry["sha256"]
    assert "never approval" in entry["producer_metadata_note"]
    assert "host equivalence" in entry["producer_metadata_note"]
