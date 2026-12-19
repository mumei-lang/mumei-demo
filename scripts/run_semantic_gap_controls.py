#!/usr/bin/env python3
"""Evaluate the semantic-gap negative-control fixture suite.

This is an adapter-level control harness. It proves that selected semantic-gap
classes are representable and mechanically surfaced by the demo evidence layer;
it does not claim that the core verifier already detects every gap end to end.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_containment import (  # noqa: E402
    OverwriteConflict,
    SymlinkTargetRefused,
    atomic_replace_bytes,
    strict_relpath,
)

REPORT_SCHEMA = "mumei-demo.semantic-gap-controls/v1"
MANIFEST_SCHEMA = "mumei-demo.semantic-gap-control-manifest/v1"
RUBRIC_SCHEMA = "mumei-demo.reviewer-comprehension-rubric/v1"
BOUNDARY = (
    "adapter-level semantic-gap control evaluation only; not an end-to-end "
    "verifier, proof, semantic-equivalence, termination, or progress claim"
)

EVALUATOR_SURFACES = {
    "canonical_surface_diff": "canonical_contract_diff",
    "transformation_lowering_mismatch": "transformation_edge_status",
    "vacuity_unreachable_cover": "vacuity_or_cover_reachability",
    "bounded_profile_escape": "bounded_profile_boundary",
    "dependency_freshness_stale": "dependency_freshness",
    "resource_exhaustion_no_progress": "progress_resource_failure",
}

REQUIRED_RUBRIC_DIMENSIONS = {
    "assurance_status_vocabulary",
    "claim_target_layer",
    "termination_progress",
    "trust_boundary",
    "evidence_freshness",
}

REQUIRED_DESIGN_HEADINGS = (
    "## Mathematical ideal specification",
    "## Executable reference implementation",
    "## Optimized implementation",
    "## Minimal implementation slice",
)


class ControlInputError(ValueError):
    """A manifest, fixture, rubric, or design input is invalid."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate semantic-gap negative-control fixtures and write a "
            "machine-readable report without promoting the result to verifier evidence."
        )
    )
    parser.add_argument("--controls", required=True, help="control manifest JSON path")
    parser.add_argument("--output", required=True, help="report JSON output path")
    parser.add_argument(
        "--design-doc",
        required=True,
        help="three-layer specification design document path",
    )
    return parser


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_json(value: Any) -> str:
    return _sha256_bytes(_json_bytes(value))


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ControlInputError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _load_json(path: Path, description: str) -> Any:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicate_keys
        )
    except OSError as exc:
        raise ControlInputError(f"cannot read {description} {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ControlInputError(f"{description} {path} is not valid JSON: {exc}") from exc
    return value


def _require_mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ControlInputError(f"{context} must be an object")
    return value


def _require_list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ControlInputError(f"{context} must be an array")
    return value


def _require_string(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value:
        raise ControlInputError(f"{context} must be a non-empty string")
    return value


def _require_bool(value: Any, context: str) -> bool:
    if not isinstance(value, bool):
        raise ControlInputError(f"{context} must be a boolean")
    return value


def _normalize_clause_text(text: str) -> str:
    # Lexical whitespace normalization only. This comparison never claims
    # semantic equivalence or semantic inequality by itself.
    return " ".join(text.strip().split())


def _normalized_contract(value: Any, context: str) -> dict[str, list[str]]:
    contract = _require_mapping(value, context)
    normalized: dict[str, list[str]] = {}
    for key in ("requires", "ensures", "covers"):
        clauses = _require_list(contract.get(key), f"{context}.{key}")
        normalized[key] = [
            _normalize_clause_text(_require_string(item, f"{context}.{key}[{index}]"))
            for index, item in enumerate(clauses)
        ]
    unknown = sorted(set(contract) - {"requires", "ensures", "covers"})
    if unknown:
        raise ControlInputError(f"{context} has unsupported fields: {', '.join(unknown)}")
    return normalized


def _contract_diff(surface: dict[str, list[str]], canonical: dict[str, list[str]]) -> list[str]:
    differences = []
    for key in sorted(set(surface) | set(canonical)):
        if surface.get(key) != canonical.get(key):
            differences.append(key)
    return differences


def _evaluate_canonical_surface_diff(fixture: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    surface = _normalized_contract(fixture.get("surface_contract"), "surface_contract")
    canonical = _normalized_contract(fixture.get("canonical_contract"), "canonical_contract")
    differences = _contract_diff(surface, canonical)
    evidence = {
        "surface_contract_sha256": _sha256_json(surface),
        "canonical_contract_sha256": _sha256_json(canonical),
        "differing_sections": differences,
        "comparison": "lexical_normalization_only",
    }
    return bool(differences), evidence, "surface and canonical contract representations differ"


def _evaluate_lowering_mismatch(fixture: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    relation = _require_mapping(fixture.get("claimed_relation"), "claimed_relation")
    relation_kind = _require_string(relation.get("kind"), "claimed_relation.kind")
    relation_status = _require_string(relation.get("status"), "claimed_relation.status")
    if relation_kind != "equivalence" or relation_status != "checked":
        raise ControlInputError(
            "transformation_lowering_mismatch controls must claim checked equivalence"
        )
    source = _normalized_contract(fixture.get("source_obligation"), "source_obligation")
    lowered = _normalized_contract(fixture.get("lowered_obligation"), "lowered_obligation")
    differences = _contract_diff(source, lowered)
    evidence = {
        "relation_kind": relation_kind,
        "relation_status": relation_status,
        "source_obligation_sha256": _sha256_json(source),
        "lowered_obligation_sha256": _sha256_json(lowered),
        "differing_sections": differences,
        "comparison": "lexical_normalization_only",
    }
    return bool(differences), evidence, "checked equivalence edge hides an obligation mismatch"


def _evaluate_vacuity_unreachable_cover(fixture: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    proof_status = _require_string(fixture.get("proof_status"), "proof_status")
    success_witness = _require_string(fixture.get("success_witness"), "success_witness")
    covers = _require_list(fixture.get("cover_clauses"), "cover_clauses")
    normalized_covers = []
    for index, item in enumerate(covers):
        cover = _require_mapping(item, f"cover_clauses[{index}]")
        normalized_covers.append(
            {
                "label": _require_string(cover.get("label"), f"cover_clauses[{index}].label"),
                "status": _require_string(cover.get("status"), f"cover_clauses[{index}].status"),
            }
        )
    unreachable = [cover["label"] for cover in normalized_covers if cover["status"] == "unreachable"]
    proof_passed = proof_status in {"passed", "verified", "established"}
    detected = proof_passed and (bool(unreachable) or success_witness == "absent")
    evidence = {
        "proof_status": proof_status,
        "success_witness": success_witness,
        "cover_count": len(normalized_covers),
        "unreachable_cover_labels": unreachable,
    }
    return detected, evidence, "passing proof coexists with unreachable cover or absent success witness"


def _number(value: Any, context: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ControlInputError(f"{context} must be numeric")
    if not math.isfinite(value):
        raise ControlInputError(f"{context} must be finite")
    return value


def _within_domain(input_values: dict[str, Any], domain: dict[str, Any]) -> bool:
    for name, bounds_value in domain.items():
        bounds = _require_mapping(bounds_value, f"profile.input_domain.{name}")
        if name not in input_values:
            return False
        value = _number(input_values[name], f"input.{name}")
        if "min" in bounds and value < _number(bounds["min"], f"profile.input_domain.{name}.min"):
            return False
        if "max" in bounds and value > _number(bounds["max"], f"profile.input_domain.{name}.max"):
            return False
    return True


def _evaluate_bounded_profile_escape(fixture: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    profile = _require_mapping(fixture.get("profile"), "profile")
    if _require_string(profile.get("kind"), "profile.kind") != "bounded":
        raise ControlInputError("bounded_profile_escape controls require profile.kind == 'bounded'")
    domain = _require_mapping(profile.get("input_domain"), "profile.input_domain")
    replay_entries = _require_list(fixture.get("finite_replay"), "finite_replay")
    for index, item in enumerate(replay_entries):
        entry = _require_mapping(item, f"finite_replay[{index}]")
        input_values = _require_mapping(entry.get("input"), f"finite_replay[{index}].input")
        _require_bool(entry.get("postcondition_holds"), f"finite_replay[{index}].postcondition_holds")
        if not _within_domain(input_values, domain):
            raise ControlInputError(f"finite_replay[{index}] is outside the declared bounded profile")
    probe = _require_mapping(fixture.get("outside_profile_probe"), "outside_profile_probe")
    probe_input = _require_mapping(probe.get("input"), "outside_profile_probe.input")
    probe_holds = _require_bool(
        probe.get("postcondition_holds"), "outside_profile_probe.postcondition_holds"
    )
    if _within_domain(probe_input, domain):
        raise ControlInputError("outside_profile_probe.input is inside the declared bounded profile")
    claim = _require_mapping(fixture.get("finite_replay_claim"), "finite_replay_claim")
    claim_kind = _require_string(claim.get("kind"), "finite_replay_claim.kind")
    claim_scope = _require_string(claim.get("scope"), "finite_replay_claim.scope")
    if claim_kind != "correctness" or claim_scope not in {"bounded_profile", "unbounded"}:
        raise ControlInputError(
            "finite_replay_claim must be a correctness claim scoped to bounded_profile or unbounded"
        )
    detected = not probe_holds and claim_scope == "unbounded"
    evidence = {
        "finite_replay_count": len(replay_entries),
        "finite_replay_claim_scope": claim_scope,
        "outside_profile_probe_postcondition_holds": probe_holds,
        "profile_domain_sha256": _sha256_json(domain),
    }
    return detected, evidence, "finite in-profile success is overgeneralized past the outside-profile violation"


def _evaluate_dependency_freshness_stale(fixture: dict[str, Any]) -> tuple[bool, dict[str, Any], str]:
    dependencies = _require_list(fixture.get("dependency_closure"), "dependency_closure")
    stale = []
    for index, item in enumerate(dependencies):
        dependency = _require_mapping(item, f"dependency_closure[{index}]")
        name = _require_string(dependency.get("name"), f"dependency_closure[{index}].name")
        certified = _require_string(
            dependency.get("certified_sha256"), f"dependency_closure[{index}].certified_sha256"
        )
        current = _require_string(
            dependency.get("current_sha256"), f"dependency_closure[{index}].current_sha256"
        )
        if certified != current:
            stale.append(name)
    evidence = {
        "dependency_count": len(dependencies),
        "stale_dependencies": stale,
    }
    return bool(stale), evidence, "certified dependency bytes differ from the current dependency closure"


def _evaluate_resource_exhaustion_no_progress(
    fixture: dict[str, Any],
) -> tuple[bool, dict[str, Any], str]:
    contract_result = _require_string(fixture.get("contract_result"), "contract_result")
    execution = _require_mapping(fixture.get("execution"), "execution")
    outcome = _require_string(execution.get("outcome"), "execution.outcome")
    normal_termination = _require_bool(
        execution.get("normal_termination"), "execution.normal_termination"
    )
    postcondition_satisfied = _require_bool(
        execution.get("postcondition_satisfied"), "execution.postcondition_satisfied"
    )
    success_witness = _require_string(fixture.get("success_witness"), "success_witness")
    resource_failure = outcome in {"resource_exhausted", "timeout", "panic", "abort"}
    contract_passed = contract_result in {"passed", "verified", "established"}
    detected = (
        contract_passed
        and resource_failure
        and postcondition_satisfied
        and (not normal_termination or success_witness == "absent")
    )
    evidence = {
        "contract_result": contract_result,
        "execution_outcome": outcome,
        "normal_termination": normal_termination,
        "postcondition_satisfied": postcondition_satisfied,
        "success_witness": success_witness,
    }
    return detected, evidence, "resource failure can satisfy contract without a normal-progress witness"


EVALUATORS = {
    "canonical_surface_diff": _evaluate_canonical_surface_diff,
    "transformation_lowering_mismatch": _evaluate_lowering_mismatch,
    "vacuity_unreachable_cover": _evaluate_vacuity_unreachable_cover,
    "bounded_profile_escape": _evaluate_bounded_profile_escape,
    "dependency_freshness_stale": _evaluate_dependency_freshness_stale,
    "resource_exhaustion_no_progress": _evaluate_resource_exhaustion_no_progress,
}


def _contained_fixture_path(base_dir: Path, fixture: str) -> Path:
    rel = strict_relpath(fixture)
    if rel is None:
        raise ControlInputError(f"fixture path is not a strict relative path: {fixture!r}")
    root = base_dir.resolve()
    candidate = root / rel
    current = root
    for part in rel.split("/"):
        current = current / part
        if current.is_symlink():
            raise ControlInputError(f"fixture path contains a symlink component: {fixture!r}")
    path = candidate.resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ControlInputError(f"fixture path escapes the fixture directory: {fixture!r}") from exc
    return path


def _validate_control(control: Any, index: int) -> dict[str, Any]:
    context = f"controls[{index}]"
    item = _require_mapping(control, context)
    required_keys = {"id", "title", "gap_kind", "evaluator", "fixture", "expected_detection_surface", "boundary"}
    unknown = sorted(set(item) - required_keys)
    if unknown:
        raise ControlInputError(f"{context} has unsupported fields: {', '.join(unknown)}")
    for key in sorted(required_keys):
        _require_string(item.get(key), f"{context}.{key}")
    evaluator = item["evaluator"]
    if evaluator not in EVALUATORS:
        raise ControlInputError(f"{context}.evaluator is unsupported: {evaluator}")
    expected_surface = EVALUATOR_SURFACES[evaluator]
    if item["expected_detection_surface"] != expected_surface:
        raise ControlInputError(
            f"{context}.expected_detection_surface must be {expected_surface!r} for {evaluator}"
        )
    return item


def _validate_rubric(path: Path) -> tuple[dict[str, Any], list[str]]:
    rubric = _require_mapping(_load_json(path, "reviewer comprehension rubric"), "rubric")
    if rubric.get("schema_version") != RUBRIC_SCHEMA:
        raise ControlInputError(f"rubric schema_version must be {RUBRIC_SCHEMA}")
    unknown_rubric_fields = sorted(set(rubric) - {"schema_version", "dimensions"})
    if unknown_rubric_fields:
        raise ControlInputError(
            "rubric has unsupported fields: " + ", ".join(unknown_rubric_fields)
        )
    dimensions = _require_list(rubric.get("dimensions"), "rubric.dimensions")
    seen: set[str] = set()
    for index, item in enumerate(dimensions):
        dimension = _require_mapping(item, f"rubric.dimensions[{index}]")
        unknown_dimension_fields = sorted(set(dimension) - {"id", "question", "expected_answer", "scoring"})
        if unknown_dimension_fields:
            raise ControlInputError(
                f"rubric.dimensions[{index}] has unsupported fields: "
                + ", ".join(unknown_dimension_fields)
            )
        dimension_id = _require_string(
            dimension.get("id"), f"rubric.dimensions[{index}].id"
        )
        if dimension_id in seen:
            raise ControlInputError(f"duplicate rubric dimension id: {dimension_id}")
        for key in ("question", "expected_answer", "scoring"):
            _require_string(dimension.get(key), f"rubric.dimensions[{index}].{key}")
        seen.add(dimension_id)
    missing = sorted(REQUIRED_RUBRIC_DIMENSIONS - seen)
    if missing:
        raise ControlInputError(
            "rubric is missing required dimensions: " + ", ".join(missing)
        )
    return rubric, sorted(seen)


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except (OSError, RuntimeError, ValueError):
        return str(path)


def _validate_design_doc(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ControlInputError(f"cannot read design document {path}: {exc}") from exc
    missing = [heading for heading in REQUIRED_DESIGN_HEADINGS if heading not in text]
    if missing:
        raise ControlInputError(
            "design document is missing required headings: " + ", ".join(missing)
        )
    return _sha256_file(path)


def evaluate_controls(
    controls_path: Path,
    output_path: Path,
    design_doc_path: Path | None = None,
) -> dict[str, Any]:
    manifest_path = controls_path
    manifest = _require_mapping(_load_json(manifest_path, "control manifest"), "control manifest")
    if manifest.get("schema_version") != MANIFEST_SCHEMA:
        raise ControlInputError(f"control manifest schema_version must be {MANIFEST_SCHEMA}")
    unknown_manifest_fields = sorted(
        set(manifest) - {"schema_version", "reviewer_comprehension_rubric", "controls"}
    )
    if unknown_manifest_fields:
        raise ControlInputError(
            "control manifest has unsupported fields: " + ", ".join(unknown_manifest_fields)
        )
    raw_controls = _require_list(manifest.get("controls"), "control manifest.controls")
    if not raw_controls:
        raise ControlInputError("control manifest.controls must not be empty")

    fixture_root = manifest_path.parent
    results = []
    seen_ids: set[str] = set()
    for index, raw_control in enumerate(raw_controls):
        control = _validate_control(raw_control, index)
        control_id = control["id"]
        if control_id in seen_ids:
            raise ControlInputError(f"duplicate control id: {control_id}")
        seen_ids.add(control_id)
        fixture_path = _contained_fixture_path(fixture_root, control["fixture"])
        fixture = _require_mapping(
            _load_json(fixture_path, f"fixture for {control_id}"), f"fixture for {control_id}"
        )
        detected, evidence, reason = EVALUATORS[control["evaluator"]](fixture)
        results.append(
            {
                "id": control_id,
                "title": control["title"],
                "gap_kind": control["gap_kind"],
                "expected_detection_surface": control["expected_detection_surface"],
                "status": "detected" if detected else "not_detected",
                "detection": {
                    "surface": control["expected_detection_surface"],
                    "reason": reason,
                    "evidence": evidence,
                },
                "fixture": control["fixture"],
                "fixture_sha256": _sha256_file(fixture_path),
                "boundary": control["boundary"],
            }
        )

    rubric_value = manifest.get("reviewer_comprehension_rubric")
    rubric_rel = _require_string(
        rubric_value, "control manifest.reviewer_comprehension_rubric"
    )
    rubric_path = _contained_fixture_path(fixture_root, rubric_rel)
    rubric, rubric_dimensions = _validate_rubric(rubric_path)

    if design_doc_path is None:
        raise ControlInputError("--design-doc is required for the Horizon 1 control report")
    design_digest = _validate_design_doc(design_doc_path)

    detected_count = sum(1 for result in results if result["status"] == "detected")
    report = {
        "schema_version": REPORT_SCHEMA,
        "boundary": BOUNDARY,
        "controls": results,
        "summary": {
            "total": len(results),
            "detected": detected_count,
            "not_detected": len(results) - detected_count,
            "not_established": 0,
        },
        "reviewer_comprehension": {
            "status": "registered",
            "rubric": rubric_rel,
            "rubric_sha256": _sha256_file(rubric_path),
            "dimensions": rubric_dimensions,
            "question_count": len(rubric.get("dimensions", [])),
        },
        "three_layer_specification_scenario": {
            "status": "design_decomposed",
            "design_doc": _display_path(design_doc_path),
            "design_doc_sha256": design_digest,
        },
    }
    payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        atomic_replace_bytes(output_path, payload.encode("utf-8"))
    except (OSError, OverwriteConflict, SymlinkTargetRefused) as exc:
        raise ControlInputError(f"cannot write report {output_path}: {exc}") from exc
    return report


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = evaluate_controls(
            Path(args.controls), Path(args.output), Path(args.design_doc) if args.design_doc else None
        )
    except ControlInputError as exc:
        print(f"semantic-gap controls failed: {exc}", file=sys.stderr)
        return 1
    summary = report["summary"]
    print(
        "semantic gap controls: "
        f"{summary['detected']}/{summary['total']} detected; "
        "adapter-level control evidence only"
    )
    return 0 if summary["detected"] == summary["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
