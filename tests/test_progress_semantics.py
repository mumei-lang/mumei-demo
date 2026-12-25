"""Live negative controls for useful progress, separate from verifier success."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "progress_semantics"
STRUCTURAL_TERMINATION_BASIS = "mumei.structural-termination/loop-free-static-dag/v1"


@dataclass(frozen=True)
class Control:
    exit_code: int
    outcome_class: str
    failure_type: str | None = None
    fixture: str | None = None
    flags: tuple[str, ...] = ()


PROGRESS_SEMANTICS_MATRIX = {
    "positive_progress": Control(0, "passed"),
    "vacuous_requires": Control(1, "contradictory_spec", "requires_unsat"),
    "vacuous_ensures": Control(1, "vacuous"),
    "unreachable_cover": Control(1, "refuted", "cover_unreachable"),
    "nonterminating_recursion": Control(1, "refuted", "termination_measure_violation"),
    "nonterminating_loop": Control(1, "vacuous", "invariant_violated"),
    "solver_resource_limit": Control(
        3,
        "resource_limit",
        "resource_limit",
        fixture="positive_progress",
        flags=("--verifier-resource-limit", "1"),
    ),
    "immediate_abort": Control(0, "passed"),
}

NOT_DISTINGUISHED_CLASSIFICATIONS = {
    "immediate_abort": {
        "classification": "not_distinguished",
        "assurance_field": "panic_abort",
        "status": "outside_model",
    },
    "runtime_resource_exhaustion": {
        "classification": "not_distinguished",
        "assurance_field": "resource_exhaustion",
        "status": "outside_model",
    },
}


@pytest.fixture(scope="module")
def mumei_bin() -> Path:
    configured = os.environ.get("MUMEI_BIN")
    if configured is not None:
        candidate = Path(configured)
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            pytest.fail("MUMEI_BIN is set but does not point to an executable file")
        return candidate.resolve()

    for build in ("debug", "release"):
        candidate = ROOT.parent / "mumei" / "target" / build / "mumei"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
    pytest.skip("mumei binary is not available")


def is_useful_progress(report: dict, assurance: dict) -> bool:
    return (
        report["exit_code"] == 0
        and report["outcome_class"] == "passed"
        and assurance["partial_correctness"]["status"] == "proven"
        and assurance["success_witness"]["status"] == "exists"
        and assurance["vacuity"]["status"] == "not_vacuous"
        and assurance["termination"]["status"] == "proven"
        and assurance["termination"]["basis"] == STRUCTURAL_TERMINATION_BASIS
        and bool(assurance["covers"])
        and all(cover["status"] == "reached" for cover in assurance["covers"])
    )


@pytest.mark.parametrize("case", PROGRESS_SEMANTICS_MATRIX)
def test_progress_semantics(case: str, mumei_bin: Path, tmp_path: Path) -> None:
    control = PROGRESS_SEMANTICS_MATRIX[case]
    source = tmp_path / f"{control.fixture or case}.mm"
    shutil.copyfile(FIXTURES / source.name, source)
    proof = tmp_path / "proof.json"
    process = subprocess.run(
        [
            str(mumei_bin),
            "verify",
            str(source),
            "--json",
            "--proof-cert",
            "--enable-vacuity-check",
            "--output",
            str(proof),
            *control.flags,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    try:
        report = json.loads(process.stdout)
    except json.JSONDecodeError as error:
        pytest.fail(
            f"mumei verify did not emit valid JSON (exit {process.returncode}): {error}\n"
            f"stderr: {process.stderr.strip()}",
            pytrace=False,
        )
    assert process.returncode == report["exit_code"] == control.exit_code, report
    assert report["outcome_class"] == control.outcome_class, report
    if control.failure_type is not None:
        assert control.failure_type in {item.get("failure_type") for item in report["diagnostics"]}, report

    certificate = json.loads(proof.read_text(encoding="utf-8"))
    atom, = certificate["atoms"]
    assurance = atom["assurance_classification"]
    for name in ("runtime_resource_exhaustion", case):
        if name in NOT_DISTINGUISHED_CLASSIFICATIONS:
            boundary = NOT_DISTINGUISHED_CLASSIFICATIONS[name]
            assert boundary["classification"] == "not_distinguished"
            assert assurance[boundary["assurance_field"]]["status"] == boundary["status"], assurance

    if case == "positive_progress":
        assert is_useful_progress(report, assurance), assurance
        return

    assert not is_useful_progress(report, assurance), assurance
    if case == "immediate_abort":
        assert assurance["success_witness"]["status"] == "exists", assurance
        assert assurance["termination"]["status"] == "not_claimed", assurance
        assert [cover["status"] for cover in assurance["covers"]] == ["reached"], assurance
        return

    assert process.returncode != 0 and report["outcome_class"] != "passed", report
    if case == "vacuous_ensures":
        assert assurance["vacuity"]["status"] == "vacuous", assurance
        assert assurance["vacuity"]["basis"] == "mutation_negative_control", assurance
    elif case == "unreachable_cover":
        assert [cover["status"] for cover in assurance["covers"]] == ["unreachable"], assurance
    elif case == "nonterminating_recursion":
        assert assurance["termination"]["status"] == "unknown", assurance
    elif case == "nonterminating_loop":
        assert report["context_reachability"] == "unreachable", report
        assert assurance["termination"]["status"] == "not_claimed", assurance
