#!/usr/bin/env python3
"""Consumer-side replay sidecar reconstruction and closure validation.

Rebuilds the replay closure for iteration-2 rounds 4-6 without the lost
104 MB out-of-band tarball, per
docs/analysis/2026-12-06-replay-sidecar-reconstruction-design.md:

1. verifies z3 runtime bytes against the official public release digest
2. verifies every per-row port byte digest against in-git bytes
3. assembles the sidecar directory layout in a scratch location
4. re-executes each row through a rebuilt executor and compares verdicts
   against the recorded measurement rows
5. emits a machine-readable reconstruction report; divergences fail closed

This script never writes into the evidence tree. It validates replay
exactness only -- never correctness, adequacy, defect-detection quality,
approval, or semantic equivalence.
"""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402
from validate_iteration2_v2_schemas import BASELINE_OUTCOMES  # noqa: E402

SCHEMA = "mumei-demo.replay-sidecar-reconstruction/v0"
BOUNDARY = "replay exactness evidence only"
Z3_LIB_SHA256 = "a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4"
Z3_RELEASE_ASSET = "z3-4.14.1-x64-glibc-2.35.zip"
EXECUTOR_PIN_SHA256 = "b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f"
ARTIFACT_ROW_REFERENCE_RE = re.compile(r"^rows\[id=([^,\]]+),run=([0-9]+)\]$")


def read_input_bytes(path: Path, label: str) -> tuple[bytes | None, str | None]:
    """Read dynamic input bytes without leaking an uncaught OSError."""
    try:
        return path.read_bytes(), None
    except OSError as exc:
        detail = exc.strerror or str(exc)
        return None, f"{label} unreadable: {detail}"


def sha256_input_file(path: Path, label: str) -> tuple[str | None, str | None]:
    data, problem = read_input_bytes(path, label)
    if problem is not None:
        return None, problem
    return hashlib.sha256(data).hexdigest(), None


def _strict_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate object key rejected")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str):
    raise ValueError(f"non-finite JSON constant rejected: {value}")


def _strict_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("numeric literal overflows to non-finite")
    return result


def strict_json_loads_bytes(raw: bytes, label: str):
    """Strict JSON input: UTF-8, no duplicate keys, no NaN/Infinity, no float overflow."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label}: invalid UTF-8") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_strict_object_pairs,
            parse_constant=_reject_nonfinite_constant,
            parse_float=_strict_float,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label}: malformed JSON") from exc


def _lexical_abspath(path: Path) -> Path:
    """Lexical absolute normalization only — never resolves symlinks."""
    return Path(os.path.abspath(os.fspath(path)))


def _input_file_status_uncaught(path: Path, label: str) -> tuple[str, str | None]:
    """Classify a dynamic input file before any byte read.

    Returns ``("ok", None)``, ``("missing", problem)`` or
    ``("invalid", problem)``. Direct symlinks, symlinked parent components
    and non-regular files are invalid even when their target bytes would be
    byte-identical to the pinned input: contaminated paths are never read.
    """
    path = _lexical_abspath(Path(path))
    if path.is_symlink():
        return "invalid", f"{label} is a symlink"
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            return "invalid", f"{label} has a symlink parent component"
        if os.path.lexists(os.fspath(parent)) and not parent.is_dir():
            return "invalid", f"{label} has a non-directory parent component"
    if not os.path.lexists(os.fspath(path)):
        return "missing", f"{label} absent"
    if not path.is_file():
        return "invalid", f"{label} is not a regular file"
    return "ok", None


def _input_dir_status_uncaught(path: Path, label: str) -> tuple[str, str | None]:
    """Classify a dynamic input directory before enumerating it."""
    path = _lexical_abspath(Path(path))
    if path.is_symlink():
        return "invalid", f"{label} is a symlink"
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            return "invalid", f"{label} has a symlink parent component"
        if os.path.lexists(os.fspath(parent)) and not parent.is_dir():
            return "invalid", f"{label} has a non-directory parent component"
    if not os.path.lexists(os.fspath(path)):
        return "missing", f"{label} absent"
    if not path.is_dir():
        return "invalid", f"{label} is not a regular directory"
    return "ok", None


def _input_file_status(path: Path, label: str) -> tuple[str, str | None]:
    """Metadata closure for a dynamic input file, including permission errors."""
    try:
        return _input_file_status_uncaught(path, label)
    except OSError as exc:
        detail = exc.strerror or str(exc)
        return "invalid", f"{label} metadata unreadable: {detail}"


def _input_dir_status(path: Path, label: str) -> tuple[str, str | None]:
    """Metadata/read closure for a dynamic input directory."""
    try:
        status, problem = _input_dir_status_uncaught(path, label)
        if status != "ok":
            return status, problem
        with os.scandir(_lexical_abspath(Path(path))):
            pass
        return "ok", None
    except OSError as exc:
        detail = exc.strerror or str(exc)
        return "invalid", f"{label} unreadable: {detail}"


def _path_within(path: Path, root: Path) -> bool:
    path = _lexical_abspath(path)
    root = _lexical_abspath(root)
    return path == root or root in path.parents


def _report_target_problem(repo: Path, round_dir: Path, report_out: Path) -> str | None:
    """Preflight the operator-selected report target before any write."""
    report_abs = _lexical_abspath(report_out)
    round_abs = _lexical_abspath(round_dir)
    evidence_abs = _lexical_abspath(repo) / "evidence"
    if _path_within(report_abs, round_abs):
        return "report target is inside the round evidence directory"
    if _path_within(report_abs, evidence_abs):
        return "report target is inside the evidence tree"
    return None


def _print_controlled_error(round_name: str, status: str, problems: list[str], closure_status: str = "fail_closed") -> None:
    print(json.dumps({
        "schema": SCHEMA,
        "boundary": BOUNDARY,
        "round": round_name,
        "status": status,
        "problems": problems,
        "closure_status": closure_status,
    }, indent=1, allow_nan=False))


def _write_invalid_report(report_out: Path, report: dict, problems: list[str]) -> int:
    report["status"] = "invalid"
    report["problems"] = problems
    report["closure_status"] = "fail_closed"
    _write_report(report_out, report)
    _print_controlled_error(report["round"], "invalid", problems)
    return 1


def _validate_manifest_shape(manifest) -> list[str]:
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["replay_sidecar_manifest.json root is not an object"]
    for key in ("binding", "executor"):
        if key in manifest and not isinstance(manifest[key], dict):
            problems.append(f"manifest.{key} is not an object")
    if isinstance(manifest.get("binding"), dict) and "frozen_plan_digest" in manifest["binding"] and not isinstance(manifest["binding"]["frozen_plan_digest"], str):
        problems.append("manifest.binding.frozen_plan_digest is not a string")
    if isinstance(manifest.get("executor"), dict) and "sha256" in manifest["executor"] and not isinstance(manifest["executor"]["sha256"], str):
        problems.append("manifest.executor.sha256 is not a string")
    if "ports" not in manifest:
        problems.append("manifest.ports is missing")
        return problems
    ports = manifest["ports"]
    if not isinstance(ports, dict):
        problems.append("manifest.ports is not an object")
        return problems
    if not ports:
        problems.append("manifest.ports is empty — vacuous replay closure is forbidden")
        return problems
    for row_key, port in ports.items():
        label = f"manifest.ports[{row_key!r}]"
        if not isinstance(port, dict):
            problems.append(f"{label} is not an object")
            continue
        port_path = port.get("port_path_in_producer_repo")
        if ec.strict_relpath(port_path) is None:
            problems.append(f"{label}.port_path_in_producer_repo is not a strict contained relative path")
        for pin_key in ("buggy_mm_sha256", "fixed_mm_sha256"):
            pin = port.get(pin_key)
            if not isinstance(pin, str) or len(pin) != 64 or any(c not in "0123456789abcdef" for c in pin):
                problems.append(f"{label}.{pin_key} is not lowercase hex sha256 text")
    return problems


def verify_z3_runtime(z3_lib: Path) -> dict:
    input_status, problem = _input_file_status(z3_lib, "z3 lib")
    if input_status == "missing":
        return {"status": "not_established", "reason": f"z3 lib absent: {z3_lib}"}
    if input_status == "invalid":
        return {"status": "invalid", "problem": problem}
    digest, read_problem = sha256_input_file(z3_lib, "z3 lib")
    if read_problem is not None:
        return {"status": "invalid", "problem": read_problem}
    return {
        "status": "verified" if digest == Z3_LIB_SHA256 else "diverged",
        "expected_sha256": Z3_LIB_SHA256,
        "actual_sha256": digest,
        "public_channel": f"Z3Prover/z3 release z3-4.14.1 asset {Z3_RELEASE_ASSET} member bin/libz3.so",
    }


def verify_ports(repo: Path, manifest: dict) -> dict:
    rows = {}
    verified = diverged = missing = 0
    for row_key, port in sorted(manifest["ports"].items()):
        port_dir = repo / port["port_path_in_producer_repo"]
        entry = {"port_path": port["port_path_in_producer_repo"], "checks": {}}
        ok = True
        for fname, pin_key in (("buggy.mm", "buggy_mm_sha256"), ("fixed.mm", "fixed_mm_sha256")):
            fpath = port_dir / fname
            pin = port.get(pin_key)
            input_status, input_problem = _input_file_status(fpath, f"port input {row_key}/{fname}")
            if input_status != "ok":
                if input_status == "missing":
                    entry["checks"][fname] = {"status": "missing"}
                    missing += 1
                else:
                    entry["checks"][fname] = {"status": "invalid", "problem": input_problem}
                    diverged += 1
                ok = False
                continue
            digest, read_problem = sha256_input_file(fpath, f"port input {row_key}/{fname}")
            if read_problem is not None:
                entry["checks"][fname] = {"status": "invalid", "problem": read_problem}
                ok = False
                diverged += 1
                continue
            match = digest == pin
            entry["checks"][fname] = {"status": "verified" if match else "diverged", "pin": pin, "actual": digest}
            if not match:
                ok = False
                diverged += 1
        rows[row_key] = {"status": "verified" if ok else "diverged", **entry}
        if ok:
            verified += 1
    return {
        "rows": rows,
        "summary": {"verified_rows": verified, "diverged_or_missing_rows": diverged + missing, "total": len(manifest["ports"])},
    }


def replay_row(executor: Path, mm_file: Path, timeout: int) -> dict:
    """Run `executor verify --json case.mm` in a clean temporary cwd."""
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "case.mm"
        mm_bytes, read_problem = read_input_bytes(mm_file, f"replay input {mm_file.name}")
        if read_problem is not None:
            return {"status": "not_established", "reason": read_problem}
        case.write_bytes(mm_bytes)
        try:
            proc = subprocess.run(
                [str(executor), "verify", "--json", "case.mm"],
                cwd=td, capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"status": "not_established", "reason": "executor timeout"}
        except OSError:
            return {"status": "not_established", "reason": "executor invocation failed"}
        try:
            out = strict_json_loads_bytes(proc.stdout or b"{}", "executor output")
        except ValueError as exc:
            return {"status": "not_established", "reason": str(exc), "exit_code": proc.returncode}
        if not isinstance(out, dict):
            return {"status": "not_established", "reason": "executor output JSON top-level is not an object", "exit_code": proc.returncode}
        return {
            "status": "executed",
            "exit_code": proc.returncode,
            "verify_status": out.get("status"),
            "reason": str(out.get("reason"))[:200],
        }


def verdict_from_replay(replay: dict) -> str:
    """Map single-file `verify --json` status to the row verdict vocabulary.

    The invocation contract is one .mm file per invocation; the output schema
    is the single-atom form with a top-level `status` (`success`/`failed`).
    """
    if replay.get("status") != "executed":
        return "not_established"
    vs = replay.get("verify_status")
    if vs == "success":
        return "proven"
    if vs == "failed":
        return "refuted"
    return "not_established"


def _write_report(report_out: Path, report: dict) -> None:
    """Shared report write for the early-error and final paths — the two
    sites can never diverge. Exact bytes: UTF-8 json.dumps(report, indent=2),
    no trailing newline. Non-finite output is refused so emitted bytes always
    round-trip through the strict JSON input parser."""
    payload = json.dumps(report, indent=2, allow_nan=False).encode("utf-8")
    strict_json_loads_bytes(payload, "generated replay reconstruction report")
    ec.write_bytes_once_or_identical(report_out, payload)


def parse_artifact_row_reference(reference) -> str | None:
    """Parse the canonical `rows[id=ID,run=N]` reference into sidecar `ID/runN` form."""
    if not isinstance(reference, str):
        return None
    match = ARTIFACT_ROW_REFERENCE_RE.fullmatch(reference)
    if match is None:
        return None
    return f"{match.group(1)}/run{match.group(2)}"


def validate_recorded_row_coverage(recorded_rows: list[dict], ports: dict) -> list[str]:
    """Fail closed on recorded rows that cannot exactly enter replay comparison.

    Missing port-side coverage remains a not-established closure condition rather
    than an input-validation problem; this validator closes the other direction:
    every recorded row must parse exactly once and have a sidecar port.
    """
    problems: list[str] = []
    seen: dict[str, int] = {}
    for index, row in enumerate(recorded_rows):
        label = f"recorded measurement row {index}"
        reference = row.get("baseline_label_reference", {}).get("artifact_row_reference")
        row_id = parse_artifact_row_reference(reference)
        if row_id is None:
            problems.append(f"{label} artifact_row_reference is malformed or unparseable")
            continue
        if row_id in seen:
            problems.append(f"{label} duplicates recorded row id {row_id} first seen at row {seen[row_id]}")
            continue
        seen[row_id] = index
        if row_id not in ports:
            problems.append(f"{label} recorded row id {row_id} has no sidecar port")
    return problems


def _load_recorded_rows(round_dir: Path) -> tuple[list[dict], list[str]]:
    problems: list[str] = []
    recorded_rows: list[dict] = []
    try:
        report_files = sorted(round_dir.glob("report.*.json"))
    except OSError as exc:
        detail = exc.strerror or str(exc)
        return [], [f"round directory unreadable while enumerating recorded reports: {detail}"]
    for rf in report_files:
        input_status, input_problem = _input_file_status(rf, f"recorded report {rf.name}")
        if input_status != "ok":
            problems.append(input_problem or f"recorded report {rf.name} unreadable")
            continue
        raw, read_problem = read_input_bytes(rf, f"recorded report {rf.name}")
        if read_problem is not None:
            problems.append(read_problem)
            continue
        try:
            parsed = strict_json_loads_bytes(raw, f"recorded report {rf.name}")
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if not isinstance(parsed, dict) or not isinstance(parsed.get("rows"), list):
            problems.append(f"recorded report {rf.name} does not have an object root with a rows array")
            continue
        for index, row in enumerate(parsed["rows"]):
            if not isinstance(row, dict):
                problems.append(f"recorded report {rf.name} row {index} is not an object")
                continue
            reference = row.get("baseline_label_reference")
            if not isinstance(reference, dict):
                problems.append(f"recorded report {rf.name} row {index} baseline_label_reference is not an object")
                continue
            if not isinstance(reference.get("artifact_row_reference"), str):
                problems.append(f"recorded report {rf.name} row {index} artifact_row_reference is not a string")
                continue
            if not isinstance(reference.get("buggy_outcome"), str) or not isinstance(reference.get("fixed_outcome"), str):
                problems.append(f"recorded report {rf.name} row {index} outcomes are not strings")
                continue
            if reference["buggy_outcome"] not in BASELINE_OUTCOMES or reference["fixed_outcome"] not in BASELINE_OUTCOMES:
                problems.append(f"recorded report {rf.name} row {index} outcomes are outside the measurement outcome vocabulary")
                continue
            recorded_rows.append(row)
    return recorded_rows, problems


def close_round(repo: Path, round_dir: Path, executor: Path, report_out: Path, rows_only: list, timeout: int) -> int:
    round_name = round_dir.name
    report = {"round": round_name, "schema": SCHEMA, "boundary": BOUNDARY}

    target_problem = _report_target_problem(repo, round_dir, report_out)
    if target_problem is not None:
        _print_controlled_error(round_name, "write_refused", [target_problem])
        return 2

    if not _path_within(round_dir, repo):
        _print_controlled_error(round_name, "invalid", ["round directory escapes the repository root"])
        return 1

    round_input_status, round_input_problem = _input_dir_status(round_dir, "round directory")
    if round_input_status == "invalid":
        return _write_invalid_report(report_out, report, [round_input_problem or "round directory input invalid"])

    manifest_path = round_dir / "replay_sidecar_manifest.json"
    manifest_input_status, manifest_input_problem = _input_file_status(manifest_path, "replay_sidecar_manifest.json")
    if manifest_input_status == "invalid":
        return _write_invalid_report(report_out, report, [manifest_input_problem or "manifest input invalid"])
    if manifest_input_status == "missing":
        report["status"] = "not_established"
        report["reason"] = "replay_sidecar_manifest.json absent"
        _write_report(report_out, report)
        return 1

    manifest_raw, manifest_read_problem = read_input_bytes(manifest_path, "replay_sidecar_manifest.json")
    if manifest_read_problem is not None:
        return _write_invalid_report(report_out, report, [manifest_read_problem])
    try:
        manifest = strict_json_loads_bytes(manifest_raw, "replay_sidecar_manifest.json")
    except ValueError as exc:
        return _write_invalid_report(report_out, report, [str(exc)])
    shape_problems = _validate_manifest_shape(manifest)
    if shape_problems:
        return _write_invalid_report(report_out, report, shape_problems)

    report["frozen_plan_digest"] = manifest.get("binding", {}).get("frozen_plan_digest")
    report["executor_pin_sha256"] = manifest.get("executor", {}).get("sha256")

    z3_root = repo / "z3-runtime"
    z3_result = verify_z3_runtime(z3_root / "lib" / "libz3.so") if os.path.lexists(os.fspath(z3_root)) else {"status": "not_established", "reason": "no local z3-runtime; supply via --z3 check separately"}
    report["z3_runtime"] = z3_result

    ports = verify_ports(repo, manifest)
    report["ports"] = ports

    executor_status, executor_problem = _input_file_status(executor, "executor")
    if executor_status == "invalid":
        return _write_invalid_report(report_out, report, [executor_problem or "executor input invalid"])
    executor_actual = None
    if executor_status == "ok":
        executor_actual, executor_read_problem = sha256_input_file(executor, "executor")
        if executor_read_problem is not None:
            return _write_invalid_report(report_out, report, [executor_read_problem])
    report["executor"] = {
        "path": str(executor),
        "pin_sha256": EXECUTOR_PIN_SHA256,
        "actual_sha256": executor_actual,
        "byte_identity": "match" if executor_actual == EXECUTOR_PIN_SHA256 else "rebuilt_non_identical",
    }

    recorded_rows, recorded_problems = _load_recorded_rows(round_dir)
    if recorded_problems:
        return _write_invalid_report(report_out, report, recorded_problems)
    coverage_problems = validate_recorded_row_coverage(recorded_rows, manifest["ports"])
    if coverage_problems:
        return _write_invalid_report(report_out, report, coverage_problems)

    row_results = {}
    reproduced = diverged = not_established = 0
    if recorded_rows and executor_status == "ok":
        for row in recorded_rows:
            ref = row.get("baseline_label_reference", {}).get("artifact_row_reference", "")
            row_id = parse_artifact_row_reference(ref)
            if row_id is None or row_id not in manifest["ports"]:
                continue
            if rows_only and row_id not in rows_only:
                continue
            port = manifest["ports"][row_id]
            port_dir = repo / port["port_path_in_producer_repo"]
            expected = {
                "buggy": row.get("baseline_label_reference", {}).get("buggy_outcome"),
                "fixed": row.get("baseline_label_reference", {}).get("fixed_outcome"),
            }
            rowres = {"expected": expected, "variants": {}}
            row_ok = True
            evidence_diverged = False
            for variant in ("buggy", "fixed"):
                mm = port_dir / f"{variant}.mm"
                input_status, input_problem = _input_file_status(mm, f"replay input {row_id}/{variant}.mm")
                if input_status != "ok":
                    rowres["variants"][variant] = {"status": "not_established", "reason": "mm absent" if input_status == "missing" else input_problem}
                    row_ok = False
                    continue
                replay = replay_row(executor, mm, timeout)
                verdict = verdict_from_replay(replay)
                exp = expected[variant]
                match = verdict == exp
                rowres["variants"][variant] = {"replay": replay.get("status"), "verdict": verdict, "expected": exp, "match": match}
                if not match:
                    row_ok = False
                    if replay.get("status") == "executed" and verdict in ("proven", "refuted"):
                        evidence_diverged = True
            if row_ok:
                rowres["status"] = "reproduced"
            elif evidence_diverged:
                rowres["status"] = "diverged"
            else:
                rowres["status"] = "not_established"
            row_results[row_id] = rowres
            if rowres["status"] == "reproduced":
                reproduced += 1
            elif rowres["status"] == "diverged":
                diverged += 1
            else:
                not_established += 1
    ports_keys = set(manifest["ports"].keys())
    replayed_keys = set(row_results.keys())
    report["replay_rows"] = row_results
    report["replay_summary"] = {"reproduced": reproduced, "diverged": diverged, "not_established": not_established}
    report["replay_coverage"] = {
        "port_rows_total": len(ports_keys),
        "rows_replayed": len(replayed_keys),
        "port_rows_without_recorded_report_row": sorted(ports_keys - replayed_keys),
        "note": "rows absent from all report.*.json cohort files cannot be replay-compared; absence is disclosed, never silently dropped",
    }
    report["witness_verification"] = {
        "status": "not_implemented",
        "reason": "vacuity witness regeneration requires witness-capture semantics beyond verdict-level replay; deferred as honest boundary rather than partial silent implementation",
    }

    ports_ok = ports["summary"]["diverged_or_missing_rows"] == 0
    z3_ok = z3_result.get("status") in ("verified", "not_established")
    replay_complete = len(replayed_keys) == len(ports_keys) and not_established == 0
    if diverged or not ports_ok or not z3_ok:
        closure_status = "fail_closed"
    elif not replay_complete:
        closure_status = "not_established"
    else:
        closure_status = "compared"
    report["closure_status"] = closure_status
    report["closure_detail"] = {
        "ports_complete": ports_ok,
        "z3_status": z3_result.get("status"),
        "replay_divergences": diverged,
        "note": "closure compares re-execution verdicts against recorded rows; it does not validate measurement correctness",
    }
    _write_report(report_out, report)
    print(json.dumps({"round": round_name, "closure_status": report["closure_status"], "replay_summary": report["replay_summary"], "ports": ports["summary"]}, indent=1, allow_nan=False))
    return 0 if report["closure_status"] == "compared" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Consumer-side replay sidecar reconstruction and closure validation")
    parser.add_argument("--repo", default=".", help="mumei-demo checkout root")
    parser.add_argument("--round", required=True, help="evidence/iteration2/roundN")
    parser.add_argument("--executor", required=True, help="path to rebuilt mumei executor binary")
    parser.add_argument("--report", required=True, help="output report JSON path")
    parser.add_argument("--rows", nargs="*", default=[], help="restrict replay to row ids (e.g. GO03-D06/run1)")
    parser.add_argument("--timeout", type=int, default=120)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return close_round(Path(args.repo), Path(args.repo) / args.round, Path(args.executor), Path(args.report), args.rows, args.timeout)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError, ValueError) as exc:
        round_name = Path(args.round).name
        _print_controlled_error(round_name, "write_refused", [str(exc)])
        return 2


if __name__ == "__main__":
    sys.exit(main())
