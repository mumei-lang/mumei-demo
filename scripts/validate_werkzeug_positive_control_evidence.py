"""Closed-world validator for Werkzeug positive-control execution evidence.

Re-derives every check from the recorded evidence bytes alone, plus read-only
git object reads of the pinned merge commit. Never recomputes realpaths against
the live filesystem: base-interpreter comparisons use recorded values only.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from werkzeug_positive_control_common import (
    EXPECTED_ARTIFACT_FILES,
    ADJUDICATION_STATES,
    ARTIFACT_ROOT_SUFFIX,
    BASE_INTERPRETER_KEYS,
    DETECTION_STATES,
    ENV_KEYSET,
    ENVIRONMENT_CHECK_KEYS,
    FIXED_ENV_ASSIGNMENTS,
    FORBIDDEN_FLAGS,
    FORBIDDEN_SECRET_PATTERNS,
    FUNCTION_VERIFICATION_STATUSES,
    HARNESS_PROVENANCE_KEYS,
    INPUT_MANIFEST_KEYS,
    INPUT_ROW_KEYS,
    PRE_ADJUDICATION_FORBIDDEN_BUCKETS,
    PREREGISTRATION_DOC_PATH,
    PREREGISTRATION_DOC_SHA256,
    PREREGISTRATION_MERGE_COMMIT,
    PROBE_CODE,
    PROBE_PHASES,
    PROBE_ROW_KEYS,
    PROBE_STDOUT_JSON_KEYS,
    RUN_IDS,
    RUN_MANIFEST_KEYS,
    RUN_ROW_KEYS,
    SCHEMA,
    TARGET_MANIFEST_REPO_PATH,
    TARGET_MANIFEST_SHA256,
    TRIAGE_KEYS,
    TRIAGE_ROW_KEYS,
    VERIFICATION_STATUSES,
    candidate_match,
    canonical_probe_stdout,
    pre_adjudication_bucket,
    sha256_bytes,
    sha256_path,
    strict_json_loads,
    zero_llm_usage,
)

UTC_Z_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")

EXPECTED_REL_DIRS = {
    "inputs",
    "inputs/vulnerable",
    "inputs/vulnerable/werkzeug",
    "inputs/vulnerable/werkzeug/sansio",
    "inputs/patched",
    "inputs/patched/werkzeug",
    "inputs/patched/werkzeug/sansio",
}


def load_json_bytes(data: bytes, label: str, problems: list[str]) -> object:
    try:
        return strict_json_loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        problems.append(f"{label}: malformed or duplicate-key JSON: {exc}")
        return None


def load_json(path: Path, problems: list[str]) -> dict | None:
    value = load_json_bytes(path.read_bytes(), path.name, problems)
    if not isinstance(value, dict):
        problems.append(f"{path.name}: root must be an object")
        return None
    return value


def git_bytes(repo: Path, spec: str) -> bytes | None:
    completed = subprocess.run(
        ["git", "-C", str(repo), "show", spec], check=False, capture_output=True
    )
    if completed.returncode != 0:
        return None
    return completed.stdout


def git_text(repo: Path, argv: list[str]) -> str | None:
    completed = subprocess.run(["git", "-C", str(repo), *argv], check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        return None
    return completed.stdout.strip()


def is_contained(path_str: str, root_str: str) -> bool:
    """Purely lexical containment check on absolute normalized paths (no filesystem access)."""
    path_norm = os.path.normpath(path_str)
    root_norm = os.path.normpath(root_str)
    return path_norm == root_norm or path_norm.startswith(root_norm + os.sep)


def validate_epoch(iso: str) -> float | None:
    from datetime import UTC, datetime

    if not isinstance(iso, str) or not UTC_Z_RE.match(iso):
        return None
    try:
        parsed = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo != UTC:
        return None
    return parsed.timestamp()


# ---------------------------------------------------------------------------
# Artifact closure
# ---------------------------------------------------------------------------


def validate_artifact_closure(root: Path, expected_files: set[str], problems: list[str]) -> bool:
    """No-follow lstat closure scan. Returns True when contamination-class
    surface was found (symlink, nonregular entry, scan error, unreadable
    entry) — callers must hard-stop before reading any artifact bytes."""
    contaminated = False
    if root.is_symlink():
        problems.append("artifact root is a symlink")
        contaminated = True
    else:
        ancestor = root.parent
        while True:
            if ancestor.is_symlink():
                problems.append(f"artifact root ancestor is a symlink: {ancestor}")
                contaminated = True
                break
            if ancestor.parent == ancestor:
                break
            ancestor = ancestor.parent
    present_files: set[str] = set()
    present_dirs: set[str] = set()
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(os.scandir(current), key=lambda e: e.name)
        except OSError as exc:
            problems.append(f"artifact scan error: {exc}")
            contaminated = True
            continue
        for entry in entries:
            rel = (Path(entry.path).relative_to(root)).as_posix()
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                problems.append(f"artifact entry unreadable: {rel}")
                contaminated = True
                continue
            mode = st.st_mode
            if stat.S_ISLNK(mode):
                problems.append(f"symlink in artifact root: {rel}")
                contaminated = True
                continue
            if stat.S_ISDIR(mode):
                present_dirs.add(rel)
                stack.append(Path(entry.path))
                continue
            if stat.S_ISREG(mode):
                present_files.add(rel)
                continue
            problems.append(f"non-regular artifact entry (FIFO/socket/device): {rel}")
            contaminated = True
    extra_dirs = present_dirs - EXPECTED_REL_DIRS
    if extra_dirs:
        problems.append(f"unexpected directories in artifact root: {sorted(extra_dirs)}")
    if present_files != expected_files:
        missing = sorted(expected_files - present_files)
        extra = sorted(present_files - expected_files)
        problems.append(f"closed artifact set mismatch: missing={missing} extra={extra}")
    return contaminated


# ---------------------------------------------------------------------------
# Command argv validation
# ---------------------------------------------------------------------------


def validate_command_array(
    row: dict,
    run_id: str,
    artifact_root_abs: str,
    input_dir_rel: str,
    problems: list[str],
) -> dict[str, str] | None:
    """Validate the exact frozen 28-token argv. Returns env assignments or None."""
    command = row.get("command")
    if not isinstance(command, list) or any(not isinstance(token, str) for token in command):
        problems.append(f"run command is not a JSON argv array of strings for {run_id}")
        return None
    if len(command) != 28:
        problems.append(f"run command does not have exactly 28 tokens for {run_id}")
        return None
    ok = True

    def expect(index: int, exact: str, label: str) -> None:
        nonlocal ok
        if command[index] != exact:
            problems.append(f"run command token {index} is not exactly {label} for {run_id}")
            ok = False

    expect(0, "/usr/bin/env", "'/usr/bin/env'")
    expect(1, "-i", "'-i'")
    expect(2, "PATH=/usr/bin:/bin", "'PATH=/usr/bin:/bin'")
    expect(5, "LC_ALL=C.UTF-8", "'LC_ALL=C.UTF-8'")
    expect(6, "MUMEI_SPEC_CACHE_DIR=", "'MUMEI_SPEC_CACHE_DIR=' empty")
    expect(7, "PYTHON_DOTENV_DISABLED=1", "'PYTHON_DOTENV_DISABLED=1'")
    expect(8, "PYTHONHASHSEED=0", "'PYTHONHASHSEED=0'")
    assignments: dict[str, str] = {}
    for index, key in ((3, "HOME"), (4, "TMPDIR"), (9, "MUMEI_BIN"), (10, "PYTHONPATH")):
        token = command[index]
        prefix = key + "="
        if not token.startswith(prefix):
            problems.append(f"run command token {index} is not a {key} assignment for {run_id}")
            ok = False
            continue
        value = token[len(prefix):]
        assignments[key] = value
        if not value.startswith("/"):
            problems.append(f"run command {key} value is not an absolute path for {run_id}")
            ok = False
    venv_python = command[11]
    if not venv_python.startswith("/"):
        problems.append(f"venv interpreter is not an absolute path for {run_id}")
        ok = False
    if not venv_python.endswith("/.venv/bin/python"):
        problems.append(f"venv interpreter is not the lexical '<build-root>/.venv/bin/python' path for {run_id}")
        ok = False
    expect(12, "-B", "'-B'")
    expect(13, "-m", "'-m'")
    expect(14, "agent", "'agent'")
    expect(15, "audit", "'audit'")
    expect(16, "--code-file", "'--code-file'")
    expected_input = f"{artifact_root_abs}/{input_dir_rel}"
    if command[17] != expected_input:
        problems.append(f"--code-file is not the byte-exact absolute artifact input directory for {run_id}")
        ok = False
    expect(18, "--language", "'--language'")
    expect(19, "python", "'python'")
    expect(20, "--format", "'--format'")
    expect(21, "json", "'json'")
    expect(22, "--output", "'--output'")
    if command[23] != f"{artifact_root_abs}/{run_id}.audit.json":
        problems.append(f"--output is not the final artifact audit path for {run_id}")
        ok = False
    expect(24, "--sarif-output", "'--sarif-output'")
    if command[25] != f"{artifact_root_abs}/{run_id}.sarif.json":
        problems.append(f"--sarif-output is not the final artifact sarif path for {run_id}")
        ok = False
    expect(26, "--fail-on", "'--fail-on'")
    expect(27, "never", "'never'")
    for flag in FORBIDDEN_FLAGS:
        if flag in command:
            problems.append(f"forbidden flag in run command for {run_id}: {flag}")
            ok = False
    for token in command:
        if token in {">", ">>", "2>", "2>>", "|", ";", "&&", "||"} or token.startswith((">", "2>")):
            problems.append(f"redirection or shell control token in run command for {run_id}")
            ok = False
    if not ok:
        return None
    return assignments


def extract_env_assignments(row: dict) -> dict[str, str] | None:
    command = row.get("command") if isinstance(row, dict) else None
    if not isinstance(command, list) or len(command) != 28:
        return None
    assignments: dict[str, str] = {}
    for index, key in ((3, "HOME"), (4, "TMPDIR"), (9, "MUMEI_BIN"), (10, "PYTHONPATH")):
        token = command[index]
        prefix = key + "="
        if token.startswith(prefix):
            assignments[key] = token[len(prefix):]
    return assignments


# ---------------------------------------------------------------------------
# Freshness validation (narrowed: three mechanical properties only)
# ---------------------------------------------------------------------------


def validate_freshness_values(values: list[tuple[str, str]], artifact_root_abs: str, checkout: str, problems: list[str]) -> None:
    """Validate absoluteness, outsideness, and union distinctness of every recorded
    HOME/TMPDIR value across all processes (construction, probes, audits).

    values: list of (label, path) for every HOME and TMPDIR of every process.
    The union is validated pairwise — cross-role reuse such as one process's
    HOME equalling another's TMPDIR is void surface. Fresh-empty creation and
    never-reuse are NOT machine-verified here: they are runner construction
    procedure attestations.
    """
    seen: dict[str, str] = {}
    for label, value in values:
        if not isinstance(value, str) or not value.startswith("/"):
            problems.append(f"ephemeral directory value is not an absolute path: {label}")
            continue
        if is_contained(value, artifact_root_abs):
            problems.append(f"ephemeral directory inside the artifact root: {label}")
        if checkout and is_contained(value, checkout):
            problems.append(f"ephemeral directory inside the pinned checkout: {label}")
        if value in seen:
            problems.append(f"ephemeral directory reused across processes or roles: {label} duplicates {seen[value]}")
        else:
            seen[value] = label


# ---------------------------------------------------------------------------
# Harness provenance validation
# ---------------------------------------------------------------------------


def validate_probe_runs(
    hp: dict,
    venv_python_expected: str | None,
    build_root: str | None,
    base: dict | None,
    pinned_python_version: str,
    artifact_root_abs: str,
    pinned_values: dict[str, set],
    freshness: list[tuple[str, str]],
    problems: list[str],
) -> None:
    rows = hp.get("venv_probe_runs")
    if not isinstance(rows, list) or len(rows) != 3:
        problems.append("venv_probe_runs is not exactly three rows")
        return
    if [row.get("phase") if isinstance(row, dict) else None for row in rows] != PROBE_PHASES:
        problems.append("venv_probe_runs phases are not the fixed order after_construction/vulnerable/patched")
    for row in rows:
        if not isinstance(row, dict):
            problems.append("venv probe row is not an object")
            continue
        phase = row.get("phase", "<unknown>")
        if set(row) != PROBE_ROW_KEYS:
            problems.append(f"venv probe row keys mismatch for {phase}")
            continue
        if type(row["exit_code"]) is not int or row["exit_code"] != 0:
            problems.append(f"venv probe exit code is not integer zero for {phase}")
        if row["stderr"] != "":
            problems.append(f"venv probe stderr is not exactly empty for {phase}")
        stdout_json = row["stdout_json"]
        if not isinstance(stdout_json, dict) or set(stdout_json) != PROBE_STDOUT_JSON_KEYS:
            problems.append(f"venv probe stdout_json keys mismatch for {phase}")
            continue
        if row["stdout"] != canonical_probe_stdout(stdout_json):
            problems.append(f"venv probe stdout is not canonical compact JSON plus exactly one newline for {phase}")
        env = row["env"]
        if not isinstance(env, dict) or set(env) != set(ENV_KEYSET):
            problems.append(f"venv probe env keys mismatch for {phase}")
        else:
            for key, fixed in FIXED_ENV_ASSIGNMENTS.items():
                if env.get(key) != fixed:
                    problems.append(f"venv probe env {key} is not the exact fixed assignment for {phase}")
            for key in ("MUMEI_BIN", "PYTHONPATH"):
                if not isinstance(env.get(key), str) or not env[key].startswith("/"):
                    problems.append(f"venv probe env {key} is not an absolute pinned path for {phase}")
            for key in ("MUMEI_BIN", "PYTHONPATH"):
                if isinstance(env.get(key), str):
                    pinned_values[key].add(env[key])
            freshness.append((f"probe {phase} HOME", env.get("HOME", "")))
            freshness.append((f"probe {phase} TMPDIR", env.get("TMPDIR", "")))
        out = stdout_json
        if venv_python_expected is not None and out.get("executable") != venv_python_expected:
            problems.append(f"venv probe sys.executable does not equal the lexical venv invocation path for {phase}")
        if build_root is not None and out.get("prefix") != f"{build_root}/.venv":
            problems.append(f"venv probe sys.prefix is not exactly '<build-root>/.venv' for {phase}")
        if base is not None:
            if out.get("real_executable") != base.get("realpath"):
                problems.append(f"venv probe real_executable does not equal the recorded base realpath for {phase}")
            if out.get("base_executable_realpath") != base.get("realpath"):
                problems.append(f"venv probe base_executable_realpath does not equal the recorded base realpath for {phase}")
            if out.get("base_prefix") != base.get("installation_root"):
                problems.append(f"venv probe base_prefix does not equal the recorded base installation root for {phase}")
        if out.get("version") != pinned_python_version:
            problems.append(f"venv probe version is not the pinned python version for {phase}")


def validate_harness_provenance(
    hp: object,
    manifest: dict,
    artifact_root_abs: str,
    pinned_values: dict[str, set],
    freshness: list[tuple[str, str]],
    problems: list[str],
) -> None:
    if not isinstance(hp, dict):
        problems.append("harness_provenance is not an object")
        return
    if sorted(hp) != HARNESS_PROVENANCE_KEYS:
        missing = sorted(set(HARNESS_PROVENANCE_KEYS) - set(hp))
        extra = sorted(set(hp) - set(HARNESS_PROVENANCE_KEYS))
        problems.append(f"harness provenance keys mismatch: missing={missing} extra={extra}")
        return

    boolean_keys = [
        "checkout_pycache_free",
        "checkout_startup_customization_free",
        "checkout_venv_free",
        "dotenv_absent_in_checkout",
        "environment_built_from_pinned_lock",
        "mumei_agent_checkout_clean",
        "mumei_agent_commit_match",
        "pyproject_sha256_match",
        "python_executable_outside_checkout",
        "uv_binary_sha256_match",
        "uv_lock_sha256_match",
        "venv_probe_base_executable_matches",
        "venv_probe_base_prefix_match",
        "venv_probe_executed_after_construction",
        "venv_probe_executed_before_each_audit",
        "venv_probe_sys_executable_matches",
        "venv_probe_sys_prefix_matches",
        "venv_probe_version_matches",
        "venv_python_distinct_from_base",
        "venv_python_inside_build_root",
        "venv_python_realpath_matches_base",
    ]
    for key in boolean_keys:
        if hp[key] is not True:
            problems.append(f"harness provenance boolean is not exactly true: {key}")

    if hp["mumei_agent_untracked_files"] != []:
        problems.append("mumei_agent_untracked_files is not empty")
    ignored = hp["mumei_agent_ignored_files"]
    if not isinstance(ignored, list) or any(not isinstance(item, str) for item in ignored):
        problems.append("mumei_agent_ignored_files is not a string array")
    else:
        for entry in ignored:
            if (
                entry.startswith("/")
                or "\\" in entry
                or "\x00" in entry
                or entry.endswith("/")
                or ".." in entry.split("/")
                or entry.split("/")[0] in {"", "."}
            ):
                problems.append(f"ignored file entry is not a strict relative file path: {entry!r}")
            lowered = entry.lower()
            if (
                ("__pycache__" in entry or lowered.endswith(".pyc"))
                and hp["checkout_pycache_free"] is True
            ):
                problems.append(f"contradiction: ignored pycache artifact present but checkout_pycache_free true: {entry}")
            if ".venv" in entry.split("/") and hp["checkout_venv_free"] is True:
                problems.append(f"contradiction: ignored .venv artifact present but checkout_venv_free true: {entry}")
            if os.path.basename(entry) == ".env" and hp["dotenv_absent_in_checkout"] is True:
                problems.append(f"contradiction: ignored .env present but dotenv_absent_in_checkout true: {entry}")
            if os.path.basename(entry) in {"sitecustomize.py", "usercustomize.py"} and hp["checkout_startup_customization_free"] is True:
                problems.append(f"contradiction: ignored startup customization present but checkout_startup_customization_free true: {entry}")

    # Construction shape
    argv = hp["environment_construction_command"]
    if not isinstance(argv, list) or len(argv) != 13 or any(not isinstance(t, str) for t in argv):
        problems.append("environment_construction_command is not a 13-token argv array")
    else:
        static_positions = {
            1: "--no-config",
            2: "sync",
            3: "--locked",
            4: "--no-install-project",
            5: "--no-managed-python",
            6: "--no-python-downloads",
            7: "--no-cache",
            8: "--no-build",
            9: "--python",
            11: "--project",
        }
        for index, exact in static_positions.items():
            if argv[index] != exact:
                problems.append(f"construction argv token {index} is not exactly '{exact}'")
        if not argv[0].startswith("/"):
            problems.append("construction argv0 is not an absolute uv path")
        if not argv[10].startswith("/"):
            problems.append("construction --python value is not an absolute base interpreter path")
        if not argv[12].startswith("/"):
            problems.append("construction --project value is not an absolute build root path")
    cwd = hp["environment_construction_cwd"]
    if not isinstance(cwd, str) or not cwd.startswith("/"):
        problems.append("environment_construction_cwd is not an absolute path")
    elif isinstance(argv, list) and len(argv) == 13 and argv[12] != cwd:
        problems.append("environment_construction_cwd does not equal the build root")
    if hp["environment_construction_env_keyset"] != ["HOME", "PATH", "TMPDIR"]:
        problems.append("environment_construction_env_keyset is not exactly HOME/PATH/TMPDIR sorted")
    values = hp["environment_construction_env_values"]
    if not isinstance(values, dict) or set(values) != {"HOME", "PATH", "TMPDIR"}:
        problems.append("environment_construction_env_values keys mismatch")
    else:
        if values["PATH"] != "/usr/bin:/bin":
            problems.append("construction PATH is not exactly /usr/bin:/bin")
        freshness.append(("construction HOME", values.get("HOME", "")))
        freshness.append(("construction TMPDIR", values.get("TMPDIR", "")))
    if type(hp["environment_construction_exit_code"]) is not int or hp["environment_construction_exit_code"] != 0:
        problems.append("environment_construction_exit_code is not integer zero")

    if not isinstance(hp["uv_version"], str) or not hp["uv_version"].startswith("uv "):
        problems.append("uv_version is not a uv version string")
    if not isinstance(hp["uv_binary_path"], str) or not hp["uv_binary_path"].startswith("/"):
        problems.append("uv_binary_path is not an absolute path")
    if isinstance(argv, list) and len(argv) == 13 and hp["uv_binary_path"] != argv[0]:
        problems.append("uv_binary_path does not equal construction argv0")

    # base_interpreter
    base = hp["base_interpreter"]
    if not isinstance(base, dict) or set(base) != BASE_INTERPRETER_KEYS:
        problems.append("base_interpreter keys mismatch")
        base = None
    else:
        if isinstance(argv, list) and len(argv) == 13 and base["path"] != argv[10]:
            problems.append("base_interpreter.path is not byte-identical to the construction --python token")
        if not isinstance(base["realpath"], str) or not base["realpath"].startswith("/"):
            problems.append("base_interpreter.realpath is not an absolute path")
        expected_root = os.path.dirname(os.path.dirname(base["realpath"]))
        if base["installation_root"] != expected_root:
            problems.append("base_interpreter.installation_root is not dirname(dirname(realpath))")

    # python executable binding
    python_executable = hp["python_executable"]
    if not isinstance(python_executable, str) or not python_executable.startswith("/"):
        problems.append("python_executable is not an absolute path")
        python_executable = None
    elif not python_executable.endswith("/.venv/bin/python"):
        problems.append("python_executable is not the lexical venv interpreter path")

    build_root = cwd if isinstance(cwd, str) and cwd.startswith("/") else None
    if python_executable is not None and build_root is not None:
        if python_executable != f"{build_root}/.venv/bin/python":
            problems.append("python_executable is not exactly '<build-root>/.venv/bin/python'")

    # probe argv / cwd / env keyset
    if python_executable is not None:
        expected_probe_argv = [python_executable, "-B", "-c", PROBE_CODE]
        if hp["venv_probe_argv"] != expected_probe_argv:
            problems.append("venv_probe_argv is not the exact frozen probe argv")
    if hp["venv_probe_cwd"] != build_root:
        problems.append("venv_probe_cwd is not the build root")
    if hp["venv_probe_env_keyset"] != ENV_KEYSET:
        problems.append("venv_probe_env_keyset is not the exact sorted allowlist")

    toolchain = manifest.get("toolchain", {})
    pinned_python_version = toolchain.get("python_version", "")
    validate_probe_runs(
        hp,
        python_executable,
        build_root,
        base,
        pinned_python_version,
        artifact_root_abs,
        pinned_values,
        freshness,
        problems,
    )

    # cross-check consistency between python_executable and probe stdout executable
    if hp["venv_probe_sys_executable_matches"] is True and python_executable is not None:
        rows = hp.get("venv_probe_runs")
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and isinstance(row.get("stdout_json"), dict):
                    if row["stdout_json"].get("executable") != python_executable:
                        problems.append("probe executable inconsistent with python_executable despite true boolean")


# ---------------------------------------------------------------------------
# Audit output validation
# ---------------------------------------------------------------------------


def string_list(value: object) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        return None
    return list(value)


def function_verification_mapping_valid(value: object) -> bool:
    if value is None:
        return True
    if not isinstance(value, dict):
        return False
    return all(isinstance(key, str) and status in FUNCTION_VERIFICATION_STATUSES for key, status in value.items())


def verification_surface_valid(audit: dict) -> bool:
    if audit.get("verification_status") not in VERIFICATION_STATUSES:
        return False
    file_results = audit.get("file_results")
    if not isinstance(file_results, list):
        return False
    for row in file_results:
        if not isinstance(row, dict):
            return False
        if row.get("verification_status") not in VERIFICATION_STATUSES:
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
    return all(isinstance(status, str) and status in {"verified", "refuted"} for status in value.values())


def non_empty_conclusive_directory_projection(value: object) -> bool:
    if not isinstance(value, dict) or not value:
        return False
    return all(non_empty_conclusive_function_projection(mapping) for mapping in value.values())


def verification_conclusive_for_miss(audit: dict) -> bool:
    directory_status = audit.get("verification_status")
    if directory_status not in {"verified", "refuted"}:
        return False
    directory_mapping = audit.get("function_verification")
    if directory_status == "refuted" and not non_empty_conclusive_directory_projection(directory_mapping):
        return False
    file_results = audit.get("file_results")
    if not isinstance(file_results, list):
        return False
    for row in file_results:
        if not isinstance(row, dict) or row.get("verification_status") not in {"verified", "refuted"}:
            return False
        if row.get("verification_status") == "refuted" and not non_empty_conclusive_function_projection(row.get("function_verification")):
            return False
        if any(status not in {"verified", "refuted"} for status in function_statuses(row.get("function_verification"))):
            return False
    return all(status in {"verified", "refuted"} for status in function_statuses(directory_mapping))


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


def validate_audit_output(
    audit: object,
    label: str,
    run_id: str,
    artifact_root_abs: str,
    input_dir_rel: str,
    problems: list[str],
) -> dict | None:
    if not isinstance(audit, dict):
        problems.append(f"{label}: audit root is not an object")
        return None
    input_dir_abs = f"{artifact_root_abs}/{input_dir_rel}"
    expected_sources = sorted(f"{input_dir_abs}/{rel}" for rel in ["sansio/multipart.py", "formparser.py"])
    if audit.get("source_dir") != input_dir_abs:
        problems.append(f"audit source_dir mismatch for {run_id}")
    if audit.get("language") != "python":
        problems.append(f"audit language mismatch for {run_id}")
    if audit.get("total_files") != 2:
        problems.append(f"audit did not cover exactly two files for {run_id}")
    if string_list(audit.get("errors")) is None:
        problems.append(f"audit errors is not a string array for {run_id}")
    if string_list(audit.get("skipped_rate_limited_files")) is None:
        problems.append(f"skipped_rate_limited_files is not a string array for {run_id}")
    if not zero_llm_usage(audit.get("llm_usage")):
        problems.append(f"unacceptable recorded LLM usage for {run_id}")
    file_results = audit.get("file_results")
    if not isinstance(file_results, list) or len(file_results) != 2:
        problems.append(f"file_results does not cover exactly two files for {run_id}")
    else:
        actual_sources = sorted(row.get("source_file") for row in file_results if isinstance(row, dict))
        if actual_sources != expected_sources:
            problems.append(f"file_results source coverage mismatch for {run_id}")
        for row in file_results:
            if not isinstance(row, dict):
                problems.append(f"file_results row is not an object for {run_id}")
                continue
            if row.get("extraction_status") not in {"full", "partial", "failed"}:
                problems.append(f"file extraction status is not recognized for {run_id}")
            if string_list(row.get("errors")) is None:
                problems.append(f"file errors is not a string array for {run_id}")
            if not zero_llm_usage(row.get("llm_usage")):
                problems.append(f"unacceptable per-file recorded LLM usage for {run_id}")
            if row.get("spec_extraction_llm") is not False:
                problems.append(f"spec_extraction_llm is not exactly false for {run_id}")
        extraction = audit.get("extraction_summary")
        if not isinstance(extraction, dict):
            problems.append(f"extraction summary missing for {run_id}")
        else:
            expected_summary = extraction_totals(file_results)
            for key, expected in expected_summary.items():
                if extraction.get(key) != expected:
                    problems.append(f"extraction summary {key} mismatch for {run_id}")
    if hidden_operational_errors(audit):
        problems.append(f"operational errors are not surfaced as environment findings for {run_id}")
    if not verification_surface_valid(audit):
        problems.append(f"verification status vocabulary is missing or unrecognized for {run_id}")
    findings = audit.get("findings")
    if not isinstance(findings, list):
        problems.append(f"findings is not an array for {run_id}")
    else:
        for finding in findings:
            if not isinstance(finding, dict):
                problems.append(f"finding is not an object for {run_id}")
                continue
            if finding.get("evidence_tier") == "llm_hypothesis":
                problems.append(f"llm_hypothesis evidence tier for {run_id}")
    return audit


# ---------------------------------------------------------------------------
# Main validation
# ---------------------------------------------------------------------------


def _validate(root: Path, repo_root: Path) -> dict:
    problems: list[str] = []
    if not root.is_dir():
        return {"outcome": "not_established", "problems": ["artifact root missing"]}
    artifact_root_abs = str(root)

    # Closure before any byte read: the frozen exact 17-file contract is
    # verified with a no-follow lstat scan, and contamination-class surface
    # (symlink, dangling symlink, nonregular entry, scan error, unreadable
    # entry) hard-stops validation before a single artifact byte is read.
    # Only then are manifest/input/audit bytes opened.
    closure_contamination = validate_artifact_closure(root, set(EXPECTED_ARTIFACT_FILES), problems)
    if closure_contamination:
        return {"outcome": "not_established", "problems": problems}

    target_path = root / "target_manifest.json"
    if not target_path.is_file():
        return {"outcome": "not_established", "problems": problems + ["missing target_manifest.json"]}
    target_bytes = target_path.read_bytes()
    if sha256_bytes(target_bytes) != TARGET_MANIFEST_SHA256:
        problems.append("target manifest does not match the merged pre-registration digest")
    manifest = load_json(target_path, problems)
    if manifest is None:
        return {"outcome": "not_established", "problems": problems}
    if manifest.get("schema") != SCHEMA:
        problems.append("target manifest schema mismatch")
    artifact_policy = manifest.get("artifact_policy")
    if not isinstance(artifact_policy, dict):
        problems.append("artifact_policy missing or not object")
        return {"outcome": "not_established", "problems": problems}
    if set(artifact_policy.get("exact_execution_files", [])) != set(EXPECTED_ARTIFACT_FILES):
        problems.append("artifact_policy exact_execution_files does not match the frozen exact artifact file set")
    expected_files = set(EXPECTED_ARTIFACT_FILES)

    # Merge binding: the merge commit must be an ancestor of the execution
    # checkout. The measurement runs on a main checkout in practice; any
    # checkout whose HEAD descends from the merge commit satisfies the
    # anti-backdating property this binding exists for, and HEAD is the only
    # ref guaranteed to exist in detached CI checkouts.
    ancestor = subprocess.run(
        ["git", "-C", str(repo_root), "merge-base", "--is-ancestor", PREREGISTRATION_MERGE_COMMIT, "HEAD"],
        check=False,
    )
    if ancestor.returncode != 0:
        problems.append("pre-registration merge commit is not an ancestor of the execution checkout HEAD")
    tree_manifest = git_bytes(repo_root, f"{PREREGISTRATION_MERGE_COMMIT}:{TARGET_MANIFEST_REPO_PATH}")
    if tree_manifest is None:
        problems.append("merge tree does not contain the target manifest")
    elif tree_manifest != target_bytes:
        problems.append("merge tree target manifest is not byte-identical to the artifact input")
    tree_doc = git_bytes(repo_root, f"{PREREGISTRATION_MERGE_COMMIT}:{PREREGISTRATION_DOC_PATH}")
    if tree_doc is None:
        problems.append("merge tree does not contain the pre-registration document")
    elif sha256_bytes(tree_doc) != PREREGISTRATION_DOC_SHA256:
        problems.append("merge tree pre-registration document digest mismatch")
    merge_epoch_text = git_text(repo_root, ["show", "-s", "--format=%ct", PREREGISTRATION_MERGE_COMMIT])
    merge_epoch = float(merge_epoch_text) if merge_epoch_text and merge_epoch_text.isdigit() else None
    if merge_epoch is None:
        problems.append("merge commit timestamp unreadable")


    secret_scan_files: list[Path] = []
    scan_stack = [root]
    while scan_stack:
        current = scan_stack.pop()
        try:
            scan_entries = list(os.scandir(current))
        except OSError:
            continue
        for scan_entry in scan_entries:
            entry_path = Path(scan_entry.path)
            if scan_entry.is_symlink():
                continue  # never follow; closure validation reports it
            if scan_entry.is_dir(follow_symlinks=False):
                scan_stack.append(entry_path)
            elif scan_entry.is_file(follow_symlinks=False):
                secret_scan_files.append(entry_path)
    for path in sorted(secret_scan_files):
        text = path.read_bytes().decode("utf-8", errors="ignore")
        for token in FORBIDDEN_SECRET_PATTERNS:
            if token in text:
                problems.append(f"secret-shaped token in {path.relative_to(root).as_posix()}")

    license_pin = manifest.get("license_file", {})
    license_path = root / license_pin.get("path", "werkzeug-LICENSE.txt")
    if license_path.is_file():
        license_bytes = license_path.read_bytes()
        if len(license_bytes) != license_pin.get("bytes") or sha256_bytes(license_bytes) != license_pin.get("sha256"):
            problems.append("license bytes do not match target manifest pin")
    elif license_path.name in expected_files:
        problems.append("missing license artifact")

    targets = manifest.get("targets", [])
    if not isinstance(targets, list) or any(not isinstance(t, dict) for t in targets):
        problems.append("targets is not an array of objects")
        targets = []
    if [t.get("run_id") for t in targets] != RUN_IDS:
        problems.append("target run order is not the pre-registered vulnerable-then-patched order")
    target_by_run = {t.get("run_id"): t for t in targets}
    policy_runs = artifact_policy.get("runs", [])
    policy_input_dirs = {row.get("run_id"): row.get("input_dir") for row in policy_runs if isinstance(row, dict)}

    # Input snapshot manifest
    input_manifest_path = root / "input_snapshot_manifest.json"
    if input_manifest_path.is_file():
        input_manifest = load_json(input_manifest_path, problems)
        if input_manifest is not None:
            if set(input_manifest) != INPUT_MANIFEST_KEYS:
                problems.append("input_snapshot_manifest top-level keys mismatch")
            if input_manifest.get("target_manifest_sha256") != sha256_bytes(target_bytes):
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
                files = target.get("files", [])
                if not isinstance(files, list):
                    continue
                for pin in files:
                    if not isinstance(pin, dict):
                        continue
                    if not str(pin.get("path", "")).startswith("werkzeug/"):
                        problems.append(f"pin path is not package-relative: {pin.get('path')}")
                        continue
                    artifact_path = f"{input_dir}/{pin['path'][len('werkzeug/'):]}"
                    expected_input_rows.append((target["run_id"], artifact_path, pin))
            if len(rows) != len(expected_input_rows):
                problems.append("input snapshot row count mismatch")
            for row, expected in zip(rows, expected_input_rows, strict=False):
                run_id, artifact_path, pin = expected
                if not isinstance(row, dict) or set(row) != INPUT_ROW_KEYS:
                    problems.append(f"input snapshot row keys mismatch for {artifact_path}")
                    continue
                expected_row = {
                    "run_id": run_id,
                    "artifact_path": artifact_path,
                    "source_path": "src/" + pin["path"],
                    "source_commit": target_by_run[run_id]["commit_sha"],
                    "upstream_git_blob_sha1": pin["git_blob_sha1"],
                    "bytes": pin["bytes"],
                    "sha256": pin["sha256"],
                }
                if row != expected_row:
                    problems.append(f"input snapshot row mismatch for {artifact_path}")
                input_path = root / artifact_path
                data = input_path.read_bytes() if input_path.is_file() else b""
                if len(data) != pin["bytes"] or sha256_bytes(data) != pin["sha256"]:
                    problems.append(f"vendored input bytes mismatch for {artifact_path}")

    # Run manifest
    run_manifest_path = root / "run_manifest.json"
    run_rows: list[dict] = []
    audit_outputs: dict[str, dict] = {}
    freshness: list[tuple[str, str]] = []
    if run_manifest_path.is_file():
        run_manifest = load_json(run_manifest_path, problems)
    else:
        run_manifest = None
        problems.append("missing run_manifest.json")
    if run_manifest is not None:
        if set(run_manifest) != RUN_MANIFEST_KEYS:
            problems.append("run_manifest top-level keys mismatch")
        if run_manifest.get("target_manifest_sha256") != sha256_bytes(target_bytes):
            problems.append("run manifest target manifest sha256 mismatch")
        if run_manifest.get("toolchain") != manifest.get("toolchain"):
            problems.append("run manifest toolchain does not echo target manifest exactly")
        env_checks = run_manifest.get("environment_checks")
        if not isinstance(env_checks, dict) or set(env_checks) != ENVIRONMENT_CHECK_KEYS or not all(v is True for v in env_checks.values()):
            problems.append("environment checks are not exactly the required true boolean set")
        if run_manifest.get("process_env_keys") != ENV_KEYSET:
            problems.append("process_env_keys is not the exact sorted closed allowlist")
        if run_manifest.get("preregistration_merge_commit") != PREREGISTRATION_MERGE_COMMIT:
            problems.append("run manifest merge commit does not equal the hardcoded pre-registration merge commit")
        if run_manifest.get("preregistration_doc_sha256") != PREREGISTRATION_DOC_SHA256:
            problems.append("run manifest pre-registration document digest mismatch")
        if not re.fullmatch(r"[0-9a-f]{40}", str(run_manifest.get("mumei_demo_commit", ""))):
            problems.append("mumei_demo_commit is not a full lowercase commit sha")

        rows = run_manifest.get("runs")
        if not isinstance(rows, list):
            problems.append("run_manifest runs is not an array")
            rows = []
        object_rows = [row for row in rows if isinstance(row, dict)]
        if [row.get("run_id") for row in object_rows] != RUN_IDS or [row.get("order") for row in object_rows] != [1, 2]:
            problems.append("run rows are not exactly vulnerable order 1 then patched order 2")
        starts: dict[str, float] = {}
        pythonpath_values: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                problems.append("run rows contain a non-object row")
                continue
            run_id = row.get("run_id", "<unknown>")
            if set(row) != RUN_ROW_KEYS:
                problems.append(f"run row keys mismatch for {run_id}")
                continue
            run_rows.append(row)
            expected_input_dir = policy_input_dirs.get(run_id)
            if not isinstance(expected_input_dir, str) or row["input_dir"] != expected_input_dir:
                problems.append(f"run input_dir is not the artifact-relative pinned input directory for {run_id}")
                continue
            for filename_key, suffix in (("audit_json", ".audit.json"), ("sarif_json", ".sarif.json"), ("stdout", ".stdout.txt"), ("stderr", ".stderr.txt")):
                if row[filename_key] != f"{run_id}{suffix}":
                    problems.append(f"run row {filename_key} is not the exact artifact filename for {run_id}")
            if type(row["external_timeout_seconds"]) is not int or row["external_timeout_seconds"] != 600:
                problems.append(f"external timeout is not exactly integer 600 for {run_id}")
            # Per the merged pre-registration, a nonzero audit exit code is
            # operational failure surface that degrades the evidence to
            # inconclusive_environment_or_extraction; it is NOT a
            # fail-closed evidence/void surface. Only the integer type is
            # validated here — the detection-state recomputation accounts
            # for nonzero exits.
            if type(row["exit_code"]) is not int:
                problems.append(f"run row exit code is not an integer for {run_id}")
            duration = row["duration_seconds"]
            if type(duration) not in {int, float} or isinstance(duration, bool) or not math.isfinite(duration):
                problems.append(f"run row duration is not a finite number for {run_id}")
            elif duration < 0 or duration > row["external_timeout_seconds"]:
                problems.append(f"run duration negative or exceeding the external timeout for {run_id}")
            start_epoch = validate_epoch(row["started_at_utc"])
            if start_epoch is None:
                problems.append(f"run row started_at_utc is malformed or non-UTC for {run_id}")
            else:
                starts[run_id] = start_epoch
                if merge_epoch is not None and start_epoch <= merge_epoch:
                    problems.append(f"audit process did not start strictly after the merge commit timestamp for {run_id}")
            workdir = row["workdir"]
            if not isinstance(workdir, str) or not workdir.startswith("/"):
                problems.append(f"run workdir is not an absolute path for {run_id}")
            else:
                if is_contained(workdir, artifact_root_abs):
                    problems.append(f"run workdir inside the artifact root for {run_id}")
                input_root = f"{artifact_root_abs}/{row['input_dir']}"
                if is_contained(workdir, input_root):
                    problems.append(f"run workdir inside the input root for {run_id}")
            assignments = validate_command_array(row, run_id, artifact_root_abs, row["input_dir"], problems)
            if assignments is not None:
                freshness.append((f"audit {run_id} HOME", assignments.get("HOME", "")))
                freshness.append((f"audit {run_id} TMPDIR", assignments.get("TMPDIR", "")))
                if "PYTHONPATH" in assignments:
                    pythonpath_values.add(assignments["PYTHONPATH"])
                if is_contained(assignments.get("MUMEI_BIN", "/"), artifact_root_abs):
                    problems.append(f"MUMEI_BIN inside the artifact root for {run_id}")
        if len(starts) == 2 and starts.get(RUN_IDS[0], 0) >= starts.get(RUN_IDS[1], 1):
            problems.append("vulnerable audit did not start before the patched audit")
        if len({row.get("workdir") for row in run_rows}) != len(run_rows):
            problems.append("run workdirs are not distinct across runs")

        pinned_values: dict[str, set] = {"MUMEI_BIN": set(), "PYTHONPATH": set()}
        validate_harness_provenance(
            run_manifest.get("harness_provenance"), manifest, artifact_root_abs, pinned_values, freshness, problems
        )
        for row in run_rows:
            assignments = extract_env_assignments(row)
            if assignments is not None:
                pinned_values["MUMEI_BIN"].add(assignments.get("MUMEI_BIN", ""))
                pinned_values["PYTHONPATH"].add(assignments.get("PYTHONPATH", ""))
        for key, values in pinned_values.items():
            if len(values) != 1:
                problems.append(f"pinned dynamic value {key} is not byte-identical across probe and audit records")
        hp_obj = run_manifest.get("harness_provenance")
        if isinstance(hp_obj, dict) and isinstance(hp_obj.get("python_executable"), str):
            for row in run_rows:
                command = row.get("command")
                if isinstance(command, list) and len(command) == 28 and command[11] != hp_obj["python_executable"]:
                    problems.append(f"run command venv interpreter does not equal harness provenance python_executable for {row.get('run_id', '<unknown>')}")

        # cross-role union freshness validation
        checkout = next(iter(pinned_values["PYTHONPATH"]), "")
        validate_freshness_values(freshness, artifact_root_abs, checkout, problems)

        # Audit outputs
        for row in run_rows:
            audit_path = root / row["audit_json"]
            sarif_path = root / row["sarif_json"]
            if audit_path.is_file():
                audit = load_json(audit_path, problems)
                validated = validate_audit_output(
                    audit, audit_path.name, row["run_id"], artifact_root_abs, row["input_dir"], problems
                )
                if validated is not None:
                    audit_outputs[row["run_id"]] = validated
            if sarif_path.is_file():
                load_json(sarif_path, problems)

    # Triage
    triage_path = root / "triage_verdicts.json"
    if triage_path.is_file() and audit_outputs:
        triage = load_json(triage_path, problems)
        if triage is not None:
            if set(triage) != TRIAGE_KEYS:
                problems.append("triage_verdicts top-level keys mismatch")
            if triage.get("target_manifest_sha256") != sha256_bytes(target_bytes):
                problems.append("triage target manifest sha256 mismatch")
            if triage.get("adjudication_state") not in ADJUDICATION_STATES:
                problems.append("triage adjudication state is not recognized")
            if triage.get("positive_control_detection_state") not in DETECTION_STATES:
                problems.append("triage detection state is not recognized")
            triage_rows = triage.get("rows")
            if not isinstance(triage_rows, list):
                problems.append("triage rows is not an array")
                triage_rows = []
            terms = manifest.get("positive_control", {}).get("candidate_match_terms", [])
            expected_rows = []
            for target in targets:
                run_id = target["run_id"]
                audit = audit_outputs.get(run_id)
                if audit is None:
                    continue
                findings = audit.get("findings", [])
                if not isinstance(findings, list):
                    continue
                for index, finding in enumerate(findings):
                    if not isinstance(finding, dict):
                        continue
                    matched = bool(target["role"] == "vulnerable_positive_control" and candidate_match(finding, terms))
                    expected_rows.append(
                        {
                            "run_id": run_id,
                            "file": finding.get("source_file"),
                            "finding_index": index,
                            "fingerprint": finding.get("fingerprint"),
                            "bucket": pre_adjudication_bucket(finding, matched),
                            "candidate_match": matched,
                            "adjudicator": None,
                            "source_lines": [],
                        }
                    )
            if len(triage_rows) != len(expected_rows):
                problems.append("triage row count does not match machine finding count")
            for row in triage_rows:
                if not isinstance(row, dict) or set(row) != TRIAGE_ROW_KEYS:
                    problems.append("triage row keys mismatch")
                    continue
                if row["bucket"] in PRE_ADJUDICATION_FORBIDDEN_BUCKETS:
                    problems.append("triage fabricates a final adjudication bucket before independent human review")
                if row["adjudicator"] is not None:
                    problems.append("triage adjudicator is not null before independent human adjudication")
                if row["source_lines"] != []:
                    problems.append("triage source_lines is not empty before independent human adjudication")
                rationale = row.get("rationale")
                if not isinstance(rationale, str) or not rationale or "pending" not in rationale.casefold():
                    problems.append("triage rationale does not state independent human adjudication is pending")
            for row, expected in zip(triage_rows, expected_rows, strict=False):
                if not isinstance(row, dict) or set(row) != TRIAGE_ROW_KEYS:
                    continue
                for key in ("run_id", "file", "finding_index", "fingerprint", "bucket", "candidate_match"):
                    if row.get(key) != expected[key]:
                        problems.append(f"triage row does not match deterministic recomputation: {key} for finding {expected['finding_index']} of {expected['run_id']}")
                        break

            # detection state recomputation
            vulnerable_run = RUN_IDS[0]
            vulnerable_candidates = any(r["run_id"] == vulnerable_run and r["candidate_match"] for r in expected_rows)
            vulnerable_failure_rows = any(
                r["run_id"] == vulnerable_run and r["bucket"] in {"environment_or_budget_failure", "unsupported_or_inconclusive"}
                for r in expected_rows
            )
            vulnerable_audit = audit_outputs.get(vulnerable_run, {})
            extraction = vulnerable_audit.get("extraction_summary") if isinstance(vulnerable_audit.get("extraction_summary"), dict) else {}
            incomplete = (
                extraction.get("status") != "full_success"
                or bool(vulnerable_audit.get("errors"))
                or bool(vulnerable_audit.get("skipped_rate_limited_files"))
            )
            process_failure = any(
                row.get("run_id") == vulnerable_run and row.get("exit_code") != 0 for row in run_rows
            )
            verification_incomplete = not verification_conclusive_for_miss(vulnerable_audit)
            if vulnerable_candidates:
                expected_state = "candidate_unadjudicated"
            elif vulnerable_failure_rows or incomplete or process_failure or verification_incomplete:
                expected_state = "inconclusive_environment_or_extraction"
            else:
                expected_state = "missed_no_machine_candidate"
            if triage.get("positive_control_detection_state") != expected_state:
                problems.append("positive control detection state does not match deterministic recomputation")

    return {"outcome": "valid" if not problems else "not_established", "problems": problems}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_root", type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv or sys.argv[1:])
    # The artifact root must stay a lexical absolute path: resolving it
    # would erase symlink contamination that closure validation exists to
    # detect. The repo root is only a git-object read reference and may be
    # resolved.
    result = _validate(Path(os.path.abspath(args.artifact_root)), args.repo_root.resolve())
    for problem in result["problems"]:
        print(f"problem: {problem}")
    print(f"outcome: {result['outcome']}")
    return 0 if result["outcome"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
