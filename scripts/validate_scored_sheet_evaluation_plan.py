#!/usr/bin/env python3
"""Check a pinned scored-sheet evaluation plan without trusting a score report.

If the plan requires provenance, every declared scored sheet must match its
pins and independently bind to its sealed I1 session. Omission of the policy
flag does not establish provenance. This check never scores or approves.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_containment as ec  # noqa: E402
import verify_scored_sheet_provenance as provenance  # noqa: E402
from human_intake import strict_json_bytes  # noqa: E402

PLAN_SCHEMA = "mumei-demo.scored-sheet-evaluation-plan/v0"
STAGES = {
    "track-a": ("finding-adjudications", "unblinded-adjudication"),
    "t7c2": ("reviewer-verdicts", "single-stage"),
    "starlette-positive-control": ("positive-control-adjudication", "single-stage"),
    "werkzeug-positive-control": ("positive-control-adjudication", "single-stage"),
}
PLAN_KEYS = {"schema", "workflow", "sheets"}
SHEET_KEYS = {"sheet", "session_dir", "sheet_sha256", "sheet_byte_count", "provenance_sha256"}
REQUIREMENT = "provenance_binding_required"
SHA256 = re.compile(r"[0-9a-f]{64}")


def is_sha256(value: object) -> bool:
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def read_regular_bytes(path: Path) -> bytes:
    if ec.path_has_symlink_component(path) or not stat.S_ISREG(path.lstat().st_mode):
        raise OSError("refusing symlink or non-regular file")
    return path.read_bytes()


def validate_plan(plan: object) -> list[str]:
    if not isinstance(plan, dict) or set(plan) - {REQUIREMENT} != PLAN_KEYS:
        return ["plan: expected exact keys schema, workflow, sheets and optional provenance_binding_required"]
    problems = []
    if plan["schema"] != PLAN_SCHEMA:
        problems.append("plan.schema: unsupported schema")
    workflow = plan["workflow"]
    if not isinstance(workflow, str) or workflow not in STAGES:
        problems.append("plan.workflow: unsupported scorer workflow")
    required = plan.get(REQUIREMENT, False)
    if type(required) is not bool:
        problems.append("plan.provenance_binding_required: expected JSON boolean")
    rows = plan["sheets"]
    if not isinstance(rows, list):
        return [*problems, "plan.sheets: expected array"]
    if required is True and not rows:
        problems.append("plan.sheets: strict provenance requires a nonempty scored-sheet inventory")
    if workflow in ("starlette-positive-control", "werkzeug-positive-control") and len(rows) > 1:
        problems.append("plan.sheets: positive-control scorers accept at most one sheet")

    seen: dict[str, set[str]] = {key: set() for key in ("sheet", "session_dir", "sheet_sha256", "provenance_sha256")}
    for index, row in enumerate(rows):
        label = f"plan.sheets[{index}]"
        if not isinstance(row, dict) or set(row) != SHEET_KEYS:
            problems.append(f"{label}: expected exact sheet entry keys")
            continue
        for key in ("sheet", "session_dir"):
            if ec.strict_relpath(row[key]) is None:
                problems.append(f"{label}.{key}: expected a confined POSIX relative path")
        for key in ("sheet_sha256", "provenance_sha256"):
            if not is_sha256(row[key]):
                problems.append(f"{label}.{key}: expected lowercase SHA-256")
        if type(row["sheet_byte_count"]) is not int or row["sheet_byte_count"] <= 0:
            problems.append(f"{label}.sheet_byte_count: expected a positive JSON integer")
        for key, values in seen.items():
            value = row[key]
            if isinstance(value, str):
                if value in values:
                    problems.append(f"{label}.{key}: duplicate inventory entry")
                values.add(value)
    return problems


@dataclass(frozen=True)
class CheckedSheet:
    relative_path: str
    session_dir: Path
    raw: bytes
    verdict: dict

    def proof(self) -> dict:
        return {
            "sheet_sha256": self.verdict["sheet_sha256"],
            "provenance_sha256": self.verdict["session_dir_sha256_closure"]["provenance_artifact_sha256"],
            "verdict_sha256": hashlib.sha256(provenance.verdict_canonical_bytes(self.verdict)).hexdigest(),
        }


def verify_plan_sheet(root: Path, workflow: str, row: dict) -> tuple[CheckedSheet | None, str | None]:
    try:
        sheet_bytes = read_regular_bytes(root / row["sheet"])
    except (OSError, UnicodeError):
        return None, "sheet unreadable or unsafe"
    if hashlib.sha256(sheet_bytes).hexdigest() != row["sheet_sha256"]:
        return None, "sheet SHA-256 does not match plan"
    if len(sheet_bytes) != row["sheet_byte_count"]:
        return None, "sheet byte count does not match plan"
    session_dir = root / row["session_dir"]
    try:
        if ec.path_has_symlink_component(session_dir):
            return None, "session path has a symlink component"
        verdict = provenance.verify_sheet_provenance(sheet_bytes=sheet_bytes, session_dir=session_dir)
    except (OSError, UnicodeError):
        return None, "session unreadable or unsafe"
    except (TypeError, ValueError, RecursionError):
        return None, "session artifact invalid"
    if verdict["verdict"] != "bound":
        return None, verdict["failure_reason"]
    if verdict["workflow"] != workflow or (verdict["sheet_kind"], verdict["review_stage"]) != STAGES[workflow]:
        return None, "session does not match the scorer workflow, sheet kind and review stage"
    if verdict["session_dir_sha256_closure"]["provenance_artifact_sha256"] != row["provenance_sha256"]:
        return None, "sealed provenance SHA-256 does not match plan"
    return CheckedSheet(row["sheet"], session_dir, sheet_bytes, verdict), None


def load_checked_plan(
    plan_path: Path,
    expected_sha256: str,
    *,
    scorer_workflow: str | None = None,
    scorer_paths: list[Path] | None = None,
) -> tuple[dict, tuple[CheckedSheet, ...]]:
    result = {
        "outcome": "not_established",
        "plan_sha256": None,
        REQUIREMENT: None,
        "sheets": [],
        "problems": [],
        "boundary": provenance.VERDICT_BOUNDARY,
    }
    if not is_sha256(expected_sha256):
        result["problems"] = ["expected plan pin must be lowercase SHA-256"]
        return result, ()
    try:
        raw = read_regular_bytes(plan_path)
    except (OSError, UnicodeError):
        result["problems"] = ["plan unreadable or unsafe"]
        return result, ()
    result["plan_sha256"] = hashlib.sha256(raw).hexdigest()
    if result["plan_sha256"] != expected_sha256:
        result["problems"] = ["plan SHA-256 does not match expected pin"]
        return result, ()
    try:
        plan = strict_json_bytes(raw)
    except (ValueError, RecursionError):
        result["problems"] = ["plan is not strict UTF-8 JSON"]
        return result, ()
    problems = validate_plan(plan)
    if problems:
        result["problems"] = problems
        return result, ()
    result[REQUIREMENT] = plan.get(REQUIREMENT, False)
    if not result[REQUIREMENT]:
        return result, ()
    if scorer_workflow is not None and plan["workflow"] != scorer_workflow:
        result["problems"] = ["plan workflow does not match scorer workflow"]
        return result, ()
    if scorer_paths is not None:
        expected_paths = [(plan_path.parent / row["sheet"]).absolute() for row in plan["sheets"]]
        if [path.absolute() for path in scorer_paths] != expected_paths:
            result["problems"] = ["scorer sheet paths must match the complete plan inventory in plan order"]
            return result, ()
    # The pinned plan owns the entire input set; a report cannot choose the
    # sheets to check, waive the requirement or vouch for their provenance.
    checked_sheets = []
    for index, row in enumerate(plan["sheets"]):
        checked, problem = verify_plan_sheet(plan_path.parent, plan["workflow"], row)
        if problem is not None:
            problems.append(f"plan.sheets[{index}]: {problem}")
        else:
            checked_sheets.append(checked)
    if problems:
        result["problems"] = problems
        return result, ()
    result.update(outcome="verified", sheets=[checked.proof() for checked in checked_sheets])
    return result, tuple(checked_sheets)


def check_plan(plan_path: Path, expected_sha256: str) -> dict:
    result, _ = load_checked_plan(plan_path, expected_sha256)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="path to the scored-sheet evaluation plan JSON")
    parser.add_argument("--plan-sha256", required=True, help="expected raw plan SHA-256 from an independent pin")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    result = check_plan(args.plan, args.plan_sha256)
    print(json.dumps(result, sort_keys=True))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
