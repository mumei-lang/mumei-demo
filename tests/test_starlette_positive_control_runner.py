"""Non-target unit tests for the Starlette positive-control runner."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.run_starlette_positive_control import (
    ProtocolError,
    audit_command,
    build_triage,
    extract_inputs,
    candidate_match,
    lane_environment_probe,
    parse_args,
    PREREGISTRATION_MERGE_COMMIT,
    strict_json,
    validate_audit_coverage,
    validate_closed_artifact_set,
    validate_preregistration_merged,
    zero_llm_usage,
)


def test_strict_json_rejects_duplicate_keys(tmp_path: Path) -> None:
    path = tmp_path / "dup.json"
    path.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(ProtocolError, match="duplicate JSON key"):
        strict_json(path)


def test_zero_llm_usage_accepts_only_absent_null_or_zero_calls() -> None:
    assert zero_llm_usage(None)
    assert zero_llm_usage({"calls": 0})
    assert not zero_llm_usage({"calls": 1})
    assert not zero_llm_usage({})
    assert not zero_llm_usage({"calls": False})
    assert not zero_llm_usage({"calls": 0.0})
    assert not zero_llm_usage("0")


def test_candidate_match_uses_only_preregistered_terms() -> None:
    finding = {"message": "MAX_FIELDS   is not propagated", "source_file": "/artifact/inputs/vulnerable/starlette/requests.py"}
    assert candidate_match(finding, ["max_fields", "resource limit"])
    assert not candidate_match({"message": "max_fields", "source_file": "/artifact/inputs/patched/starlette/requests.py"}, ["max_fields"])
    assert not candidate_match({"message": "unrelated arithmetic", "source_file": "/artifact/inputs/vulnerable/starlette/requests.py"}, ["max_fields", "resource limit"])
    assert not candidate_match({"message": "unrelated arithmetic"}, ["max_fields", "resource limit"])


def test_candidate_match_is_exact_field_file_and_normalization_bound() -> None:
    terms = ["field count", "max_fields"]
    base = {"source_file": "/artifact/inputs/vulnerable/starlette/formparsers.py"}
    assert candidate_match({**base, "evidence": "FIELD\tCOUNT bypass"}, terms)
    assert not candidate_match({**base, "category": "max_fields", "message": "unrelated"}, terms)
    assert not candidate_match({**base, "message": "max_fields", "source_file": "/artifact/inputs/vulnerable/starlette/other.py"}, terms)
    assert not candidate_match({**base, "message": "max_fields", "source_file": 123}, terms)


def test_audit_command_exact_shape_has_required_guards(tmp_path: Path) -> None:
    class Args:
        mumei_bin = tmp_path / "mumei"
        mumei_agent_checkout = tmp_path / "agent"
        python_executable = tmp_path / "python"

    command = audit_command(Args(), "starlette_form_vulnerable", tmp_path / "inputs/vulnerable/starlette", tmp_path)
    for required in [
        "env -u LLM_API_KEY -u OPENAI_API_KEY",
        "MUMEI_SPEC_CACHE_DIR=",
        "PYTHON_DOTENV_DISABLED=1",
        "MUMEI_BIN=",
        "PYTHONPATH=",
        "-m agent audit",
        "--code-file ",
        "inputs/vulnerable/starlette",
        "--language python",
        "--format json",
        "starlette_form_vulnerable.audit.json",
        "starlette_form_vulnerable.sarif.json",
        "--fail-on never",
        "starlette_form_vulnerable.stdout.txt",
        "starlette_form_vulnerable.stderr.txt",
    ]:
        assert required in command
    for forbidden in ["--enable-native-replay", "--enable-body-port", "--auto-heal", "--auto-migrate"]:
        assert forbidden not in command


def test_build_triage_preserves_pending_human_boundary(tmp_path: Path) -> None:
    artifact_root = tmp_path
    manifest_bytes = b'{"schema":"x"}'
    (artifact_root / "target_manifest.json").write_bytes(manifest_bytes)
    manifest = {
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "targets": [
            {"run_id": "starlette_form_vulnerable", "role": "vulnerable_positive_control"},
            {"run_id": "starlette_form_patched", "role": "patched_negative_control"},
        ],
    }
    outputs = {
        "starlette_form_vulnerable": {
            "findings": [
                {
                    "source_file": "/artifact/inputs/vulnerable/starlette/requests.py",
                    "fingerprint": "abc",
                    "message": "max_fields not forwarded",
                },
                {
                    "source_file": "/artifact/inputs/vulnerable/starlette/formparsers.py",
                    "fingerprint": "def",
                    "message": "unrelated finding",
                },
            ]
        },
        "starlette_form_patched": {
            "findings": [
                {
                    "source_file": "/artifact/inputs/patched/starlette/formparsers.py",
                    "fingerprint": "ghi",
                    "message": "max_fields appears here but patched run cannot be positive control candidate",
                }
            ]
        },
    }
    triage = build_triage(manifest, artifact_root, outputs, [])
    assert set(triage) == {
        "target_manifest_sha256",
        "adjudication_state",
        "positive_control_detection_state",
        "rows",
    }
    assert triage["adjudication_state"] == "pending_independent_human"
    assert triage["positive_control_detection_state"] == "candidate_unadjudicated"
    assert len(triage["rows"]) == 3
    assert [row["candidate_match"] for row in triage["rows"]] == [True, False, False]
    assert triage["rows"][0]["bucket"] == "positive_control_candidate_unconfirmed"
    assert triage["rows"][1]["bucket"] == "unadjudicated_machine_finding"
    assert triage["rows"][2]["bucket"] == "unadjudicated_machine_finding"
    for row in triage["rows"]:
        assert set(row) == {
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
        assert row["adjudicator"] is None
        assert row["source_lines"] == []
        assert "pending" in row["rationale"]


def test_build_triage_missed_state_when_no_vulnerable_candidate(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    manifest = {
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "targets": [{"run_id": "starlette_form_vulnerable", "role": "vulnerable_positive_control"}],
    }
    triage = build_triage(
        manifest,
        tmp_path,
        {
            "starlette_form_vulnerable": {
                "findings": [],
                "errors": [],
                "skipped_rate_limited_files": [],
                "extraction_summary": {"status": "full_success"},
                "verification_status": "verified",
                "file_results": [{"verification_status": "verified"}],
            }
        },
        [],
    )
    assert triage["positive_control_detection_state"] == "missed_no_machine_candidate"
    assert triage["rows"] == []


def test_lane_environment_probe_unsets_parent_llm_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "fake-sentinel")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-sentinel")
    monkeypatch.setenv("MUMEI_SPEC_CACHE_DIR", "/tmp/nonempty")
    checks = lane_environment_probe(Path("/usr/bin/python3"))
    assert checks == {
        "llm_api_key_absent": True,
        "openai_api_key_absent": True,
        "mumei_spec_cache_dir_empty": True,
        "python_dotenv_disabled": True,
    }


def test_closed_artifact_set_reports_missing_and_extra(tmp_path: Path) -> None:
    root = tmp_path / "proof"
    root.mkdir()
    (root / "target_manifest.json").write_text("{}", encoding="utf-8")
    (root / "extra.txt").write_text("x", encoding="utf-8")
    manifest = {"artifact_policy": {"exact_execution_files": ["target_manifest.json", "run_manifest.json"]}}
    with pytest.raises(ProtocolError, match="closed artifact set mismatch"):
        validate_closed_artifact_set(manifest, root)
    (root / "run_manifest.json").write_text("{}", encoding="utf-8")
    (root / "extra.txt").unlink()
    validate_closed_artifact_set(manifest, root)


def test_extract_inputs_uses_exact_artifact_policy_leaf_paths(tmp_path: Path) -> None:
    repo = tmp_path / "upstream"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "fixture@example.invalid"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=repo, check=True)
    (repo / "starlette").mkdir()
    (repo / "starlette/formparsers.py").write_text("form parser fixture\n", encoding="utf-8")
    (repo / "starlette/requests.py").write_text("requests fixture\n", encoding="utf-8")
    (repo / "LICENSE.md").write_text("license fixture\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "fixture"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "tag", "v-fixture"], cwd=repo, check=True)
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

    def pin(path: str) -> dict:
        data = (repo / path).read_bytes()
        blob = subprocess.check_output(["git", "-C", str(repo), "rev-parse", f"HEAD:{path}"], text=True).strip()
        import hashlib

        return {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "git_blob_sha1": blob}

    license_pin = pin("LICENSE.md")
    license_pin["source_commit"] = commit
    license_pin["source_path"] = "LICENSE.md"
    manifest = {
        "license_file": license_pin,
        "targets": [
            {"run_id": "starlette_form_vulnerable", "tag": "v-fixture", "commit_sha": commit, "files": [pin("starlette/formparsers.py"), pin("starlette/requests.py")]},
            {"run_id": "starlette_form_patched", "tag": "v-fixture", "commit_sha": commit, "files": [pin("starlette/formparsers.py"), pin("starlette/requests.py")]},
        ],
        "artifact_policy": {
            "runs": [
                {"run_id": "starlette_form_vulnerable", "input_dir": "inputs/vulnerable/starlette"},
                {"run_id": "starlette_form_patched", "input_dir": "inputs/patched/starlette"},
            ]
        },
    }
    artifact_root = tmp_path / "artifact"
    artifact_root.mkdir()
    (artifact_root / "target_manifest.json").write_text("{}", encoding="utf-8")
    extract_inputs(SimpleNamespace(starlette_repo=repo), manifest, artifact_root)
    expected = [
        "inputs/vulnerable/starlette/formparsers.py",
        "inputs/vulnerable/starlette/requests.py",
        "inputs/patched/starlette/formparsers.py",
        "inputs/patched/starlette/requests.py",
    ]
    for rel in expected:
        assert (artifact_root / rel).is_file()
    snapshot = json.loads((artifact_root / "input_snapshot_manifest.json").read_text(encoding="utf-8"))
    assert [row["artifact_path"] for row in snapshot["files"]] == expected
    assert all(row["artifact_path"].count("/") == 3 for row in snapshot["files"])


def test_parse_args_preserves_python_venv_symlink(tmp_path: Path) -> None:
    target = tmp_path / "base-python"
    target.write_text("", encoding="utf-8")
    link = tmp_path / "venv" / "bin" / "python"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)
    args = parse_args([
        "--repo-root", str(tmp_path),
        "--starlette-repo", str(tmp_path),
        "--mumei-agent-checkout", str(tmp_path),
        "--mumei-bin", str(tmp_path / "mumei"),
        "--python-executable", str(link),
        "--preregistration-merge-commit", "0" * 40,
    ])
    assert args.python_executable == link


def test_runner_parser_example_uses_exact_preregistration_merge_commit() -> None:
    assert PREREGISTRATION_MERGE_COMMIT == "d3ad01510538d1042823528b1f9943d5eccd577d"


def test_build_triage_maps_pre_registered_failure_buckets(tmp_path: Path) -> None:
    artifact_root = tmp_path
    (artifact_root / "target_manifest.json").write_bytes(b'{"schema":"x"}')
    manifest = {
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "targets": [{"run_id": "starlette_form_vulnerable", "role": "vulnerable_positive_control"}],
    }
    outputs = {
        "starlette_form_vulnerable": {
            "findings": [
                {"source_file": "/artifact/inputs/vulnerable/starlette/requests.py", "fingerprint": "env", "message": "tool failed", "evidence_tier": "environment", "triage_bucket": "operational"},
                {"source_file": "/artifact/inputs/vulnerable/starlette/requests.py", "fingerprint": "unsupported", "message": "operator gap", "evidence_tier": "unsupported_extraction", "triage_bucket": "model_limitation"},
                {"source_file": "/artifact/inputs/vulnerable/starlette/requests.py", "fingerprint": "ordinary", "message": "ordinary"},
            ]
        }
    }
    triage = build_triage(manifest, artifact_root, outputs, [])
    assert [row["bucket"] for row in triage["rows"]] == [
        "environment_or_budget_failure",
        "unsupported_or_inconclusive",
        "unadjudicated_machine_finding",
    ]


def test_validate_audit_coverage_accepts_consistent_partial_extraction(tmp_path: Path) -> None:
    input_dir = tmp_path / "inputs/vulnerable/starlette"
    input_dir.mkdir(parents=True)
    sources = [str(input_dir / "formparsers.py"), str(input_dir / "requests.py")]
    audit = {
        "source_dir": str(input_dir),
        "language": "python",
        "total_files": 2,
        "verification_status": "unverifiable",
        "errors": [],
        "skipped_rate_limited_files": [],
        "file_results": [
            {"source_file": sources[0], "extraction_status": "partial", "verification_status": "unverifiable", "errors": [], "llm_usage": None},
            {"source_file": sources[1], "extraction_status": "full", "verification_status": "verified", "errors": [], "llm_usage": None},
        ],
        "extraction_summary": {
            "status": "partial",
            "total_files": 2,
            "full_count": 1,
            "partial_count": 1,
            "failed_count": 0,
            "full_files": [sources[1]],
            "partial_files": [sources[0]],
            "failed_files": [],
        },
        "findings": [],
    }
    validate_audit_coverage(audit, input_dir, "starlette_form_vulnerable")


def test_validate_audit_coverage_rejects_hidden_operational_error(tmp_path: Path) -> None:
    input_dir = tmp_path / "inputs/vulnerable/starlette"
    input_dir.mkdir(parents=True)
    sources = [str(input_dir / "formparsers.py"), str(input_dir / "requests.py")]
    audit = {
        "source_dir": str(input_dir),
        "language": "python",
        "total_files": 2,
        "verification_status": "verified",
        "errors": ["hidden failure"],
        "skipped_rate_limited_files": [],
        "file_results": [
            {"source_file": source, "extraction_status": "full", "verification_status": "verified", "errors": [], "llm_usage": None}
            for source in sources
        ],
        "extraction_summary": {
            "status": "full_success",
            "total_files": 2,
            "full_count": 2,
            "partial_count": 0,
            "failed_count": 0,
            "full_files": sources,
            "partial_files": [],
            "failed_files": [],
        },
        "findings": [],
    }
    with pytest.raises(ProtocolError, match="operational errors are not surfaced"):
        validate_audit_coverage(audit, input_dir, "starlette_form_vulnerable")


def test_build_triage_inconclusive_when_vulnerable_failure_rows_exist(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b'{"schema":"x"}')
    manifest = {
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "targets": [{"run_id": "starlette_form_vulnerable", "role": "vulnerable_positive_control"}],
    }
    outputs = {
        "starlette_form_vulnerable": {
            "findings": [
                {
                    "source_file": str(tmp_path / "inputs/vulnerable/starlette"),
                    "fingerprint": "env",
                    "message": "tool failed",
                    "evidence_tier": "environment",
                    "triage_bucket": "operational",
                }
            ]
        }
    }
    triage = build_triage(manifest, tmp_path, outputs, [])
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_preregistration_merge_commit_requires_exact_frozen_commit(tmp_path: Path) -> None:
    with pytest.raises(ProtocolError, match="exact frozen commit"):
        validate_preregistration_merged(tmp_path, "dfc354fb36d24f974d43d6f81b8948758af196a9")


def test_build_triage_partial_extraction_surface_is_inconclusive_without_failure_row(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b'{"schema":"x"}')
    manifest = {
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "targets": [{"run_id": "starlette_form_vulnerable", "role": "vulnerable_positive_control"}],
    }
    outputs = {
        "starlette_form_vulnerable": {
            "findings": [],
            "errors": [],
            "skipped_rate_limited_files": [],
            "extraction_summary": {"status": "partial"},
        }
    }
    triage = build_triage(manifest, tmp_path, outputs, [])
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_runner_validates_binary_hash_before_executing_binary() -> None:
    source = Path("scripts/run_starlette_positive_control.py").read_text(encoding="utf-8")
    hash_index = source.index('require(sha256_path(mumei_bin) == toolchain["mumei_binary_sha256"]')
    exec_index = source.index('binary_version = run_capture([str(mumei_bin), "--version"])')
    assert hash_index < exec_index


def verified_empty_audit() -> dict:
    return {
        "findings": [],
        "errors": [],
        "skipped_rate_limited_files": [],
        "extraction_summary": {"status": "full_success"},
        "verification_status": "verified",
        "file_results": [{"verification_status": "verified"}],
    }


def triage_manifest() -> dict:
    return {
        "positive_control": {"candidate_match_terms": ["max_fields"]},
        "targets": [{"run_id": "starlette_form_vulnerable", "role": "vulnerable_positive_control"}],
    }


def test_build_triage_solver_unknown_text_maps_to_inconclusive(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    outputs = {"starlette_form_vulnerable": verified_empty_audit()}
    finding = {
        "source_file": "/artifact/inputs/vulnerable/starlette/requests.py",
        "fingerprint": "solver",
        "message": "mumei verify failed: status=unknown",
        "evidence_tier": "verified_defect_evidence",
        "triage_bucket": "code_review",
    }
    outputs["starlette_form_vulnerable"]["findings"] = [finding]
    triage = build_triage(triage_manifest(), tmp_path, outputs, [{"run_id": "starlette_form_vulnerable", "exit_code": 0}])
    assert triage["rows"][0]["bucket"] == "unsupported_or_inconclusive"
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_build_triage_solver_timeout_text_maps_to_environment_failure(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    outputs = {"starlette_form_vulnerable": verified_empty_audit()}
    finding = {
        "source_file": "/artifact/inputs/vulnerable/starlette/requests.py",
        "fingerprint": "timeout",
        "message": "z3 solver timeout during verification",
        "evidence_tier": "verified_defect_evidence",
        "triage_bucket": "code_review",
    }
    outputs["starlette_form_vulnerable"]["findings"] = [finding]
    triage = build_triage(triage_manifest(), tmp_path, outputs, [{"run_id": "starlette_form_vulnerable", "exit_code": 0}])
    assert triage["rows"][0]["bucket"] == "environment_or_budget_failure"
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_build_triage_unverifiable_surface_prevents_missed(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    audit = verified_empty_audit()
    audit["verification_status"] = "unverifiable"
    audit["file_results"][0]["verification_status"] = "unverifiable"
    triage = build_triage(
        triage_manifest(),
        tmp_path,
        {"starlette_form_vulnerable": audit},
        [{"run_id": "starlette_form_vulnerable", "exit_code": 0}],
    )
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_build_triage_blocked_function_surface_prevents_missed(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    audit = verified_empty_audit()
    audit["file_results"][0]["function_verification"] = {"parse": "blocked"}
    triage = build_triage(
        triage_manifest(),
        tmp_path,
        {"starlette_form_vulnerable": audit},
        [{"run_id": "starlette_form_vulnerable", "exit_code": 0}],
    )
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_build_triage_nonzero_exit_prevents_missed(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    triage = build_triage(
        triage_manifest(),
        tmp_path,
        {"starlette_form_vulnerable": verified_empty_audit()},
        [{"run_id": "starlette_form_vulnerable", "exit_code": 2}],
    )
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_validate_audit_coverage_rejects_unrecognized_verification_status(tmp_path: Path) -> None:
    input_dir = tmp_path / "inputs/vulnerable/starlette"
    input_dir.mkdir(parents=True)
    sources = [str(input_dir / "formparsers.py"), str(input_dir / "requests.py")]
    audit = {
        "source_dir": str(input_dir),
        "language": "python",
        "total_files": 2,
        "verification_status": "mostly verified",
        "errors": [],
        "skipped_rate_limited_files": [],
        "file_results": [
            {"source_file": source, "extraction_status": "full", "verification_status": "verified", "errors": [], "llm_usage": None}
            for source in sources
        ],
        "extraction_summary": {
            "status": "full_success",
            "total_files": 2,
            "full_count": 2,
            "partial_count": 0,
            "failed_count": 0,
            "full_files": sources,
            "partial_files": [],
            "failed_files": [],
        },
        "findings": [],
    }
    with pytest.raises(ProtocolError, match="verification status is not recognized"):
        validate_audit_coverage(audit, input_dir, "starlette_form_vulnerable")


def test_build_triage_refuted_surface_is_conclusive_enough_for_missed(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    audit = verified_empty_audit()
    audit["verification_status"] = "refuted"
    audit["file_results"][0]["verification_status"] = "refuted"
    audit["file_results"][0]["function_verification"] = {"unrelated": "refuted"}
    audit["function_verification"] = {"formparsers.py": {"unrelated": "refuted"}}
    triage = build_triage(
        triage_manifest(),
        tmp_path,
        {"starlette_form_vulnerable": audit},
        [{"run_id": "starlette_form_vulnerable", "exit_code": 0}],
    )
    assert triage["positive_control_detection_state"] == "missed_no_machine_candidate"


def test_build_triage_refuted_without_function_projection_prevents_missed(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    audit = verified_empty_audit()
    audit["verification_status"] = "refuted"
    audit["file_results"][0]["verification_status"] = "refuted"
    audit["function_verification"] = {"formparsers.py": {"unrelated": "refuted"}}
    triage = build_triage(
        triage_manifest(),
        tmp_path,
        {"starlette_form_vulnerable": audit},
        [{"run_id": "starlette_form_vulnerable", "exit_code": 0}],
    )
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"


def test_build_triage_refuted_without_directory_projection_prevents_missed(tmp_path: Path) -> None:
    (tmp_path / "target_manifest.json").write_bytes(b"{}")
    audit = verified_empty_audit()
    audit["verification_status"] = "refuted"
    audit["file_results"][0]["verification_status"] = "refuted"
    audit["file_results"][0]["function_verification"] = {"unrelated": "refuted"}
    triage = build_triage(
        triage_manifest(),
        tmp_path,
        {"starlette_form_vulnerable": audit},
        [{"run_id": "starlette_form_vulnerable", "exit_code": 0}],
    )
    assert triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction"
