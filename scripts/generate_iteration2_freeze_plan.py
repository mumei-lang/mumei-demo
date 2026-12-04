"""Iteration-2 v2 freeze plan generator machinery.

Builds a schema-valid `mumei-demo.iteration2-evaluation-plan/v2` from a pinned
iteration-1 measurement report artifact plus a deterministic outcome-blind
cohort selection rule. This is producer MACHINERY ONLY: it never generates
candidates, never observes or adjusts real iteration-2 measurement outcomes,
and running it is not a freeze execution. Real measurement before freeze
requires a separate operational protocol.

Cohort selection rule (verbatim declared in the plan): defect ids are the
assignment unit — runs of the same defect never split across cohorts. Defect
ids carrying declared visible rows are assigned to training first (visible
rows are a declared binary-visibility input under the one-way knowledge flow
boundary, never outcome-dependent tuning); all remaining defect ids are
distributed round-robin in lexicographic order across confirmatory, held_out,
auxiliary. If any cohort ends up empty the generator fails closed and emits no
plan.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import validate_iteration2_v2_schemas as v2  # noqa: E402

INPUT_SCHEMA = "mumei-demo.replacement-implementation-recheck/v0"

SELECTION_RULE_TEXT = (
    "deterministic outcome-blind defect-id assignment: defect ids carrying declared "
    "visible rows are assigned to training first (visible rows are a declared "
    "binary-visibility input, never outcome-dependent tuning); all remaining defect "
    "ids are distributed round-robin in lexicographic order across confirmatory, "
    "held_out, auxiliary; runs of the same defect never split across cohorts"
)

ARITHMETIC_ASSUMPTION = (
    "witness replay arithmetic semantics (intermediate overflow, bitvector width) is "
    "unpinned in this schema lane — cited artifacts carry their own evaluation "
    "semantics as a boundary assumption"
)

COHORT_ROTATION = ("confirmatory", "held_out", "auxiliary")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_iteration1_report(path: Path) -> tuple[dict, bytes, list[str]]:
    problems: list[str] = []
    try:
        data = path.read_bytes()
    except OSError as exc:
        return {}, b"", [f"input artifact unreadable: {exc}"]
    try:
        report = json.loads(data)
    except json.JSONDecodeError as exc:
        return {}, b"", [f"input artifact malformed JSON: {exc}"]
    if not isinstance(report, dict) or report.get("schema") != INPUT_SCHEMA:
        problems.append(f"input artifact schema must be exactly {INPUT_SCHEMA}")
        return {}, b"", problems
    rows = report.get("rows")
    if not isinstance(rows, list) or not rows:
        problems.append("input artifact rows missing or empty")
        return {}, b"", problems
    seen = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            problems.append(f"input artifact rows[{index}] not an object")
            continue
        key = (row.get("id"), row.get("run"))
        if not isinstance(key[0], str) or not isinstance(key[1], int) or isinstance(key[1], bool):
            problems.append(f"input artifact rows[{index}] malformed id/run")
            continue
        if key in seen:
            problems.append(f"input artifact duplicate row {key[0]}/run{key[1]}")
        seen.add(key)
        for boolean_key in ("baseline_is_false_acceptance", "baseline_is_correct_behavior"):
            if not isinstance(row.get(boolean_key), bool):
                problems.append(f"input artifact rows[{index}].{boolean_key}: verbatim boolean missing — never re-derive from outcome pairs")
        for outcome_key in ("baseline_buggy_outcome_verbatim", "baseline_fixed_outcome_verbatim"):
            if row.get(outcome_key) not in v2.BASELINE_OUTCOMES:
                problems.append(f"input artifact rows[{index}].{outcome_key}: not a verbatim baseline outcome")
    return report, data, problems


def assign_cohorts(rows: list[dict], visible_defect_ids: set[str]) -> tuple[dict, list[str]]:
    """Defect-id unit assignment. Returns ({cohort_name: [defect_ids]}, problems)."""
    problems: list[str] = []
    defect_ids = sorted({row["id"] for row in rows})
    training = sorted(defect for defect in defect_ids if defect in visible_defect_ids)
    rest = [defect for defect in defect_ids if defect not in visible_defect_ids]
    assignment: dict[str, list[str]] = {"training": list(training), "confirmatory": [], "held_out": [], "auxiliary": []}
    for index, defect in enumerate(rest):
        assignment[COHORT_ROTATION[index % 3]].append(defect)
    for name in v2.COHORT_NAMES:
        if not assignment[name]:
            problems.append(f"cohort {name} would be empty — generator fails closed, no plan emitted")
    return assignment, problems


def build_plan(report: dict, artifact_bytes: bytes, artifact_reference: str,
               candidate_manifest: dict | None, visible_defect_ids: set[str] | None = None,
               executor_identity: dict | None = None, candidate_manifest_bytes: bytes | None = None) -> tuple[dict | None, list[str]]:
    problems: list[str] = []
    rows = report["rows"]

    # declared visible rows: conservative superset of iteration-1 false-acceptance rows
    if visible_defect_ids is None:
        visible_defect_ids = {row["id"] for row in rows if row["baseline_is_false_acceptance"]}
    visible_keys = sorted(
        ({"id": row["id"], "run": row["run"]} for row in rows if row["id"] in visible_defect_ids),
        key=lambda k: (k["id"], k["run"]),
    )

    assignment, assign_problems = assign_cohorts(rows, visible_defect_ids)
    problems.extend(assign_problems)
    digest = _sha256_bytes(artifact_bytes)
    cohorts: dict = {}
    defect_to_cohort = {defect: name for name, defects in assignment.items() for defect in defects}
    for name in v2.COHORT_NAMES:
        cohort_rows = [row for row in rows if defect_to_cohort[row["id"]] == name]
        keys = sorted(({"id": row["id"], "run": row["run"]} for row in cohort_rows), key=lambda k: (k["id"], k["run"]))
        labels = {}
        row_mapping = {}
        for position, row in enumerate(sorted(cohort_rows, key=lambda r: (r["id"], r["run"]))):
            rendered = f"{row['id']}/run{row['run']}"
            labels[rendered] = {
                "buggy_outcome": row["baseline_buggy_outcome_verbatim"],
                "fixed_outcome": row["baseline_fixed_outcome_verbatim"],
                "is_false_acceptance": row["baseline_is_false_acceptance"],
                "is_correct_behavior": row["baseline_is_correct_behavior"],
            }
            row_mapping[rendered] = f"rows[id={row['id']},run={row['run']}]"
        distinct = len({row["id"] for row in cohort_rows})
        fa_keys = [k for k in labels if labels[k]["is_false_acceptance"] is True]
        correct_keys = [k for k in labels if labels[k]["is_correct_behavior"] is True]
        unclassified = [k for k in labels if not labels[k]["is_false_acceptance"] and not labels[k]["is_correct_behavior"]]
        cohorts[name] = {
            "keys": keys,
            "denominators": {"rows": len(keys), "distinct_defects": distinct},
            "baseline_composition": {
                "false_acceptance_rows": len(fa_keys),
                "correct_behavior_rows": len(correct_keys),
                "false_acceptance_distinct_defects": len({k.split("/run", 1)[0] for k in fa_keys}),
                "correct_behavior_distinct_defects": len({k.split("/run", 1)[0] for k in correct_keys}),
                "unclassified_rows": len(unclassified),
            },
            "baseline_labels": labels,
            "baseline_labels_binding": {
                "artifact_schema": INPUT_SCHEMA,
                "artifact_reference": artifact_reference,
                "sha256": digest,
                "row_mapping": row_mapping,
            },
            "role": name,
            "selection_rule": {
                "kind": "deterministic_outcome_blind",
                "rule_text": SELECTION_RULE_TEXT,
                "outcome_blind": True,
            },
        }

    policy_document = None
    if candidate_manifest is not None:
        candidate_bytes = {
            "manifest_digest": candidate_manifest["manifest_digest"],
            "manifest_reference": candidate_manifest["manifest_reference"],
            "byte_count": candidate_manifest["byte_count"],
        }
        provenance = {"class": candidate_manifest.get("provenance_class", "producer_declared"), "trust_basis": v2.PRODUCER_DECLARED_TRUST_BASIS, "note": "candidate manifest pinned from generator input — declared, never machine-verified"}
        policy_document = candidate_manifest.get("policy_document")
        # manifest document validation: schema/exact coverage plus raw-artifact-bytes
        # digest and byte_count consistency. the pin binds the manifest file bytes
        # themselves (matching the consumer re-check lane); canonical re-serialization
        # is a schema-validation aid only, never the digest basis.
        if candidate_manifest_bytes is not None:
            try:
                candidate_manifest_doc = json.loads(candidate_manifest_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                problems.append(f"candidate manifest document bytes are not valid JSON: {exc}")
                candidate_manifest_doc = None
            if isinstance(candidate_manifest_doc, dict):
                expected = set()
                for name in v2.COHORT_NAMES:
                    for key in cohorts[name]["keys"]:
                        rendered = f"{key['id']}/run{key['run']}"
                        expected.add(rendered)
                problems.extend(v2.validate_candidate_manifest(candidate_manifest_doc, expected_keys=expected))
                if hashlib.sha256(candidate_manifest_bytes).hexdigest() != candidate_manifest["manifest_digest"]:
                    problems.append("candidate manifest digest does not match the raw manifest artifact bytes")
                if len(candidate_manifest_bytes) != candidate_manifest["byte_count"]:
                    problems.append("candidate byte_count does not match the raw manifest artifact byte length")
            elif candidate_manifest_doc is not None:
                problems.append("candidate manifest document: not a JSON object")
        else:
            problems.append("candidate manifest pin without the manifest document is prohibited — exact cohort-key coverage cannot be machine-verified")
        # executor coherence: a real (producer_declared) pin must never ride on synthetic machinery
        active_executor = executor_identity if executor_identity is not None else {"mode": "synthetic_no_measurement"}
        if active_executor.get("mode") != "pinned_binary":
            problems.append("candidate manifest pin requires measurement_executor pinned_binary — synthetic machinery output must never impersonate a real measurement plan")
    else:
        candidate_bytes = {
            "manifest_digest": "0" * 64,
            "manifest_reference": "synthetic://dry-run-no-candidates",
            "byte_count": 1,
        }
        provenance = {"class": "synthetic", "note": "synthetic dry-run placeholder — no real candidate bytes exist; this plan is never a real freeze"}

    table = [
        {"precedence": 1, "classification": "not_established", "role": "guard", "conditions": {"solver_operational_failure": True}},
        {"precedence": 2, "classification": "not_established", "role": "guard", "conditions": {"vacuity_control_failure": True}},
        {"precedence": 3, "classification": "false_acceptance_resolution", "role": "decision",
         "conditions": {"baseline_false_acceptance": True, "post_buggy": "refuted", "post_fixed": "proven"}},
        {"precedence": 4, "classification": "over_strengthening_indicator", "role": "decision",
         "conditions": {"baseline_false_acceptance": True, "post_buggy": "refuted", "post_fixed": "not_proven"}},
        {"precedence": 5, "classification": "not_resolved", "role": "decision",
         "conditions": {"baseline_false_acceptance": True, "post_buggy": "not_refuted"}},
        {"precedence": 6, "classification": "correct_behavior_retained", "role": "decision",
         "conditions": {"baseline_correct_behavior": True, "post_buggy": "refuted", "post_fixed": "proven"}},
        {"precedence": 7, "classification": "regression", "role": "decision",
         "conditions": {"baseline_correct_behavior": True}},
        {"precedence": 8, "classification": "not_established", "role": "catchall", "conditions": {}},
    ]

    plan = {
        "schema_version": v2.PLAN_V2_SCHEMA,
        "declared_iteration1_visible_rows": {
            "rows": visible_keys,
            "visibility": "binary",
            "boundary": v2.VISIBLE_ROWS_BOUNDARY,
            "post_hoc_tuning_prohibited": True,
        },
        "candidate_generation": {
            "policy_id": "iteration2-generation-policy-v1",
            "candidate_bytes": candidate_bytes,
            "provenance": provenance,
            "policy_document": policy_document if candidate_manifest is not None else None,
        },
        "cohorts": cohorts,
        "classification": {
            "schema_version": "mumei-demo.iteration2-classification/v2",
            "decision_table": table,
            "not_established_rules": [
                "solver operational failure anywhere in the measurement lane",
                "vacuity control failure for the row's candidate requires",
            ],
            "merged_outcome_fields_prohibited": ["outcome", "merged_outcome", "post_replacement_outcome"],
        },
        "vacuity_control": {
            "procedure": "replay the pinned requires-region witness against the candidate requires inside the bounded fragment",
            "failure_classification": "not_established",
            "resolution_promotion_prohibited": True,
            "verdict_vocabulary": sorted(v2.VACUITY_VOCABULARY),
        },
        "admission_vocabulary_boundary": {
            "retention_vocabulary": sorted(v2.RETENTION_VOCABULARY),
            "vacuity_vocabulary": sorted(v2.VACUITY_VOCABULARY),
            "direct_injection_prohibited": True,
            "retention_source": "baseline_defect_witness_retention_evaluator_only",
        },
        "digest_manifest": {
            "canonicalization": v2.CANONICALIZATION,
            "canonicalization_spec": v2.CANONICALIZATION_SPEC,
            "plan_digest_algorithm": "sha256",
        },
        "negative_controls": [
            "requires_witness verdicts never enter admission diagnostics directly",
            "held_out keys never referenced by pre-evaluation artifacts (producer-declared trust assumption)",
        ],
        "post_outcome_invalidation": {"rules": list(v2.REQUIRED_INVALIDATION_RULES)},
        "measurement_executor": executor_identity if executor_identity is not None else {"mode": "synthetic_no_measurement"},
        "arithmetic_semantics_assumption": ARITHMETIC_ASSUMPTION,
    }
    if problems:
        return None, problems
    return plan, problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="iteration-2 v2 freeze plan generator machinery")
    parser.add_argument("--iteration1-report", required=True, help="path to pinned iteration-1 measurement report artifact")
    parser.add_argument("--artifact-reference", required=True, help="canonical reference string for the artifact")
    parser.add_argument("--candidate-manifest", help="optional JSON file with manifest_digest/manifest_reference/byte_count for real candidate pinning")
    parser.add_argument("--candidate-manifest-document", help="optional canonical candidate manifest document JSON to validate against the pin")
    parser.add_argument("--executor-identity", help="optional JSON file pinning the measurement executor identity; absent means synthetic_no_measurement")
    parser.add_argument("--output", required=True, help="output path for the generated plan JSON")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    report, data, problems = load_iteration1_report(Path(args.iteration1_report))
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    candidate_manifest = None
    if args.candidate_manifest:
        try:
            candidate_manifest = json.loads(Path(args.candidate_manifest).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FAIL: candidate manifest unreadable or malformed JSON: {exc}")
            return 1
        if not isinstance(candidate_manifest, dict):
            print("FAIL: candidate manifest is not a JSON object")
            return 1
        for key in ("manifest_digest", "manifest_reference", "byte_count"):
            if key not in candidate_manifest:
                print(f"FAIL: candidate manifest missing {key}")
                return 1
    manifest_bytes = None
    if args.candidate_manifest_document:
        try:
            manifest_bytes = Path(args.candidate_manifest_document).read_bytes()
        except OSError as exc:
            print(f"FAIL: candidate manifest document unreadable: {exc}")
            return 1
    if candidate_manifest is not None and manifest_bytes is None:
        print("FAIL: --candidate-manifest requires --candidate-manifest-document — exact cohort-key coverage must be machine-verified; only synthetic dry-run may omit the document")
        return 1
    if manifest_bytes is not None and candidate_manifest is None:
        print("FAIL: --candidate-manifest-document without --candidate-manifest pin is meaningless")
        return 1
    executor_identity = None
    if args.executor_identity:
        try:
            executor_identity = json.loads(Path(args.executor_identity).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FAIL: executor identity unreadable or malformed JSON: {exc}")
            return 1
        if not isinstance(executor_identity, dict):
            print("FAIL: executor identity is not a JSON object")
            return 1
    plan, problems = build_plan(report, data, args.artifact_reference, candidate_manifest,
                                executor_identity=executor_identity, candidate_manifest_bytes=manifest_bytes)
    if problems or plan is None:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    validation = v2.validate_plan_v2(plan)
    if validation:
        for problem in validation:
            print(f"FAIL: generated plan does not validate: {problem}")
        return 1
    plan["plan_digest"] = v2.plan_digest(plan)
    validation = v2.validate_plan_v2(plan)
    if validation:
        for problem in validation:
            print(f"FAIL: digested plan does not validate: {problem}")
        return 1
    Path(args.output).write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    print(f"PASS: freeze plan written to {args.output} (digest {plan['plan_digest']}) — this is machinery output, not a freeze execution")
    return 0


if __name__ == "__main__":
    sys.exit(main())
