#!/usr/bin/env python3
"""Validation machinery for frozen iteration-2 replacement-measurement plans.

This module only validates pre-registered evidence shape. It does not generate
candidates, evaluate replacement contracts, or judge semantic adequacy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

PLAN_SCHEMA_VERSION = "mumei-demo.iteration2-evaluation-plan/v1"
ADMISSION_SCHEMA_VERSION = "mumei-demo.iteration2-candidate-admission/v1"
CLASSIFICATION_SCHEMA_VERSION = "mumei-demo.iteration2-classification/v1"
CANDIDATE_SCHEMA_VERSION = "mumei-demo.iteration2-candidate/v1"
CANONICALIZATION = "json-utf8-sort-keys-compact-excluding-plan_digest"
ALLOWED_CLASSIFICATIONS = {
    "false_acceptance_resolution",
    "over_strengthening_indicator",
    "regression",
    "correct_behavior_retained",
    "not_resolved",
    "not_established",
}
COHORT_NAMES = ("training", "confirmatory", "held_out", "auxiliary")
MERGED_FIELD_NAMES = {"outcome", "merged_outcome", "post_replacement_outcome"}
WITNESS_STATUSES = {"retained", "excluded", "unknown"}
CANDIDATE_FIELDS = {
    "schema_version",
    "atom",
    "params",
    "types",
    "struct_defs",
    "requires",
    "ensures",
    "provenance",
    "policy_id",
}


def canonical_bytes(plan: dict) -> bytes:
    """Canonical bytes for a plan digest. The optional embedded digest is excluded."""
    payload = {key: value for key, value in plan.items() if key != "plan_digest"}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def plan_digest(plan: dict) -> str:
    return hashlib.sha256(canonical_bytes(plan)).hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _exact_keys(obj: object, expected: set[str], path: str, problems: list[str]) -> bool:
    if not isinstance(obj, dict):
        problems.append(f"{path}: expected object")
        return False
    actual = set(obj)
    if actual != expected:
        problems.append(f"{path}: shape mismatch; missing={sorted(expected - actual)} unknown={sorted(actual - expected)}")
        return False
    return True


def _sha256(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _cohort_key(key: object) -> str | None:
    if not isinstance(key, dict) or set(key) != {"id", "run"}:
        return None
    cid, run = key.get("id"), key.get("run")
    if (not isinstance(cid, str) or not re.fullmatch(r"[A-Z0-9]+-D[0-9]+", cid)
            or not isinstance(run, int) or isinstance(run, bool) or run < 1):
        return None
    return f"{cid}/run{run}"


def _inside_cohort_baseline_labels(path: str) -> bool:
    parts = path.split(".")
    return len(parts) >= 4 and parts[0] == "plan" and parts[1] == "cohorts" and parts[2] in COHORT_NAMES and parts[3] == "baseline_labels"


def _scan_merged_fields(value: object, path: str, problems: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if key in MERGED_FIELD_NAMES:
                problems.append(f"{child_path}: merged outcome fields are prohibited")
            if key in {"buggy_outcome", "fixed_outcome"} and not _inside_cohort_baseline_labels(child_path):
                problems.append(f"{child_path}: bare outcome field outside baseline_labels may merge baseline and post outcomes")
            _scan_merged_fields(child, child_path, problems)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _scan_merged_fields(child, f"{path}[{index}]", problems)


def _validate_cohort(name: str, cohort: object, problems: list[str]) -> set[str]:
    path = f"cohorts.{name}"
    keys: set[str] = set()
    if not _exact_keys(cohort, {"keys", "denominators", "baseline_labels"}, path, problems):
        return keys
    assert isinstance(cohort, dict)
    raw_keys = cohort["keys"]
    if not isinstance(raw_keys, list) or not raw_keys:
        problems.append(f"{path}.keys: empty cohort denominator is prohibited")
        return keys
    parsed = []
    for index, item in enumerate(raw_keys):
        rendered = _cohort_key(item)
        if rendered is None:
            problems.append(f"{path}.keys[{index}]: malformed cohort key")
        else:
            parsed.append(rendered)
    if len(parsed) != len(set(parsed)):
        problems.append(f"{path}.keys: duplicate cohort key")
    keys = set(parsed)

    denominators = cohort["denominators"]
    if _exact_keys(denominators, {"rows", "distinct_defects"}, f"{path}.denominators", problems):
        rows = denominators.get("rows")
        distinct = denominators.get("distinct_defects")
        defect_count = len({key.split("/run", 1)[0] for key in keys})
        if not isinstance(rows, int) or isinstance(rows, bool) or not isinstance(distinct, int) or isinstance(distinct, bool):
            problems.append(f"{path}.denominators: rows and distinct_defects must be integers")
        if rows != len(keys):
            problems.append(f"{path}.denominators.rows: expected {len(keys)}, got {rows!r}")
        if distinct != defect_count:
            problems.append(f"{path}.denominators.distinct_defects: expected {defect_count}, got {distinct!r}")
        if not rows or not distinct:
            problems.append(f"{path}.denominators: empty denominator is prohibited")

    labels = cohort["baseline_labels"]
    if not isinstance(labels, dict):
        problems.append(f"{path}.baseline_labels: expected object")
    elif set(labels) != keys:
        problems.append(f"{path}.baseline_labels: labels must exactly cover cohort keys")
    else:
        for key, label in labels.items():
            if not _exact_keys(label, {"buggy_outcome", "fixed_outcome", "is_false_acceptance", "is_correct_behavior"}, f"{path}.baseline_labels.{key}", problems):
                continue
            for outcome_key in ("buggy_outcome", "fixed_outcome"):
                if not isinstance(label[outcome_key], str) or label[outcome_key] not in {"proven", "refuted", "inconclusive"}:
                    problems.append(f"{path}.baseline_labels.{key}.{outcome_key}: unknown baseline outcome")
            if not isinstance(label["is_false_acceptance"], bool) or not isinstance(label["is_correct_behavior"], bool):
                problems.append(f"{path}.baseline_labels.{key}: baseline booleans must be verbatim booleans")
    return keys


def validate_plan(plan: object) -> list[str]:
    problems: list[str] = []
    expected = {
        "schema_version", "candidate_generation", "cohorts", "classification", "vacuity_control",
        "digest_manifest", "negative_controls", "post_outcome_invalidation",
    }
    if not isinstance(plan, dict):
        return ["plan: expected object"]
    if "plan_digest" in plan:
        expected.add("plan_digest")
    _exact_keys(plan, expected, "plan", problems)
    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        problems.append("plan.schema_version: unknown schema")

    generation = plan.get("candidate_generation")
    if _exact_keys(generation, {"policy_id", "candidate_bytes", "provenance"}, "candidate_generation", problems):
        assert isinstance(generation, dict)
        if not generation.get("policy_id") or not isinstance(generation.get("policy_id"), str):
            problems.append("candidate_generation.policy_id: required non-empty string")
        candidate_bytes = generation["candidate_bytes"]
        if _exact_keys(candidate_bytes, {"manifest_digest", "manifest_reference", "byte_count"}, "candidate_generation.candidate_bytes", problems):
            if not _sha256(candidate_bytes.get("manifest_digest")):
                problems.append("candidate_generation.candidate_bytes.manifest_digest: malformed sha256")
            if not candidate_bytes.get("manifest_reference"):
                problems.append("candidate_generation.candidate_bytes.manifest_reference: required")
            byte_count = candidate_bytes.get("byte_count")
            if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 1:
                problems.append("candidate_generation.candidate_bytes.byte_count: must be positive integer")
        manifest_reference = generation.get("candidate_bytes", {}).get("manifest_reference") if isinstance(generation.get("candidate_bytes"), dict) else None
        if manifest_reference is not None and not isinstance(manifest_reference, str):
            problems.append("candidate_generation.candidate_bytes.manifest_reference: must be a string")
        if not isinstance(generation.get("provenance"), dict) or not generation.get("provenance"):
            problems.append("candidate_generation.provenance: required non-empty object")

    cohorts = plan.get("cohorts")
    all_keys: dict[str, str] = {}
    if _exact_keys(cohorts, set(COHORT_NAMES), "cohorts", problems):
        assert isinstance(cohorts, dict)
        for name in COHORT_NAMES:
            for key in _validate_cohort(name, cohorts[name], problems):
                if key in all_keys:
                    problems.append(f"cohorts: key {key} overlaps {all_keys[key]} and {name}")
                all_keys[key] = name

    classification = plan.get("classification")
    if _exact_keys(classification, {"schema_version", "decision_table", "not_established_rules", "merged_outcome_fields_prohibited"}, "classification", problems):
        assert isinstance(classification, dict)
        if classification["schema_version"] != CLASSIFICATION_SCHEMA_VERSION:
            problems.append("classification.schema_version: unknown schema")
        table = classification["decision_table"]
        seen = []
        if not isinstance(table, list):
            problems.append("classification.decision_table: expected array")
        else:
            for index, row in enumerate(table):
                if not _exact_keys(row, {"classification", "when"}, f"classification.decision_table[{index}]", problems):
                    continue
                value = row["classification"]
                if not isinstance(value, str) or value not in ALLOWED_CLASSIFICATIONS:
                    problems.append(f"classification.decision_table[{index}]: undefined classification {value!r}")
                else:
                    seen.append(value)
                if not isinstance(row.get("when"), str) or not row.get("when"):
                    problems.append(f"classification.decision_table[{index}].when: required non-empty string")
            if set(seen) != ALLOWED_CLASSIFICATIONS or len(seen) != len(set(seen)):
                problems.append("classification.decision_table: must define every frozen classification exactly once")
        rules = classification["not_established_rules"]
        if not isinstance(rules, list) or not rules or not all(isinstance(rule, str) and rule for rule in rules):
            problems.append("classification.not_established_rules: required non-empty string array")
        prohibited = classification["merged_outcome_fields_prohibited"]
        prohibited_set = set(prohibited) if isinstance(prohibited, list) and all(isinstance(item, str) for item in prohibited) else set()
        if not isinstance(prohibited, list) or len(prohibited_set) != len(prohibited) or not {"buggy_outcome", "fixed_outcome"}.issubset(prohibited_set):
            problems.append("classification.merged_outcome_fields_prohibited: must prohibit bare buggy_outcome and fixed_outcome in report rows")

    vacuity = plan.get("vacuity_control")
    if _exact_keys(vacuity, {"procedure", "failure_classification", "resolution_promotion_prohibited", "direct_requires_witness"}, "vacuity_control", problems):
        assert isinstance(vacuity, dict)
        if vacuity["failure_classification"] != "not_established":
            problems.append("vacuity_control.failure_classification: control failure must be not_established")
        if vacuity["resolution_promotion_prohibited"] is not True:
            problems.append("vacuity_control.resolution_promotion_prohibited: must be true")
        for field in ("procedure", "direct_requires_witness"):
            if not isinstance(vacuity.get(field), str) or not vacuity.get(field):
                problems.append(f"vacuity_control.{field}: required non-empty string")

    digest_manifest = plan.get("digest_manifest")
    if _exact_keys(digest_manifest, {"canonicalization", "plan_digest_algorithm", "artifacts"}, "digest_manifest", problems):
        assert isinstance(digest_manifest, dict)
        if digest_manifest["canonicalization"] != CANONICALIZATION:
            problems.append("digest_manifest.canonicalization: unknown canonicalization")
        if digest_manifest["plan_digest_algorithm"] != "sha256":
            problems.append("digest_manifest.plan_digest_algorithm: must be sha256")
        artifacts = digest_manifest["artifacts"]
        artifact_by_path = {}
        if not isinstance(artifacts, list) or not artifacts:
            problems.append("digest_manifest.artifacts: required non-empty array")
        else:
            for index, artifact in enumerate(artifacts):
                allowed = {"path", "sha256", "bytes"}
                if not _exact_keys(artifact, allowed, f"digest_manifest.artifacts[{index}]", problems):
                    continue
                path = artifact["path"]
                if (not isinstance(path, str) or not path or path.startswith("/") or "\\" in path
                        or ".." in Path(path).parts):
                    problems.append(f"digest_manifest.artifacts[{index}].path: unsafe path")
                elif path in artifact_by_path:
                    problems.append(f"digest_manifest.artifacts[{index}].path: duplicate artifact path")
                else:
                    artifact_by_path[path] = artifact
                if not _sha256(artifact.get("sha256")):
                    problems.append(f"digest_manifest.artifacts[{index}].sha256: malformed sha256")
                byte_count = artifact.get("bytes")
                if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 1:
                    problems.append(f"digest_manifest.artifacts[{index}].bytes: must be positive integer")

        generation = plan.get("candidate_generation")
        if isinstance(generation, dict) and isinstance(generation.get("candidate_bytes"), dict):
            candidate_bytes = generation["candidate_bytes"]
            reference = candidate_bytes.get("manifest_reference")
            artifact = artifact_by_path.get(reference) if isinstance(reference, str) else None
            if isinstance(reference, str) and reference and artifact is None:
                problems.append("digest_manifest.artifacts: missing artifact entry for candidate bytes manifest_reference")
            elif artifact is not None:
                if artifact.get("sha256") != candidate_bytes.get("manifest_digest"):
                    problems.append("digest_manifest.artifacts: candidate bytes digest does not match manifest_reference artifact")
                if artifact.get("bytes") != candidate_bytes.get("byte_count"):
                    problems.append("digest_manifest.artifacts: candidate bytes byte_count does not match manifest_reference artifact")

    controls = plan.get("negative_controls")
    if not isinstance(controls, list) or not controls:
        problems.append("negative_controls: required non-empty array")
    else:
        for index, control in enumerate(controls):
            if _exact_keys(control, {"name", "invariant"}, f"negative_controls[{index}]", problems):
                if (not isinstance(control.get("name"), str) or not control.get("name")
                        or not isinstance(control.get("invariant"), str) or not control.get("invariant")):
                    problems.append(f"negative_controls[{index}]: name and invariant are required non-empty strings")

    invalidation = plan.get("post_outcome_invalidation")
    if _exact_keys(invalidation, {"conditions", "effect"}, "post_outcome_invalidation", problems):
        assert isinstance(invalidation, dict)
        conditions = invalidation["conditions"]
        if not isinstance(conditions, list) or not conditions or not all(isinstance(item, str) and item for item in conditions):
            problems.append("post_outcome_invalidation.conditions: required non-empty string array")
        if not isinstance(invalidation.get("effect"), str) or not invalidation.get("effect"):
            problems.append("post_outcome_invalidation.effect: required non-empty string")

    _scan_merged_fields(plan, "plan", problems)
    if "plan_digest" in plan:
        if not _sha256(plan["plan_digest"]):
            problems.append("plan.plan_digest: malformed sha256")
        elif plan["plan_digest"] != plan_digest(plan):
            problems.append("plan.plan_digest: does not match canonical bytes")
    return problems


def validate_report_plan_binding(report: object, plan: dict) -> list[str]:
    if not isinstance(report, dict):
        return ["report: expected object"]
    bound = report.get("evaluation_plan_digest")
    if not _sha256(bound):
        return ["report.evaluation_plan_digest: missing or malformed"]
    return [] if bound == plan_digest(plan) else ["report.evaluation_plan_digest: does not match frozen plan digest"]


def validate_candidate(candidate: object, expected_policy_id: str | None = None) -> list[str]:
    problems: list[str] = []
    if not _exact_keys(candidate, CANDIDATE_FIELDS, "candidate", problems):
        return problems
    assert isinstance(candidate, dict)
    if candidate["schema_version"] != CANDIDATE_SCHEMA_VERSION:
        problems.append("candidate.schema_version: unknown schema")
    if not isinstance(candidate["atom"], str) or not candidate["atom"]:
        problems.append("candidate.atom: required non-empty string")
    params = candidate["params"]
    if not isinstance(params, list):
        problems.append("candidate.params: expected array")
    else:
        names = []
        for index, param in enumerate(params):
            if not _exact_keys(param, {"name", "type"}, f"candidate.params[{index}]", problems):
                continue
            if not isinstance(param.get("name"), str) or not isinstance(param.get("type"), str) or not param.get("name") or not param.get("type"):
                problems.append(f"candidate.params[{index}]: name and type are required non-empty strings")
            elif param["name"] in names:
                problems.append(f"candidate.params[{index}]: duplicate parameter name")
            else:
                names.append(param["name"])
    types = candidate["types"]
    if not isinstance(types, dict):
        problems.append("candidate.types: expected object mapping parameter names to types")
    elif isinstance(params, list):
        param_types = {}
        for param in params:
            if isinstance(param, dict) and isinstance(param.get("name"), str):
                param_types[param["name"]] = param.get("type")
        if set(types) != set(param_types):
            problems.append("candidate.types: must exactly cover candidate.params names")
        else:
            for name, declared_type in types.items():
                if not isinstance(declared_type, str) or not declared_type:
                    problems.append(f"candidate.types.{name}: required non-empty string")
                elif declared_type != param_types.get(name):
                    problems.append(f"candidate.types.{name}: must match candidate.params type verbatim")
    if not isinstance(candidate["struct_defs"], list) or not all(isinstance(item, str) and item for item in candidate["struct_defs"]):
        problems.append("candidate.struct_defs: expected non-empty string array")
    for field in ("requires", "ensures", "policy_id"):
        if not isinstance(candidate[field], str) or not candidate[field]:
            problems.append(f"candidate.{field}: required non-empty string")
    if not isinstance(candidate["provenance"], dict) or not candidate["provenance"]:
        problems.append("candidate.provenance: required non-empty object")
    if expected_policy_id is not None and isinstance(candidate["policy_id"], str) and candidate["policy_id"] != expected_policy_id:
        problems.append("candidate.policy_id: does not match frozen candidate generation policy id")
    return problems


def admission_record(candidate: object, witness_status: str = "unknown", witness_basis: str = "not evaluated by the outcome-blind skeleton", expected_policy_id: str | None = None) -> dict:
    problems = validate_candidate(candidate, expected_policy_id)
    if witness_status not in WITNESS_STATUSES:
        problems.append("witness_status: must be retained, excluded, or unknown")
    if not isinstance(witness_basis, str) or not witness_basis:
        problems.append("witness_basis: required non-empty string")
    return {
        "schema_version": ADMISSION_SCHEMA_VERSION,
        "valid": not problems,
        "problems": problems,
        "candidate_digest": sha256_json(candidate),
        "witness_diagnostic": {
            "status": witness_status if witness_status in WITNESS_STATUSES else "unknown",
            "basis": witness_basis,
            "evidence_class": "caller_supplied_pre_execution_diagnostic_unverified",
            "claim_limit": "pre-execution domain diagnostic only; never separation, correctness, adequacy, or detection evidence",
        },
        "semantic_adequacy": "not_evaluated",
        "separation_capability": "not_claimed_even_if_witness_retained",
    }


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate object key")
        result[key] = value
    return result


def _reject_json_constant(_value: str) -> object:
    raise ValueError("non-finite JSON constant")


def _finite_json_float(value: str) -> float:
    parsed = float(value)
    if parsed in (float("inf"), float("-inf")) or parsed != parsed:
        raise ValueError("non-finite JSON number")
    return parsed


def _load_json(path: Path) -> object:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_json_constant,
        parse_float=_finite_json_float,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--report", type=Path, help="optional report JSON to check for evaluation_plan_digest binding")
    parser.add_argument("--candidate", type=Path, help="optional candidate JSON for outcome-blind admission validation")
    parser.add_argument("--witness-status", choices=sorted(WITNESS_STATUSES), default="unknown")
    parser.add_argument("--witness-basis", default="not evaluated by the outcome-blind skeleton")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        plan = _load_json(args.plan)
    except (OSError, ValueError, UnicodeDecodeError) as error:
        print(json.dumps({"valid": False, "problems": [f"plan not parseable: {type(error).__name__}"]}, sort_keys=True))
        return 1
    problems = validate_plan(plan)
    output = {"valid": not problems, "problems": problems, "plan_digest": plan_digest(plan) if isinstance(plan, dict) else None}
    if args.report is not None and isinstance(plan, dict):
        try:
            output["report_binding_problems"] = validate_report_plan_binding(_load_json(args.report), plan)
        except (OSError, ValueError, UnicodeDecodeError) as error:
            output["report_binding_problems"] = [f"report not parseable: {type(error).__name__}"]
        output["valid"] = output["valid"] and not output["report_binding_problems"]
    if args.candidate is not None:
        try:
            expected_policy_id = None
            if isinstance(plan, dict) and isinstance(plan.get("candidate_generation"), dict):
                expected_policy_id = plan["candidate_generation"].get("policy_id")
            output["admission"] = admission_record(
                _load_json(args.candidate),
                args.witness_status,
                witness_basis=args.witness_basis,
                expected_policy_id=expected_policy_id,
            )
        except (OSError, ValueError, UnicodeDecodeError) as error:
            output["admission"] = {"valid": False, "problems": [f"candidate not parseable: {type(error).__name__}"]}
        output["valid"] = output["valid"] and output["admission"]["valid"]
    print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if output["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
