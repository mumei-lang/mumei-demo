"""Integrity checks for the post-change live provenance validation pre-registration."""

from pathlib import Path

DOC = Path(__file__).resolve().parent.parent / "docs" / "analysis" / "2026-12-11-lane-c-post-change-provenance-validation-preregistration.md"


def text() -> str:
    return DOC.read_text(encoding="utf-8")


def normalized() -> str:
    return " ".join(text().split())


def test_frozen_input_pins_exact():
    doc = text()
    for pin in [
        "6ebe36c3635beb11acf69a4aceaf9dd73a084ea2",
        "71cc7316e3bdf35a07ba47cb3c701a0a32a0e512",
        "4d2757876cc7f7a6701dc7559aa8f83f20c0fcd2",
        "36efae5bb3ab53953ae92e2f77eccbd35156bb41",
        "5e8880eeaec1682f3deeba338b3c4c2b6c9cf05c",
        "8edfcf3bfa12374ab9af3c1b4664790d18cf91d0",
        "0d8c82e49eadf8a56b22de087a728f1f95daf8c3",
        "33e1f467584911b51e2a95a2705db403070424e4",
        "c5314db2d71b3e00d7de42209432017a2f68caf2",
        "c9b4d4adc080b63700c72724e2d28e41ab558106",
        "b0cd42a6d65469e655913cb3bcdac06797dd3d0c",
        "becfff7bcabd343dc3539afed9efd8711ab5917d",
    ]:
        assert pin in doc
    assert "f939d7c355d072ac2da17d4380669636275639c5" not in doc
    assert "7d6ddf4baa12aa1028daa84e2ea5b99d04ed3a7f" not in doc


def test_protocol_is_preregistered_before_execution_and_non_repeatable():
    doc = normalized()
    for phrase in [
        "before any specimen invocation runs under this protocol",
        "committed and merged first",
        "never re-run after success, and no attempt is discarded",
        "attempts are consumed whatever the failure cause",
        "any later measurement requires a new pre-registration",
        "No post hoc endpoint, specimen, retry-rule, or interpretation change is permitted",
    ]:
        assert phrase in doc


def test_capture_hardening_interpretation_is_fixed_without_overclaim():
    doc = normalized()
    for phrase in [
        "final response headers are inspected for both `x-request-id` and `request-id`",
        "not evidence of the pre-change x-only header-name mismatch",
        "remains unresolved among provider non-emission",
        "conflicting or malformed emitted values failing closed to null",
        "incomplete logical-call or wire capture",
        "never proof of provider non-emission",
    ]:
        assert phrase in doc


def test_boundaries_and_endpoints_are_fixed():
    doc = normalized()
    for phrase in [
        "not a detection, extraction-quality, correctness, semantic-equivalence",
        "not a proof that every provider interaction was captured",
        "presence does not prove complete logical-call capture, wire-level completeness, correctness, or causal attribution",
        "unresolved_provider_or_capture` rather than treating identifier absence as a proven capture defect",
        "Detection counts, fixed-variant false alarms, extraction gaps, healing outcomes, and audit finding truth are not endpoints",
        "production-acceptance evidence",
    ]:
        assert phrase in doc


def test_output_shape_and_reporting_requirements_exact():
    doc = text()
    assert "lane-c-provenance-live-post-change-2026-12-11" in doc
    assert "docs/analysis/YYYY-MM-DD-lane-c-post-change-provenance-validation.md" in doc
    assert "dedicated digest-pin section" in doc
    assert "pending_post_merge" in doc
    assert "final-response-only header capture" in doc
    assert "conflicting/malformed request-ID" in doc
    assert "alternate/raw accessors" in doc
    assert "SDK-internal retry" in doc
    assert "no header-source or" in doc
    assert "capture-subpath attribution" in doc
    assert "Raw response headers are not vendored" in text()
    assert "## Result" not in doc


def test_secret_and_local_path_literals_absent():
    raw = DOC.read_bytes()
    assert b"sk-" not in raw
    assert b"Bearer " not in raw
    assert b"OPENROUTER_API_KEY=" not in raw
    assert b"/home/ubuntu/" not in raw
