"""Integrity checks for the schema-v2 live provenance validation pre-registration."""

from pathlib import Path

DOC = Path(__file__).resolve().parent.parent / "docs" / "analysis" / "2026-12-11-lane-c-schema-v2-provenance-validation-preregistration.md"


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
        "441aea37b0058aa53a11bd94154c7cbccdaedc87",
        "694f854b820565797fc7a2ab96d541a94e2efe2f",
        "8edfcf3bfa12374ab9af3c1b4664790d18cf91d0",
        "6e61ecb623cf6e9b3d5ac3d605248d0469c12b97",
        "b75719493314da7bc2d16286a6f0560b79fa4bf1",
        "c5314db2d71b3e00d7de42209432017a2f68caf2",
        "c9b4d4adc080b63700c72724e2d28e41ab558106",
        "4bd93e39687621f74a34ffe72ec00b2a803249f3",
        "becfff7bcabd343dc3539afed9efd8711ab5917d",
    ]:
        assert pin in doc
    assert "36efae5bb3ab53953ae92e2f77eccbd35156bb41" not in doc
    assert "5e8880eeaec1682f3deeba338b3c4c2b6c9cf05c" not in doc
    assert "33e1f467584911b51e2a95a2705db403070424e4" not in doc
    assert "b0cd42a6d65469e655913cb3bcdac06797dd3d0c" not in doc


def test_schema_v2_is_mandatory_and_command_shape_exact():
    doc = normalized()
    assert "provenance capture schema is fixed to version 2 (`mumei-agent.llm-provenance/v2`)" in doc
    assert "schema v1 capture is prohibited" in doc
    assert "--llm-temperature 0 --llm-provenance --llm-provenance-schema-version 2" in doc
    assert "--no-llm-provenance` is prohibited" in doc


def test_protocol_is_preregistered_before_execution_and_non_repeatable():
    doc = normalized()
    for phrase in [
        "before any specimen invocation runs under this protocol",
        "the Lane C round directory did not already exist",
        "the scratch worktree is clean at exactly the merge commit",
        "committed and merged first",
        "never re-run after success, and no attempt is discarded",
        "attempts are consumed whatever the failure cause",
        "any later measurement requires a new pre-registration",
        "No post hoc endpoint, specimen, retry-rule, or interpretation change is permitted",
    ]:
        assert phrase in doc


def test_capture_state_endpoint_shape_is_fixed():
    doc = normalized()
    for phrase in [
        "exact counts of `request_id_capture_state` values among success events",
        "`unobserved`, `absent`, `unambiguous`, `conflict`, and `invalid`",
        "exact counts of `request_id_source` values among success events",
        "`response_header`, `sdk_fallback`, and `none`",
        "exact counts of canonical `request_id_header_names` rows among success events",
        "all_null_absent",
        "all_null_unobserved",
        "null_with_conflict_or_invalid",
        "mixed_null_states",
    ]:
        assert phrase in doc


def test_capture_state_interpretation_is_bounded_without_wire_truth_overclaim():
    doc = normalized()
    for phrase in [
        "capture-state reading is descriptive metadata about the pinned capture path",
        "never wire-truth evidence",
        "`absent` means a final response-header mapping reached the recorder",
        "`unobserved` means no final response-header mapping reached the recorder",
        "`conflict` means distinct conflicting allowlisted values were observed",
        "`invalid` means an observed allowlisted value failed the bounded validation",
        "`unambiguous` means exactly one validated allowlisted header value was captured",
        "`sdk_fallback` means the SDK-exposed fallback was used only because no final header mapping reached the recorder",
        "`request_id_header_names` records only the canonical allowlisted names",
        "provider non-emission is not proven",
        "do not prove provider emission, provider non-emission, complete wire visibility",
    ]:
        assert phrase in doc


def test_binding_and_metadata_requirements_are_exact():
    doc = normalized()
    for phrase in [
        "uses binding schema `mumei-demo.lane-c-llm-provenance-binding/v1`",
        "with capture schema `mumei-agent.llm-provenance/v2`",
        "`coverage.json.meta.llm_provenance_capture` is exactly true",
        "`coverage.json.meta.llm_provenance_capture_schema` is exactly `mumei-agent.llm-provenance/v2`",
        "positive-usage provenance lower bound",
    ]:
        assert phrase in doc


def test_general_boundaries_and_non_endpoints_are_fixed():
    doc = normalized()
    for phrase in [
        "not a detection, extraction-quality, correctness, semantic-equivalence",
        "not a proof that every provider interaction was captured",
        "operational metadata only and not correctness, defect absence",
        "temperature 0 is a fixed request parameter, not proof of deterministic provider behavior",
        "Detection counts, fixed-variant false alarms, extraction gaps, healing outcomes, and audit finding truth are not endpoints",
        "production-acceptance evidence",
    ]:
        assert phrase in doc


def test_output_shape_and_reporting_requirements_exact():
    doc = text()
    assert "lane-c-provenance-live-schema-v2-2026-12-11" in doc
    assert "docs/analysis/YYYY-MM-DD-lane-c-schema-v2-provenance-validation.md" in doc
    assert "dedicated digest-pin section" in doc
    assert "pending_post_merge" in doc
    assert "raw response headers are not vendored wholesale" in normalized()
    assert "schema-v2 capture-state/source attribution being capture-path metadata rather than wire truth" in normalized()
    assert "wholesale response headers not being vendored" in normalized()
    assert "## Result" not in doc


def test_no_execution_evidence_is_present_in_this_preregistration_change():
    evidence = DOC.parent / "evidence" / "lane-c-provenance-live-schema-v2-2026-12-11"
    assert not evidence.exists()


def test_secret_and_local_path_literals_absent():
    raw = DOC.read_bytes()
    assert b"sk-" not in raw
    assert b"Bearer " not in raw
    assert b"OPENROUTER_API_KEY=" not in raw
    assert b"/home/ubuntu/" not in raw
