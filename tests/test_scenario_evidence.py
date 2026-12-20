from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from scenario_evidence import (  # noqa: E402
    aggregate_evidence, capture_identities, load_result, render_evidence,
)


@pytest.fixture
def model_evidence(evidence):
    data, _, snapshot, root = evidence
    (root / "model.lean").write_text("theorem model_property : True := trivial\n")
    model = {"schema": "mumei-demo.independent-model/v1", "status": "passed",
             "axiom_allowlist": ["Classical.choice", "Quot.sound", "propext"],
             "inputs": {"model.lean": hashlib.sha256((root / "model.lean").read_bytes()).hexdigest()},
             "theorems": {"model_property": {"status": "passed", "axioms": [], "disallowed": []}}}
    data["evidence_requirements"]["artifacts"] = ["model.json", "model.lean"]
    data["evidence_requirements"]["independent_models"] = [{"step": "verify", "report": "model.json",
        "required_theorems": ["model_property"], "sources": ["model.lean"]}]

    def save():
        (root / "model.json").write_text(json.dumps(model))
        snapshot()

    save()
    return data, model, save, root


def test_independent_model_proofs_remain_separate_from_grades_and_finite_observations(model_evidence):
    data, _, _, root = model_evidence
    data["evidence_summary"] = aggregate_evidence(data, root)
    assert data["evidence_summary"]["status"] == "satisfied"
    model = data["evidence_summary"]["independent_models"][0]
    assert model["theorem_count"] == 1
    assert not {"effective_grade", "evidence_kind", "lean_verified"} & set(model)
    rendered = render_evidence(data)
    assert "Independent Lean model proofs (not implementation correspondence)" in rendered
    assert "Execution observations (not formal proof)" in rendered
    assert "not Python correspondence or an application grade" in rendered


@pytest.mark.parametrize("field,value", [
    ("schema", "future"), ("status", "error"), ("status", True),
    ("axiom_allowlist", ["sorryAx"]), ("inputs", {}), ("inputs", []),
    ("inputs", {"model.lean": "wrong"}), ("theorems", {}), ("theorems", []),
    ("theorems", {"other": {"status": "passed", "axioms": [], "disallowed": []}}),
    ("theorems", {"model_property": {"status": "rejected", "axioms": [], "disallowed": []}}),
    ("theorems", {"model_property": {"status": "passed", "axioms": ["sorryAx"], "disallowed": []}}),
    ("theorems", {"model_property": {"status": "passed", "axioms": [], "disallowed": ["sorryAx"]}}),
    ("theorems", {"model_property": {"status": "passed", "axioms": None, "disallowed": []}}),
    ("theorems", {"model_property": {"status": "passed", "axioms": [{}], "disallowed": []}}),
    ("theorems", {"model_property": None}),
])
def test_invalid_model_semantics_fail_even_with_recaptured_identities(model_evidence, field, value):
    data, model, save, root = model_evidence
    model[field] = value
    save()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("name", ["model.json", "model.lean"])
@pytest.mark.parametrize("action", ["delete", "replace"])
def test_reopening_rechecks_model_report_and_source_identities(model_evidence, name, action):
    data, _, _, root = model_evidence
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    if action == "delete":
        (root / name).unlink()
    else:
        (root / name).write_text("replacement")
    assert load_result(root / "result.json")["overall_status"] == "FAIL"


@pytest.mark.parametrize("field,value", [
    ("step", "unknown"), ("report", "../outside.json"), ("report", None),
    ("required_theorems", []), ("required_theorems", [None]),
    ("required_theorems", ["Model.safety", "Model.safety"]),
    ("sources", []), ("sources", ["model.lean", "model.lean"]),
    ("sources", ["../model.lean"]), ("extra", "unknown"),
])
def test_invalid_model_selectors_fail_closed(model_evidence, field, value):
    data, _, save, root = model_evidence
    data["evidence_requirements"]["independent_models"][0][field] = value
    save()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("status", ["REJECTED", "SKIPPED", "FAIL", "unknown", None])
def test_model_rejection_skip_or_unknown_status_never_counts_as_proof(model_evidence, status):
    data, _, _, root = model_evidence
    data["layers"]["l1_z3"]["steps"][0]["status"] = status
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "required independent model step is not successful" in summary["issues"]
    assert not summary["independent_models"]


def claim(name="clamp_dose", **changes):
    return {
        "atom": name, "effective_grade": "G4", "effective_grade_complete": True,
        "evidence_kind": "z3", "freshness": "fresh", "requires": "x >= 0",
        "ensures": "result <= x", "dependencies": [], "unresolved_dependencies": [],
        "assumed_clauses": [], "content_hash": "content", "proof_hash": "proof", **changes,
    }


@pytest.fixture
def evidence(tmp_path):
    (tmp_path / "correct.mm").write_text("fixture source")
    (tmp_path / "proof.json").write_text(json.dumps({"version": "1.1", "atoms": []}))
    for step in ("verify", "gate"):
        (tmp_path / f"{step}.log").write_text(f"fixture {step}")
    data = {
        "scenario": "fixture", "version": "1.0.0", "overall_status": "PASS",
        "evidence_requirements": {
            "claims": [{"step": "verify", "source": "correct.mm", "atom": "clamp_dose", "minimum_grade": "G4", "require_complete": True}],
            "steps": {"verify": "verify_model", "gate": "gate_model"},
            "charter_steps": ["gate"],
            "declared_assumptions": ["Solver and runner are trusted."],
            "unverified_connections": ["No runtime adapter is verified."],
            "out_of_scope": ["Production deployment."],
        },
        "layers": {"l1_z3": {"status": "PASS", "steps": [
            {"id": "verify", "status": "PASS", "harness_stage": "verify_model", "output_file": "verify.log"},
            {"id": "gate", "status": "PASS", "harness_stage": "gate_model", "output_file": "gate.log"},
        ]}},
        "claim_book": {"entries": [{"step": "verify", "source": str(tmp_path / "correct.mm"), "cert": "proof.json", "file": "book.json", "status": "ok"}]},
        "charter_gate": {"entries": [{"step": "gate", "status": "ok", "gate_status": "pass", "lock_status": "match", "atoms": [{"name": "clamp_dose", "status": "pass", "charter": "dosage"}]}]},
    }
    book = {
        "schema": "mumei.claimbook/v1", "input": str(tmp_path / "correct.mm"),
        "certificate": str(tmp_path / "proof.json"), "certificate_integrity": "match",
        "generator": {"mumei_version": "fixture", "z3_version": "fixture"},
        "trusted_base": {"trusted_atoms": [], "kernel_axioms": []}, "claims": [claim()],
    }

    def snapshot():
        book["summary"] = {
            "total": len(book["claims"]),
            "by_effective_grade": {g: sum(c["effective_grade"] == g for c in book["claims"]) for g in ("G0", "G1", "G2", "G3", "G4", "G5")},
            "by_freshness": {s: sum(c["freshness"] == s for c in book["claims"]) for s in ("fresh", "drifted", "uncertified")},
        }
        (tmp_path / "book.json").write_text(json.dumps(book))
        data["evidence_identities"] = capture_identities(data, tmp_path)
        (tmp_path / "result.json").write_text(json.dumps(data))

    snapshot()
    return data, book, snapshot, tmp_path


def test_report_separates_proof_observations_assumptions_and_connections(evidence):
    data, _, _, root = evidence
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "satisfied"
    assert summary["claims"][0]["evidence_kind"] == "z3"
    assert summary["claims"][0]["observation"]["status"] == "unavailable"
    data["evidence_summary"] = summary
    rendered = render_evidence(data)
    for label in ("Execution observations (not formal proof)", "Declared assumptions (not checked facts)", "Unverified connections", "Out of scope", "Trusted base", "do not establish authenticity"):
        assert label in rendered
    assert str(root) not in rendered
    assert "not an application safety grade" in rendered
    assert "requires" not in summary["declared_assumptions"]


@pytest.mark.parametrize("name", ["correct.mm", "proof.json", "book.json", "verify.log", "gate.log"])
@pytest.mark.parametrize("operation", ["delete", "replace"])
def test_required_artifact_changes_reject_a_previously_successful_report(evidence, name, operation):
    data, _, _, root = evidence
    data["evidence_summary"] = {"status": "satisfied"}
    (root / "result.json").write_text(json.dumps(data))
    if operation == "delete":
        (root / name).unlink()
    else:
        (root / name).write_text("replacement")
    updated = load_result(root / "result.json")
    assert updated["overall_status"] == "FAIL"
    assert updated["evidence_summary"]["status"] == "incomplete"
    assert updated["evidence_summary"]["issues"]


@pytest.mark.parametrize("name", ["charter.lock", "charter.mm", "charter-report.json", "mumei.toml"])
def test_required_charter_inputs_and_reports_are_bound(evidence, name):
    data, _, snapshot, root = evidence
    data["evidence_requirements"]["artifacts"] = [name]
    (root / name).write_text("fixture artifact")
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    (root / name).unlink()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("field,value", [("schema", "mumei.claimbook/v99"), ("certificate_integrity", "mismatch"), ("input", "other.mm"), ("certificate", "other.json"), ("claims", []), ("trusted_base", None), ("generator", None)])
def test_invalid_or_mismatched_books_fail_closed(evidence, field, value):
    data, book, snapshot, root = evidence
    book[field] = value
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("field,value", [("effective_grade", "G3"), ("effective_grade_complete", False), ("freshness", "drifted"), ("freshness", "uncertified"), ("dependencies", "helper"), ("assumed_clauses", "assume true"), ("observation", {"status": "supported"}), ("discrimination", {"status": "discriminating"})])
def test_invalid_or_insufficient_claims_fail_closed(evidence, field, value):
    data, book, snapshot, root = evidence
    book["claims"][0][field] = value
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("name", ["clamp", "Point::clamp_dose", "clamp_dose "])
def test_claim_names_use_exact_not_fuzzy_matching(evidence, name):
    data, _, _, root = evidence
    data["evidence_requirements"]["claims"][0]["atom"] = name
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "required fully qualified claim was not found" in summary["issues"]


def test_evidence_kind_pin_keeps_backend_kinds_distinct(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["evidence_kind"] = "z3"
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    book["claims"][0]["evidence_kind"] = "replay"
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: evidence kind does not match the requirement" in summary["issues"]
    for invalid_pin in (1, "", None):
        requirement["evidence_kind"] = invalid_pin
        assert "invalid claim evidence kind requirement" in aggregate_evidence(data, root)["issues"]


def test_evidence_kind_pin_covers_the_dependency_chain(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["evidence_kind"] = "z3"
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper", effective_grade="G4"))
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    book["claims"][1]["evidence_kind"] = "trusted"
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: evidence kind does not match the requirement" in summary["issues"]


def test_evidence_kind_pin_covers_transitive_dependencies(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["evidence_kind"] = "z3"
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper", dependencies=["leaf"]))
    book["claims"].append(claim("leaf"))
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    book["claims"][2]["evidence_kind"] = "trusted"
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: evidence kind does not match the requirement" in summary["issues"]


def test_dependency_kinds_pin_each_claim_in_a_mixed_chain(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper", evidence_kind="replay"))
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    requirement["dependency_kinds"] = {"clamp_dose": "z3", "helper": "replay"}
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    book["claims"][1]["evidence_kind"] = "trusted"
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: evidence kind does not match the requirement" in summary["issues"]


def test_dependency_kinds_reject_names_outside_the_coverage(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper"))
    snapshot()
    requirement["dependency_kinds"] = {"clamp_dose": "z3", "stray": "z3"}
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: dependency kind requirement names a claim outside the dependency coverage" in summary["issues"]


def test_dependency_kinds_compose_with_the_uniform_pin(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["evidence_kind"] = "z3"
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper"))
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    requirement["dependency_kinds"] = {"helper": "z3"}
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    # The uniform pin still applies to every reachable claim; a per-claim pin
    # adds a constraint, it does not override the uniform one.
    requirement["dependency_kinds"] = {"helper": "replay"}
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: evidence kind does not match the requirement" in summary["issues"]


def test_hash_pins_bind_the_reviewed_producer_output(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["content_hash"] = "content"
    requirement["proof_hash"] = "proof"
    assert aggregate_evidence(data, root)["status"] == "satisfied"
    # A same-atom claim regenerated with different bytes no longer satisfies.
    book["claims"][0]["content_hash"] = "different"
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: claim evidence does not match the pinned producer output" in summary["issues"]
    book["claims"][0]["content_hash"] = "content"
    book["claims"][0]["proof_hash"] = "different"
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


def test_hash_pins_fail_closed_when_the_claim_lacks_the_field(evidence):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["content_hash"] = "content"
    del book["claims"][0]["content_hash"]
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert "correct.mm::clamp_dose: claim evidence does not match the pinned producer output" in summary["issues"]


@pytest.mark.parametrize("key,invalid", [
    ("content_hash", ""), ("content_hash", None), ("content_hash", 7),
    ("proof_hash", ""), ("proof_hash", None),
])
def test_hash_pins_validate_their_shape(evidence, key, invalid):
    data, _, _, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement[key] = invalid
    assert "invalid claim evidence hash requirement" in aggregate_evidence(data, root)["issues"]


@pytest.mark.parametrize("invalid", ["helper", {"helper": ""}, {"helper": None}, {"helper": 7}, {"": "z3"}])
def test_dependency_kinds_validate_their_shape(evidence, invalid):
    data, _, _, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["dependency_kinds"] = invalid
    assert "invalid claim dependency kind requirement" in aggregate_evidence(data, root)["issues"]


def test_duplicate_claims_and_duplicate_json_keys_reject(evidence):
    data, book, snapshot, root = evidence
    book["claims"].append(copy.deepcopy(book["claims"][0]))
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "incomplete"
    (root / "book.json").write_text('{"schema":"mumei.claimbook/v1","schema":"mumei.claimbook/v1"}')
    data["evidence_identities"] = capture_identities(data, root)
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("case", ["direct", "transitive", "cycle", "cycle_missing", "self", "non_exact"])
def test_dependency_closure_terminates_and_distinguishes_incompleteness(evidence, case):
    data, book, snapshot, root = evidence
    top = book["claims"][0]
    if case == "direct":
        top.update(dependencies=["missing"], unresolved_dependencies=["missing"], effective_grade_complete=False)
    elif case == "self":
        top["dependencies"] = [top["atom"]]
    elif case == "non_exact":
        top.update(dependencies=["Point::helper"], effective_grade_complete=False)
        book["claims"].append(claim("Point::helper"))
    else:
        top["dependencies"] = ["helper"]
        helper = claim("helper", dependencies=[top["atom"]] if case.startswith("cycle") else [])
        if case != "cycle":
            helper.update(unresolved_dependencies=["missing"], effective_grade_complete=False)
        book["claims"].append(helper)
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == ("satisfied" if case in {"cycle", "self"} else "incomplete")
    coverage = summary["claims"][0]["dependency_coverage"]
    if case == "direct":
        assert coverage["direct_unresolved_dependencies"] == ["missing"]
    if case in {"transitive", "cycle_missing"}:
        assert coverage["transitive_unresolved_dependencies"] == ["missing"]
        assert coverage["incomplete_dependencies"] == ["helper"]
    assert summary["claims"][0]["effective_grade"] == "G4"


def test_transitive_staleness_and_assumptions_are_not_hidden(evidence):
    data, book, snapshot, root = evidence
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper", freshness="drifted", assumed_clauses=["x >= 0"]))
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert summary["claims"][0]["assumed_clauses"] == {"helper": ["x >= 0"]}


@pytest.mark.parametrize("status", ["weak", "inconclusive", "not_checked", "no_mutants", "discriminating"])
def test_controls_are_not_inferred_from_passing_execution(evidence, status):
    data, book, snapshot, root = evidence
    book["claims"][0]["discrimination"] = {
        "status": status, "tested": 1, "killed": 0 if status == "weak" else 1,
        "survived": 1 if status == "weak" else 0, "unanalyzable": 0,
        "surviving": ["mutant"] if status == "weak" else [],
    }
    snapshot()
    optional = aggregate_evidence(data, root)
    assert optional["status"] == "satisfied"
    assert optional["claims"][0]["discrimination"]["status"] == status
    data["evidence_requirements"]["claims"][0]["require_discriminating"] = True
    assert aggregate_evidence(data, root)["status"] == ("satisfied" if status == "discriminating" else "incomplete")


def test_contradicting_observations_are_not_replaced_by_proof_or_pass(evidence):
    data, book, snapshot, root = evidence
    book["claims"][0]["observation"] = {"status": "contradicted", "supporting": 2, "contradicting": 1, "neutral": 0}
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert summary["claims"][0]["observation"]["contradicting"] == 1
    assert summary["claims"][0]["effective_grade"] == "G4"


@pytest.mark.parametrize("mutation", ["missing_step", "missing_stage", "skip", "fail", "missing_gate", "unknown_gate", "gate_fail", "empty_atoms", "duplicate_step", "duplicate_gate", "duplicate_book", "duplicate_requirement", "optional_claim", "empty_requirements", "unknown_config", "bad_identities"])
def test_required_stages_and_gates_cannot_be_waived(evidence, mutation):
    data, _, _, root = evidence
    steps = data["layers"]["l1_z3"]["steps"]
    gate = data["charter_gate"]["entries"][0]
    config = data["evidence_requirements"]
    if mutation == "missing_step":
        steps.pop()
    elif mutation == "missing_stage":
        steps[0].pop("harness_stage")
    elif mutation in {"skip", "fail"}:
        steps[1]["status"] = "SKIPPED" if mutation == "skip" else "FAIL"
    elif mutation == "missing_gate":
        data.pop("charter_gate")
    elif mutation == "unknown_gate":
        gate["status"] = "unavailable"
    elif mutation == "gate_fail":
        gate["gate_status"] = "fail"
    elif mutation == "empty_atoms":
        gate["atoms"] = []
    elif mutation == "duplicate_step":
        steps.append(copy.deepcopy(steps[0]))
    elif mutation == "duplicate_gate":
        data["charter_gate"]["entries"].append(copy.deepcopy(gate))
    elif mutation == "duplicate_book":
        data["claim_book"]["entries"].append(copy.deepcopy(data["claim_book"]["entries"][0]))
    elif mutation == "duplicate_requirement":
        config["claims"].append(copy.deepcopy(config["claims"][0]))
    elif mutation == "optional_claim":
        config["claims"][0]["optional"] = True
    elif mutation == "empty_requirements":
        config["claims"] = []
    elif mutation == "unknown_config":
        config["ignore_missing"] = True
    else:
        data["evidence_identities"] = []
    config["out_of_scope"].append("Ignore missing required evidence.")
    assert aggregate_evidence(data, root)["status"] == "incomplete"


@pytest.mark.parametrize("path", ["../external.mm", "/external.mm", "", "invalid\0path"])
def test_source_and_artifact_paths_cannot_escape_the_report(evidence, path):
    data, _, _, root = evidence
    data["evidence_requirements"]["artifacts"] = [path]
    assert aggregate_evidence(data, root)["status"] == "incomplete"


def test_symlink_escape_is_rejected(evidence):
    data, _, _, root = evidence
    outside = root.parent / "outside-evidence"
    outside.write_text("outside")
    (root / "escape").symlink_to(outside)
    data["evidence_requirements"]["artifacts"] = ["escape"]
    assert aggregate_evidence(data, root)["status"] == "incomplete"


def test_output_is_stable_and_existing_failure_is_preserved(evidence):
    data, _, snapshot, root = evidence
    first = aggregate_evidence(data, root)
    data["evidence_identities"] = dict(reversed(list(data["evidence_identities"].items())))
    assert json.dumps(first) == json.dumps(aggregate_evidence(data, root))
    data["overall_status"] = "FAIL"
    snapshot()
    assert load_result(root / "result.json")["overall_status"] == "FAIL"
    data["evidence_requirements"]["claims"][0]["minimum_grade"] = "G1"
    assert aggregate_evidence(data, root)["requirements_sha256"] != first["requirements_sha256"]


def test_legacy_result_remains_unchanged(tmp_path):
    data = {"scenario": "legacy", "overall_status": "PASS", "layers": {}}
    (tmp_path / "result.json").write_text(json.dumps(data))
    assert load_result(tmp_path / "result.json") == data
    assert render_evidence(data) == ""


@pytest.fixture
def external_claim(tmp_path):
    recorded, current = tmp_path / "recorded", tmp_path / "current"
    recorded.mkdir()
    current.mkdir()
    claim_path = recorded / "claim.json"
    result = tmp_path / "result.json"
    inputs = {name: f"current/{name}.json" for name in ("artifact", "toolchain", "options", "profile")}
    key = {}
    for name, path in inputs.items():
        raw = f'{{"{name}": true}}\r\n'.encode()
        (tmp_path / path).write_bytes(raw)
        key[f"{name}_sha256"] = hashlib.sha256(raw).hexdigest()
    claim = {
        "schema": "mumei.external-check-claim/v1", "check": "translator_acceptance",
        "freshness_key": key, "provenance": {"report_sha256": "f" * 64},
        "reported_outcome": "passed",
    }
    data = {
        "scenario": "external", "overall_status": "PASS", "layers": {},
        "external_check": {"claim": "recorded/claim.json", "current_inputs": inputs},
        "external_check_freshness": {"status": "freshness_only", "reported_outcome": "forged"},
    }
    claim_path.write_text(json.dumps(claim))
    result.write_text(json.dumps(data))
    return result, claim_path, claim, data


@pytest.mark.parametrize("outcome", ["passed", "failed", "inconclusive"])
def test_external_match_is_historical_in_cli_and_markdown(external_claim, outcome):
    import jsonschema
    from dashboard.cli_report import render
    from generate_report import render_scenario_markdown

    result, claim_path, claim, _ = external_claim
    claim["reported_outcome"] = outcome
    claim_path.write_text(json.dumps(claim))
    schema = Path(__file__).resolve().parents[1] / "schemas/external-check-claim.schema.json"
    jsonschema.Draft202012Validator(json.loads(schema.read_bytes())).validate(claim)
    loaded = load_result(result)
    assert loaded["external_check_freshness"] == {
        "status": "freshness_only", "check": "translator_acceptance",
        "reported_outcome": outcome, "provenance": claim["provenance"],
    }
    for rendered in (render(loaded), render_scenario_markdown(loaded, result.parent)):
        assert "Previously reported outcome: " + outcome in rendered
        assert "The check was not rerun; this is not proof or a verdict." in rendered
        assert "forged" not in rendered
    assert loaded["overall_status"] == "PASS"
    assert "evidence_summary" not in loaded


@pytest.mark.parametrize("changed", [
    ["artifact"], ["toolchain"], ["options"], ["profile"], ["artifact", "toolchain", "options", "profile"],
])
def test_external_changed_bytes_exclude_historical_outcome(external_claim, changed):
    result, claim_path, _, data = external_claim
    before = claim_path.read_bytes()
    for dimension in changed:
        path = result.parent / data["external_check"]["current_inputs"][dimension]
        path.write_bytes(path.read_bytes() + b" ")
    loaded = load_result(result)
    assert loaded["external_check_freshness"] == {
        "status": "stale", "check": "translator_acceptance", "changed_dimensions": changed,
    }
    rendered = render_evidence(loaded)
    assert "Changed dimensions: " + ", ".join(changed) in rendered
    assert "Previously reported outcome" not in rendered
    assert claim_path.read_bytes() == before


@pytest.mark.parametrize("update", [
    {"schema": "future"}, {"check": "FAKE_SECRET"}, {"reported_outcome": ["passed"]},
    {"provenance": {}}, {"provenance": {"report_sha256": "A" * 64}},
    {"provenance": {"report_sha256": "a" * 64 + "\n"}},
    {"freshness_key": {"artifact_sha256": "A" * 64}},
    {"current_inputs": {}},
])
def test_invalid_external_claim_never_projects_outcome(external_claim, update):
    result, claim_path, claim, _ = external_claim
    claim_path.write_text(json.dumps(claim | update))
    loaded = load_result(result)
    assert loaded["external_check_freshness"] == {"status": "unavailable"}
    assert loaded["overall_status"] == "PASS"
    assert "no outcome shown" in render_evidence(loaded)
    assert "FAKE_SECRET" not in render_evidence(loaded)


@pytest.mark.parametrize("invalid", [
    "missing_claim", "missing_input", "duplicate_key", "oversized_claim", "escape",
    "null", "symlink_escape", "symlink_inside", "claim_as_input", "missing_dimension",
])
def test_external_selection_fails_closed(external_claim, invalid):
    result, claim_path, _, data = external_claim
    config = data["external_check"]
    inputs = config["current_inputs"]
    if invalid == "missing_claim":
        claim_path.unlink()
    elif invalid == "missing_input":
        (result.parent / inputs["profile"]).unlink()
    elif invalid == "duplicate_key":
        claim_path.write_text('{"FAKE_SECRET": 0, "FAKE_SECRET": 1}')
    elif invalid == "oversized_claim":
        claim_path.write_bytes(claim_path.read_bytes() + b" " * (64 * 1024))
    elif invalid == "escape":
        inputs["profile"] = "../outside"
    elif invalid == "null":
        data["external_check"] = None
    elif invalid in {"symlink_escape", "symlink_inside"}:
        link = result.parent / "symlink.json"
        link.symlink_to(Path(__file__).resolve() if invalid == "symlink_escape" else result.parent / inputs["profile"])
        inputs["profile"] = link.name
    elif invalid == "missing_dimension":
        del inputs["profile"]
    else:
        inputs["profile"] = config["claim"]
    result.write_text(json.dumps(data))
    loaded = load_result(result)
    assert loaded["external_check_freshness"] == {"status": "unavailable"}
    assert loaded["overall_status"] == "PASS"
    assert "FAKE_SECRET" not in render_evidence(loaded)


def test_external_claim_never_changes_required_evidence(evidence, external_claim):
    data, _, snapshot, root = evidence
    result, _, _, annotated = external_claim
    assert result.parent == root
    data["external_check"] = annotated["external_check"]
    snapshot()
    satisfied = load_result(result)
    assert satisfied["external_check_freshness"]["status"] == "freshness_only"
    assert satisfied["evidence_summary"]["status"] == "satisfied"
    assert satisfied["evidence_summary"]["claims"][0]["effective_grade"] == "G4"
    (root / "proof.json").unlink()
    incomplete = load_result(result)
    assert incomplete["external_check_freshness"] == satisfied["external_check_freshness"]
    assert incomplete["evidence_summary"]["status"] == "incomplete"
    assert incomplete["overall_status"] == "FAIL"


def test_stale_claim_cannot_reappear_via_cached_artifact_preview(external_claim):
    result, claim_path, claim, data = external_claim
    alias = result.parent / "claim.proof.json"
    alias.hardlink_to(claim_path)
    data["artifact_payloads"] = {"recorded/./claim.json": claim, alias.name: claim, "other.json": {"value": 1}}
    data["artifacts"] = list(data["artifact_payloads"])
    result.write_text(json.dumps(data))
    (result.parent / "current/profile.json").write_bytes(b"changed")
    loaded = load_result(result)
    assert loaded["external_check_freshness"]["status"] == "stale"
    assert loaded["artifact_payloads"] == {"other.json": {"value": 1}}
    assert loaded["artifacts"] == data["artifacts"]
    alias.unlink()
    assert load_result(result)["artifact_payloads"] == {"other.json": {"value": 1}}
    assert json.loads(result.read_bytes())["artifact_payloads"]["recorded/./claim.json"] == claim


def test_markdown_cli_summary_and_highlights_share_revalidation(evidence, tmp_path):
    from generate_report import render_scenario_markdown, write_summary, write_highlights
    from dashboard.cli_report import render

    data, _, _, root = evidence
    report = load_result(root / "result.json")
    assert "Required evidence: **satisfied**" in render_scenario_markdown(report, root)
    assert "Unverified connections" in render(report)
    assert "TRUSTLESS" not in render(report)
    assert "LIMITED MODEL EVIDENCE" in render(report)
    reports = root / "reports" / "fixture" / "latest"
    reports.parent.mkdir(parents=True)
    reports.symlink_to(root, target_is_directory=True)
    (root / "proof.json").unlink()
    updated = load_result(root / "result.json")
    assert "Required evidence: **incomplete**" in render(updated)
    assert write_summary(root / "reports", root / "summary.md", ["fixture"], True) == 0
    assert write_highlights(root, root / "reports", root / "highlights.md", ["fixture"], True) == 0
    assert "| `fixture` | FAIL |" in (root / "summary.md").read_text()
    assert "required evidence **incomplete**" in (root / "summary.md").read_text()
    assert "Required scenario evidence: incomplete" in (root / "highlights.md").read_text()


def test_unknown_certificate_version_and_malformed_bytes_are_rejected(evidence):
    data, _, _, root = evidence
    (root / "proof.json").write_text('{"version":"future"}')
    data["evidence_identities"] = capture_identities(data, root)
    assert aggregate_evidence(data, root)["status"] == "incomplete"
    (root / "book.json").write_bytes(b"\xff")
    data["evidence_identities"] = capture_identities(data, root)
    assert aggregate_evidence(data, root)["status"] == "incomplete"


def test_dependency_grade_cannot_be_hidden_by_a_higher_claim_grade(evidence):
    data, book, snapshot, root = evidence
    book["claims"][0]["dependencies"] = ["helper"]
    book["claims"].append(claim("helper", effective_grade="G1", evidence_kind="trusted"))
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "incomplete"
    assert summary["claims"][0]["effective_grade"] == "G4"


def test_same_named_claims_from_other_sources_do_not_satisfy_a_selector(evidence):
    data, _, _, root = evidence
    data["claim_book"]["entries"][0]["source"] = str(root / "another.mm")
    assert aggregate_evidence(data, root)["status"] == "incomplete"


def test_unsupported_summary_cannot_override_artifact_evidence(evidence):
    data, _, snapshot, root = evidence
    data["evidence_summary"] = {"schema": "future/v99", "status": "satisfied"}
    data["evidence_requirements"]["claims"][0]["atom"] = "missing"
    snapshot()
    assert load_result(root / "result.json")["evidence_summary"]["status"] == "incomplete"


@pytest.mark.parametrize("field", ["evidence_requirements", "evidence_identities"])
def test_deleted_evidence_metadata_does_not_turn_a_result_into_legacy_success(evidence, field):
    data, _, _, root = evidence
    data.pop(field)
    (root / "result.json").write_text(json.dumps(data))
    assert load_result(root / "result.json")["overall_status"] == "FAIL"


@pytest.mark.parametrize("complete", [None, True, False])
@pytest.mark.parametrize("transitive", [False, True])
def test_g0_cannot_waive_missing_dependency_evidence(evidence, complete, transitive):
    data, book, snapshot, root = evidence
    requirement = data["evidence_requirements"]["claims"][0]
    requirement["minimum_grade"] = "G0"
    if complete is None:
        requirement.pop("require_complete")
    else:
        requirement["require_complete"] = complete
    top = book["claims"][0]
    top.update(dependencies=["helper" if transitive else "missing"], effective_grade_complete=False)
    if transitive:
        book["claims"].append(claim("helper", dependencies=["missing"], effective_grade_complete=False))
    snapshot()
    assert aggregate_evidence(data, root)["status"] == "incomplete"


def test_deep_dependency_chains_do_not_use_recursive_walks(evidence):
    data, book, snapshot, root = evidence
    book["claims"][0]["dependencies"] = ["helper_0"]
    book["claims"].extend(claim(f"helper_{i}", dependencies=[f"helper_{i+1}"] if i < 1099 else []) for i in range(1100))
    snapshot()
    summary = aggregate_evidence(data, root)
    assert summary["status"] == "satisfied"
    assert len(summary["claims"][0]["dependency_coverage"]["reachable"]) == 1101


def test_dashboard_data_reader_revalidates_artifacts_without_running_ui(evidence, monkeypatch):
    import runpy
    import types

    monkeypatch.setitem(sys.modules, "streamlit", types.ModuleType("streamlit"))
    namespace = runpy.run_path(str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py"))
    _, _, _, root = evidence
    read = namespace["load_json"]
    assert read(root / "result.json")["evidence_summary"]["status"] == "satisfied"
    (root / "proof.json").unlink()
    assert read(root / "result.json")["overall_status"] == "FAIL"
    legacy = {"scenario": "legacy", "overall_status": "PASS"}
    (root / "legacy.json").write_text(json.dumps(legacy))
    assert read(root / "legacy.json") == legacy
