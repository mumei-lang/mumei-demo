"""Execute the pre-registered Werkzeug positive-control audit measurement.

This runner is the single execution implementation of the merged
pre-registration. It must run exactly once per measurement. It never executes
target code: the audit only reads the pinned Werkzeug source files as input
data. The frozen audit command is a 28-token JSON argv array executed directly
(exec form, never a shell string); stdout/stderr capture is a runner contract
using exclusive-write handles on the final evidence files.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from werkzeug_positive_control_common import (
    ARTIFACT_ROOT_SUFFIX,
    ENV_KEYSET,
    EXTERNAL_TIMEOUT_SECONDS,
    PREREGISTRATION_DOC_PATH,
    PREREGISTRATION_DOC_SHA256,
    PREREGISTRATION_MERGE_COMMIT,
    RUN_IDS,
    SCHEMA,
    TARGET_MANIFEST_REPO_PATH,
    TARGET_MANIFEST_SHA256,
    audit_argv,
    candidate_match,
    canonical_probe_stdout,
    closed_env,
    construction_argv,
    construction_env,
    pre_adjudication_bucket,
    probe_argv,
    sha256_bytes,
    sha256_path,
    strict_json_loads,
    zero_llm_usage,
)


class ProtocolError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ProtocolError(message)


def run_capture(argv: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    completed = subprocess.run(argv, cwd=cwd, env=env, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise ProtocolError(f"command failed: {' '.join(argv)}: {completed.stderr.strip()}")
    return completed.stdout.strip()


def strict_json(path: Path) -> dict:
    try:
        value = strict_json_loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProtocolError(f"malformed JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ProtocolError(f"JSON root must be object: {path}")
    return value


def write_bytes(path: Path, data: bytes) -> None:
    """Exclusive-create write: fail-closed on any preexisting entry or symlink."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def write_json(path: Path, value: dict) -> None:
    write_bytes(path, (json.dumps(value, indent=2, sort_keys=False) + "\n").encode("utf-8"))


# ---------------------------------------------------------------------------
# Merge binding
# ---------------------------------------------------------------------------


def validate_merge_binding(repo_root: Path) -> None:
    require(
        subprocess.run(
            ["git", "-C", str(repo_root), "merge-base", "--is-ancestor", PREREGISTRATION_MERGE_COMMIT, "HEAD"],
            check=False,
        ).returncode
        == 0,
        "pre-registration merge commit is not an ancestor of the execution checkout HEAD",
    )
    tree_manifest = subprocess.check_output(
        ["git", "-C", str(repo_root), "show", f"{PREREGISTRATION_MERGE_COMMIT}:{TARGET_MANIFEST_REPO_PATH}"]
    )
    artifact_manifest = (repo_root / TARGET_MANIFEST_REPO_PATH).read_bytes()
    require(tree_manifest == artifact_manifest, "merge tree target manifest is not byte-identical to the artifact input")
    tree_doc = subprocess.check_output(
        ["git", "-C", str(repo_root), "show", f"{PREREGISTRATION_MERGE_COMMIT}:{PREREGISTRATION_DOC_PATH}"]
    )
    require(sha256_bytes(tree_doc) == PREREGISTRATION_DOC_SHA256, "merge tree pre-registration document digest mismatch")


# ---------------------------------------------------------------------------
# Checkout contamination scanning (no symlink following)
# ---------------------------------------------------------------------------


def symlinked_chain_component(path: Path) -> str | None:
    """Return the first symlinked component of path (itself or any ancestor
    up to the filesystem root), or None when the whole chain is real."""
    current = path
    while True:
        if os.path.islink(current):
            return str(current)
        parent = current.parent
        if parent == current:
            return None
        current = parent


class ScanError(RuntimeError):
    """A directory could not be scanned or an entry classified. Scanning
    errors are never silent absence: they are contamination surface."""


def scan_tree_no_follow(root: Path):
    """Walk root with os.scandir without following symlinks.

    Yields (path, is_dir, is_symlink) for every entry. A symlinked directory is
    reported but never descended. Scan and stat errors raise ScanError —
    absence can never be concluded from an unscannable tree.
    """
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError as exc:
            raise ScanError(f"cannot scan {current}: {exc}") from exc
        for entry in entries:
            entry_path = Path(entry.path)
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError as exc:
                raise ScanError(f"cannot stat {entry_path}: {exc}") from exc
            is_symlink = stat.S_ISLNK(st.st_mode)
            is_dir = stat.S_ISDIR(st.st_mode) and not is_symlink
            yield entry_path, is_dir, is_symlink
            if is_dir:
                stack.append(entry_path)


def scan_checkout_contamination(checkout: Path) -> dict[str, bool]:
    """Pre-audit contamination scan of the pinned checkout.

    No symlink is followed; a symlink inside the checkout is itself
    contamination surface for the `.env`/`.venv`/startup-customization closure
    because its target bytes are uncontrolled.
    """
    pycache_free = True
    venv_free = True
    startup_free = True
    dotenv_absent = True
    try:
        scan = list(scan_tree_no_follow(checkout))
    except ScanError:
        # An unscannable checkout can never certify absence of contamination.
        return {
            "checkout_pycache_free": False,
            "checkout_venv_free": False,
            "checkout_startup_customization_free": False,
            "dotenv_absent_in_checkout": False,
        }
    if any(is_symlink for _path, _is_dir, is_symlink in scan):
        # A symlinked entry is never descended, so its interior cannot be
        # certified free of .env/.venv/startup customization/pycache. The
        # pinned clean checkout contains no legitimate symlinks, so any
        # symlink invalidates the whole closure.
        return {
            "checkout_pycache_free": False,
            "checkout_venv_free": False,
            "checkout_startup_customization_free": False,
            "dotenv_absent_in_checkout": False,
        }
    for path, is_dir, _is_symlink in scan:
        name = path.name
        if is_dir and name == "__pycache__":
            pycache_free = False
        if not is_dir and name.endswith(".pyc"):
            pycache_free = False
        if name == ".venv":
            venv_free = False
        if name in {"sitecustomize.py", "usercustomize.py"}:
            startup_free = False
        if name == ".env":
            dotenv_absent = False
    return {
        "checkout_pycache_free": pycache_free,
        "checkout_venv_free": venv_free,
        "checkout_startup_customization_free": startup_free,
        "dotenv_absent_in_checkout": dotenv_absent,
    }


# ---------------------------------------------------------------------------
# Toolchain validation
# ---------------------------------------------------------------------------


def checkout_index_flag_contamination(checkout: Path) -> bool:
    """True when any index entry carries assume-unchanged or skip-worktree
    flags, which would hide modified bytes from `git status --porcelain`."""
    listing = run_capture(["git", "-C", str(checkout), "ls-files", "-v"])
    return any(line[:1] != "H" for line in listing.splitlines() if line)


def validate_toolchain(args: argparse.Namespace, manifest: dict) -> dict:
    toolchain = manifest["toolchain"]
    checkout = args.mumei_agent_checkout
    symlinked = symlinked_chain_component(checkout)
    require(symlinked is None, f"mumei-agent checkout chain contains a symlink: {symlinked}")
    checks: dict[str, object] = {}
    commit = run_capture(["git", "-C", str(checkout), "rev-parse", "HEAD"])
    checks["mumei_agent_commit_match"] = commit == toolchain["mumei_agent_commit_sha"]
    untracked = run_capture(
        ["git", "-C", str(checkout), "ls-files", "--others", "--exclude-standard"]
    )
    ignored = run_capture(
        ["git", "-C", str(checkout), "ls-files", "--others", "--ignored", "--exclude-standard"]
    )
    untracked_files = sorted(filter(None, untracked.splitlines()))
    ignored_files = sorted(filter(None, ignored.splitlines()))
    porcelain = run_capture(["git", "-C", str(checkout), "status", "--porcelain=v1", "--untracked-files=all"])
    modified = any(line and not line.startswith("??") for line in porcelain.splitlines())
    # `git status` hides modified bytes behind the assume-unchanged and
    # skip-worktree index flags. `git ls-files -v` exposes them: in a clean
    # pinned checkout every entry must be tagged `H` (cached, no flags);
    # a lowercase letter means assume-unchanged and `S`/`s` means
    # skip-worktree — either can conceal modified execution bytes.
    modified = modified or checkout_index_flag_contamination(checkout)
    checks["mumei_agent_untracked_files"] = untracked_files
    checks["mumei_agent_ignored_files"] = ignored_files
    checks["mumei_agent_checkout_clean"] = not modified and not untracked_files
    checks["uv_lock_sha256_match"] = sha256_path(checkout / "uv.lock") == toolchain["mumei_agent_uv_lock_sha256"]
    checks["pyproject_sha256_match"] = sha256_path(checkout / "pyproject.toml") == toolchain["mumei_agent_pyproject_sha256"]
    uv_sha = sha256_path(args.uv_bin)
    checks["uv_binary_sha256_match"] = uv_sha == toolchain["uv_binary_sha256"]
    checks["uv_binary_path"] = str(args.uv_bin)
    checks["uv_version"] = run_capture([str(args.uv_bin), "--version"])
    require(checks["uv_version"] == toolchain["uv_version"], "uv version mismatch")
    python_version = run_capture([str(args.base_python), "-c", "import sys; print(sys.version.split()[0])"])
    require(python_version == toolchain["python_version"], "base python version mismatch")
    mumei_sha = sha256_path(args.mumei_bin)
    require(mumei_sha == toolchain["mumei_binary_sha256"], "mumei binary sha256 mismatch")
    require(run_capture([str(args.mumei_bin), "--version"]) == toolchain["mumei_version"], "mumei version mismatch")
    require(checks["mumei_agent_commit_match"] is True, "mumei-agent commit mismatch")
    require(checks["mumei_agent_checkout_clean"] is True, "mumei-agent checkout is not clean")
    require(not untracked_files, "mumei-agent checkout has untracked files")
    require(checks["uv_lock_sha256_match"] is True, "uv.lock sha256 mismatch")
    require(checks["pyproject_sha256_match"] is True, "pyproject.toml sha256 mismatch")
    require(checks["uv_binary_sha256_match"] is True, "uv binary sha256 mismatch")
    return checks


# ---------------------------------------------------------------------------
# Input extraction (read-only git object reads)
# ---------------------------------------------------------------------------


def git_object_bytes(repo: Path, commit: str, path: str) -> tuple[bytes, str]:
    blob = run_capture(["git", "-C", str(repo), "rev-parse", f"{commit}:{path}"])
    data = subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{path}"])
    return data, blob


def extract_inputs(args: argparse.Namespace, manifest: dict, artifact_root: Path) -> None:
    symlinked = symlinked_chain_component(artifact_root)
    require(symlinked is None, f"artifact root chain contains a symlink: {symlinked}")
    present = scan_artifact_files(artifact_root)
    require(present == {"target_manifest.json"}, f"artifact root is not pre-execution clean: {sorted(present)}")

    rows = []
    license_pin = manifest["license_file"]
    license_bytes, license_blob = git_object_bytes(args.werkzeug_repo, license_pin["source_commit"], license_pin["source_path"])
    require(license_blob == license_pin["git_blob_sha1"], "license upstream blob mismatch")
    require(len(license_bytes) == license_pin["bytes"], "license byte count mismatch")
    require(sha256_bytes(license_bytes) == license_pin["sha256"], "license sha256 mismatch")
    write_bytes(artifact_root / license_pin["path"], license_bytes)

    policy_runs = {row["run_id"]: row for row in manifest["artifact_policy"]["runs"]}
    for target in manifest["targets"]:
        tag_commit = run_capture(
            ["git", "-C", str(args.werkzeug_repo), "rev-parse", f"{target['tag']}^{{commit}}"]
        )
        require(tag_commit == target["commit_sha"], f"tag/commit mismatch: {target['tag']}")
        input_rel = policy_runs[target["run_id"]]["input_dir"]
        for pin in target["files"]:
            upstream_path = "src/" + pin["path"]
            data, blob = git_object_bytes(args.werkzeug_repo, target["commit_sha"], upstream_path)
            require(blob == pin["git_blob_sha1"], f"input blob mismatch: {target['run_id']} {pin['path']}")
            require(len(data) == pin["bytes"], f"input byte count mismatch: {target['run_id']} {pin['path']}")
            require(sha256_bytes(data) == pin["sha256"], f"input sha256 mismatch: {target['run_id']} {pin['path']}")
            require(pin["path"].startswith("werkzeug/"), f"pin path is not package-relative: {pin['path']}")
            artifact_path = f"{input_rel}/{pin['path'][len('werkzeug/'):]}"
            write_bytes(artifact_root / artifact_path, data)
            rows.append(
                {
                    "run_id": target["run_id"],
                    "artifact_path": artifact_path,
                    "source_path": upstream_path,
                    "source_commit": target["commit_sha"],
                    "upstream_git_blob_sha1": blob,
                    "bytes": len(data),
                    "sha256": sha256_bytes(data),
                }
            )

    write_json(
        artifact_root / "input_snapshot_manifest.json",
        {
            "target_manifest_sha256": sha256_path(artifact_root / "target_manifest.json"),
            "extracted_at_utc": utc_now(),
            "extraction_method": "git-show-read-only",
            "files": rows,
        },
    )


def scan_artifact_files(root: Path) -> set[str]:
    """All non-directory entries, including symlinks: a symlinked artifact is
    contamination surface, never invisible to the cleanliness check."""
    present: set[str] = set()
    for path, is_dir, _is_symlink in scan_tree_no_follow(root):
        if not is_dir:
            present.add(path.relative_to(root).as_posix())
    return present


# ---------------------------------------------------------------------------
# Environment construction
# ---------------------------------------------------------------------------


def make_fresh_dir(prefix: str, parent: Path) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix, dir=parent))


def construct_environment(args: argparse.Namespace, manifest: dict, ephemeral_root: Path) -> dict:
    """Build the lock-pinned venv inside a fresh ephemeral build root."""
    toolchain = manifest["toolchain"]
    checkout = args.mumei_agent_checkout
    build_root = make_fresh_dir("werkzeug-build-", ephemeral_root)
    for name, pin_key in (("pyproject.toml", "mumei_agent_pyproject_sha256"), ("uv.lock", "mumei_agent_uv_lock_sha256")):
        data = (checkout / name).read_bytes()
        require(sha256_bytes(data) == toolchain[pin_key], f"{name} copy drifted from pin before construction")
        (build_root / name).write_bytes(data)
    home = make_fresh_dir("construction-home-", ephemeral_root)
    tmpdir = make_fresh_dir("construction-tmp-", ephemeral_root)
    env = construction_env(home=str(home), tmpdir=str(tmpdir))
    argv = construction_argv(uv=str(args.uv_bin), base_python=str(args.base_python), build_root=str(build_root))
    completed = subprocess.run(argv, cwd=build_root, env=env, check=False, capture_output=True, text=True)
    venv_python = build_root / ".venv" / "bin" / "python"
    record = {
        "build_root": build_root,
        "venv_python": venv_python,
        "argv": argv,
        "cwd": str(build_root),
        "env": env,
        "exit_code": completed.returncode,
        "stderr": completed.stderr,
    }
    require(completed.returncode == 0, f"environment construction failed: {completed.stderr.strip()[:200]}")
    require(venv_python.is_file(), "construction did not create the venv interpreter")
    return record


# ---------------------------------------------------------------------------
# Probe execution
# ---------------------------------------------------------------------------


def run_probe(venv_python: Path, build_root: Path, ephemeral_root: Path, mumei_bin: Path, checkout: Path, phase: str) -> dict:
    home = make_fresh_dir(f"probe-home-{phase}-", ephemeral_root)
    tmpdir = make_fresh_dir(f"probe-tmp-{phase}-", ephemeral_root)
    env = closed_env(home=str(home), tmpdir=str(tmpdir), mumei_bin=str(mumei_bin), pythonpath=str(checkout))
    argv = probe_argv(venv_python=str(venv_python))
    completed = subprocess.run(argv, cwd=build_root, env=env, check=False, capture_output=True, text=True)
    row: dict[str, object] = {
        "phase": phase,
        "exit_code": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "env": dict(env),
    }
    try:
        parsed = strict_json_loads(completed.stdout)
    except (ValueError, UnicodeDecodeError):
        parsed = None
    row["stdout_json"] = parsed if isinstance(parsed, dict) else {}
    require(completed.returncode == 0, f"venv probe failed at phase {phase}: {completed.stderr.strip()[:200]}")
    require(completed.stderr == "", f"venv probe stderr non-empty at phase {phase}")
    require(isinstance(parsed, dict), f"venv probe stdout is not a JSON object at phase {phase}")
    require(completed.stdout == canonical_probe_stdout(row["stdout_json"]), f"venv probe stdout is not canonical at phase {phase}")
    return row


def derive_probe_booleans(rows: list[dict], venv_python: Path, build_root: Path, base_realpath: str, installation_root: str, python_version: str) -> dict[str, bool]:
    def every(predicate) -> bool:
        return all(predicate(row["stdout_json"]) for row in rows)

    lex = str(venv_python)
    prefix = str(build_root / ".venv")
    return {
        "venv_probe_executed_after_construction": any(row["phase"] == "after_construction" for row in rows),
        "venv_probe_executed_before_each_audit": all(
            any(row["phase"] == f"before_{run_id}" for row in rows) for run_id in RUN_IDS
        ),
        "venv_probe_sys_executable_matches": every(lambda out: out.get("executable") == lex),
        "venv_probe_sys_prefix_matches": every(lambda out: out.get("prefix") == prefix),
        "venv_probe_base_executable_matches": every(
            lambda out: out.get("real_executable") == base_realpath and out.get("base_executable_realpath") == base_realpath
        ),
        "venv_probe_base_prefix_match": every(lambda out: out.get("base_prefix") == installation_root),
        "venv_probe_version_matches": every(lambda out: out.get("version") == python_version),
    }


# ---------------------------------------------------------------------------
# Audit execution
# ---------------------------------------------------------------------------


def exclusive_write_handle(path: Path):
    """Open path as an exclusive-write handle; fail if it already exists."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    return os.fdopen(fd, "wb")


def execute_audit(
    *,
    run_id: str,
    order: int,
    input_dir_abs: Path,
    input_dir_rel: str,
    artifact_root: Path,
    venv_python: Path,
    mumei_bin: Path,
    checkout: Path,
    ephemeral_root: Path,
) -> dict:
    home = make_fresh_dir(f"audit-home-{run_id}-", ephemeral_root)
    tmpdir = make_fresh_dir(f"audit-tmp-{run_id}-", ephemeral_root)
    workdir = make_fresh_dir(f"audit-work-{run_id}-", ephemeral_root)
    root_abs = str(artifact_root)
    argv = audit_argv(
        home=str(home),
        tmpdir=str(tmpdir),
        mumei_bin=str(mumei_bin),
        pythonpath=str(checkout),
        venv_python=str(venv_python),
        input_dir_abs=str(input_dir_abs),
        artifact_root_abs=root_abs,
        run_id=run_id,
    )
    stdout_path = artifact_root / f"{run_id}.stdout.txt"
    stderr_path = artifact_root / f"{run_id}.stderr.txt"
    started_at = utc_now()
    started = time.monotonic()
    timed_out = False
    with exclusive_write_handle(stdout_path) as stdout_handle, exclusive_write_handle(stderr_path) as stderr_handle:
        process = subprocess.Popen(
            argv,
            cwd=workdir,
            stdout=stdout_handle,
            stderr=stderr_handle,
            start_new_session=True,
        )
        try:
            exit_code = process.wait(timeout=EXTERNAL_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
            import signal

            os.killpg(process.pid, signal.SIGKILL)
            exit_code = process.wait()
    duration = time.monotonic() - started
    require(not timed_out, f"external timeout exceeded for {run_id}")
    return {
        "run_id": run_id,
        "order": order,
        "command": argv,
        "workdir": str(workdir),
        "input_dir": input_dir_rel,
        "audit_json": f"{run_id}.audit.json",
        "sarif_json": f"{run_id}.sarif.json",
        "stdout": f"{run_id}.stdout.txt",
        "stderr": f"{run_id}.stderr.txt",
        "exit_code": exit_code,
        "started_at_utc": started_at,
        "duration_seconds": round(duration, 3),
        "external_timeout_seconds": EXTERNAL_TIMEOUT_SECONDS,
    }


# ---------------------------------------------------------------------------
# Audit output validation and triage
# ---------------------------------------------------------------------------


def string_list(value: object) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        return None
    return list(value)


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


def validate_audit_coverage(audit: dict, input_dir: Path, run_id: str) -> None:
    expected_sources = sorted(
        str(input_dir / rel) for rel in ["sansio/multipart.py", "formparser.py"]
    )
    require(audit.get("source_dir") == str(input_dir), f"audit source_dir mismatch for {run_id}")
    require(audit.get("language") == "python", f"audit language mismatch for {run_id}")
    require(audit.get("total_files") == 2, f"audit did not cover exactly two files for {run_id}")
    require(string_list(audit.get("errors")) is not None, f"audit errors is not a string array for {run_id}")
    require(string_list(audit.get("skipped_rate_limited_files")) is not None, f"skipped_rate_limited_files is not a string array for {run_id}")
    file_results = audit.get("file_results")
    require(isinstance(file_results, list) and len(file_results) == 2, f"file_results does not cover exactly two files for {run_id}")
    actual_sources = sorted(row.get("source_file") for row in file_results if isinstance(row, dict))
    require(actual_sources == expected_sources, f"file_results source coverage mismatch for {run_id}")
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


def build_triage(manifest: dict, artifact_root: Path, audit_outputs: dict[str, dict], run_rows: list[dict]) -> dict:
    rows = []
    terms = manifest["positive_control"]["candidate_match_terms"]
    for target in manifest["targets"]:
        run_id = target["run_id"]
        findings = audit_outputs[run_id].get("findings", [])
        for index, finding in enumerate(findings):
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
    vulnerable_run = RUN_IDS[0]
    vulnerable_candidates = any(row["run_id"] == vulnerable_run and row["candidate_match"] for row in rows)
    vulnerable_failure_rows = any(
        row["run_id"] == vulnerable_run and row["bucket"] in {"environment_or_budget_failure", "unsupported_or_inconclusive"}
        for row in rows
    )
    vulnerable_audit = audit_outputs.get(vulnerable_run, {})
    vulnerable_extraction = vulnerable_audit.get("extraction_summary") if isinstance(vulnerable_audit.get("extraction_summary"), dict) else {}
    vulnerable_incomplete_surface = (
        vulnerable_extraction.get("status") != "full_success"
        or bool(vulnerable_audit.get("errors"))
        or bool(vulnerable_audit.get("skipped_rate_limited_files"))
    )
    vulnerable_process_failure = any(
        isinstance(row, dict) and row.get("run_id") == vulnerable_run and row.get("exit_code") != 0 for row in run_rows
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


# ---------------------------------------------------------------------------
# Main execution
# ---------------------------------------------------------------------------


def execute(args: argparse.Namespace) -> dict:
    started = utc_now()
    repo_root = args.repo_root
    artifact_root = repo_root / ARTIFACT_ROOT_SUFFIX
    target_path = artifact_root / "target_manifest.json"
    require(
        sha256_path(target_path) == TARGET_MANIFEST_SHA256,
        "target manifest does not match the merged pre-registration digest",
    )
    manifest = strict_json(target_path)
    require(manifest.get("schema") == SCHEMA, "target manifest schema mismatch")
    require(manifest.get("registration_status") == "pre_registered", "target manifest is not pre-registered")
    validate_merge_binding(repo_root)
    require(
        [target.get("run_id") for target in manifest["targets"]] == RUN_IDS,
        "target order is not the pre-registered vulnerable-then-patched order",
    )
    execution_commit = run_capture(["git", "-C", str(repo_root), "rev-parse", "HEAD"])

    ephemeral_root = Path(tempfile.mkdtemp(prefix="werkzeug-measurement-"))
    require(not str(ephemeral_root).startswith(str(artifact_root)), "ephemeral root inside artifact root")

    toolchain_checks = validate_toolchain(args, manifest)
    contamination = scan_checkout_contamination(args.mumei_agent_checkout)
    require(all(contamination.values()), "pinned checkout is contaminated before construction")

    construction = construct_environment(args, manifest, ephemeral_root)
    venv_python: Path = construction["venv_python"]
    build_root: Path = construction["build_root"]
    base_realpath = os.path.realpath(str(args.base_python))
    installation_root = os.path.dirname(os.path.dirname(base_realpath))

    probe_rows = [run_probe(venv_python, build_root, ephemeral_root, args.mumei_bin, args.mumei_agent_checkout, "after_construction")]

    extract_inputs(args, manifest, artifact_root)

    policy_runs = {row["run_id"]: row for row in manifest["artifact_policy"]["runs"]}
    run_rows = []
    for order, target in enumerate(manifest["targets"], start=1):
        run_id = target["run_id"]
        pre_audit_scan = scan_checkout_contamination(args.mumei_agent_checkout)
        require(all(pre_audit_scan.values()), f"pinned checkout contaminated before {run_id} audit")
        probe_rows.append(run_probe(venv_python, build_root, ephemeral_root, args.mumei_bin, args.mumei_agent_checkout, f"before_{run_id}"))
        input_rel = policy_runs[run_id]["input_dir"]
        input_dir = artifact_root / input_rel
        for pin in target["files"]:
            data = (input_dir / pin["path"][len("werkzeug/"):]).read_bytes()
            require(len(data) == pin["bytes"], f"vendored input byte count changed before audit: {pin['path']}")
            require(sha256_bytes(data) == pin["sha256"], f"vendored input sha256 changed before audit: {pin['path']}")
        run_rows.append(
            execute_audit(
                run_id=run_id,
                order=order,
                input_dir_abs=input_dir,
                input_dir_rel=input_rel,
                artifact_root=artifact_root,
                venv_python=venv_python,
                mumei_bin=args.mumei_bin,
                checkout=args.mumei_agent_checkout,
                ephemeral_root=ephemeral_root,
            )
        )
    completed = utc_now()

    audit_outputs = load_audit_outputs(artifact_root, run_rows)
    probe_booleans = derive_probe_booleans(
        probe_rows, venv_python, build_root, base_realpath, installation_root, manifest["toolchain"]["python_version"]
    )
    require(all(probe_booleans.values()), "venv probe verification failed")

    harness_provenance = {
        "base_interpreter": {
            "path": str(args.base_python),
            "realpath": base_realpath,
            "installation_root": installation_root,
        },
        **contamination,
        "environment_built_from_pinned_lock": True,
        "environment_construction_command": construction["argv"],
        "environment_construction_cwd": construction["cwd"],
        "environment_construction_env_keyset": sorted(construction["env"]),
        "environment_construction_env_values": dict(construction["env"]),
        "environment_construction_exit_code": construction["exit_code"],
        "mumei_agent_checkout_clean": toolchain_checks["mumei_agent_checkout_clean"],
        "mumei_agent_commit_match": toolchain_checks["mumei_agent_commit_match"],
        "mumei_agent_ignored_files": toolchain_checks["mumei_agent_ignored_files"],
        "mumei_agent_untracked_files": toolchain_checks["mumei_agent_untracked_files"],
        "pyproject_sha256_match": toolchain_checks["pyproject_sha256_match"],
        "python_executable": str(venv_python),
        "python_executable_outside_checkout": os.path.realpath(str(venv_python)) != os.path.realpath(str(args.mumei_agent_checkout))
        and not os.path.realpath(str(venv_python)).startswith(os.path.realpath(str(args.mumei_agent_checkout)) + os.sep),
        "uv_binary_path": toolchain_checks["uv_binary_path"],
        "uv_binary_sha256_match": toolchain_checks["uv_binary_sha256_match"],
        "uv_lock_sha256_match": toolchain_checks["uv_lock_sha256_match"],
        "uv_version": toolchain_checks["uv_version"],
        "venv_probe_argv": probe_argv(venv_python=str(venv_python)),
        "venv_probe_cwd": str(build_root),
        "venv_probe_env_keyset": ENV_KEYSET,
        "venv_probe_runs": probe_rows,
        "venv_python_distinct_from_base": str(venv_python) != str(args.base_python),
        "venv_python_inside_build_root": str(venv_python).startswith(str(build_root)),
        "venv_python_realpath_matches_base": os.path.realpath(str(venv_python)) == base_realpath,
        **probe_booleans,
    }
    environment_checks = {
        "llm_api_key_absent": True,
        "openai_api_key_absent": True,
        "mumei_spec_cache_dir_empty": True,
        "python_dotenv_disabled": True,
        "dotenv_absent_in_mumei_agent_checkout": contamination["dotenv_absent_in_checkout"],
        "mumei_binary_sha256_match": True,
        "uv_lock_sha256_match": toolchain_checks["uv_lock_sha256_match"],
        "pyproject_sha256_match": toolchain_checks["pyproject_sha256_match"],
        "python_version_match": probe_booleans["venv_probe_version_matches"],
    }
    run_manifest = {
        "target_manifest_sha256": sha256_path(artifact_root / "target_manifest.json"),
        "started_at_utc": started,
        "completed_at_utc": completed,
        "mumei_demo_commit": execution_commit,
        "toolchain": manifest["toolchain"],
        "environment_checks": environment_checks,
        "process_env_keys": ENV_KEYSET,
        "harness_provenance": harness_provenance,
        "preregistration_merge_commit": PREREGISTRATION_MERGE_COMMIT,
        "preregistration_doc_sha256": PREREGISTRATION_DOC_SHA256,
        "runs": run_rows,
    }
    write_json(artifact_root / "run_manifest.json", run_manifest)
    write_json(artifact_root / "triage_verdicts.json", build_triage(manifest, artifact_root, audit_outputs, run_rows))

    expected = set(manifest["artifact_policy"]["exact_execution_files"])
    present = scan_artifact_files(artifact_root)
    require(present == expected, f"closed artifact set mismatch: missing={sorted(expected - present)} extra={sorted(present - expected)}")
    return run_manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--werkzeug-repo", type=Path, required=True)
    parser.add_argument("--mumei-agent-checkout", type=Path, required=True)
    parser.add_argument("--mumei-bin", type=Path, required=True)
    parser.add_argument("--base-python", type=Path, required=True)
    parser.add_argument("--uv-bin", type=Path, required=True)
    return parser


def parse_args(argv: list[str]) -> argparse.Namespace:
    args = build_parser().parse_args(argv)
    # Lexical absolute paths only: resolving symlinks here would erase the
    # very contamination the chain checks (artifact root, mumei-agent
    # checkout) exist to reject. Symlinked components are fail-closed
    # protocol violations, never silently canonicalized away.
    args.repo_root = Path(os.path.abspath(args.repo_root))
    args.werkzeug_repo = Path(os.path.abspath(args.werkzeug_repo))
    args.mumei_agent_checkout = Path(os.path.abspath(args.mumei_agent_checkout))
    args.mumei_bin = Path(os.path.abspath(args.mumei_bin))
    args.base_python = Path(os.path.abspath(args.base_python))
    args.uv_bin = Path(os.path.abspath(args.uv_bin))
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
