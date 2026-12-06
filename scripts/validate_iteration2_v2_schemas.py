"""Iteration-2 v2 freeze/report schema validation machinery.

Validates `mumei-demo.iteration2-evaluation-plan/v2` pre-registration plans and
`mumei-demo.iteration2-measurement-report/v1` measurement reports as fail-closed
shape/digest/vocabulary evidence. This module never generates candidates, never
observes or adjusts real measurement outcomes, and never executes solver or
binary artifacts. v1 machinery in validate_iteration2_evaluation_plan.py is
untouched; v2 is a separate schema family with stricter machine-verifiable
shape for declared iteration-1 visibility, precedence-ordered classification,
and explicit vocabulary separation between direct requires-witness vacuity
scaffolding and pinned baseline defect witness retention.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

PLAN_V2_SCHEMA = "mumei-demo.iteration2-evaluation-plan/v2"
REPORT_V1_SCHEMA = "mumei-demo.iteration2-measurement-report/v1"
REPLAY_WITNESS_SCHEMA = "mumei-demo.replay-witness-evaluation/v0"
REPLAY_WITNESS_SCHEMAS = {REPLAY_WITNESS_SCHEMA, "mumei-demo.replay-witness-evaluation/v1"}  # v1 adds auxiliary witness_raw_values (#672) — both are honest schema declarations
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
BASELINE_OUTCOMES = {"proven", "refuted", "inconclusive"}
POST_OUTCOMES = {"proven", "refuted", "inconclusive", "unknown", "timeout"}
RETENTION_VOCABULARY = {"retained", "excluded", "unknown", "not_established"}
VACUITY_VOCABULARY = {"nonempty_witness_replayed", "witness_inconsistent", "unknown", "not_established"}

# exact boundary of the v0 replay-witness artifact — must match verbatim
BASELINE_RETENTION_SCHEMA = "mumei-demo.baseline-witness-retention-evaluation/v0"

# provenance vocabularies are deliberately SEPARATE per position — contamination
# in either direction is rejected by disjoint enum membership:
# - witness retention classes are verbatim from the merged #589 evaluator manifest
# - candidate generation classes distinguish synthetic fixtures from real
#   producer-declared candidates; producer_declared is a DECLARATION, never
#   machine-verified provenance — the trust_basis pin makes that structural
# - "synthetic" exists in both vocabularies as the explicit fixture marker only;
#   it never conflates the two roles
WITNESS_PROVENANCE_CLASSES = {"mumei_counterexample_on_buggy", "hand_picked", "undeclared", "synthetic"}
# provenance semantics: `producer_declared` is the trust class a producer declares
# for candidates that actually passed through the uniform-blind generation pipeline
# with policy binding — it does NOT mean "real LLM" (mock pipeline rehearsals are
# producer_declared too). `synthetic` is reserved for hand-authored fixtures and
# dry-run placeholders that never went through generation. the real/rehearsal
# evidence-class separation is carried by the report synthetic boolean and bundle
# boundary — never by this class.
CANDIDATE_PROVENANCE_CLASSES = {"synthetic", "producer_declared"}
PRODUCER_DECLARED_TRUST_BASIS = "producer_declaration_only_not_machine_verified"
CANDIDATE_MANIFEST_SCHEMA = "mumei-demo.iteration2-candidate-manifest/v0"
EXECUTOR_MODES = {"synthetic_no_measurement", "pinned_binary"}
REQUIRED_INVALIDATION_RULES = [
    "pre-evaluation access to held_out rows or artifacts invalidates the plan",
    "post-outcome modification of candidates, cohorts, decision table or denominators invalidates the plan",
    "post-freeze expansion of declared visible rows invalidates the plan",
    "any digest mismatch in pinned artifacts invalidates the plan",
]

CANONICALIZATION_SPEC = (
    "portable canonical JSON: UTF-8 encoding, object keys sorted lexicographically at every depth, "
    "compact separators (no whitespace), integers in minimal decimal form, floats prohibited, "
    "the top-level plan_digest key excluded from the digested payload — implementation-independent"
)

REPLAY_WITNESS_BOUNDARY = (
    "requires-region non-emptiness scaffolding only — never correctness, adequacy, "
    "detection, separation, resolution, or semantic-equivalence evidence; control "
    "failure is never promoted to resolution"
)

VISIBLE_ROWS_BOUNDARY = (
    "iteration-1 outcome knowledge is a declared binary-visibility input to the "
    "generation policy only — one-way flow, never confirmatory evidence, never "
    "post-hoc tuning"
)


def canonical_bytes(plan: dict) -> bytes:
    payload = {key: value for key, value in plan.items() if key != "plan_digest"}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def plan_digest(plan: dict) -> str:
    return hashlib.sha256(canonical_bytes(plan)).hexdigest()


def _sha256(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _exact_keys(obj: object, expected: set, path: str, problems: list) -> bool:
    if not isinstance(obj, dict):
        problems.append(f"{path}: expected object")
        return False
    actual = set(obj)
    if actual != expected:
        problems.append(f"{path}: shape mismatch; missing={sorted(expected - actual)} unknown={sorted(actual - expected)}")
        return False
    return True


def _cohort_key(key: object) -> str | None:
    if not isinstance(key, dict) or set(key) != {"id", "run"}:
        return None
    cid, run = key.get("id"), key.get("run")
    if (not isinstance(cid, str) or not re.fullmatch(r"[A-Z0-9]+-D[0-9]+", cid)
            or not isinstance(run, int) or isinstance(run, bool) or run < 1):
        return None
    return f"{cid}/run{run}"


def _scan_floats(value: object, path: str, problems: list) -> None:
    """Canonicalization prohibits floats — reject them anywhere in plan/report bytes."""
    if isinstance(value, bool):
        return
    if isinstance(value, float):
        problems.append(f"{path}: floats are prohibited by the canonicalization spec")
        return
    if isinstance(value, dict):
        for key, child in value.items():
            _scan_floats(child, f"{path}.{key}" if path else key, problems)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _scan_floats(child, f"{path}[{index}]", problems)


def _scan_merged_fields(value: object, path: str, problems: list) -> None:
    """Recursive scan: merged outcome fields and bare outcome names are prohibited
    anywhere in plan or report evidence rows."""
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if key in MERGED_FIELD_NAMES:
                problems.append(f"{child_path}: merged outcome fields are prohibited")
            if key in {"buggy_outcome", "fixed_outcome"} and "baseline_label" not in path:
                problems.append(f"{child_path}: bare outcome field is prohibited — use baseline_label_reference or post_replacement_* separation")
            _scan_merged_fields(child, child_path, problems)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _scan_merged_fields(child, f"{path}[{index}]", problems)


# ---------------------------------------------------------------------------
# classification decision table — machine-verifiable precedence semantics
# ---------------------------------------------------------------------------
# each rule: {precedence: int, classification: str, conditions: {...}}
# condition keys and value domains:
#   solver_operational_failure: true|false|"any"
#   vacuity_control_failure:    true|false|"any"
#   baseline_false_acceptance:  true|false|"any"
#   baseline_correct_behavior:  true|false|"any"
#   post_buggy:  "refuted"|"not_refuted"|"any"      — refuted is a definite negative
#   post_fixed:  "proven"|"not_proven"|"any"        — not proven != refuted: includes inconclusive/unknown/timeout

CONDITION_KEYS = {
    "solver_operational_failure",
    "vacuity_control_failure",
    "baseline_false_acceptance",
    "baseline_correct_behavior",
    "post_buggy",
    "post_fixed",
}


def _matches(conditions: dict, state: dict) -> bool:
    for key, want in conditions.items():
        got = state[key]
        if want == "any":
            continue
        if key in ("post_buggy", "post_fixed"):
            positive = {"post_buggy": "refuted", "post_fixed": "proven"}[key]
            negative = {"post_buggy": "not_refuted", "post_fixed": "not_proven"}[key]
            if want == positive and got is not True:
                return False
            if want == negative and got is not False:
                return False
        elif got is not want:
            return False
    return True


def _classify_with_table(table: list, state: dict):
    for rule in sorted(table, key=lambda r: r["precedence"]):
        if _matches(rule["conditions"], state):
            return rule["classification"]
    return None


def _canonical_oracle(state: dict) -> str:
    """The frozen strict precedence semantics from the merged pre-registration
    design (#586). Solver/vacuity failure first; FA resolution requires buggy
    refuted AND fixed proven; not proven is never refuted."""
    if state["solver_operational_failure"] or state["vacuity_control_failure"]:
        return "not_established"
    if state["baseline_false_acceptance"]:
        if state["post_buggy"] is True:
            return "false_acceptance_resolution" if state["post_fixed"] is True else "over_strengthening_indicator"
        return "not_resolved"
    if state["baseline_correct_behavior"]:
        # correct behavior is retained only when the replacement still refutes the
        # buggy version AND still proves the fixed version — anything less is a
        # regression of the correct baseline, never a weaker notion of retention
        if state["post_buggy"] is True and state["post_fixed"] is True:
            return "correct_behavior_retained"
        return "regression"
    return "not_established"


def _validate_decision_table(table: object, problems: list) -> None:
    if not isinstance(table, list) or not table:
        problems.append("classification.decision_table: expected non-empty array")
        return
    precedences = []
    parsed = []
    for index, row in enumerate(table):
        path = f"classification.decision_table[{index}]"
        if not _exact_keys(row, {"precedence", "classification", "conditions", "role"}, path, problems):
            continue
        prec = row["precedence"]
        if not isinstance(prec, int) or isinstance(prec, bool):
            problems.append(f"{path}.precedence: must be integer")
            continue
        precedences.append(prec)
        if row["classification"] not in ALLOWED_CLASSIFICATIONS:
            problems.append(f"{path}.classification: undefined classification")
            continue
        conds = row["conditions"]
        if not isinstance(conds, dict) or not set(conds) <= CONDITION_KEYS:
            problems.append(f"{path}.conditions: must use declared condition keys only")
            continue
        ok = True
        for key, value in conds.items():
            if key in ("post_buggy", "post_fixed"):
                positive = {"post_buggy": "refuted", "post_fixed": "proven"}[key]
                negative = {"post_buggy": "not_refuted", "post_fixed": "not_proven"}[key]
                if value not in (positive, negative, "any"):
                    problems.append(f"{path}.conditions.{key}: must be {positive!r}, {negative!r} or 'any' — refuted and not proven are strictly distinct")
                    ok = False
            elif value not in (True, False, "any"):
                problems.append(f"{path}.conditions.{key}: must be true, false or 'any'")
                ok = False
        if ok:
            parsed.append(row)
    if len(precedences) != len(set(precedences)):
        problems.append("classification.decision_table: duplicate precedence — ordering must be strict")
    # guard/catchall separation: exactly one catchall, last precedence, catchall and
    # guards are the only not_established-bearing mechanical roles
    catchalls = [r for r in parsed if r.get("role") == "catchall"]
    if len(catchalls) != 1:
        problems.append("classification.decision_table: exactly one catchall rule is required")
    elif parsed:
        last = max(parsed, key=lambda r: r["precedence"])
        if last is not catchalls[0]:
            problems.append("classification.decision_table: catchall must hold the last precedence")
        if catchalls[0]["classification"] != "not_established":
            problems.append("classification.decision_table: catchall classification must be not_established")
        if catchalls[0]["conditions"] != {}:
            problems.append("classification.decision_table: catchall conditions must be empty — it is the total fallback")
    for rule in parsed:
        if rule.get("role") not in ("guard", "decision", "catchall"):
            problems.append(f"classification.decision_table[{rule['precedence']}]: role must be guard, decision or catchall")
        if rule.get("role") == "guard" and rule.get("classification") != "not_established":
            problems.append("classification.decision_table: guard rules must classify not_established")
    # exhaustive disjointness + oracle conformance: enumerate the full input space
    states = []
    for solver in (True, False):
        for vacuity in (True, False):
            for fa in (True, False):
                for correct in (True, False):
                    for buggy in (True, False):
                        for fixed in (True, False):
                            states.append({
                                "solver_operational_failure": solver,
                                "vacuity_control_failure": vacuity,
                                "baseline_false_acceptance": fa,
                                "baseline_correct_behavior": correct,
                                "post_buggy": buggy,
                                "post_fixed": fixed,
                            })
    for state in states:
        hits = sum(1 for rule in parsed if _matches(rule["conditions"], state))
        if hits == 0:
            problems.append("classification.decision_table: some input state matches no rule — must be total")
            return
        if hits > 1:
            # overlaps are allowed only when earlier precedence wins deterministically;
            # disjointness is enforced by oracle equivalence below
            pass
        got = _classify_with_table(parsed, state)
        want = _canonical_oracle(state)
        # baseline flags fa/correct are mutually exclusive in reality; skip impossible combos
        if state["baseline_false_acceptance"] and state["baseline_correct_behavior"]:
            continue
        if got != want:
            problems.append(
                f"classification.decision_table: precedence semantics diverge from frozen oracle at state {state}: got {got}, want {want}"
            )
            return


# ---------------------------------------------------------------------------
# v2 plan validation
# ---------------------------------------------------------------------------

def _validate_visible_rows(obj: object, problems: list) -> None:
    path = "declared_iteration1_visible_rows"
    if not _exact_keys(obj, {"rows", "visibility", "boundary", "post_hoc_tuning_prohibited"}, path, problems):
        return
    assert isinstance(obj, dict)
    if obj["visibility"] != "binary":
        problems.append(f"{path}.visibility: must be 'binary' — partial visibility is not representable")
    if obj["boundary"] != VISIBLE_ROWS_BOUNDARY:
        problems.append(f"{path}.boundary: must match the declared one-way knowledge flow boundary verbatim")
    if obj["post_hoc_tuning_prohibited"] is not True:
        problems.append(f"{path}.post_hoc_tuning_prohibited: must be true")
    rows = obj["rows"]
    if not isinstance(rows, list):
        problems.append(f"{path}.rows: expected array")
        return
    seen = set()
    for index, row in enumerate(rows):
        rendered = _cohort_key(row)
        if rendered is None:
            problems.append(f"{path}.rows[{index}]: malformed cohort key — visible rows must be machine-verifiable cohort keys, not free-form objects")
        elif rendered in seen:
            problems.append(f"{path}.rows[{index}]: duplicate visible row {rendered}")
        else:
            seen.add(rendered)


def _validate_cohort_v2(name: str, cohort: object, problems: list) -> set:
    path = f"cohorts.{name}"
    keys: set = set()
    if not _exact_keys(cohort, {"keys", "denominators", "baseline_labels", "baseline_labels_binding", "baseline_composition", "role", "selection_rule"}, path, problems):
        return keys
    assert isinstance(cohort, dict)
    if cohort["role"] != name:
        problems.append(f"{path}.role: must exactly match cohort name {name!r}")
    sel = cohort["selection_rule"]
    if not _exact_keys(sel, {"kind", "rule_text", "outcome_blind"}, f"{path}.selection_rule", problems):
        pass
    else:
        if sel["kind"] != "deterministic_outcome_blind":
            problems.append(f"{path}.selection_rule.kind: must be deterministic_outcome_blind")
        if sel["outcome_blind"] is not True:
            problems.append(f"{path}.selection_rule.outcome_blind: must be true")
        if not isinstance(sel["rule_text"], str) or not sel["rule_text"]:
            problems.append(f"{path}.selection_rule.rule_text: required non-empty string")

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
                if label.get(outcome_key) not in BASELINE_OUTCOMES:
                    problems.append(f"{path}.baseline_labels.{key}.{outcome_key}: unknown baseline outcome")
            if not isinstance(label.get("is_false_acceptance"), bool) or not isinstance(label.get("is_correct_behavior"), bool):
                problems.append(f"{path}.baseline_labels.{key}: baseline booleans must be verbatim booleans")
            elif label["is_false_acceptance"] and label["is_correct_behavior"]:
                problems.append(f"{path}.baseline_labels.{key}: false_acceptance and correct_behavior are mutually exclusive")

    composition = cohort.get("baseline_composition")
    cpath = f"{path}.baseline_composition"
    if _exact_keys(
        composition,
        {"false_acceptance_rows", "correct_behavior_rows", "false_acceptance_distinct_defects",
         "correct_behavior_distinct_defects", "unclassified_rows"},
        cpath,
        problems,
    ) and isinstance(labels, dict) and set(labels) == keys:
        # machine-readable composition facts: recomputed from baseline_labels —
        # the pinned facts let consumers recompute structural measurability
        # (e.g. a cohort with zero false-acceptance defects can never measure
        # false_acceptance_resolution) instead of trusting producer declarations
        assert isinstance(composition, dict)
        fa_keys = [k for k, label in labels.items() if label.get("is_false_acceptance") is True]
        correct_keys = [k for k, label in labels.items() if label.get("is_correct_behavior") is True]
        unclassified = [k for k, label in labels.items() if not label.get("is_false_acceptance") and not label.get("is_correct_behavior")]
        expected = {
            "false_acceptance_rows": len(fa_keys),
            "correct_behavior_rows": len(correct_keys),
            "false_acceptance_distinct_defects": len({k.split("/run", 1)[0] for k in fa_keys}),
            "correct_behavior_distinct_defects": len({k.split("/run", 1)[0] for k in correct_keys}),
            "unclassified_rows": len(unclassified),
        }
        for fact, want in expected.items():
            got = composition.get(fact)
            if not isinstance(got, int) or isinstance(got, bool) or got < 0:
                problems.append(f"{cpath}.{fact}: must be a non-negative integer")
            elif got != want:
                problems.append(f"{cpath}.{fact}: recomputed {want} from baseline labels, got {got} — composition facts must be machine-consistent, never producer-adjusted")

    binding = cohort.get("baseline_labels_binding")
    bpath = f"{path}.baseline_labels_binding"
    if not isinstance(cohort.get("baseline_labels"), dict):
        return keys
    if _exact_keys(binding, {"artifact_schema", "artifact_reference", "sha256", "row_mapping"}, bpath, problems):
        assert isinstance(binding, dict)
        if not binding["artifact_schema"] or not isinstance(binding["artifact_schema"], str):
            problems.append(f"{bpath}.artifact_schema: required — baseline labels must bind to a declared artifact schema")
        if not binding["artifact_reference"] or not isinstance(binding["artifact_reference"], str):
            problems.append(f"{bpath}.artifact_reference: required")
        if not _sha256(binding["sha256"]):
            problems.append(f"{bpath}.sha256: malformed — verbatim binding requires the iteration-1 artifact digest")
        mapping = binding["row_mapping"]
        if not isinstance(mapping, dict) or set(mapping) != keys:
            problems.append(f"{bpath}.row_mapping: must map every cohort key to an artifact row reference")
        elif not all(isinstance(v, str) and v for v in mapping.values()):
            problems.append(f"{bpath}.row_mapping: row references must be non-empty strings")
    return keys


def validate_candidate_manifest(manifest: object, expected_keys: set | None = None) -> list:
    """Validate a canonical candidate manifest: exact cohort-key coverage, per-entry
    reference/sha256/byte_count. Reuse of identical candidate bytes across runs is
    allowed; duplicate/missing/extra keys are rejected."""
    problems: list = []
    if not isinstance(manifest, dict):
        return ["candidate manifest: expected object"]
    if not _exact_keys(manifest, {"schema_version", "entries"}, "candidate_manifest", problems):
        return problems
    if manifest.get("schema_version") != CANDIDATE_MANIFEST_SCHEMA:
        problems.append("candidate_manifest.schema_version: unknown schema")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        problems.append("candidate_manifest.entries: expected array")
        return problems
    if not entries:
        # an empty adopted-entries array is coherent only under refusal-aware
        # exact coverage: every row may be accounted in the refusals artifact
        # instead. pre-refusal semantics treated empty as total failure; the
        # relaxation is a pure widening — every previously valid manifest
        # remains valid byte-identically.
        if expected_keys:
            problems.append("candidate_manifest.entries: empty but coverage expected adopted rows")
        return problems
    seen = set()
    for index, entry in enumerate(entries):
        path = f"candidate_manifest.entries[{index}]"
        if not _exact_keys(entry, {"cohort_key", "artifact_reference", "sha256", "byte_count"}, path, problems):
            continue
        rendered = _cohort_key(entry["cohort_key"])
        if rendered is None:
            problems.append(f"{path}.cohort_key: malformed")
        elif rendered in seen:
            problems.append(f"{path}.cohort_key: duplicate key {rendered}")
        else:
            seen.add(rendered)
        if not isinstance(entry.get("artifact_reference"), str) or not entry.get("artifact_reference"):
            problems.append(f"{path}.artifact_reference: required non-empty string")
        if not _sha256(entry.get("sha256")):
            problems.append(f"{path}.sha256: malformed")
        bc = entry.get("byte_count")
        if not isinstance(bc, int) or isinstance(bc, bool) or bc < 1:
            problems.append(f"{path}.byte_count: must be positive integer")
    if expected_keys is not None and not problems:
        if seen != expected_keys:
            problems.append(f"candidate_manifest: coverage mismatch; missing={sorted(expected_keys - seen)} extra={sorted(seen - expected_keys)}")
    return problems


REFUSALS_SCHEMA = "mumei-demo.iteration2-generation-refusals/v0"
MODEL_REFUSAL_REJECTION_PREFIX = "model declared FAIL"


def validate_generation_refusals(doc: object, expected_keys: set | None = None) -> list:
    """Validate a generation refusals artifact: first-class accounting of rows
    the model refused under the prompt escape hatch. Entries record the FAIL
    response bytes digest and byte_count — the refusal bytes themselves are
    never persisted as drafts. The refusals artifact is the accounting
    complement of the candidate manifest: adopted entries ∪ refused entries
    must cover the corpus row set exactly, and the two sets must be disjoint.
    An empty entries array is valid (zero refusals)."""
    problems: list = []
    if not isinstance(doc, dict):
        return ["generation refusals: expected object"]
    if not _exact_keys(doc, {"schema_version", "entries"}, "generation_refusals", problems):
        return problems
    if doc.get("schema_version") != REFUSALS_SCHEMA:
        problems.append("generation_refusals.schema_version: unknown schema")
    entries = doc.get("entries")
    if not isinstance(entries, list):
        problems.append("generation_refusals.entries: expected array (empty array is valid)")
        return problems
    seen = set()
    for index, entry in enumerate(entries):
        path = f"generation_refusals.entries[{index}]"
        if not _exact_keys(entry, {"cohort_key", "fail_bytes_sha256", "byte_count", "rejection_record"}, path, problems):
            continue
        rendered = _cohort_key(entry["cohort_key"])
        if rendered is None:
            problems.append(f"{path}.cohort_key: malformed")
        elif rendered in seen:
            problems.append(f"{path}.cohort_key: duplicate key {rendered}")
        else:
            seen.add(rendered)
        if not _sha256(entry.get("fail_bytes_sha256")):
            problems.append(f"{path}.fail_bytes_sha256: malformed")
        bc = entry.get("byte_count")
        if not isinstance(bc, int) or isinstance(bc, bool) or bc < 1:
            problems.append(f"{path}.byte_count: must be positive integer")
        record = entry.get("rejection_record")
        if not isinstance(record, str) or not record.startswith(MODEL_REFUSAL_REJECTION_PREFIX):
            problems.append(f"{path}.rejection_record: must be the verbatim model-refusal rejection record")
    if expected_keys is not None and not problems:
        if seen != expected_keys:
            problems.append(f"generation_refusals: coverage mismatch; missing={sorted(expected_keys - seen)} extra={sorted(seen - expected_keys)}")
    return problems


def validate_plan_v2(plan: object) -> list:
    problems: list = []
    if not isinstance(plan, dict):
        return ["plan: expected object"]
    expected = {
        "schema_version", "declared_iteration1_visible_rows", "candidate_generation", "cohorts",
        "classification", "vacuity_control", "admission_vocabulary_boundary", "digest_manifest",
        "negative_controls", "post_outcome_invalidation", "arithmetic_semantics_assumption",
        "measurement_executor",
    }
    if "plan_digest" in plan:
        expected.add("plan_digest")
    if "lane" in plan:
        expected.add("lane")
        if plan["lane"] not in ("protection", "naturalistic"):
            problems.append("plan.lane: must be exactly protection or naturalistic")
    _exact_keys(plan, expected, "plan", problems)
    if plan.get("schema_version") != PLAN_V2_SCHEMA:
        problems.append("plan.schema_version: unknown schema")

    _validate_visible_rows(plan.get("declared_iteration1_visible_rows"), problems)

    generation = plan.get("candidate_generation")
    if _exact_keys(generation, {"policy_id", "candidate_bytes", "provenance", "policy_document", "refusals", "refused_rows"}, "candidate_generation", problems):
        assert isinstance(generation, dict)
        if not generation.get("policy_id") or not isinstance(generation.get("policy_id"), str):
            problems.append("candidate_generation.policy_id: required non-empty string")
        candidate_bytes = generation["candidate_bytes"]
        if _exact_keys(candidate_bytes, {"manifest_digest", "manifest_reference", "byte_count"}, "candidate_generation.candidate_bytes", problems):
            if not _sha256(candidate_bytes.get("manifest_digest")):
                problems.append("candidate_generation.candidate_bytes.manifest_digest: malformed sha256")
            byte_count = candidate_bytes.get("byte_count")
            if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 1:
                problems.append("candidate_generation.candidate_bytes.byte_count: must be positive integer")
        prov = generation.get("provenance")
        if not isinstance(prov, dict) or not prov:
            problems.append("candidate_generation.provenance: required non-empty object")
        elif "class" in prov and prov["class"] not in CANDIDATE_PROVENANCE_CLASSES:
            problems.append(
                f"candidate_generation.provenance.class: must be one of {sorted(CANDIDATE_PROVENANCE_CLASSES)}"
                " — witness retention provenance classes are never valid here"
            )
        elif "class" not in prov:
            problems.append("candidate_generation.provenance.class: required — provenance class enum pin")
        elif prov["class"] == "producer_declared" and prov.get("trust_basis") != PRODUCER_DECLARED_TRUST_BASIS:
            problems.append(
                "candidate_generation.provenance.trust_basis: producer_declared candidates must carry the exact"
                f" trust basis {PRODUCER_DECLARED_TRUST_BASIS!r} — declared provenance is never presented as verified"
            )
        # generation policy document pin: required for real/producer_declared; optional for synthetic (null in legacy dry-run, pinned when generation machinery produced the candidates)
        policy_doc = generation.get("policy_document")
        is_synthetic = isinstance(prov, dict) and prov.get("class") == "synthetic"
        if policy_doc is None:
            if not is_synthetic:
                problems.append("candidate_generation.policy_document: required for non-synthetic provenance — a policy_id string alone is insufficient")
        elif not _exact_keys(policy_doc, {"reference", "sha256"}, "candidate_generation.policy_document", problems):
            pass
        else:
            if not isinstance(policy_doc.get("reference"), str) or not policy_doc.get("reference"):
                problems.append("candidate_generation.policy_document.reference: required non-empty string")
            if not _sha256(policy_doc.get("sha256")):
                problems.append("candidate_generation.policy_document.sha256: malformed")

        # generation refusals pin: null only for synthetic dry-run legacy plans;
        # producer_declared plans must pin the refusals artifact — refusal-aware
        # exact coverage is meaningless if the refusals record itself is unpinned.
        refusals_pin = generation.get("refusals")
        if refusals_pin is None:
            if not is_synthetic:
                problems.append("candidate_generation.refusals: required for non-synthetic provenance — exact coverage accounting must pin the refusals artifact")
        elif not _exact_keys(refusals_pin, {"reference", "sha256", "byte_count"}, "candidate_generation.refusals", problems):
            pass
        else:
            if not isinstance(refusals_pin.get("reference"), str) or not refusals_pin.get("reference"):
                problems.append("candidate_generation.refusals.reference: required non-empty string")
            if not _sha256(refusals_pin.get("sha256")):
                problems.append("candidate_generation.refusals.sha256: malformed")
            rbc = refusals_pin.get("byte_count")
            if not isinstance(rbc, int) or isinstance(rbc, bool) or rbc < 1:
                problems.append("candidate_generation.refusals.byte_count: must be positive integer")
        # refused_rows: the frozen accounting keys — embedded in the plan so every
        # downstream consumer (measurement, cross-validation, packaging, consumer)
        # can exact-account refusals from the plan alone. null only for synthetic
        # dry-run legacy plans; empty array is valid (zero refusals, exactly
        # accounted).
        refused_rows = generation.get("refused_rows")
        if refused_rows is None:
            if not is_synthetic:
                problems.append("candidate_generation.refused_rows: required for non-synthetic provenance — null is the synthetic-only legacy shape")
        elif not isinstance(refused_rows, list):
            problems.append("candidate_generation.refused_rows: must be an array of cohort keys")
        else:
            seen_refused = set()
            for rindex, rkey in enumerate(refused_rows):
                if not isinstance(rkey, str) or not re.fullmatch(r"[A-Z0-9]+-D[0-9]+/run[0-9]+", rkey):
                    problems.append(f"candidate_generation.refused_rows[{rindex}]: malformed cohort key")
                elif rkey in seen_refused:
                    problems.append(f"candidate_generation.refused_rows[{rindex}]: duplicate key {rkey}")
                else:
                    seen_refused.add(rkey)
            if refused_rows and not isinstance(refusals_pin, dict):
                problems.append("candidate_generation.refused_rows: non-empty refused keys with a null refusals pin is incoherent — refused rows require the pinned refusals artifact as evidence")

    cohorts = plan.get("cohorts")
    all_keys: dict = {}
    cohort_key_sets: dict = {}
    if _exact_keys(cohorts, set(COHORT_NAMES), "cohorts", problems):
        assert isinstance(cohorts, dict)
        for name in COHORT_NAMES:
            rendered_keys = _validate_cohort_v2(name, cohorts[name], problems)
            cohort_key_sets[name] = rendered_keys
            for key in rendered_keys:
                if key in all_keys:
                    problems.append(f"cohorts: key {key} overlaps {all_keys[key]} and {name}")
                all_keys[key] = name
        # machine-verifiable visibility floor: visible rows are training-only,
        # conservative superset on ambiguity; held_out never references visible rows
        visible = plan.get("declared_iteration1_visible_rows")
        if isinstance(visible, dict) and isinstance(visible.get("rows"), list):
            visible_keys = set()
            for row in visible["rows"]:
                rendered = _cohort_key(row)
                if rendered:
                    visible_keys.add(rendered)
            training_keys = cohort_key_sets.get("training", set())
            if not visible_keys <= training_keys:
                problems.append("cohorts.training: declared visible rows must be training-only — conservative superset required, anything visible is never confirmatory")
            if visible_keys & cohort_key_sets.get("held_out", set()):
                problems.append("cohorts.held_out: declared visible rows must never enter held_out")

    classification = plan.get("classification")
    if _exact_keys(classification, {"schema_version", "decision_table", "not_established_rules", "merged_outcome_fields_prohibited"}, "classification", problems):
        assert isinstance(classification, dict)
        if classification["schema_version"] != "mumei-demo.iteration2-classification/v2":
            problems.append("classification.schema_version: unknown schema")
        _validate_decision_table(classification.get("decision_table"), problems)
        rules = classification["not_established_rules"]
        if not isinstance(rules, list) or not rules or not all(isinstance(rule, str) and rule for rule in rules):
            problems.append("classification.not_established_rules: required non-empty string array")
        prohibited = classification["merged_outcome_fields_prohibited"]
        if not isinstance(prohibited, list) or not {"post_replacement_outcome", "merged_outcome", "outcome"}.issubset(set(prohibited) if all(isinstance(x, str) for x in prohibited) else set()):
            problems.append("classification.merged_outcome_fields_prohibited: must prohibit merged outcome field names")

    vacuity = plan.get("vacuity_control")
    if _exact_keys(vacuity, {"procedure", "failure_classification", "resolution_promotion_prohibited", "verdict_vocabulary"}, "vacuity_control", problems):
        assert isinstance(vacuity, dict)
        if vacuity["failure_classification"] != "not_established":
            problems.append("vacuity_control.failure_classification: control failure must be not_established")
        if vacuity["resolution_promotion_prohibited"] is not True:
            problems.append("vacuity_control.resolution_promotion_prohibited: must be true")
        if set(vacuity["verdict_vocabulary"]) != VACUITY_VOCABULARY if isinstance(vacuity["verdict_vocabulary"], list) else True:
            problems.append("vacuity_control.verdict_vocabulary: must be exactly the direct requires-witness vacuity vocabulary")
        if not isinstance(vacuity.get("procedure"), str) or not vacuity.get("procedure"):
            problems.append("vacuity_control.procedure: required non-empty string")

    boundary = plan.get("admission_vocabulary_boundary")
    if _exact_keys(boundary, {"retention_vocabulary", "vacuity_vocabulary", "direct_injection_prohibited", "retention_source"}, "admission_vocabulary_boundary", problems):
        assert isinstance(boundary, dict)
        if set(boundary["retention_vocabulary"]) != RETENTION_VOCABULARY if isinstance(boundary["retention_vocabulary"], list) else True:
            problems.append("admission_vocabulary_boundary.retention_vocabulary: must be exactly the pinned baseline defect witness retention vocabulary")
        if set(boundary["vacuity_vocabulary"]) != VACUITY_VOCABULARY if isinstance(boundary["vacuity_vocabulary"], list) else True:
            problems.append("admission_vocabulary_boundary.vacuity_vocabulary: must be exactly the vacuity vocabulary")
        if boundary["direct_injection_prohibited"] is not True:
            problems.append("admission_vocabulary_boundary.direct_injection_prohibited: must be true — requires-witness verdicts never enter admission diagnostics directly")
        if boundary["retention_source"] != "baseline_defect_witness_retention_evaluator_only":
            problems.append("admission_vocabulary_boundary.retention_source: retention verdicts may only come from the baseline defect witness retention evaluator")

    digest_manifest = plan.get("digest_manifest")
    if _exact_keys(digest_manifest, {"canonicalization", "canonicalization_spec", "plan_digest_algorithm"}, "digest_manifest", problems):
        assert isinstance(digest_manifest, dict)
        if digest_manifest["canonicalization"] != CANONICALIZATION:
            problems.append("digest_manifest.canonicalization: unknown canonicalization")
        if digest_manifest["canonicalization_spec"] != CANONICALIZATION_SPEC:
            problems.append("digest_manifest.canonicalization_spec: must state the portable implementation-independent canonicalization rules verbatim")
        if digest_manifest["plan_digest_algorithm"] != "sha256":
            problems.append("digest_manifest.plan_digest_algorithm: must be sha256")

    executor = plan.get("measurement_executor")
    executor_mode = None
    if isinstance(executor, dict):
        executor_mode = executor.get("mode")
        if executor_mode == "synthetic_no_measurement":
            if not _exact_keys(executor, {"mode"}, "measurement_executor", problems):
                pass
        elif executor_mode == "pinned_binary":
            if _exact_keys(executor, {"mode", "source_commit", "binary_sha256", "version"}, "measurement_executor", problems):
                commit = executor.get("source_commit")
                if not isinstance(commit, str) or len(commit) != 40 or not all(c in "0123456789abcdef" for c in commit):
                    problems.append("measurement_executor.source_commit: must be exact 40-char lowercase hex commit")
                if not _sha256(executor.get("binary_sha256")):
                    problems.append("measurement_executor.binary_sha256: malformed")
                if not isinstance(executor.get("version"), str) or not executor.get("version"):
                    problems.append("measurement_executor.version: required")
        elif executor_mode is None:
            problems.append("measurement_executor.mode: required — mode must be explicitly declared")
        else:
            problems.append("measurement_executor.mode: unknown mode — synthetic mode must never disguise a real executor")
    elif executor is not None:
        problems.append("measurement_executor: expected object")
    else:
        problems.append("measurement_executor: required")

    # executor/provenance coherence: synthetic machinery must never mix with real-mode pins
    provenance = plan.get("candidate_generation", {}).get("provenance", {})
    provenance_class = provenance.get("class") if isinstance(provenance, dict) else None
    policy_doc = plan.get("candidate_generation", {}).get("policy_document", "UNSET")
    if provenance_class == "synthetic":
        if executor_mode != "synthetic_no_measurement":
            problems.append("executor/provenance coherence: synthetic candidate provenance requires measurement_executor synthetic_no_measurement — real executor pinned against synthetic candidates is a measurement-integrity violation")
        # synthetic rehearsal MAY pin a policy document: generation machinery
        # honestly labeled synthetic still follows a real uniform-blind policy,
        # and binding it is evidence, never impersonation — the provenance class
        # stays synthetic regardless. the shape check above already applies.
        # (null remains valid for the legacy document-less dry-run placeholder.)
    elif provenance_class == "producer_declared":
        if executor_mode != "pinned_binary":
            problems.append("executor/provenance coherence: producer_declared candidate provenance requires measurement_executor pinned_binary — synthetic machinery output must never impersonate a real measurement plan")
        if not isinstance(policy_doc, dict):
            problems.append("executor/provenance coherence: producer_declared requires a pinned policy_document {reference, sha256}")

    assumption = plan.get("arithmetic_semantics_assumption")
    if not isinstance(assumption, str) or "unpinned" not in assumption:
        problems.append("plan.arithmetic_semantics_assumption: required — must honestly state that witness replay arithmetic semantics (intermediate overflow, bitvector width) is unpinned in this schema lane")

    if not isinstance(plan.get("negative_controls"), (list, dict)) or not plan.get("negative_controls"):
        problems.append("plan.negative_controls: required non-empty structure")
    inv = plan.get("post_outcome_invalidation")
    if isinstance(inv, dict):
        _exact_keys(inv, {"rules"}, "post_outcome_invalidation", problems)
    if not isinstance(inv, dict) or not isinstance(inv.get("rules"), list) or not inv.get("rules"):
        problems.append("post_outcome_invalidation.rules: required non-empty array of verbatim rule strings")
    elif isinstance(inv.get("rules"), list):
        rules = inv["rules"]
        if len(rules) != len(set(rules)):
            problems.append("post_outcome_invalidation.rules: duplicate rules prohibited — invalidation records reference exact rules")
        for required in REQUIRED_INVALIDATION_RULES:
            if required not in rules:
                problems.append(f"post_outcome_invalidation.rules: missing required verbatim rule {required!r}")

    # merged-field scan applies to evidence-bearing sections
    for section in ("cohorts", "negative_controls"):
        if section in plan:
            _scan_merged_fields(plan[section], f"plan.{section}", problems)

    _scan_floats(plan, "plan", problems)
    if "plan_digest" in plan:
        if not _sha256(plan["plan_digest"]):
            problems.append("plan.plan_digest: malformed sha256")
        elif plan["plan_digest"] != plan_digest(plan):
            problems.append("plan.plan_digest: digest mismatch — plan bytes were modified after freezing")
    return problems


# ---------------------------------------------------------------------------
# measurement report v1 validation
# ---------------------------------------------------------------------------

def validate_report(report: object, expected_plan_digest: str | None = None) -> list:
    problems: list = []
    if not isinstance(report, dict):
        return ["report: expected object"]
    expected = {"schema_version", "evaluation_plan_digest", "cohort", "rows", "aggregation", "synthetic"}
    _exact_keys(report, expected, "report", problems)
    if report.get("schema_version") != REPORT_V1_SCHEMA:
        problems.append("report.schema_version: unknown schema")
    if not _sha256(report.get("evaluation_plan_digest")):
        problems.append("report.evaluation_plan_digest: malformed sha256")
    elif expected_plan_digest is not None and report["evaluation_plan_digest"] != expected_plan_digest:
        problems.append("report.evaluation_plan_digest: does not match the frozen plan digest")
    if report.get("cohort") not in COHORT_NAMES:
        problems.append("report.cohort: must be exactly one cohort key")
    if not isinstance(report.get("synthetic"), bool):
        problems.append("report.synthetic: explicit boolean marker required — synthetic reports are never real cohort evidence")
    # merged-field scan applies to the whole report bytes, not just rows
    for section in ("aggregation",):
        if section in report:
            _scan_merged_fields(report[section], f"report.{section}", problems)

    _scan_floats(report, "report", problems)
    rows = report.get("rows")
    if not isinstance(rows, list) or not rows:
        problems.append("report.rows: expected non-empty array — empty denominator is prohibited")
        return problems

    row_keys = {
        "cohort_key", "baseline_label_reference", "post_replacement_buggy_outcome",
        "post_replacement_fixed_outcome", "operational_failure", "vacuity_control_evidence",
        "baseline_witness_retention", "classification", "evidence_artifacts",
        "candidate_artifact",
    }
    seen_keys = set()
    for index, row in enumerate(rows):
        path = f"report.rows[{index}]"
        _scan_merged_fields(row, path, problems)
        # candidate-ID stability design: candidate_id is a compatible optional
        # addition (schema versioning rules) — validators must tolerate its
        # presence and its absence alike
        expected_keys = row_keys | ({"candidate_id"} if "candidate_id" in row else set())
        if not _exact_keys(row, expected_keys, path, problems):
            continue
        rendered = _cohort_key(row["cohort_key"])
        if rendered is None:
            problems.append(f"{path}.cohort_key: malformed")
        elif rendered in seen_keys:
            problems.append(f"{path}.cohort_key: duplicate row {rendered}")
        else:
            seen_keys.add(rendered)

        ref = row["baseline_label_reference"]
        if _exact_keys(ref, {"buggy_outcome", "fixed_outcome", "is_false_acceptance", "is_correct_behavior", "artifact_row_reference"}, f"{path}.baseline_label_reference", problems):
            if ref.get("buggy_outcome") not in BASELINE_OUTCOMES or ref.get("fixed_outcome") not in BASELINE_OUTCOMES:
                problems.append(f"{path}.baseline_label_reference: verbatim baseline outcomes only")
            if not isinstance(ref.get("is_false_acceptance"), bool) or not isinstance(ref.get("is_correct_behavior"), bool):
                problems.append(f"{path}.baseline_label_reference: verbatim baseline booleans are mandatory — never re-derived from outcome pairs")
            elif ref["is_false_acceptance"] and ref["is_correct_behavior"]:
                problems.append(f"{path}.baseline_label_reference: false_acceptance and correct_behavior are mutually exclusive")
            if not isinstance(ref.get("artifact_row_reference"), str) or not ref.get("artifact_row_reference"):
                problems.append(f"{path}.baseline_label_reference.artifact_row_reference: required — the reference must bind to the iteration-1 artifact row")

        for field in ("post_replacement_buggy_outcome", "post_replacement_fixed_outcome"):
            if row.get(field) not in POST_OUTCOMES:
                problems.append(f"{path}.{field}: unknown post-replacement measurement outcome — never a baseline label")

        opf = row["operational_failure"]
        if opf is not None and (not isinstance(opf, str) or not opf):
            problems.append(f"{path}.operational_failure: must be null or non-empty reason string")

        vac = row["vacuity_control_evidence"]
        if _exact_keys(vac, {"verdict", "artifact_schema", "artifact_digest", "boundary"}, f"{path}.vacuity_control_evidence", problems):
            verdict = vac.get("verdict")
            if verdict in RETENTION_VOCABULARY - {"unknown", "not_established"}:
                problems.append(f"{path}.vacuity_control_evidence.verdict: retention vocabulary laundering — {verdict!r} is baseline witness retention only")
            elif verdict not in VACUITY_VOCABULARY:
                problems.append(f"{path}.vacuity_control_evidence.verdict: must use the direct requires-witness vacuity vocabulary")
            if vac.get("artifact_schema") not in REPLAY_WITNESS_SCHEMAS and verdict in ("nonempty_witness_replayed", "witness_inconsistent"):
                problems.append(f"{path}.vacuity_control_evidence.artifact_schema: witness verdicts require a known replay artifact schema version (v0 or v1)")
            if verdict in ("nonempty_witness_replayed", "witness_inconsistent"):
                if not _sha256(vac.get("artifact_digest")):
                    problems.append(f"{path}.vacuity_control_evidence.artifact_digest: malformed sha256 for witness verdict")
                if vac.get("boundary") != REPLAY_WITNESS_BOUNDARY:
                    problems.append(f"{path}.vacuity_control_evidence.boundary: must match the v0 replay boundary verbatim")

        ret = row["baseline_witness_retention"]
        if not _exact_keys(ret, {"verdict", "evaluator_identity", "artifact_schema", "artifact_digest", "witness_provenance_classification", "not_evaluated_reason", "artifact_reason"}, f"{path}.baseline_witness_retention", problems):
            pass
        else:
            verdict = ret.get("verdict")
            if verdict in VACUITY_VOCABULARY - {"unknown", "not_established"}:
                problems.append(f"{path}.baseline_witness_retention.verdict: vacuity vocabulary laundering — {verdict!r} is requires-witness scaffolding only")
            elif verdict not in RETENTION_VOCABULARY and verdict != "not_evaluated":
                problems.append(f"{path}.baseline_witness_retention.verdict: must use the retention vocabulary or not_evaluated")
            if verdict in ("not_established", "unknown") and not (isinstance(ret.get("artifact_reason"), str) and ret.get("artifact_reason")):
                problems.append(f"{path}.baseline_witness_retention.artifact_reason: required when verdict is {verdict} — a reasonless non-retained verdict is internally inconsistent (round-5 incident)")
            if verdict == "not_evaluated":
                if not isinstance(ret.get("not_evaluated_reason"), str) or not ret.get("not_evaluated_reason"):
                    problems.append(f"{path}.baseline_witness_retention.not_evaluated_reason: required when verdict is not_evaluated")
            else:
                if ret.get("not_evaluated_reason") is not None:
                    problems.append(f"{path}.baseline_witness_retention.not_evaluated_reason: must be null when evaluated")
                if ret.get("evaluator_identity") != "evaluate_baseline_witness_retention.py@v0":
                    problems.append(f"{path}.baseline_witness_retention.evaluator_identity: must exactly equal the pinned evaluator identity string — prefix/suffix spoofing is rejected")
                if not _sha256(ret.get("artifact_digest")):
                    problems.append(f"{path}.baseline_witness_retention.artifact_digest: malformed sha256 — evaluator artifact digest is mandatory when evaluated")
                if ret.get("artifact_schema") != BASELINE_RETENTION_SCHEMA:
                    problems.append(f"{path}.baseline_witness_retention.artifact_schema: must be exactly the baseline retention evaluator artifact schema — a vacuity replay artifact is never retention evidence")
                prov = ret.get("witness_provenance_classification")
                if prov not in WITNESS_PROVENANCE_CLASSES:
                    problems.append(f"{path}.baseline_witness_retention.witness_provenance_classification: must be a declared witness provenance class — candidate generation provenance classes are never valid here")
                elif prov in ("undeclared",) and verdict in ("retained", "excluded"):
                    problems.append(f"{path}.baseline_witness_retention: undeclared provenance never yields retained/excluded — it is unknown and never feeds resolution denominators")

        cand = row["candidate_artifact"]
        if _exact_keys(cand, {"reference", "sha256"}, f"{path}.candidate_artifact", problems):
            if not isinstance(cand.get("reference"), str) or not cand.get("reference"):
                problems.append(f"{path}.candidate_artifact.reference: required — the measured candidate must be machine-readably bound")
            if not _sha256(cand.get("sha256")):
                problems.append(f"{path}.candidate_artifact.sha256: malformed")

        if "candidate_id" in row:
            cid = row["candidate_id"]
            digest = (row.get("candidate_artifact") or {}).get("sha256")
            if not isinstance(cid, str) or not re.fullmatch(r"cand-[0-9a-f]{16}", cid):
                problems.append(f"{path}.candidate_id: malformed — must be cand-<first 16 lowercase hex of the candidate digest>")
            elif isinstance(digest, str) and _sha256(digest) and cid != f"cand-{digest[:16]}":
                problems.append(f"{path}.candidate_id: inconsistent with candidate_artifact.sha256 — the two identity axes must never diverge within a row")

        if row.get("classification") not in ALLOWED_CLASSIFICATIONS:
            problems.append(f"{path}.classification: undefined classification")

        artifacts = row["evidence_artifacts"]
        if not isinstance(artifacts, list) or not artifacts:
            problems.append(f"{path}.evidence_artifacts: per-row evidence artifact digests are mandatory")
        else:
            for aindex, artifact in enumerate(artifacts):
                apath = f"{path}.evidence_artifacts[{aindex}]"
                if not _exact_keys(artifact, {"reference", "sha256"}, apath, problems):
                    continue
                if not artifact.get("reference") or not isinstance(artifact.get("reference"), str):
                    problems.append(f"{apath}.reference: required non-empty string")
                if not _sha256(artifact.get("sha256")):
                    problems.append(f"{apath}.sha256: malformed or missing digest")

    agg = report.get("aggregation")
    if _exact_keys(agg, {"rows_measured", "distinct_defects", "cohort", "generation_refused"}, "report.aggregation", problems):
        assert isinstance(agg, dict)
        # generation-refused rows are never measured and never folded into
        # not_established — they are exactly accounted here as their own
        # statistic. an empty array declares zero refusals in this cohort.
        gref = agg.get("generation_refused")
        if not isinstance(gref, list):
            problems.append("report.aggregation.generation_refused: must be an array of cohort keys (empty array declares zero refusals)")
        else:
            for gindex, gkey in enumerate(gref):
                if not isinstance(gkey, str) or not re.fullmatch(r"[A-Z0-9]+-D[0-9]+/run[0-9]+", gkey):
                    problems.append(f"report.aggregation.generation_refused[{gindex}]: malformed cohort key")
        if agg.get("rows_measured") != len(rows):
            problems.append("report.aggregation.rows_measured: does not match rows length")
        if agg.get("cohort") != report.get("cohort"):
            problems.append("report.aggregation.cohort: must match report cohort")
        distinct = len({k.split("/run", 1)[0] for k in seen_keys})
        if agg.get("distinct_defects") != distinct:
            problems.append("report.aggregation.distinct_defects: does not match distinct defect count")
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="iteration-2 v2 plan/report schema validator")
    parser.add_argument("--plan", help="path to a v2 evaluation plan JSON")
    parser.add_argument("--report", help="path to a measurement report JSON")
    parser.add_argument("--candidate-manifest", help="path to a canonical candidate manifest JSON")
    return parser


def reapply_classification(table: list, row: dict) -> str | None:
    """Re-apply the frozen decision table to a report row's measurement position.
    refuted/not proven are strictly distinct: post outcome 'refuted' maps to the
    positive token; everything else (inconclusive/unknown/timeout/proven) is the
    negative complement — never a definite negative verdict."""
    if not isinstance(table, list) or not table:
        return None
    # baseline classification inputs are the frozen primary booleans pinned in
    # the plan labels — NEVER re-derived from outcome pairs. the real corpus
    # semantics (iteration-1 measurement report) are: false acceptance means the
    # baseline contract proved BOTH buggy and fixed (it failed to separate the
    # defect); correct behavior means it refuted buggy and proved fixed. no
    # outcome-pair pattern captures this in general, so the pinned booleans are
    # the only honest source.
    ref = row["baseline_label_reference"]
    state = {
        "solver_operational_failure": row.get("operational_failure") is not None,
        "vacuity_control_failure": row["vacuity_control_evidence"]["verdict"] in ("unknown", "not_established", "witness_inconsistent"),
        "baseline_false_acceptance": bool(ref.get("is_false_acceptance")),
        "baseline_correct_behavior": bool(ref.get("is_correct_behavior")),
        "post_buggy": row["post_replacement_buggy_outcome"] == "refuted",
        "post_fixed": row["post_replacement_fixed_outcome"] == "proven",
    }
    return _classify_with_table(table, state)


def validate_report_against_plan(report: dict, plan: dict) -> list:
    """Cross-validate a report against its frozen plan: cohort exact coverage,
    denominator recomputation, and classification re-application. Both artifacts
    must already be shape-valid; this layer binds them together."""
    problems: list = []
    if not isinstance(report, dict) or not isinstance(plan, dict):
        return ["cross-validation requires shape-valid plan and report"]
    if report.get("evaluation_plan_digest") != plan_digest(plan):
        problems.append("cross: report evaluation_plan_digest does not match the supplied frozen plan")
    cohort_name = report.get("cohort")
    cohort = (plan.get("cohorts") or {}).get(cohort_name)
    if not isinstance(cohort, dict):
        problems.append(f"cross: plan has no cohort {cohort_name!r}")
        return problems
    expected_keys = set()
    for item in cohort.get("keys", []):
        rendered = _cohort_key(item)
        if rendered:
            expected_keys.add(rendered)
    # refusal-aware exact coverage: generation-refused rows are exactly accounted
    # in the plan and are never measured — they are excluded from the measured-row
    # coverage expectation here, never silently dropped.
    refused_rows = ((plan.get("candidate_generation") or {}).get("refused_rows")) or []
    generation_refused_in_cohort = {key for key in refused_rows if key in expected_keys}
    expected_keys -= generation_refused_in_cohort
    actual_keys = set()
    for row in report.get("rows", []):
        rendered = _cohort_key(row.get("cohort_key"))
        if rendered:
            actual_keys.add(rendered)
    if actual_keys != expected_keys:
        problems.append(f"cross: report rows do not exactly cover the plan cohort keys under refusal-aware accounting; missing={sorted(expected_keys - actual_keys)} unexpected={sorted(actual_keys - expected_keys)}")
    if actual_keys & generation_refused_in_cohort:
        problems.append("cross: measured rows overlap generation-refused keys — a refused row must never carry measurement outcomes")
    # aggregation statistic: when the cohort carries refusals, the report must
    # exactly account them — silent omission is prohibited.
    aggregation = report.get("aggregation") or {}
    accounted = aggregation.get("generation_refused")
    if generation_refused_in_cohort:
        if not isinstance(accounted, list) or set(accounted) != generation_refused_in_cohort:
            problems.append("cross: report aggregation generation_refused does not exactly account the cohort's refused keys — refusal statistics must never silently omit rows")
    elif accounted not in (None, []):
        problems.append("cross: report aggregation generation_refused present for a cohort without refusals — fabricated refusal accounting")
    # baseline label exactness: report rows must verbatim-match the frozen plan labels
    # and bind to the artifact row reference declared in baseline_labels_binding
    labels = cohort.get("baseline_labels") or {}
    row_mapping = ((cohort.get("baseline_labels_binding") or {}).get("row_mapping")) or {}
    table = (plan.get("classification") or {}).get("decision_table")
    for index, row in enumerate(report.get("rows", [])):
        if not isinstance(row, dict) or "baseline_label_reference" not in row:
            continue
        rendered = _cohort_key(row.get("cohort_key"))
        ref = row["baseline_label_reference"]
        plan_label = labels.get(rendered)
        if isinstance(plan_label, dict):
            if ref.get("buggy_outcome") != plan_label.get("buggy_outcome") or ref.get("fixed_outcome") != plan_label.get("fixed_outcome"):
                problems.append(f"cross: rows[{index}] baseline outcomes do not verbatim-match the frozen plan labels — tampered baseline reference")
            # verbatim boolean match against the frozen plan labels — outcome
            # pairs are never pattern-matched into classification inputs
            if ref.get("is_false_acceptance") != plan_label.get("is_false_acceptance"):
                problems.append(f"cross: rows[{index}] is_false_acceptance does not verbatim-match the frozen plan label — tampered baseline boolean")
            if ref.get("is_correct_behavior") != plan_label.get("is_correct_behavior"):
                problems.append(f"cross: rows[{index}] is_correct_behavior does not verbatim-match the frozen plan label — tampered baseline boolean")
            if ref.get("artifact_row_reference") != row_mapping.get(rendered):
                problems.append(f"cross: rows[{index}] artifact_row_reference does not match baseline_labels_binding.row_mapping — the binding is broken")
        # classification re-application
        reapplied = reapply_classification(table, row)
        if reapplied is not None and row.get("classification") != reapplied:
            problems.append(f"cross: rows[{index}] classification {row.get('classification')!r} does not match frozen table re-application {reapplied!r}")
    return problems


def _reject_duplicate_keys(pairs):
    """JSON object hook: canonical digests are meaningless when duplicate keys
    silently overwrite — fail closed instead."""
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON object key {key!r} — rejected fail closed")
        obj[key] = value
    return obj


def _load_json(path: str):
    return json.loads(Path(path).read_text(), object_pairs_hook=_reject_duplicate_keys)


def validate_report_rows_against_manifest(report: dict, manifest: dict) -> list:
    """Bind report rows to canonical candidate manifest entries: each row's
    candidate_artifact must exactly match the manifest entry for its cohort key."""
    problems: list = []
    entries = {}
    for entry in (manifest or {}).get("entries", []):
        rendered = _cohort_key(entry.get("cohort_key"))
        if rendered:
            entries[rendered] = entry
    for index, row in enumerate((report or {}).get("rows", [])):
        rendered = _cohort_key(row.get("cohort_key"))
        cand = row.get("candidate_artifact") or {}
        entry = entries.get(rendered)
        if entry is None:
            problems.append(f"manifest binding: rows[{index}] cohort key {rendered} has no manifest entry")
            continue
        if cand.get("reference") != entry.get("artifact_reference") or cand.get("sha256") != entry.get("sha256"):
            problems.append(f"manifest binding: rows[{index}] candidate_artifact does not match manifest entry — defect/run candidate mismatch")
    return problems


def validate_plan_manifest_coverage(plan: dict, manifest: dict) -> list:
    """Freeze-preparation floor: the manifest must cover exactly the union of all
    cohort keys declared in the plan — no missing, no extra. Independent of the
    generator so consumers can re-verify coverage before any freeze."""
    problems: list = []
    cohorts = plan.get("cohorts")
    if not isinstance(cohorts, dict):
        return problems
    expected = set()
    for cohort in cohorts.values():
        for key in cohort.get("keys", []) if isinstance(cohort, dict) else []:
            expected.add((key.get("id"), key.get("run")))
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        return problems
    actual = set()
    for entry in entries:
        key = entry.get("cohort_key") if isinstance(entry, dict) else None
        if isinstance(key, dict):
            actual.add((key.get("id"), key.get("run")))
    for missing in sorted(expected - actual):
        problems.append(f"manifest/plan coverage: plan cohort key {missing} missing from candidate manifest")
    for extra in sorted(actual - expected):
        problems.append(f"manifest/plan coverage: manifest key {extra} not present in any plan cohort")
    return problems


def main() -> int:
    args = build_parser().parse_args()
    if not args.plan and not args.report:
        print("error: at least one of --plan or --report is required", file=sys.stderr)
        return 2
    problems: list = []
    digest = None
    plan = None
    report = None
    try:
        if args.plan:
            plan = _load_json(args.plan)
            problems.extend(validate_plan_v2(plan))
            digest = plan_digest(plan) if isinstance(plan, dict) else None
        if args.report:
            report = _load_json(args.report)
            problems.extend(validate_report(report, expected_plan_digest=digest))
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1
    if plan is not None and report is not None and not problems:
        problems.extend(validate_report_against_plan(report, plan))
    if args.candidate_manifest:
        try:
            manifest = _load_json(args.candidate_manifest)
        except ValueError as exc:
            print(f"FAIL: {exc}")
            return 1
        problems.extend(validate_candidate_manifest(manifest))
        if report is not None and not problems:
            problems.extend(validate_report_rows_against_manifest(report, manifest))
        if plan is not None and not problems:
            problems.extend(validate_plan_manifest_coverage(plan, manifest))
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print("PASS: iteration-2 v2 schema validation clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
