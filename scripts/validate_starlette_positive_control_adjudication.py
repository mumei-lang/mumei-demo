#!/usr/bin/env python3
"""Strict fail-closed validator for Starlette positive-control adjudication artifacts.

Validation covers schema shape, exact key sets, decision vocabulary, row binding
against the pinned machine evidence, adjudicator independence requirements, and
machine/human artifact separation. Validity is never a claim that any verdict is
true, and this script never modifies the pinned evidence.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import positive_control_adjudication_common as common  # noqa: E402
import starlette_positive_control_adjudication as adj  # noqa: E402

VALIDATION_SCHEMA = "mumei-demo.starlette-positive-control-adjudication-validation/v0"


def validate(
    path: Path,
    evidence_root: Path,
    sheet_bytes: bytes | None = None,
    *,
    fail_on_permission_error: bool = False,
) -> dict:
    """Validate an adjudication artifact under the zero-read input closure.

    Symlink components anywhere in the path — final or parent, alive or
    broken — and non-regular targets are rejected before the file is ever
    opened, so contaminated bytes are never read; a genuinely absent artifact
    is distinct from contamination. When ``sheet_bytes`` is supplied those
    exact bytes — never a re-read of the mutable path — are parsed and
    scored, so a caller can close the byte-identity invariant across
    validation and completeness scoring (read-once closure)."""
    try:
        return _validate(path, evidence_root, sheet_bytes)
    except (PermissionError, common.InputPermissionError) as exc:
        if fail_on_permission_error:
            raise
        problem = str(exc) if isinstance(exc, common.InputPermissionError) else f"input unreadable: {exc}"
        return report(path, [problem], "invalid")


def _validate(path: Path, evidence_root: Path, sheet_bytes: bytes | None) -> dict:
    problems: list[str] = []
    if adj.path_has_symlink_component(path):
        problems.append(f"adjudication artifact path has a symlink component: {path}")
        return report(path, problems, "invalid")
    if not os.path.lexists(os.fspath(path)):
        problems.append(f"adjudication artifact absent: {path}")
        return report(path, problems, "invalid")
    if not path.is_file():
        problems.append(f"adjudication artifact is not a regular file: {path}")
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


REPO_ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--evidence-root", type=Path, default=None)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    evidence_root = args.evidence_root or (REPO_ROOT / adj.EVIDENCE_ROOT)
    result = validate(args.artifact, evidence_root)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["outcome"] == "valid" else 1


if __name__ == "__main__":
    sys.exit(main())
