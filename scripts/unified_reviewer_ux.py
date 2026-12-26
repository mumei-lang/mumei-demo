#!/usr/bin/env python3
"""Review explicitly selected, recorded Mumei evidence without executing it."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import option_taxonomy_lane as taxonomy
import run_verified_kernel_benchmarks as benchmark
from build_intent_traceability import CANONICAL_STATUSES
from build_intent_traceability import SCHEMA as HONESTY_SCHEMA
from evidence_completeness_matrix import CELL_STATUSES, DIMENSIONS, LANES
from evidence_completeness_matrix import NATIVE_SCHEMA as MATRIX_NATIVE_SCHEMA
from evidence_completeness_matrix import RELEASE_SCHEMA as MATRIX_RELEASE_SCHEMA
from evidence_completeness_matrix import SCHEMA as MATRIX_SCHEMA
from evidence_containment import OverwriteConflict, SymlinkTargetRefused, atomic_write_bytes, read_source_problem
from human_intake import PROVENANCE_SCHEMA, TERMINAL_STATES, validate_provenance
from io_behavioral_refinement_concrete import Event, Trace
from native_chain_coverage import SCHEMA as CHAIN_SCHEMA
from native_chain_coverage import STAGES
from run_io_behavioral_refinement import CONTROL_COUNT, PROFILE, check_trace, project_failure_mapping
from run_io_behavioral_refinement import REPORT_SCHEMA as IO_SCHEMA

SCHEMA = "mumei-demo.unified-reviewer-ux/v1"
RUNTIME_SCHEMA = "mumei.runtime-effective-configuration/v1"
RECHECK_SCHEMA = "mumei.native-machine-tv-recheck-report/v1"
CLAIMBOOK_SCHEMA = "mumei.claimbook/v1"
MATRIX_VERSIONS = (MATRIX_SCHEMA, MATRIX_NATIVE_SCHEMA, MATRIX_RELEASE_SCHEMA)
MAX_BYTES = 32 * 1024 * 1024
HEX = re.compile(r"[0-9a-f]{64}")
LAYERS = ("checked", "assumed", "unchecked", "not_established")
PRIMARY_KINDS = (
    "proof_certificate", "runtime_config", "scenario_result", "evidence_matrix",
    "io_behavioral_refinement", "verified_kernel_benchmarks", "machine_tv", "human_intake",
)
KINDS = (*PRIMARY_KINDS, "claim_book", "workflow_lane_binding", "verify_cert_policy", "coverage_honesty")
GRADES = tuple(f"G{i}" for i in range(6))
FRESHNESS = ("fresh", "drifted", "uncertified")
STEP_STATES = ("PASS", "CERTIFIED", "REJECTED", "SKIPPED", "FAIL")
INJECTION = {
    "consumer_verdict", "overall_verdict", "bypass_policy", "trusted_override", "self_certified_pass",
    "consumer_policy_evaluation", "review_ready",
}
TRUST_KINDS = ("trusted_atom", "assume", "assumed_clause", "extern_ffi", "skip", "lean_axiom")
IO_CASES = ("empty", "normal", "abort_first", "abort_after_line", "abort_before_eof")
SCENARIO_LAYERS = set("""
    l1_attempt l1_audit l1_ci_reference l1_inventory l1_planning l1_spec_health l1_summaries
    l1_z3 l2_agent l2_audit l2_migrate l3_heal l3_lean l3_migrate
""".split())
MACHINE_ASSUMPTIONS = {
    "machine_code_callee_saved_preservation_assumed_for_external_callees",
    "machine_code_tv_mxcsr_control_state", "machine_code_tv_nan_payload_bits",
    "machine_code_tv_sysv_memory_class_aggregate_abi",
}
MACHINE_CHECKS = set("""
    artifact_semantics claim_truth file_identity freshness function_count function_coverage
    hir_llvm_model_correspondence llvm_ir_object_equivalence object_call_edge_correspondence
    object_link_correspondence object_symbol_correspondence object_data_correspondence
    object_symbol_attribute_correspondence object_translation_correspondence producer_authenticity
    relocation_applied_values relocation_bounds relocation_resolved_values relocation_targets
    semantic_correspondence os_exit_status_observation
""".split()) | {"machine_code_" + name for name in """
    acyclic_branch_function_tv bounded_loop_function_tv callee_saved_preservation_assumed_for_external_callees
    callee_saved_register_preservation composite_register_aggregate_tv conditional_call_function_tv
    direct_call_site_tv entry_wrapper_tv f64_scalar_function_tv forward_branch_function_tv leaf_function_tv
    tv_mxcsr_control_state tv_nan_payload_bits tv_sysv_memory_class_aggregate_abi
""".split()}
MACHINE_UNDISCHARGEABLE = MACHINE_ASSUMPTIONS | {
    "file_identity", "freshness", "producer_authenticity", "semantic_correspondence",
    "object_translation_correspondence", "os_exit_status_observation",
}


class InvalidArtifact(ValueError):
    pass


def require(condition, reason="malformed_artifact"):
    if not condition:
        raise InvalidArtifact(reason)


def object_pairs(pairs):
    doc = {}
    for key, value in pairs:
        require(key not in doc, "duplicate_json_key")
        doc[key] = value
    return doc


def finite_number(literal):
    value = float(literal)
    require(math.isfinite(value), "malformed_json")
    return value


def read_artifact(path):
    require(".." not in path.parts, "unreadable_artifact")
    problem = read_source_problem(path)
    if problem:
        raise InvalidArtifact("missing_artifact" if problem.startswith("missing:") else "unreadable_artifact")
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise InvalidArtifact("unreadable_artifact") from None
    require(len(raw) <= MAX_BYTES, "artifact_too_large")
    return raw


def parse_artifact(raw):
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=object_pairs,
                         parse_constant=finite_number, parse_float=finite_number)
    except InvalidArtifact:
        raise
    except (ValueError, RecursionError):
        raise InvalidArtifact("malformed_json") from None
    require(isinstance(doc, dict), "non_object_json")
    pending = [doc]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            normalized = (re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", key).lower().replace("-", "_") for key in value)
            require(INJECTION.isdisjoint(normalized), "producer_self_certified_verdict_rejected")
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return doc


def schema_for(doc, field=None, supported=()):
    for key in ("schema", "schema_version"):
        require(key not in doc or (key == field and doc[key] in supported), "unknown_schema_version")
    if field:
        require(doc.get(field) in supported, "unknown_schema_version")
        return doc[field]
    return None


def objects(value, *, nonempty=False):
    require(isinstance(value, list) and (value or not nonempty) and all(isinstance(row, dict) for row in value))
    return value


def mapping(value):
    require(isinstance(value, dict))
    return value


def digest(value):
    require(isinstance(value, str) and HEX.fullmatch(value))
    return value


def count(value):
    require(type(value) is int and value >= 0)
    return value


def enum(value, allowed):
    require(isinstance(value, str) and value in allowed)
    return value


def counts(value, allowed, total):
    value = mapping(value)
    require(set(value) <= set(allowed))
    result = {key: count(value.get(key, 0)) for key in allowed}
    require(sum(result.values()) == total)
    return result


def declare(row, layer, detail):
    row["layers"][layer].append(detail)


def gap(row, reason):
    row["fail_closed_reasons"].append(reason)


def freshness(row, values):
    if values["drifted"]:
        gap(row, "stale_or_drifted")
    elif values["uncertified"]:
        gap(row, "freshness_not_established")


def integrity(row, value):
    value = enum(value, ("match", "mismatch", "absent", "incomparable_version"))
    if value != "match":
        gap(row, "certificate_integrity_mismatch" if value == "mismatch" else "certificate_integrity_not_established")
    return value


def proof(doc, row):
    schema_for(doc)
    require(doc.get("version") in ("1.0", "1.1"), "unknown_schema_version")
    row["input_schema"] = "proof-certificate/" + doc["version"]
    require(type(doc.get("all_verified")) is bool)
    if "certificate_hash" in doc and doc["certificate_hash"] != "":
        digest(doc["certificate_hash"])
    output = []
    for atom in objects(doc.get("atoms"), nonempty=True):
        digest(atom.get("content_hash"))
        if "proof_hash" in atom and atom["proof_hash"] != "":
            digest(atom["proof_hash"])
        if atom.get("spec_validation_result") is not None:
            validation = mapping(atom["spec_validation_result"])
            require(type(validation.get("is_satisfiable")) is bool)
            if not validation["is_satisfiable"]:
                gap(row, "certificate_proof_not_established")
        status = enum(atom.get("status"), ("verified", "trusted", "skipped", "failed", "unknown",
                                           "escalation_candidate", "unverifiable"))
        result = enum(atom.get("z3_check_result"), ("unsat", "lean_verified", "skipped", "sat", "unknown",
                                                   "timeout", "resource_limit", "spurious_candidate"))
        item = {"status": status, "solver_result": result, "canonical_contract_sha256": None}
        if "assurance_classification" in atom:
            assurance = mapping(atom["assurance_classification"])
            schema_for(assurance, "schema", ("mumei.assurance-classification/v1", "mumei.assurance-classification/v2"))
            identity = mapping(assurance.get("atom_identity"))
            require(identity.get("content_hash") == atom["content_hash"] and identity.get("proof_hash") == atom.get("proof_hash"))
            item["canonical_contract_sha256"] = digest(identity.get("canonical_contract_hash"))
            item["termination"] = enum(mapping(assurance.get("termination")).get("status"),
                                       ("proven", "unknown", "not_claimed"))
        output.append(item)
    row["recorded_observations"] = {"atoms": output}
    if not doc["all_verified"] or any(
        atom["status"] != "trusted" and (atom["status"] != "verified" or atom["solver_result"] not in ("unsat", "lean_verified"))
        for atom in output
    ):
        gap(row, "certificate_proof_not_established")
    if any(atom["status"] == "trusted" for atom in output):
        declare(row, "assumed", "Certificate includes trusted source atoms.")
    if any(atom["status"] == "verified" and atom["solver_result"] in ("unsat", "lean_verified") for atom in output):
        declare(row, "checked", "Recorded source proof outcomes; solver and Lean were not rerun here.")
    declare(row, "unchecked", "Executable correspondence and universal runtime progress are outside the certificate claim.")
    declare(row, "not_established", "A certificate alone does not establish current source or dependency freshness.")
    if "runtime_effective_configuration" in doc:
        row["producer_runtime_provenance"] = runtime_projection(mapping(doc["runtime_effective_configuration"]))
        if not row["producer_runtime_provenance"]["complete_for_slice"]:
            gap(row, "runtime_provenance_not_established")
        declare(row, "assumed", "Embedded effective settings are producer runtime declarations, not a consumer policy result.")


def runtime_projection(doc):
    schema_for(doc, "schema", (RUNTIME_SCHEMA,))
    binding = mapping(doc.get("lane_binding"))
    producer = mapping(doc.get("producer"))
    require(producer.get("name") == "mumei" and isinstance(producer.get("version"), str) and producer["version"])
    require(producer.get("producer_schema_revision") == "2026-12-20", "unknown_schema_version")
    coverage = mapping(doc.get("coverage"))
    require(type(coverage.get("complete_for_slice")) is bool)
    unmapped = coverage.get("unmapped_evidence_affecting_surfaces")
    require(isinstance(unmapped, list))
    upstream = taxonomy.load_upstream()
    require(doc.get("taxonomy") == {key: value for key, value in upstream["taxonomy_ref"].items() if key != "path"},
            "unknown_schema_version")
    static_mapping = mapping(doc.get("static_mapping"))
    schema_for(static_mapping, "schema_version", ("mumei.option-surface-mapping/v1",))
    require(static_mapping.get("mapping_revision") == "2026-12-20.1", "unknown_schema_version")
    objects(doc.get("surface_inputs"))
    objects(doc.get("atoms"))
    for lane in [binding, *objects(doc.get("lanes"))]:
        taxonomy.resolve_lane(lane.get("capability_id"), lane.get("execution_lane_instance_id"), upstream)
    settings = {}
    for setting in objects(doc.get("effective_settings"), nonempty=True):
        facet = enum(setting.get("facet_id"), upstream["effect_facets"])
        require(facet not in settings)
        state = enum(setting.get("execution_state"), ("resolved", "not_applicable", "not_evaluated", "feature_not_executed"))
        entry = {"execution_state": state}
        value = mapping(setting.get("value"))
        tag = enum(value.get("kind"), ("absent", "boolean", "integer", "string"))
        require(set(value) == ({"kind"} if tag == "absent" else {"kind", "value"}))
        literal = value.get("value")
        if tag == "boolean":
            require(type(literal) is bool)
            entry["value"] = literal
        elif tag == "integer":
            require(count(literal) < 2**64)
            entry["value"] = literal
        elif tag == "string":
            require(isinstance(literal, str))
        settings[facet] = entry
    return {
        "capability_id": binding["capability_id"], "execution_lane_instance_id": binding["execution_lane_instance_id"],
        "complete_for_slice": coverage["complete_for_slice"] and not unmapped, "effective_settings": settings,
    }


def runtime(doc, row):
    row["input_schema"] = RUNTIME_SCHEMA
    row["producer_runtime_provenance"] = runtime_projection(doc)
    if not row["producer_runtime_provenance"]["complete_for_slice"]:
        gap(row, "runtime_provenance_not_established")
    declare(row, "assumed", "Effective settings are producer runtime declarations, not a consumer policy result.")


def policy(doc, row):
    schema_for(doc)
    mapping(doc.get("observed_toolchain"))
    pin = mapping(doc.get("pin_verification"))
    pin_status = enum(pin.get("status"), ("matched", "unchecked", "mismatch", "invalid"))
    runtime_check = mapping(doc.get("runtime_effective_configuration_validation"))
    validation = enum(runtime_check.get("status"), ("valid", "invalid", "runtime_provenance_not_established"))
    issues = objects(runtime_check.get("issues"))
    require(bool(issues) == (validation == "invalid"))
    report = {
        "toolchain_pin": pin_status, "runtime_validation": validation,
        "runtime_policy": "not_established", "evidence_pin": "not_established",
    }
    if "runtime_policy_verification" in doc:
        evaluation = mapping(doc["runtime_policy_verification"])
        outcome = enum(evaluation.get("status"), ("invalid", "not_established", "accepted", "rejected"))
        failures = objects(evaluation.get("failures"))
        require(outcome != "accepted" or not failures)
        report["runtime_policy"] = outcome
    if "evidence_pin_verification" in doc:
        evidence = mapping(doc["evidence_pin_verification"])
        report["evidence_pin"] = enum(evidence.get("status"), ("matched", "mismatch", "invalid"))
        blockers = evidence.get("blocking_checks")
        require(isinstance(blockers, list) and all(isinstance(item, str) for item in blockers))
        require(type(evidence.get("consumable")) is bool and evidence["consumable"] == (report["evidence_pin"] == "matched" and not blockers))
        if any(item in ("source_content_freshness", "dependency_freshness") for item in blockers):
            gap(row, "stale_or_drifted")
        if not evidence["consumable"]:
            gap(row, "recorded_evidence_policy_blocked")
    if validation == "runtime_provenance_not_established" or report["runtime_policy"] == "not_established":
        gap(row, "recorded_runtime_policy_not_established")
    if pin_status in ("mismatch", "invalid") or validation == "invalid" or report["runtime_policy"] in ("rejected", "invalid"):
        gap(row, "recorded_runtime_policy_rejected")
    row["recorded_consumer_policy_evaluation"] = report
    declare(row, "not_established", "A recorded verify-cert evaluation is not replayed or bound to a certificate by this view.")


def scenario(doc, row):
    schema_for(doc)
    require(isinstance(doc.get("scenario"), str) and bool(doc["scenario"]))
    layers = mapping(doc.get("layers"))
    require(bool(layers))
    layer_reports = []
    total = Counter()
    for index, (name, layer) in enumerate(sorted(layers.items()), start=1):
        layer = mapping(layer)
        state = enum(layer.get("status"), ("PASS", "SKIPPED", "FAIL"))
        steps = Counter()
        for step in objects(layer.get("steps")):
            outcome = enum(step.get("status"), STEP_STATES)
            if outcome == "REJECTED":
                require(step.get("expect_failure") is True and type(step.get("exit_code")) is int
                        and type(step.get("expected_exit")) is int and step["exit_code"] == step["expected_exit"],
                        "scenario_unconfirmed_expected_failure")
            steps[outcome] += 1
        require(state == ("FAIL" if steps["FAIL"] else "SKIPPED" if steps and sum(steps.values()) == steps["SKIPPED"] else "PASS"))
        total.update(steps)
        layer_reports.append({"layer": name if name in SCENARIO_LAYERS else f"layer_{index}",
                              "status": state, "steps": {key: steps[key] for key in STEP_STATES}})
    density = mapping(doc.get("proof_density"))
    verified = total["PASS"] + total["CERTIFIED"] + total["REJECTED"]
    counted = verified + total["FAIL"]
    percent = round(100 * (verified / counted), 1) if counted else 0
    require(count(density.get("verified")) == verified and count(density.get("total")) == counted)
    require(type(density.get("percentage")) in (int, float) and density["percentage"] == percent)
    overall = enum(doc.get("overall_status"), ("PASS", "FAIL"))
    if overall == "FAIL" or total["FAIL"]:
        gap(row, "scenario_failed")
    if not counted:
        gap(row, "scenario_execution_not_established")
    report = {"overall_status": overall, "layers": layer_reports,
              "proof_density": {"verified": verified, "total": counted, "percentage": percent}}
    for key, fields, statuses in (
        ("harness_contract_compliance", ("passed", "total"), ("COMPLIANT", "ATTENTION")),
        ("intent_fidelity_summary", ("criteria_passed", "criteria_total"), ("TRACEABLE", "N/A")),
    ):
        if doc.get(key) is not None:
            part = mapping(doc[key])
            report[key] = {field: count(part.get(field)) for field in fields}
            require(report[key][fields[0]] <= report[key][fields[1]])
            report[key]["status"] = part["status"] if part.get("status") in statuses else "unprojected"
            if key == "harness_contract_compliance":
                passed, total_checks = (report[key][field] for field in fields)
                require(total_checks > 0 and part.get("status") == ("COMPLIANT" if passed == total_checks else "ATTENTION"))
                if passed != total_checks:
                    gap(row, "scenario_harness_not_compliant")
    if "claim_book" in doc:
        book = mapping(doc["claim_book"])
        entries = objects(book.get("entries"), nonempty=True)
        report["claim_book"] = []
        for index, entry in enumerate(entries, start=1):
            if entry.get("status") != "ok":
                gap(row, "claim_book_not_established")
                report["claim_book"].append({"entry": index, "status": "not_established"})
                continue
            size = count(entry.get("total"))
            require(size > 0)
            fresh = counts(entry.get("by_freshness"), FRESHNESS, size)
            freshness(row, fresh)
            report["claim_book"].append({"entry": index, "status": "ok", "by_freshness": fresh,
                                         "by_effective_grade": counts(entry.get("by_effective_grade"), GRADES, size),
                                         "certificate_integrity": integrity(row, entry.get("certificate_integrity"))})
    else:
        declare(row, "not_established", "Scenario has no recorded Claim Book.")
    row["recorded_observations"] = report
    declare(row, "checked", "Recorded scenario gates, including expected failures; density is not a proof grade.")


def claim_book(doc, row):
    row["input_schema"] = schema_for(doc, "schema", (CLAIMBOOK_SCHEMA,))
    claims = objects(doc.get("claims"), nonempty=True)
    summary = mapping(doc.get("summary"))
    require(count(summary.get("total")) == len(claims))
    fresh = counts(summary.get("by_freshness"), FRESHNESS, len(claims))
    grades = counts(summary.get("by_effective_grade"), GRADES, len(claims))
    require(Counter(enum(claim.get("freshness"), FRESHNESS) for claim in claims) == Counter(fresh))
    require(Counter(enum(claim.get("effective_grade"), GRADES) for claim in claims) == Counter(grades))
    freshness(row, fresh)
    report = {"by_freshness": fresh, "by_effective_grade": grades,
              "certificate_integrity": integrity(row, doc.get("certificate_integrity"))}
    if "trust_inventory" in doc:
        inventory = mapping(doc["trust_inventory"])
        schema_for(inventory, "schema", ("mumei.trust-inventory/v1",))
        entries = objects(inventory.get("entries"))
        by_kind = counts(inventory.get("by_kind"), TRUST_KINDS, len(entries))
        require(Counter(enum(entry.get("kind"), TRUST_KINDS) for entry in entries) == Counter(by_kind))
        report["trust_inventory_by_kind"] = by_kind
        if entries:
            declare(row, "assumed", "Claim Book records trust boundaries; counts are not checks.")
    else:
        declare(row, "not_established", "No trust inventory recorded in this Claim Book.")
    if "trust_gate" in doc:
        gate = mapping(doc["trust_gate"])
        schema_for(gate, "schema", ("mumei.trust-gate/v1",))
        require(type(gate.get("accepted")) is bool)
        report["recorded_trust_gate_accepted"] = gate["accepted"]
        if not gate["accepted"]:
            gap(row, "recorded_trust_gate_rejected")
    row["recorded_observations"] = report
    declare(row, "unchecked", "Recorded Claim Book freshness and trust are not recomputed against live source.")


def matrix(doc, row):
    version = row["input_schema"] = schema_for(doc, "schema", MATRIX_VERSIONS)
    if version == MATRIX_RELEASE_SCHEMA:
        release = doc.get("dual_checker_release")
        require(release == "unavailable" or isinstance(release, dict))
    require(doc.get("report_only") is True and doc.get("dimensions") == DIMENSIONS)
    lanes = mapping(doc.get("lanes"))
    require(set(lanes) == set(LANES))
    result = {}
    for lane, cells in lanes.items():
        require(set(mapping(cells)) == set(DIMENSIONS))
        result[lane] = {}
        for dimension, cell in cells.items():
            cell = mapping(cell)
            result[lane][dimension] = {
                "status": enum(cell.get("status"), CELL_STATUSES),
                "contemporaneity": enum(cell.get("contemporaneity"), ("contemporaneous", "not_applicable",
                                                                     "historical_reconstruction", "post_hoc_regeneration")),
                "independence": enum(cell.get("independence"), ("independent", "not_applicable", "producer_declared")),
            }
    row["recorded_observations"] = {"cells": result, "report_only": True}
    if version == MATRIX_NATIVE_SCHEMA or (
        version == MATRIX_RELEASE_SCHEMA and "native_chain_coverage" in doc
    ):
        native = mapping(doc.get("native_chain_coverage"))
        chain = mapping(native.get("matrix"))
        schema_for(chain, "schema_version", (CHAIN_SCHEMA,))
        atoms = mapping(chain.get("atoms"))
        require(bool(atoms))
        stages = {}
        for stage in STAGES:
            stages[stage] = dict(Counter(enum(mapping(mapping(atom).get(stage)).get("status"),
                                              ("verified", "unchecked", "unknown", "not_applicable", "assumed"))
                                         for atom in atoms.values()))
        row["recorded_observations"]["native_chain_coverage"] = {
            "coverage_sha256": digest(native.get("sha256")),
            "bundle_build_sha256": digest(chain.get("native_bundle_build_id")), "stage_counts": stages,
        }
    else:
        require("native_chain_coverage" not in doc)
    statuses = {cell["status"] for cells in result.values() for cell in cells.values()}
    if statuses & {"producer_declared", "assumed"}:
        declare(row, "assumed", "The matrix includes producer declarations or assumptions, not consumer checks.")
    if statuses & {"not_established", "unsupported"}:
        declare(row, "not_established", "Matrix includes evidence gaps; this is not a lane failure or an approval.")
    declare(row, "unchecked", "The matrix inventories finite, independent, declared and historical evidence without rechecking it.")


def workflow(doc, row):
    row["input_schema"] = schema_for(doc, "schema_version", (taxonomy.BINDING_SCHEMA,))
    taxonomy.validate_binding(doc, taxonomy.load_upstream())
    row["recorded_observations"] = {"capability_id": doc["capability_id"],
                                    "execution_lane_instance_id": doc["execution_lane_instance_id"]}
    declare(row, "unchecked", "A valid static workflow binding does not show that its lane executed.")


def honesty(doc, row):
    row["input_schema"] = schema_for(doc, "schema", (HONESTY_SCHEMA,))
    require(doc.get("status") == "established", "coverage_honesty_not_established")
    records = objects(doc.get("rows"), nonempty=True)
    allowed = CANONICAL_STATUSES | {"not_established"}
    classifications = {}
    for item in records:
        item_id = item.get("requirement_id")
        require(isinstance(item_id, str) and item_id not in classifications)
        classifications[item_id] = enum(item.get("remainder_classification"), allowed)
    remainder = mapping(doc.get("unformalized_remainder"))
    groups = mapping(remainder.get("by_classification"))
    require(set(groups) <= allowed)
    for key in allowed:
        require(groups.get(key, []) == sorted(item for item, category in classifications.items() if category == key))
    categories = Counter(classifications.values())
    open_rows = sorted(item for item, category in classifications.items()
                       if category in {"unformalized", "needs_review", "not_established"})
    require(remainder.get("open_rows") == open_rows and count(remainder.get("count")) == len(open_rows))
    coverage = mapping(doc.get("coverage_honesty"))
    require(count(coverage.get("formalized_rows")) == categories["formalized"]
            and count(coverage.get("total_rows")) == len(records))
    row["recorded_observations"] = {"machine_classification_counts": dict(categories), "open_rows": len(open_rows)}
    if open_rows:
        declare(row, "not_established", "The traceability record includes unresolved requirement rows.")
    declare(row, "unchecked", "Machine-classification counts are not adequacy, correctness, or human approval.")


def io_report(doc, row):
    row["input_schema"] = schema_for(doc, "schema", (IO_SCHEMA,))
    require(doc.get("profile") == PROFILE and doc.get("evidence_kind") == "finite_execution_observation")
    spec = digest(doc.get("spec_sha256"))
    observations = objects(doc.get("observations"), nonempty=True)
    has_failure_mapping = "transformation_edge" in doc or "immediate_failure_control" in doc
    cases = {}
    for case in observations:
        case_id = enum(case.get("id"), IO_CASES)
        require(case_id not in cases and case.get("evidence_kind") == "finite_execution_observation")
        status = enum(case.get("status"), ("PASS", "REJECTED"))
        termination = enum(case.get("termination"), ("normal", "modeled_read_failure"))
        if status == "PASS":
            input_events = objects(case.get("input_events"), nonempty=True)
            observable = objects(case.get("observable_events"), nonempty=True)
            require(observable == [event for event in input_events if event != {
                "kind": "buffer_update", "request_id": None, "value": None,
            }], "io_observation_not_established")
            for event in input_events:
                require(set(event) == {"kind", "request_id", "value"})
            events = tuple(Event(**event) for event in input_events)
            lines = [event.value for event in events if event.kind == "line"]
            require(len(lines) <= 16 and all(isinstance(line, str) and len(line) <= 128 for line in lines))
            expected_sizes = {"empty": (0, 0), "normal": (2, 16), "abort_first": (0, 0),
                              "abort_after_line": (1, 1), "abort_before_eof": (1, 16)}
            low, high = expected_sizes[case_id]
            fault = None if case_id in ("empty", "normal") else len(lines)
            checked = check_trace(Trace(events, termination), lines, fault)
            require(low <= len(lines) <= high and checked["status"] == "PASS", "io_observation_not_established")
            if has_failure_mapping:
                field = "pending_request_at_checked_prefix"
                pending = case.get(field)
                require(field in case and type(pending) is type(checked[field]) and pending == checked[field],
                        "io_failure_mapping_not_established")
        else:
            objects(case.get("input_events"))
            objects(case.get("observable_events"))
        if status != "PASS" or case.get("capture_complete") is not True:
            gap(row, "io_observation_not_established")
        require(status != "PASS" or (case.get("diagnostic") is None and
                termination == ("normal" if case_id in ("empty", "normal") else "modeled_read_failure")))
        cases[case_id] = {"status": status, "termination": termination}
    require(set(cases) == set(IO_CASES))
    if has_failure_mapping:
        # Verify the evidence references and the control against the recorded
        # rows without rerunning the instrumented execution.
        edge, expected_control = project_failure_mapping(observations, spec)
        actual_control = doc.get("immediate_failure_control")
        require(
            doc.get("transformation_edge") == edge
            and isinstance(actual_control, dict)
            and actual_control == expected_control
            and actual_control.get("accepted_as_success") is expected_control["accepted_as_success"]
            and edge["status"] == "checked",
            "io_failure_mapping_not_established",
        )
    controls = objects(doc.get("controls"))
    matched = 0
    control_ids = set()
    for control in controls:
        require(isinstance(control.get("id"), str) and control["id"] not in control_ids)
        control_ids.add(control["id"])
        for field in ("input_events", "observable_events"):
            events = control.get(field)
            require(isinstance(events, list)
                    and bool(events) == (control["id"] != "empty_normal")
                    and all(isinstance(event, dict) and set(event) == {"kind", "request_id", "value"}
                            for event in events), "io_negative_controls_not_established")
        if (control.get("evidence_kind") == "synthetic_trace_mutation" and control.get("status") == "REJECTED"
                and isinstance(control.get("expected_diagnostic"), str) and control["expected_diagnostic"] == control.get("diagnostic")):
            matched += 1
    if controls and not matched == len(controls) == CONTROL_COUNT:
        gap(row, "io_negative_controls_not_established")
    summary = mapping(doc.get("summary"))
    require(count(summary.get("observation_passes")) == sum(case["status"] == "PASS" for case in cases.values())
            and count(summary.get("controls_matched")) == matched and count(summary.get("deductive_proofs")) == 0)
    row["recorded_observations"] = {"profile": PROFILE, "spec_sha256": spec, "cases": cases, "controls_matched": matched}
    declare(row, "checked", "Recorded finite trace checks cover the listed serial in-memory executions only.")
    declare(row, "assumed", "Instrumentation faithfully and completely captures the events.")
    declare(row, "unchecked", "The abstract spec bytes, deductive IO refinement, universal progress, concurrent execution and OS effects are not checked.")


def benchmarks(doc, row):
    row["input_schema"] = schema_for(doc, "schema", (benchmark.SCHEMA,))
    mode = enum(doc.get("mode"), ("fixture", "live"))
    sources = mapping(doc.get("source_sha256"))
    require(set(sources) == {"kernels.mm", "driver.c"})
    for value in sources.values():
        digest(value)
    expected = benchmark._record(mode, {})
    found = objects(doc.get("rows"), nonempty=True)
    require(len(found) == len(expected["rows"]) and doc.get("calls_per_batch") == expected["calls_per_batch"])
    if mode == "live":
        benchmark._check_live_metadata(doc.get("live"))
    else:
        require("live" in doc and doc["live"] is None)
    report = []
    for actual, wanted in zip(found, expected["rows"], strict=True):
        require(actual.keys() == wanted.keys())
        for key in ("kernel", "scale", "inputs", "ideal"):
            require(json.dumps(actual[key]) == json.dumps(wanted[key]))
        arms = mapping(actual.get("arms"))
        require(arms.keys() == wanted["arms"].keys())
        result = {"kernel": wanted["kernel"], "scale": wanted["scale"], "cases": len(wanted["inputs"])}
        for arm in benchmark.ARMS:
            data = mapping(arms[arm])
            require(data.keys() == wanted["arms"][arm].keys())
            require(json.dumps(data["outputs"]) == json.dumps(wanted["arms"][arm]["outputs"]))
            samples = data["batch_ns"]
            if mode == "live":
                require(isinstance(samples, list) and len(samples) == benchmark.SAMPLES
                        and all(type(value) is int and 0 < value < 2**63 for value in samples))
                result[arm + "_median_batch_ns"] = sorted(samples)[len(samples) // 2]
            else:
                require(samples is None)
        report.append(result)
    row["recorded_observations"] = {"mode": mode, "rows": report, "source_sha256": sources}
    declare(row, "checked", "Consumer recomputed finite expected benchmark outputs for both arms.")
    declare(row, "unchecked", "No executable, live timing, source freshness, or universal refinement was rechecked.")
    if mode == "fixture":
        declare(row, "not_established", "Fixture has no native execution or timing evidence.")
    else:
        declare(row, "assumed", "Live timing and compiled-program identity remain recorded observations.")


def machine(doc, row):
    row["input_schema"] = schema_for(doc, "schema_version", (RECHECK_SCHEMA,))
    build_id = digest(doc.get("expected_build_id"))
    discharged = doc.get("discharged_checks", [])
    unperformed = doc.get("checks_not_performed")
    for checks in (discharged, unperformed):
        require(isinstance(checks, list) and all(isinstance(item, str) for item in checks))
        require(len(set(checks)) == len(checks))
    require(set(discharged).isdisjoint(unperformed))
    require(set(discharged) <= MACHINE_CHECKS - MACHINE_UNDISCHARGEABLE, "machine_tv_boundary_violation")
    result = doc.get("machine_tv_recheck")
    if "inputs_changed" in doc:
        require(type(doc["inputs_changed"]) is bool)
        if doc["inputs_changed"]:
            gap(row, "stale_or_drifted")
    if result != "checked" or not discharged:
        gap(row, "machine_tv_recheck_not_established")
    else:
        require({"artifact_semantics", "claim_truth"} <= set(discharged), "machine_tv_recheck_not_established")
        require(type(mapping(doc.get("normalized")).get("exit_code")) is int and doc["normalized"]["exit_code"] == 0)
        sequence = mapping(doc.get("sequence"))
        schema_for(sequence, "schema_version", ("mumei.verifier-attempt-sequence/v1",))
        selected = mapping(sequence.get("selected_result"))
        require(count(selected.get("attempt_number")) > 0)
        digest(selected.get("output_fingerprint"))
        require(doc.get("machine_tv_schema") == "mumei.machine-code-tv/v1", "unknown_schema_version")
        declare(row, "checked", "Only the listed bounded Machine-TV recheck discharges were recorded.")
    row["recorded_observations"] = {
        "expected_build_sha256": build_id, "discharged_checks": sorted(MACHINE_CHECKS.intersection(discharged)),
        "checks_not_performed": sorted(MACHINE_CHECKS.intersection(unperformed)),
        "unprojected_checks": len(set(discharged + unperformed) - MACHINE_CHECKS),
    }
    if doc.get("register_convention_assumed"):
        require(isinstance(doc["register_convention_assumed"], str))
        declare(row, "assumed", "Register convention is assumed, not ABI validation.")
    if set(unperformed) & MACHINE_ASSUMPTIONS:
        declare(row, "assumed", "ABI and machine-state assumption markers are not discharges.")
    for field, names in (
        ("function_outcomes", ("equivalent_within_profile", "outside_profile")),
        ("callee_saved_preservation", ("preserved", "violated", "unknown")),
    ):
        if field in doc:
            values = mapping(doc[field])
            require(set(values) == set(names))
            row["recorded_observations"][field] = {name: count(values[name]) for name in names}
    declare(row, "unchecked", "No broader ABI, OS, runtime, CRT/loader or universal object correspondence follows.")


def intake(doc, row):
    if "schema" in doc or "schema_version" in doc:
        row["input_schema"] = schema_for(doc, "schema", (PROVENANCE_SCHEMA,))
        require(not validate_provenance(doc))
        terminal = doc["terminal_state"]
        state = terminal.upper()
    else:
        require(set(doc) == {"status", "state", "terminal_state", "inconsistencies"} and doc["status"] == "ok")
        inconsistencies = doc["inconsistencies"]
        require(isinstance(inconsistencies, list) and all(isinstance(item, str) for item in inconsistencies))
        if inconsistencies:
            gap(row, "intake_inconsistent")
        terminal = doc["terminal_state"]
        states = ("NO_CHALLENGE", "CHALLENGE_ISSUED", "ANSWER_CAPTURED", "SHEET_MATERIALIZED",
                  "VALIDATION_RECORDED", "ATTESTATION_CAPTURED")
        if terminal is not None:
            states = (enum(terminal, TERMINAL_STATES).upper(),)
        state = enum(doc["state"], states)
    if terminal != "sealed":
        gap(row, "human_intake_not_sealed")
    row["recorded_observations"] = {"state": state, "terminal_state": terminal}
    declare(row, "unchecked", "Recorded intake state is a process record, not proof of humanity, independence or approval.")


ADAPTERS = {
    "proof_certificate": proof, "runtime_config": runtime, "scenario_result": scenario,
    "evidence_matrix": matrix, "io_behavioral_refinement": io_report, "verified_kernel_benchmarks": benchmarks,
    "machine_tv": machine, "human_intake": intake, "claim_book": claim_book, "workflow_lane_binding": workflow,
    "verify_cert_policy": policy,
    "coverage_honesty": honesty,
}

GUIDANCE = {
    "proof_certificate": "Review canonical contract identities and a separately recorded freshness recheck.",
    "runtime_config": "Compare recorded effective settings with your own consumer policy.",
    "scenario_result": "Inspect scenario gates, density, Claim Book, harness and intent as distinct indicators.",
    "evidence_matrix": "Retain contemporaneity and independence labels when comparing lanes.",
    "io_behavioral_refinement": "Read the finite execution observations and synthetic negative controls separately.",
    "verified_kernel_benchmarks": "Fixture observations do not measure speed; native samples are not a proof.",
    "machine_tv": "Review performed checks and ABI/runtime assumptions before interpreting a bounded discharge.",
    "human_intake": "Inspect the bound intake session separately before any human approval decision.",
    "claim_book": "Inspect freshness, effective grades and trust boundaries separately.",
    "workflow_lane_binding": "Use the binding as guidance, never as evidence that the workflow ran.",
    "verify_cert_policy": "Check how the recorded verify-cert run was bound to its source, certificate and policy.",
    "coverage_honesty": "Review the recorded unformalized remainder without treating the formalization count as coverage.",
}


def build_review(artifacts, expected_sha256=None, required=PRIMARY_KINDS):
    """Review explicit file paths or uploaded file bytes; never resolve producer paths."""
    pins = {} if expected_sha256 is None else expected_sha256
    required = set(required) | set(artifacts) | set(pins)
    require(bool(required) and required <= set(KINDS), "invalid_review_scope")
    rows = {}
    for kind in KINDS:
        path = artifacts.get(kind)
        row = rows[kind] = {
            "input_schema": None, "sha256": None, "layers": {layer: [] for layer in LAYERS},
            "recorded_observations": {}, "producer_runtime_provenance": None,
            "consumer_policy_evaluation": {"sha256_pin": "not_checked"},
            "recorded_consumer_policy_evaluation": None, "curated_guidance": GUIDANCE[kind],
            "fail_closed_reasons": [],
        }
        if kind not in required:
            row["status"] = "not_selected"
            declare(row, "not_established", "Outside the explicitly selected review scope.")
            continue
        try:
            if path is None:
                raise InvalidArtifact("missing_artifact")
            raw = path if isinstance(path, bytes) else read_artifact(Path(path))
            require(len(raw) <= MAX_BYTES, "artifact_too_large")
            row["sha256"] = hashlib.sha256(raw).hexdigest()
            pin = pins.get(kind)
            if pin is not None:
                digest(pin)
                row["consumer_policy_evaluation"]["sha256_pin"] = "matched" if row["sha256"] == pin else "mismatch"
                require(row["sha256"] == pin, "digest_mismatch")
            else:
                row["consumer_policy_evaluation"]["sha256_pin"] = "not_pinned"
            ADAPTERS[kind](parse_artifact(raw), row)
            if pin is None:
                gap(row, "digest_not_pinned")
        except InvalidArtifact as exc:
            gap(row, str(exc))
        except OSError:
            gap(row, "unreadable_artifact")
        except (KeyError, TypeError, ValueError, RecursionError):
            gap(row, "malformed_artifact")
        reasons = row["fail_closed_reasons"] = sorted(set(row["fail_closed_reasons"]))
        row["status"] = ("rejected" if any(reason not in {"missing_artifact", "digest_not_pinned"} for reason in reasons)
                         else "incomplete" if reasons else "review_ready")
        if reasons:
            row["layers"]["checked"].clear()
            declare(row, "not_established", "Review gate failed: " + ", ".join(reasons) + ".")
        elif pin is not None:
            declare(row, "checked", "Consumer-supplied SHA-256 matches recorded bytes; this is identity, not proof or freshness.")
    statuses = Counter(row["status"] for row in rows.values())
    status = "rejected" if statuses["rejected"] else "incomplete" if statuses["incomplete"] else "review_ready"
    return {
        "schema": SCHEMA, "status": status, "artifacts": rows, "required_kinds": sorted(required),
        "layers": {layer: sorted(kind for kind, row in rows.items() if row["layers"][layer]) for layer in LAYERS},
        "consumer_policy_evaluation": {"status": status, "scope": "recorded_bytes_only"},
        "producer_runtime_provenance": sorted(kind for kind, row in rows.items() if row["producer_runtime_provenance"] is not None),
        "curated_guidance": "Use each artifact only within its recorded scope; this is not deployment or human approval.",
        "claim_summary": (
            f"For this {status} review, matched byte pins and any recorded source or bounded executable checks are distinct "
            "from assumed trust boundaries and do not establish universal termination or progress, current freshness, or approval."
        ),
    }


def render_markdown(review):
    lines = ["# Unified Reviewer UX", "", f"**Consumer review: {review['status']}**", "",
             review["claim_summary"], "", review["curated_guidance"], "",
             "| Artifact | Consumer status | Fail-closed reasons |", "| --- | --- | --- |"]
    for kind, row in review["artifacts"].items():
        lines.append(f"| {kind} | {row['status']} | {', '.join(row['fail_closed_reasons']) or '—'} |")
    for kind, row in review["artifacts"].items():
        if row["status"] == "not_selected":
            continue
        lines.extend(["", f"## {kind}", "", row["curated_guidance"]])
        if row["sha256"]:
            lines.append(f"- Recorded SHA-256: `{row['sha256']}`")
        lines.append(f"- Consumer SHA-256 pin evaluation: {row['consumer_policy_evaluation']['sha256_pin']}")
        for layer, items in row["layers"].items():
            lines.append(f"- **{layer}**: {' '.join(items) or '—'}")
        for key, title in (
            ("recorded_observations", "Recorded evidence"),
            ("producer_runtime_provenance", "Producer runtime provenance"),
            ("recorded_consumer_policy_evaluation", "Recorded verify-cert evaluation (not replayed)"),
        ):
            if row[key]:
                lines.extend(["", f"### {title}", "", "```json", json.dumps(row[key], sort_keys=True, indent=2), "```"])
    return "\n".join(lines) + "\n"


class ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "Invalid reviewer arguments; see --help.\n")


def build_parser():
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--artifact", metavar="KIND=PATH", action="append", default=[],
                        help="Recorded JSON input. Kinds: " + ", ".join(KINDS))
    parser.add_argument("--expected-sha256", metavar="KIND=HEX", action="append", default=[],
                        help="Independently obtained SHA-256 pin; an unpinned artifact cannot be review-ready.")
    parser.add_argument("--require", choices=KINDS, action="append",
                        help="Require this artifact kind (repeatable); defaults to the eight primary kinds.")
    parser.add_argument("--format", choices=("json", "markdown", "both"), default="json",
                        help="Stdout format (both emits JSON followed by Markdown).")
    parser.add_argument("--json-out", type=Path, help="Write JSON to a new file without replacing existing files.")
    parser.add_argument("--markdown-out", type=Path, help="Write Markdown to a new file without replacing existing files.")
    return parser


def keyed_options(items, *, hashes=False):
    result = {}
    for item in items:
        kind, separator, value = item.partition("=")
        require(separator and kind in KINDS and value and kind not in result, "invalid_review_arguments")
        if hashes:
            digest(value)
        result[kind] = value
    return result


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        artifacts = keyed_options(args.artifact)
        pins = keyed_options(args.expected_sha256, hashes=True)
    except InvalidArtifact:
        parser.error(None)
    review = build_review(artifacts, pins, args.require or PRIMARY_KINDS)
    encoded = json.dumps(review, sort_keys=True, indent=2, allow_nan=False) + "\n"
    markdown = render_markdown(review)
    try:
        outputs = [(path, content) for path, content in
                   ((args.json_out, encoded), (args.markdown_out, markdown)) if path is not None]
        if outputs:
            if any(".." in path.parts for path, _ in outputs):
                raise OverwriteConflict
            input_paths = {Path(path).absolute() for path in artifacts.values()}
            output_paths = {path.absolute() for path, _ in outputs}
            if len(output_paths) != len(outputs) or output_paths & input_paths:
                raise OverwriteConflict
        for path, content in outputs:
            atomic_write_bytes(path, content.encode("utf-8"))
    except (OSError, ValueError, RuntimeError, OverwriteConflict, SymlinkTargetRefused):
        print("Reviewer output refused; use a new regular output path.", file=sys.stderr)
        return 1
    if args.format in ("json", "both"):
        print(encoded, end="")
    if args.format in ("markdown", "both"):
        print(markdown, end="")
    return int(review["status"] != "review_ready")


if __name__ == "__main__":
    raise SystemExit(main())
