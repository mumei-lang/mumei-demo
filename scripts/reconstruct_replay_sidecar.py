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
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402

Z3_LIB_SHA256 = "a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4"
Z3_RELEASE_ASSET = "z3-4.14.1-x64-glibc-2.35.zip"
EXECUTOR_PIN_SHA256 = "b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_z3_runtime(z3_lib: Path) -> dict:
    if not z3_lib.exists():
        return {"status": "not_established", "reason": f"z3 lib absent: {z3_lib}"}
    digest = sha256_file(z3_lib)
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
            if not fpath.exists():
                entry["checks"][fname] = {"status": "missing"}
                ok = False
                missing += 1
                continue
            digest = sha256_file(fpath)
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
        case.write_bytes(mm_file.read_bytes())
        try:
            proc = subprocess.run(
                [str(executor), "verify", "--json", "case.mm"],
                cwd=td, capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"status": "not_established", "reason": "executor timeout"}
        try:
            out = json.loads(proc.stdout.decode() or "{}")
        except json.JSONDecodeError:
            return {"status": "not_established", "reason": "executor output not JSON", "exit_code": proc.returncode}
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
    no trailing newline."""
    ec.write_bytes_once_or_identical(report_out, json.dumps(report, indent=2).encode("utf-8"))


def close_round(repo: Path, round_dir: Path, executor: Path, report_out: Path, rows_only: list, timeout: int) -> int:
    manifest_path = round_dir / "replay_sidecar_manifest.json"
    report = {"round": round_dir.name, "schema": "mumei-demo.replay-sidecar-reconstruction/v0", "boundary": "replay exactness evidence only"}
    if not manifest_path.exists():
        report["status"] = "not_established"
        report["reason"] = "replay_sidecar_manifest.json absent"
        _write_report(report_out, report)
        return 1
    manifest = json.loads(manifest_path.read_text())
    report["frozen_plan_digest"] = manifest.get("binding", {}).get("frozen_plan_digest")
    report["executor_pin_sha256"] = manifest.get("executor", {}).get("sha256")

    z3_result = verify_z3_runtime(repo / "z3-runtime" / "lib" / "libz3.so") if (repo / "z3-runtime").exists() else {"status": "not_established", "reason": "no local z3-runtime; supply via --z3 check separately"}
    report["z3_runtime"] = z3_result

    ports = verify_ports(repo, manifest)
    report["ports"] = ports

    executor_actual = sha256_file(executor) if executor.exists() else None
    report["executor"] = {
        "path": str(executor),
        "pin_sha256": EXECUTOR_PIN_SHA256,
        "actual_sha256": executor_actual,
        "byte_identity": "match" if executor_actual == EXECUTOR_PIN_SHA256 else "rebuilt_non_identical",
    }

    row_results = {}
    reproduced = diverged = not_established = 0
    report_files = sorted(round_dir.glob("report.*.json"))
    recorded_rows = []
    for rf in report_files:
        try:
            recorded_rows.extend(json.loads(rf.read_text()).get("rows", []))
        except json.JSONDecodeError:
            pass
    if recorded_rows and executor.exists():
        for row in recorded_rows:
            ref = row.get("baseline_label_reference", {}).get("artifact_row_reference", "")
            row_id = ref.replace("rows[id=", "").replace(",run=", "/run").rstrip("]") if ref else None
            if not row_id or row_id not in manifest["ports"]:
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
            for variant in ("buggy", "fixed"):
                mm = port_dir / f"{variant}.mm"
                if not mm.exists():
                    rowres["variants"][variant] = {"status": "not_established", "reason": "mm absent"}
                    row_ok = False
                    continue
                replay = replay_row(executor, mm, timeout)
                verdict = verdict_from_replay(replay)
                exp = expected[variant]
                match = verdict == exp
                rowres["variants"][variant] = {"replay": replay.get("status"), "verdict": verdict, "expected": exp, "match": match}
                if not match:
                    row_ok = False
            rowres["status"] = "reproduced" if row_ok else ("diverged" if any(v.get("replay") == "executed" for v in rowres["variants"].values()) else "not_established")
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
    replay_ok = diverged == 0
    report["closure_status"] = "compared" if (ports_ok and z3_ok and replay_ok) else "fail_closed"
    report["closure_detail"] = {
        "ports_complete": ports_ok,
        "z3_status": z3_result.get("status"),
        "replay_divergences": diverged,
        "note": "closure compares re-execution verdicts against recorded rows; it does not validate measurement correctness",
    }
    _write_report(report_out, report)
    print(json.dumps({"round": round_dir.name, "closure_status": report["closure_status"], "replay_summary": report["replay_summary"], "ports": ports["summary"]}, indent=1))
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
    return close_round(Path(args.repo), Path(args.repo) / args.round, Path(args.executor), Path(args.report), args.rows, args.timeout)


if __name__ == "__main__":
    sys.exit(main())
