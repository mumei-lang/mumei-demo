#!/usr/bin/env python3
"""Check a finite observable refinement of an in-memory serial line reader."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from evidence_containment import OverwriteConflict, SymlinkTargetRefused, atomic_replace_bytes
from io_behavioral_refinement_concrete import Event, Trace, read_all_lines

SPEC_SCHEMA = "mumei-demo.io-behavioral-refinement-spec/v1"
REPORT_SCHEMA = "mumei-demo.io-behavioral-refinement-report/v1"
SCENARIO_DIR = Path(__file__).resolve().parents[1] / "scenarios" / "io_behavioral_refinement"
SPEC_PATH = SCENARIO_DIR / "abstract_spec.json"
PROFILE = "serial_in_memory_line_read/v1"
BOUNDARY = {
    "checked": [
        "Finite concrete-to-abstract trace inclusion for the listed fixture executions only.",
        "Observable order, response identity and value, EOF and termination obligations, and control rejection.",
    ],
    "assumed": [
        "The in-process instrumentation faithfully records each modeled request, response, and termination.",
        "The Python interpreter and in-memory stream behave as specified.",
    ],
    "unchecked": [
        "All other executions; deductive refinement, termination, and progress.",
        "Meaning of uninstrumented internal state.",
    ],
    "unsupported": [
        "Concurrent requests, external intervention, OS/filesystem/loader correspondence, and real crashes.",
        "Incomplete capture is rejected; missing events do not imply no effect occurred.",
    ],
}


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_number(value: str) -> None:
    raise ValueError(f"unsupported JSON number: {value}")


def read_spec_bytes(path: Path) -> bytes:
    with path.open("rb") as source:
        raw = source.read(65537)
    if len(raw) > 65536:
        raise ValueError("abstract spec exceeds 65536 bytes")
    return raw


def load_spec(raw: bytes) -> dict[str, dict]:
    spec = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_no_duplicates,
        parse_constant=_reject_number,
        parse_float=_reject_number,
    )
    if (
        not isinstance(spec, dict)
        or spec.keys() != {"schema", "profile", "cases"}
        or spec["schema"] != SPEC_SCHEMA
        or spec["profile"] != PROFILE
    ):
        raise ValueError("invalid abstract spec header")
    cases = spec["cases"]
    if not isinstance(cases, dict) or cases.keys() != {
        "empty", "normal", "abort_first", "abort_after_line", "abort_before_eof"
    }:
        raise ValueError("invalid abstract spec case inventory")
    for case_id, case in cases.items():
        if not isinstance(case, dict) or case.keys() != {"lines", "fail_after"}:
            raise ValueError(f"{case_id}: invalid case shape")
        lines = case["lines"]
        if (
            not isinstance(lines, list) or len(lines) > 16
            or any(
                not isinstance(line, str) or len(line) > 128
                or (line != "" and not line.isprintable())
                for line in lines
            )
        ):
            raise ValueError(f"{case_id}: invalid bounded line input")
        expected_shape = {
            "empty": (not lines, None),
            "normal": (len(lines) >= 2, None),
            "abort_first": (bool(lines), 0),
            "abort_after_line": (len(lines) >= 2, 1),
            "abort_before_eof": (bool(lines), len(lines)),
        }
        valid_lines, required_fault = expected_shape[case_id]
        fault = case["fail_after"]
        if not valid_lines or type(fault) is not type(required_fault) or fault != required_fault:
            raise ValueError(f"{case_id}: case does not exercise its declared boundary")
    return cases


def check_trace(trace: Trace, lines: list[str], fail_after: int | None) -> dict:
    observable = []
    pending = None
    next_id = 1
    delivered = 0
    eof = False
    violation = None
    for event in trace.events:
        if event == Event("buffer_update"):
            continue
        observable.append(event)
        if violation is not None:
            continue
        if event.kind not in {"request", "line", "eof"}:
            violation = "unsupported_event"
        elif eof:
            violation = "event_after_eof"
        elif event.kind == "request":
            if (
                pending is not None or type(event.request_id) is not int
                or event.request_id != next_id or event.value is not None
            ):
                violation = "request_order"
            else:
                pending = event.request_id
                next_id += 1
        elif pending is None or type(event.request_id) is not int or event.request_id != pending:
            violation = "response_correspondence"
        elif delivered == fail_after:
            violation = "response_at_fault"
        elif event.kind == "line":
            if delivered >= len(lines) or event.value != lines[delivered]:
                violation = "response_value"
            else:
                delivered += 1
                pending = None
        elif delivered != len(lines) or event.value is not None:
            violation = "premature_or_invalid_eof"
        else:
            eof = True
            pending = None

    if violation is None:
        if trace.capture_complete is not True:
            violation = "incomplete_capture"
        elif trace.termination == "normal":
            if pending is not None:
                violation = "unfinished_normal_request"
            elif fail_after is not None:
                violation = "expected_modeled_read_failure"
            elif not eof:
                violation = "missing_eof"
        elif trace.termination == "modeled_read_failure":
            if fail_after is None or delivered != fail_after or pending is None:
                violation = "unexpected_modeled_read_failure"
        else:
            violation = "unsupported_termination"

    return {
        "status": "PASS" if violation is None else "REJECTED",
        "diagnostic": violation,
        "observable_events": [asdict(event) for event in observable],
        "termination": trace.termination,
        "capture_complete": trace.capture_complete,
        "pending_request_at_checked_prefix": pending,
    }


def negative_controls(normal: Trace, aborted: Trace) -> list[tuple[str, Trace, str]]:
    events = tuple(event for event in normal.events if event != Event("buffer_update"))
    request, response = events[:2]
    return [
        ("response_before_request", replace(normal, events=(response, request) + events[2:]),
         "response_correspondence"),
        ("wrong_response_id", replace(normal, events=(request, replace(response, request_id=2)) + events[2:]),
         "response_correspondence"),
        ("duplicate_response", replace(normal, events=events[:2] + (response,) + events[2:]),
         "response_correspondence"),
        ("wrong_payload", replace(normal, events=(request, replace(response, value=None)) + events[2:]),
         "response_value"),
        ("premature_eof", replace(normal, events=(request, Event("eof", 1))),
         "premature_or_invalid_eof"),
        ("request_after_eof", replace(normal, events=(*events, Event("request", len(events) // 2 + 1))),
         "event_after_eof"),
        ("unfinished_normal", replace(normal, events=events[:1]), "unfinished_normal_request"),
        ("empty_normal", replace(normal, events=()), "missing_eof"),
        ("incomplete_capture", replace(normal, capture_complete=False), "incomplete_capture"),
        ("unsupported_effect", replace(normal, events=(Event("write"), *events)), "unsupported_event"),
        ("unmodeled_abort", replace(normal, events=events[:1], termination="modeled_read_failure"),
         "unexpected_modeled_read_failure"),
        ("abort_as_success", replace(aborted, termination="normal"), "unfinished_normal_request"),
    ]


def run_scenario(raw: bytes, *, controls: bool) -> tuple[dict, int]:
    cases = load_spec(raw)
    traces = {case_id: read_all_lines(**case) for case_id, case in cases.items()}
    observations = [
        {"id": case_id, **check_trace(traces[case_id], **case)}
        for case_id, case in sorted(cases.items())
    ]
    passed = all(row["status"] == "PASS" for row in observations)
    rejected = []
    if controls and passed:
        for control_id, trace, expected in negative_controls(traces["normal"], traces["abort_after_line"]):
            case_id = "abort_after_line" if control_id == "abort_as_success" else "normal"
            result = check_trace(trace, **cases[case_id])
            rejected.append({
                "id": control_id,
                "base_case": case_id,
                "expected_diagnostic": expected,
                **result,
            })
    matched_controls = sum(
        row["status"] == "REJECTED" and row["diagnostic"] == row["expected_diagnostic"]
        for row in rejected
    )
    if controls:
        passed = passed and bool(rejected) and matched_controls == len(rejected)
    report = {
        "schema": REPORT_SCHEMA,
        "profile": PROFILE,
        "evidence_kind": "finite_execution_observation",
        "spec_sha256": hashlib.sha256(raw).hexdigest(),
        "boundary": BOUNDARY,
        "observations": observations,
        "controls": rejected,
        "summary": {
            "observation_passes": sum(row["status"] == "PASS" for row in observations),
            "controls_matched": matched_controls,
            "deductive_proofs": 0,
        },
    }
    return report, int(controls) if passed else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, default=SPEC_PATH, help="Abstract IO spec fixture")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON report")
    parser.add_argument(
        "--negative-controls", action="store_true",
        help="Run negative controls; exit 1 only when all expected rejections match",
    )
    return parser


def _reject_spec_overwrite(output: Path, spec: Path) -> None:
    if output.absolute() == spec.absolute() or (
        output.exists() and spec.exists() and os.path.samefile(output, spec)
    ):
        raise ValueError("output must not replace the abstract spec")


def main() -> int:
    args = build_parser().parse_args()
    try:
        _reject_spec_overwrite(args.output, args.spec)
        _reject_spec_overwrite(args.output, SPEC_PATH)
        report, code = run_scenario(read_spec_bytes(args.spec), controls=args.negative_controls)
        atomic_replace_bytes(args.output, (json.dumps(report, indent=2, allow_nan=False) + "\n").encode())
    except (ValueError, OSError, RuntimeError, OverwriteConflict, SymlinkTargetRefused) as exc:
        print(f"IO behavioral refinement could not run: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report["summary"], sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
