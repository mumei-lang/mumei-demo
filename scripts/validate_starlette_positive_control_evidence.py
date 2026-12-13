"""Closed-world validator for Starlette positive-control execution evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shlex
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from positive_control_evidence_inputs import (  # noqa: E402
    EvidenceReadError,
    check_input,
    json_object,
    parse_utc_timestamp,
    read_input,
    scan_execution_tree,
)

SCHEMA = "mumei-demo.oss-positive-control-target-manifest/v0"
RUN_IDS = ["starlette_form_vulnerable", "starlette_form_patched"]
INPUT_ROW_KEYS = {
    "run_id",
    "artifact_path",
    "source_path",
    "source_commit",
    "upstream_git_blob_sha1",
    "bytes",
    "sha256",
}
RUN_ROW_KEYS = {
    "run_id",
    "order",
    "command",
    "workdir",
    "input_dir",
    "audit_json",
    "sarif_json",
    "stdout",
    "stderr",
    "exit_code",
    "duration_seconds",
    "external_timeout_seconds",
}
TRIAGE_ROW_KEYS = {
    "run_id",
    "file",
    "finding_index",
    "fingerprint",
    "bucket",
    "candidate_match",
    "adjudicator",
    "source_lines",
    "rationale",
}
ENVIRONMENT_CHECK_KEYS = {
    "llm_api_key_absent",
    "openai_api_key_absent",
    "mumei_spec_cache_dir_empty",
    "python_dotenv_disabled",
    "dotenv_absent_in_mumei_agent_checkout",
    "mumei_binary_sha256_match",
    "uv_lock_sha256_match",
    "pyproject_sha256_match",
    "python_version_match",
}
ALLOWED_PENDING_BUCKETS = {
    "positive_control_candidate_unconfirmed",
    "unadjudicated_machine_finding",
    "unsupported_or_inconclusive",
    "environment_or_budget_failure",
}
CANONICAL_PRE_ADJUDICATION_BUCKETS = [
    "positive_control_candidate_unconfirmed",
    "unadjudicated_machine_finding",
    "unsupported_or_inconclusive",
    "environment_or_budget_failure",
]
FORBIDDEN_SECRET_PATTERNS = ["sk-or-", "Bearer ", "OPENROUTER_API_KEY=", "OPENAI_API_KEY=", "LLM_API_KEY="]
FORBIDDEN_FLAGS = ["--enable-native-replay", "--enable-body-port", "--auto-heal", "--auto-migrate", "--llm-provenance-output"]
TARGET_MANIFEST_SHA256 = "346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f"
ARTIFACT_ROOT_SUFFIX = "proofs/oss_positive_control_starlette_form_limit"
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
EXPECTED_REL_DIRS = {
    "inputs",
    "inputs/vulnerable",
    "inputs/vulnerable/starlette",
    "inputs/patched",
    "inputs/patched/starlette",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(files: dict[str, bytes], name: str, problems: list[str]) -> dict | None:
    if name not in files:
        problems.append(f"missing JSON artifact: {name}")
        return None
    return json_object(files[name], name, problems)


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


def function_verification_mapping_valid(value: object) -> bool:
    if value is None:
        return True
    if not isinstance(value, dict):
        return False
    return all(
        isinstance(key, str) and isinstance(status, str) and status in FUNCTION_VERIFICATION_STATUSES
        for key, status in value.items()
    )


def verification_surface_valid(audit: dict) -> bool:
    status = audit.get("verification_status")
    if not isinstance(status, str) or status not in VERIFICATION_STATUSES:
        return False
    file_results = audit.get("file_results")
    if not isinstance(file_results, list):
        return False
    for row in file_results:
        if not isinstance(row, dict):
            return False
        status = row.get("verification_status")
        if not isinstance(status, str) or status not in VERIFICATION_STATUSES:
            return False
        if not function_verification_mapping_valid(row.get("function_verification")):
            return False
    directory_mapping = audit.get("function_verification")
    if directory_mapping is not None:
        if not isinstance(directory_mapping, dict):
            return False
        for key, mapping in directory_mapping.items():
            if not isinstance(key, str) or not function_verification_mapping_valid(mapping):
                return False
    return True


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


def hidden_operational_errors(audit: dict) -> list[str]:
    error_messages = []
    top_errors = string_list(audit.get("errors"))
    if top_errors is not None:
        error_messages.extend(top_errors)
    file_results = audit.get("file_results")
    if isinstance(file_results, list):
        for file_result in file_results:
            if isinstance(file_result, dict):
                row_errors = string_list(file_result.get("errors"))
                if row_errors is not None:
                    error_messages.extend(row_errors)
    surfaced = set()
    findings = audit.get("findings")
    if isinstance(findings, list):
        for finding in findings:
            if isinstance(finding, dict) and (
                finding.get("evidence_tier") == "environment" or finding.get("triage_bucket") == "operational"
            ):
                message = finding.get("message")
                if isinstance(message, str):
                    surfaced.add(message)
    return [message for message in error_messages if message not in surfaced]


def _validate(
    root: Path,
    report: Path | None = None,
    *,
    expected_target_manifest_sha256: str = TARGET_MANIFEST_SHA256,
) -> dict:
    problems: list[str] = []
    try:
        paths = scan_execution_tree(root, EXPECTED_REL_DIRS)
        if report is not None:
            check_input(report)
        if "target_manifest.json" not in paths:
            return {"outcome": "not_established", "problems": ["missing JSON artifact: target_manifest.json"]}
        target_bytes = read_input(root / "target_manifest.json")
    except EvidenceReadError as exc:
        return {"outcome": "not_established", "problems": [str(exc)]}

    target_digest = sha256_bytes(target_bytes)
    if target_digest != expected_target_manifest_sha256:
        problems.append("target manifest does not match the merged pre-registration digest")
    manifest = json_object(target_bytes, "target_manifest.json", problems)
    if manifest is None or problems:
        return {"outcome": "not_established", "problems": problems}
    if manifest.get("schema") != SCHEMA:
        problems.append("target manifest schema mismatch")
    artifact_policy = manifest.get("artifact_policy")
    if not isinstance(artifact_policy, dict):
        problems.append("artifact_policy missing or not object")
        return {"outcome": "not_established", "problems": problems}
    expected_files = set(artifact_policy.get("exact_execution_files", []))
    present = set(paths)
    if present != expected_files:
        problems.append(f"closed artifact set mismatch: missing={sorted(expected_files - present)} extra={sorted(present - expected_files)}")
        return {"outcome": "not_established", "problems": problems}

    try:
        files = {"target_manifest.json": target_bytes}
        files.update((rel, read_input(root / rel)) for rel in paths if rel != "target_manifest.json")
        report_text = read_input(report).decode("utf-8") if report is not None else None
    except EvidenceReadError as exc:
        return {"outcome": "not_established", "problems": [str(exc)]}
    except UnicodeDecodeError:
        return {"outcome": "not_established", "problems": ["report is not UTF-8"]}

    for name, data in files.items():
        text = data.decode("utf-8", errors="ignore")
        for token in FORBIDDEN_SECRET_PATTERNS:
            if token in text:
                problems.append(f"secret-shaped token in {name}")

    license_pin = manifest.get("license_file", {})
    license_bytes = files.get(license_pin.get("path", "starlette-LICENSE.md"))
    if license_bytes is not None:
        if len(license_bytes) != license_pin.get("bytes") or sha256_bytes(license_bytes) != license_pin.get("sha256"):
            problems.append("license bytes do not match target manifest pin")
    else:
        problems.append("missing license artifact")

    targets = manifest.get("targets", [])
    if not isinstance(targets, list) or any(not isinstance(target, dict) for target in targets):
        problems.append("targets is not an array of objects")
        targets = []
    if [t.get("run_id") for t in targets] != RUN_IDS:
        problems.append("target run order is not the pre-registered vulnerable-then-patched order")
    target_by_run = {t.get("run_id"): t for t in targets}
    policy_runs = artifact_policy.get("runs", [])
    policy_input_dirs = {
        row.get("run_id"): row.get("input_dir")
        for row in policy_runs
        if isinstance(row, dict)
    }

    input_manifest = load_json(files, "input_snapshot_manifest.json", problems)
    if input_manifest is not None:
        if set(input_manifest) != {"target_manifest_sha256", "extracted_at_utc", "extraction_method", "files"}:
            problems.append("input_snapshot_manifest top-level keys mismatch")
        if parse_utc_timestamp(input_manifest.get("extracted_at_utc")) is None:
            problems.append("input snapshot extracted_at_utc is malformed or non-UTC")
        if input_manifest.get("target_manifest_sha256") != target_digest:
            problems.append("input snapshot target manifest sha256 mismatch")
        if input_manifest.get("extraction_method") != "git-show-read-only":
            problems.append("input extraction method mismatch")
        rows = input_manifest.get("files")
        if not isinstance(rows, list):
            problems.append("input snapshot files is not an array")
            rows = []
        expected_input_rows = []
        for target in targets:
            input_dir = policy_input_dirs.get(target.get("run_id"), "")
            pins = target.get("files", [])
            if not isinstance(pins, list):
                problems.append(f"target files is not an array for {target.get('run_id', '<unknown>')}")
                continue
            for pin in pins:
                if not isinstance(pin, dict):
                    problems.append(f"target file pin is not an object for {target.get('run_id', '<unknown>')}")
                    continue
                artifact_path = f"{input_dir}/{pin['path'].split('/')[-1]}"
                expected_input_rows.append((target["run_id"], artifact_path, pin))
        if len(rows) != len(expected_input_rows):
            problems.append("input snapshot row count mismatch")
        for row, (run_id, artifact_path, pin) in zip(rows, expected_input_rows, strict=False):
            if not isinstance(row, dict) or set(row) != INPUT_ROW_KEYS:
                problems.append(f"input snapshot row keys mismatch for {artifact_path}")
                continue
            data = files.get(artifact_path)
            expected_row = {
                "run_id": run_id,
                "artifact_path": artifact_path,
                "source_path": pin["path"],
                "source_commit": target_by_run[run_id]["commit_sha"],
                "upstream_git_blob_sha1": pin["git_blob_sha1"],
                "bytes": pin["bytes"],
                "sha256": pin["sha256"],
            }
            for key in ("artifact_path", "source_path"):
                if not isinstance(row[key], str):
                    problems.append(f"input snapshot {key} is not a path string for {artifact_path}")
            if type(row["bytes"]) is not int:
                problems.append(f"input snapshot bytes is not an integer for {artifact_path}")
            if row != expected_row:
                problems.append(f"input snapshot row mismatch for {artifact_path}")
            if data is None or len(data) != pin["bytes"] or sha256_bytes(data) != pin["sha256"]:
                problems.append(f"vendored input bytes mismatch for {artifact_path}")

    run_input_paths: dict[str, str] = {}
    run_manifest = load_json(files, "run_manifest.json", problems)
    run_rows: list[dict] = []
    if run_manifest is not None:
        if set(run_manifest) != {
            "target_manifest_sha256",
            "started_at_utc",
            "completed_at_utc",
            "mumei_demo_commit",
            "toolchain",
            "environment_checks",
            "runs",
        }:
            problems.append("run_manifest top-level keys mismatch")
        for field in ("started_at_utc", "completed_at_utc"):
            if parse_utc_timestamp(run_manifest.get(field)) is None:
                problems.append(f"run manifest {field} is malformed or non-UTC")
        if run_manifest.get("target_manifest_sha256") != target_digest:
            problems.append("run manifest target manifest sha256 mismatch")
        if run_manifest.get("toolchain") != manifest.get("toolchain"):
            problems.append("run manifest toolchain does not echo target manifest exactly")
        env_checks = run_manifest.get("environment_checks")
        if not isinstance(env_checks, dict) or set(env_checks) != ENVIRONMENT_CHECK_KEYS or not all(v is True for v in env_checks.values()):
            problems.append("environment checks are not exactly the required true boolean set")
        demo_commit = run_manifest.get("mumei_demo_commit")
        if not isinstance(demo_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", demo_commit):
            problems.append("mumei_demo_commit is not a full lowercase commit sha")
        rows = run_manifest.get("runs")
        if not isinstance(rows, list):
            problems.append("run_manifest runs is not an array")
            rows = []
        run_rows = rows
        if any(not isinstance(row, dict) for row in rows):
            problems.append("run rows contain a non-object row")
        object_rows = [row for row in rows if isinstance(row, dict)]
        orders = [row.get("order") for row in object_rows]
        if [row.get("run_id") for row in object_rows] != RUN_IDS or orders != [1, 2] or any(
            type(order) is not int for order in orders
        ):
            problems.append("run rows are not exactly vulnerable order 1 then patched order 2")
        for row in rows:
            if not isinstance(row, dict):
                continue
            run_id = row.get("run_id", "<unknown>")
            if not isinstance(run_id, str):
                problems.append("run row run_id is not a string")
                continue
            if set(row) != RUN_ROW_KEYS:
                problems.append(f"run row keys mismatch for {run_id}")
                continue
            expected_input_dir = policy_input_dirs.get(run_id)
            if not isinstance(expected_input_dir, str) or row["input_dir"] != expected_input_dir:
                problems.append(f"run input_dir is not the artifact-relative pinned input directory for {run_id}")
            if not isinstance(row["workdir"], str):
                problems.append(f"run workdir is not a path string for {run_id}")
            timeout = row["external_timeout_seconds"]
            if type(timeout) is not int or timeout != 600:
                problems.append(f"external timeout is not exactly integer 600 for {run_id}")
            duration = row["duration_seconds"]
            if (
                type(row["exit_code"]) is not int
                or type(duration) not in {int, float}
                or (type(duration) is float and not math.isfinite(duration))
            ):
                problems.append(f"run row exit/duration types invalid for {run_id}")
            elif duration < 0 or (type(timeout) is int and duration > timeout):
                problems.append(f"run duration violates the external wall-clock bound for {run_id}")
            command = row["command"]
            if not isinstance(command, str):
                problems.append(f"run command is not a string for {run_id}")
                command = ""
            for required in [
                "env -u LLM_API_KEY -u OPENAI_API_KEY",
                "MUMEI_SPEC_CACHE_DIR=",
                "PYTHON_DOTENV_DISABLED=1",
                "MUMEI_BIN=",
                "PYTHONPATH=",
                "-m agent audit",
                "--language python",
                "--format json",
                "--fail-on never",
            ]:
                if required not in command:
                    problems.append(f"run command missing required fragment for {run_id}: {required}")
            try:
                tokens = shlex.split(command)
            except ValueError:
                tokens = []
                problems.append(f"run command is not shell-parseable for {run_id}")
            fixed_tokens = {
                0: "env",
                1: "-u",
                2: "LLM_API_KEY",
                3: "-u",
                4: "OPENAI_API_KEY",
                5: "MUMEI_SPEC_CACHE_DIR=",
                6: "PYTHON_DOTENV_DISABLED=1",
                10: "-m",
                11: "agent",
                12: "audit",
                13: "--code-file",
                15: "--language",
                16: "python",
                17: "--format",
                18: "json",
                19: "--output",
                21: "--sarif-output",
                23: "--fail-on",
                24: "never",
                25: ">",
                27: "2>",
            }
            if len(tokens) != 29 or any(index < len(tokens) and tokens[index] != expected for index, expected in fixed_tokens.items()):
                problems.append(f"run command does not match the exact frozen token shape for {run_id}")
            code_file = tokens[14] if len(tokens) == 29 else None
            audit_output = tokens[20] if len(tokens) == 29 else None
            sarif_output = tokens[22] if len(tokens) == 29 else None
            stdout_path = tokens[26] if len(tokens) == 29 else None
            stderr_path = tokens[28] if len(tokens) == 29 else None
            if len(tokens) == 29:
                if not tokens[7].startswith("MUMEI_BIN=/"):
                    problems.append(f"run command MUMEI_BIN is not an absolute assignment for {run_id}")
                if not tokens[8].startswith("PYTHONPATH=/"):
                    problems.append(f"run command PYTHONPATH is not an absolute assignment for {run_id}")
                if not tokens[9].startswith("/"):
                    problems.append(f"run command python executable is not absolute for {run_id}")
                root_tail = f"/{ARTIFACT_ROOT_SUFFIX}/"
                audit_tail = f"{root_tail}{run_id}.audit.json"
                artifact_prefix = None
                if audit_output and audit_output.startswith("/") and audit_output.endswith(audit_tail):
                    artifact_prefix = audit_output[: -len(audit_tail)]
                if artifact_prefix is None:
                    problems.append(f"run command --output is not under the artifact root for {run_id}")
                else:
                    evidence_prefix = artifact_prefix + root_tail
                    expected_exact = {
                        "--code-file": (code_file, evidence_prefix + (expected_input_dir or "")),
                        "--sarif-output": (sarif_output, evidence_prefix + f"{run_id}.sarif.json"),
                        "stdout redirect": (stdout_path, evidence_prefix + f"{run_id}.stdout.txt"),
                        "stderr redirect": (stderr_path, evidence_prefix + f"{run_id}.stderr.txt"),
                    }
                    for label, (actual, expected) in expected_exact.items():
                        if actual != expected:
                            problems.append(f"run command {label} is not the direct absolute evidence path for {run_id}")
                    if code_file == evidence_prefix + (expected_input_dir or ""):
                        run_input_paths[run_id] = code_file
            for forbidden in FORBIDDEN_FLAGS:
                if forbidden in command:
                    problems.append(f"forbidden flag in command for {run_id}: {forbidden}")
            for shell_control in [";", "&&", "||", "|", "`", "$("]:
                if shell_control in command:
                    problems.append(f"unexpected shell control syntax in command for {run_id}: {shell_control}")
            if tokens[:7] != ["env", "-u", "LLM_API_KEY", "-u", "OPENAI_API_KEY", "MUMEI_SPEC_CACHE_DIR=", "PYTHON_DOTENV_DISABLED=1"]:
                problems.append(f"run command environment prefix is not exact for {run_id}")
            for key in ["audit_json", "sarif_json", "stdout", "stderr"]:
                if row[key] != f"{run_id}.{ {'audit_json':'audit.json','sarif_json':'sarif.json','stdout':'stdout.txt','stderr':'stderr.txt'}[key] }":
                    problems.append(f"run artifact filename mismatch for {run_id}:{key}")

    audits: dict[str, dict] = {}
    total_findings = 0
    patched_findings = 0
    for run_id in RUN_IDS:
        audit = load_json(files, f"{run_id}.audit.json", problems)
        load_json(files, f"{run_id}.sarif.json", problems)
        if audit is None:
            continue
        audits[run_id] = audit
        if not zero_llm_usage(audit.get("llm_usage")):
            problems.append(f"unacceptable recorded LLM usage in {run_id}")
        input_prefix = run_input_paths.get(run_id, "")
        expected_sources = sorted(input_prefix.rstrip("/") + "/" + name for name in ["formparsers.py", "requests.py"]) if input_prefix else []
        if not isinstance(audit.get("source_dir"), str) or (input_prefix and audit["source_dir"] != input_prefix):
            problems.append(f"audit source_dir does not match pinned input directory in {run_id}")
        if audit.get("language") != "python":
            problems.append(f"audit language is not python in {run_id}")
        total_files = audit.get("total_files")
        if type(total_files) is not int:
            problems.append(f"audit total_files is not an integer in {run_id}")
        elif total_files != 2:
            problems.append(f"audit does not cover exactly two files in {run_id}")
        if string_list(audit.get("errors")) is None:
            problems.append(f"audit errors is not a string array in {run_id}")
        if string_list(audit.get("skipped_rate_limited_files")) is None:
            problems.append(f"skipped_rate_limited_files is not a string array in {run_id}")
        file_results = audit.get("file_results")
        if not isinstance(file_results, list):
            problems.append(f"file_results is not an array in {run_id}")
            file_results = []
        if len(file_results) != 2:
            problems.append(f"file_results does not cover exactly two files in {run_id}")
        path_rows = []
        for index, file_result in enumerate(file_results):
            if isinstance(file_result, dict):
                if not isinstance(file_result.get("source_file"), str):
                    problems.append(f"file_results[{index}].source_file is not a path string for {run_id}")
                else:
                    path_rows.append(file_result)
            if not isinstance(file_result, dict) or file_result.get("spec_extraction_llm") is not False:
                problems.append(f"spec_extraction_llm is not exactly false in {run_id}")
            if not isinstance(file_result, dict) or not zero_llm_usage(file_result.get("llm_usage")):
                problems.append(f"per-file LLM usage is not zero/absent/null in {run_id}")
            status = file_result.get("extraction_status") if isinstance(file_result, dict) else None
            if not isinstance(status, str) or status not in {"full", "partial", "failed"}:
                problems.append(f"file extraction status is not recognized in {run_id}")
            if not isinstance(file_result, dict) or string_list(file_result.get("errors")) is None:
                problems.append(f"file errors is not a string array in {run_id}")
        if expected_sources and sorted(row["source_file"] for row in path_rows) != expected_sources:
            problems.append(f"file_results source coverage mismatch in {run_id}")
        extraction = audit.get("extraction_summary")
        if not isinstance(extraction, dict):
            problems.append(f"extraction summary missing in {run_id}")
        else:
            expected_summary = extraction_totals(path_rows)
            for key, expected in expected_summary.items():
                actual = extraction.get(key)
                if type(expected) is int and type(actual) is not int:
                    problems.append(f"extraction summary {key} is not an integer in {run_id}")
                elif actual != expected:
                    problems.append(f"extraction summary {key} mismatch in {run_id}")
        if hidden_operational_errors(audit):
            problems.append(f"operational errors are not surfaced as environment findings in {run_id}")
        if not verification_surface_valid(audit):
            problems.append(f"verification status surface is missing, malformed, or outside the recognized vocabulary in {run_id}")
        findings = audit.get("findings", [])
        if not isinstance(findings, list):
            problems.append(f"findings is not an array in {run_id}")
            findings = []
        for index, finding in enumerate(findings):
            if isinstance(finding, dict):
                for key in ("fingerprint", "rule_id", "evidence_tier", "triage_bucket"):
                    if key in finding and not isinstance(finding[key], str):
                        problems.append(f"finding {key} is not a string in {run_id}[{index}]")
            if isinstance(finding, dict) and finding.get("evidence_tier") == "llm_hypothesis":
                problems.append(f"llm_hypothesis evidence tier in {run_id}[{index}]")
            source_file = finding.get("source_file") if isinstance(finding, dict) else None
            operational_root = isinstance(finding, dict) and (
                finding.get("evidence_tier") == "environment" or finding.get("triage_bucket") == "operational"
            ) and source_file == input_prefix.rstrip("/")
            if isinstance(finding, dict) and not isinstance(source_file, str):
                problems.append(f"findings[{index}].source_file is not a path string for {run_id}")
            elif isinstance(source_file, str) and input_prefix and not source_file.startswith(input_prefix.rstrip("/") + "/") and not operational_root:
                problems.append(f"finding source_file escapes pinned input directory for {run_id}[{index}]")
        total_findings += len(findings)
        if run_id == "starlette_form_patched":
            patched_findings = len(findings)

    triage = load_json(files, "triage_verdicts.json", problems)
    detection_state = None
    candidate_count = 0
    if triage is not None:
        if set(triage) != {"target_manifest_sha256", "adjudication_state", "positive_control_detection_state", "rows"}:
            problems.append("triage top-level keys mismatch")
        if triage.get("target_manifest_sha256") != target_digest:
            problems.append("triage target manifest sha256 mismatch")
        if triage.get("adjudication_state") != "pending_independent_human":
            problems.append("adjudication_state is not pending_independent_human")
        rows = triage.get("rows")
        if not isinstance(rows, list):
            problems.append("triage rows is not an array")
            rows = []
        if len(rows) != total_findings:
            problems.append("triage row count does not equal total machine findings")
        detection_state = triage.get("positive_control_detection_state")
        terms = manifest.get("positive_control", {}).get("candidate_match_terms", [])
        expected_rows = []
        for run_id in RUN_IDS:
            audit_findings = audits.get(run_id, {}).get("findings", [])
            if not isinstance(audit_findings, list):
                audit_findings = []
            for index, finding in enumerate(audit_findings):
                matched = bool(run_id == "starlette_form_vulnerable" and candidate_match(finding, terms))
                expected_rows.append((run_id, index, finding, matched))
        for row, (run_id, index, finding, matched) in zip(rows, expected_rows, strict=False):
            if not isinstance(row, dict) or set(row) != TRIAGE_ROW_KEYS:
                problems.append(f"triage row keys mismatch for {run_id}[{index}]")
                continue
            if not isinstance(row["run_id"], str):
                problems.append(f"triage run_id is not a string for {run_id}[{index}]")
            if not isinstance(row["fingerprint"], str):
                problems.append(f"triage fingerprint is not a string for {run_id}[{index}]")
            if type(row["finding_index"]) is not int:
                problems.append(f"triage finding_index is not an integer for {run_id}[{index}]")
            elif row["run_id"] != run_id or row["finding_index"] != index:
                problems.append(f"triage row ordering mismatch for {run_id}[{index}]")
            if not isinstance(row["file"], str):
                problems.append(f"triage file is not a path string for {run_id}[{index}]")
            if not isinstance(finding, dict):
                problems.append(f"finding is not an object for {run_id}[{index}]")
                continue
            if row["file"] != finding.get("source_file") or row["fingerprint"] != finding.get("fingerprint"):
                problems.append(f"triage row does not bind source file/fingerprint for {run_id}[{index}]")
            if row["candidate_match"] is not matched:
                problems.append(f"candidate_match recomputation mismatch for {run_id}[{index}]")
            expected_bucket = pre_adjudication_bucket(finding, matched)
            if row["bucket"] != expected_bucket:
                problems.append(f"pending bucket mismatch for {run_id}[{index}]")
            if not isinstance(row["bucket"], str):
                problems.append(f"triage bucket is not a string for {run_id}[{index}]")
            elif row["bucket"] not in ALLOWED_PENDING_BUCKETS:
                problems.append(f"human truth bucket present before adjudication for {run_id}[{index}]")
            if row["adjudicator"] is not None or row["source_lines"] != [] or not isinstance(row["rationale"], str) or "pending" not in row["rationale"]:
                problems.append(f"pending adjudication boundary mismatch for {run_id}[{index}]")
        candidate_count = sum(1 for row in rows if isinstance(row, dict) and row.get("run_id") == "starlette_form_vulnerable" and row.get("candidate_match") is True)
        vulnerable_failure_rows = any(
            isinstance(row, dict)
            and row.get("run_id") == "starlette_form_vulnerable"
            and isinstance(row.get("bucket"), str)
            and row["bucket"] in {"environment_or_budget_failure", "unsupported_or_inconclusive"}
            for row in rows
        )
        vulnerable_audit = audits.get("starlette_form_vulnerable", {})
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
        vulnerable_verification_incomplete = (
            not verification_surface_valid(vulnerable_audit)
            or not verification_conclusive_for_miss(vulnerable_audit)
        )
        if candidate_count:
            expected_state = "candidate_unadjudicated"
        elif vulnerable_failure_rows or vulnerable_incomplete_surface or vulnerable_process_failure or vulnerable_verification_incomplete:
            expected_state = "inconclusive_environment_or_extraction"
        else:
            expected_state = "missed_no_machine_candidate"
        if detection_state != expected_state:
            problems.append("positive_control_detection_state recomputation mismatch")

    patched_audit = audits.get("starlette_form_patched", {})
    patched_extraction = patched_audit.get("extraction_summary") if isinstance(patched_audit.get("extraction_summary"), dict) else {}
    patched_incomplete_surface = (
        patched_extraction.get("status") != "full_success"
        or bool(patched_audit.get("errors"))
        or bool(patched_audit.get("skipped_rate_limited_files"))
        or any(
            isinstance(row, dict) and row.get("run_id") == "starlette_form_patched" and row.get("exit_code") != 0
            for row in run_rows
        )
        or not verification_surface_valid(patched_audit)
        or not verification_conclusive_for_miss(patched_audit)
    )

    if report_text is not None:
        for rel, data in files.items():
            sha = sha256_bytes(data)
            size = len(data)
            if sha not in report_text or str(size) not in report_text or rel not in report_text:
                problems.append(f"report missing digest/name/size pin for {rel}")
        if PREREGISTRATION_MERGE_COMMIT not in report_text:
            problems.append("report missing exact pre-registration merge commit")
        for required in [
            "not proof of correctness",
            "not proof of defect absence",
            "independent human adjudication",
            "Canonical pre-adjudication bucket counts",
            "Per-function verification surface",
            "function verification status counts",
            "`.mumei/execution-log.jsonl` was not vendored",
        ]:
            if required not in report_text:
                problems.append(f"report missing boundary statement: {required}")
        triage_rows = triage.get("rows") if isinstance(triage, dict) and isinstance(triage.get("rows"), list) else []
        for run_id in RUN_IDS:
            bucket_counts = dict.fromkeys(CANONICAL_PRE_ADJUDICATION_BUCKETS, 0)
            for row in triage_rows:
                if not isinstance(row, dict) or row.get("run_id") != run_id:
                    continue
                bucket = row.get("bucket")
                if isinstance(bucket, str) and bucket in bucket_counts:
                    bucket_counts[bucket] += 1
            expected_bucket_line = (
                f"| `{run_id}` | {bucket_counts['positive_control_candidate_unconfirmed']} | "
                f"{bucket_counts['unadjudicated_machine_finding']} | {bucket_counts['unsupported_or_inconclusive']} | "
                f"{bucket_counts['environment_or_budget_failure']} |"
            )
            if expected_bucket_line not in report_text:
                problems.append(f"report canonical bucket row mismatch for {run_id}")
        if patched_incomplete_surface:
            patched_label = "incomplete operational surface; not a complete noise-surface count"
            missing_problem = "report missing patched-run incomplete operational surface label"
        else:
            patched_label = "complete operational surface for the pinned machine output; not proof of correctness or defect absence"
            missing_problem = "report missing patched-run complete operational surface label"
        expected_patched_line = f"- patched-run machine findings before human adjudication: {patched_findings} ({patched_label})"
        if expected_patched_line not in report_text:
            problems.append(missing_problem)
        if detection_state == "inconclusive_environment_or_extraction" and "detection-state explanation" not in report_text:
            problems.append("report missing detection-state explanation")

    outcome = "verified" if not problems else "not_established"
    return {
        "outcome": outcome,
        "problems": problems,
        "counts": {
            "artifact_files": len(present),
            "machine_findings": total_findings,
            "vulnerable_candidates": candidate_count,
            "patched_findings": patched_findings,
            "vulnerable_process_failures": sum(
                1 for row in run_rows if isinstance(row, dict) and row.get("run_id") == "starlette_form_vulnerable" and row.get("exit_code") != 0
            ),
            "patched_process_failures": sum(
                1 for row in run_rows if isinstance(row, dict) and row.get("run_id") == "starlette_form_patched" and row.get("exit_code") != 0
            ),
        },
        "positive_control_detection_state": detection_state,
    }


def validate(
    root: Path,
    report: Path | None = None,
    *,
    expected_target_manifest_sha256: str = TARGET_MANIFEST_SHA256,
) -> dict:
    try:
        return _validate(root, report, expected_target_manifest_sha256=expected_target_manifest_sha256)
    except Exception as exc:
        return {
            "outcome": "not_established",
            "problems": [f"validator internal error fail-closed: {type(exc).__name__}"],
            "counts": {
                "artifact_files": 0,
                "machine_findings": 0,
                "vulnerable_candidates": 0,
                "patched_findings": 0,
                "vulnerable_process_failures": 0,
                "patched_process_failures": 0,
            },
            "positive_control_detection_state": None,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_root", type=Path)
    parser.add_argument("--report", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = validate(args.artifact_root, args.report)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["outcome"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
