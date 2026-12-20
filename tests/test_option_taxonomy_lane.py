"""Cross-repo example for the #1827 option, runtime, and policy layers."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_completeness_matrix as matrix
import option_taxonomy_lane as lane

FIXTURES = ROOT / "tests" / "fixtures" / "option-taxonomy"
GENERATED_DOC = ROOT / "docs" / "WORKFLOW_LANE_BINDING.md"
V0_LAYOUT = ROOT / "docs" / "schemas" / "evidence-completeness-matrix-v0.md"
PRODUCER_MAPPING = {"schema_version": "mumei.option-surface-mapping/v1", "mapping_revision": "2026-12-20.1"}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def binding() -> dict:
    return lane.load_binding()


def test_workflow_step_binding_is_independent_of_command_spelling(binding, tmp_path):
    yaml = pytest.importorskip("yaml", reason="PyYAML is installed by the Contract Vocabulary lane")
    upstream = lane.load_upstream()
    lane.validate_binding(binding, upstream)
    workflow = yaml.safe_load((ROOT / binding["source"]["workflow"]).read_text(encoding="utf-8"))
    step = lane.resolve_workflow_step(binding, workflow)
    step["run"] = "python3 -m renamed_matrix_runner"
    assert lane.resolve_workflow_step(binding, workflow) is step
    assert lane.validate_binding(binding, upstream) is None
    canary = tmp_path / "would-be-created-by-shell"
    step["run"] = f"touch '{canary}'"
    assert lane.resolve_workflow_step(binding, workflow) is step
    assert not canary.exists()


def test_bound_workflow_publishes_matrix_for_inspection(binding):
    yaml = pytest.importorskip("yaml", reason="PyYAML is installed by the Contract Vocabulary lane")
    source = binding["source"]
    workflow = yaml.safe_load((ROOT / source["workflow"]).read_text(encoding="utf-8"))
    step = lane.resolve_workflow_step(binding, workflow)
    steps = workflow["jobs"][source["job_id"]]["steps"]
    uploads = [
        candidate["with"] for candidate in steps[steps.index(step) + 1:]
        if candidate.get("uses", "").startswith("actions/upload-artifact@")
        and candidate.get("with", {}).get("name") == "evidence-completeness-matrix"
    ]
    assert len(uploads) == 1
    assert uploads[0]["path"] == "${{ runner.temp }}/evidence-matrix.json"
    assert uploads[0]["if-no-files-found"] == "error"


def test_bound_workflow_triggers_on_matrix_inputs(binding):
    yaml = pytest.importorskip("yaml", reason="PyYAML is installed by the Contract Vocabulary lane")
    workflow = yaml.load((ROOT / binding["source"]["workflow"]).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    matrix_paths = {
        "scripts/evidence_completeness_matrix.py",
        "scripts/formalization_support.py",
        "scripts/narrow_domain.py",
        "scripts/native_chain_coverage.py",
        "scripts/reformulate.py",
        "scripts/run_decision_rehearsal.py",
        "scripts/validate_decision_record.py",
        *(f"{directory.relative_to(ROOT).as_posix()}/**" for directory in matrix.LANES.values()),
    }
    triggers = workflow["on"]
    assert triggers["push"]["paths"] == triggers["pull_request"]["paths"]
    for event in ("pull_request", "push"):
        assert triggers[event]["branches"] == ["main"]
        assert matrix_paths <= set(triggers[event]["paths"])


@pytest.mark.parametrize(("jobs", "error"), [
    ({"renamed-job": {"steps": []}}, "job is missing"),
    ({"scenario-contracts": {"steps": [None]}}, "malformed steps"),
    ({"scenario-contracts": {"steps": [{"id": "renamed-step", "run": "make report"}]}}, "step is missing"),
    ({"scenario-contracts": {"steps": [{"id": "evidence-matrix", "run": " "}]}}, "not a run step"),
    ({"scenario-contracts": {"steps": [{"id": "evidence-matrix", "run": True}]}}, "not a run step"),
    ({"scenario-contracts": {"steps": [{"id": "evidence-matrix", "uses": "actions/checkout@v7"}]}}, "not a run step"),
    ({"scenario-contracts": {"steps": [{"id": "evidence-matrix", "run": "make report"}] * 2}}, "ambiguous"),
])
def test_workflow_binding_rejects_missing_ambiguous_or_malformed_steps(binding, jobs, error):
    with pytest.raises(ValueError, match=error):
        lane.resolve_workflow_step(binding, {"jobs": jobs})


@pytest.mark.parametrize(("patch", "error"), [
    ({"capability_id": "new_capability"}, "unknown canonical capability ID"),
    ({"capability_id": "python3 scripts/evidence_completeness_matrix.py"}, "unknown canonical capability ID"),
    ({"execution_lane_instance_id": "evidence-matrix"}, "unknown canonical lane ID"),
    ({"execution_lane_instance_id": "python3 scripts/evidence_completeness_matrix.py"}, "unknown canonical lane ID"),
    ({"execution_lane_instance_id": "verify-main"}, "does not belong"),
    ({"effect_facets": ["artifact_output.new_facet"]}, "canonical effect facets"),
    ({"effect_facets": ["artifact_output.evidence_emission", "artifact_output.evidence_emission"]}, "canonical effect facets"),
    ({"evidence_identity_roles": ["none"]}, "roles do not match"),
    ({"schema_version": "mumei-demo.workflow-lane-binding/v2"}, "schema_version"),
    ({"taxonomy_ref": {"taxonomy_revision": "future"}}, "taxonomy_ref"),
    ({"capability_contract_ref": {"contract_revision": "future"}}, "capability_contract_ref"),
    ({"source": {"run": "make report"}}, "source or revision"),
    ({"raw_value": "unexpected"}, "malformed workflow binding"),
    ({"mapping_revision": " "}, "source or revision"),
])
def test_binding_rejects_unknown_or_malformed_metadata(binding, patch, error):
    with pytest.raises(ValueError, match=error):
        lane.validate_binding(binding | patch, lane.load_upstream())


@pytest.mark.parametrize(("key", "value"), [
    ("workflow", "/etc/passwd"),
    ("workflow", ".github/workflows/../fixture.yml"),
    ("workflow", ".github/workflows/a.yml\n"),
    ("step_id", " `text` "),
    ("job_id", ""),
])
def test_binding_source_cannot_escape_its_identifier_fields(binding, key, value):
    binding["source"][key] = value
    with pytest.raises(ValueError, match="source or revision"):
        lane.validate_binding(binding, lane.load_upstream())


def test_binding_rejects_duplicate_json_keys(tmp_path):
    path = tmp_path / "binding.json"
    path.write_text('{"source": {"step_id": "old", "step_id": "new"}}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate workflow binding key"):
        lane.load_binding(path)


def test_changed_vendor_bytes_fail_closed(tmp_path, monkeypatch):
    copy = tmp_path / lane.UPSTREAM_PATH.name
    copy.write_bytes(lane.UPSTREAM_PATH.read_bytes() + b"\n")
    monkeypatch.setattr(lane, "UPSTREAM_PATH", copy)
    with pytest.raises(ValueError, match="pinned mumei option contract subset has changed"):
        lane.load_upstream()


def test_vendor_subset_matches_pinned_upstream_source():
    repo = ROOT.parent / "mumei"
    if not (repo / ".git").exists():
        pytest.skip("optional sibling mumei checkout is not present")
    upstream = lane.load_upstream()
    revision = subprocess.run(
        ["git", "-C", repo, "cat-file", "-e", f"{upstream['commit']}^{{commit}}"],
        capture_output=True,
    )
    if revision.returncode != 0:
        pytest.skip("optional sibling mumei checkout does not have the pinned commit")
    refs = [upstream["taxonomy_ref"], upstream["capability_contract_ref"]]
    artifacts = []
    for ref in refs:
        path = ref["path"]
        data = subprocess.check_output(["git", "-C", repo, "show", f"{upstream['commit']}:{path}"])
        assert hashlib.sha256(data).hexdigest() == upstream["source_sha256"][path]
        artifact = json.loads(data)
        assert all(artifact[key] == value for key, value in ref.items() if key != "path")
        artifacts.append(artifact)
    taxonomy, contract = artifacts
    assert contract["taxonomy_ref"] == {key: value for key, value in refs[0].items() if key != "path"}
    assert "workflow_lane" in {row["id"] for row in taxonomy["surface_kinds"]}
    for key, rows in {
        "effect_facets": {row["facet_id"]: row["evidence_identity_role"] for row in taxonomy["effect_facets"]},
        "capabilities": {row["capability_id"]: row["version"] for row in contract["capabilities"]},
        "lane_bindings": {row["execution_lane_instance_id"]: row["capability_id"] for row in contract["lane_bindings"]},
    }.items():
        assert upstream[key] == {selected: rows[selected] for selected in upstream[key]}
    raw_mapping = subprocess.check_output([
        "git", "-C", repo, "show", f"{upstream['commit']}:inventory/mumei-option-surface-mapping.v1.json",
    ])
    producer_mapping = json.loads(raw_mapping)
    assert {key: producer_mapping[key] for key in PRODUCER_MAPPING} == PRODUCER_MAPPING


def evaluate_example(runtime, atom, policy, upstream) -> str:
    """Illustrative pin comparison, not a certificate or outcome validator."""
    if "evidence_generation" not in atom:
        return "unknown_generation"
    generation = atom["evidence_generation"]
    if not isinstance(generation, dict) or generation.get("schema") != "mumei.evidence-generation/v1":
        return "unsupported_generation"
    if set(generation) != {"schema", "semantic_model", "additional_checks", "assurance_checks", "execution_envelope"}:
        return "unsupported_generation"
    envelope = generation["execution_envelope"]
    if (
        not isinstance(envelope, dict) or set(envelope) != {"status", "detail"}
        or envelope["status"] != "deferred" or not isinstance(envelope["detail"], str)
        or not envelope["detail"].strip()
    ):
        return "unsupported_generation"
    if (
        runtime["schema"] != "mumei.runtime-effective-configuration/v1"
        or runtime["static_mapping"] != PRODUCER_MAPPING
        or runtime["taxonomy"] != {
            key: value for key, value in upstream["taxonomy_ref"].items() if key != "path"
        }
        or not runtime["coverage"]["complete_for_slice"]
        or runtime["coverage"]["unmapped_evidence_affecting_surfaces"]
    ):
        return "unsupported_runtime"
    try:
        for item in [runtime["lane_binding"], *runtime["lanes"]]:
            lane.resolve_lane(item["capability_id"], item["execution_lane_instance_id"], upstream)
    except ValueError:
        return "unsupported_runtime"
    settings = {}
    seen_facets = set()
    for item in runtime["effective_settings"]:
        facet = item["facet_id"]
        if (
            facet not in upstream["effect_facets"] or facet in seen_facets
            or item["applicability_state"] not in {"applicable", "not_applicable", "not_evaluated", "feature_not_executed"}
            or item["execution_state"] not in {"resolved", "not_applicable", "not_evaluated", "feature_not_executed"}
        ):
            return "unsupported_runtime"
        seen_facets.add(facet)
        if item["applicability_state"] == "applicable" and item["execution_state"] == "resolved":
            settings[facet] = item["value"]
    matching_atoms = [item for item in runtime["atoms"] if item["atom_index"] == atom["atom_index"]]
    if len(matching_atoms) != 1:
        return "unsupported_runtime"
    facts = matching_atoms[0]
    timeout = facts["solver_timeout"]["effective_ms"]
    if facts["solver_timeout"]["resolution_state"] != "resolved" or type(timeout) is not int or timeout < 1:
        return "unsupported_runtime"
    semantic_model = {key: value["value"]["value"] for key, value in facts["semantic_model"].items()}
    checks = facts["assurance_checks"]
    if semantic_model != generation["semantic_model"]:
        return "inconsistent_generation"
    for section, key in (("additional_checks", "fixed_width_overflow_check"), ("assurance_checks", "vacuity_check")):
        recorded = generation[section]
        effective = checks[key]["value"]
        if not isinstance(recorded, dict) or set(recorded) != {key} or type(recorded[key]) is not bool:
            return "unsupported_generation"
        if recorded[key] is not effective:
            return "inconsistent_generation"
    strict_imports = settings.get("trust_admission.strict_imports", {})
    if (
        semantic_model != policy["semantic_model"]
        or (policy["require_strict_imports"] and (
            not isinstance(strict_imports, dict)
            or strict_imports.get("kind") != "boolean" or strict_imports.get("value") is not True
        ))
        or timeout > policy["max_effective_solver_timeout_ms"]
    ):
        return "policy_mismatch"
    return "matches_consumer_requirements"


def consume_example(runtime, atom, policy, binding, projection, guidance, upstream) -> dict:
    lane.validate_binding(binding, upstream)
    return {
        "producer_runtime": runtime,
        "static_mapping": binding,
        "consumer_policy": {"inputs": policy, "evaluation": evaluate_example(runtime, atom, policy, upstream)},
        "curated_guidance": guidance,
        "outcome_projection": projection,
    }


def test_cross_repo_consumer_keeps_layers_separate(binding):
    upstream = lane.load_upstream()
    runtime = load(FIXTURES / "mumei-runtime.json")
    atom = load(FIXTURES / "mumei-atom-generation.json")
    policy = load(FIXTURES / "consumer-policy.json")
    projection = load(FIXTURES / "outcome-projection.json")
    guidance = (FIXTURES / "adoption-guidance.md").read_text(encoding="utf-8")
    view = consume_example(runtime, atom, policy, binding, projection, guidance, upstream)
    assert "**Report first:**" in view["curated_guidance"]
    assert view["static_mapping"]["surface_kind"] == "workflow_lane"
    assert view["consumer_policy"] == {"inputs": policy, "evaluation": "matches_consumer_requirements"}

    facts = view["producer_runtime"]["atoms"][0]
    assert facts["semantic_model"]["f64_model"]["value"]["value"] == "exact_rational"
    assert facts["semantic_model"]["f64_model"]["provenance_kind"] == "default"
    assert facts["assurance_checks"]["vacuity_check"]["value"] is False
    settings = {item["facet_id"]: item for item in runtime["effective_settings"]}
    assert settings["trust_admission.strict_imports"]["provenance_kind"] == "profile_expansion"
    assert settings["solver_resource.timeout"]["provenance_kind"] == "explicit_cli"
    assert facts["solver_timeout"]["effective_ms"] == 1234
    assert evaluate_example(runtime, atom, policy, upstream) == "matches_consumer_requirements"
    assert evaluate_example(
        runtime | {"consumer_acceptance": "accepted"}, atom,
        policy | {"max_effective_solver_timeout_ms": 1000}, upstream,
    ) == "policy_mismatch"
    settings["trust_admission.strict_imports"]["execution_state"] = "not_evaluated"
    assert evaluate_example(runtime, atom, policy, upstream) == "policy_mismatch"

    assert runtime["lane_binding"]["execution_lane_instance_id"] == "verify-main"
    assert runtime["lanes"][1]["execution_state"] == "feature_not_executed"
    outcome = view["outcome_projection"]
    artifact_facts = outcome["artifact_lane_facts"]
    assert artifact_facts["artifacts"][0]["state"] == "missing_before_row_generation"
    assert artifact_facts["lanes"] == [{
        "lane_id": binding["execution_lane_instance_id"],
        "execution_state": "not_run",
        "row_claim_outcome_effect": "none",
        "failure_classes": ["artifact_missing"],
    }]
    assert outcome["row_facts"] == []
    assert outcome["consumer_evaluation"]["trust_admission"] == "not_evaluated"
    assert outcome["consumer_evaluation"]["validation_outcome"] == "fail_closed"


@pytest.mark.parametrize(("generation", "expected"), [
    ({}, "unknown_generation"),
    ({"evidence_generation": None}, "unsupported_generation"),
    ({"evidence_generation": {"schema": "mumei.evidence-generation/v99"}}, "unsupported_generation"),
])
def test_unknown_generation_is_not_promoted_to_default_mode(generation, expected):
    runtime = load(FIXTURES / "mumei-runtime.json")
    policy = load(FIXTURES / "consumer-policy.json")
    assert evaluate_example(runtime, {"atom_index": 0} | generation, policy, lane.load_upstream()) == expected


def test_unknown_semantic_extension_and_unmapped_runtime_fail_closed():
    runtime = load(FIXTURES / "mumei-runtime.json")
    atom = load(FIXTURES / "mumei-atom-generation.json")
    policy = load(FIXTURES / "consumer-policy.json")
    upstream = lane.load_upstream()
    atom["evidence_generation"]["new_semantic_field"] = True
    assert evaluate_example(runtime, atom, policy, upstream) == "unsupported_generation"
    del atom["evidence_generation"]["new_semantic_field"]
    runtime["coverage"]["unmapped_evidence_affecting_surfaces"].append("unmapped")
    assert evaluate_example(runtime, atom, policy, upstream) == "unsupported_runtime"


@pytest.mark.parametrize("envelope", [
    {"status": "resolved", "detail": "producer claims policy was satisfied"},
    {"status": "deferred", "detail": ""},
    {"status": "deferred", "detail": "non-normative", "extra_semantic_metadata": True},
])
def test_execution_envelope_cannot_replace_runtime_facts(envelope):
    atom = load(FIXTURES / "mumei-atom-generation.json")
    atom["evidence_generation"]["execution_envelope"] = envelope
    assert evaluate_example(
        load(FIXTURES / "mumei-runtime.json"), atom,
        load(FIXTURES / "consumer-policy.json"), lane.load_upstream(),
    ) == "unsupported_generation"


@pytest.mark.parametrize(("setting_value", "generation_value", "expected"), [
    ({"kind": "boolean", "value": True}, True, "inconsistent_generation"),
    ({"kind": "boolean", "value": True}, 0, "unsupported_generation"),
    ({"kind": "integer", "value": 1}, False, "policy_mismatch"),
    ({"kind": "boolean", "value": 1}, False, "policy_mismatch"),
    (None, False, "policy_mismatch"),
])
def test_fixture_does_not_coerce_conflicting_assurance_or_trust_facts(setting_value, generation_value, expected):
    runtime = load(FIXTURES / "mumei-runtime.json")
    atom = load(FIXTURES / "mumei-atom-generation.json")
    runtime["effective_settings"][1]["value"] = setting_value
    atom["evidence_generation"]["assurance_checks"]["vacuity_check"] = generation_value
    assert evaluate_example(
        runtime, atom, load(FIXTURES / "consumer-policy.json"), lane.load_upstream(),
    ) == expected


@pytest.mark.parametrize(("section", "patch"), [
    ("static_mapping", {"mapping_revision": "future"}),
    ("lane_binding", {"execution_lane_instance_id": "spell-a-command"}),
    ("setting", {"facet_id": "solver_resource.timeout"}),  # duplicate of the timeout setting
    ("setting", {"facet_id": "trust_admission.unknown_setting"}),
    ("setting", {"applicability_state": "unknown"}),
    ("setting", {"execution_state": "future"}),
    ("timeout", {"resolution_state": "not_evaluated"}),
    ("timeout", {"effective_ms": True}),
    ("timeout", {"effective_ms": 0}),
])
def test_producer_runtime_cannot_satisfy_policy_with_unsupported_facts(section, patch):
    runtime = load(FIXTURES / "mumei-runtime.json")
    sections = {
        "static_mapping": runtime["static_mapping"],
        "lane_binding": runtime["lane_binding"],
        "setting": runtime["effective_settings"][1],
        "timeout": runtime["atoms"][0]["solver_timeout"],
    }
    sections[section].update(patch)
    assert evaluate_example(
        runtime, load(FIXTURES / "mumei-atom-generation.json"),
        load(FIXTURES / "consumer-policy.json"), lane.load_upstream(),
    ) == "unsupported_runtime"


def test_matrix_layout_drift_is_explicit_and_not_projected():
    documented = V0_LAYOUT.read_text(encoding="utf-8").split("- `dimensions`", 1)[1].split("- `lanes`", 1)[0]
    canon = re.findall(r"`([a-z_]+)`", documented)
    current = matrix.build_matrix()
    assert current["schema"] == "mumei-demo.evidence-completeness-matrix/v0"
    assert len(canon) == 9
    assert len(current["dimensions"]) == 12
    assert set(current["dimensions"]) - set(canon) == {
        "consumer_recheck", "business_approval", "review_preparation",
    }
    assert set(canon) <= set(current["dimensions"])
    assert "Upstream drift / out of scope" in (FIXTURES / "README.md").read_text(encoding="utf-8")
    assert load(FIXTURES / "outcome-projection.json")["row_facts"] == []


def test_generated_doc_and_fixture_outputs_do_not_leak_environment(binding, monkeypatch, tmp_path):
    sentinel = b"fake-option-taxonomy-secret-canary-for-tests"
    canary_env = dict.fromkeys(("OPENAI_API_KEY", "MUMEI_REGISTRY_TOKEN"), sentinel.decode("ascii"))
    for name, value in canary_env.items():
        monkeypatch.setenv(name, value)
    upstream = lane.load_upstream()
    rendered = lane.render_binding(binding, upstream).encode()
    artifact = tmp_path / "evidence-matrix.json"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evidence_completeness_matrix.py"), "--json-out", str(artifact)],
        capture_output=True, env=canary_env,
    )
    artifact_bytes = artifact.read_bytes() if artifact.exists() else b""
    if sentinel in result.stdout + result.stderr + rendered + GENERATED_DOC.read_bytes() + artifact_bytes:
        pytest.fail("generated output contains the secret canary", pytrace=False)
    for path in [*lane.CONTRACT_DIR.rglob("*.*"), *FIXTURES.rglob("*.*")]:
        if path.is_file() and sentinel in path.read_bytes():
            pytest.fail(f"committed input contains the secret canary: {path.name}", pytrace=False)
    assert result.returncode == 0
    assert rendered == GENERATED_DOC.read_bytes()
    assert load(artifact) == matrix.build_matrix()
