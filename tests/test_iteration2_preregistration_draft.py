"""Boundary tests for the iteration-2 pre-registration design draft.

The draft skeleton in docs/analysis is an unfrozen design artifact. These
tests pin that it can never be mistaken for a frozen plan: the freeze
validator must reject it, and the unfrozen marker must stay present. They do
not validate the design itself — that is human/orchestrator review territory.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validate_iteration2_evaluation_plan as freeze  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DRAFT_PATH = ROOT / "docs" / "analysis" / "2026-12-05-iteration2-plan-draft.UNFROZEN.json"
DESIGN_DOC = ROOT / "docs" / "analysis" / "2026-12-05-iteration2-preregistration-design.md"


def test_draft_is_not_a_frozen_plan() -> None:
    draft = json.loads(DRAFT_PATH.read_text())
    problems = freeze.validate_plan(draft)
    assert problems, "an unfrozen draft must never validate as a frozen plan"


def test_unfrozen_marker_present_and_prominent() -> None:
    draft = json.loads(DRAFT_PATH.read_text())
    assert "UNFROZEN_DRAFT" in draft
    assert "never" in draft["UNFROZEN_DRAFT"]


def test_design_doc_declares_review_pending() -> None:
    text = DESIGN_DOC.read_text()
    assert "not a frozen plan" in text
    assert "awaiting human/orchestrator review" in text


def test_witness_boundary_wording_in_draft() -> None:
    text = DRAFT_PATH.read_text()
    assert "scaffolding only" in text
    for forbidden_claim in ("correctness", "adequacy", "separation", "detection", "resolution", "semantic"):
        assert forbidden_claim in text, "boundary must enumerate every non-claim"


def test_draft_carries_no_real_digests() -> None:
    # every digest-shaped field in the draft must be a placeholder — a real
    # 64-hex digest would be indistinguishable from frozen evidence
    draft_text = DRAFT_PATH.read_text()
    import re

    real_digests = re.findall(r'"[0-9a-f]{64}"', draft_text)
    assert real_digests == [], f"draft carries real-looking digests: {real_digests}"


def reference_classify(
    *,
    solver_operational_failure: bool,
    vacuity_control_passed: bool,
    baseline_fa: bool,
    baseline_correct: bool,
    post_buggy: str,
    post_fixed: str,
) -> str:
    """Reference implementation of the documented precedence-ordered decision
    table, mirroring iteration-1 strict semantics. Test-local by design: this
    is a documentation oracle, not evaluation machinery."""
    if solver_operational_failure or not vacuity_control_passed:
        return "not_established"
    if baseline_fa and post_buggy == "refuted" and post_fixed == "proven":
        return "false_acceptance_resolution"
    if baseline_fa and post_buggy == "refuted":
        return "over_strengthening_indicator"
    if baseline_correct and (post_buggy != "refuted" or post_fixed != "proven"):
        return "regression"
    if baseline_correct:
        return "correct_behavior_retained"
    if baseline_fa:
        return "not_resolved"
    return "not_established"


def test_correct_row_buggy_refuted_fixed_refuted_is_regression_only() -> None:
    # buggy refuted + fixed refuted on a correct baseline must never read as
    # over-strengthening — the over-strengthening gate requires a
    # false-acceptance baseline, so this row is regression alone
    result = reference_classify(
        solver_operational_failure=False,
        vacuity_control_passed=True,
        baseline_fa=False,
        baseline_correct=True,
        post_buggy="refuted",
        post_fixed="refuted",
    )
    assert result == "regression"


def test_fa_row_buggy_refuted_fixed_not_proven_is_never_resolution() -> None:
    # fixed not proven covers refuted and inconclusive alike — resolution
    # requires all three conjuncts including fixed proven
    for not_proven in ("refuted", "inconclusive", "unknown", "timeout"):
        result = reference_classify(
            solver_operational_failure=False,
            vacuity_control_passed=True,
            baseline_fa=True,
            baseline_correct=False,
            post_buggy="refuted",
            post_fixed=not_proven,
        )
        assert result == "over_strengthening_indicator", not_proven
        assert result != "false_acceptance_resolution"


def test_fa_resolution_requires_all_three_conjuncts() -> None:
    result = reference_classify(
        solver_operational_failure=False,
        vacuity_control_passed=True,
        baseline_fa=True,
        baseline_correct=False,
        post_buggy="refuted",
        post_fixed="proven",
    )
    assert result == "false_acceptance_resolution"
    # vacuity failure demotes the same outcome shape to not_established
    demoted = reference_classify(
        solver_operational_failure=False,
        vacuity_control_passed=False,
        baseline_fa=True,
        baseline_correct=False,
        post_buggy="refuted",
        post_fixed="proven",
    )
    assert demoted == "not_established"


def test_decision_table_is_disjoint_across_outcome_space() -> None:
    # exhaustive smallspace check: every combination classifies exactly once
    outcomes = ("refuted", "proven", "inconclusive", "unknown")
    for baseline_fa in (True, False):
        for baseline_correct in (True, False):
            for post_buggy in outcomes:
                for post_fixed in outcomes:
                    result = reference_classify(
                        solver_operational_failure=False,
                        vacuity_control_passed=True,
                        baseline_fa=baseline_fa,
                        baseline_correct=baseline_correct,
                        post_buggy=post_buggy,
                        post_fixed=post_fixed,
                    )
                    assert result in {
                        "false_acceptance_resolution",
                        "over_strengthening_indicator",
                        "regression",
                        "correct_behavior_retained",
                        "not_resolved",
                        "not_established",
                    }


def test_requires_witness_never_binds_to_admission_vocabulary() -> None:
    # the admission retained/excluded/unknown vocabulary is reserved for
    # pinned baseline-defect-witness retention; the requires witness is not
    # a baseline defect witness and its replay verdict must never be
    # expressed in that vocabulary
    draft = json.loads(DRAFT_PATH.read_text())
    procedure = draft["vacuity_control"]["procedure"].lower()
    assert "retained" not in procedure
    assert "excluded" not in procedure
    assert "never connected to admission" in procedure or "never connected to admission diagnostics" in draft["vacuity_control"]["procedure"]


def test_draft_declares_retention_evaluator_separate_lane() -> None:
    draft_text = DRAFT_PATH.read_text().lower()
    assert "baseline defect witness retention" in draft_text
    assert "unimplemented" in draft_text
    # and the boundary must prohibit deriving admission diagnostics from
    # requires-witness evidence
    assert "never derived from the requires-witness replay verdict" in draft_text or "never derived from requires-witness evidence" in draft_text


def test_design_doc_section5_vocabulary_separation() -> None:
    import re

    text = re.sub(r"\s+", " ", DESIGN_DOC.read_text())
    assert "not a baseline defect witness" in text
    assert "reserved exclusively for pinned baseline-defect-witness retention" in text
    assert "separate lane" in text
