#!/usr/bin/env python3
"""Run the deterministic three-layer bounded integer-square-root scenario slice.

The runner executes only the committed reference/optimized implementation
artifacts for fixed in-domain and out-of-domain vectors. Those executions are
finite observations: they are never promoted to full-domain deductive proof.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import sys
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_containment import (  # noqa: E402
    OverwriteConflict,
    SymlinkTargetRefused,
    atomic_replace_bytes,
    strict_relpath,
)

FIXTURE_SCHEMA = "mumei-demo.three-layer-spec-scenario-fixture/v1"
IDEAL_SCHEMA = "mumei-demo.three-layer-spec-ideal/v1"
REPORT_SCHEMA = "mumei-demo.three-layer-spec-scenario/v1"
RUBRIC_SCHEMA = "mumei-demo.reviewer-comprehension-rubric/v1"
SEMANTIC_CONTROL_SCHEMA = "mumei-demo.semantic-gap-control-manifest/v1"
BOUNDARY = (
    "deterministic adapter-level three-layer evidence slice; finite execution is "
    "bounded observation only and not a full-domain correctness proof; harness "
    "step-pass or proof-density displays are not correctness, termination, progress, or proof claims"
)

ASSURANCE_STATUSES = {"checked", "assumed", "unchecked", "unsupported"}
RELATION_KINDS = {"refinement", "conservative_approximation", "observation"}
REQUIRED_FAILURE_MODES = {
    "outside_domain_rejection",
    "postcondition_violation",
    "resource_exhaustion",
    "nontermination",
    "proof_failure",
    "proof_vacuity",
    "unsupported_relation",
    "outside_profile",
}
REQUIRED_RUBRIC_DIMENSIONS = {
    "assurance_status_vocabulary",
    "claim_target_layer",
    "termination_progress",
    "trust_boundary",
    "evidence_freshness",
}
EXPECTED_NEGATIVE_CONTROL_KINDS = {
    "optimized_finite_success_overpromotion": "overgeneralized_finite_execution",
    "proof_success_profile_escape_fail_closed": "proof_success_profile_escape",
    "unsupported_reference_relation_fail_closed": "relation_status",
    "outside_profile_reference_relation_fail_closed": "relation_status",
}
EXPECTED_NEGATIVE_CONTROL_DECISIONS = {
    "optimized_finite_success_overpromotion": "reject_overpromotion",
    "proof_success_profile_escape_fail_closed": "fail_closed",
    "unsupported_reference_relation_fail_closed": "fail_closed",
    "outside_profile_reference_relation_fail_closed": "fail_closed",
}
EXPECTED_RELATION_SHAPES = {
    "ideal_to_reference": ("mathematical_ideal", "reference_linear_scan", "refinement"),
    "reference_to_optimized": ("reference_linear_scan", "optimized_binary_search", "refinement"),
    "optimized_to_ideal_observation": ("optimized_binary_search", "mathematical_ideal", "observation"),
}
FIXTURE_KEYS = {
    "schema_version",
    "topic",
    "input_domain",
    "tolerance",
    "nondeterminism",
    "resource_boundary",
    "failure_modes",
    "mathematical_ideal",
    "implementations",
    "relations",
    "execution_vectors",
    "negative_controls",
}


class ThreeLayerInputError(ValueError):
    """A fixture, implementation artifact, rubric, or linked manifest is invalid."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the bounded integer-square-root three-layer scenario slice "
            "without promoting finite execution to deductive evidence."
        )
    )
    parser.add_argument("--fixture", required=True, help="three-layer fixture manifest JSON path")
    parser.add_argument("--output", required=True, help="report JSON output path")
    parser.add_argument("--rubric", required=True, help="reviewer-comprehension rubric JSON path")
    parser.add_argument(
        "--semantic-controls",
        required=True,
        help="semantic-gap control manifest JSON path linked by digest",
    )
    return parser


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ThreeLayerInputError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _load_json(path: Path, description: str) -> Any:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_object_without_duplicate_keys
        )
    except OSError as exc:
        raise ThreeLayerInputError(f"cannot read {description} {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ThreeLayerInputError(f"{description} {path} is not valid JSON: {exc}") from exc
    return value


def _require_mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ThreeLayerInputError(f"{context} must be an object")
    return value


def _require_list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ThreeLayerInputError(f"{context} must be an array")
    return value


def _require_string(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value:
        raise ThreeLayerInputError(f"{context} must be a non-empty string")
    return value


def _require_bool(value: Any, context: str) -> bool:
    if not isinstance(value, bool):
        raise ThreeLayerInputError(f"{context} must be a boolean")
    return value


def _require_int(value: Any, context: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ThreeLayerInputError(f"{context} must be an integer")
    return value


def _reject_unknown_fields(value: dict[str, Any], allowed: set[str], context: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ThreeLayerInputError(f"{context} has unsupported fields: {', '.join(unknown)}")


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except (OSError, RuntimeError, ValueError):
        return str(path)


def _contained_path(root: Path, value: Any, context: str) -> Path:
    raw = _require_string(value, context)
    rel = strict_relpath(raw)
    if rel is None:
        raise ThreeLayerInputError(f"{context} is not a strict relative path: {raw!r}")
    resolved_root = root.resolve()
    candidate = resolved_root / rel
    current = resolved_root
    for part in rel.split("/"):
        current = current / part
        if current.is_symlink():
            raise ThreeLayerInputError(f"{context} contains a symlink component: {raw!r}")
    try:
        path = candidate.resolve(strict=True)
    except OSError as exc:
        raise ThreeLayerInputError(f"{context} does not resolve to an existing file: {raw!r}") from exc
    try:
        path.relative_to(resolved_root)
    except ValueError as exc:
        raise ThreeLayerInputError(f"{context} escapes the scenario root: {raw!r}") from exc
    if not path.is_file():
        raise ThreeLayerInputError(f"{context} is not a regular file: {raw!r}")
    return path


def _validate_domain(manifest: dict[str, Any]) -> dict[str, Any]:
    domain = _require_mapping(manifest.get("input_domain"), "input_domain")
    _reject_unknown_fields(domain, {"variable", "kind", "minimum", "maximum", "inclusive"}, "input_domain")
    if _require_string(domain.get("variable"), "input_domain.variable") != "x":
        raise ThreeLayerInputError("input_domain.variable must be x")
    if _require_string(domain.get("kind"), "input_domain.kind") != "integer":
        raise ThreeLayerInputError("input_domain.kind must be integer")
    minimum = _require_int(domain.get("minimum"), "input_domain.minimum")
    maximum = _require_int(domain.get("maximum"), "input_domain.maximum")
    if minimum != 0 or maximum != 65535 or maximum <= minimum:
        raise ThreeLayerInputError("input_domain must be the bounded integer range 0..65535")
    if _require_bool(domain.get("inclusive"), "input_domain.inclusive") is not True:
        raise ThreeLayerInputError("input_domain.inclusive must be true")
    return domain


def _in_domain(x: int, domain: dict[str, Any]) -> bool:
    return domain["minimum"] <= x <= domain["maximum"]


def _validate_manifest(path: Path) -> tuple[dict[str, Any], Path, dict[str, Any], Path]:
    manifest = _require_mapping(_load_json(path, "three-layer fixture manifest"), "fixture manifest")
    if manifest.get("schema_version") != FIXTURE_SCHEMA:
        raise ThreeLayerInputError(f"fixture manifest schema_version must be {FIXTURE_SCHEMA}")
    _reject_unknown_fields(manifest, FIXTURE_KEYS, "fixture manifest")
    if _require_string(manifest.get("topic"), "topic") != "bounded_integer_square_root":
        raise ThreeLayerInputError("topic must be bounded_integer_square_root")
    scenario_root = path.resolve().parent.parent

    domain = _validate_domain(manifest)

    tolerance = _require_mapping(manifest.get("tolerance"), "tolerance")
    _reject_unknown_fields(tolerance, {"kind", "absolute", "relative"}, "tolerance")
    if (
        _require_string(tolerance.get("kind"), "tolerance.kind") != "exact"
        or _require_int(tolerance.get("absolute"), "tolerance.absolute") != 0
        or _require_int(tolerance.get("relative"), "tolerance.relative") != 0
    ):
        raise ThreeLayerInputError("tolerance must be exact with zero absolute and relative error")

    nondeterminism = _require_mapping(manifest.get("nondeterminism"), "nondeterminism")
    _reject_unknown_fields(nondeterminism, {"status", "input_generation", "seeds"}, "nondeterminism")
    if (
        _require_string(nondeterminism.get("status"), "nondeterminism.status") != "none"
        or _require_string(nondeterminism.get("input_generation"), "nondeterminism.input_generation")
        != "fixed_replay_vectors"
        or _require_list(nondeterminism.get("seeds"), "nondeterminism.seeds") != []
    ):
        raise ThreeLayerInputError("the first slice requires deterministic fixed replay vectors")

    resource = _require_mapping(manifest.get("resource_boundary"), "resource_boundary")
    _reject_unknown_fields(
        resource,
        {"reference_max_iterations", "optimized_max_iterations", "execution_timeout_ms"},
        "resource_boundary",
    )
    for key in ("reference_max_iterations", "optimized_max_iterations", "execution_timeout_ms"):
        if _require_int(resource.get(key), f"resource_boundary.{key}") <= 0:
            raise ThreeLayerInputError(f"resource_boundary.{key} must be positive")

    failure_modes = _require_list(manifest.get("failure_modes"), "failure_modes")
    if not all(isinstance(item, str) for item in failure_modes):
        raise ThreeLayerInputError("failure_modes must contain only strings")
    if set(failure_modes) != REQUIRED_FAILURE_MODES or len(failure_modes) != len(REQUIRED_FAILURE_MODES):
        raise ThreeLayerInputError("failure_modes must exactly name the eight v1 failure boundaries")

    ideal_ref = _require_mapping(manifest.get("mathematical_ideal"), "mathematical_ideal")
    _reject_unknown_fields(ideal_ref, {"artifact_id", "artifact", "kind"}, "mathematical_ideal")
    if _require_string(ideal_ref.get("artifact_id"), "mathematical_ideal.artifact_id") != "mathematical_ideal":
        raise ThreeLayerInputError("mathematical_ideal.artifact_id must be mathematical_ideal")
    if ideal_ref.get("artifact") != "fixtures/mathematical_ideal.json":
        raise ThreeLayerInputError("mathematical_ideal.artifact must be fixtures/mathematical_ideal.json")
    if ideal_ref.get("kind") != "external_json_specification":
        raise ThreeLayerInputError("mathematical_ideal.kind must be external_json_specification")
    ideal_path = _contained_path(scenario_root, ideal_ref["artifact"], "mathematical_ideal.artifact")
    ideal = _require_mapping(_load_json(ideal_path, "mathematical ideal artifact"), "mathematical ideal artifact")
    if ideal.get("schema_version") != IDEAL_SCHEMA:
        raise ThreeLayerInputError(f"mathematical ideal schema_version must be {IDEAL_SCHEMA}")
    _reject_unknown_fields(
        ideal,
        {"schema_version", "artifact_id", "kind", "postcondition"},
        "mathematical ideal artifact",
    )
    if ideal.get("artifact_id") != "mathematical_ideal":
        raise ThreeLayerInputError("mathematical ideal artifact_id must be mathematical_ideal")
    if ideal.get("kind") != "mathematical_ideal_specification":
        raise ThreeLayerInputError("mathematical ideal kind must be mathematical_ideal_specification")
    postcondition = _require_mapping(ideal.get("postcondition"), "mathematical_ideal.postcondition")
    _reject_unknown_fields(
        postcondition,
        {"result_relation", "lower_bound", "upper_bound", "outside_domain"},
        "mathematical_ideal.postcondition",
    )
    if postcondition.get("result_relation") != "floor_integer_square_root":
        raise ThreeLayerInputError("mathematical ideal must be the floor integer square root")
    if postcondition.get("lower_bound") != "result * result <= x":
        raise ThreeLayerInputError("mathematical ideal lower_bound does not match the square-root postcondition")
    if postcondition.get("upper_bound") != "x < (result + 1) * (result + 1)":
        raise ThreeLayerInputError("mathematical ideal upper_bound does not match the square-root postcondition")
    if postcondition.get("outside_domain") != "reject":
        raise ThreeLayerInputError("out-of-domain input must be rejected")

    implementations = _require_list(manifest.get("implementations"), "implementations")
    if len(implementations) != 2:
        raise ThreeLayerInputError("exactly reference and optimized implementations are required")
    expected_roles = {
        "reference_linear_scan": "executable_reference",
        "optimized_binary_search": "optimized_implementation",
    }
    expected_artifacts = {
        "reference_linear_scan": ("src/sqrt_reference.py", "sqrt_reference"),
        "optimized_binary_search": ("src/sqrt_optimized.py", "sqrt_optimized"),
    }
    seen_implementations: set[str] = set()
    for index, raw in enumerate(implementations):
        item = _require_mapping(raw, f"implementations[{index}]")
        _reject_unknown_fields(
            item,
            {"artifact_id", "role", "artifact", "artifact_kind", "entrypoint"},
            f"implementations[{index}]",
        )
        artifact_id = _require_string(item.get("artifact_id"), f"implementations[{index}].artifact_id")
        if artifact_id not in expected_roles or artifact_id in seen_implementations:
            raise ThreeLayerInputError("implementations must uniquely name reference_linear_scan and optimized_binary_search")
        seen_implementations.add(artifact_id)
        if item.get("role") != expected_roles[artifact_id]:
            raise ThreeLayerInputError(f"implementations[{index}].role does not match {artifact_id}")
        if item.get("artifact_kind") != "python_module":
            raise ThreeLayerInputError(f"implementations[{index}].artifact_kind must be python_module")
        expected_artifact, expected_entrypoint = expected_artifacts[artifact_id]
        if item.get("artifact") != expected_artifact:
            raise ThreeLayerInputError(f"implementations[{index}].artifact must be {expected_artifact}")
        entrypoint = _require_string(item.get("entrypoint"), f"implementations[{index}].entrypoint")
        if entrypoint != expected_entrypoint:
            raise ThreeLayerInputError(f"implementations[{index}].entrypoint must be {expected_entrypoint}")
    if seen_implementations != set(expected_roles):
        raise ThreeLayerInputError("implementations must include both reference and optimized artifacts")

    relations = _require_list(manifest.get("relations"), "relations")
    if len(relations) != 3:
        raise ThreeLayerInputError("exactly three explicit cross-layer relations are required")
    seen_relations: set[str] = set()
    layer_ids = {"mathematical_ideal", *expected_roles}
    for index, raw in enumerate(relations):
        relation = _require_mapping(raw, f"relations[{index}]")
        _reject_unknown_fields(
            relation,
            {"id", "source_layer", "target_layer", "relation", "status", "checked_scope", "basis"},
            f"relations[{index}]",
        )
        relation_id = _require_string(relation.get("id"), f"relations[{index}].id")
        if relation_id in seen_relations:
            raise ThreeLayerInputError(f"duplicate relation id: {relation_id}")
        seen_relations.add(relation_id)
        expected_shape = EXPECTED_RELATION_SHAPES.get(relation_id)
        if expected_shape is not None and (
            relation.get("source_layer"), relation.get("target_layer"), relation.get("relation")
        ) != expected_shape:
            raise ThreeLayerInputError(f"relation {relation_id} has an unexpected layer or kind binding")
        for key in ("source_layer", "target_layer"):
            if relation.get(key) not in layer_ids:
                raise ThreeLayerInputError(f"relations[{index}].{key} must name a registered layer")
        if relation.get("relation") not in RELATION_KINDS:
            raise ThreeLayerInputError(f"relations[{index}].relation is unsupported")
        if relation.get("status") not in ASSURANCE_STATUSES:
            raise ThreeLayerInputError(f"relations[{index}].status is unsupported")
        _require_string(relation.get("checked_scope"), f"relations[{index}].checked_scope")
        _require_string(relation.get("basis"), f"relations[{index}].basis")
    if seen_relations != {"ideal_to_reference", "reference_to_optimized", "optimized_to_ideal_observation"}:
        raise ThreeLayerInputError("the v1 slice requires the three named layer relations")

    vectors = _require_list(manifest.get("execution_vectors"), "execution_vectors")
    if not vectors:
        raise ThreeLayerInputError("execution_vectors must not be empty")
    seen_vectors: set[str] = set()
    normal_count = 0
    rejected_count = 0
    for index, raw in enumerate(vectors):
        vector = _require_mapping(raw, f"execution_vectors[{index}]")
        _reject_unknown_fields(vector, {"id", "input", "expected_outcome"}, f"execution_vectors[{index}]")
        vector_id = _require_string(vector.get("id"), f"execution_vectors[{index}].id")
        if vector_id in seen_vectors:
            raise ThreeLayerInputError(f"duplicate execution vector id: {vector_id}")
        seen_vectors.add(vector_id)
        input_values = _require_mapping(vector.get("input"), f"execution_vectors[{index}].input")
        _reject_unknown_fields(input_values, {"x"}, f"execution_vectors[{index}].input")
        x = _require_int(input_values.get("x"), f"execution_vectors[{index}].input.x")
        outcome = _require_string(vector.get("expected_outcome"), f"execution_vectors[{index}].expected_outcome")
        if outcome not in {"normal_termination", "input_rejected"}:
            raise ThreeLayerInputError(f"execution_vectors[{index}].expected_outcome is unsupported")
        inside = _in_domain(x, domain)
        if outcome == "normal_termination" and not inside:
            raise ThreeLayerInputError(f"execution vector {vector_id} expects normal termination outside the domain")
        if outcome == "input_rejected" and inside:
            raise ThreeLayerInputError(f"execution vector {vector_id} expects rejection inside the domain")
        normal_count += int(outcome == "normal_termination")
        rejected_count += int(outcome == "input_rejected")
    if normal_count == 0 or rejected_count == 0:
        raise ThreeLayerInputError("execution_vectors must include in-domain and out-of-domain cases")

    controls = _require_list(manifest.get("negative_controls"), "negative_controls")
    if len(controls) != 4:
        raise ThreeLayerInputError("exactly four v1 negative controls are required")
    seen_controls: set[str] = set()
    for index, raw in enumerate(controls):
        control = _require_mapping(raw, f"negative_controls[{index}]")
        control_id = _require_string(control.get("id"), f"negative_controls[{index}].id")
        if control_id in seen_controls:
            raise ThreeLayerInputError(f"duplicate negative control id: {control_id}")
        seen_controls.add(control_id)
    if seen_controls != {
        "optimized_finite_success_overpromotion",
        "proof_success_profile_escape_fail_closed",
        "unsupported_reference_relation_fail_closed",
        "outside_profile_reference_relation_fail_closed",
    }:
        raise ThreeLayerInputError("the v1 slice requires the four named negative controls")

    return manifest, scenario_root, ideal, ideal_path


def _load_module(path: Path, entrypoint: str) -> Any:
    try:
        source = path.read_text(encoding="utf-8")
        module = types.ModuleType(f"three_layer_fixture_{path.stem}")
        module.__file__ = str(path)
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        with contextlib.redirect_stdout(stdout_capture), contextlib.redirect_stderr(stderr_capture):
            exec(compile(source, str(path), "exec"), module.__dict__)  # committed implementation artifact
        if stdout_capture.getvalue() or stderr_capture.getvalue():
            raise ThreeLayerInputError(f"implementation artifact {path} writes to stdout or stderr")
    except (OSError, SyntaxError) as exc:
        raise ThreeLayerInputError(
            f"cannot load implementation artifact {path}: {type(exc).__name__}"
        ) from exc
    except ThreeLayerInputError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail closed without echoing artifact exception text
        raise ThreeLayerInputError(
            f"cannot load implementation artifact {path}: {type(exc).__name__}"
        ) from exc
    function = getattr(module, entrypoint, None)
    if not callable(function):
        raise ThreeLayerInputError(f"implementation artifact {path} does not expose callable {entrypoint}")
    return function


def _ideal_postcondition_holds(x: int, result: Any) -> bool:
    return (
        isinstance(result, int)
        and not isinstance(result, bool)
        and result >= 0
        and result * result <= x
        and x < (result + 1) * (result + 1)
    )


def _execute_vectors(
    manifest: dict[str, Any], scenario_root: Path
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    domain = manifest["input_domain"]
    implementations: dict[str, dict[str, Any]] = {}
    for item in manifest["implementations"]:
        artifact_path = _contained_path(
            scenario_root, item["artifact"], f"{item['artifact_id']}.artifact"
        )
        implementations[item["artifact_id"]] = {
            **item,
            "path": artifact_path,
            "sha256": _sha256_file(artifact_path),
            "function": _load_module(artifact_path, item["entrypoint"]),
        }

    observations: list[dict[str, Any]] = []
    reference_results: dict[str, int] = {}
    for vector in manifest["execution_vectors"]:
        x = vector["input"]["x"]
        for layer_id in ("reference_linear_scan", "optimized_binary_search"):
            implementation = implementations[layer_id]
            observed_outcome = "normal_termination"
            result: int | None = None
            postcondition_holds: bool | None = None
            try:
                stdout_capture = io.StringIO()
                stderr_capture = io.StringIO()
                with contextlib.redirect_stdout(stdout_capture), contextlib.redirect_stderr(stderr_capture):
                    candidate = implementation["function"](x)
                if stdout_capture.getvalue() or stderr_capture.getvalue():
                    observed_outcome = "implementation_error"
                    postcondition_holds = False if _in_domain(x, domain) else None
                elif _in_domain(x, domain):
                    if isinstance(candidate, int) and not isinstance(candidate, bool):
                        result = candidate
                    postcondition_holds = _ideal_postcondition_holds(x, candidate)
                else:
                    observed_outcome = "input_accepted"
            except ValueError:
                observed_outcome = "input_rejected"
            except Exception:  # noqa: BLE001 - evidence boundary: classify implementation failure, never execute fixture text
                observed_outcome = "implementation_error"
                postcondition_holds = False if _in_domain(x, domain) else None

            expected = vector["expected_outcome"]
            consistent = observed_outcome == expected
            if expected == "normal_termination":
                consistent = consistent and postcondition_holds is True
            if (
                layer_id == "reference_linear_scan"
                and observed_outcome == "normal_termination"
                and result is not None
            ):
                reference_results[vector["id"]] = result
            observation = {
                "layer": layer_id,
                "vector": vector["id"],
                "input_x": x,
                "expected_outcome": expected,
                "observed_outcome": observed_outcome,
                "result": result,
                "ideal_postcondition_holds": postcondition_holds,
                "evidence_class": "finite_execution_observation",
                "status": "consistent" if consistent else "violates_fixture",
            }
            if layer_id == "optimized_binary_search":
                observation["matches_reference_result"] = (
                    result == reference_results.get(vector["id"])
                    if observed_outcome == "normal_termination"
                    else None
                )
                if expected == "normal_termination" and observation["matches_reference_result"] is not True:
                    observation["status"] = "violates_fixture"
            observations.append(observation)
    for artifact_id, implementation in implementations.items():
        if _sha256_file(implementation["path"]) != implementation["sha256"]:
            raise ThreeLayerInputError(f"implementation artifact changed during execution: {artifact_id}")
    return observations, implementations


def _relation_map(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {relation["id"]: relation for relation in manifest["relations"]}


def _evaluate_negative_controls(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    relations = _relation_map(manifest)
    results: list[dict[str, Any]] = []
    for index, raw in enumerate(manifest["negative_controls"]):
        control = _require_mapping(raw, f"negative_controls[{index}]")
        kind = _require_string(control.get("kind"), f"negative_controls[{index}].kind")
        control_id = _require_string(control.get("id"), f"negative_controls[{index}].id")
        if EXPECTED_NEGATIVE_CONTROL_KINDS.get(control_id) != kind:
            raise ThreeLayerInputError(f"negative control {control_id} has unexpected kind {kind}")
        expected_decision = _require_string(
            control.get("expected_decision"), f"negative_controls[{index}].expected_decision"
        )
        if expected_decision != EXPECTED_NEGATIVE_CONTROL_DECISIONS[control_id]:
            raise ThreeLayerInputError(f"negative control {control_id} has unexpected expected_decision")
        claimed_assurance = _require_string(
            control.get("claimed_assurance"), f"negative_controls[{index}].claimed_assurance"
        )
        if claimed_assurance not in ASSURANCE_STATUSES:
            raise ThreeLayerInputError(f"negative_controls[{index}].claimed_assurance is unsupported")
        if claimed_assurance != "checked":
            raise ThreeLayerInputError(f"negative control {control_id} must claim checked assurance")

        if kind == "overgeneralized_finite_execution":
            allowed = {
                "id",
                "kind",
                "subject_layer",
                "claimed_assurance",
                "claimed_scope",
                "evidence_basis",
                "required_relation",
                "expected_decision",
            }
            _reject_unknown_fields(control, allowed, f"negative_controls[{index}]")
            if control.get("subject_layer") != "optimized_binary_search":
                raise ThreeLayerInputError("overgeneralized control subject must be optimized_binary_search")
            if control.get("claimed_scope") != "mathematical_ideal_full_domain":
                raise ThreeLayerInputError("overgeneralized control must claim mathematical_ideal_full_domain")
            required_relation = _require_string(
                control.get("required_relation"), f"negative_controls[{index}].required_relation"
            )
            relation = relations.get(required_relation)
            if relation is None:
                raise ThreeLayerInputError(f"negative control references unknown relation {required_relation}")
            evidence_basis = _require_string(
                control.get("evidence_basis"), f"negative_controls[{index}].evidence_basis"
            )
            independently_checked = (
                evidence_basis == "independent_deductive_check"
                and relation["status"] == "checked"
                and relation["checked_scope"] == control.get("claimed_scope")
            )
            decision = "accept_claim" if independently_checked else "reject_overpromotion"
            reason = (
                "finite execution cannot establish the mathematical ideal over the full domain "
                "without an independently checked refinement edge"
            )
            evidence = {
                "relation_status": relation["status"],
                "relation_checked_scope": relation["checked_scope"],
                "evidence_basis": evidence_basis,
                "claimed_scope": control["claimed_scope"],
            }
        elif kind == "proof_success_profile_escape":
            allowed = {
                "id",
                "kind",
                "proof_status",
                "proof_scope",
                "outside_profile_probe",
                "claimed_assurance",
                "claimed_scope",
                "expected_decision",
            }
            _reject_unknown_fields(control, allowed, f"negative_controls[{index}]")
            proof_status = _require_string(
                control.get("proof_status"), f"negative_controls[{index}].proof_status"
            )
            if proof_status != "passed":
                raise ThreeLayerInputError("proof_success_profile_escape requires proof_status passed")
            proof_scope = _require_mapping(
                control.get("proof_scope"), f"negative_controls[{index}].proof_scope"
            )
            _reject_unknown_fields(proof_scope, {"kind", "maximum_x"}, f"negative_controls[{index}].proof_scope")
            if proof_scope.get("kind") != "bounded_subprofile":
                raise ThreeLayerInputError("proof_scope.kind must be bounded_subprofile")
            maximum_x = _require_int(proof_scope.get("maximum_x"), f"negative_controls[{index}].proof_scope.maximum_x")
            domain = manifest["input_domain"]
            if not _in_domain(maximum_x, domain):
                raise ThreeLayerInputError("proof_scope.maximum_x must be inside the declared input domain")
            probe = _require_mapping(
                control.get("outside_profile_probe"), f"negative_controls[{index}].outside_profile_probe"
            )
            _reject_unknown_fields(
                probe,
                {"input", "postcondition_holds"},
                f"negative_controls[{index}].outside_profile_probe",
            )
            probe_input = _require_mapping(
                probe.get("input"), f"negative_controls[{index}].outside_profile_probe.input"
            )
            _reject_unknown_fields(
                probe_input,
                {"x"},
                f"negative_controls[{index}].outside_profile_probe.input",
            )
            probe_x = _require_int(
                probe_input.get("x"), f"negative_controls[{index}].outside_profile_probe.input.x"
            )
            if not _in_domain(probe_x, domain):
                raise ThreeLayerInputError("outside_profile_probe.input.x must stay inside the declared input domain")
            if probe_x <= maximum_x:
                raise ThreeLayerInputError("outside_profile_probe.input.x must be outside the bounded proof profile")
            probe_holds = _require_bool(
                probe.get("postcondition_holds"),
                f"negative_controls[{index}].outside_profile_probe.postcondition_holds",
            )
            if control.get("claimed_scope") != "full_declared_domain":
                raise ThreeLayerInputError("proof_success_profile_escape must claim full_declared_domain")
            gap_present = not probe_holds
            decision = "fail_closed" if gap_present else "reject_overpromotion"
            reason = (
                "a passed bounded-profile proof cannot be generalized when an in-domain "
                "outside-profile probe violates the postcondition"
            )
            evidence = {
                "proof_status": proof_status,
                "proof_scope_maximum_x": maximum_x,
                "outside_profile_probe_x": probe_x,
                "outside_profile_probe_postcondition_holds": probe_holds,
                "claimed_scope": control["claimed_scope"],
            }
        elif kind == "relation_status":
            allowed = {
                "id",
                "kind",
                "source_layer",
                "target_layer",
                "relation",
                "relation_status",
                "claimed_assurance",
                "expected_decision",
            }
            _reject_unknown_fields(control, allowed, f"negative_controls[{index}]")
            if control.get("source_layer") != "reference_linear_scan":
                raise ThreeLayerInputError("relation_status control source must be reference_linear_scan")
            if control.get("target_layer") != "optimized_binary_search":
                raise ThreeLayerInputError("relation_status control target must be optimized_binary_search")
            if control.get("relation") != "refinement":
                raise ThreeLayerInputError("relation_status control relation must be refinement")
            relation_status = _require_string(
                control.get("relation_status"), f"negative_controls[{index}].relation_status"
            )
            if relation_status not in ASSURANCE_STATUSES and relation_status != "outside_profile":
                raise ThreeLayerInputError(f"negative_controls[{index}].relation_status is unsupported")
            decision = "accept_claim" if relation_status == "checked" else "fail_closed"
            reason = (
                "a reference-to-optimized relation that is unsupported or outside the checked "
                "profile cannot carry a checked cross-layer claim"
            )
            evidence = {
                "relation_status": relation_status,
                "relation": control["relation"],
                "source_layer": control["source_layer"],
                "target_layer": control["target_layer"],
            }
        else:
            raise ThreeLayerInputError(f"negative_controls[{index}].kind is unsupported: {kind}")

        passed = decision == expected_decision
        results.append(
            {
                "id": control["id"],
                "kind": kind,
                "expected_decision": expected_decision,
                "decision": decision,
                "status": "fail_closed" if passed else "control_failed",
                "reason": reason,
                "evidence": evidence,
            }
        )
    return results


def _validate_rubric(path: Path) -> tuple[dict[str, Any], list[str]]:
    rubric = _require_mapping(_load_json(path, "reviewer comprehension rubric"), "rubric")
    if rubric.get("schema_version") != RUBRIC_SCHEMA:
        raise ThreeLayerInputError(f"rubric schema_version must be {RUBRIC_SCHEMA}")
    _reject_unknown_fields(rubric, {"schema_version", "dimensions"}, "rubric")
    dimensions = _require_list(rubric.get("dimensions"), "rubric.dimensions")
    seen: set[str] = set()
    for index, item in enumerate(dimensions):
        dimension = _require_mapping(item, f"rubric.dimensions[{index}]")
        _reject_unknown_fields(
            dimension,
            {"id", "question", "expected_answer", "scoring"},
            f"rubric.dimensions[{index}]",
        )
        dimension_id = _require_string(dimension.get("id"), f"rubric.dimensions[{index}].id")
        if dimension_id in seen:
            raise ThreeLayerInputError(f"duplicate rubric dimension id: {dimension_id}")
        for key in ("question", "expected_answer", "scoring"):
            _require_string(dimension.get(key), f"rubric.dimensions[{index}].{key}")
        seen.add(dimension_id)
    missing = sorted(REQUIRED_RUBRIC_DIMENSIONS - seen)
    if missing:
        raise ThreeLayerInputError("rubric is missing required dimensions: " + ", ".join(missing))
    return rubric, sorted(seen)


def _rubric_answers() -> dict[str, str]:
    return {
        "assurance_status_vocabulary": (
            "fixed-vector executions are checked only as finite observations; full-domain "
            "correctness and cross-layer refinement remain assumed or unchecked, and the "
            "overpromoted proof claim is unsupported"
        ),
        "claim_target_layer": (
            "the ideal specification, reference implementation, optimized implementation, and "
            "execution observations are separate layers; no claim crosses layers without a checked edge"
        ),
        "termination_progress": (
            "normal termination is observed only for fixed vectors; termination and progress "
            "over the declared domain are not established"
        ),
        "trust_boundary": (
            "the deterministic scenario runner classifies artifacts, but implementation execution "
            "remains observation; no agent output, exit status, or replay is proof"
        ),
        "evidence_freshness": (
            "artifact digests bind this report to current bytes; they establish identity for "
            "consumer recheck, not correctness or future freshness"
        ),
    }


def _semantic_control_connection(path: Path) -> dict[str, Any]:
    manifest = _require_mapping(_load_json(path, "semantic-gap control manifest"), "semantic-gap control manifest")
    if manifest.get("schema_version") != SEMANTIC_CONTROL_SCHEMA:
        raise ThreeLayerInputError(f"semantic control manifest schema_version must be {SEMANTIC_CONTROL_SCHEMA}")
    controls = _require_list(manifest.get("controls"), "semantic-gap control manifest.controls")
    surfaces = []
    for index, item in enumerate(controls):
        control = _require_mapping(item, f"semantic-gap control manifest.controls[{index}]")
        surfaces.append(
            _require_string(
                control.get("expected_detection_surface"),
                f"semantic-gap control manifest.controls[{index}].expected_detection_surface",
            )
        )
    return {
        "status": "linked",
        "manifest": _display_path(path),
        "manifest_sha256": _sha256_file(path),
        "control_count": len(controls),
        "detection_surfaces": sorted(set(surfaces)),
        "boundary": "semantic-gap controls remain adapter-level detection evidence, not verifier proof",
    }


def _layer_entries(
    manifest: dict[str, Any],
    implementations: dict[str, dict[str, Any]],
    observations: list[dict[str, Any]],
    ideal_path: Path,
) -> list[dict[str, Any]]:
    def finite_checked(layer: str) -> str:
        relevant = [item for item in observations if item["layer"] == layer]
        return "checked" if relevant and all(item["status"] == "consistent" for item in relevant) else "unchecked"

    def contract() -> dict[str, Any]:
        return {
            "input_domain": manifest["input_domain"],
            "tolerance": manifest["tolerance"],
            "nondeterminism": manifest["nondeterminism"],
            "resource_boundary": manifest["resource_boundary"],
            "failure_modes": manifest["failure_modes"],
        }

    entries = [
        {
            "id": "mathematical_ideal",
            "role": "mathematical_ideal_specification",
            "artifact_identity": {
                "kind": "external_json_specification",
                "path": _display_path(ideal_path),
                "sha256": _sha256_file(ideal_path),
                "schema_version": IDEAL_SCHEMA,
            },
            "contract": contract(),
            "assurance": {
                "specification_premise": "assumed",
                "full_domain_deductive_proof": "unchecked",
            },
        }
    ]
    for layer in ("reference_linear_scan", "optimized_binary_search"):
        implementation = implementations[layer]
        full_domain_relation = (
            "ideal_to_reference" if layer == "reference_linear_scan" else "reference_to_optimized"
        )
        entries.append(
            {
                "id": layer,
                "role": implementation["role"],
                "artifact_identity": {
                    "kind": implementation["artifact_kind"],
                    "path": _display_path(implementation["path"]),
                    "sha256": implementation["sha256"],
                    "entrypoint": implementation["entrypoint"],
                },
                "contract": contract(),
                "assurance": {
                    "finite_vector_postcondition": finite_checked(layer),
                    "full_domain_refinement": _relation_map(manifest)[full_domain_relation]["status"],
                    "termination_progress_full_domain": "unchecked",
                    "resource_boundary": "assumed",
                },
            }
        )
    return entries


def _report_relations(manifest: dict[str, Any], observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    relations = [{**relation} for relation in manifest["relations"]]
    optimized_consistent = all(
        item["status"] == "consistent" for item in observations if item["layer"] == "optimized_binary_search"
    )
    for relation in relations:
        if relation["id"] == "optimized_to_ideal_observation":
            relation["status"] = "checked" if optimized_consistent else "unchecked"
            relation["checked_scope"] = "fixed_replay_vectors_only" if optimized_consistent else "none"
    return relations


def _assurance_matrix(observations: list[dict[str, Any]], manifest: dict[str, Any]) -> list[dict[str, Any]]:
    reference_checked = all(
        item["status"] == "consistent" for item in observations if item["layer"] == "reference_linear_scan"
    )
    optimized_checked = all(
        item["status"] == "consistent" for item in observations if item["layer"] == "optimized_binary_search"
    )
    return [
        {
            "claim": "the mathematical postcondition is the declared correctness premise",
            "layer": "mathematical_ideal",
            "scope": "full_declared_domain",
            "status": "assumed",
            "evidence_basis": "specification premise",
        },
        {
            "claim": "reference execution results satisfy the ideal postcondition",
            "layer": "reference_linear_scan",
            "scope": "fixed_replay_vectors_only",
            "status": "checked" if reference_checked else "unchecked",
            "evidence_basis": "finite_execution_observation",
        },
        {
            "claim": "optimized execution results satisfy the ideal postcondition and match the reference",
            "layer": "optimized_binary_search",
            "scope": "fixed_replay_vectors_only",
            "status": "checked" if optimized_checked else "unchecked",
            "evidence_basis": "finite_execution_observation",
        },
        {
            "claim": "the optimized implementation refines the reference implementation",
            "layer": "optimized_binary_search",
            "scope": "full_declared_domain",
            "status": _relation_map(manifest)["reference_to_optimized"]["status"],
            "evidence_basis": _relation_map(manifest)["reference_to_optimized"]["basis"],
        },
        {
            "claim": "finite optimized success is a mathematical-ideal full-domain proof",
            "layer": "optimized_binary_search",
            "scope": "full_declared_domain",
            "status": "unsupported",
            "evidence_basis": "category error: finite observation cannot carry deductive full-domain proof",
        },
    ]


def evaluate_three_layer_slice(
    fixture_path: Path,
    output_path: Path,
    rubric_path: Path,
    semantic_controls_path: Path,
) -> dict[str, Any]:
    manifest, scenario_root, _ideal, ideal_path = _validate_manifest(fixture_path)
    rubric, _dimension_ids = _validate_rubric(rubric_path)
    semantic_connection = _semantic_control_connection(semantic_controls_path)
    rubric_answers = _rubric_answers()
    input_digests = {
        "fixture": (fixture_path, _sha256_file(fixture_path)),
        "mathematical_ideal": (ideal_path, _sha256_file(ideal_path)),
        "rubric": (rubric_path, _sha256_file(rubric_path)),
        "semantic_controls": (semantic_controls_path, _sha256_file(semantic_controls_path)),
    }
    observations, implementations = _execute_vectors(manifest, scenario_root)
    negative_controls = _evaluate_negative_controls(manifest)
    for name, (path, digest) in input_digests.items():
        if _sha256_file(path) != digest:
            raise ThreeLayerInputError(f"{name} input artifact changed during execution")

    consistent = sum(1 for item in observations if item["status"] == "consistent")
    fail_closed = sum(1 for item in negative_controls if item["status"] == "fail_closed")
    overpromotions_accepted = sum(
        1 for item in negative_controls if item["id"] == "optimized_finite_success_overpromotion" and item["decision"] == "accept_claim"
    )
    unsupported_claims_accepted = sum(
        1
        for item in negative_controls
        if item["kind"] == "relation_status" and item["decision"] == "accept_claim"
    )
    full_domain_proof_claims_checked = sum(
        1
        for item in negative_controls
        if item["id"] == "optimized_finite_success_overpromotion" and item["decision"] == "accept_claim"
    )

    report = {
        "schema_version": REPORT_SCHEMA,
        "boundary": BOUNDARY,
        "topic": manifest["topic"],
        "fixture_manifest": {
            "path": _display_path(fixture_path),
            "sha256": _sha256_file(fixture_path),
            "schema_version": FIXTURE_SCHEMA,
        },
        "input_domain": manifest["input_domain"],
        "tolerance": manifest["tolerance"],
        "nondeterminism": manifest["nondeterminism"],
        "resource_boundary": manifest["resource_boundary"],
        "failure_modes": manifest["failure_modes"],
        "layers": _layer_entries(manifest, implementations, observations, ideal_path),
        "relations": _report_relations(manifest, observations),
        "observations": observations,
        "negative_controls": negative_controls,
        "assurance_matrix": _assurance_matrix(observations, manifest),
        "summary": {
            "layers": 3,
            "execution_observations": len(observations),
            "consistent_observations": consistent,
            "violating_observations": len(observations) - consistent,
            "negative_controls_total": len(negative_controls),
            "negative_controls_fail_closed": fail_closed,
            "negative_controls_failed": len(negative_controls) - fail_closed,
            "full_domain_proof_claims_checked": full_domain_proof_claims_checked,
            "overpromotions_accepted": overpromotions_accepted,
            "unsupported_claims_accepted": unsupported_claims_accepted,
        },
        "reviewer_comprehension": {
            "status": "applied",
            "rubric": _display_path(rubric_path),
            "rubric_sha256": _sha256_file(rubric_path),
            "dimensions": [
                {
                    "id": dimension["id"],
                    "question": dimension["question"],
                    "scenario_answer": rubric_answers.get(
                        dimension["id"], "not applicable to the v1 bounded square-root slice"
                    ),
                }
                for dimension in rubric["dimensions"]
            ],
        },
        "semantic_gap_control_connection": semantic_connection,
    }
    payload = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        atomic_replace_bytes(output_path, payload.encode("utf-8"))
    except (OSError, OverwriteConflict, SymlinkTargetRefused) as exc:
        raise ThreeLayerInputError(f"cannot write report {output_path}: {exc}") from exc
    return report


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = evaluate_three_layer_slice(
            Path(args.fixture),
            Path(args.output),
            Path(args.rubric),
            Path(args.semantic_controls),
        )
    except ThreeLayerInputError as exc:
        print(f"three-layer specification scenario failed: {exc}", file=sys.stderr)
        return 1
    summary = report["summary"]
    print(
        "three-layer specification scenario: "
        f"{summary['consistent_observations']}/{summary['execution_observations']} observations consistent; "
        f"{summary['negative_controls_fail_closed']}/{summary['negative_controls_total']} negative controls fail-closed"
    )
    success = (
        summary["violating_observations"] == 0
        and summary["negative_controls_failed"] == 0
        and summary["overpromotions_accepted"] == 0
        and summary["unsupported_claims_accepted"] == 0
    )
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
