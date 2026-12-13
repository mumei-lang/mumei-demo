"""Fixture tests for the closed-world Starlette positive-control evidence validator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.validate_starlette_positive_control_evidence import validate

RUN_IDS = ["starlette_form_vulnerable", "starlette_form_patched"]
EXACT_FILES = [
    "target_manifest.json",
    "starlette-LICENSE.md",
    "input_snapshot_manifest.json",
    "run_manifest.json",
    "inputs/vulnerable/starlette/formparsers.py",
    "inputs/vulnerable/starlette/requests.py",
    "inputs/patched/starlette/formparsers.py",
    "inputs/patched/starlette/requests.py",
    "starlette_form_vulnerable.audit.json",
    "starlette_form_vulnerable.sarif.json",
    "starlette_form_vulnerable.stdout.txt",
    "starlette_form_vulnerable.stderr.txt",
    "starlette_form_patched.audit.json",
    "starlette_form_patched.sarif.json",
    "starlette_form_patched.stdout.txt",
    "starlette_form_patched.stderr.txt",
    "triage_verdicts.json",
]
ENV_CHECKS = {
    "llm_api_key_absent": True,
    "openai_api_key_absent": True,
    "mumei_spec_cache_dir_empty": True,
    "python_dotenv_disabled": True,
    "dotenv_absent_in_mumei_agent_checkout": True,
    "mumei_binary_sha256_match": True,
    "uv_lock_sha256_match": True,
    "pyproject_sha256_match": True,
    "python_version_match": True,
}
TOOLCHAIN = {"mumei_binary_sha256": "0" * 64, "python_version": "3.12.16"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def make_fixture(tmp_path: Path, *, extra_file: bool = False, tamper_input: bool = False) -> Path:
    root = tmp_path / "artifact"
    root.mkdir(parents=True)
    contents = {
        ("vulnerable", "starlette/formparsers.py"): b"vulnerable form parser\n",
        ("vulnerable", "starlette/requests.py"): b"vulnerable requests\n",
        ("patched", "starlette/formparsers.py"): b"patched form parser\n",
        ("patched", "starlette/requests.py"): b"patched requests\n",
    }
    license_bytes = b"BSD license fixture\n"
    targets = []
    input_rows = []
    for role, run_id, tag, commit in [
        ("vulnerable", RUN_IDS[0], "1.3.0", "a" * 40),
        ("patched", RUN_IDS[1], "1.3.1", "b" * 40),
    ]:
        pins = []
        for path in ["starlette/formparsers.py", "starlette/requests.py"]:
            data = contents[(role, path)]
            pin = {"path": path, "bytes": len(data), "sha256": sha(data), "git_blob_sha1": "0" * 40}
            pins.append(pin)
            artifact_path = f"inputs/{role}/{path}"
            out = root / artifact_path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data + (b"x" if tamper_input and role == "vulnerable" and path.endswith("formparsers.py") else b""))
            input_rows.append(
                {
                    "run_id": run_id,
                    "artifact_path": artifact_path,
                    "source_path": path,
                    "source_commit": commit,
                    "upstream_git_blob_sha1": pin["git_blob_sha1"],
                    "bytes": pin["bytes"],
                    "sha256": pin["sha256"],
                }
            )
        targets.append(
            {
                "run_id": run_id,
                "role": "vulnerable_positive_control" if role == "vulnerable" else "patched_negative_control",
                "tag": tag,
                "commit_sha": commit,
                "files": pins,
            }
        )

    manifest = {
        "schema": "mumei-demo.oss-positive-control-target-manifest/v0",
        "license_file": {
            "path": "starlette-LICENSE.md",
            "bytes": len(license_bytes),
            "sha256": sha(license_bytes),
            "git_blob_sha1": "0" * 40,
            "source_commit": "a" * 40,
            "source_path": "LICENSE.md",
        },
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "toolchain": TOOLCHAIN,
        "targets": targets,
        "artifact_policy": {
            "exact_execution_files": EXACT_FILES,
            "runs": [
                {"run_id": RUN_IDS[0], "input_dir": "inputs/vulnerable/starlette"},
                {"run_id": RUN_IDS[1], "input_dir": "inputs/patched/starlette"},
            ],
        },
    }
    write_json(root / "target_manifest.json", manifest)
    (root / "starlette-LICENSE.md").write_bytes(license_bytes)

    write_json(
        root / "input_snapshot_manifest.json",
        {
            "target_manifest_sha256": sha((root / "target_manifest.json").read_bytes()),
            "extracted_at_utc": "2026-12-11T00:00:00Z",
            "extraction_method": "git-show-read-only",
            "files": input_rows,
        },
    )

    run_rows = []
    for order, run_id in enumerate(RUN_IDS, start=1):
        command = (
            "env -u LLM_API_KEY -u OPENAI_API_KEY MUMEI_SPEC_CACHE_DIR= PYTHON_DOTENV_DISABLED=1 MUMEI_BIN=/mumei "
            f"PYTHONPATH=/agent /python -m agent audit --code-file /tmp/producer/proofs/oss_positive_control_starlette_form_limit/inputs/{'vulnerable' if run_id == RUN_IDS[0] else 'patched'}/starlette --language python --format json "
            f"--output /tmp/producer/proofs/oss_positive_control_starlette_form_limit/{run_id}.audit.json --sarif-output /tmp/producer/proofs/oss_positive_control_starlette_form_limit/{run_id}.sarif.json --fail-on never "
            f"> /tmp/producer/proofs/oss_positive_control_starlette_form_limit/{run_id}.stdout.txt 2> /tmp/producer/proofs/oss_positive_control_starlette_form_limit/{run_id}.stderr.txt"
        )
        run_rows.append(
            {
                "run_id": run_id,
                "order": order,
                "command": command,
                "workdir": f"/tmp/{run_id}",
                "input_dir": "inputs/vulnerable/starlette" if run_id == RUN_IDS[0] else "inputs/patched/starlette",
                "audit_json": f"{run_id}.audit.json",
                "sarif_json": f"{run_id}.sarif.json",
                "stdout": f"{run_id}.stdout.txt",
                "stderr": f"{run_id}.stderr.txt",
                "exit_code": 0,
                "duration_seconds": 1.0,
                "external_timeout_seconds": 600,
            }
        )
    write_json(
        root / "run_manifest.json",
        {
            "target_manifest_sha256": sha((root / "target_manifest.json").read_bytes()),
            "started_at_utc": "2026-12-11T00:00:00Z",
            "completed_at_utc": "2026-12-11T00:01:00Z",
            "mumei_demo_commit": "c" * 40,
            "toolchain": TOOLCHAIN,
            "environment_checks": ENV_CHECKS,
            "runs": run_rows,
        },
    )

    vulnerable_findings = [
        {"source_file": "/tmp/producer/proofs/oss_positive_control_starlette_form_limit/inputs/vulnerable/starlette/requests.py", "fingerprint": "abc", "message": "max_fields not forwarded"},
        {"source_file": "/tmp/producer/proofs/oss_positive_control_starlette_form_limit/inputs/vulnerable/starlette/formparsers.py", "fingerprint": "def", "message": "unrelated arithmetic"},
    ]
    patched_findings = [
        {"source_file": "/tmp/producer/proofs/oss_positive_control_starlette_form_limit/inputs/patched/starlette/formparsers.py", "fingerprint": "ghi", "message": "unrelated arithmetic"}
    ]
    for index, (run_id, findings, role) in enumerate([
        (RUN_IDS[0], vulnerable_findings, "vulnerable"),
        (RUN_IDS[1], patched_findings, "patched"),
    ]):
        input_dir = f"/tmp/producer/proofs/oss_positive_control_starlette_form_limit/inputs/{role}/starlette"
        source_files = [f"{input_dir}/formparsers.py", f"{input_dir}/requests.py"]
        file_results = [
            {
                "source_file": source,
                "success": True,
                "extraction_status": "full",
                "verification_status": "verified",
                "errors": [],
                "spec_extraction_llm": False,
                "llm_usage": None,
            }
            for source in source_files
        ]
        write_json(
            root / f"{run_id}.audit.json",
            {
                "success": True,
                "source_dir": input_dir,
                "language": "python",
                "total_files": 2,
                "verification_status": "verified",
                "errors": [],
                "skipped_rate_limited_files": [],
                "llm_usage": None if index == 0 else {"calls": 0},
                "file_results": file_results,
                "extraction_summary": {
                    "status": "full_success",
                    "total_files": 2,
                    "full_count": 2,
                    "partial_count": 0,
                    "failed_count": 0,
                    "full_files": source_files,
                    "partial_files": [],
                    "failed_files": [],
                },
                "findings": findings,
            },
        )
    for run_id in RUN_IDS:
        write_json(root / f"{run_id}.sarif.json", {"version": "2.1.0", "runs": []})
        (root / f"{run_id}.stdout.txt").write_text("", encoding="utf-8")
        (root / f"{run_id}.stderr.txt").write_text("", encoding="utf-8")

    rows = []
    for run_id, findings in [(RUN_IDS[0], vulnerable_findings), (RUN_IDS[1], patched_findings)]:
        for index, finding in enumerate(findings):
            matched = run_id == RUN_IDS[0] and "max_fields" in json.dumps(finding)
            rows.append(
                {
                    "run_id": run_id,
                    "file": finding["source_file"],
                    "finding_index": index,
                    "fingerprint": finding["fingerprint"],
                    "bucket": "positive_control_candidate_unconfirmed" if matched else "unadjudicated_machine_finding",
                    "candidate_match": matched,
                    "adjudicator": None,
                    "source_lines": [],
                    "rationale": "Independent human adjudication is pending.",
                }
            )
    write_json(
        root / "triage_verdicts.json",
        {
            "target_manifest_sha256": sha((root / "target_manifest.json").read_bytes()),
            "adjudication_state": "pending_independent_human",
            "positive_control_detection_state": "candidate_unadjudicated",
            "rows": rows,
        },
    )
    if extra_file:
        (root / "extra.txt").write_text("extra", encoding="utf-8")
    return root


def validate_fixture(root: Path) -> dict:
    return validate(root, expected_target_manifest_sha256=sha((root / "target_manifest.json").read_bytes()))


def test_valid_fixture_verifies(tmp_path: Path) -> None:
    result = validate_fixture(make_fixture(tmp_path))
    assert result["outcome"] == "verified"
    assert result["problems"] == []
    assert result["counts"]["machine_findings"] == 3
    assert result["counts"]["vulnerable_candidates"] == 1
    assert result["positive_control_detection_state"] == "candidate_unadjudicated"


def test_extra_file_fails_closed(tmp_path: Path) -> None:
    result = validate_fixture(make_fixture(tmp_path, extra_file=True))
    assert result["outcome"] == "not_established"
    assert any("closed artifact set mismatch" in p for p in result["problems"])


def test_tampered_input_fails_closed(tmp_path: Path) -> None:
    result = validate_fixture(make_fixture(tmp_path, tamper_input=True))
    assert result["outcome"] == "not_established"
    assert any("vendored input bytes mismatch" in p for p in result["problems"])


def test_nonzero_llm_usage_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["llm_usage"] = {"calls": 1}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("LLM usage" in p for p in result["problems"])


def test_human_truth_bucket_before_adjudication_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "triage_verdicts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["rows"][0]["bucket"] = "positive_control_true_positive"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("pending bucket mismatch" in p for p in result["problems"])


def test_candidate_recomputation_mismatch_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "triage_verdicts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["rows"][0]["candidate_match"] = False
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("candidate_match recomputation mismatch" in p for p in result["problems"])


def test_duplicate_key_json_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    (root / "run_manifest.json").write_text('{"runs": [], "runs": []}', encoding="utf-8")
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("duplicate-key JSON" in p for p in result["problems"])


def test_finding_source_escape_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["findings"][0]["source_file"] = "/tmp/unrelated/starlette/requests.py"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("escapes pinned input directory" in p for p in result["problems"])


def test_dotenv_disabled_check_false_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["environment_checks"]["python_dotenv_disabled"] = False
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("environment checks" in p for p in result["problems"])


def test_llm_spec_extraction_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["file_results"][0]["spec_extraction_llm"] = True
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("spec_extraction_llm" in p for p in result["problems"])


def test_llm_hypothesis_evidence_tier_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["findings"][0]["evidence_tier"] = "llm_hypothesis"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("llm_hypothesis evidence tier" in p for p in result["problems"])


def test_missing_dotenv_assignment_in_command_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["command"] = data["runs"][0]["command"].replace("PYTHON_DOTENV_DISABLED=1 ", "")
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("PYTHON_DOTENV_DISABLED=1" in p for p in result["problems"])


def test_shell_control_appendix_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["command"] += "; echo extra"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("shell control syntax" in p for p in result["problems"])


def test_non_array_findings_fail_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["findings"] = {"unexpected": True}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("findings is not an array" in p for p in result["problems"])


def test_input_dir_leaf_mismatch_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["input_dir"] = "inputs/vulnerable"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("input_dir" in p for p in result["problems"])


def test_non_object_finding_fails_closed_without_validator_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["findings"][0] = "malformed"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert result["problems"]


def test_per_file_nonzero_llm_usage_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["file_results"][0]["llm_usage"] = {"calls": 1}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("per-file LLM usage" in p for p in result["problems"])


def test_empty_failed_audit_is_not_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    for run_id in RUN_IDS:
        path = root / f"{run_id}.audit.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["file_results"] = []
        data["findings"] = []
        data["errors"] = ["simulated operational failure"]
        write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"] = []
    triage["positive_control_detection_state"] = "missed_no_machine_candidate"
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("file_results does not cover exactly two files" in p for p in result["problems"])
    assert any("operational errors are not surfaced" in p for p in result["problems"])


def test_target_manifest_must_match_merged_preregistration_digest_by_default(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = validate(root)
    assert result["outcome"] == "not_established"
    assert any("merged pre-registration digest" in p for p in result["problems"])


def test_llm_provenance_output_option_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["command"] = data["runs"][0]["command"].replace(
        "--fail-on never", "--llm-provenance-output /tmp/provenance.jsonl --fail-on never"
    )
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("--llm-provenance-output" in p for p in result["problems"])
    assert any("exact frozen token shape" in p for p in result["problems"])


def test_input_outside_evidence_artifact_root_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["command"] = data["runs"][0]["command"].replace(
        "/tmp/producer/proofs/oss_positive_control_starlette_form_limit/inputs/vulnerable/starlette",
        "/fake/inputs/vulnerable/starlette",
    )
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("--code-file is not the direct absolute evidence path" in p for p in result["problems"])


def test_finding_induced_failure_status_is_not_operational_failure(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    for run_id in RUN_IDS:
        path = root / f"{run_id}.audit.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["success"] = False
        for row in data["file_results"]:
            row["success"] = False
        write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["problems"] == []


def test_relative_evidence_output_path_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["command"] = data["runs"][0]["command"].replace(
        "/tmp/producer/proofs/oss_positive_control_starlette_form_limit/",
        "producer/proofs/oss_positive_control_starlette_form_limit/",
    )
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("--output is not under the artifact root" in p for p in result["problems"])


def test_non_string_command_fails_closed_without_validator_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["command"] = None
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("run command is not a string" in p for p in result["problems"])


def test_non_string_triage_rationale_fails_closed_without_validator_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "triage_verdicts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["rows"][0]["rationale"] = None
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("pending adjudication boundary" in p for p in result["problems"])


def test_non_object_run_row_fails_closed_without_validator_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0] = "bad"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("non-object row" in p for p in result["problems"])


def test_non_object_triage_row_fails_closed_without_validator_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "triage_verdicts.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["rows"][0] = "bad"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert result["problems"]


def test_partial_extraction_is_reported_not_hidden(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    partial_source = data["file_results"][0]["source_file"]
    data["file_results"][0]["extraction_status"] = "partial"
    data["extraction_summary"] = {
        "status": "partial",
        "total_files": 2,
        "full_count": 1,
        "partial_count": 1,
        "failed_count": 0,
        "full_files": [data["file_results"][1]["source_file"]],
        "partial_files": [partial_source],
        "failed_files": [],
    }
    finding = {
        "source_file": partial_source,
        "fingerprint": "partial-unsupported",
        "message": "operator clause could not be extracted",
        "evidence_tier": "unsupported_extraction",
        "triage_bucket": "model_limitation",
    }
    data["findings"].append(finding)
    write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"].insert(2,
        {
            "run_id": RUN_IDS[0],
            "file": finding["source_file"],
            "finding_index": 2,
            "fingerprint": finding["fingerprint"],
            "bucket": "unsupported_or_inconclusive",
            "candidate_match": False,
            "adjudicator": None,
            "source_lines": [],
            "rationale": "Independent human adjudication is pending.",
        }
    )
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"


def test_operational_error_must_be_surfaced_and_classified(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    message = "simulated operational failure"
    data["errors"] = [message]
    finding = {
        "source_file": data["source_dir"],
        "fingerprint": "operational-row",
        "message": message,
        "evidence_tier": "environment",
        "triage_bucket": "operational",
    }
    data["findings"].append(finding)
    write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"].insert(2,
        {
            "run_id": RUN_IDS[0],
            "file": finding["source_file"],
            "finding_index": 2,
            "fingerprint": finding["fingerprint"],
            "bucket": "environment_or_budget_failure",
            "candidate_match": False,
            "adjudicator": None,
            "source_lines": [],
            "rationale": "Independent human adjudication is pending.",
        }
    )
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"


def test_hidden_operational_error_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["errors"] = ["simulated hidden operational failure"]
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("operational errors are not surfaced" in p for p in result["problems"])


def test_vulnerable_failure_rows_make_detection_inconclusive_not_missed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    for run_id in RUN_IDS:
        path = root / f"{run_id}.audit.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"] = []
        if run_id == RUN_IDS[0]:
            message = "simulated operational failure"
            data["errors"] = [message]
            data["findings"] = [
                {
                    "source_file": data["source_dir"],
                    "fingerprint": "operational-row",
                    "message": message,
                    "evidence_tier": "environment",
                    "triage_bucket": "operational",
                }
            ]
        write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    audit = json.loads((root / f"{RUN_IDS[0]}.audit.json").read_text(encoding="utf-8"))
    finding = audit["findings"][0]
    triage["rows"] = [
        {
            "run_id": RUN_IDS[0],
            "file": finding["source_file"],
            "finding_index": 0,
            "fingerprint": finding["fingerprint"],
            "bucket": "environment_or_budget_failure",
            "candidate_match": False,
            "adjudicator": None,
            "source_lines": [],
            "rationale": "Independent human adjudication is pending.",
        }
    ]
    triage["positive_control_detection_state"] = "inconclusive_environment_or_extraction"
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_partial_extraction_surface_prevents_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    for run_id in RUN_IDS:
        path = root / f"{run_id}.audit.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"] = []
        if run_id == RUN_IDS[0]:
            partial_source = data["file_results"][0]["source_file"]
            data["file_results"][0]["extraction_status"] = "partial"
            data["extraction_summary"] = {
                "status": "partial",
                "total_files": 2,
                "full_count": 1,
                "partial_count": 1,
                "failed_count": 0,
                "full_files": [data["file_results"][1]["source_file"]],
                "partial_files": [partial_source],
                "failed_files": [],
            }
        write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"] = []
    triage["positive_control_detection_state"] = "inconclusive_environment_or_extraction"
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_missing_target_pin_keys_fail_closed_without_validator_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "target_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["targets"][0]["files"][0].pop("path")
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert result["problems"]


def make_empty_surface_fixture(root: Path, state: str) -> None:
    for run_id in RUN_IDS:
        path = root / f"{run_id}.audit.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"] = []
        write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"] = []
    triage["positive_control_detection_state"] = state
    write_json(triage_path, triage)


def test_unverifiable_vulnerable_run_is_inconclusive_not_missed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "inconclusive_environment_or_extraction")
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["verification_status"] = "unverifiable"
    data["file_results"][0]["verification_status"] = "unverifiable"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_unverifiable_vulnerable_run_still_rejects_missed_state(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "missed_no_machine_candidate")
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["verification_status"] = "unverifiable"
    data["file_results"][0]["verification_status"] = "unverifiable"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("detection_state recomputation mismatch" in p for p in result["problems"])


def test_blocked_function_verification_prevents_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "inconclusive_environment_or_extraction")
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["file_results"][0]["function_verification"] = {"parse_multipart": "blocked"}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_unrecognized_verification_status_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["verification_status"] = "mostly verified"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("verification status surface" in p for p in result["problems"])


def test_solver_unknown_text_is_deterministically_inconclusive(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    finding = {
        "source_file": data["file_results"][0]["source_file"],
        "fingerprint": "solver-unknown",
        "message": "mumei verify failed: status=unknown",
        "evidence_tier": "verified_defect_evidence",
        "triage_bucket": "code_review",
    }
    data["findings"].append(finding)
    write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"].insert(2, {
        "run_id": RUN_IDS[0],
        "file": finding["source_file"],
        "finding_index": 2,
        "fingerprint": finding["fingerprint"],
        "bucket": "unsupported_or_inconclusive",
        "candidate_match": False,
        "adjudicator": None,
        "source_lines": [],
        "rationale": "Independent human adjudication is pending.",
    })
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"


def test_solver_timeout_text_is_deterministically_environment_failure(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    finding = {
        "source_file": data["file_results"][0]["source_file"],
        "fingerprint": "solver-timeout",
        "message": "z3 solver timeout while running verification",
        "evidence_tier": "verified_defect_evidence",
        "triage_bucket": "code_review",
    }
    data["findings"].append(finding)
    write_json(path, data)
    triage_path = root / "triage_verdicts.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8"))
    triage["rows"].insert(2, {
        "run_id": RUN_IDS[0],
        "file": finding["source_file"],
        "finding_index": 2,
        "fingerprint": finding["fingerprint"],
        "bucket": "environment_or_budget_failure",
        "candidate_match": False,
        "adjudicator": None,
        "source_lines": [],
        "rationale": "Independent human adjudication is pending.",
    })
    write_json(triage_path, triage)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"


@pytest.mark.parametrize("exit_code", [2, -9])
def test_nonzero_vulnerable_exit_is_process_failure_surface_not_missed(tmp_path: Path, exit_code: int) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "inconclusive_environment_or_extraction")
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["exit_code"] = exit_code
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "inconclusive_environment_or_extraction"
    assert result["counts"]["vulnerable_process_failures"] == 1


def test_nonzero_vulnerable_exit_still_rejects_missed_state(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "missed_no_machine_candidate")
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["exit_code"] = 124
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("detection_state recomputation mismatch" in p for p in result["problems"])


def test_duration_above_external_timeout_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["duration_seconds"] = 600.001
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("external wall-clock bound" in p for p in result["problems"])


def test_nonfinite_duration_fails_closed(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    text = path.read_text(encoding="utf-8")
    text = text.replace('"duration_seconds": 1.0', '"duration_seconds": NaN', 1)
    path.write_text(text, encoding="utf-8")
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("malformed or duplicate-key JSON" in p or "exit/duration types invalid" in p for p in result["problems"])


def test_non_integer_external_timeout_fails_closed_without_type_crash(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    path = root / "run_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["runs"][0]["external_timeout_seconds"] = "600"
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("external timeout is not exactly integer 600" in p for p in result["problems"])
    assert not any("validator internal error" in p for p in result["problems"])


def test_complete_conclusive_surface_can_verify_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "missed_no_machine_candidate")
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "missed_no_machine_candidate"


def test_refuted_vulnerable_surface_can_verify_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "missed_no_machine_candidate")
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["verification_status"] = "refuted"
    data["file_results"][0]["verification_status"] = "refuted"
    data["file_results"][0]["function_verification"] = {"unrelated": "refuted"}
    data["function_verification"] = {"formparsers.py": {"unrelated": "refuted"}}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "verified"
    assert result["positive_control_detection_state"] == "missed_no_machine_candidate"


def test_refuted_without_function_projection_rejects_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "missed_no_machine_candidate")
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["verification_status"] = "refuted"
    data["file_results"][0]["verification_status"] = "refuted"
    data["function_verification"] = {"formparsers.py": {"unrelated": "refuted"}}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("detection_state recomputation mismatch" in p for p in result["problems"])


def test_refuted_without_directory_projection_rejects_machine_surface_miss(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    make_empty_surface_fixture(root, "missed_no_machine_candidate")
    path = root / f"{RUN_IDS[0]}.audit.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["verification_status"] = "refuted"
    data["file_results"][0]["verification_status"] = "refuted"
    data["file_results"][0]["function_verification"] = {"unrelated": "refuted"}
    write_json(path, data)
    result = validate_fixture(root)
    assert result["outcome"] == "not_established"
    assert any("detection_state recomputation mismatch" in p for p in result["problems"])
