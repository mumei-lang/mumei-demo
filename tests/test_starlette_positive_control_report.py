"""Report-generation tests for Starlette positive-control evidence."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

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
