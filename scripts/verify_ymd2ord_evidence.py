#!/usr/bin/env python3
"""Consumer re-check for the `_ymd2ord` migration evidence slice."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
PACK = FIXTURE / "evidence" / "pack.json"
CHECKER = ROOT / "scripts" / "check_ymd2ord_golden_path.py"
SCHEMA = "mumei-demo.ymd2ord-consumer-recheck/v0"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def find_mumei(root: Path) -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend(
        [
            root.parent / "mumei" / "target" / "release" / "mumei",
            root.parent / "mumei" / "target" / "debug" / "mumei",
        ]
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("mumei")


def verify_contract(root: Path) -> dict:
    binary = find_mumei(root)
    target = root / "scenarios" / "real_migration_ymd2ord" / "mumei" / "ymd2ord.mm"
    if binary is None:
        return {
            "name": "mumei_verification",
            "edge_class": "finite_observation",
            "status": "not_established",
            "detail": "no mumei binary was available to the consumer",
        }
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [binary, "verify", str(target), "--json"],
            cwd=tmp,
            text=True,
            capture_output=True,
            check=False,
            timeout=60,
        )
    return {
        "name": "mumei_verification",
        "edge_class": "finite_observation",
        "status": "established" if proc.returncode == 0 else "failed",
        "detail": "consumer re-ran mumei verify on the digest-pinned .mm artifact"
        if proc.returncode == 0
        else (proc.stderr or proc.stdout).strip()[:500],
    }


def verify_mutation_controls(root: Path) -> dict:
    binary = find_mumei(root)
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    base = fixture / "mumei" / "ymd2ord.mm"
    matrix_path = fixture / "mutation_controls.json"
    if binary is None:
        return {
            "name": "mutation_controls",
            "edge_class": "finite_observation",
            "status": "not_established",
            "detail": "no mumei binary was available to rerun mutation controls",
        }
    try:
        matrix = load_json(matrix_path)
        text = base.read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "name": "mutation_controls",
            "edge_class": "finite_observation",
            "status": "failed",
            "detail": f"mutation matrix unreadable: {exc}",
        }
    mismatches = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for mutation in matrix.get("mutations", []):
            old = mutation["old"]
            if old not in text:
                mismatches.append(f"{mutation['id']}: pattern absent")
                continue
            probe = tmp_path / f"{mutation['id']}.mm"
            probe.write_text(text.replace(old, mutation["new"], 1), encoding="utf-8")
            proc = subprocess.run(
                [binary, "verify", str(probe), "--json"],
                cwd=tmp_path,
                text=True,
                capture_output=True,
                check=False,
                timeout=60,
            )
            if mutation["expected"] == "rejected" and proc.returncode == 0:
                mismatches.append(f"{mutation['id']}: should-reject mutation verified")
            elif mutation["expected"] == "accepted_fidelity_gap" and proc.returncode != 0:
                mismatches.append(f"{mutation['id']}: known insensitive mutation unexpectedly failed")
            elif mutation["expected"] not in {"rejected", "accepted_fidelity_gap"}:
                mismatches.append(f"{mutation['id']}: unknown expectation")
    return {
        "name": "mutation_controls",
        "edge_class": "finite_observation",
        "status": "established" if not mismatches else "failed",
        "detail": "consumer reran the pinned mutation-control matrix"
        if not mismatches
        else "; ".join(mismatches)[:500],
    }


def recheck(root: Path = ROOT) -> dict:
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    pack_path = fixture / "evidence" / "pack.json"
    errors: list[str] = []
    try:
        pack = load_json(pack_path)
    except (OSError, json.JSONDecodeError) as exc:
        pack = {}
        errors.append(f"evidence pack unreadable: {exc}")
    if pack.get("schema") != "mumei-demo.ymd2ord-evidence-pack/v0":
        errors.append("unexpected evidence pack schema")

    artifact_results = []
    for artifact in pack.get("artifacts", []):
        path = root / artifact["path"]
        result = {
            "name": artifact["id"],
            "edge_class": artifact["edge_class"],
            "status": "established",
            "detail": "consumer recomputed the artifact sha256",
        }
        if artifact.get("role"):
            result["role"] = artifact["role"]
        if artifact.get("role") == "provenance_only" and artifact.get("adoption_evidence") is not False:
            result["status"] = "failed"
            result["detail"] = "provenance-only artifact is incorrectly marked as adoption evidence"
            errors.append(f"provenance-only artifact marked as adoption evidence: {artifact['id']}")
        if not path.is_file():
            result["status"] = "failed"
            result["detail"] = "artifact missing"
            errors.append(f"artifact missing: {artifact['path']}")
        else:
            actual = sha256(path)
            if actual != artifact.get("sha256"):
                result["status"] = "failed"
                result["detail"] = "sha256 mismatch"
                errors.append(f"sha256 mismatch: {artifact['path']}")
        artifact_results.append(result)

    checker_path = root / "scripts" / "check_ymd2ord_golden_path.py"
    checker_proc = subprocess.run(
        [sys.executable, str(checker_path)],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    fixture_check = {
        "name": "fixture_checker_and_host_observations",
        "edge_class": "finite_observation",
        "status": "established" if checker_proc.returncode == 0 else "failed",
        "detail": "consumer reran deterministic requirement and host-observation checks"
        if checker_proc.returncode == 0
        else (checker_proc.stderr or checker_proc.stdout).strip()[:500],
    }
    if checker_proc.returncode != 0:
        errors.append("fixture checker failed")

    verification = verify_contract(root)
    if verification["status"] == "failed":
        errors.append("consumer mumei verification failed")

    mutations = verify_mutation_controls(root)
    if mutations["status"] == "failed":
        errors.append("consumer mutation-control re-check failed")

    gaps = [
        {
            "name": "host_semantic_equivalence",
            "edge_class": "not_established",
            "detail": "finite host observations and contract verification do not establish whole-domain host semantic equivalence",
        },
        {
            "name": "business_domain_adequacy",
            "edge_class": "not_established",
            "detail": "domain adequacy requires human/external evidence; mathematics does not establish it",
        },
        {
            "name": "years_before_1970",
            "edge_class": "not_established",
            "detail": "the reviewed first contract domain starts at year 1970; earlier years remain needs_review",
        },
        {
            "name": "constructor_month_invariant_correspondence",
            "edge_class": "assumed_correspondence",
            "detail": "month validity is a caller assumption informed by normal host construction, not an independently established private-method invariant",
        },
        {
            "name": "invalid_date_host_behavior",
            "edge_class": "unsupported",
            "detail": "the reviewed contract deliberately excludes invalid dates rather than claiming host behavior for them",
        },
    ]
    edges = artifact_results + [fixture_check, verification, mutations]
    return {
        "schema": SCHEMA,
        "candidate": "dateutil.tz._tzfile._CalendarOffset._ymd2ord",
        "ok": not errors,
        "errors": errors,
        "edges": edges,
        "edges_not_established": gaps,
        "summary": {
            "established": sum(edge["status"] == "established" for edge in edges),
            "failed": sum(edge["status"] == "failed" for edge in edges),
            "not_established": sum(edge["status"] == "not_established" for edge in edges) + len(gaps),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = recheck()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for edge in report["edges"]:
            print(f"{edge['status']} [{edge['edge_class']}] {edge['name']}: {edge['detail']}")
        print("not established:")
        for gap in report["edges_not_established"]:
            print(f"- {gap['name']}: {gap['detail']}")
        print(f"overall: {'PASS' if report['ok'] else 'FAIL'}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
