"""Shared frozen contract constants for the Werkzeug positive-control measurement.

Every constant in this module is frozen by the merged pre-registration
`docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md` at the
pinned merge commit. The runner and the validator both import from here so the
frozen contract has exactly one machine-readable source; the test suite pins
these values against the pre-registration document text.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

SCHEMA = "mumei-demo.oss-positive-control-target-manifest/v1"
ARTIFACT_ROOT_SUFFIX = "proofs/oss_positive_control_werkzeug_multipart_limit"
PREREGISTRATION_DOC_PATH = "docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md"
TARGET_MANIFEST_REPO_PATH = "proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json"
PREREGISTRATION_MERGE_COMMIT = "40ff738f57ba28ad61ee47d71add70aa4cbb46b6"
PREREGISTRATION_DOC_SHA256 = "d6e547dc1fed2dbae7853b4e3c804823aaf57bc8ddfbb41626433e7d171f8e3e"
TARGET_MANIFEST_SHA256 = "c76390579ba1e1bbadb97382d020f8a669b6f6991b3912f4b0b3724e4191696c"

RUN_IDS = ["werkzeug_multipart_vulnerable", "werkzeug_multipart_patched"]
EXTERNAL_TIMEOUT_SECONDS = 600

ENV_KEYSET = sorted(
    [
        "HOME",
        "LC_ALL",
        "MUMEI_BIN",
        "MUMEI_SPEC_CACHE_DIR",
        "PATH",
        "PYTHONHASHSEED",
        "PYTHONPATH",
        "PYTHON_DOTENV_DISABLED",
        "TMPDIR",
    ]
)
FIXED_ENV_ASSIGNMENTS = {
    "LC_ALL": "C.UTF-8",
    "MUMEI_SPEC_CACHE_DIR": "",
    "PATH": "/usr/bin:/bin",
    "PYTHONHASHSEED": "0",
    "PYTHON_DOTENV_DISABLED": "1",
}
DYNAMIC_ENV_KEYS = ["HOME", "MUMEI_BIN", "PYTHONPATH", "TMPDIR"]
# Exact assignment-token order inside the frozen audit argv (tokens 2..10).
ENV_ASSIGNMENT_ORDER = [
    "PATH",
    "HOME",
    "TMPDIR",
    "LC_ALL",
    "MUMEI_SPEC_CACHE_DIR",
    "PYTHON_DOTENV_DISABLED",
    "PYTHONHASHSEED",
    "MUMEI_BIN",
    "PYTHONPATH",
]

CONSTRUCTION_ENV_KEYSET = ["HOME", "PATH", "TMPDIR"]

PROBE_CODE = (
    'import json,os,sys; print(json.dumps({"base_executable":sys._base_executable,'
    '"base_executable_realpath":os.path.realpath(sys._base_executable),'
    '"base_prefix":sys.base_prefix,"executable":sys.executable,"prefix":sys.prefix,'
    '"real_executable":os.path.realpath(sys.executable),"version":sys.version.split()[0]},'
    'sort_keys=True,separators=(",",":")))'
)
PROBE_PHASES = [
    "after_construction",
    "before_werkzeug_multipart_vulnerable",
    "before_werkzeug_multipart_patched",
]
PROBE_ROW_KEYS = {"phase", "exit_code", "stdout", "stderr", "stdout_json", "env"}
PROBE_STDOUT_JSON_KEYS = {
    "base_executable",
    "base_executable_realpath",
    "base_prefix",
    "executable",
    "prefix",
    "real_executable",
    "version",
}

HARNESS_PROVENANCE_KEYS = sorted(
    [
        "base_interpreter",
        "checkout_pycache_free",
        "checkout_startup_customization_free",
        "checkout_venv_free",
        "dotenv_absent_in_checkout",
        "environment_built_from_pinned_lock",
        "environment_construction_command",
        "environment_construction_cwd",
        "environment_construction_env_keyset",
        "environment_construction_env_values",
        "environment_construction_exit_code",
        "mumei_agent_checkout_clean",
        "mumei_agent_commit_match",
        "mumei_agent_ignored_files",
        "mumei_agent_untracked_files",
        "pyproject_sha256_match",
        "python_executable",
        "python_executable_outside_checkout",
        "uv_binary_path",
        "uv_binary_sha256_match",
        "uv_lock_sha256_match",
        "uv_version",
        "venv_probe_argv",
        "venv_probe_base_executable_matches",
        "venv_probe_base_prefix_match",
        "venv_probe_cwd",
        "venv_probe_env_keyset",
        "venv_probe_executed_after_construction",
        "venv_probe_executed_before_each_audit",
        "venv_probe_runs",
        "venv_probe_sys_executable_matches",
        "venv_probe_sys_prefix_matches",
        "venv_probe_version_matches",
        "venv_python_distinct_from_base",
        "venv_python_inside_build_root",
        "venv_python_realpath_matches_base",
    ]
)
BASE_INTERPRETER_KEYS = {"path", "realpath", "installation_root"}

RUN_MANIFEST_KEYS = {
    "target_manifest_sha256",
    "started_at_utc",
    "completed_at_utc",
    "mumei_demo_commit",
    "toolchain",
    "environment_checks",
    "process_env_keys",
    "harness_provenance",
    "preregistration_merge_commit",
    "preregistration_doc_sha256",
    "runs",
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
    "started_at_utc",
    "duration_seconds",
    "external_timeout_seconds",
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
INPUT_MANIFEST_KEYS = {"target_manifest_sha256", "extracted_at_utc", "extraction_method", "files"}
INPUT_ROW_KEYS = {
    "run_id",
    "artifact_path",
    "source_path",
    "source_commit",
    "upstream_git_blob_sha1",
    "bytes",
    "sha256",
}
TRIAGE_KEYS = {
    "target_manifest_sha256",
    "adjudication_state",
    "positive_control_detection_state",
    "rows",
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

VERIFICATION_STATUSES = {"verified", "refuted", "unverifiable", "no_runtime_atoms"}
FUNCTION_VERIFICATION_STATUSES = {"verified", "refuted", "unverifiable", "blocked"}
CONCLUSIVE_VERIFICATION_STATUSES = {"verified", "refuted"}
DETECTION_STATES = {
    "missed_no_machine_candidate",
    "inconclusive_environment_or_extraction",
    "candidate_unadjudicated",
    "confirmed_detected",
    "candidates_refuted",
}
ADJUDICATION_STATES = {"pending_independent_human", "partial", "complete"}
PRE_ADJUDICATION_FORBIDDEN_BUCKETS = {
    "positive_control_true_positive",
    "positive_control_candidate_refuted",
    "false_positive",
    "unrelated_true_defect",
}
SOLVER_ENVIRONMENT_MARKERS = ("timeout", "timed out", "deadline exceeded")
SOLVER_INCONCLUSIVE_MARKERS = (
    "mumei verify failed",
    "status=unknown",
    "solver unknown",
    "z3 unknown",
    "input_error",
    "inconclusive",
)
FORBIDDEN_FLAGS = ["--enable-native-replay", "--enable-body-port", "--auto-heal", "--auto-migrate"]
FORBIDDEN_SECRET_PATTERNS = ["sk-or-", "Bearer ", "OPENROUTER_API_KEY=", "OPENAI_API_KEY=", "LLM_API_KEY="]

CANDIDATE_VULNERABLE_SUFFIXES = (
    "inputs/vulnerable/werkzeug/sansio/multipart.py",
    "inputs/vulnerable/werkzeug/formparser.py",
)

EXPECTED_ARTIFACT_FILES = frozenset(
    [
        "target_manifest.json",
        "werkzeug-LICENSE.txt",
        "input_snapshot_manifest.json",
        "run_manifest.json",
        "triage_verdicts.json",
        "inputs/vulnerable/werkzeug/sansio/multipart.py",
        "inputs/vulnerable/werkzeug/formparser.py",
        "inputs/patched/werkzeug/sansio/multipart.py",
        "inputs/patched/werkzeug/formparser.py",
    ]
    + [
        f"{run_id}{suffix}"
        for run_id in ("werkzeug_multipart_vulnerable", "werkzeug_multipart_patched")
        for suffix in (".audit.json", ".sarif.json", ".stdout.txt", ".stderr.txt")
    ]
)
assert len(EXPECTED_ARTIFACT_FILES) == 17


INPUT_LAYOUT_FILES = {
    "werkzeug_multipart_vulnerable": ["sansio/multipart.py", "formparser.py"],
    "werkzeug_multipart_patched": ["sansio/multipart.py", "formparser.py"],
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def reject_non_json_constant(value: str) -> None:
    raise ValueError(f"non-JSON constant {value}")


def strict_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"non-finite JSON number {value}")
    return parsed


def strict_json_loads(text: str) -> object:
    """Parse JSON rejecting duplicate keys, NaN/Infinity constants and overflow numbers."""

    def no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate key {key}")
            result[key] = value
        return result

    return json.loads(
        text,
        object_pairs_hook=no_duplicates,
        parse_constant=reject_non_json_constant,
        parse_float=strict_float,
    )


def normalize_candidate_text(text: str) -> str:
    return " ".join(text.casefold().split())


def candidate_file_match(finding: dict) -> bool:
    source_file = finding.get("source_file")
    if not isinstance(source_file, str):
        return False
    normalized = source_file.replace("\\", "/").rstrip("/")
    return normalized.endswith(CANDIDATE_VULNERABLE_SUFFIXES)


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


def solver_failure_bucket(finding: dict) -> str | None:
    message = finding.get("message")
    if not isinstance(message, str):
        return None
    text = normalize_candidate_text(message)
    solver_context = any(marker in text for marker in ("mumei", "z3", "solver", "verify", "verification"))
    if "mumei verify failed to start" in text or (
        solver_context and any(marker in text for marker in SOLVER_ENVIRONMENT_MARKERS)
    ):
        return "environment_or_budget_failure"
    if any(marker in text for marker in SOLVER_INCONCLUSIVE_MARKERS):
        return "unsupported_or_inconclusive"
    return None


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


def canonical_probe_stdout(stdout_json: dict) -> str:
    return json.dumps(stdout_json, sort_keys=True, separators=(",", ":")) + "\n"


def audit_argv(
    *,
    home: str,
    tmpdir: str,
    mumei_bin: str,
    pythonpath: str,
    venv_python: str,
    input_dir_abs: str,
    artifact_root_abs: str,
    run_id: str,
) -> list[str]:
    """Construct the exact frozen 28-token audit argv array."""
    return [
        "/usr/bin/env",
        "-i",
        "PATH=/usr/bin:/bin",
        f"HOME={home}",
        f"TMPDIR={tmpdir}",
        "LC_ALL=C.UTF-8",
        "MUMEI_SPEC_CACHE_DIR=",
        "PYTHON_DOTENV_DISABLED=1",
        "PYTHONHASHSEED=0",
        f"MUMEI_BIN={mumei_bin}",
        f"PYTHONPATH={pythonpath}",
        venv_python,
        "-B",
        "-m",
        "agent",
        "audit",
        "--code-file",
        input_dir_abs,
        "--language",
        "python",
        "--format",
        "json",
        "--output",
        f"{artifact_root_abs}/{run_id}.audit.json",
        "--sarif-output",
        f"{artifact_root_abs}/{run_id}.sarif.json",
        "--fail-on",
        "never",
    ]


def construction_argv(*, uv: str, base_python: str, build_root: str) -> list[str]:
    """Construct the exact frozen 13-token uv construction argv array."""
    return [
        uv,
        "--no-config",
        "sync",
        "--locked",
        "--no-install-project",
        "--no-managed-python",
        "--no-python-downloads",
        "--no-cache",
        "--no-build",
        "--python",
        base_python,
        "--project",
        build_root,
    ]


def probe_argv(*, venv_python: str) -> list[str]:
    return [venv_python, "-B", "-c", PROBE_CODE]


def closed_env(*, home: str, tmpdir: str, mumei_bin: str, pythonpath: str) -> dict[str, str]:
    """The exact nine-key closed environment for audit/probe processes."""
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": home,
        "TMPDIR": tmpdir,
        "LC_ALL": "C.UTF-8",
        "MUMEI_SPEC_CACHE_DIR": "",
        "PYTHON_DOTENV_DISABLED": "1",
        "PYTHONHASHSEED": "0",
        "MUMEI_BIN": mumei_bin,
        "PYTHONPATH": pythonpath,
    }


def construction_env(*, home: str, tmpdir: str) -> dict[str, str]:
    return {"HOME": home, "PATH": "/usr/bin:/bin", "TMPDIR": tmpdir}
