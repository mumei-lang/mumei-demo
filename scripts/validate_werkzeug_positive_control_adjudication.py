#!/usr/bin/env python3
"""Strict fail-closed validator for Werkzeug positive-control adjudication artifacts.

Validation covers schema shape, exact key sets, decision vocabulary, row binding
against the pinned machine evidence, adjudicator independence requirements, and
machine/human artifact separation. Validity is never a claim that any verdict is
true, and this script never modifies the pinned evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment as ec  # noqa: E402
import positive_control_adjudication_common as common  # noqa: E402
import werkzeug_positive_control_adjudication as adj  # noqa: E402

VALIDATION_SCHEMA = "mumei-demo.werkzeug-positive-control-adjudication-validation/v0"


def validate(
    path: Path,
    evidence_root: Path,
    sheet_bytes: bytes | None = None,
    *,
    fail_on_permission_error: bool = False,
) -> dict:
    """Validate an adjudication artifact. When ``sheet_bytes`` is supplied those
    exact bytes — never a re-read of the mutable path — are parsed and scored,
    so a caller can close the byte-identity invariant across provenance
    binding, validation, and completeness scoring (read-once closure)."""
    try:
        return _validate(path, evidence_root, sheet_bytes)
    except (PermissionError, common.InputPermissionError) as exc:
        if fail_on_permission_error:
            raise
        return _permission_failure(path, exc)


def _permission_failure(path: Path, exc: PermissionError | common.InputPermissionError) -> dict:
    problem = str(exc) if isinstance(exc, common.InputPermissionError) else f"input unreadable: {exc}"
    return report(path, [problem], "invalid")


def _validate(path: Path, evidence_root: Path, sheet_bytes: bytes | None) -> dict:
    problems: list[str] = []
    # Zero-read containment closure for the sheet itself: a final symlink or
    # any symlinked parent component is rejected before the path is ever
    # opened, so victim bytes behind a symlink are never read in any mode.
    containment = adj.pinned_input_read_problems(path)
    if containment:
        problems.extend(f"adjudication artifact containment violation: {problem}" for problem in containment)
        return report(path, problems, "invalid")
    raw = sheet_bytes if sheet_bytes is not None else path.read_bytes()
    try:
        doc = adj.strict_loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        problems.append(f"strict JSON parse failure: {exc}")
        return report(path, problems, "invalid")

    try:
        problems.extend(adj.validate_adjudication_document(doc, evidence_root))

        evidence_paths = adj.evidence_paths(evidence_root)
        resolved = path.resolve()
        for machine_path in evidence_paths.values():
            if resolved == machine_path.resolve():
                problems.append("adjudication artifact must not overwrite or alias a pinned machine artifact")
        for input_row in adj.input_file_rows(evidence_root):
            if resolved == (evidence_root / input_row["artifact_path"]).resolve():
                problems.append("adjudication artifact must not overwrite or alias a pinned input artifact")

        outcome = "valid" if not problems else "invalid"
        completeness = None
        if outcome == "valid":
            completeness = adj.adjudication_completeness(doc, adj.derive_packet_rows(evidence_root))
    except common.InputPermissionError:
        raise
    except ValueError as exc:
        # Closed pinned-evidence reads are containment-closed: a symlinked,
        # non-regular, or pin-diverging machine artifact is a controlled
        # validation failure, never an uncaught traceback and never a pass.
        problems.append(f"pinned evidence read failure: {exc}")
        outcome = "invalid"
        completeness = None
    return report(path, problems, outcome, completeness)


def report(path: Path, problems: list[str], outcome: str, completeness: str | None = None) -> dict:
    return {
        "schema": VALIDATION_SCHEMA,
        "artifact": str(path),
        "outcome": outcome,
        "completeness": completeness,
        "problems": problems,
        "boundary": (
            "schema/binding validation only; never a claim that any adjudication verdict is true, "
            "never detection success, correctness, adequacy, or production acceptance evidence"
        ),
    }


def report_bytes(result: dict) -> bytes:
    """Exact report bytes: the stdout line including its trailing newline."""
    return (json.dumps(result, sort_keys=True) + "\n").encode("utf-8")


def write_bytes_once_or_identical(path: Path, payload: bytes) -> str:
    """Fail-closed write: refuse to overwrite different bytes, tolerate identical regeneration.

    Canonical implementation lives in ``evidence_containment``: atomic
    randomized-temp writes that never follow symlinks and never overwrite.
    """
    try:
        return ec.write_bytes_once_or_identical(path, payload)
    except ec.SymlinkTargetRefused as exc:
        raise SystemExit(str(exc)) from None
    except ec.OverwriteConflict as exc:
        raise SystemExit(f"refusing to overwrite differing existing artifact: {path}") from exc


REPO_ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--evidence-root", type=Path, default=None)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help=(
            "optional validation-report output path: the report is written only after "
            "validation completes (verify-first), byte-identical to stdout, through "
            "write-once-or-identical containment that never follows symlinks and never "
            "overwrites differing bytes"
        ),
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    evidence_root = args.evidence_root or (REPO_ROOT / adj.EVIDENCE_ROOT)
    try:
        result = validate(args.artifact, evidence_root, fail_on_permission_error=True)
    except (PermissionError, common.InputPermissionError) as exc:
        result = _permission_failure(args.artifact, exc)
        print(json.dumps(result, sort_keys=True))
        return 1
    payload = report_bytes(result)
    if args.out is not None:
        # verify-first: the write happens only after validation has completed,
        # never before and never partially — the atomic containment write lands
        # either the complete report bytes or nothing. The report path must
        # never land inside or contain the closed evidence root.
        containment = adj.output_containment_problems(args.out, evidence_root)
        if containment:
            raise SystemExit("output containment violation: " + "; ".join(containment))
        write_bytes_once_or_identical(args.out, payload)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["outcome"] == "valid" else 1


if __name__ == "__main__":
    sys.exit(main())
