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
