"""Scenario-scoped evidence snapshots; not an application safety grade."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

from evidence_containment import read_source_problem

SCHEMA = "mumei-demo.scenario-evidence/v1"
GRADES = ("G0", "G1", "G2", "G3", "G4", "G5")
SUCCESS = {"PASS", "REJECTED", "CERTIFIED"}
PREMISE_SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "environment-premise-ledger.schema.json"
EXTERNAL_CHECK_SCHEMA = "mumei.external-check-claim/v1"
EXTERNAL_CHECK_DIMENSIONS = ("artifact", "toolchain", "options", "profile")
EXTERNAL_CHECK_CLAIM_LIMIT = 64 * 1024
EXTERNAL_CHECK_INPUT_LIMIT = 32 * 1024 * 1024


class EvidenceError(ValueError):
    pass


def _object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError("duplicate JSON key")
        result[key] = value
    return result


def _reject_nonfinite(_value: str) -> None:
    raise EvidenceError("non-finite JSON constant")


def _json(path: Path, *, strict_numbers: bool = False) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError, RecursionError):
        raise EvidenceError("missing or invalid JSON artifact") from None
    return _json_object(raw, strict_numbers=strict_numbers)


def _json_object(raw: str | bytes, *, strict_numbers: bool) -> dict:
    try:
        value = json.loads(
            raw.decode("utf-8") if isinstance(raw, bytes) else raw,
            object_pairs_hook=_object,
            parse_constant=_reject_nonfinite if strict_numbers else None,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise EvidenceError("missing or invalid JSON artifact") from None
    if not isinstance(value, dict):
        raise EvidenceError("artifact must contain an object")
    return value


def _artifact_name(name: object) -> Path:
    if not isinstance(name, str) or not name or "\x00" in name:
        raise EvidenceError("artifact path must be relative to the report directory")
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise EvidenceError("artifact path must be relative to the report directory")
    return path


def _path(root: Path, name: str) -> Path:
    path = root.resolve() / _artifact_name(name)
    try:
        if not path.resolve().is_relative_to(root.resolve()):
            raise EvidenceError("artifact path escapes the report directory")
    except (OSError, ValueError, RuntimeError):
        raise EvidenceError("invalid artifact path") from None
    return path


def _relative(root: Path, name: str) -> str:
    try:
        return Path(name).resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, TypeError):
        raise EvidenceError("source must be inside the report directory") from None


def _digest(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        raise EvidenceError("missing or unreadable artifact") from None


def _strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def _unique(rows: list[dict], key: str) -> dict:
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get(key), str) or not row[key]:
            raise EvidenceError(f"missing {key} identifier")
        if row[key] in result:
            raise EvidenceError(f"duplicate {key} identifier: {row[key]}")
        result[row[key]] = row
    return result


def resolve_environment_premises(scenario: dict, scenario_dir: Path) -> list[dict]:
    """Resolve declared premises without changing their recorded confirmation state."""
    if "environment_premise_ids" not in scenario:
        return []
    refs = scenario["environment_premise_ids"]
    if not _strings(refs) or any(not ref.strip() for ref in refs):
        raise EvidenceError("environment_premise_ids must be a list of nonempty identifiers")
    if len(set(refs)) != len(refs):
        raise EvidenceError("duplicate environment premise reference")

    # Only the opt-in contract check needs JSON Schema; report readers do not.
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        raise EvidenceError(
            "checking the ledger requires jsonschema; install it with python3 -m pip install 'jsonschema>=4.18,<5'"
        ) from None

    ledger = _json(_path(scenario_dir, "environment-premise-ledger.json"), strict_numbers=True)
    error = next(Draft202012Validator(_json(PREMISE_SCHEMA_PATH)).iter_errors(ledger), None)
    if error is not None:
        raise EvidenceError(f"{error.json_path}: invalid environment premise ledger ({error.validator})")
    try:
        premises = _unique(ledger["premises"], "id")
    except EvidenceError:
        raise EvidenceError("duplicate environment premise ID") from None
    for index, ref in enumerate(refs):
        if ref not in premises:
            raise EvidenceError(f"environment_premise_ids[{index}]: unknown premise ID")
    return [premises[ref] for ref in refs]


def external_check_paths(config: object) -> tuple[Path, dict[str, Path]]:
    if not isinstance(config, dict) or config.keys() != {"claim", "current_inputs"}:
        raise EvidenceError("external check requires a claim and independent current_inputs")
    inputs = config["current_inputs"]
    if not isinstance(inputs, dict) or inputs.keys() != set(EXTERNAL_CHECK_DIMENSIONS):
        raise EvidenceError("external check requires artifact, toolchain, options and profile inputs")
    return _artifact_name(config["claim"]), {
        dimension: _artifact_name(inputs[dimension]) for dimension in EXTERNAL_CHECK_DIMENSIONS
    }


def external_claim_artifacts(config: object, root: Path, artifacts: Iterable[str]) -> set[str]:
    """Exclude the historical claim from raw artifact previews, not inventories."""
    if not isinstance(config, dict):
        return set()
    try:
        claim = _artifact_name(config.get("claim"))
    except EvidenceError:
        return set()

    excluded = set()
    for artifact in artifacts:
        try:
            name = _artifact_name(artifact)
            if name == claim or (root / name).samefile(root / claim):
                excluded.add(artifact)
        except (OSError, ValueError):
            continue
    return excluded


def _read_external_check_file(path: Path, limit: int) -> bytes:
    if read_source_problem(path) is not None:
        raise EvidenceError("missing or unreadable external check file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise EvidenceError("external check file exceeds the size limit")
    return raw


def _external_digest_fields(fields: object, keys: set[str]) -> bool:
    return isinstance(fields, dict) and fields.keys() == keys and all(
        isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in fields.values()
    )


def project_external_check(config: object, root: Path) -> dict:
    """Project a historical claim without rechecking or admitting evidence."""
    try:
        claim_path, inputs = external_check_paths(config)
        root = root.resolve()
        claim_path = root / claim_path
        claim = _json_object(
            _read_external_check_file(claim_path, EXTERNAL_CHECK_CLAIM_LIMIT), strict_numbers=True,
        )
        if (
            claim.keys() != {"schema", "check", "freshness_key", "provenance", "reported_outcome"}
            or claim["schema"] != EXTERNAL_CHECK_SCHEMA
            or claim["check"] != "translator_acceptance"
            or claim["reported_outcome"] not in ("passed", "failed", "inconclusive")
            or not _external_digest_fields(claim["freshness_key"], {
                f"{dimension}_sha256" for dimension in EXTERNAL_CHECK_DIMENSIONS
            })
            or not _external_digest_fields(claim["provenance"], {"report_sha256"})
        ):
            raise EvidenceError("invalid external check claim")
        changed = []
        for dimension, relative_path in inputs.items():
            path = root / relative_path
            raw = _read_external_check_file(path, EXTERNAL_CHECK_INPUT_LIMIT)
            if path.samefile(claim_path):
                raise EvidenceError("external check input must be separate from the claim")
            if hashlib.sha256(raw).hexdigest() != claim["freshness_key"][f"{dimension}_sha256"]:
                changed.append(dimension)
    except (OSError, ValueError, RuntimeError):
        return {"status": "unavailable"}

    projection = {"check": claim["check"]}
    if changed:
        return {**projection, "status": "stale", "changed_dimensions": changed}
    return {**projection, "status": "freshness_only",
            "provenance": claim["provenance"], "reported_outcome": claim["reported_outcome"]}


def capture_identities(data: dict, root: Path) -> dict:
    """Bind only declared evidence files, without copying their contents."""
    config = data.get("evidence_requirements")
    if not isinstance(config, dict) or not _strings(config.get("artifacts", [])):
        return {}
    names = set(config.get("artifacts", []))
    for entry in data.get("claim_book", {}).get("entries", []):
        for name in (entry.get("file"), entry.get("cert")):
            if isinstance(name, str):
                names.add(name)
        if entry.get("source"):
            try:
                names.add(_relative(root, entry["source"]))
            except EvidenceError:
                pass
    for layer in data.get("layers", {}).values():
        for step in layer.get("steps", []):
            if step.get("output_file"):
                names.add(step["output_file"])
    identities = {}
    for name in sorted(names):
        try:
            identities[name] = _digest(_path(root, name))
        except EvidenceError:
            continue
    return identities


def _checked_path(data: dict, root: Path, name: str) -> Path:
    path = _path(root, name)
    if data.get("evidence_identities", {}).get(name) != _digest(path):
        raise EvidenceError(f"artifact identity is missing or changed: {name}")
    return path


def _claim_book(data: dict, root: Path, entry: dict, source: str) -> tuple[dict, dict]:
    if entry.get("status") != "ok":
        raise EvidenceError("Claim Book collection was not successful")
    if _relative(root, entry.get("source")) != source:
        raise EvidenceError("Claim Book source does not match the required source")
    source_path = _checked_path(data, root, source)
    certificate = _checked_path(data, root, entry.get("cert"))
    report = _checked_path(data, root, entry.get("file"))
    book = _json(report)
    cert = _json(certificate)
    if book.get("schema") != "mumei.claimbook/v1":
        raise EvidenceError("unsupported Claim Book schema")
    if cert.get("version") != "1.1":
        raise EvidenceError("unsupported certificate version")
    if book.get("certificate_integrity") != "match":
        raise EvidenceError("certificate integrity is not match")
    if book.get("input") != str(source_path) or book.get("certificate") != str(certificate):
        raise EvidenceError("Claim Book input or certificate identity does not match")
    claims = book.get("claims")
    if not isinstance(claims, list) or not claims:
        raise EvidenceError("Claim Book has no claims")
    indexed = _unique(claims, "atom")
    if not isinstance(book.get("generator"), dict) or not isinstance(book.get("trusted_base"), dict):
        raise EvidenceError("generator or trusted base is unavailable")
    for claim in claims:
        if (
            claim.get("effective_grade") not in GRADES
            or claim.get("freshness") not in {"fresh", "drifted", "uncertified"}
            or not isinstance(claim.get("effective_grade_complete"), bool)
            or not all(isinstance(claim.get(key), str) for key in ("requires", "ensures", "evidence_kind"))
            or not all(_strings(claim.get(key)) for key in ("dependencies", "unresolved_dependencies", "assumed_clauses"))
        ):
            raise EvidenceError("invalid claim evidence fields")
        discrimination = claim.get("discrimination")
        if discrimination is not None:
            keys = ("tested", "killed", "survived", "unanalyzable")
            if (not isinstance(discrimination, dict)
                or discrimination.get("status") not in {"discriminating", "weak", "inconclusive", "no_mutants", "not_checked"}
                or not all(type(discrimination.get(key)) is int and discrimination[key] >= 0 for key in keys)
                or discrimination["tested"] != sum(discrimination[key] for key in keys[1:])
                or not _strings(discrimination.get("surviving"))
                or len(discrimination["surviving"]) != discrimination["survived"]):
                raise EvidenceError("invalid discrimination evidence")
        observation = claim.get("observation")
        if observation is not None and (not isinstance(observation, dict)
            or observation.get("status") not in {"supported", "contradicted", "inconclusive", "not_observed"}
            or not all(type(observation.get(key)) is int and observation[key] >= 0 for key in ("supporting", "contradicting", "neutral"))):
            raise EvidenceError("invalid observation evidence")
    summary = book.get("summary", {})
    if type(summary.get("total")) is not int or summary["total"] != len(claims):
        raise EvidenceError("Claim Book claim count does not match")
    for field, key, values in (("by_effective_grade", "effective_grade", GRADES), ("by_freshness", "freshness", ("fresh", "drifted", "uncertified"))):
        counts = summary.get(field, {})
        if not isinstance(counts, dict) or any(type(counts.get(value)) is not int or counts[value] != sum(claim[key] == value for claim in claims) for value in values):
            raise EvidenceError("Claim Book summary does not match its claims")
    return book, indexed


def _coverage(claims: dict, atom: str) -> dict:
    pending, visited, missing, incomplete = [atom], set(), set(), set()
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        visited.add(name)
        claim = claims.get(name)
        if claim is None:
            missing.add(name)
            continue
        if not claim["effective_grade_complete"]:
            incomplete.add(name)
        missing.update(claim["unresolved_dependencies"])
        pending.extend(claim["dependencies"])
    direct = set(claims[atom]["unresolved_dependencies"]) | (set(claims[atom]["dependencies"]) - claims.keys())
    return {
        "complete": not missing and not incomplete,
        "reachable": sorted(visited - missing),
        "unresolved_dependencies": sorted(missing),
        "direct_unresolved_dependencies": sorted(direct),
        "transitive_unresolved_dependencies": sorted(missing - direct),
        "incomplete_dependencies": sorted(incomplete - {atom}),
        "incomplete_claims": sorted(incomplete),
    }


def _independent_model(data: dict, root: Path, selector: dict, steps: dict) -> dict:
    if not isinstance(selector, dict) or set(selector) != {"step", "report", "required_theorems", "sources"}:
        raise EvidenceError("invalid independent model selector")
    if (not isinstance(selector["step"], str) or not selector["step"]
            or not _strings(selector["required_theorems"]) or not selector["required_theorems"]
            or len(set(selector["required_theorems"])) != len(selector["required_theorems"])
            or not _strings(selector["sources"]) or not selector["sources"]
            or len(set(selector["sources"])) != len(selector["sources"])):
        raise EvidenceError("independent model needs required theorems and source identities")
    step = steps.get(selector["step"], {})
    if (selector["step"] not in data["evidence_requirements"]["steps"]
            or step.get("status") not in {"PASS", "CERTIFIED"}):
        raise EvidenceError("required independent model step is not successful")
    report_path = _checked_path(data, root, selector["report"])
    report = _json(report_path)
    allowlist = {"propext", "Classical.choice", "Quot.sound"}
    if (report.get("schema") != "mumei-demo.independent-model/v1"
            or report.get("status") != "passed"
            or report.get("axiom_allowlist") != sorted(allowlist)):
        raise EvidenceError("independent model did not pass its kernel audit")
    inputs, theorems = report.get("inputs"), report.get("theorems")
    if not isinstance(inputs, dict) or set(inputs) != set(selector["sources"]):
        raise EvidenceError("independent model source set does not match")
    parent = Path(selector["report"]).parent
    for name, expected in inputs.items():
        if not isinstance(name, str) or Path(name).is_absolute() or ".." in Path(name).parts:
            raise EvidenceError("invalid independent model source path")
        source = _checked_path(data, root, (parent / name).as_posix())
        if expected != _digest(source):
            raise EvidenceError("independent model source identity does not match")
    if (not isinstance(theorems, dict) or not theorems
            or not set(selector["required_theorems"]) <= set(theorems)):
        raise EvidenceError("independent model required theorems are missing")
    axioms = set()
    for theorem, result in theorems.items():
        if (not theorem or not isinstance(result, dict) or result.get("status") != "passed"
                or result.get("disallowed") != [] or not isinstance(result.get("axioms"), list)
                or not all(isinstance(a, str) and a in allowlist for a in result["axioms"])):
            raise EvidenceError("independent model has a rejected theorem")
        axioms.update(result["axioms"])
    return {"step": selector["step"], "report": selector["report"], "status": "satisfied",
            "theorem_count": len(theorems), "kernel_axioms": sorted(axioms),
            "source_identities": inputs, "required_theorems": selector["required_theorems"],
            "scope": "Independent model only; not Python correspondence or an application grade."}


def aggregate_evidence(data: dict, root: Path) -> dict:
    identities = data.get("evidence_identities", {})
    summary = {
        "schema": SCHEMA,
        "scenario": data.get("scenario"),
        "version": data.get("version"),
        "status": "incomplete",
        "claims": [],
        "execution_observations": [],
        "independent_models": [],
        "declared_assumptions": [],
        "reported_trusted_base": [],
        "unverified_connections": [],
        "out_of_scope": [],
        "issues": [],
        "identities": dict(sorted(identities.items())) if isinstance(identities, dict) and all(isinstance(key, str) and isinstance(value, str) for key, value in identities.items()) else {},
    }
    issues = summary["issues"]
    try:
        config = data.get("evidence_requirements")
        allowed = {"claims", "steps", "charter_steps", "artifacts", "declared_assumptions", "unverified_connections", "out_of_scope", "independent_models"}
        if not isinstance(config, dict) or set(config) - allowed:
            raise EvidenceError("invalid evidence requirements")
        stages = config.get("steps")
        if not isinstance(config.get("claims"), list) or not config["claims"] or not isinstance(stages, dict) or not stages or not all(isinstance(key, str) and key and isinstance(value, str) and value for key, value in stages.items()):
            raise EvidenceError("non-empty required claims and steps must be declared")
        if not isinstance(identities, dict) or not all(isinstance(key, str) and isinstance(value, str) for key, value in identities.items()):
            raise EvidenceError("invalid artifact identities")
        if not _strings(config.get("charter_steps", [])) or not set(config.get("charter_steps", [])) <= set(config["steps"]):
            raise EvidenceError("Charter steps must reference required steps")
        summary["requirements_sha256"] = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if not _strings(config.get("artifacts", [])):
            raise EvidenceError("artifacts must be relative path strings")
        for name in sorted(config.get("artifacts", [])):
            try:
                _checked_path(data, root, name)
            except EvidenceError as error:
                issues.append(str(error))
        for key in ("declared_assumptions", "unverified_connections", "out_of_scope"):
            if not _strings(config.get(key, [])):
                raise EvidenceError(f"{key} must be an array of descriptions")
            summary[key] = list(config.get(key, []))
        steps = _unique([step for layer in data.get("layers", {}).values() for step in layer.get("steps", [])], "id")
        books = _unique(data.get("claim_book", {}).get("entries", []), "step")
        charter = _unique(data.get("charter_gate", {}).get("entries", []), "step")
        for step_id in sorted(set(config["steps"])):
            step = steps.get(step_id, {})
            observation = {"step": step_id, "stage": step.get("harness_stage"), "status": step.get("status", "unavailable")}
            summary["execution_observations"].append(observation)
            if step.get("harness_stage") != stages[step_id]:
                issues.append(f"required harness stage does not match: {step_id}")
            if step.get("status") not in SUCCESS:
                issues.append(f"required step is not successful: {step_id}")
                continue
            try:
                _checked_path(data, root, step.get("output_file"))
            except EvidenceError as error:
                issues.append(f"{step_id}: {error}")
            if step_id in config.get("charter_steps", []):
                gate = charter.get(step_id, {})
                observation["charter"] = {key: gate.get(key) for key in ("gate_status", "lock_status", "atoms")}
                expected = "fail" if step.get("expect_failure") else "pass"
                if gate.get("status") != "ok" or gate.get("gate_status") != expected:
                    issues.append(f"required Charter result does not match: {step_id}")
                if not isinstance(gate.get("atoms"), list) or not gate["atoms"]:
                    issues.append(f"required Charter atoms are unavailable: {step_id}")
                else:
                    _unique(gate["atoms"], "name")
        models = config.get("independent_models", [])
        if not isinstance(models, list):
            raise EvidenceError("independent models must be an array")
        _unique(models, "step")
        for selector in models:
            try:
                summary["independent_models"].append(_independent_model(data, root, selector, steps))
            except EvidenceError as error:
                issues.append(str(error))
        seen = set()
        for requirement in config["claims"]:
            try:
                if not isinstance(requirement, dict) or set(requirement) - {"step", "source", "atom", "minimum_grade", "require_complete", "require_discriminating", "evidence_kind", "dependency_kinds", "content_hash", "proof_hash"}:
                    raise EvidenceError("invalid required claim selector")
                if not all(isinstance(requirement.get(key), str) and requirement[key] for key in ("step", "source", "atom")):
                    raise EvidenceError("required claim needs exact step, source, and atom")
                step_id, source, name = (requirement[key] for key in ("step", "source", "atom"))
                selector = (step_id, source, name)
                if selector in seen:
                    raise EvidenceError("duplicate required claim selector")
                seen.add(selector)
                if step_id not in config["steps"] or steps.get(step_id, {}).get("status") != "PASS":
                    raise EvidenceError("required claim step is missing or not PASS")
                minimum = requirement.get("minimum_grade")
                if minimum not in GRADES or not all(isinstance(requirement.get(key, False), bool) for key in ("require_complete", "require_discriminating")):
                    raise EvidenceError("invalid claim gate requirements")
                required_kind = requirement.get("evidence_kind")
                if "evidence_kind" in requirement and not (
                    isinstance(required_kind, str) and required_kind
                ):
                    raise EvidenceError("invalid claim evidence kind requirement")
                dependency_kinds = requirement.get("dependency_kinds")
                if "dependency_kinds" in requirement and not (
                    isinstance(dependency_kinds, dict)
                    and all(
                        isinstance(claim_name, str) and claim_name
                        for claim_name in dependency_kinds
                    )
                    and all(
                        isinstance(kind, str) and kind
                        for kind in dependency_kinds.values()
                    )
                ):
                    raise EvidenceError("invalid claim dependency kind requirement")
                pinned_hashes = {
                    key: requirement.get(key) for key in ("content_hash", "proof_hash")
                }
                if any(
                    key in requirement
                    and not (isinstance(requirement[key], str) and requirement[key])
                    for key in pinned_hashes
                ):
                    raise EvidenceError("invalid claim evidence hash requirement")
                if requirement.get("require_complete", True) is not True:
                    raise EvidenceError("dependency completeness cannot be disabled for required claims")
                book, claims = _claim_book(data, root, books.get(step_id, {}), source)
                if name not in claims:
                    raise EvidenceError("required fully qualified claim was not found")
                claim = claims[name]
                coverage = _coverage(claims, name)
                problems = []
                if required_kind is not None and any(
                    claims[dependency]["evidence_kind"] != required_kind
                    for dependency in coverage["reachable"]
                ):
                    problems.append("evidence kind does not match the requirement")
                if dependency_kinds:
                    if any(
                        dependency not in coverage["reachable"]
                        for dependency in dependency_kinds
                    ):
                        problems.append(
                            "dependency kind requirement names a claim outside the dependency coverage"
                        )
                    if any(
                        dependency in coverage["reachable"]
                        and claims[dependency]["evidence_kind"] != kind
                        for dependency, kind in dependency_kinds.items()
                    ) and "evidence kind does not match the requirement" not in problems:
                        problems.append("evidence kind does not match the requirement")
                if any(
                    claim.get(key) != value
                    for key, value in pinned_hashes.items()
                    if value is not None
                ):
                    problems.append(
                        "claim evidence does not match the pinned producer output"
                    )
                if any(claims[dependency]["freshness"] != "fresh" for dependency in coverage["reachable"]):
                    problems.append("claim or dependency evidence is not fresh")
                if GRADES.index(claim["effective_grade"]) < GRADES.index(minimum):
                    problems.append("effective grade is below the requirement")
                if any(GRADES.index(claims[dependency]["effective_grade"]) < GRADES.index(minimum) for dependency in coverage["reachable"] if dependency != name):
                    problems.append("dependency grade is below the requirement")
                if not coverage["complete"]:
                    problems.append("dependency coverage is incomplete")
                discrimination = claim.get("discrimination")
                if requirement.get("require_discriminating") and (not isinstance(discrimination, dict) or discrimination.get("status") != "discriminating" or discrimination["tested"] == 0 or discrimination["killed"] != discrimination["tested"]):
                    problems.append("discriminating controls are missing or insufficient")
                observation = claim.get("observation")
                if isinstance(observation, dict) and (observation.get("contradicting", 0) != 0 or observation.get("status") == "contradicted"):
                    problems.append("observations contradict the contract")
                summary["claims"].append({
                    "step": step_id, "source": source, "atom": name,
                    "status": "satisfied" if not problems else "incomplete",
                    "minimum_grade": minimum,
                    **{key: claim.get(key) for key in ("effective_grade", "evidence_kind", "freshness", "requires", "ensures", "content_hash", "proof_hash")},
                    "dependency_coverage": coverage,
                    "assumed_clauses": {dependency: claims[dependency]["assumed_clauses"] for dependency in coverage["reachable"] if claims[dependency]["assumed_clauses"]},
                    "discrimination": discrimination or {"status": "unavailable"},
                    "observation": observation or {"status": "unavailable"},
                    "generator": book.get("generator", {}),
                    "certificate": {"file": books[step_id]["cert"], "version": "1.1"},
                    "next_steps": "Inspect the existing Claim Book report for verifier recommendations.",
                    "certificate_integrity": book["certificate_integrity"],
                    "issues": problems,
                })
                summary["reported_trusted_base"].append({"step": step_id, "source": source, "trusted_base": book.get("trusted_base", {})})
                issues.extend(f"{source}::{name}: {problem}" for problem in problems)
            except EvidenceError as error:
                issues.append(str(error))
    except (EvidenceError, AttributeError, TypeError, KeyError) as error:
        issues.append(str(error) if isinstance(error, EvidenceError) else "invalid evidence structure")
    summary["claims"].sort(key=lambda row: (row["source"], row["atom"], row["step"]))
    summary["reported_trusted_base"].sort(key=lambda row: (row["source"], row["step"]))
    summary["issues"] = sorted(set(issues))
    if not summary["issues"]:
        summary["status"] = "satisfied"
    return summary


def load_result(path: Path) -> dict:
    data = _json(path)
    data.pop("external_check_freshness", None)
    if "external_check" in data:
        config = data["external_check"]
        payloads = data.get("artifact_payloads")
        if isinstance(payloads, dict):
            excluded = external_claim_artifacts(config, path.parent, payloads)
            excluded.update(
                artifact for artifact, payload in payloads.items()
                if isinstance(payload, dict) and payload.get("schema") == EXTERNAL_CHECK_SCHEMA
            )
            for artifact in excluded:
                payloads.pop(artifact)
        data["external_check_freshness"] = project_external_check(config, path.parent)
    if any(key in data for key in ("evidence_requirements", "evidence_identities", "evidence_summary")):
        data["evidence_summary"] = aggregate_evidence(data, path.parent)
        if data["evidence_summary"]["status"] != "satisfied":
            data["overall_status"] = "FAIL"
    return data


def render_evidence(data: dict) -> str:
    summary = data.get("evidence_summary")
    if not isinstance(summary, dict):
        return _render_external_check(data)
    def cell(value: object) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")
    lines = ["## Scenario Evidence", "", f"Required evidence: **{summary['status']}** (not an application safety grade).",
             f"Scenario: {cell(summary.get('scenario'))}; version: {cell(summary.get('version'))}; requirements SHA-256: {cell(summary.get('requirements_sha256', 'unavailable'))}", "",
             "| Source / claim | Evidence | Effective grade | Freshness | Dependency coverage | Controls | Observations |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for claim in summary["claims"]:
        lines.append("| " + " | ".join(cell(value) for value in (
            f"{claim['source']} :: {claim['atom']}", claim["evidence_kind"], claim["effective_grade"], claim["freshness"],
            "complete" if claim["dependency_coverage"]["complete"] else "incomplete",
            claim["discrimination"]["status"], claim["observation"]["status"],
        )) + " |")
    for claim in summary["claims"]:
        lines.extend(["", f"### {cell(claim['source'])} :: {cell(claim['atom'])}",
                      f"- Requires: {cell(claim['requires'])}", f"- Ensures: {cell(claim['ensures'])}",
                      f"- Dependency details: {cell(json.dumps(claim['dependency_coverage'], sort_keys=True))}",
                      f"- Controls: {cell(json.dumps(claim['discrimination'], sort_keys=True))}",
                      f"- Finite observations (not proof): {cell(json.dumps(claim['observation'], sort_keys=True))}",
                      f"- Assumed clauses: {cell(json.dumps(claim['assumed_clauses'], sort_keys=True))}",
                      f"- Generator: {cell(json.dumps(claim['generator'], sort_keys=True))}",
                      f"- Certificate: {cell(json.dumps(claim['certificate'], sort_keys=True))}; integrity: {cell(claim['certificate_integrity'])}",
                      f"- Content / proof hashes: {cell(claim['content_hash'])} / {cell(claim['proof_hash'])}"])
    if summary.get("independent_models"):
        lines.extend(["", "### Independent Lean model proofs (not implementation correspondence)"])
        for model in summary["independent_models"]:
            lines.append(f"- {cell(model['step'])}: {model['theorem_count']} audited theorems; "
                         f"kernel axioms: {cell(json.dumps(model['kernel_axioms']))}; report: {cell(model['report'])}")
            lines.append(f"  {cell(model['scope'])}")
    lines.extend(["", "### Execution observations (not formal proof)"])
    lines.extend(f"- {cell(row['step'])} / {cell(row['stage'])}: {cell(row['status'])}" + (f"; Charter: {cell(json.dumps(row['charter'], sort_keys=True))}" if "charter" in row else "") for row in summary["execution_observations"])
    for key, title in (("declared_assumptions", "Declared assumptions (not checked facts)"),
                       ("reported_trusted_base", "Trusted base reported by the verifier"),
                       ("unverified_connections", "Unverified connections"), ("out_of_scope", "Out of scope"),
                       ("issues", "Missing or conflicting evidence")):
        lines.extend(["", f"### {title}"])
        lines.extend(f"- {cell(json.dumps(item, sort_keys=True) if isinstance(item, dict) else item)}" for item in summary[key])
        if not summary[key]:
            lines.append("- None reported.")
    lines.extend(["", "### Artifact identities", "", "Hashes bind this local snapshot; they do not establish authenticity, semantic equivalence, or deployment safety."])
    lines.extend(f"- {cell(name)}: {digest}" for name, digest in summary["identities"].items())
    external = _render_external_check(data)
    if external:
        lines.extend(["", external])
    return "\n".join(lines)


def _render_external_check(data: dict) -> str:
    projection = data.get("external_check_freshness")
    if projection is None:
        return ""
    lines = ["## External Check Claim", "",
             "Freshness comparison only. The check was not rerun; this is not proof or a verdict."]
    status = projection["status"]
    if status == "freshness_only":
        lines.extend(["", "**freshness_only** — all four current inputs match the recorded key.",
                      f"- Previously reported outcome: {projection['reported_outcome']}",
                      f"- Recorded report SHA-256 (not verified here): {projection['provenance']['report_sha256']}"])
    elif status == "stale":
        lines.extend(["", "**stale** — the previous outcome is excluded.",
                      f"- Changed dimensions: {', '.join(projection['changed_dimensions'])}"])
    else:
        lines.extend(["", "**unavailable** — invalid or missing claim or current input; no outcome shown."])
    return "\n".join(lines)
