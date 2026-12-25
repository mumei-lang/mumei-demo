"""Composite consumer gate controls for the external verifier pilot."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts import run_external_verifier_controls as controls

ROOT = Path(__file__).resolve().parents[1]
ETHOS_RESULT = controls.DEMO / "recorded-ethos-controls.json"
REQUIRED = os.environ.get("MUMEI_DEMO_REQUIRE_EXTERNAL_VERIFIER") == "1"
ADOPTION_REVIEW = (
    ROOT / "docs" / "analysis" / "2026-12-24-external-verifier-adoption-review.md"
)


def test_matrix_has_one_positive_case_and_a_mutation_for_every_entry():
    cases = controls.load_json(controls.MATRIX)["cases"]

    assert [case["id"] for case in cases] == list(controls.MUTATIONS)
    assert [c["id"] for c in cases if c["outcome"] == "established"] == ["valid-chain"]
    assert all(
        bool(case["failure_reasons"]) == (case["outcome"] == "not_established")
        for case in cases
    )


def test_adoption_review_pins_the_recorded_bytes():
    text = ADOPTION_REVIEW.read_text(encoding="utf-8")

    for path in (
        controls.MATRIX,
        ETHOS_RESULT,
        *sorted(controls.RECORDED.iterdir()),
    ):
        row = f"| `{path.relative_to(ROOT)}` | `{controls.sha(path.read_bytes())}` |"
        assert row in text, path.name


def test_recorded_ethos_run_agrees_with_the_matrix():
    record = controls.load_json(ETHOS_RESULT)
    cases = controls.load_json(controls.MATRIX)["cases"]

    assert record["checker"] == "caller-supplied"
    assert record["solver"] == "recorded-replay"
    assert record["checker_sha256"] in ADOPTION_REVIEW.read_text(encoding="utf-8")
    assert [item["id"] for item in record["cases"]] == [case["id"] for case in cases]
    for case, item in zip(cases, record["cases"]):
        report = item["report"]
        assert report["outcome"] == case["outcome"], case["id"]
        assert sorted(report["failure_reasons"]) == controls.expected_reasons(
            case, False
        ), case["id"]


def test_runner_exits_2_when_it_cannot_run(capsys, tmp_path):
    missing = str(tmp_path / "missing")

    assert controls.main(["--mumei-agent-python", missing]) == 2
    assert "external-verifier-controls:" in capsys.readouterr().err


def test_runner_rejects_a_checker_without_signatures():
    with pytest.raises(SystemExit):
        controls.parse_args(["--ethos-bin", "ethos"])


def test_runner_reads_repos_env_before_the_environment(monkeypatch, tmp_path):
    names = ("MUMEI_AGENT_REPO", "MUMEI_AGENT_PYTHON", "MUMEI_BIN")
    for name in names:
        monkeypatch.setenv(name, str(tmp_path / "environment" / name))
    monkeypatch.setattr(controls, "ROOT", tmp_path)
    configured = {name: tmp_path / "base" / name for name in names}
    (tmp_path / "repos.env").write_text(
        "".join(f"{name}={path}\n" for name, path in configured.items()),
        encoding="utf-8",
    )

    args = controls.parse_args([])

    assert args.mumei_agent_repo == configured["MUMEI_AGENT_REPO"]
    assert args.mumei_agent_python == configured["MUMEI_AGENT_PYTHON"]
    assert args.mumei_bin == configured["MUMEI_BIN"]
    override = tmp_path / "flag"
    assert controls.parse_args(["--mumei-bin", str(override)]).mumei_bin == override


@pytest.fixture(scope="module")
def summary():
    args = controls.parse_args([])
    missing = [
        str(path)
        for path in (
            args.mumei_bin,
            args.mumei_agent_repo / "agent" / "external_evidence_composite_gate.py",
        )
        if not path.is_file()
    ]
    if missing:
        message = f"external verifier controls need: {', '.join(missing)}"
        if REQUIRED:
            pytest.fail(message)
        pytest.skip(message)
    return controls.run_matrix(args)


@pytest.mark.parametrize("case_id", list(controls.MUTATIONS))
def test_control_matches_the_matrix(summary, case_id):
    result = next(item for item in summary["cases"] if item["id"] == case_id)

    assert result["matched"], json.dumps(result["report"], indent=2)


def test_established_chain_stays_non_promotable(summary):
    report = summary["cases"][0]["report"]

    assert report["outcome"] == "established", report["failure_reasons"]
    assert report["core_role"] == "evidence_representation_acceptance_only"
    assert {
        "proof_grade",
        "core_foreign_proof_check",
        "core_acceptance_authority",
        "cpc_calculus_soundness",
    } <= set(report["checks_not_performed"])


def test_weakened_input_case_is_caught_by_correspondence_alone(summary):
    report = next(
        item["report"]
        for item in summary["cases"]
        if item["id"] == "weakened-input-used-consistently"
    )

    assert not report["checks"]["correspondence_revalidated"]
    assert report["checks"]["core_accepted"]
    if summary["checker"] == "stand-in-replay":
        assert report["checks"]["artifact_rechecked"]
