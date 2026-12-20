#!/usr/bin/env bash
set -euo pipefail

# Usage: ./scripts/run_scenario.sh <scenario_name> [--mumei-repo PATH] [--mumei-lean-repo PATH] [--mumei-agent-repo PATH] [--mumei-agent-python PATH] [--mumei-bin PATH]

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <scenario_name> [--mumei-repo PATH] [--mumei-lean-repo PATH] [--mumei-agent-repo PATH] [--mumei-agent-python PATH] [--mumei-bin PATH]" >&2
  exit 2
fi

SCENARIO_NAME="$1"
shift

python3 - "$ROOT_DIR" "$SCENARIO_NAME" "$@" <<'PY'
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import unicodedata
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path


def display_width(text: str) -> int:
    width = 0
    for char in text:
        if unicodedata.category(char) in {"Mn", "Me", "Cf"}:
            continue
        if unicodedata.east_asian_width(char) in {"W", "F"}:
            width += 2
        else:
            width += 1
    return width


def truncate_to_width(text: str, max_width: int) -> str:
    width = 0
    result: list[str] = []
    for char in text:
        if unicodedata.category(char) in {"Mn", "Me", "Cf"}:
            result.append(char)
            continue
        char_width = 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
        if width + char_width > max_width:
            break
        result.append(char)
        width += char_width
    return "".join(result)


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def parse_args(argv: list[str]) -> dict[str, str | None]:
    root = Path(argv[0]).resolve()
    scenario_name = argv[1]
    env = load_env(root / "repos.env")
    mumei_repo = env.get("MUMEI_REPO") or os.environ.get("MUMEI_REPO") or str((root / "../mumei").resolve())
    mumei_lean_repo = (
        env.get("MUMEI_LEAN_REPO")
        or os.environ.get("MUMEI_LEAN_REPO")
        or str((root / "../mumei-lean").resolve())
    )
    mumei_agent_repo = (
        env.get("MUMEI_AGENT_REPO")
        or os.environ.get("MUMEI_AGENT_REPO")
        or str((root / "../mumei-agent").resolve())
    )
    release_bin = Path(mumei_repo) / "target" / "release" / "mumei"
    debug_bin = Path(mumei_repo) / "target" / "debug" / "mumei"
    default_mumei_bin = str(release_bin if release_bin.exists() else debug_bin)
    values: dict[str, str | None] = {
        "root_dir": str(root),
        "scenario_name": scenario_name,
        "mumei_repo": mumei_repo,
        "mumei_lean_repo": mumei_lean_repo,
        "mumei_agent_repo": mumei_agent_repo,
        "mumei_agent_python": env.get("MUMEI_AGENT_PYTHON") or os.environ.get("MUMEI_AGENT_PYTHON"),
        "mumei_bin": env.get("MUMEI_BIN") or os.environ.get("MUMEI_BIN") or default_mumei_bin,
        "nl_requirements_file": (
            env.get("NL_REQUIREMENTS_FILE")
            or os.environ.get("NL_REQUIREMENTS_FILE")
            or "spec_text.md"
        ),
    }
    if not values["mumei_agent_python"]:
        agent_venv_python = Path(str(values["mumei_agent_repo"])) / ".venv" / "bin" / "python"
        values["mumei_agent_python"] = (
            str(agent_venv_python)
            if agent_venv_python.exists()
            else shutil.which("python") or sys.executable
        )

    args = argv[2:]
    i = 0
    while i < len(args):
        key = args[i]
        if key not in {
            "--mumei-repo",
            "--mumei-lean-repo",
            "--mumei-agent-repo",
            "--mumei-agent-python",
            "--mumei-bin",
        }:
            raise SystemExit(f"unknown argument: {key}")
        if i + 1 >= len(args):
            raise SystemExit(f"missing value for {key}")
        name = key[2:].replace("-", "_")
        if name == "mumei_agent_python":
            values[name] = str(Path(args[i + 1]).expanduser())
        else:
            values[name] = str(Path(args[i + 1]).expanduser().resolve())
        i += 2
    return values


def substitute(value: str, placeholders: dict[str, str]) -> str:
    result = value
    for key, replacement in placeholders.items():
        result = result.replace("{" + key + "}", replacement)
    return result


def substitute_object(value: object, placeholders: dict[str, str]) -> object:
    if isinstance(value, str):
        return substitute(value, placeholders)
    if isinstance(value, list):
        return [substitute_object(item, placeholders) for item in value]
    if isinstance(value, Mapping):
        return {
            str(key): substitute_object(item, placeholders)
            for key, item in value.items()
        }
    return value


def shell_placeholders(placeholders: dict[str, str]) -> dict[str, str]:
    return {key: shlex.quote(value) for key, value in placeholders.items()}


def expected_status(step: dict, exit_code: int) -> str:
    if exit_code != int(step.get("expected_exit", 0)):
        return "FAIL"
    if step.get("expect_failure"):
        return "REJECTED"
    return "PASS"


def display_status(layer: str, step: dict, status: str) -> str:
    if status != "PASS":
        return status
    if layer == "l3_lean" and "build" in step.get("id", ""):
        return "CERTIFIED"
    return status


def check_patterns(output: str, patterns: list[str]) -> tuple[bool, list[str]]:
    missing = [pattern for pattern in patterns if pattern not in output]
    return not missing, missing


def check_json_fields(stdout: str, step: dict) -> tuple[bool, list[str]]:
    """Structural assertions on a JSON stdout payload.

    `expected_json_contains` maps a top-level field to substrings that must
    appear in that field's own JSON encoding (so a diagnostic cannot pass by
    landing in an unrelated field such as `report`). `expected_json_empty`
    lists top-level fields that must be an empty list, dict, or null. Steps
    without either key are unchecked. A non-JSON stdout fails the check."""
    contains = step.get("expected_json_contains") or {}
    empty_fields = step.get("expected_json_empty") or []
    if not isinstance(contains, dict):
        return False, ["expected_json_contains must be an object mapping field to substrings"]
    if not isinstance(empty_fields, list):
        return False, ["expected_json_empty must be a list of field names"]
    if not contains and not empty_fields:
        return True, []
    try:
        payload = json.loads(stdout)
    except (json.JSONDecodeError, ValueError):
        return False, ["stdout is not valid JSON"]
    failures: list[str] = []
    for field, needles in contains.items():
        encoded = json.dumps(payload.get(field), ensure_ascii=False)
        for needle in needles:
            if needle not in encoded:
                failures.append(f"{field} missing {needle!r}")
    for field in empty_fields:
        value = payload.get(field)
        if value not in (None, [], {}):
            failures.append(f"{field} expected empty, got {json.dumps(value, ensure_ascii=False)[:120]}")
    return not failures, failures


def flatten_spec_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(flatten_spec_text(item) for item in value)
    if isinstance(value, Mapping):
        return " ".join(flatten_spec_text(item) for item in value.values())
    return ""


def fixture_spec_for_scenario(root: Path, scenario_name: str) -> dict | None:
    expected = root / "scenarios" / scenario_name / "expected" / "extracted_spec.json"
    if not expected.exists():
        return None
    return json.loads(expected.read_text(encoding="utf-8"))


def generated_code_from_spec(spec: dict) -> str:
    atoms = spec.get("atoms")
    if not isinstance(atoms, list):
        atoms = [spec]

    rendered_atoms = []
    for atom in atoms:
        if not isinstance(atom, Mapping):
            continue
        params = atom.get("inputs", atom.get("params", []))
        param_parts = []
        if isinstance(params, list):
            for item in params:
                if not isinstance(item, Mapping):
                    continue
                name = item.get("name")
                param_type = item.get("type")
                if isinstance(name, str) and isinstance(param_type, str):
                    param_parts.append(f"{name}: {param_type}")
        requires = str(atom.get("requires", "true"))
        ensures = str(atom.get("ensures", "true"))
        name = str(atom.get("name", "generated_atom"))
        return_type = str(atom.get("return_type", "i64"))
        spec_text = flatten_spec_text(atom).lower()
        if (
            "old(sender_balance) - amount" in spec_text
            or "result == sender_balance - amount" in spec_text
            or "result == from_balance - amount" in spec_text
        ):
            body_expr = "from_balance - amount" if "from_balance" in spec_text else "sender_balance - amount"
        elif "old(receiver_balance) + amount" in spec_text or "result == receiver_balance + amount" in spec_text:
            body_expr = "receiver_balance + amount"
        else:
            # No recognized body shape — fail loudly rather than emit a stub
            # (`return 0`) that could satisfy a weak `ensures` by accident.
            raise ValueError(
                f"fixture cannot synthesize a body for atom {name!r}: "
                "spec text matches no known pattern"
            )
        rendered_atoms.append(
            "\n".join([
                f"atom {name}({', '.join(param_parts)}) -> {return_type} {{",
                f"    requires: {requires};",
                f"    ensures: {ensures};",
                "    body: {",
                f"        {body_expr}",
                "    }",
                "}",
            ])
        )
    return "\n\n".join(rendered_atoms) + "\n"


def maybe_run_fixture_step(
    root: Path,
    scenario_name: str,
    step_id: str,
    output_dir: Path,
) -> tuple[int, str, str] | None:
    if os.environ.get("CI_FIXTURE_MODE") != "1":
        return None
    if scenario_name != "nl_to_verified":
        return None

    spec = fixture_spec_for_scenario(root, scenario_name)
    if spec is None:
        return None

    if step_id == "extract_spec":
        output = output_dir / "extracted_spec.json"
        output.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0, f"Extracted spec written to {output}\n", ""
    if step_id == "generate_code":
        output = output_dir / "generated.mm"
        try:
            code = generated_code_from_spec(spec)
        except ValueError as err:
            return 1, "", f"{err}\n"
        output.write_text(code, encoding="utf-8")
        return 0, f"Generated verified code written to {output}\n", ""
    return None


MAX_RESULT_LOG_CHARS = 64 * 1024


def clip_log(text: str) -> str:
    """Bound stdout/stderr stored in result.json; the full log file keeps everything."""
    if len(text) <= MAX_RESULT_LOG_CHARS:
        return text
    return text[:MAX_RESULT_LOG_CHARS] + "\n...[truncated]\n"


def proof_density(step_results: dict[str, dict]) -> dict[str, float | int]:
    counted = [
        step for step in step_results.values()
        if step["status"] in {"PASS", "REJECTED", "CERTIFIED", "FAIL"}
    ]
    total = len(counted)
    verified = sum(1 for step in counted if step["status"] in {"PASS", "REJECTED", "CERTIFIED"})
    percentage = round((verified / total) * 100, 1) if total else 0.0
    return {"verified": verified, "total": total, "percentage": percentage}


def artifact_payloads(output_dir: Path, artifacts: list[str]) -> dict[str, object]:
    payloads: dict[str, object] = {}
    for artifact in artifacts:
        path = output_dir / artifact
        if not path.exists() or not path.is_file():
            continue
        try:
            if path.suffix == ".json":
                payloads[artifact] = json.loads(path.read_text(encoding="utf-8"))
            elif path.suffix in {".mm", ".md", ".txt", ".log", ".jsonl"}:
                text = path.read_text(encoding="utf-8")
                payloads[artifact] = {
                    "type": "text",
                    "preview": text[:4000],
                    "truncated": len(text) > 4000,
                }
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
            payloads[artifact] = {"error": str(err)}
    return payloads


CLAIM_BOOK_GRADES = ("G0", "G1", "G2", "G3", "G4", "G5")
CLAIM_BOOK_FRESHNESS = ("fresh", "drifted", "uncertified")


def read_claim_book(path: Path) -> tuple[dict[str, object] | None, str | None]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        return None, f"claimbook.json is unreadable: {err}"
    if not isinstance(payload, Mapping):
        return None, "claimbook.json must contain an object"

    summary = payload.get("summary")
    if not isinstance(summary, Mapping):
        return None, "claimbook.json is missing an object summary"
    total = summary.get("total")
    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
        return None, "claimbook.json summary.total must be a non-negative integer"

    counts: dict[str, dict[str, int]] = {}
    for field, categories in (
        ("by_effective_grade", CLAIM_BOOK_GRADES),
        ("by_freshness", CLAIM_BOOK_FRESHNESS),
    ):
        raw_counts = summary.get(field)
        if not isinstance(raw_counts, Mapping):
            return None, f"claimbook.json summary.{field} must be an object"
        normalized: dict[str, int] = {}
        for category in categories:
            count = raw_counts.get(category, 0)
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                return None, f"claimbook.json summary.{field}.{category} must be a non-negative integer"
            normalized[category] = count
        counts[field] = normalized

    integrity = payload.get("certificate_integrity")
    if not isinstance(integrity, str):
        return None, "claimbook.json certificate_integrity must be a string"
    claims = payload.get("claims")
    if not isinstance(claims, list) or len(claims) != total:
        return None, "claimbook.json claims must be a list matching summary.total"

    incomplete = 0
    lowest_grade: str | None = None
    for claim in claims:
        if not isinstance(claim, Mapping):
            return None, "claimbook.json claims must contain objects"
        grade = claim.get("effective_grade")
        complete = claim.get("effective_grade_complete")
        if grade not in CLAIM_BOOK_GRADES or not isinstance(complete, bool):
            return None, "claimbook.json claims must include a valid effective_grade and effective_grade_complete"
        if not complete:
            incomplete += 1
        if lowest_grade is None or CLAIM_BOOK_GRADES.index(grade) < CLAIM_BOOK_GRADES.index(lowest_grade):
            lowest_grade = grade

    return {
        "total": total,
        "by_effective_grade": counts["by_effective_grade"],
        "by_freshness": counts["by_freshness"],
        "certificate_integrity": integrity,
        "incomplete": incomplete,
        "lowest_effective_grade": lowest_grade,
    }, None


def claim_book_totals(entries: list[dict[str, object]]) -> dict[str, object]:
    totals: dict[str, object] = {
        "total": 0,
        "by_effective_grade": {grade: 0 for grade in CLAIM_BOOK_GRADES},
        "by_freshness": {freshness: 0 for freshness in CLAIM_BOOK_FRESHNESS},
        "incomplete": 0,
        "lowest_effective_grade": None,
    }
    for entry in entries:
        if entry.get("status") != "ok":
            continue
        totals["total"] += int(entry.get("total", 0))
        totals["incomplete"] += int(entry.get("incomplete", 0))
        grade_counts = entry.get("by_effective_grade", {})
        freshness_counts = entry.get("by_freshness", {})
        for grade in CLAIM_BOOK_GRADES:
            totals["by_effective_grade"][grade] += int(grade_counts.get(grade, 0))
        for freshness in CLAIM_BOOK_FRESHNESS:
            totals["by_freshness"][freshness] += int(freshness_counts.get(freshness, 0))
        grade = entry.get("lowest_effective_grade")
        lowest = totals["lowest_effective_grade"]
        if grade is not None and (
            lowest is None
            or CLAIM_BOOK_GRADES.index(grade) < CLAIM_BOOK_GRADES.index(lowest)
        ):
            totals["lowest_effective_grade"] = grade
    return totals


CHARTER_REPORT_SCHEMA = "mumei.charter-report/v1"


def parse_charter_gate_entry(
    step_id: str,
    step_status: str,
    stdout: str,
) -> dict[str, object]:
    entry: dict[str, object] = {
        "step": step_id,
        "status": "unavailable",
        "gate_status": None,
        "lock_status": None,
        "atoms": [],
    }
    if step_status in {"SKIPPED", "FAIL", "FAILED"}:
        entry.update({
            "status": "skipped",
            "detail": f"Step status was {step_status}",
        })
        return entry

    try:
        report = json.loads(stdout)
    except json.JSONDecodeError:
        start = stdout.find("{")
        end = stdout.rfind("}")
        if start < 0 or end <= start:
            entry["detail"] = "step stdout does not contain a JSON object"
            return entry
        try:
            report = json.loads(stdout[start:end + 1])
        except json.JSONDecodeError as error:
            entry["detail"] = f"charter report JSON is invalid: {error}"
            return entry

    if not isinstance(report, Mapping):
        entry["detail"] = "charter report must be a JSON object"
        return entry
    if report.get("schema") != CHARTER_REPORT_SCHEMA:
        entry["detail"] = f"unsupported charter report schema: {report.get('schema')!r}"
        return entry

    gate_status = report.get("status")
    lock = report.get("lock")
    atoms = report.get("atoms")
    if not isinstance(gate_status, str) or gate_status not in {"pass", "fail"}:
        entry["detail"] = "charter report status must be 'pass' or 'fail'"
        return entry
    if not isinstance(lock, Mapping) or not isinstance(lock.get("status"), str):
        entry["detail"] = "charter report lock status is missing"
        return entry
    if not isinstance(atoms, list):
        entry["detail"] = "charter report atoms must be an array"
        return entry

    normalized_atoms: list[dict[str, object]] = []
    for atom in atoms:
        if not isinstance(atom, Mapping):
            entry["detail"] = "charter report atoms must contain objects"
            return entry
        name = atom.get("name")
        charter = atom.get("charter")
        status = atom.get("status")
        if not all(isinstance(value, str) for value in (name, charter, status)):
            entry["detail"] = "charter report atoms require name, charter, and status strings"
            return entry
        normalized: dict[str, object] = {
            "name": name,
            "charter": charter,
            "status": status,
        }
        grade = atom.get("effective_grade")
        if isinstance(grade, str):
            normalized["effective_grade"] = grade
        normalized_atoms.append(normalized)

    entry.update({
        "status": "ok",
        "gate_status": gate_status,
        "lock_status": lock["status"],
        "atoms": normalized_atoms,
    })
    return entry


def charter_gate_totals(entries: list[dict[str, object]]) -> dict[str, object]:
    checks = 0
    passed = 0
    by_atom_status: dict[str, int] = {}
    for entry in entries:
        if entry.get("status") != "ok":
            continue
        checks += 1
        if entry.get("gate_status") == "pass":
            passed += 1
        atoms = entry.get("atoms", [])
        if not isinstance(atoms, list):
            continue
        for atom in atoms:
            if not isinstance(atom, Mapping):
                continue
            status = atom.get("status")
            if isinstance(status, str):
                by_atom_status[status] = by_atom_status.get(status, 0) + 1
    return {
        "checks": checks,
        "passed": passed,
        "failed": checks - passed,
        "by_atom_status": dict(sorted(by_atom_status.items())),
    }


CONTROLS_REPORT_SCHEMA = "mumei.controls-report/v1"
CONTROLS_ATOM_STATUSES = {
    "discriminating",
    "weak",
    "inconclusive",
    "no_mutants",
    "not_checked",
}


def parse_negative_controls_entry(
    step_id: str,
    step_status: str,
    stdout: str,
) -> dict[str, object]:
    entry: dict[str, object] = {
        "step": step_id,
        "status": "unavailable",
        "atoms": [],
    }
    if step_status == "SKIPPED":
        entry.update({
            "status": "skipped",
            "detail": f"Step status was {step_status}",
        })
        return entry

    try:
        report = json.loads(stdout)
    except json.JSONDecodeError as error:
        entry["detail"] = f"controls report JSON is invalid: {error}"
        return entry

    if not isinstance(report, Mapping):
        entry["detail"] = "controls report must be a JSON object"
        return entry
    if report.get("schema") != CONTROLS_REPORT_SCHEMA:
        entry["detail"] = f"unsupported controls report schema: {report.get('schema')!r}"
        return entry
    report_status = report.get("status")
    if not isinstance(report_status, str) or report_status not in {"pass", "fail"}:
        entry["detail"] = "controls report status must be 'pass' or 'fail'"
        return entry

    atoms = report.get("atoms")
    if not isinstance(atoms, list) or not atoms:
        entry["detail"] = "controls report atoms must be a non-empty array"
        return entry

    normalized_atoms: list[dict[str, object]] = []
    for atom in atoms:
        if not isinstance(atom, Mapping):
            entry["detail"] = "controls report atoms must contain objects"
            return entry
        name = atom.get("name")
        status = atom.get("status")
        counts = {
            key: atom.get(key)
            for key in ("tested", "killed", "survived", "unanalyzable")
        }
        if not isinstance(name, str) or not name:
            entry["detail"] = "controls report atom name must be a non-empty string"
            return entry
        if not isinstance(status, str) or status not in CONTROLS_ATOM_STATUSES:
            entry["detail"] = "controls report atom status is missing or invalid"
            return entry
        if any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0
            for value in counts.values()
        ):
            entry["detail"] = "controls report atom counts must be non-negative integers"
            return entry
        if counts["tested"] != (
            counts["killed"] + counts["survived"] + counts["unanalyzable"]
        ):
            entry["detail"] = "controls report atom counts are inconsistent"
            return entry

        mutants = atom.get("mutants")
        if not isinstance(mutants, list):
            entry["detail"] = "controls report atom mutants must be an array"
            return entry
        surviving: list[str] = []
        for mutant in mutants:
            if not isinstance(mutant, Mapping):
                entry["detail"] = "controls report mutants must contain objects"
                return entry
            mutant_id = mutant.get("id")
            outcome = mutant.get("outcome")
            if not isinstance(mutant_id, str) or not isinstance(outcome, str):
                entry["detail"] = "controls report mutants require id and outcome strings"
                return entry
            if outcome == "survived":
                surviving.append(mutant_id)
        if len(surviving) != counts["survived"]:
            entry["detail"] = "controls report surviving mutant ids do not match the survived count"
            return entry

        normalized_atoms.append({
            "name": name,
            "status": status,
            **counts,
            "surviving": surviving,
        })

    statuses = [atom["status"] for atom in normalized_atoms]
    if "weak" in statuses:
        step_status = "weak"
    elif "inconclusive" in statuses:
        step_status = "inconclusive"
    elif "not_checked" in statuses:
        step_status = "not_checked"
    elif "discriminating" in statuses:
        step_status = "discriminating"
    else:
        step_status = "no_mutants"
    entry.update({
        "status": step_status,
        "atoms": normalized_atoms,
    })
    return entry


def negative_controls_totals(entries: list[dict[str, object]]) -> dict[str, object]:
    by_step_status: dict[str, int] = {}
    by_atom_status: dict[str, int] = {}
    atom_count = 0
    surviving_mutants = 0
    for entry in entries:
        status = entry.get("status")
        if isinstance(status, str):
            by_step_status[status] = by_step_status.get(status, 0) + 1
        atoms = entry.get("atoms", [])
        if not isinstance(atoms, list):
            continue
        for atom in atoms:
            if not isinstance(atom, Mapping):
                continue
            atom_count += 1
            atom_status = atom.get("status")
            if isinstance(atom_status, str):
                by_atom_status[atom_status] = by_atom_status.get(atom_status, 0) + 1
            surviving = atom.get("surviving", [])
            if isinstance(surviving, list):
                surviving_mutants += len(surviving)
    return {
        "steps": len(entries),
        "by_step_status": dict(sorted(by_step_status.items())),
        "atoms": atom_count,
        "by_atom_status": dict(sorted(by_atom_status.items())),
        "surviving_mutants": surviving_mutants,
    }


TEST_OBSERVATION_REPORT_SCHEMA = "mumei.observation-check/v1"
TEST_OBSERVATION_VERDICTS = (
    "consistent",
    "contradicts_ensures",
    "inconclusive",
    "not_checked",
    "outside_requires",
    "rejection_explained",
    "requires_admits_rejected",
)
TEST_OBSERVATION_CONTRADICTIONS = {
    "contradicts_ensures",
    "requires_admits_rejected",
}


def _test_observation_result_matches(
    result: Mapping,
    expected: Mapping,
) -> bool:
    for key in ("target", "test", "verdict"):
        if result.get(key) != expected.get(key):
            return False
    file_suffix = expected.get("file_suffix")
    if isinstance(file_suffix, str):
        file_name = result.get("file")
        if not isinstance(file_name, str) or not file_name.endswith(file_suffix):
            return False
    return True


def parse_test_observations_entry(
    step_id: str,
    step_status: str,
    report_path: Path | None,
    config: Mapping,
) -> dict[str, object]:
    entry: dict[str, object] = {
        "step": step_id,
        "status": "unavailable",
        "verdict_totals": {},
        "contradictions": [],
    }
    if step_status == "SKIPPED":
        entry.update({
            "status": "skipped",
            "detail": f"Step status was {step_status}",
        })
        return entry
    if report_path is None:
        entry["detail"] = "test observations report path is missing"
        return entry

    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except OSError as error:
        entry["detail"] = f"cannot read test observations report: {error}"
        return entry
    except json.JSONDecodeError as error:
        entry["detail"] = f"test observations report JSON is invalid: {error}"
        return entry

    if not isinstance(report, Mapping):
        entry["detail"] = "test observations report must be a JSON object"
        return entry
    if report.get("schema") != TEST_OBSERVATION_REPORT_SCHEMA:
        entry["detail"] = (
            "unsupported test observations report schema: "
            f"{report.get('schema')!r}"
        )
        return entry
    results = report.get("results")
    if not isinstance(results, list):
        entry["detail"] = "test observations report results must be an array"
        return entry

    normalized_results: list[Mapping] = []
    verdict_totals = {verdict: 0 for verdict in TEST_OBSERVATION_VERDICTS}
    contradictions: list[dict[str, object]] = []
    for result in results:
        if not isinstance(result, Mapping):
            entry["detail"] = "test observations report results must contain objects"
            return entry
        verdict = result.get("verdict")
        if not isinstance(verdict, str) or not verdict:
            entry["detail"] = "test observations report result verdict must be a string"
            return entry
        if verdict not in TEST_OBSERVATION_VERDICTS:
            entry["detail"] = f"unknown test observation verdict '{verdict}'"
            return entry
        normalized_results.append(result)
        verdict_totals[verdict] = verdict_totals.get(verdict, 0) + 1
        if verdict in TEST_OBSERVATION_CONTRADICTIONS:
            line = result.get("line")
            contradictions.append({
                "target": result.get("target") if isinstance(result.get("target"), str) else "",
                "test": result.get("test") if isinstance(result.get("test"), str) else "",
                "file": result.get("file") if isinstance(result.get("file"), str) else "",
                "line": line if isinstance(line, int) and not isinstance(line, bool) else None,
                "verdict": verdict,
            })

    entry["verdict_totals"] = dict(sorted(verdict_totals.items()))
    entry["contradictions"] = contradictions
    failures: list[str] = []

    expected_results = config.get("expected_results", [])
    if not isinstance(expected_results, list):
        failures.append("expected_results must be an array")
    else:
        unmatched_results = list(normalized_results)
        for expected in expected_results:
            if not isinstance(expected, Mapping):
                failures.append("expected_results must contain objects")
                continue
            match_index = next(
                (
                    index
                    for index, result in enumerate(unmatched_results)
                    if _test_observation_result_matches(result, expected)
                ),
                None,
            )
            if match_index is None:
                failures.append(
                    "missing expected observation "
                    f"{expected.get('target', '?')}/{expected.get('test', '?')} "
                    f"with verdict {expected.get('verdict', '?')}"
                )
            else:
                unmatched_results.pop(match_index)

    forbidden_verdicts = config.get("forbidden_verdicts", [])
    if not isinstance(forbidden_verdicts, list) or not all(
        isinstance(verdict, str) for verdict in forbidden_verdicts
    ):
        failures.append("forbidden_verdicts must be an array of strings")
    else:
        for verdict in forbidden_verdicts:
            if verdict_totals.get(verdict, 0):
                failures.append(
                    f"forbidden verdict {verdict} occurred "
                    f"{verdict_totals[verdict]} time(s)"
                )

    expected_totals = config.get("expected_totals")
    if expected_totals is not None:
        if not isinstance(expected_totals, Mapping) or any(
            not isinstance(verdict, str)
            or not isinstance(count, int)
            or isinstance(count, bool)
            or count < 0
            for verdict, count in expected_totals.items()
        ):
            failures.append("expected_totals must map verdict strings to non-negative integers")
        else:
            mismatches = [
                f"{verdict}={verdict_totals.get(verdict, 0)} (expected {count})"
                for verdict, count in sorted(expected_totals.items())
                if verdict_totals.get(verdict, 0) != count
            ]
            unexpected = [
                f"{verdict}={count}"
                for verdict, count in sorted(verdict_totals.items())
                if count and verdict not in expected_totals
            ]
            if mismatches or unexpected:
                failures.append(
                    "verdict totals differ"
                    + (": " + ", ".join(mismatches + unexpected) if mismatches or unexpected else "")
                )

    if failures:
        entry.update({
            "status": "failed",
            "detail": "; ".join(failures),
        })
    else:
        entry["status"] = "ok"
    return entry


def test_observations_totals(entries: list[dict[str, object]]) -> dict[str, object]:
    by_step_status: dict[str, int] = {}
    verdict_totals: dict[str, int] = {}
    contradiction_count = 0
    for entry in entries:
        status = entry.get("status")
        if isinstance(status, str):
            by_step_status[status] = by_step_status.get(status, 0) + 1
        totals = entry.get("verdict_totals", {})
        if isinstance(totals, Mapping):
            for verdict, count in totals.items():
                if isinstance(verdict, str) and isinstance(count, int) and not isinstance(count, bool):
                    verdict_totals[verdict] = verdict_totals.get(verdict, 0) + count
        contradictions = entry.get("contradictions", [])
        if isinstance(contradictions, list):
            contradiction_count += len(contradictions)
    return {
        "steps": len(entries),
        "by_step_status": dict(sorted(by_step_status.items())),
        "verdicts": dict(sorted(verdict_totals.items())),
        "contradictions": contradiction_count,
    }


def run_claim_book_entry(
    step_id: str,
    step_status: str,
    config: object,
    placeholders: dict[str, str],
    output_dir: Path,
    mumei_bin: str,
    env: dict[str, str],
    cwd: str,
) -> dict[str, object]:
    values = config if isinstance(config, Mapping) else {}
    source_template = values.get("source")
    cert_value = values.get("cert")
    source = substitute(source_template, placeholders) if isinstance(source_template, str) else ""
    cert = cert_value if isinstance(cert_value, str) else ""
    entry: dict[str, object] = {
        "step": step_id,
        "status": "skipped",
        "source": source,
        "cert": cert,
        "file": None,
    }
    if step_status != "PASS":
        entry["detail"] = f"Step status was {step_status}"
        return entry
    if not source or not cert or "/" in cert or ".." in cert:
        entry.update({
            "status": "unavailable",
            "exit_code": None,
            "detail": "claim_book must declare a source and a certificate file name",
        })
        return entry

    claim_dir = output_dir / "claimbook" / step_id
    claim_dir.mkdir(parents=True, exist_ok=True)
    claim_file = claim_dir / "claimbook.json"
    try:
        claim_file.unlink(missing_ok=True)
    except OSError as err:
        entry.update({
            "status": "unavailable",
            "exit_code": None,
            "detail": f"Could not remove stale claimbook.json: {err}",
        })
        return entry
    command = [
        mumei_bin,
        "claims",
        source,
        "--cert",
        str(output_dir / cert),
        "--format",
        "json",
        "--out-dir",
        str(claim_dir),
    ]
    try:
        proc = subprocess.run(
            command,
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            check=False,
        )
    except OSError as err:
        entry.update({
            "status": "unavailable",
            "exit_code": None,
            "detail": f"Could not run mumei claims: {err}",
        })
        return entry

    entry["exit_code"] = proc.returncode
    if claim_file.is_file():
        entry["file"] = claim_file.relative_to(output_dir).as_posix()
    stderr_lines = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
    stderr_detail = stderr_lines[0] if stderr_lines else None
    if proc.returncode != 0:
        entry.update({
            "status": "unavailable",
            "detail": stderr_detail or f"mumei claims exited with code {proc.returncode}",
        })
        return entry
    if not claim_file.is_file():
        entry.update({
            "status": "unavailable",
            "detail": stderr_detail or "mumei claims did not write claimbook.json",
        })
        return entry

    claim_book, error = read_claim_book(claim_file)
    if claim_book is None:
        entry.update({
            "status": "unavailable",
            "detail": stderr_detail or error or "claimbook.json is invalid",
        })
        return entry
    entry.update({"status": "ok", **claim_book})
    return entry


def verification_evidence(layers: dict[str, dict]) -> list[dict[str, object]]:
    evidence = []
    for layer, payload in layers.items():
        for step in payload.get("steps", []):
            evidence.append({
                "layer": layer,
                "step": step.get("id"),
                "status": step.get("status"),
                "harness_stage": step.get("harness_stage"),
                "verifier_gate": step.get("verifier_gate"),
                "artifacts": step.get("artifacts", []),
                "log_file": step.get("output_file"),
                "exit_code": step.get("exit_code"),
                "expected_exit": step.get("expected_exit"),
            })
    return evidence


def intent_fidelity_summary(intent_fidelity: object) -> dict[str, object]:
    if not isinstance(intent_fidelity, Mapping):
        return {"status": "N/A", "criteria_passed": 0, "criteria_total": 0}
    criteria = intent_fidelity.get("success_criteria", [])
    criteria_total = len(criteria) if isinstance(criteria, list) else 0
    score = intent_fidelity.get("score", intent_fidelity.get("spec_traceability_score"))
    status = str(intent_fidelity.get("status", "TRACEABLE" if criteria_total else "N/A"))
    return {
        "status": status,
        "score": score,
        "criteria_passed": criteria_total,
        "criteria_total": criteria_total,
        "drift_risk": intent_fidelity.get("drift_risk"),
    }


def harness_contract_compliance(result: dict) -> dict[str, object]:
    contract = result.get("harness_contract")
    intent_fidelity = result.get("intent_fidelity")
    layers = result.get("layers", {})
    steps = [
        step
        for payload in layers.values()
        for step in payload.get("steps", [])
    ]
    checks = [
        {
            "name": "top-level harness_contract present",
            "passed": isinstance(contract, Mapping),
        },
        {
            "name": "policy declared",
            "passed": isinstance(contract, Mapping) and bool(contract.get("policy")),
        },
        {
            "name": "acceptance_path matches executed layers",
            "passed": (
                isinstance(contract, Mapping)
                and list(contract.get("acceptance_path", [])) == list(layers.keys())
            ),
        },
        {
            "name": "artifact_contracts declared",
            "passed": (
                isinstance(contract, Mapping)
                and isinstance(contract.get("artifact_contracts"), list)
                and bool(contract.get("artifact_contracts"))
            ),
        },
        {
            "name": "intent_fidelity declared",
            "passed": isinstance(intent_fidelity, Mapping)
            and bool(intent_fidelity.get("source_intent"))
            and bool(intent_fidelity.get("success_criteria")),
        },
        {
            "name": "all steps expose harness stage gates",
            "passed": bool(steps)
            and all(
                step.get("harness_stage")
                and "artifact_contract" in step
                and step.get("verifier_gate")
                for step in steps
            ),
        },
        {
            "name": "state file recorded",
            "passed": bool(result.get("harness_state_file")),
        },
        {
            "name": "verification evidence recorded",
            "passed": bool(result.get("verification_evidence")),
        },
    ]
    passed = sum(1 for check in checks if check["passed"])
    total = len(checks)
    return {
        "status": "COMPLIANT" if passed == total else "ATTENTION",
        "passed": passed,
        "total": total,
        "checks": checks,
    }


def main(argv: list[str]) -> int:
    values = parse_args(argv)
    root = Path(str(values["root_dir"]))
    scenario_name = str(values["scenario_name"])
    scenario_path = root / "scenarios" / scenario_name / "scenario.json"
    if not scenario_path.exists():
        raise SystemExit(f"scenario not found: {scenario_path}")

    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    timestamp = now.strftime("%Y%m%dT%H%M%SZ")
    iso_timestamp = now.isoformat().replace("+00:00", "Z")
    output_dir = root / "reports" / scenario_name / timestamp
    output_dir.mkdir(parents=True, exist_ok=True)

    placeholders = {
        "root_dir": str(root),
        "mumei_repo": str(values["mumei_repo"]),
        "mumei_lean_repo": str(values["mumei_lean_repo"]),
        "mumei_agent_repo": str(values["mumei_agent_repo"]),
        "mumei_agent_python": str(values["mumei_agent_python"]),
        "mumei_bin": str(values["mumei_bin"]),
        "nl_requirements_file": str(values["nl_requirements_file"]),
        "output_dir": str(output_dir),
    }
    command_placeholders = shell_placeholders(placeholders)
    step_env = {
        **os.environ.copy(),
        "MUMEI_REPO": placeholders["mumei_repo"],
        "MUMEI_LEAN_REPO": placeholders["mumei_lean_repo"],
        "MUMEI_AGENT_REPO": placeholders["mumei_agent_repo"],
        "MUMEI_AGENT_PYTHON": placeholders["mumei_agent_python"],
        "MUMEI_BIN": placeholders["mumei_bin"],
        "MUMEI_STD_PATH": os.environ.get(
            "MUMEI_STD_PATH",
            str(Path(placeholders["mumei_repo"]) / "std"),
        ),
    }

    box_width = 64

    inner_width = box_width - 2

    def story(line: str = "") -> None:
        truncated = truncate_to_width(line, inner_width)
        padding = inner_width - display_width(truncated)
        print("║" + truncated + " " * padding + "║")

    def story_icon(icon: str, text: str) -> None:
        story(f"  {icon} {text}")

    narrative = scenario.get("narrative", {})
    step_narratives = narrative.get("steps", {})

    def render_narrative_event(event: dict) -> bool:
        if not event:
            return False
        icon = event.get("icon")
        headline = event.get("headline")
        if icon and headline:
            story_icon(icon, headline)
        elif headline:
            story(f"  {headline}")
        for line in event.get("follow_up", []):
            story(line)
        return True

    def render_step_narrative(step_id: str, status: str) -> bool:
        step_events = step_narratives.get(step_id, {})
        event = (
            step_events.get(status.lower(), {})
            if isinstance(step_events, dict)
            else {}
        )
        if isinstance(event, dict) and event:
            return render_narrative_event(event)

        if step_id == "detect_bug" and status == "REJECTED":
            story_icon("❌", "BUG DETECTED!")
            story("  InvalidPreState: 'accept' requires 'PendingTransfer'")
            story("  but current state is 'Idle'")
            story()
            story("  Step 3: Verifying the correct implementation...")
            return True
        if step_id == "verify_correct" and status == "PASS":
            story_icon("✅", "All 5 atoms verified by Z3")
            story()
            story("  Step 4: Lean proves unreachability...")
            return True
        if step_id == "lean_build" and status == "CERTIFIED":
            story_icon("✅", "CERTIFIED: no_transfer_without_accept")
            return True
        return False

    print("╔" + "═" * (box_width - 2) + "╗")
    story(f"  Mumei Demo: {scenario['name']}")
    print("╠" + "═" * (box_width - 2) + "╣")
    story()
    intro_lines = narrative.get("intro", [
        "Step 1: LLM generates ownership transfer code...",
        "Step 2: mumei verifies the code...",
    ])
    for intro_line in intro_lines:
        story(f"  {intro_line}")
    story()
    print(f"Report directory: {output_dir}")

    results: dict[str, dict] = {}
    step_index: dict[str, dict] = {}
    artifacts: list[str] = []
    claim_book_entries: list[dict[str, object]] = []
    charter_gate_entries: list[dict[str, object]] = []
    negative_controls_entries: list[dict[str, object]] = []
    test_observations_entries: list[dict[str, object]] = []
    overall_status = "PASS"

    # depends_on resolves step ids globally — a duplicated id would make the
    # dependency lookup ambiguous, so reject the scenario up front.
    step_owner: dict[str, str] = {}
    for layer_name in scenario.get("layers", []):
        for step in scenario.get(layer_name, {}).get("steps", []):
            step_id_key = step.get("id")
            if step_id_key in step_owner:
                raise SystemExit(
                    f"{scenario_name}: duplicate step id {step_id_key!r} "
                    f"(layers {step_owner[step_id_key]!r} and {layer_name!r})"
                )
            step_owner[step_id_key] = layer_name

    for layer in scenario.get("layers", []):
        layer_def = scenario.get(layer)
        if not isinstance(layer_def, dict):
            # A declared layer with no definition must fail, not silently PASS.
            layer_steps = [{
                "id": "__missing_layer__",
                "name": f"missing layer `{layer}`",
                "status": "FAIL",
                "display_status": "FAIL",
                "exit_code": None,
                "expected_exit": None,
                "expect_failure": False,
                "duration_ms": 0,
                "output_file": None,
                "stdout": "",
                "stderr": f"scenario.json declares `{layer}` in layers but has no matching key",
                "artifacts": [],
            }]
            results[layer] = {"status": "FAIL", "steps": layer_steps}
            overall_status = "FAIL"
            print(f"{layer}: FAIL (scenario.json has no `{layer}` key)")
            continue
        layer_steps: list[dict] = []
        for step in layer_def.get("steps", []):
            step_id = step["id"]
            log_file = f"{step_id}.log"
            log_path = output_dir / log_file
            start = time.monotonic()
            cwd = substitute(step.get("cwd", str(root)), placeholders)

            missing_tool = step.get("optional_toolchain") and shutil.which(step["optional_toolchain"]) is None
            optional_path = step.get("optional_path")
            missing_optional_path = None
            if isinstance(optional_path, str):
                resolved_optional_path = Path(substitute(optional_path, placeholders))
                if not resolved_optional_path.exists():
                    missing_optional_path = str(resolved_optional_path)
            blocked_by = [
                dep for dep in step.get("depends_on", [])
                if step_index.get(dep, {}).get("status") not in {"PASS", "REJECTED", "CERTIFIED"}
            ]
            if missing_tool:
                duration_ms = int((time.monotonic() - start) * 1000)
                message = f"SKIPPED: optional toolchain not found: {step['optional_toolchain']}\n"
                log_path.write_text(message, encoding="utf-8")
                status = "SKIPPED"
                exit_code = None
                stdout = message
                stderr = ""
            elif missing_optional_path:
                duration_ms = int((time.monotonic() - start) * 1000)
                message = f"SKIPPED: optional path not found: {missing_optional_path}\n"
                log_path.write_text(message, encoding="utf-8")
                status = "SKIPPED"
                exit_code = None
                stdout = message
                stderr = ""
            elif blocked_by:
                duration_ms = int((time.monotonic() - start) * 1000)
                message = f"SKIPPED: dependency failed or skipped: {', '.join(blocked_by)}\n"
                log_path.write_text(message, encoding="utf-8")
                status = "SKIPPED"
                exit_code = None
                stdout = message
                stderr = ""
            else:
                command = substitute(step["command"], command_placeholders)
                fixture_result = maybe_run_fixture_step(root, scenario_name, step_id, output_dir)
                if fixture_result is None:
                    proc = subprocess.run(
                        command,
                        shell=True,
                        cwd=cwd,
                        text=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        env=step_env,
                        check=False,
                    )
                    returncode = proc.returncode
                    stdout = proc.stdout
                    stderr = proc.stderr
                else:
                    returncode, stdout, stderr = fixture_result
                duration_ms = int((time.monotonic() - start) * 1000)
                combined = stdout + stderr
                ok_patterns, missing = check_patterns(combined, list(step.get("expected_patterns", [])))
                ok_json, json_failures = check_json_fields(stdout, step)
                status = expected_status(step, returncode)
                if status == "PASS" and layer == "l3_lean" and "build" in step_id:
                    status = "CERTIFIED"
                if not ok_patterns or not ok_json:
                    status = "FAIL"
                exit_code = returncode
                log_path.write_text(
                    f"$ {command}\n\n[stdout]\n{stdout}\n[stderr]\n{stderr}\n",
                    encoding="utf-8",
                )
                if missing:
                    with log_path.open("a", encoding="utf-8") as handle:
                        handle.write("\n[missing expected patterns]\n")
                        handle.write("\n".join(missing) + "\n")
                    print(f"[missing expected patterns] {step_id}: {', '.join(missing)}", file=sys.stderr)
                if json_failures:
                    with log_path.open("a", encoding="utf-8") as handle:
                        handle.write("\n[failed json field assertions]\n")
                        handle.write("\n".join(json_failures) + "\n")
                    print(f"[failed json field assertions] {step_id}: {', '.join(json_failures)}", file=sys.stderr)
                if status == "FAIL":
                    overall_status = "FAIL"
                    if stderr:
                        print(f"[stderr] {step_id}:\n{stderr}", file=sys.stderr)
                    if stdout:
                        print(f"[stdout] {step_id}:\n{stdout}", file=sys.stderr)

            charter_gate_entry = None
            charter_gate_detail = None
            if step.get("charter_gate") is True:
                charter_gate_entry = parse_charter_gate_entry(step_id, status, stdout)
                if (
                    status in {"PASS", "REJECTED"}
                    and charter_gate_entry.get("status") == "unavailable"
                ):
                    charter_gate_detail = (
                        "charter gate report unavailable: "
                        f"{charter_gate_entry.get('detail', 'unknown error')}"
                    )
                    status = "FAIL"
                    overall_status = "FAIL"
                    stderr = "\n".join(part for part in (stderr, charter_gate_detail) if part)
                    with log_path.open("a", encoding="utf-8") as handle:
                        handle.write(f"\n[{charter_gate_detail}]\n")
                    print(f"[{step_id}] {charter_gate_detail}", file=sys.stderr)

            negative_controls_entry = None
            negative_controls_detail = None
            if step.get("negative_controls") is True:
                negative_controls_entry = parse_negative_controls_entry(
                    step_id,
                    status,
                    stdout,
                )
                if negative_controls_entry.get("status") == "unavailable":
                    negative_controls_detail = (
                        "negative controls report unavailable: "
                        f"{negative_controls_entry.get('detail', 'unknown error')}"
                    )
                    status = "FAIL"
                    overall_status = "FAIL"
                    stderr = "\n".join(part for part in (stderr, negative_controls_detail) if part)
                    with log_path.open("a", encoding="utf-8") as handle:
                        handle.write(f"\n[{negative_controls_detail}]\n")
                    print(f"[{step_id}] {negative_controls_detail}", file=sys.stderr)

            test_observations_entry = None
            test_observations_detail = None
            if "test_observations" in step:
                observation_config = step.get("test_observations")
                if isinstance(observation_config, Mapping):
                    report_reference = observation_config.get("report")
                    report_path = None
                    if isinstance(report_reference, str) and report_reference:
                        resolved_report = Path(
                            substitute(report_reference, placeholders)
                        )
                        report_path = (
                            resolved_report
                            if resolved_report.is_absolute()
                            else output_dir / resolved_report
                        )
                    test_observations_entry = parse_test_observations_entry(
                        step_id,
                        status,
                        report_path,
                        observation_config,
                    )
                else:
                    test_observations_entry = {
                        "step": step_id,
                        "status": "unavailable",
                        "verdict_totals": {},
                        "contradictions": [],
                        "detail": "test_observations flag must be an object",
                    }
                if test_observations_entry.get("status") not in {"ok", "skipped"}:
                    prefix = (
                        "test observations report unavailable: "
                        if test_observations_entry.get("status") == "unavailable"
                        else "test observations gate failed: "
                    )
                    test_observations_detail = (
                        prefix
                        + str(test_observations_entry.get("detail", "unknown error"))
                    )
                    status = "FAIL"
                    overall_status = "FAIL"
                    stderr = "\n".join(
                        part for part in (stderr, test_observations_detail) if part
                    )
                    with log_path.open("a", encoding="utf-8") as handle:
                        handle.write(f"\n[{test_observations_detail}]\n")
                    print(f"[{step_id}] {test_observations_detail}", file=sys.stderr)

            step_result = {
                "id": step_id,
                "name": step.get("name", step_id),
                "repo": step.get("repo"),
                "status": status,
                "display_status": display_status(layer, step, status),
                "exit_code": exit_code,
                "expected_exit": step.get("expected_exit"),
                "expect_failure": bool(step.get("expect_failure", False)),
                "duration_ms": duration_ms,
                "output_file": log_file,
                "stdout": clip_log(stdout),
                "stderr": clip_log(stderr),
                "artifacts": step.get("artifacts", []),
            }
            if "harness_stage" in step:
                step_result["harness_stage"] = step["harness_stage"]
            if "artifact_contract" in step:
                step_result["artifact_contract"] = step["artifact_contract"]
            if "verifier_gate" in step:
                step_result["verifier_gate"] = step["verifier_gate"]
            if "failure_taxonomy" in step:
                step_result["failure_taxonomy"] = step["failure_taxonomy"]
            if charter_gate_detail is not None:
                step_result["detail"] = charter_gate_detail
            if negative_controls_detail is not None:
                step_result["detail"] = negative_controls_detail
            if test_observations_detail is not None:
                step_result["detail"] = test_observations_detail
            if "claim_book" in step:
                claim_book_entries.append(
                    run_claim_book_entry(
                        step_id,
                        status,
                        step["claim_book"],
                        placeholders,
                        output_dir,
                        placeholders["mumei_bin"],
                        step_env,
                        cwd,
                    )
                )
            if charter_gate_entry is not None:
                charter_gate_entries.append(charter_gate_entry)
            if negative_controls_entry is not None:
                negative_controls_entries.append(negative_controls_entry)
            if test_observations_entry is not None:
                test_observations_entries.append(test_observations_entry)
            for artifact in step.get("artifacts", []):
                if (output_dir / artifact).exists():
                    artifacts.append(artifact)
            layer_steps.append(step_result)
            step_index[step_id] = step_result
            print(f"{layer}/{step_id}: {status}")
            if render_step_narrative(step_id, status):
                pass
            elif step_id == "lean_bridge" and status == "SKIPPED":
                lean_build_status = step_index.get("lean_build", {}).get("status")
                if lean_build_status == "SKIPPED":
                    story_icon("⚠️", "Lean proof skipped: optional proof dependency unavailable")
                elif lean_build_status == "FAIL":
                    story_icon("⚠️", "Lean bridge skipped: proof build failed")

        layer_status = "PASS"
        if any(step["status"] == "FAIL" for step in layer_steps):
            layer_status = "FAIL"
        elif layer_steps and all(step["status"] == "SKIPPED" for step in layer_steps):
            layer_status = "SKIPPED"
        results[layer] = {"status": layer_status, "steps": layer_steps}

    result = {
        "scenario": scenario_name,
        "scenario_name": scenario.get("name", scenario_name),
        "version": scenario.get("version"),
        "description": scenario.get("description"),
        "narrative": narrative,
        "harness_contract": substitute_object(scenario.get("harness_contract"), placeholders),
        "intent_fidelity": scenario.get("intent_fidelity"),
        "timestamp": iso_timestamp,
        "layers": results,
        "overall_status": overall_status,
        "proof_density": proof_density(step_index),
        "artifacts": artifacts,
    }
    if claim_book_entries:
        result["claim_book"] = {
            "entries": claim_book_entries,
            "totals": claim_book_totals(claim_book_entries),
        }
    if charter_gate_entries:
        result["charter_gate"] = {
            "entries": charter_gate_entries,
            "totals": charter_gate_totals(charter_gate_entries),
        }
    if negative_controls_entries:
        result["negative_controls"] = {
            "entries": negative_controls_entries,
            "totals": negative_controls_totals(negative_controls_entries),
        }
    if test_observations_entries:
        result["test_observations"] = {
            "entries": test_observations_entries,
            "totals": test_observations_totals(test_observations_entries),
        }
    if "external_check" in scenario or "evidence_requirements" in scenario:
        sys.path.insert(0, str(root / "scripts"))
    preview_artifacts = artifacts
    if "external_check" in scenario:
        from scenario_evidence import external_claim_artifacts

        result["external_check"] = scenario["external_check"]
        excluded = external_claim_artifacts(scenario["external_check"], output_dir, artifacts)
        preview_artifacts = [artifact for artifact in artifacts if artifact not in excluded]
    if "evidence_requirements" in scenario:
        from scenario_evidence import aggregate_evidence, capture_identities

        result["evidence_requirements"] = scenario["evidence_requirements"]
        result["evidence_identities"] = capture_identities(result, output_dir)
        result["evidence_summary"] = aggregate_evidence(result, output_dir)
        if result["evidence_summary"]["status"] != "satisfied":
            overall_status = "FAIL"
            result["overall_status"] = overall_status
    result["artifact_payloads"] = artifact_payloads(output_dir, preview_artifacts)
    result["verification_evidence"] = verification_evidence(results)
    state_file = output_dir / "harness_state.json"
    result["harness_state_file"] = str(state_file)
    result["intent_fidelity_summary"] = intent_fidelity_summary(result.get("intent_fidelity"))
    result["harness_contract_compliance"] = harness_contract_compliance(result)
    if "harness_state.json" not in result["artifacts"]:
        result["artifacts"].append("harness_state.json")
    state_payload = {
        "scenario": scenario_name,
        "timestamp": iso_timestamp,
        "overall_status": overall_status,
        "harness_contract": result["harness_contract"],
        "harness_contract_compliance": result["harness_contract_compliance"],
        "intent_fidelity": result.get("intent_fidelity"),
        "intent_fidelity_summary": result["intent_fidelity_summary"],
        "artifacts": result["artifacts"],
        "verification_evidence": result["verification_evidence"],
    }
    if "claim_book" in result:
        state_payload["claim_book"] = result["claim_book"]
    if "charter_gate" in result:
        state_payload["charter_gate"] = result["charter_gate"]
    if "negative_controls" in result:
        state_payload["negative_controls"] = result["negative_controls"]
    if "test_observations" in result:
        state_payload["test_observations"] = result["test_observations"]
    if "evidence_summary" in result:
        state_payload["evidence_summary"] = result["evidence_summary"]
    state_file.write_text(json.dumps(state_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result["artifact_payloads"]["harness_state.json"] = state_payload
    (output_dir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    latest = root / "reports" / scenario_name / "latest"
    if latest.exists() or latest.is_symlink():
        if latest.is_symlink() or latest.is_file():
            latest.unlink()
        else:
            shutil.rmtree(latest)
    try:
        # Relative symlink — an absolute target would break when the
        # reports tree is moved or uploaded as an artifact.
        latest.symlink_to(
            os.path.relpath(output_dir, latest.parent),
            target_is_directory=True,
        )
    except OSError:
        shutil.copytree(output_dir, latest)

    subprocess.run(
        [sys.executable, str(root / "scripts" / "generate_report.py"), str(output_dir / "result.json")],
        cwd=root,
        check=False,
    )
    subprocess.run(
        [
            sys.executable,
            str(root / "scripts" / "generate_report.py"),
            str(output_dir / "result.json"),
            "--format",
            "markdown",
            "--report-output",
            str(output_dir / "report.md"),
        ],
        cwd=root,
        check=False,
    )
    if overall_status == "PASS":
        story()
        compliance = result["harness_contract_compliance"]
        story(
            "  Harness contract compliance: "
            f"{compliance['status']} ({compliance['passed']}/{compliance['total']} checks)"
        )
        result_message = scenario.get(
            "result_message", "Result: Bug caught. Correct code proven. Zero human review."
        )
        story(f"  {result_message}")
        print("╚" + "═" * (box_width - 2) + "╝")
    else:
        story()
        compliance = result["harness_contract_compliance"]
        story(
            "  Harness contract compliance: "
            f"{compliance['status']} ({compliance['passed']}/{compliance['total']} checks)"
        )
        story("  Result: Demo failed. Inspect result.json for details.")
        print("╚" + "═" * (box_width - 2) + "╝")
    return 0 if overall_status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
PY
