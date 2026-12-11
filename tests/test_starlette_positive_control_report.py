"""Report-generation tests for Starlette positive-control evidence."""

from __future__ import annotations

import ast
import hashlib
import inspect
import json
import shutil
from pathlib import Path

import scripts.build_starlette_positive_control_report as report_builder
import scripts.run_starlette_positive_control as runner
import scripts.validate_starlette_positive_control_evidence as evidence_validator
from scripts.build_starlette_positive_control_report import ARTIFACT_ROOT, build_report
from scripts.validate_starlette_positive_control_evidence import validate
from tests.test_starlette_positive_control_evidence_validator import make_fixture


def validate_fixture_with_report(artifact: Path, report: Path) -> dict:
    expected = hashlib.sha256((artifact / "target_manifest.json").read_bytes()).hexdigest()
    return validate(artifact, report, expected_target_manifest_sha256=expected)


def install_fixture_repo(tmp_path: Path) -> tuple[Path, Path]:
    artifact = make_fixture(tmp_path / "fixture")
    repo = tmp_path / "repo"
    destination = repo / ARTIFACT_ROOT
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(artifact, destination)
    return repo, destination


def test_generated_report_passes_closed_world_validator(tmp_path: Path) -> None:
    repo, artifact = install_fixture_repo(tmp_path)
    report_text = build_report(repo)
    report = repo / "docs/analysis/2026-12-11-starlette-positive-control-execution.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(report_text, encoding="utf-8")
    result = validate_fixture_with_report(artifact, report)
    assert result["outcome"] == "verified"
    assert result["problems"] == []


def test_generated_report_keeps_human_and_measurement_boundaries(tmp_path: Path) -> None:
    repo, _ = install_fixture_repo(tmp_path)
    text = build_report(repo)
    assert "independent human adjudication is pending" in text
    assert "Machine findings are not confirmed true positives" in text
    assert "not proof of correctness" in text
    assert "not proof of defect absence" in text
    assert "`.mumei/execution-log.jsonl` was not vendored" in text
    assert "general detection rate" in text
    assert "Canonical pre-adjudication bucket counts" in text
    assert "| `starlette_form_vulnerable` | 1 | 1 | 0 | 0 |" in text
    assert "| `starlette_form_patched` | 0 | 1 | 0 | 0 |" in text
    assert "confirmed_detected" not in text


def test_generated_report_contains_digest_row_for_every_artifact(tmp_path: Path) -> None:
    repo, artifact = install_fixture_repo(tmp_path)
    text = build_report(repo)
    digest_section = text.split("## 6. Digest-pin section", 1)[1].split("## 7.", 1)[0]
    artifact_rows = [line for line in digest_section.splitlines() if line.startswith("| `")]
    files = sorted(p.relative_to(artifact).as_posix() for p in artifact.rglob("*") if p.is_file())
    assert len(files) == 17
    for rel in files:
        assert f"| `{rel}` |" in text
    assert len(artifact_rows) == len(files)


def make_patched_incomplete_repo(tmp_path: Path) -> tuple[Path, Path]:
    repo, artifact = install_fixture_repo(tmp_path)
    audit_path = artifact / "starlette_form_patched.audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    for row in audit["file_results"]:
        if row["source_file"].endswith("requests.py"):
            row["function_verification"] = {"requests_helper": "unverifiable"}
    audit_path.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    return repo, artifact


def write_report(repo: Path, text: str) -> Path:
    report = repo / "docs/analysis/2026-12-11-starlette-positive-control-execution.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(text, encoding="utf-8")
    return report


def test_patched_incomplete_surface_is_labeled_and_validates(tmp_path: Path) -> None:
    repo, artifact = make_patched_incomplete_repo(tmp_path)
    text = build_report(repo)
    assert "incomplete operational surface; not a complete noise-surface count" in text
    assert "### 5.1 Per-function verification surface" in text
    assert "`{unverifiable: 1}`" in text
    report = write_report(repo, text)
    result = validate_fixture_with_report(artifact, report)
    assert result["outcome"] == "verified"
    assert result["problems"] == []


def test_patched_incomplete_surface_label_is_required(tmp_path: Path) -> None:
    repo, artifact = make_patched_incomplete_repo(tmp_path)
    text = build_report(repo).replace("incomplete operational surface; not a complete noise-surface count", "operational surface")
    report = write_report(repo, text)
    result = validate_fixture_with_report(artifact, report)
    assert result["outcome"] == "not_established"
    assert "report missing patched-run incomplete operational surface label" in result["problems"]


def test_canonical_bucket_rows_are_exactly_revalidated(tmp_path: Path) -> None:
    repo, artifact = install_fixture_repo(tmp_path)
    text = build_report(repo).replace(
        "| `starlette_form_vulnerable` | 1 | 1 | 0 | 0 |",
        "| `starlette_form_vulnerable` | 1 | 0 | 1 | 0 |",
    )
    report = write_report(repo, text)
    result = validate_fixture_with_report(artifact, report)
    assert result["outcome"] == "not_established"
    assert "report canonical bucket row mismatch for starlette_form_vulnerable" in result["problems"]


def test_complete_fixture_surface_is_labeled_complete(tmp_path: Path) -> None:
    repo, _ = install_fixture_repo(tmp_path)
    text = build_report(repo)
    assert "complete operational surface for the pinned machine output" in text
    assert "incomplete operational surface" not in text


def test_verification_completeness_helpers_match_runner_and_validator_exactly() -> None:
    names = [
        "function_statuses",
        "non_empty_conclusive_function_projection",
        "non_empty_conclusive_directory_projection",
        "verification_conclusive_for_miss",
    ]
    for name in names:
        dumps = []
        for module in [runner, evidence_validator, report_builder]:
            source = inspect.getsource(getattr(module, name))
            dumps.append(ast.dump(ast.parse(source).body[0], include_attributes=False))
        assert dumps[0] == dumps[1] == dumps[2], name
