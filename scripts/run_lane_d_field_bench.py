#!/usr/bin/env python3
"""Measure Lane D's frozen historical bug-fix pairs without an LLM."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .mumei_verify import classify
else:
    from mumei_verify import classify

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ("buggy", "fixed")
STAGES = ("audit", "extract_spec", "mumei_verify_automatic", "mumei_verify_manual")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", type=Path, default=None, required=True,
                        help="Path to the built Mumei binary")
    parser.add_argument("--mumei-agent-bin", type=Path, default=None, required=True,
                        help="Path to the installed mumei-agent entry point")
    parser.add_argument("--output", type=Path, default=None, required=True,
                        help="Path for the raw JSON measurement")
    return parser


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def revision(path: Path, *, excluded_root: Path | None = None) -> str | None:
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel", "HEAD"],
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    top_level, head = proc.stdout.splitlines()
    if excluded_root is not None and Path(top_level).resolve() == excluded_root.resolve():
        return None
    return head


def child_environment(work: Path, mumei_bin: Path) -> dict[str, str]:
    loader_paths = {
        name: os.environ[name] for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH")
        if name in os.environ
    }
    return {
        **loader_paths,
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "UTC",
        "HOME": str(work),
        "PYTHONHASHSEED": "0",
        "PYTHON_DOTENV_DISABLED": "1",
        "LLM_API_KEY": "",
        "OPENAI_API_KEY": "",
        "MUMEI_BIN": str(mumei_bin),
    }


def run_command(command: list[str], cwd: Path, env: dict, workspace: Path) -> dict:
    started = time.monotonic()
    stdout = stderr = ""
    status, exit_code = "exited", None
    try:
        proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=60, check=False)
        stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as error:
        status = "timeout"
        stdout = (error.stdout or b"").decode("utf-8", errors="replace")
        stderr = (error.stderr or b"").decode("utf-8", errors="replace")
    except OSError as error:
        status = "startup_failed"
        stderr = f"{type(error).__name__}: {error.strerror}"
    elapsed = round(time.monotonic() - started, 6)
    return {
        "process_status": status,
        "exit_code": exit_code,
        "seconds": elapsed,
        "stdout": stdout.replace(str(workspace), "<workspace>"),
        "stderr": stderr.replace(str(workspace), "<workspace>"),
    }


def json_object(text: str) -> dict | None:
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        return None
    return result if isinstance(result, dict) else None


def score_audit(case: dict, audit: dict, filename: str) -> dict:
    report = json_object(audit["stdout"])
    findings = report.get("findings") if report is not None else None
    if (audit["process_status"] != "exited" or audit["exit_code"] not in (0, 1, 2)
            or not isinstance(findings, list)
            or not all(isinstance(row, dict) for row in findings)
            or not isinstance(report.get("spec_extracted"), bool)):
        return {"status": "unscorable", "finding_count": None,
                "matching_defect_findings": None, "other_verified_code_findings": None,
                "spec_extracted": None, "target_clauses": None}
    code_findings = [
        row for row in findings if row.get("category") == "code"
        and row.get("evidence_tier") == "verified_defect_evidence"
    ]
    target = re.compile(rf"\b{re.escape(case['target_function'])}\b", re.IGNORECASE)
    mechanism = re.compile(case["defect_message_pattern"], re.IGNORECASE)
    matching = [
        row for row in code_findings
        if Path(str(row.get("source_file", ""))).name == filename
        and target.search(str(row.get("message", "")))
        and mechanism.search(str(row.get("message", "")))
    ]
    provenance = (report.get("spec_provenance") or {}).get(case["target_function"])
    return {
        "status": "scored" if matching or (audit["exit_code"] != 2 and report["spec_extracted"]) else "unscorable",
        "finding_count": len(findings),
        "matching_defect_findings": len(matching),
        "other_verified_code_findings": len(code_findings) - len(matching),
        "spec_extracted": report["spec_extracted"],
        "extraction_status": report.get("extraction_status"),
        "verification_status": report.get("verification_status"),
        "errors": report.get("errors", []),
        "target_clauses": provenance,
    }


def score_extraction(process: dict, text: str) -> dict:
    spec = json_object(text)
    atoms = spec.get("atoms") if spec is not None else None
    if process["process_status"] != "exited" or process["exit_code"] != 0:
        reason = (process["stderr"].strip().splitlines() or [
            f"exit {process['exit_code']}" if process["process_status"] == "exited"
            else process["process_status"]
        ])[-1]
    elif not isinstance(atoms, list) or not all(
        isinstance(atom, dict) and all(isinstance(atom.get(key, []), list)
                                      for key in ("requires", "ensures"))
        for atom in atoms
    ):
        reason = "missing or invalid forge atoms"
    elif not atoms:
        reason = "no forge atoms"
    else:
        return {
            "status": "extracted",
            "counts": {"atoms": len(atoms), **{
                key: sum(len(atom.get(key, [])) for atom in atoms)
                for key in ("requires", "ensures")
            }},
            "forge_spec": spec,
        }
    return {"status": "extraction_failed", "reason": reason, "counts": None}


def verify_modules(modules: list[Path], cwd: Path, env: dict,
                   workspace: Path, mumei_bin: Path, unavailable: str) -> dict:
    checked = []
    for index, path in enumerate(modules):
        run_dir = cwd / f"verify-{index}"
        run_dir.mkdir()
        source = path.read_text(encoding="utf-8")
        (run_dir / "module.mm").write_text(source, encoding="utf-8")
        proc = run_command([str(mumei_bin), "verify", "module.mm", "--json"],
                           run_dir, env, workspace)
        report = json_object(proc["stdout"])
        result = classify(report, proc["exit_code"])
        if result["outcome"] == "proven" and not (
            report.get("verified") or (report.get("atom") and report.get("outcome_class") == "passed")
        ):
            result = {"outcome": "inconclusive", "status": "no_items_verified"}
        checked.append({"name": path.name, "source": source, "result": result, **proc})
    return {
        "status": "attempted" if checked else unavailable,
        "seconds": round(sum(row["seconds"] for row in checked), 6) if checked else None,
        "modules": checked,
    }


def run_variant(case: dict, variant: str, corpus: Path, workspace: Path,
                agent_bin: Path, mumei_bin: Path) -> dict:
    work = workspace / f"{case['case_id']}-{variant}"
    work.mkdir()
    env = child_environment(work, mumei_bin)
    src = corpus / case[f"{variant}_file"]
    shutil.copyfile(src, work / src.name)
    audit = run_command([str(agent_bin), "audit", "--code-file", src.name, "--language",
                         case["language"], "--json"], work, env, workspace)
    extract = run_command([str(agent_bin), "extract-spec", "--code-file", src.name,
                            "--code-language", case["language"], "--output", "spec.json"],
                           work, env, workspace)
    spec_path = work / "spec.json"
    spec_text = spec_path.read_text(encoding="utf-8", errors="replace") if spec_path.is_file() else ""
    extract.update(score_extraction(extract, spec_text))
    audit.update(score_audit(case, audit, src.name))
    automatic = verify_modules(
        sorted(work.glob("*.mm")), work, env, workspace, mumei_bin,
        "extraction_failed" if extract["status"] == "extraction_failed" else "not_produced",
    )
    manual_path = case.get("human_contracts", {}).get(variant)
    # Use a distinct verification directory even if an automatic module was emitted.
    manual_dir = work / "manual"
    manual_dir.mkdir()
    manual = verify_modules([corpus / manual_path] if manual_path else [], manual_dir,
                            env, workspace, mumei_bin, "out_of_profile")
    return {
        "input_sha256": digest(src),
        "audit": audit,
        "extract_spec": extract,
        "mumei_verify_automatic": automatic,
        "mumei_verify_manual": manual,
    }


def summarize(rows: list[dict]) -> dict:
    detection, human = {}, {}
    audit_extracted = extraction_successes = outside = 0
    clause_counts = dict.fromkeys(("atoms", "requires", "ensures"), 0)
    audit_clauses = dict.fromkeys(("requires", "ensures"), 0)
    audit_nonplaceholder = audit_clauses.copy()
    failures = {}
    by_stage = {stage: [] for stage in STAGES}
    for row in rows:
        case_id = row["case_id"]
        buggy, fixed = (row["variants"][variant] for variant in VARIANTS)
        detection[case_id] = {
            "buggy_audit_status": buggy["audit"]["status"],
            "detected": bool(buggy["audit"]["matching_defect_findings"]),
            "fixed_audit_status": fixed["audit"]["status"],
            "fixed_false_alarms": fixed["audit"]["matching_defect_findings"]
            if fixed["audit"]["status"] == "scored" else None,
            "other_fixed_verified_code_findings": fixed["audit"]["other_verified_code_findings"],
        }
        outside += row["profile_expectation"] == "out_of_profile"
        for result in (buggy, fixed):
            audit_extracted += result["audit"]["spec_extracted"] is True
            target_clauses = result["audit"]["target_clauses"] or {}
            for key in audit_clauses:
                entries = target_clauses.get(key, [])
                audit_clauses[key] += len(entries)
                audit_nonplaceholder[key] += sum(
                    str(entry.get("clause", "")).strip().lower() not in ("", "true")
                    for entry in entries
                )
            extract = result["extract_spec"]
            for stage in STAGES:
                if result[stage]["seconds"] is not None:
                    by_stage[stage].append(result[stage]["seconds"])
            if extract["status"] == "extracted":
                extraction_successes += 1
                for key in clause_counts:
                    clause_counts[key] += extract["counts"][key]
            else:
                reason = extract["reason"]
                failures[reason] = failures.get(reason, 0) + 1
        fixed_modules = fixed["mumei_verify_manual"]["modules"]
        human[case_id] = {
            "status": fixed_modules[0]["result"]["outcome"] if fixed_modules else "not_measured_out_of_profile",
            "authored_clauses": ({
                key: len(re.findall(rf"^\s*{key}:", fixed_modules[0]["source"], re.MULTILINE))
                for key in ("requires", "ensures", "invariant")
            } if fixed_modules else None),
            "reused_automatic_clauses": 0 if fixed_modules else None,
            "auto_audit_target_clauses": fixed["audit"]["target_clauses"],
            "notes": row["expected_human_contract_notes"],
        }
    return {
        "real_bug_detection": {
            "detected": sum(case["detected"] for case in detection.values()),
            "total": len(rows),
            "buggy_unscorable_cases": sum(case["buggy_audit_status"] == "unscorable" for case in detection.values()),
            "fixed_unscorable_cases": sum(case["fixed_audit_status"] == "unscorable" for case in detection.values()),
            "fixed_cases_with_false_alarms": sum((case["fixed_false_alarms"] or 0) > 0 for case in detection.values()),
            "fixed_false_alarm_findings": sum(case["fixed_false_alarms"] or 0 for case in detection.values()),
            "per_case": detection,
        },
        "automatic_spec_generation": {
            "extract_spec_extracted_variants": extraction_successes,
            "total_variants": 2 * len(rows),
            "extracted_clause_counts": clause_counts,
            "extraction_failed_variants": sum(failures.values()),
            "failure_reasons": failures,
            "audit_spec_extracted_variants": audit_extracted,
            "audit_target_clause_counts": audit_clauses,
            "audit_target_nonplaceholder_clause_counts": audit_nonplaceholder,
            "out_of_profile_cases": outside,
        },
        "human_editing_required": human,
        "verification_time_seconds": {
            "total": round(sum(sum(values) for values in by_stage.values()), 6),
            "by_stage": {key: {"attempted_variants": len(values),
                               "seconds": round(sum(values), 6) if values else None}
                         for key, values in by_stage.items()},
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    mumei_bin, agent_bin = args.mumei_bin.absolute(), args.mumei_agent_bin.absolute()
    for binary in (mumei_bin, agent_bin):
        if not binary.is_file() or not os.access(binary, os.X_OK):
            parser.error(f"not an executable file: {binary}")
    corpus = ROOT / "lane_d"
    manifest = corpus / "manifest.json"
    metadata = {
        "demo_head": revision(ROOT),
        "mumei_head": revision(mumei_bin.parent, excluded_root=ROOT),
        "mumei_agent_head": revision(agent_bin.parent, excluded_root=ROOT),
        "mumei_binary_sha256": digest(mumei_bin),
        "mumei_agent_entrypoint_sha256": digest(agent_bin),
        "runner_sha256": digest(Path(__file__)),
        "corpus_manifest_sha256": digest(manifest),
        "python_version": platform.python_version(),
        "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with tempfile.TemporaryDirectory(prefix="lane-d-") as temporary:
        workspace = Path(temporary)
        rows = [
            {**case, "variants": {
                variant: run_variant(case, variant, corpus, workspace, agent_bin, mumei_bin)
                for variant in VARIANTS
            }}
            for case in json.loads(manifest.read_text(encoding="utf-8"))["cases"]
        ]
    result = {
        "schema": "mumei-demo.lane-d-results/v1",
        "toolchain": metadata,
        "llm_arm": {"status": "not_measured",
                    "reason": "No LLM credentials configured for deterministic Lane D run"},
        "metrics": summarize(rows),
        "cases": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote Lane D results: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
