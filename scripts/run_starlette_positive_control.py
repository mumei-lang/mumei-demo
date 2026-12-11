"""Execute the pre-registered Starlette positive-control audit measurement."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = "mumei-demo.oss-positive-control-target-manifest/v0"
EXTERNAL_TIMEOUT_SECONDS = 600
TARGET_MANIFEST_SHA256 = "346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f"
PREREGISTRATION_MERGE_COMMIT = "d3ad01510538d1042823528b1f9943d5eccd577d"
VERIFICATION_STATUSES = {"verified", "refuted", "unverifiable", "no_runtime_atoms"}
FUNCTION_VERIFICATION_STATUSES = {"verified", "refuted", "unverifiable", "blocked"}
CONCLUSIVE_VERIFICATION_STATUSES = {"verified", "refuted"}
SOLVER_ENVIRONMENT_MARKERS = ("timeout", "timed out", "deadline exceeded")
SOLVER_INCONCLUSIVE_MARKERS = (
    "mumei verify failed",
    "status=unknown",
    "solver unknown",
    "z3 unknown",
    "input_error",
    "inconclusive",
)


class ProtocolError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reject_non_json_constant(value: str) -> None:
    raise ValueError(f"non-JSON constant {value}")


def strict_json(path: Path) -> dict:
    def no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ProtocolError(f"duplicate JSON key in {path}: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates, parse_constant=reject_non_json_constant)
    except ValueError as exc:
        raise ProtocolError(f"malformed JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ProtocolError(f"JSON root must be object: {path}")
    return value


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def run_capture(argv: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(argv, cwd=cwd, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise ProtocolError(f"command failed: {' '.join(argv)}: {completed.stderr.strip()}")
    return completed.stdout.strip()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ProtocolError(message)


def validate_preregistration_merged(repo_root: Path, merge_commit: str) -> None:
    require(merge_commit == PREREGISTRATION_MERGE_COMMIT, "pre-registration merge commit is not the exact frozen commit")
    require(
        subprocess.run(
            ["git", "-C", str(repo_root), "merge-base", "--is-ancestor", merge_commit, "HEAD"],
            check=False,
        ).returncode
        == 0,
        "pre-registration merge commit is not an ancestor of the execution checkout",
    )


def lane_environment_probe(python_executable: Path) -> dict[str, bool]:
    keys = [
        "llm_api_key_absent",
        "openai_api_key_absent",
        "mumei_spec_cache_dir_empty",
        "python_dotenv_disabled",
    ]
    probe = (
        "import json, os; "
        "print(json.dumps({"
        "'llm_api_key_absent': 'LLM_API_KEY' not in os.environ, "
        "'openai_api_key_absent': 'OPENAI_API_KEY' not in os.environ, "
        "'mumei_spec_cache_dir_empty': os.environ.get('MUMEI_SPEC_CACHE_DIR') == '', "
        "'python_dotenv_disabled': os.environ.get('PYTHON_DOTENV_DISABLED') == '1'"
        "}, sort_keys=True))"
    )
    completed = subprocess.run(
        [
            "env",
            "-u",
            "LLM_API_KEY",
            "-u",
            "OPENAI_API_KEY",
            "MUMEI_SPEC_CACHE_DIR=",
            "PYTHON_DOTENV_DISABLED=1",
            str(python_executable),
            "-c",
            probe,
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        values = json.loads(completed.stdout)
    except json.JSONDecodeError:
        values = {}
    if completed.returncode != 0 or not isinstance(values, dict) or set(values) != set(keys):
        return dict.fromkeys(keys, False)
    return {key: values[key] is True for key in keys}


def validate_environment(args: argparse.Namespace, manifest: dict) -> dict[str, bool]:
    toolchain = manifest["toolchain"]
    mumei_agent = Path(args.mumei_agent_checkout)
    mumei_bin = Path(args.mumei_bin)
    python_executable = Path(args.python_executable)

    python_version = run_capture([str(python_executable), "-c", "import platform; print(platform.python_version())"])
    require(sha256_path(mumei_bin) == toolchain["mumei_binary_sha256"], "mumei binary sha256 mismatch")
    binary_version = run_capture([str(mumei_bin), "--version"])
    agent_commit = run_capture(["git", "-C", str(mumei_agent), "rev-parse", "HEAD"])
    agent_status = run_capture(["git", "-C", str(mumei_agent), "status", "--porcelain"])

    checks = {
        **lane_environment_probe(python_executable),
        "dotenv_absent_in_mumei_agent_checkout": not (mumei_agent / ".env").exists(),
        "mumei_binary_sha256_match": sha256_path(mumei_bin) == toolchain["mumei_binary_sha256"],
        "uv_lock_sha256_match": sha256_path(mumei_agent / "uv.lock") == toolchain["mumei_agent_uv_lock_sha256"],
        "pyproject_sha256_match": sha256_path(mumei_agent / "pyproject.toml") == toolchain["mumei_agent_pyproject_sha256"],
        "python_version_match": python_version == toolchain["python_version"],
    }
    require(binary_version == toolchain["mumei_version"], "mumei binary version mismatch")
    require(agent_commit == toolchain["mumei_agent_commit_sha"], "mumei-agent commit mismatch")
    require(agent_status == "", "mumei-agent checkout is not clean")
    require(all(checks.values()), "environment/toolchain pin validation failed")
    return checks


def git_object_bytes(repo: Path, commit: str, path: str) -> tuple[bytes, str]:
    blob = run_capture(["git", "-C", str(repo), "rev-parse", f"{commit}:{path}"])
    data = subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{path}"])
    return data, blob


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def extract_inputs(args: argparse.Namespace, manifest: dict, artifact_root: Path) -> dict:
    present = {p.relative_to(artifact_root).as_posix() for p in artifact_root.rglob("*") if p.is_file()}
    require(present == {"target_manifest.json"}, f"artifact root is not pre-execution clean: {sorted(present)}")

    rows = []
    license_pin = manifest["license_file"]
    license_bytes, license_blob = git_object_bytes(
        Path(args.starlette_repo), license_pin["source_commit"], license_pin["source_path"]
    )
    require(license_blob == license_pin["git_blob_sha1"], "license upstream blob mismatch")
    require(len(license_bytes) == license_pin["bytes"], "license byte count mismatch")
    require(sha256_bytes(license_bytes) == license_pin["sha256"], "license sha256 mismatch")
    write_bytes(artifact_root / license_pin["path"], license_bytes)

    for target in manifest["targets"]:
        tag_commit = run_capture(
            ["git", "-C", str(Path(args.starlette_repo)), "rev-parse", f"{target['tag']}^{{commit}}"]
        )
        require(tag_commit == target["commit_sha"], f"tag/commit mismatch: {target['tag']}")
        policy_run = next((row for row in manifest["artifact_policy"]["runs"] if row["run_id"] == target["run_id"]), None)
        require(policy_run is not None, f"missing artifact policy run for {target['run_id']}")
        input_rel = policy_run["input_dir"]
        for pin in target["files"]:
            data, blob = git_object_bytes(Path(args.starlette_repo), target["commit_sha"], pin["path"])
            require(blob == pin["git_blob_sha1"], f"input blob mismatch: {target['run_id']} {pin['path']}")
            require(len(data) == pin["bytes"], f"input byte count mismatch: {target['run_id']} {pin['path']}")
            require(sha256_bytes(data) == pin["sha256"], f"input sha256 mismatch: {target['run_id']} {pin['path']}")
            artifact_path = f"{input_rel}/{pin['path'].split('/')[-1]}"
            write_bytes(artifact_root / artifact_path, data)
            rows.append(
                {
                    "run_id": target["run_id"],
                    "artifact_path": artifact_path,
                    "source_path": pin["path"],
                    "source_commit": target["commit_sha"],
                    "upstream_git_blob_sha1": blob,
                    "bytes": len(data),
                    "sha256": sha256_bytes(data),
                }
            )

    snapshot = {
        "target_manifest_sha256": sha256_path(artifact_root / "target_manifest.json"),
        "extracted_at_utc": utc_now(),
        "extraction_method": "git-show-read-only",
        "files": rows,
    }
    write_json(artifact_root / "input_snapshot_manifest.json", snapshot)
    return snapshot


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def audit_command(args: argparse.Namespace, run_id: str, input_dir: Path, artifact_root: Path) -> str:
    return (
        "env -u LLM_API_KEY -u OPENAI_API_KEY "
        "MUMEI_SPEC_CACHE_DIR= "
        "PYTHON_DOTENV_DISABLED=1 "
        f"MUMEI_BIN={shlex.quote(str(Path(args.mumei_bin)))} "
        f"PYTHONPATH={shlex.quote(str(Path(args.mumei_agent_checkout)))} "
        f"{shlex.quote(str(Path(args.python_executable)))} -m agent audit "
        f"--code-file {shlex.quote(str(input_dir))} "
        "--language python "
        "--format json "
        f"--output {shlex.quote(str(artifact_root / f'{run_id}.audit.json'))} "
        f"--sarif-output {shlex.quote(str(artifact_root / f'{run_id}.sarif.json'))} "
        "--fail-on never "
        f"> {shlex.quote(str(artifact_root / f'{run_id}.stdout.txt'))} "
        f"2> {shlex.quote(str(artifact_root / f'{run_id}.stderr.txt'))}"
    )


def run_shell_with_timeout(command: str, cwd: Path, timeout_seconds: int) -> tuple[int, float, bool]:
    started = time.monotonic()
    process = subprocess.Popen(
        ["/bin/bash", "-c", command],
        cwd=cwd,
        start_new_session=True,
    )
    timed_out = False
    try:
        exit_code = process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGKILL)
        exit_code = process.wait()
    duration = time.monotonic() - started
    return exit_code, duration, timed_out


def execute_run(args: argparse.Namespace, artifact_root: Path, target: dict, order: int, policy_run: dict) -> dict:
    run_id = target["run_id"]
    workdir = Path(tempfile.mkdtemp(prefix=f"{run_id}-"))
    input_rel = policy_run["input_dir"]
    input_dir = artifact_root / input_rel
    require((input_dir / "formparsers.py").is_file(), "run input missing formparsers.py")
    require((input_dir / "requests.py").is_file(), "run input missing requests.py")
    for pin in target["files"]:
        data = (input_dir / pin["path"].split("/")[-1]).read_bytes()
        require(len(data) == pin["bytes"], f"vendored input byte count changed before audit: {pin['path']}")
        require(sha256_bytes(data) == pin["sha256"], f"vendored input sha256 changed before audit: {pin['path']}")
    command = audit_command(args, run_id, input_dir, artifact_root)
    exit_code, duration, timed_out = run_shell_with_timeout(command, workdir, EXTERNAL_TIMEOUT_SECONDS)
    require(not timed_out, f"external timeout exceeded for {run_id}")
    return {
        "run_id": run_id,
        "order": order,
        "command": command,
        "workdir": str(workdir),
        "input_dir": input_rel,
        "audit_json": f"{run_id}.audit.json",
        "sarif_json": f"{run_id}.sarif.json",
        "stdout": f"{run_id}.stdout.txt",
        "stderr": f"{run_id}.stderr.txt",
        "exit_code": exit_code,
        "duration_seconds": round(duration, 3),
        "external_timeout_seconds": EXTERNAL_TIMEOUT_SECONDS,
    }


def zero_llm_usage(value: object) -> bool:
    if value is None:
        return True
    return isinstance(value, dict) and type(value.get("calls")) is int and value.get("calls") == 0


def string_list(value: object) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        return None
    return list(value)


def solver_failure_bucket(finding: dict) -> str | None:
    message = finding.get("message")
    if not isinstance(message, str):
        return None
    text = normalize_candidate_text(message)
    solver_context = any(marker in text for marker in ("mumei", "z3", "solver", "verify", "verification"))
    if "mumei verify failed to start" in text or (solver_context and any(marker in text for marker in SOLVER_ENVIRONMENT_MARKERS)):
        return "environment_or_budget_failure"
    if any(marker in text for marker in SOLVER_INCONCLUSIVE_MARKERS):
        return "unsupported_or_inconclusive"
    return None


def validate_function_verification_mapping(value: object, label: str, run_id: str) -> None:
    if value is None:
        return
    require(isinstance(value, dict), f"{label} function_verification is not an object for {run_id}")
    for key, status in value.items():
        require(isinstance(key, str), f"{label} function_verification key is not a string for {run_id}")
        require(status in FUNCTION_VERIFICATION_STATUSES, f"{label} function_verification status is not recognized for {run_id}")


def validate_verification_surface(audit: dict, run_id: str) -> None:
    require(audit.get("verification_status") in VERIFICATION_STATUSES, f"audit verification status is not recognized for {run_id}")
    file_results = audit.get("file_results")
    require(isinstance(file_results, list), f"file_results is not an array for {run_id}")
    for row in file_results:
        require(isinstance(row, dict), f"file_results row is not an object for {run_id}")
        require(row.get("verification_status") in VERIFICATION_STATUSES, f"file verification status is not recognized for {run_id}")
        validate_function_verification_mapping(row.get("function_verification"), "per-file", run_id)
    directory_mapping = audit.get("function_verification")
    if directory_mapping is not None:
        require(isinstance(directory_mapping, dict), f"directory function_verification is not an object for {run_id}")
        for key, mapping in directory_mapping.items():
            require(isinstance(key, str), f"directory function_verification file key is not a string for {run_id}")
            validate_function_verification_mapping(mapping, "directory", run_id)


def function_statuses(mapping: object) -> list[str]:
    if not isinstance(mapping, dict):
        return []
    statuses = []
    for value in mapping.values():
        if isinstance(value, str):
            statuses.append(value)
        elif isinstance(value, dict):
            statuses.extend(item for item in value.values() if isinstance(item, str))
    return statuses


def non_empty_conclusive_function_projection(value: object) -> bool:
    if not isinstance(value, dict) or not value:
        return False
    return all(isinstance(status, str) and status in CONCLUSIVE_VERIFICATION_STATUSES for status in value.values())


def non_empty_conclusive_directory_projection(value: object) -> bool:
    if not isinstance(value, dict) or not value:
        return False
    return all(non_empty_conclusive_function_projection(mapping) for mapping in value.values())


def verification_conclusive_for_miss(audit: dict) -> bool:
    directory_status = audit.get("verification_status")
    if directory_status not in CONCLUSIVE_VERIFICATION_STATUSES:
        return False
    directory_mapping = audit.get("function_verification")
    if directory_status == "refuted" and not non_empty_conclusive_directory_projection(directory_mapping):
        return False
    file_results = audit.get("file_results")
    if not isinstance(file_results, list):
        return False
    for row in file_results:
        if not isinstance(row, dict) or row.get("verification_status") not in CONCLUSIVE_VERIFICATION_STATUSES:
            return False
        if row.get("verification_status") == "refuted" and not non_empty_conclusive_function_projection(row.get("function_verification")):
            return False
        if any(status not in CONCLUSIVE_VERIFICATION_STATUSES for status in function_statuses(row.get("function_verification"))):
            return False
    return all(status in CONCLUSIVE_VERIFICATION_STATUSES for status in function_statuses(directory_mapping))


def extraction_totals(file_results: list[dict]) -> dict[str, object]:
    statuses = {row.get("source_file"): row.get("extraction_status") for row in file_results}
    full_files = sorted(path for path, status in statuses.items() if status == "full")
    partial_files = sorted(path for path, status in statuses.items() if status == "partial")
    failed_files = sorted(path for path, status in statuses.items() if status == "failed")
    total = len(statuses)
    if total == 0 or len(failed_files) == total:
        status = "failed"
    elif failed_files or partial_files:
        status = "partial"
    else:
        status = "full_success"
    return {
        "status": status,
        "total_files": total,
        "full_count": len(full_files),
        "partial_count": len(partial_files),
        "failed_count": len(failed_files),
        "full_files": full_files,
        "partial_files": partial_files,
        "failed_files": failed_files,
    }


def hidden_operational_errors(audit: dict) -> list[str]:
    error_messages = []
    top_errors = string_list(audit.get("errors"))
    if top_errors is not None:
        error_messages.extend(top_errors)
    file_results = audit.get("file_results")
    if isinstance(file_results, list):
        for row in file_results:
            if isinstance(row, dict):
                row_errors = string_list(row.get("errors"))
                if row_errors is not None:
                    error_messages.extend(row_errors)
    findings = audit.get("findings")
    surfaced = set()
    if isinstance(findings, list):
        for finding in findings:
            if isinstance(finding, dict) and (
                finding.get("evidence_tier") == "environment" or finding.get("triage_bucket") == "operational"
            ):
                message = finding.get("message")
                if isinstance(message, str):
                    surfaced.add(message)
    return [message for message in error_messages if message not in surfaced]


def validate_audit_coverage(audit: dict, input_dir: Path, run_id: str) -> None:
    expected_sources = [str(input_dir / name) for name in ["formparsers.py", "requests.py"]]
    require(audit.get("source_dir") == str(input_dir), f"audit source_dir mismatch for {run_id}")
    require(audit.get("language") == "python", f"audit language mismatch for {run_id}")
    require(audit.get("total_files") == 2, f"audit did not cover exactly two files for {run_id}")
    require(string_list(audit.get("errors")) is not None, f"audit errors is not a string array for {run_id}")
    require(string_list(audit.get("skipped_rate_limited_files")) is not None, f"skipped_rate_limited_files is not a string array for {run_id}")
    file_results = audit.get("file_results")
    require(isinstance(file_results, list) and len(file_results) == 2, f"file_results does not cover exactly two files for {run_id}")
    actual_sources = sorted(row.get("source_file") for row in file_results if isinstance(row, dict))
    require(actual_sources == sorted(expected_sources), f"file_results source coverage mismatch for {run_id}")
    for row in file_results:
        require(isinstance(row, dict), f"file_results row is not an object for {run_id}")
        require(row.get("extraction_status") in {"full", "partial", "failed"}, f"file extraction status is not recognized for {run_id}")
        require(string_list(row.get("errors")) is not None, f"file errors is not a string array for {run_id}")
        require(zero_llm_usage(row.get("llm_usage")), f"unacceptable per-file recorded LLM usage for {run_id}")
    extraction = audit.get("extraction_summary")
    require(isinstance(extraction, dict), f"extraction summary missing for {run_id}")
    expected_summary = extraction_totals(file_results)
    for key, expected in expected_summary.items():
        require(extraction.get(key) == expected, f"extraction summary {key} mismatch for {run_id}")
    require(not hidden_operational_errors(audit), f"operational errors are not surfaced as environment findings for {run_id}")
    validate_verification_surface(audit, run_id)


def load_audit_outputs(artifact_root: Path, run_rows: list[dict]) -> dict[str, dict]:
    outputs = {}
    for row in run_rows:
        audit_path = artifact_root / row["audit_json"]
        sarif_path = artifact_root / row["sarif_json"]
        require(audit_path.is_file(), f"missing audit output: {audit_path.name}")
        require(sarif_path.is_file(), f"missing SARIF output: {sarif_path.name}")
        audit = strict_json(audit_path)
        strict_json(sarif_path)
        require(zero_llm_usage(audit.get("llm_usage")), f"unacceptable recorded LLM usage in {audit_path.name}")
        file_results = audit.get("file_results")
        require(isinstance(file_results, list), f"file_results is not an array in {audit_path.name}")
        for file_result in file_results:
            require(isinstance(file_result, dict), f"file_results row is not an object in {audit_path.name}")
            require(file_result.get("spec_extraction_llm") is False, f"LLM-influenced spec extraction in {audit_path.name}")
        validate_audit_coverage(audit, artifact_root / row["input_dir"], row["run_id"])
        findings = audit.get("findings")
        require(isinstance(findings, list), f"findings is not an array in {audit_path.name}")
        for finding in findings:
            require(isinstance(finding, dict), f"finding is not an object in {audit_path.name}")
            require(finding.get("evidence_tier") != "llm_hypothesis", f"llm_hypothesis evidence tier in {audit_path.name}")
        outputs[row["run_id"]] = audit
    return outputs


def normalize_candidate_text(text: str) -> str:
    return " ".join(text.casefold().split())


def candidate_file_match(finding: dict) -> bool:
    source_file = finding.get("source_file")
    if not isinstance(source_file, str):
        return False
    normalized = source_file.replace("\\", "/").rstrip("/")
    return normalized.endswith(
        (
            "inputs/vulnerable/starlette/formparsers.py",
            "inputs/vulnerable/starlette/requests.py",
        )
    )


def candidate_match(finding: dict, terms: list[str]) -> bool:
    if not isinstance(finding, dict):
        return False
    fields = []
    for key in ["message", "rule_id", "title", "description", "evidence"]:
        value = finding.get(key)
        fields.append(value if isinstance(value, str) else "")
    haystack = normalize_candidate_text("\x1f".join(fields))
    needles = [normalize_candidate_text(term) for term in terms]
    return candidate_file_match(finding) and any(needle in haystack for needle in needles)


def pre_adjudication_bucket(finding: dict, matched: bool) -> str:
    if matched:
        return "positive_control_candidate_unconfirmed"
    solver_bucket = solver_failure_bucket(finding)
    if solver_bucket is not None:
        return solver_bucket
    if finding.get("evidence_tier") == "environment" or finding.get("triage_bucket") == "operational":
        return "environment_or_budget_failure"
    if finding.get("evidence_tier") == "unsupported_extraction" or finding.get("triage_bucket") == "model_limitation":
        return "unsupported_or_inconclusive"
    return "unadjudicated_machine_finding"


def build_triage(manifest: dict, artifact_root: Path, audit_outputs: dict[str, dict], run_rows: list[dict]) -> dict:
    rows = []
    terms = manifest["positive_control"]["candidate_match_terms"]
    for target in manifest["targets"]:
        run_id = target["run_id"]
        findings = audit_outputs[run_id].get("findings", [])
        require(isinstance(findings, list), f"findings is not an array for {run_id}")
        for index, finding in enumerate(findings):
            require(isinstance(finding, dict), f"finding is not an object for {run_id}[{index}]")
            matched = bool(target["role"] == "vulnerable_positive_control" and candidate_match(finding, terms))
            rows.append(
                {
                    "run_id": run_id,
                    "file": finding.get("source_file"),
                    "finding_index": index,
                    "fingerprint": finding.get("fingerprint"),
                    "bucket": pre_adjudication_bucket(finding, matched),
                    "candidate_match": matched,
                    "adjudicator": None,
                    "source_lines": [],
                    "rationale": "Independent human adjudication is pending; machine output is not confirmed truth.",
                }
            )
    vulnerable_candidates = any(
        row["run_id"] == "starlette_form_vulnerable" and row["candidate_match"] for row in rows
    )
    vulnerable_failure_rows = any(
        row["run_id"] == "starlette_form_vulnerable"
        and row["bucket"] in {"environment_or_budget_failure", "unsupported_or_inconclusive"}
        for row in rows
    )
    vulnerable_audit = audit_outputs.get("starlette_form_vulnerable", {})
    vulnerable_extraction = vulnerable_audit.get("extraction_summary") if isinstance(vulnerable_audit.get("extraction_summary"), dict) else {}
    vulnerable_incomplete_surface = (
        vulnerable_extraction.get("status") != "full_success"
        or bool(vulnerable_audit.get("errors"))
        or bool(vulnerable_audit.get("skipped_rate_limited_files"))
    )
    vulnerable_process_failure = any(
        isinstance(row, dict) and row.get("run_id") == "starlette_form_vulnerable" and row.get("exit_code") != 0
        for row in run_rows
    )
    vulnerable_verification_incomplete = not verification_conclusive_for_miss(vulnerable_audit)
    if vulnerable_candidates:
        detection_state = "candidate_unadjudicated"
    elif vulnerable_failure_rows or vulnerable_incomplete_surface or vulnerable_process_failure or vulnerable_verification_incomplete:
        detection_state = "inconclusive_environment_or_extraction"
    else:
        detection_state = "missed_no_machine_candidate"
    return {
        "target_manifest_sha256": sha256_path(artifact_root / "target_manifest.json"),
        "adjudication_state": "pending_independent_human",
        "positive_control_detection_state": detection_state,
        "rows": rows,
    }


def validate_closed_artifact_set(manifest: dict, artifact_root: Path) -> None:
    expected = set(manifest["artifact_policy"]["exact_execution_files"])
    present = {p.relative_to(artifact_root).as_posix() for p in artifact_root.rglob("*") if p.is_file()}
    require(present == expected, f"closed artifact set mismatch: missing={sorted(expected - present)} extra={sorted(present - expected)}")


def execute(args: argparse.Namespace) -> dict:
    started = utc_now()
    repo_root = Path(args.repo_root).resolve()
    artifact_root = repo_root / "proofs/oss_positive_control_starlette_form_limit"
    target_path = artifact_root / "target_manifest.json"
    require(sha256_path(target_path) == TARGET_MANIFEST_SHA256, "target manifest does not match merged pre-registration digest")
    manifest = strict_json(target_path)
    require(manifest.get("schema") == SCHEMA, "target manifest schema mismatch")
    require(manifest.get("registration_status") == "pre_registered", "target manifest is not pre-registered")
    validate_preregistration_merged(repo_root, args.preregistration_merge_commit)
    require(
        [target.get("run_id") for target in manifest["targets"]] == ["starlette_form_vulnerable", "starlette_form_patched"],
        "target order is not the pre-registered vulnerable-then-patched order",
    )
    execution_commit = run_capture(["git", "-C", str(repo_root), "rev-parse", "HEAD"])
    environment_checks = validate_environment(args, manifest)
    extract_inputs(args, manifest, artifact_root)

    policy_runs = {row["run_id"]: row for row in manifest["artifact_policy"]["runs"]}
    run_rows = []
    for order, target in enumerate(manifest["targets"], start=1):
        run_rows.append(execute_run(args, artifact_root, target, order, policy_runs[target["run_id"]]))
    completed = utc_now()

    audit_outputs = load_audit_outputs(artifact_root, run_rows)
    run_manifest = {
        "target_manifest_sha256": sha256_path(artifact_root / "target_manifest.json"),
        "started_at_utc": started,
        "completed_at_utc": completed,
        "mumei_demo_commit": execution_commit,
        "toolchain": manifest["toolchain"],
        "environment_checks": environment_checks,
        "runs": run_rows,
    }
    write_json(artifact_root / "run_manifest.json", run_manifest)
    write_json(artifact_root / "triage_verdicts.json", build_triage(manifest, artifact_root, audit_outputs, run_rows))
    validate_closed_artifact_set(manifest, artifact_root)
    return run_manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--starlette-repo", type=Path, required=True)
    parser.add_argument("--mumei-agent-checkout", type=Path, required=True)
    parser.add_argument("--mumei-bin", type=Path, required=True)
    parser.add_argument("--python-executable", type=Path)
    parser.add_argument("--preregistration-merge-commit", required=True)
    return parser


def parse_args(argv: list[str]) -> argparse.Namespace:
    args = build_parser().parse_args(argv)
    if args.python_executable is None:
        args.python_executable = Path(sys.executable)
    args.repo_root = args.repo_root.resolve()
    args.starlette_repo = args.starlette_repo.resolve()
    args.mumei_agent_checkout = args.mumei_agent_checkout.resolve()
    args.mumei_bin = args.mumei_bin.resolve()
    args.python_executable = Path(os.path.abspath(args.python_executable))
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        execute(args)
    except ProtocolError as exc:
        print(f"protocol error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
