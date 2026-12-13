"""Mutation-regression tests for the Werkzeug positive-control execution machinery.

Every mutation test first proves the baseline valid synthetic bundle passes the
validator, then asserts a specific fail-closed problem substring — never merely
a nonzero outcome. No audit, measurement, or target execution occurs anywhere
in this file: all evidence is synthetic fixtures.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_werkzeug_positive_control as runner
import validate_werkzeug_positive_control_evidence as validator
import werkzeug_positive_control_common as common

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "werkzeug_positive_control"
REAL_MANIFEST = REPO_ROOT / "proofs" / "oss_positive_control_werkzeug_multipart_limit" / "target_manifest.json"

BUILD_ROOT = "/tmp/wztest-build"
VENV_PYTHON = f"{BUILD_ROOT}/.venv/bin/python"
BASE_PYTHON = "/usr/bin/python3.12"
BASE_REALPATH = "/usr/bin/python3.12"
BASE_INSTALL_ROOT = "/usr"
UV_PATH = "/tmp/wztest-bin/uv"
CHECKOUT = "/tmp/wztest-checkout"
MUMEI_BIN = "/tmp/wztest-bin/mumei"

INPUT_PINS = {
    ("vulnerable", "sansio/multipart.py"): {
        "pin_path": "werkzeug/sansio/multipart.py",
        "bytes": 11490,
        "sha256": "bbf5cbb3af2dbcfd803bbd3862ae73660ed9374037dd241a65f404e3482c76ea",
        "blob": "fc873537877a2036449149cb43de4e679a925b6c",
        "commit": "9caf72ac060181a3171d91fd12279e071df430ca",
    },
    ("vulnerable", "formparser.py"): {
        "pin_path": "werkzeug/formparser.py",
        "bytes": 15305,
        "sha256": "f6d38540d88e220c2b62d43a17bc01a8c64778d8b6ece58247e3b5b45f61ea0a",
        "blob": "e4b1f27fdec294785acc099e967ad1ddfdb4b53c",
        "commit": "9caf72ac060181a3171d91fd12279e071df430ca",
    },
    ("patched", "sansio/multipart.py"): {
        "pin_path": "werkzeug/sansio/multipart.py",
        "bytes": 11637,
        "sha256": "7cc1a063d0af3034603602a8cf3d9c048a7488dd84304d8820e061df4ebf11cb",
        "blob": "731be0336537c8ce283b9d8dca17be821c8c6afa",
        "commit": "5eaefc3996aa5cc8c5237d8b82f1b89eed6ea624",
    },
    ("patched", "formparser.py"): {
        "pin_path": "werkzeug/formparser.py",
        "bytes": 15849,
        "sha256": "9a4acff23e02631b61b98b4d44fb129ffc71ceca4b2c94657238293cd00605ba",
        "blob": "3c6875e265d3560a685d2f98d4f15bfbe0559112",
        "commit": "5eaefc3996aa5cc8c5237d8b82f1b89eed6ea624",
    },
}


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def probe_stdout_json() -> dict:
    return {
        "base_executable": BASE_PYTHON,
        "base_executable_realpath": BASE_REALPATH,
        "base_prefix": BASE_INSTALL_ROOT,
        "executable": VENV_PYTHON,
        "prefix": f"{BUILD_ROOT}/.venv",
        "real_executable": BASE_REALPATH,
        "version": "3.12.16",
    }


def probe_env(home: str, tmpdir: str) -> dict:
    return {
        "HOME": home,
        "LC_ALL": "C.UTF-8",
        "MUMEI_BIN": MUMEI_BIN,
        "MUMEI_SPEC_CACHE_DIR": "",
        "PATH": "/usr/bin:/bin",
        "PYTHONHASHSEED": "0",
        "PYTHONPATH": CHECKOUT,
        "PYTHON_DOTENV_DISABLED": "1",
        "TMPDIR": tmpdir,
    }


def probe_row(phase: str, index: int) -> dict:
    out = probe_stdout_json()
    return {
        "phase": phase,
        "exit_code": 0,
        "stdout": common.canonical_probe_stdout(out),
        "stderr": "",
        "stdout_json": out,
        "env": probe_env(f"/tmp/wztest-eph/probe-home-{index}", f"/tmp/wztest-eph/probe-tmp-{index}"),
    }


def harness_provenance() -> dict:
    return {
        "base_interpreter": {
            "path": BASE_PYTHON,
            "realpath": BASE_REALPATH,
            "installation_root": BASE_INSTALL_ROOT,
        },
        "checkout_pycache_free": True,
        "checkout_startup_customization_free": True,
        "checkout_venv_free": True,
        "dotenv_absent_in_checkout": True,
        "environment_built_from_pinned_lock": True,
        "environment_construction_command": common.construction_argv(uv=UV_PATH, base_python=BASE_PYTHON, build_root=BUILD_ROOT),
        "environment_construction_cwd": BUILD_ROOT,
        "environment_construction_env_keyset": ["HOME", "PATH", "TMPDIR"],
        "environment_construction_env_values": {
            "HOME": "/tmp/wztest-eph/construction-home",
            "PATH": "/usr/bin:/bin",
            "TMPDIR": "/tmp/wztest-eph/construction-tmp",
        },
        "environment_construction_exit_code": 0,
        "mumei_agent_checkout_clean": True,
        "mumei_agent_commit_match": True,
        "mumei_agent_ignored_files": [],
        "mumei_agent_untracked_files": [],
        "pyproject_sha256_match": True,
        "python_executable": VENV_PYTHON,
        "python_executable_outside_checkout": True,
        "uv_binary_path": UV_PATH,
        "uv_binary_sha256_match": True,
        "uv_lock_sha256_match": True,
        "uv_version": "uv 0.13.13 (x86_64-unknown-linux-gnu)",
        "venv_probe_argv": [VENV_PYTHON, "-B", "-c", common.PROBE_CODE],
        "venv_probe_base_executable_matches": True,
        "venv_probe_base_prefix_match": True,
        "venv_probe_cwd": BUILD_ROOT,
        "venv_probe_env_keyset": common.ENV_KEYSET,
        "venv_probe_executed_after_construction": True,
        "venv_probe_executed_before_each_audit": True,
        "venv_probe_runs": [probe_row(phase, index) for index, phase in enumerate(common.PROBE_PHASES)],
        "venv_probe_sys_executable_matches": True,
        "venv_probe_sys_prefix_matches": True,
        "venv_probe_version_matches": True,
        "venv_python_distinct_from_base": True,
        "venv_python_inside_build_root": True,
        "venv_python_realpath_matches_base": True,
    }


def run_row(run_id: str, order: int, artifact_root: Path, started: str) -> dict:
    input_rel = f"inputs/{'vulnerable' if 'vulnerable' in run_id else 'patched'}/werkzeug"
    tag = "vuln" if "vulnerable" in run_id else "patched"
    argv = common.audit_argv(
        home=f"/tmp/wztest-eph/audit-home-{tag}",
        tmpdir=f"/tmp/wztest-eph/audit-tmp-{tag}",
        mumei_bin=MUMEI_BIN,
        pythonpath=CHECKOUT,
        venv_python=VENV_PYTHON,
        input_dir_abs=f"{artifact_root}/{input_rel}",
        artifact_root_abs=str(artifact_root),
        run_id=run_id,
    )
    return {
        "run_id": run_id,
        "order": order,
        "command": argv,
        "workdir": f"/tmp/wztest-eph/audit-work-{tag}",
        "input_dir": input_rel,
        "audit_json": f"{run_id}.audit.json",
        "sarif_json": f"{run_id}.sarif.json",
        "stdout": f"{run_id}.stdout.txt",
        "stderr": f"{run_id}.stderr.txt",
        "exit_code": 0,
        "started_at_utc": started,
        "duration_seconds": 12.5,
        "external_timeout_seconds": 600,
    }


def audit_json(run_id: str, artifact_root: Path, findings: list | None = None) -> dict:
    input_rel = f"inputs/{'vulnerable' if 'vulnerable' in run_id else 'patched'}/werkzeug"
    input_abs = f"{artifact_root}/{input_rel}"
    file_results = []
    for rel in ["formparser.py", "sansio/multipart.py"]:
        file_results.append(
            {
                "source_file": f"{input_abs}/{rel}",
                "verification_status": "verified",
                "extraction_status": "full",
                "errors": [],
                "spec_extraction_llm": False,
                "llm_usage": None,
            }
        )
    return {
        "source_dir": input_abs,
        "language": "python",
        "total_files": 2,
        "errors": [],
        "skipped_rate_limited_files": [],
        "llm_usage": None,
        "verification_status": "verified",
        "file_results": file_results,
        "extraction_summary": {
            "status": "full_success",
            "total_files": 2,
            "full_count": 2,
            "partial_count": 0,
            "failed_count": 0,
            "full_files": sorted(f"{input_abs}/{rel}" for rel in ["formparser.py", "sansio/multipart.py"]),
            "partial_files": [],
            "failed_files": [],
        },
        "findings": findings or [],
    }


def build_valid_bundle(tmp_path: Path) -> Path:
    root = tmp_path / "artifact"
    root.mkdir()
    manifest_bytes = REAL_MANIFEST.read_bytes()
    (root / "target_manifest.json").write_bytes(manifest_bytes)
    manifest = json.loads(manifest_bytes)

    for (role, rel), pin in INPUT_PINS.items():
        src = FIXTURES / "inputs" / role / "werkzeug" / rel
        dest = root / "inputs" / role / "werkzeug" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    (root / "werkzeug-LICENSE.txt").write_bytes((FIXTURES / "werkzeug-LICENSE.txt").read_bytes())

    rows = []
    for role, run_id in (("vulnerable", "werkzeug_multipart_vulnerable"), ("patched", "werkzeug_multipart_patched")):
        for rel in ["sansio/multipart.py", "formparser.py"]:
            pin = INPUT_PINS[(role, rel)]
            rows.append(
                {
                    "run_id": run_id,
                    "artifact_path": f"inputs/{role}/werkzeug/{rel}",
                    "source_path": "src/" + pin["pin_path"],
                    "source_commit": pin["commit"],
                    "upstream_git_blob_sha1": pin["blob"],
                    "bytes": pin["bytes"],
                    "sha256": pin["sha256"],
                }
            )
    write_json(
        root / "input_snapshot_manifest.json",
        {
            "target_manifest_sha256": common.sha256_bytes(manifest_bytes),
            "extracted_at_utc": "2026-12-12T07:50:00Z",
            "extraction_method": "git-show-read-only",
            "files": rows,
        },
    )

    run_rows = [
        run_row("werkzeug_multipart_vulnerable", 1, root, "2026-12-12T08:00:00Z"),
        run_row("werkzeug_multipart_patched", 2, root, "2026-12-12T08:05:00Z"),
    ]
    write_json(
        root / "run_manifest.json",
        {
            "target_manifest_sha256": common.sha256_bytes(manifest_bytes),
            "started_at_utc": "2026-12-12T07:55:00Z",
            "completed_at_utc": "2026-12-12T08:06:00Z",
            "mumei_demo_commit": "0" * 40,
            "toolchain": manifest["toolchain"],
            "environment_checks": {key: True for key in common.ENVIRONMENT_CHECK_KEYS},
            "process_env_keys": common.ENV_KEYSET,
            "harness_provenance": harness_provenance(),
            "preregistration_merge_commit": common.PREREGISTRATION_MERGE_COMMIT,
            "preregistration_doc_sha256": common.PREREGISTRATION_DOC_SHA256,
            "runs": run_rows,
        },
    )
    for run_id in common.RUN_IDS:
        write_json(root / f"{run_id}.audit.json", audit_json(run_id, root))
        write_json(root / f"{run_id}.sarif.json", {"version": "2.1.0", "runs": []})
        (root / f"{run_id}.stdout.txt").write_text("", encoding="utf-8")
        (root / f"{run_id}.stderr.txt").write_text("", encoding="utf-8")
    write_json(
        root / "triage_verdicts.json",
        {
            "target_manifest_sha256": common.sha256_bytes(manifest_bytes),
            "adjudication_state": "pending_independent_human",
            "positive_control_detection_state": "missed_no_machine_candidate",
            "rows": [],
        },
    )
    return root


def validate(root: Path) -> list[str]:
    return validator._validate(root, REPO_ROOT)["problems"]


def mutate_json(root: Path, name: str, mutate) -> None:
    path = root / name
    value = json.loads(path.read_text(encoding="utf-8"))
    mutate(value)
    write_json(path, value)


def assert_problem(root: Path, substring: str) -> None:
    problems = validate(root)
    assert any(substring in problem for problem in problems), (
        f"expected problem containing {substring!r}, got: {problems}"
    )


@pytest.fixture()
def bundle(tmp_path: Path) -> Path:
    return build_valid_bundle(tmp_path)


# ---------------------------------------------------------------------------
# Baseline
# ---------------------------------------------------------------------------


def test_baseline_valid_bundle_passes(bundle: Path) -> None:
    problems = validate(bundle)
    assert problems == [], f"baseline bundle must be valid, got: {problems}"


def test_fixture_input_bytes_match_preregistered_pins() -> None:
    for (role, rel), pin in INPUT_PINS.items():
        data = (FIXTURES / "inputs" / role / "werkzeug" / rel).read_bytes()
        assert len(data) == pin["bytes"]
        assert common.sha256_bytes(data) == pin["sha256"]
    license_bytes = (FIXTURES / "werkzeug-LICENSE.txt").read_bytes()
    assert len(license_bytes) == 1475
    assert common.sha256_bytes(license_bytes) == "3b49dcee4105eb37bac10faf1be260408fe85d252b8e9df2e0979fc1e094437b"


# ---------------------------------------------------------------------------
# Strict JSON parsing
# ---------------------------------------------------------------------------


def test_strict_json_rejects_overflow_to_inf() -> None:
    assert json.loads("1e999") == float("inf")  # naive parser accepts overflow
    with pytest.raises(ValueError):
        common.strict_json_loads("1e999")


def test_strict_json_rejects_nan_infinity_duplicate_keys() -> None:
    for bad in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValueError):
            common.strict_json_loads(bad)
    with pytest.raises(ValueError):
        common.strict_json_loads('{"a": 1, "a": 2}')
    assert json.loads('{"a": 1, "a": 2}') == {"a": 2}  # naive parser keeps last duplicate


def test_mutation_overflow_number_in_run_manifest(bundle: Path) -> None:
    path = bundle / "run_manifest.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"duration_seconds": 12.5', '"duration_seconds": 1e999', 1), encoding="utf-8")
    assert_problem(bundle, "malformed or duplicate-key JSON")


def test_mutation_duplicate_key_in_run_manifest(bundle: Path) -> None:
    path = bundle / "run_manifest.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"duration_seconds": 12.5', '"duration_seconds": 12.5, "duration_seconds": 12.5', 1), encoding="utf-8")
    assert_problem(bundle, "malformed or duplicate-key JSON")


# ---------------------------------------------------------------------------
# Command argv mutations
# ---------------------------------------------------------------------------


def mutate_command(bundle: Path, mutate, run_index: int = 0) -> None:
    mutate_json(
        bundle,
        "run_manifest.json",
        lambda rm: mutate(rm["runs"][run_index]["command"]),
    )


def test_mutation_command_shell_string(bundle: Path) -> None:
    def mut(cmd):
        mutate_json(bundle, "run_manifest.json", lambda rm: rm["runs"][0].__setitem__("command", "/usr/bin/env -i true"))
    mut(None)
    assert_problem(bundle, "not a JSON argv array")


def test_mutation_command_token_count_27(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.pop())
    assert_problem(bundle, "exactly 28 tokens")


def test_mutation_command_unqualified_env(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(0, "env"))
    assert_problem(bundle, "token 0 is not exactly '/usr/bin/env'")


def test_mutation_command_missing_dash_i(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(1, "-u"))
    assert_problem(bundle, "token 1 is not exactly '-i'")


def test_mutation_command_env_assignment_reordered(bundle: Path) -> None:
    def mut(cmd):
        cmd[3], cmd[4] = cmd[4], cmd[3]
    mutate_command(bundle, mut)
    assert_problem(bundle, "not a HOME assignment")


def test_mutation_command_path_assignment_drift(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(2, "PATH=/usr/bin"))
    assert_problem(bundle, "token 2 is not exactly 'PATH=/usr/bin:/bin'")


def test_mutation_command_hashseed_missing_value(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(8, "PYTHONHASHSEED=1"))
    assert_problem(bundle, "token 8 is not exactly 'PYTHONHASHSEED=0'")


def test_mutation_command_b_removed(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(12, "-O"))
    assert_problem(bundle, "token 12 is not exactly '-B'")


def test_mutation_command_b_moved(bundle: Path) -> None:
    def mut(cmd):
        cmd[12], cmd[11] = cmd[11], cmd[12]
    mutate_command(bundle, mut)
    assert_problem(bundle, "token 12 is not exactly '-B'")


def test_mutation_command_relative_pythonpath(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(10, "PYTHONPATH=relative/checkout"))
    assert_problem(bundle, "PYTHONPATH value is not an absolute path")


def test_mutation_command_relative_venv_python(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(11, ".venv/bin/python"))
    assert_problem(bundle, "venv interpreter is not an absolute path")


def test_mutation_command_venv_not_lexical_path(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(11, "/usr/bin/python3.12"))
    assert_problem(bundle, "not the lexical '<build-root>/.venv/bin/python' path")


def test_mutation_command_forbidden_flag(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(19, "--auto-heal"))
    assert_problem(bundle, "token 19 is not exactly 'python'")


def test_mutation_command_redirect_token(bundle: Path) -> None:
    def mut(cmd):
        cmd[17] = cmd[17] + ";"
    mutate_command(bundle, mut)
    assert_problem(bundle, "not the byte-exact absolute artifact input directory")


def test_mutation_command_output_not_final_path(bundle: Path) -> None:
    mutate_command(bundle, lambda cmd: cmd.__setitem__(23, "/tmp/copy-then-move.audit.json"))
    assert_problem(bundle, "--output is not the final artifact audit path")


# ---------------------------------------------------------------------------
# Run row mutations
# ---------------------------------------------------------------------------


def test_mutation_extra_run_row(bundle: Path) -> None:
    def mut(rm):
        rm["runs"].append(copy.deepcopy(rm["runs"][1]))
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "not exactly vulnerable order 1 then patched order 2")


def test_mutation_run_order_swapped(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0], rm["runs"][1] = rm["runs"][1], rm["runs"][0]
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "not exactly vulnerable order 1 then patched order 2")


def test_mutation_started_before_merge(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["started_at_utc"] = "2026-12-12T07:00:00Z"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "did not start strictly after the merge commit timestamp")


def test_mutation_started_at_merge_timestamp(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["started_at_utc"] = "2026-12-12T07:35:44Z"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "did not start strictly after the merge commit timestamp")


def test_mutation_started_missing_timezone(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["started_at_utc"] = "2026-12-12T08:00:00"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "started_at_utc is malformed or non-UTC")


def test_mutation_started_non_utc_offset(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["started_at_utc"] = "2026-12-12T08:00:00+09:00"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "started_at_utc is malformed or non-UTC")


def test_mutation_vulnerable_starts_after_patched(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["started_at_utc"] = "2026-12-12T08:10:00Z"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "vulnerable audit did not start before the patched audit")


def test_mutation_duration_exceeds_timeout(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["duration_seconds"] = 600.1
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "negative or exceeding the external timeout")


def test_mutation_duration_negative(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["duration_seconds"] = -1
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "negative or exceeding the external timeout")


@pytest.mark.parametrize("exit_code", [1, -9])
def test_nonzero_vulnerable_exit_degrades_to_inconclusive_not_invalid(bundle: Path, exit_code: int) -> None:
    """Per the merged pre-registration, a nonzero audit exit code is
    operational failure surface: the evidence stays valid but degraded to
    inconclusive_environment_or_extraction when output artifacts are complete.
    It is never a fail-closed void surface."""
    def mut(rm):
        rm["runs"][0]["exit_code"] = exit_code
    mutate_json(bundle, "run_manifest.json", mut)
    mutate_json(
        bundle,
        "triage_verdicts.json",
        lambda t: t.__setitem__("positive_control_detection_state", "inconclusive_environment_or_extraction"),
    )
    assert validate(bundle) == []


def test_nonzero_vulnerable_exit_with_miss_state_is_recomputation_mismatch(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["exit_code"] = 1
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "detection state does not match deterministic recomputation")


def test_zero_exit_complete_outputs_can_still_be_missed_no_machine_candidate(bundle: Path) -> None:
    assert validate(bundle) == []


def test_nonfinite_exit_code_type_is_still_fail_closed(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["exit_code"] = "0"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "exit code is not an integer")


def test_mutation_external_timeout_not_600(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["external_timeout_seconds"] = 300
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "external timeout is not exactly integer 600")


def test_mutation_workdir_inside_artifact_root(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["workdir"] = str(bundle / "workdir")
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "workdir inside the artifact root")


def test_mutation_workdir_same_across_runs(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][1]["workdir"] = rm["runs"][0]["workdir"]
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "workdirs are not distinct")


def test_mutation_workdir_relative(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["workdir"] = "relative/workdir"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "workdir is not an absolute path")


def test_mutation_run_row_extra_key(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["extra"] = 1
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "run row keys mismatch")


# ---------------------------------------------------------------------------
# Freshness mutations
# ---------------------------------------------------------------------------


def test_mutation_same_home_across_audits(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][1]["command"][3] = rm["runs"][0]["command"][3]
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "ephemeral directory reused across processes or roles")


def test_mutation_same_tmpdir_across_audits(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][1]["command"][4] = rm["runs"][0]["command"][4]
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "ephemeral directory reused across processes or roles")


def test_mutation_cross_role_reuse_home_as_tmpdir(bundle: Path) -> None:
    """Cross-role reuse: construction HOME reused as an audit TMPDIR."""

    def mut(rm):
        construction_home = rm["harness_provenance"]["environment_construction_env_values"]["HOME"]
        rm["runs"][0]["command"][4] = f"TMPDIR={construction_home}"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "ephemeral directory reused across processes or roles")


def test_mutation_probe_home_reused_as_audit_home(bundle: Path) -> None:
    def mut(rm):
        probe_home = rm["harness_provenance"]["venv_probe_runs"][0]["env"]["HOME"]
        rm["runs"][1]["command"][3] = f"HOME={probe_home}"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "ephemeral directory reused across processes or roles")


def test_mutation_home_inside_artifact_root(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["command"][3] = f"HOME={bundle}/evil-home"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "ephemeral directory inside the artifact root")


def test_mutation_home_inside_checkout(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["command"][3] = f"HOME={CHECKOUT}/evil-home"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "ephemeral directory inside the pinned checkout")


def test_mutation_tmpdir_relative(bundle: Path) -> None:
    def mut(rm):
        rm["runs"][0]["command"][4] = "TMPDIR=relative-tmp"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "TMPDIR value is not an absolute path")


# ---------------------------------------------------------------------------
# Harness provenance mutations
# ---------------------------------------------------------------------------


def mutate_hp(bundle: Path, mutate) -> None:
    mutate_json(bundle, "run_manifest.json", lambda rm: mutate(rm["harness_provenance"]))


def test_mutation_provenance_missing_key(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.pop("checkout_pycache_free"))
    assert_problem(bundle, "harness provenance keys mismatch")


def test_mutation_provenance_extra_key(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("extra_key", True))
    assert_problem(bundle, "harness provenance keys mismatch")


def test_mutation_provenance_boolean_false(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("checkout_venv_free", False))
    assert_problem(bundle, "harness provenance boolean is not exactly true: checkout_venv_free")


def test_mutation_provenance_boolean_stringified(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("checkout_venv_free", "true"))
    assert_problem(bundle, "harness provenance boolean is not exactly true")


def test_mutation_untracked_file_present(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_untracked_files", ["scratch.py"]))
    assert_problem(bundle, "mumei_agent_untracked_files is not empty")


def test_mutation_ignored_entry_absolute(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", ["/abs/path"]))
    assert_problem(bundle, "not a strict relative file path")


def test_mutation_ignored_entry_dotdot(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", ["../escape"]))
    assert_problem(bundle, "not a strict relative file path")


def test_mutation_ignored_entry_trailing_slash(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", ["node_modules/"]))
    assert_problem(bundle, "not a strict relative file path")


def test_mutation_ignored_pycache_contradiction(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", ["agent/__pycache__/x.pyc"]))
    assert_problem(bundle, "contradiction: ignored pycache artifact")


def test_mutation_ignored_venv_contradiction(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", [".venv/bin/python"]))
    assert_problem(bundle, "contradiction: ignored .venv artifact")


def test_mutation_ignored_dotenv_contradiction(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", [".env"]))
    assert_problem(bundle, "contradiction: ignored .env present")


def test_mutation_ignored_startup_customization_contradiction(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("mumei_agent_ignored_files", ["agent/sitecustomize.py"]))
    assert_problem(bundle, "contradiction: ignored startup customization")


def test_mutation_construction_command_shell_string(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("environment_construction_command", "uv sync"))
    assert_problem(bundle, "not a 13-token argv array")


def test_mutation_construction_argv_relative_argv0(bundle: Path) -> None:
    def mut(hp):
        hp["environment_construction_command"][0] = "uv"
    mutate_hp(bundle, mut)
    assert_problem(bundle, "construction argv0 is not an absolute uv path")


def test_mutation_construction_missing_no_config(bundle: Path) -> None:
    def mut(hp):
        hp["environment_construction_command"][1] = "--config"
    mutate_hp(bundle, mut)
    assert_problem(bundle, "construction argv token 1 is not exactly '--no-config'")


def test_mutation_construction_missing_no_install_project(bundle: Path) -> None:
    def mut(hp):
        hp["environment_construction_command"][4] = "--install-project"
    mutate_hp(bundle, mut)
    assert_problem(bundle, "token 4 is not exactly '--no-install-project'")


def test_mutation_construction_nonzero_exit(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("environment_construction_exit_code", 1))
    assert_problem(bundle, "environment_construction_exit_code is not integer zero")


def test_mutation_construction_env_extra_key(bundle: Path) -> None:
    def mut(hp):
        hp["environment_construction_env_keyset"] = ["HOME", "PATH", "TMPDIR", "UV_CACHE_DIR"]
    mutate_hp(bundle, mut)
    assert_problem(bundle, "environment_construction_env_keyset is not exactly")


def test_mutation_construction_env_values_path_drift(bundle: Path) -> None:
    def mut(hp):
        hp["environment_construction_env_values"]["PATH"] = "/usr/bin"
    mutate_hp(bundle, mut)
    assert_problem(bundle, "construction PATH is not exactly")


def test_mutation_construction_cwd_not_build_root(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("environment_construction_cwd", "/tmp/other"))
    assert_problem(bundle, "environment_construction_cwd does not equal the build root")


def test_mutation_base_interpreter_path_mismatch(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp["base_interpreter"].__setitem__("path", "/usr/bin/python3.11"))
    assert_problem(bundle, "base_interpreter.path is not byte-identical")


def test_mutation_base_installation_root_wrong(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp["base_interpreter"].__setitem__("installation_root", "/usr/local"))
    assert_problem(bundle, "installation_root is not dirname(dirname(realpath))")


def test_mutation_uv_binary_path_mismatch(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("uv_binary_path", "/usr/bin/uv"))
    assert_problem(bundle, "uv_binary_path does not equal construction argv0")


def test_mutation_python_executable_base_conflation(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp.__setitem__("python_executable", BASE_PYTHON))
    assert_problem(bundle, "python_executable is not the lexical venv interpreter path")


# ---------------------------------------------------------------------------
# Probe machinery mutations
# ---------------------------------------------------------------------------


def mutate_probe_row(bundle: Path, mutate, index: int = 0) -> None:
    mutate_hp(bundle, lambda hp: mutate(hp["venv_probe_runs"][index]))


def test_mutation_probe_row_missing(bundle: Path) -> None:
    mutate_hp(bundle, lambda hp: hp["venv_probe_runs"].pop())
    assert_problem(bundle, "venv_probe_runs is not exactly three rows")


def test_mutation_probe_row_extra(bundle: Path) -> None:
    def mut(hp):
        hp["venv_probe_runs"].append(copy.deepcopy(hp["venv_probe_runs"][0]))
    mutate_hp(bundle, mut)
    assert_problem(bundle, "venv_probe_runs is not exactly three rows")


def test_mutation_probe_row_wrong_order(bundle: Path) -> None:
    def mut(hp):
        hp["venv_probe_runs"][0], hp["venv_probe_runs"][1] = hp["venv_probe_runs"][1], hp["venv_probe_runs"][0]
    mutate_hp(bundle, mut)
    assert_problem(bundle, "phases are not the fixed order")


def test_mutation_probe_row_extra_key(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row.__setitem__("extra", 1))
    assert_problem(bundle, "venv probe row keys mismatch")


def test_mutation_probe_nonzero_exit(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row.__setitem__("exit_code", 1))
    assert_problem(bundle, "venv probe exit code is not integer zero")


def test_mutation_probe_stderr_noise(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row.__setitem__("stderr", "warning noise"))
    assert_problem(bundle, "venv probe stderr is not exactly empty")


def test_mutation_probe_stdout_extra_line(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row.__setitem__("stdout", row["stdout"] + "extra line\n"))
    assert_problem(bundle, "not canonical compact JSON plus exactly one newline")


def test_mutation_probe_stdout_missing_newline(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row.__setitem__("stdout", row["stdout"].rstrip("\n")))
    assert_problem(bundle, "not canonical compact JSON plus exactly one newline")


def test_mutation_probe_stdout_two_newlines(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row.__setitem__("stdout", row["stdout"] + "\n"))
    assert_problem(bundle, "not canonical compact JSON plus exactly one newline")


def test_mutation_probe_stdout_json_key_missing(bundle: Path) -> None:
    def mut(row):
        row["stdout_json"] = {k: v for k, v in row["stdout_json"].items() if k != "version"}
    mutate_probe_row(bundle, mut)
    assert_problem(bundle, "stdout_json keys mismatch")


def test_mutation_probe_executable_mismatch(bundle: Path) -> None:
    def mut(row):
        row["stdout_json"]["executable"] = "/usr/bin/python3.12"
        row["stdout"] = common.canonical_probe_stdout(row["stdout_json"])
    mutate_probe_row(bundle, mut)
    assert_problem(bundle, "sys.executable does not equal the lexical venv invocation path")


def test_mutation_probe_prefix_mismatch(bundle: Path) -> None:
    def mut(row):
        row["stdout_json"]["prefix"] = "/usr"
        row["stdout"] = common.canonical_probe_stdout(row["stdout_json"])
    mutate_probe_row(bundle, mut)
    assert_problem(bundle, "sys.prefix is not exactly '<build-root>/.venv'")


def test_mutation_probe_base_realpath_mismatch(bundle: Path) -> None:
    def mut(row):
        row["stdout_json"]["base_executable_realpath"] = "/opt/other-python"
        row["stdout"] = common.canonical_probe_stdout(row["stdout_json"])
    mutate_probe_row(bundle, mut)
    assert_problem(bundle, "base_executable_realpath does not equal the recorded base realpath")


def test_mutation_probe_base_prefix_mismatch(bundle: Path) -> None:
    def mut(row):
        row["stdout_json"]["base_prefix"] = "/opt"
        row["stdout"] = common.canonical_probe_stdout(row["stdout_json"])
    mutate_probe_row(bundle, mut)
    assert_problem(bundle, "base_prefix does not equal the recorded base installation root")


def test_mutation_probe_version_mismatch(bundle: Path) -> None:
    def mut(row):
        row["stdout_json"]["version"] = "3.15.2"
        row["stdout"] = common.canonical_probe_stdout(row["stdout_json"])
    mutate_probe_row(bundle, mut)
    assert_problem(bundle, "version is not the pinned python version")


def test_mutation_probe_env_extra_key(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row["env"].__setitem__("LLM_API_KEY", "x"))
    assert_problem(bundle, "venv probe env keys mismatch")


def test_mutation_probe_env_static_value_drift(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row["env"].__setitem__("PYTHONHASHSEED", "1"))
    assert_problem(bundle, "PYTHONHASHSEED is not the exact fixed assignment")


def test_mutation_probe_env_pythonpath_drift(bundle: Path) -> None:
    mutate_probe_row(bundle, lambda row: row["env"].__setitem__("PYTHONPATH", "/opt/other-checkout"))
    assert_problem(bundle, "pinned dynamic value PYTHONPATH is not byte-identical")


def test_mutation_probe_code_drift(bundle: Path) -> None:
    def mut(hp):
        hp["venv_probe_argv"][3] = common.PROBE_CODE.replace("sort_keys=True", "sort_keys=False")
    mutate_hp(bundle, mut)
    assert_problem(bundle, "venv_probe_argv is not the exact frozen probe argv")


def test_mutation_probe_argv_realpath_invocation(bundle: Path) -> None:
    def mut(hp):
        hp["venv_probe_argv"][0] = "/usr/bin/python3.12"
    mutate_hp(bundle, mut)
    assert_problem(bundle, "venv_probe_argv is not the exact frozen probe argv")


# ---------------------------------------------------------------------------
# Artifact closure mutations
# ---------------------------------------------------------------------------


def test_mutation_extra_file_in_root(bundle: Path) -> None:
    (bundle / "extra.txt").write_text("x", encoding="utf-8")
    assert_problem(bundle, "closed artifact set mismatch")


def test_mutation_missing_input_file(bundle: Path) -> None:
    (bundle / "inputs/vulnerable/werkzeug/formparser.py").unlink()
    assert_problem(bundle, "closed artifact set mismatch")


def test_mutation_mumei_execution_log_vendored(bundle: Path) -> None:
    mumei_dir = bundle / ".mumei"
    mumei_dir.mkdir()
    (mumei_dir / "execution-log.jsonl").write_text("{}\n", encoding="utf-8")
    assert_problem(bundle, "unexpected directories")


def test_mutation_symlinked_artifact(bundle: Path) -> None:
    target = bundle / "inputs/vulnerable/werkzeug/formparser.py"
    data = target.read_bytes()
    target.unlink()
    outside = bundle.parent / "outside.py"
    outside.write_bytes(data)
    target.symlink_to(outside)
    assert_problem(bundle, "symlink in artifact root")


def test_mutation_dangling_symlink(bundle: Path) -> None:
    (bundle / "dangling").symlink_to(bundle / "does-not-exist")
    assert_problem(bundle, "symlink in artifact root")


def test_mutation_extra_empty_dir(bundle: Path) -> None:
    (bundle / "inputs/vulnerable/werkzeug/extra").mkdir()
    assert_problem(bundle, "unexpected directories")


def test_mutation_flattened_input_layout(bundle: Path) -> None:
    nested = bundle / "inputs/vulnerable/werkzeug/sansio/multipart.py"
    flat = bundle / "inputs/vulnerable/werkzeug/multipart.py"
    nested.rename(flat)
    assert_problem(bundle, "closed artifact set mismatch")


def test_mutation_vendored_input_bytes_drift(bundle: Path) -> None:
    path = bundle / "inputs/vulnerable/werkzeug/formparser.py"
    path.write_bytes(path.read_bytes() + b" ")
    assert_problem(bundle, "vendored input bytes mismatch")


def test_mutation_input_snapshot_row_source_path_package_relative(bundle: Path) -> None:
    def mut(im):
        im["files"][0]["source_path"] = "werkzeug/sansio/multipart.py"
    mutate_json(bundle, "input_snapshot_manifest.json", mut)
    assert_problem(bundle, "input snapshot row mismatch")


def test_mutation_input_snapshot_row_count(bundle: Path) -> None:
    mutate_json(bundle, "input_snapshot_manifest.json", lambda im: im["files"].pop())
    assert_problem(bundle, "input snapshot row count mismatch")


def test_mutation_input_snapshot_extra_key(bundle: Path) -> None:
    mutate_json(bundle, "input_snapshot_manifest.json", lambda im: im.__setitem__("extra", 1))
    assert_problem(bundle, "input_snapshot_manifest top-level keys mismatch")


def test_mutation_license_bytes_drift(bundle: Path) -> None:
    path = bundle / "werkzeug-LICENSE.txt"
    path.write_bytes(path.read_bytes() + b"x")
    assert_problem(bundle, "license bytes do not match")


def test_mutation_target_manifest_drift(bundle: Path) -> None:
    path = bundle / "target_manifest.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert_problem(bundle, "target manifest does not match the merged pre-registration digest")


# ---------------------------------------------------------------------------
# Run manifest / merge binding mutations
# ---------------------------------------------------------------------------


def test_mutation_run_manifest_merge_commit_wrong(bundle: Path) -> None:
    mutate_json(bundle, "run_manifest.json", lambda rm: rm.__setitem__("preregistration_merge_commit", "0" * 40))
    assert_problem(bundle, "merge commit does not equal the hardcoded")


def test_mutation_run_manifest_doc_sha_wrong(bundle: Path) -> None:
    mutate_json(bundle, "run_manifest.json", lambda rm: rm.__setitem__("preregistration_doc_sha256", "0" * 64))
    assert_problem(bundle, "pre-registration document digest mismatch")


def test_mutation_run_manifest_extra_top_level_key(bundle: Path) -> None:
    mutate_json(bundle, "run_manifest.json", lambda rm: rm.__setitem__("extra", 1))
    assert_problem(bundle, "run_manifest top-level keys mismatch")


def test_mutation_process_env_keys_unsorted(bundle: Path) -> None:
    def mut(rm):
        rm["process_env_keys"] = list(reversed(common.ENV_KEYSET))
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "process_env_keys is not the exact sorted closed allowlist")


def test_mutation_process_env_keys_extra(bundle: Path) -> None:
    def mut(rm):
        rm["process_env_keys"] = sorted(common.ENV_KEYSET + ["LLM_API_KEY"])
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "process_env_keys is not the exact sorted closed allowlist")


def test_mutation_environment_check_false(bundle: Path) -> None:
    def mut(rm):
        rm["environment_checks"]["llm_api_key_absent"] = False
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "environment checks are not exactly the required true boolean set")


def test_mutation_toolchain_echo_drift(bundle: Path) -> None:
    def mut(rm):
        rm["toolchain"]["python_version"] = "3.13.0"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "toolchain does not echo target manifest exactly")


def test_mutation_demo_commit_malformed(bundle: Path) -> None:
    mutate_json(bundle, "run_manifest.json", lambda rm: rm.__setitem__("mumei_demo_commit", "abc"))
    assert_problem(bundle, "mumei_demo_commit is not a full lowercase commit sha")


def test_merge_binding_real_repo_reads_merge_tree() -> None:
    tree = validator.git_bytes(REPO_ROOT, f"{common.PREREGISTRATION_MERGE_COMMIT}:{common.TARGET_MANIFEST_REPO_PATH}")
    assert tree is not None
    assert tree == REAL_MANIFEST.read_bytes()
    doc = validator.git_bytes(REPO_ROOT, f"{common.PREREGISTRATION_MERGE_COMMIT}:{common.PREREGISTRATION_DOC_PATH}")
    assert doc is not None
    assert common.sha256_bytes(doc) == common.PREREGISTRATION_DOC_SHA256


# ---------------------------------------------------------------------------
# Audit output / no-LLM mutations
# ---------------------------------------------------------------------------


def mutate_audit(bundle: Path, mutate, run_id: str = "werkzeug_multipart_vulnerable") -> None:
    mutate_json(bundle, f"{run_id}.audit.json", mutate)


def test_mutation_llm_usage_nonzero(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a.__setitem__("llm_usage", {"calls": 1}))
    assert_problem(bundle, "unacceptable recorded LLM usage")


def test_mutation_spec_extraction_llm_true(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a["file_results"][0].__setitem__("spec_extraction_llm", True))
    assert_problem(bundle, "spec_extraction_llm is not exactly false")


def test_mutation_llm_hypothesis_finding(bundle: Path) -> None:
    def mut(a):
        a["findings"] = [{"source_file": a["file_results"][0]["source_file"], "evidence_tier": "llm_hypothesis", "message": "x", "fingerprint": "fp"}]
    mutate_audit(bundle, mut)
    assert_problem(bundle, "llm_hypothesis evidence tier")


def test_mutation_source_dir_mismatch(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a.__setitem__("source_dir", "/elsewhere"))
    assert_problem(bundle, "audit source_dir mismatch")


def test_mutation_file_coverage_missing(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a["file_results"].pop())
    assert_problem(bundle, "file_results does not cover exactly two files")


def test_mutation_verification_status_unknown(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a.__setitem__("verification_status", "verified-ish"))
    assert_problem(bundle, "verification status vocabulary")


def test_mutation_extraction_summary_mismatch(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a["extraction_summary"].__setitem__("full_count", 1))
    assert_problem(bundle, "extraction summary full_count mismatch")


def test_mutation_hidden_operational_error(bundle: Path) -> None:
    mutate_audit(bundle, lambda a: a.__setitem__("errors", ["z3 crashed silently"]))
    assert_problem(bundle, "operational errors are not surfaced")


# ---------------------------------------------------------------------------
# Triage mutations
# ---------------------------------------------------------------------------


def candidate_finding(bundle: Path) -> dict:
    return {
        "source_file": f"{bundle}/inputs/vulnerable/werkzeug/formparser.py",
        "message": "max_form_memory_size is not enforced across accumulated events",
        "rule_id": "resource-limit",
        "fingerprint": "fp-candidate",
    }


def build_candidate_bundle(tmp_path: Path) -> Path:
    root = build_valid_bundle(tmp_path)
    finding = candidate_finding(root)
    mutate_audit(root, lambda a: a.__setitem__("findings", [finding]))
    mutate_json(
        root,
        "triage_verdicts.json",
        lambda t: (
            t.__setitem__("positive_control_detection_state", "candidate_unadjudicated"),
            t.__setitem__(
                "rows",
                [
                    {
                        "run_id": "werkzeug_multipart_vulnerable",
                        "file": finding["source_file"],
                        "finding_index": 0,
                        "fingerprint": "fp-candidate",
                        "bucket": "positive_control_candidate_unconfirmed",
                        "candidate_match": True,
                        "adjudicator": None,
                        "source_lines": [],
                        "rationale": "Independent human adjudication is pending.",
                    }
                ],
            ),
        ),
    )
    return root


def test_candidate_bundle_passes(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    problems = validate(root)
    assert problems == [], f"candidate bundle must be valid, got: {problems}"


def test_mutation_adjudicator_fabricated(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("adjudicator", "auto-reviewer"))
    assert_problem(root, "adjudicator is not null")


def test_mutation_true_positive_bucket_fabricated(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("bucket", "positive_control_true_positive"))
    assert_problem(root, "fabricates a final adjudication bucket")


def test_mutation_source_lines_prefilled(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("source_lines", ["formparser.py:100"]))
    assert_problem(root, "source_lines is not empty")


def test_mutation_rationale_not_pending(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("rationale", "confirmed by inspection"))
    assert_problem(root, "rationale does not state independent human adjudication is pending")


def test_mutation_fingerprint_mismatch(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("fingerprint", "wrong"))
    assert_problem(root, "does not match deterministic recomputation")


def test_mutation_detection_state_shifted(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t.__setitem__("positive_control_detection_state", "confirmed_detected"))
    assert_problem(root, "detection state does not match deterministic recomputation")


def test_mutation_candidate_suffix_patched_path(tmp_path: Path) -> None:
    """A finding on the patched input path must not be a candidate."""
    root = build_candidate_bundle(tmp_path)
    patched_file = f"{root}/inputs/patched/werkzeug/formparser.py"

    def mut(a):
        a["findings"][0]["source_file"] = patched_file
    mutate_audit(root, mut)
    problems = validate(root)
    assert any("does not match deterministic recomputation" in p for p in problems)


def test_mutation_triage_row_count_mismatch(bundle: Path) -> None:
    mutate_json(bundle, "triage_verdicts.json", lambda t: t.__setitem__("rows", [{"x": 1}]))
    assert_problem(bundle, "triage row count does not match")


def test_mutation_triage_row_extra_key(tmp_path: Path) -> None:
    root = build_candidate_bundle(tmp_path)
    mutate_json(root, "triage_verdicts.json", lambda t: t["rows"][0].__setitem__("extra", 1))
    assert_problem(root, "triage row keys mismatch")


def test_mutation_inconclusive_when_extraction_incomplete(bundle: Path) -> None:
    """Incomplete extraction must never be reported as a machine-surface miss."""

    def mut(a):
        a["file_results"][0]["extraction_status"] = "partial"
        a["extraction_summary"] = {
            "status": "partial",
            "total_files": 2,
            "full_count": 1,
            "partial_count": 1,
            "failed_count": 0,
            "full_files": [a["file_results"][1]["source_file"]],
            "partial_files": [a["file_results"][0]["source_file"]],
            "failed_files": [],
        }
    mutate_audit(bundle, mut)
    mutate_json(bundle, "triage_verdicts.json", lambda t: t.__setitem__("positive_control_detection_state", "inconclusive_environment_or_extraction"))
    problems = validate(bundle)
    assert problems == [], f"inconclusive state must be consistent, got: {problems}"
    mutate_json(bundle, "triage_verdicts.json", lambda t: t.__setitem__("positive_control_detection_state", "missed_no_machine_candidate"))
    assert_problem(bundle, "detection state does not match deterministic recomputation")


def test_mutation_refuted_without_function_projection_not_conclusive(bundle: Path) -> None:
    def mut(a):
        a["verification_status"] = "refuted"
    mutate_audit(bundle, mut)
    problems = validate(bundle)
    # refuted without non-empty conclusive function projection -> not conclusive -> state must be inconclusive
    assert any("detection state does not match" in p for p in problems)


# ---------------------------------------------------------------------------
# Runner machinery unit tests (no execution)
# ---------------------------------------------------------------------------


def test_runner_audit_argv_exact_28_tokens() -> None:
    argv = common.audit_argv(
        home="/h",
        tmpdir="/t",
        mumei_bin="/m",
        pythonpath="/c",
        venv_python="/b/.venv/bin/python",
        input_dir_abs="/i",
        artifact_root_abs="/r",
        run_id="werkzeug_multipart_vulnerable",
    )
    assert len(argv) == 28
    assert argv[0] == "/usr/bin/env"
    assert argv[1] == "-i"
    assert argv[2:11] == [
        "PATH=/usr/bin:/bin",
        "HOME=/h",
        "TMPDIR=/t",
        "LC_ALL=C.UTF-8",
        "MUMEI_SPEC_CACHE_DIR=",
        "PYTHON_DOTENV_DISABLED=1",
        "PYTHONHASHSEED=0",
        "MUMEI_BIN=/m",
        "PYTHONPATH=/c",
    ]
    assert argv[11] == "/b/.venv/bin/python"
    assert argv[12] == "-B"
    assert argv[13:] == [
        "-m",
        "agent",
        "audit",
        "--code-file",
        "/i",
        "--language",
        "python",
        "--format",
        "json",
        "--output",
        "/r/werkzeug_multipart_vulnerable.audit.json",
        "--sarif-output",
        "/r/werkzeug_multipart_vulnerable.sarif.json",
        "--fail-on",
        "never",
    ]
    assert not any(t in {">", ">>", "2>", "|", ";", "&&"} for t in argv)


def test_runner_construction_argv_exact_13_tokens() -> None:
    argv = common.construction_argv(uv="/uv", base_python="/py", build_root="/br")
    assert argv == [
        "/uv",
        "--no-config",
        "sync",
        "--locked",
        "--no-install-project",
        "--no-managed-python",
        "--no-python-downloads",
        "--no-cache",
        "--no-build",
        "--python",
        "/py",
        "--project",
        "/br",
    ]


def test_runner_probe_argv_exact() -> None:
    assert common.probe_argv(venv_python="/v") == ["/v", "-B", "-c", common.PROBE_CODE]


def test_runner_closed_env_exact_nine_keys() -> None:
    env = common.closed_env(home="/h", tmpdir="/t", mumei_bin="/m", pythonpath="/c")
    assert sorted(env) == common.ENV_KEYSET
    assert env["PYTHONHASHSEED"] == "0"
    assert env["MUMEI_SPEC_CACHE_DIR"] == ""
    assert "LLM_API_KEY" not in env
    assert "OPENAI_API_KEY" not in env


def test_runner_probe_code_matches_preregistration_document() -> None:
    doc = (REPO_ROOT / "docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md").read_text(encoding="utf-8")
    assert common.PROBE_CODE in doc


def test_runner_exclusive_write_refuses_existing(tmp_path: Path) -> None:
    target = tmp_path / "out.txt"
    with runner.exclusive_write_handle(target) as handle:
        handle.write(b"data")
    with pytest.raises(FileExistsError):
        runner.exclusive_write_handle(target)


def test_runner_exclusive_write_refuses_symlink(tmp_path: Path) -> None:
    target = tmp_path / "out.txt"
    target.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(FileExistsError):
        runner.exclusive_write_handle(target)


def test_runner_contamination_scan_detects_pycache(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    (checkout / "agent" / "__pycache__").mkdir(parents=True)
    (checkout / "agent" / "__pycache__" / "x.pyc").write_bytes(b"x")
    scan = runner.scan_checkout_contamination(checkout)
    assert scan["checkout_pycache_free"] is False


def test_runner_contamination_scan_detects_venv_dotenv_startup(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    (checkout / ".venv").mkdir(parents=True)
    (checkout / ".env").write_text("x", encoding="utf-8")
    (checkout / "sitecustomize.py").write_text("x", encoding="utf-8")
    scan = runner.scan_checkout_contamination(checkout)
    assert scan["checkout_venv_free"] is False
    assert scan["dotenv_absent_in_checkout"] is False
    assert scan["checkout_startup_customization_free"] is False


def test_runner_contamination_scan_symlinked_dir_is_fail_closed_contamination(tmp_path: Path) -> None:
    """A symlinked directory is never descended, so its interior cannot be
    certified contamination-free: every closure boolean must collapse to
    False rather than silently reporting absence."""
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    outside = tmp_path / "outside"
    (outside / "__pycache__").mkdir(parents=True)
    (checkout / "linked").symlink_to(outside)
    scan = runner.scan_checkout_contamination(checkout)
    assert scan == {
        "checkout_pycache_free": False,
        "checkout_venv_free": False,
        "checkout_startup_customization_free": False,
        "dotenv_absent_in_checkout": False,
    }


def test_runner_contamination_scan_symlinked_file_is_fail_closed(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (tmp_path / "real.py").write_text("x", encoding="utf-8")
    (checkout / "module.py").symlink_to(tmp_path / "real.py")
    scan = runner.scan_checkout_contamination(checkout)
    assert not any(scan.values())


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read permission-denied directories")
def test_runner_contamination_scan_unreadable_dir_is_fail_closed(tmp_path: Path) -> None:
    """Regression: an unreadable directory once silently skipped, hiding a
    planted .env underneath. Scan errors must collapse every closure boolean
    to False."""
    checkout = tmp_path / "checkout"
    sealed = checkout / "sealed"
    sealed.mkdir(parents=True)
    (sealed / ".env").write_text("x", encoding="utf-8")
    sealed.chmod(0o000)
    try:
        scan = runner.scan_checkout_contamination(checkout)
    finally:
        sealed.chmod(0o755)
    assert scan == {
        "checkout_pycache_free": False,
        "checkout_venv_free": False,
        "checkout_startup_customization_free": False,
        "dotenv_absent_in_checkout": False,
    }


def test_runner_scan_tree_raises_scan_error_on_unstatable_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    real_scandir = os.scandir

    class BrokenEntry:
        def __init__(self, entry):
            self._entry = entry
            self.path = entry.path
            self.name = entry.name
        def stat(self, *, follow_symlinks=True):
            raise OSError("simulated stat failure")

    def broken_scandir(path):
        return [BrokenEntry(e) for e in real_scandir(path)]

    monkeypatch.setattr(runner.os, "scandir", broken_scandir)
    with pytest.raises(runner.ScanError):
        list(runner.scan_tree_no_follow(tmp_path))


def test_runner_scan_clean_checkout(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    (checkout / "agent").mkdir(parents=True)
    (checkout / "agent" / "audit.py").write_text("x", encoding="utf-8")
    scan = runner.scan_checkout_contamination(checkout)
    assert all(scan.values())


def test_runner_artifact_file_scanner_counts_symlinked_files_as_present(tmp_path: Path) -> None:
    """A symlinked artifact must never be invisible to the pre-execution cleanliness check."""
    (tmp_path / "real.txt").write_text("x", encoding="utf-8")
    (tmp_path / "link.txt").symlink_to(tmp_path / "real.txt")
    assert runner.scan_artifact_files(tmp_path) == {"real.txt", "link.txt"}


def test_mutation_command_venv_interpreter_inconsistent_with_provenance(bundle: Path) -> None:
    def mut(rm):
        rm["harness_provenance"]["python_executable"] = "/tmp/wztest-build/.venv/bin/python3"
    mutate_json(bundle, "run_manifest.json", mut)
    assert_problem(bundle, "venv interpreter does not equal harness provenance python_executable")


def test_runner_execute_audit_never_spawns_when_stdout_preexists(tmp_path: Path) -> None:
    """A pre-created stdout evidence file must fail before any process spawn."""
    artifact = tmp_path / "artifact"
    artifact.mkdir()
    run_id = "werkzeug_multipart_vulnerable"
    (artifact / f"{run_id}.stdout.txt").write_text("pre-existing", encoding="utf-8")
    with pytest.raises(FileExistsError):
        runner.execute_audit(
            run_id=run_id,
            order=1,
            input_dir_abs=artifact,
            input_dir_rel="inputs/vulnerable/werkzeug",
            artifact_root=artifact,
            venv_python=Path("/nonexistent/.venv/bin/python"),
            mumei_bin=Path("/nonexistent/mumei"),
            checkout=tmp_path,
            ephemeral_root=tmp_path,
        )


def test_runner_execute_audit_never_spawns_when_stdout_symlinked(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact"
    artifact.mkdir()
    run_id = "werkzeug_multipart_vulnerable"
    (artifact / f"{run_id}.stdout.txt").symlink_to(tmp_path / "target")
    with pytest.raises(FileExistsError):
        runner.execute_audit(
            run_id=run_id,
            order=1,
            input_dir_abs=artifact,
            input_dir_rel="inputs/vulnerable/werkzeug",
            artifact_root=artifact,
            venv_python=Path("/nonexistent/.venv/bin/python"),
            mumei_bin=Path("/nonexistent/mumei"),
            checkout=tmp_path,
            ephemeral_root=tmp_path,
        )


# ---------------------------------------------------------------------------
# Symlink-chain, exclusive-write, and index-flag hardening
# ---------------------------------------------------------------------------


def test_mutation_artifact_root_ancestor_symlink(bundle: Path, tmp_path: Path) -> None:
    outer = tmp_path / "outer"
    os.symlink(tmp_path, outer)
    aliased = outer / bundle.name
    assert not aliased.is_symlink()
    problems = validate(aliased)
    assert any("artifact root ancestor is a symlink" in problem for problem in problems), problems


def test_runner_write_bytes_exclusive_refuses_preexisting(tmp_path: Path) -> None:
    target = tmp_path / "out.bin"
    target.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        runner.write_bytes(target, b"replacement")
    assert target.read_bytes() == b"original"


def test_runner_write_bytes_exclusive_refuses_symlink(tmp_path: Path) -> None:
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"victim")
    target = tmp_path / "out.bin"
    target.symlink_to(victim)
    with pytest.raises(FileExistsError):
        runner.write_bytes(target, b"replacement")
    assert victim.read_bytes() == b"victim"


def test_runner_index_flag_contamination_detects_assume_unchanged(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "-C", str(checkout), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(checkout), "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", str(checkout), "config", "user.name", "t"], check=True)
    tracked = checkout / "module.py"
    tracked.write_text("original\n")
    subprocess.run(["git", "-C", str(checkout), "add", "module.py"], check=True)
    subprocess.run(["git", "-C", str(checkout), "commit", "-qm", "init"], check=True)
    assert runner.checkout_index_flag_contamination(checkout) is False
    subprocess.run(["git", "-C", str(checkout), "update-index", "--assume-unchanged", "module.py"], check=True)
    tracked.write_text("modified bytes hidden from porcelain\n")
    porcelain = subprocess.run(
        ["git", "-C", str(checkout), "status", "--porcelain=v1", "--untracked-files=all"],
        check=True, capture_output=True, text=True,
    ).stdout
    assert porcelain.strip() == "", "sanity: porcelain must hide the modification for this test to be non-vacuous"
    assert runner.checkout_index_flag_contamination(checkout) is True


def test_runner_index_flag_contamination_detects_skip_worktree(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "-C", str(checkout), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(checkout), "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", str(checkout), "config", "user.name", "t"], check=True)
    tracked = checkout / "module.py"
    tracked.write_text("original\n")
    subprocess.run(["git", "-C", str(checkout), "add", "module.py"], check=True)
    subprocess.run(["git", "-C", str(checkout), "commit", "-qm", "init"], check=True)
    subprocess.run(["git", "-C", str(checkout), "update-index", "--skip-worktree", "module.py"], check=True)
    assert runner.checkout_index_flag_contamination(checkout) is True


def test_mutation_secret_scan_never_follows_symlinked_dirs(bundle: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "leak.txt").write_text("sk-or-test-secret-token\n", encoding="utf-8")
    link = bundle / "inputs" / "linked"
    link.symlink_to(outside, target_is_directory=True)
    problems = validate(bundle)
    assert any("symlink" in problem for problem in problems), problems
    assert not any("secret-shaped token" in problem for problem in problems), (
        "scan must never follow the symlinked dir into outside content", problems,
    )


def test_mutation_secret_scan_detects_token_in_real_file(bundle: Path) -> None:
    target = bundle / "inputs" / "vulnerable" / "werkzeug" / "formparser.py"
    target.write_text(target.read_text(encoding="utf-8") + "\nsk-or-test-secret-token\n", encoding="utf-8")
    problems = validate(bundle)
    assert any("secret-shaped token" in problem for problem in problems), problems


def test_runner_symlinked_chain_component_detects_ancestor(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    assert runner.symlinked_chain_component(link / "child") == str(link)
    assert runner.symlinked_chain_component(real / "child") is None


# ---------------------------------------------------------------------------
# Blocking-1 regressions: closure-before-read ordering and lexical CLI paths
# ---------------------------------------------------------------------------


def test_cli_symlinked_artifact_root_is_never_valid(bundle: Path, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """End-to-end: a symlinked artifact root passed through the real CLI must
    never report outcome valid — lexical paths are never resolved away."""
    link = tmp_path / "aliased"
    link.symlink_to(bundle)
    exit_code = validator.main([str(link), "--repo-root", str(REPO_ROOT)])
    out = capsys.readouterr().out
    assert exit_code == 1
    assert "outcome: valid" not in out
    assert "artifact root is a symlink" in out


def test_cli_lexical_dotdot_path_not_resolved_to_symlink_target(bundle: Path, tmp_path: Path) -> None:
    """os.path.abspath normalizes dot segments lexically without resolving
    symlinks, so an aliased ancestor stays visible to closure validation."""
    real = tmp_path / "realparent"
    real.mkdir()
    link = tmp_path / "linkparent"
    link.symlink_to(real)
    probe = validator.Path(os.path.abspath(link / ".." / "realparent"))
    # lexical normalization does not erase the symlinked component's sibling
    assert probe == tmp_path / "realparent"


def test_symlink_contamination_hard_stops_before_any_byte_read(bundle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-vacuous no-read proof: with symlink contamination present, neither
    the manifest nor any other artifact file is ever opened for bytes."""
    (bundle / "evil.txt").write_text("x", encoding="utf-8")
    os.remove(bundle / "evil.txt")
    (bundle / "evil.txt").symlink_to(bundle / "target_manifest.json")

    reads: list[str] = []
    real_read_bytes = Path.read_bytes
    real_read_text = Path.read_text

    def counting_read_bytes(self, *args, **kwargs):
        reads.append(str(self))
        return real_read_bytes(self, *args, **kwargs)

    def counting_read_text(self, *args, **kwargs):
        reads.append(str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", counting_read_bytes)
    monkeypatch.setattr(Path, "read_text", counting_read_text)
    problems = validate(bundle)
    assert any("symlink in artifact root" in problem for problem in problems), problems
    artifact_reads = [r for r in reads if r.startswith(str(bundle))]
    assert artifact_reads == [], f"artifact bytes must never be read under contamination: {artifact_reads}"


def test_baseline_does_read_artifact_bytes(bundle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-vacuity companion of the no-read test: a clean bundle is read."""
    reads: list[str] = []
    real_read_bytes = Path.read_bytes

    def counting_read_bytes(self, *args, **kwargs):
        reads.append(str(self))
        return real_read_bytes(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", counting_read_bytes)
    assert validate(bundle) == []
    assert any(r.startswith(str(bundle)) for r in reads), "baseline must actually read artifact bytes"


def test_validator_scan_error_hard_stops_without_reads(bundle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A scandir OSError inside the artifact tree is a contamination problem
    and hard-stops validation before any artifact bytes are read."""
    real_scandir = os.scandir

    def broken_scandir(path):
        if str(path).endswith("sansio"):
            raise OSError("simulated scan failure")
        return real_scandir(path)

    monkeypatch.setattr(validator.os, "scandir", broken_scandir)
    reads: list[str] = []
    real_read_bytes = Path.read_bytes

    def counting_read_bytes(self, *args, **kwargs):
        reads.append(str(self))
        return real_read_bytes(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", counting_read_bytes)
    problems = validate(bundle)
    assert any("artifact scan error" in problem for problem in problems), problems
    assert not [r for r in reads if r.startswith(str(bundle))]


def test_runner_checkout_chain_symlink_rejected(tmp_path: Path) -> None:
    real = tmp_path / "real-checkout"
    real.mkdir()
    link = tmp_path / "link-checkout"
    link.symlink_to(real)
    assert runner.symlinked_chain_component(link) == str(link)
    assert runner.symlinked_chain_component(real) is None
