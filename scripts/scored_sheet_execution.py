"""Plan-bound scoring and read-only byte-for-byte report replay."""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import evidence_containment as ec
from validate_scored_sheet_evaluation_plan import CheckedSheet, is_sha256, load_checked_plan, read_regular_bytes

BOUNDARY = (
    "Scored-sheet execution binding only. Replay checks reproducibility, not historical execution or actor identity; "
    "never human approval, verdict truth, correctness, or production acceptance."
)


class ExecutionBindingError(ValueError):
    pass


@dataclass(frozen=True)
class BoundExecution:
    plan_sha256: str
    sheets: tuple[CheckedSheet, ...]
    output: Path
    replay_sha256: str | None

    def binding(self) -> dict:
        return {
            "plan_sha256": self.plan_sha256,
            "sheet_order": [sheet.relative_path for sheet in self.sheets],
            "sheets": {
                sheet.relative_path: {
                    **sheet.proof(),
                    "intake_session_id": sheet.verdict["intake_session_id"],
                }
                for sheet in self.sheets
            },
            "boundary": BOUNDARY,
        }

    def markdown(self) -> str:
        return "\n### Evaluation-plan execution binding\n\n```json\n" + json.dumps(
            self.binding(), indent=2, sort_keys=True,
        ) + "\n```\n"

    def finish(self, payload: bytes) -> int:
        report_sha256 = hashlib.sha256(payload).hexdigest()
        if self.replay_sha256 is not None:
            try:
                recorded = read_regular_bytes(self.output)
            except (OSError, UnicodeError):
                return refuse("recorded score report unreadable or unsafe")
            if hashlib.sha256(recorded).hexdigest() != self.replay_sha256:
                return refuse("recorded score report SHA-256 does not match independent pin")
            # The report is neither parsed nor used to select replay inputs.
            # Equality is over the entire regenerated report, not its binding field.
            if recorded != payload:
                return refuse("recorded score report does not match independent replay")
            outcome = "verified"
        else:
            try:
                outcome = ec.write_bytes_once_or_identical(self.output, payload, private=True)
            except (ec.OverwriteConflict, ec.SymlinkTargetRefused, OSError):
                return refuse("cannot write immutable score report")
        print(json.dumps({"outcome": outcome, "report_sha256": report_sha256}, sort_keys=True))
        return 0


def add_arguments(parser) -> None:
    parser.add_argument("--evaluation-plan", type=Path, help="score the exact sheet inventory of a pinned strict plan")
    parser.add_argument("--plan-sha256", help="independently pinned SHA-256 of --evaluation-plan")
    parser.add_argument(
        "--verify-report-sha256",
        help="read-only replay comparison with --output; requires the independently observed original report SHA-256",
    )


def prepare(args, workflow: str, sheets: list[Path]) -> BoundExecution | None:
    plan_path = args.evaluation_plan
    if plan_path is None:
        if args.plan_sha256 is not None or args.verify_report_sha256 is not None:
            raise ExecutionBindingError("--plan-sha256 and --verify-report-sha256 require --evaluation-plan")
        return None
    if args.sheet_provenance:
        raise ExecutionBindingError("--evaluation-plan cannot be combined with --sheet-provenance")
    if not is_sha256(args.plan_sha256):
        raise ExecutionBindingError("--evaluation-plan requires an independent lowercase --plan-sha256")
    if not args.output:
        raise ExecutionBindingError("--evaluation-plan requires an explicit --output")
    if args.verify_report_sha256 is not None and not is_sha256(args.verify_report_sha256):
        raise ExecutionBindingError("--verify-report-sha256 must be lowercase SHA-256")
    if getattr(args, "check", False) and args.verify_report_sha256 is None:
        raise ExecutionBindingError("plan-bound --check requires --verify-report-sha256")
    result, checked = load_checked_plan(
        plan_path, args.plan_sha256, scorer_workflow=workflow, scorer_paths=sheets,
    )
    if result["outcome"] != "verified":
        diagnostic = "; ".join(result["problems"]) or "plan must require provenance binding"
        raise ExecutionBindingError(diagnostic)
    try:
        output = Path(args.output).expanduser()
        if ec.path_has_symlink_component(output):
            raise ExecutionBindingError("score report path has a symlink component")
        resolved = output.resolve()
        if resolved == plan_path.resolve() or any(
            resolved == (plan_path.parent / sheet.relative_path).resolve()
            or resolved.is_relative_to(sheet.session_dir.resolve())
            for sheet in checked
        ):
            raise ExecutionBindingError("score report must not alias the plan, a sheet, or an intake session")
    except (OSError, RuntimeError) as exc:
        raise ExecutionBindingError("unsafe score report or input path") from exc
    return BoundExecution(args.plan_sha256, checked, output, args.verify_report_sha256)


def refuse(problem: str) -> int:
    print(json.dumps({"outcome": "not_established", "problem": problem}, sort_keys=True), file=sys.stderr)
    return 1
