"""phase-1 schema registry tests — inventory integrity, never enforcement."""
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_schema_registry as bsr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_registry_covers_every_scanned_schema_literal():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    scanned = bsr.scan_schemas()
    ids = {e["id"] for e in registry["entries"]}
    assert ids == set(scanned), f"registry/scanned mismatch: missing={set(scanned) - ids} extra={ids - set(scanned)}"


def test_no_duplicate_schema_strings():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    ids = [e["id"] for e in registry["entries"]]
    assert len(ids) == len(set(ids)), "duplicate schema string — the round-4 defect class"


def test_status_vocabulary_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    for e in registry["entries"]:
        assert e["status"] in {"active", "deprecated", "frozen"}, e


def test_every_layout_spec_digest_is_bound_to_current_bytes():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    mismatches = []
    for entry in registry["entries"]:
        if entry["layout_spec"] is None:
            continue
        spec_bytes = (ROOT / entry["layout_spec"]).read_bytes()
        if entry["layout_spec_sha256"] != hashlib.sha256(spec_bytes).hexdigest():
            mismatches.append(entry["id"])
    assert mismatches == []


def test_regeneration_is_byte_deterministic():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    rebuilt = bsr.build_registry()
    assert json.dumps(rebuilt, indent=1, sort_keys=True) + "\n" == (ROOT / "schemas" / "registry.json").read_text()


def test_lane_c_cache_policy_registration_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entries = {e["id"]: e for e in registry["entries"]}
    entry = entries["mumei-demo.lane-c-cache-policy/v0"]
    assert entry["layout_spec"] == "docs/schemas/lane-c-cache-policy-v0.md"
    assert entry["status"] == "active"
    assert entry["layout_spec_sha256"] == hashlib.sha256((ROOT / entry["layout_spec"]).read_bytes()).hexdigest()
    assert set(entry["owner"]) == {
        "scripts/build_schema_registry.py",
        "docs/analysis/evidence/lane-c-round5-2026-12-10/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-post-change-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11/cache-policy.json",
    }


def test_lane_c_cache_policy_layout_spec_boundary():
    text = " ".join((ROOT / "docs/schemas/lane-c-cache-policy-v0.md").read_text().split())
    for phrase in [
        "producer-generated operational metadata only",
        "not independent proof of process inheritance",
        "Two exact key sets are valid",
        "No other keys are permitted",
        "never contain API keys",
        "runtime correctness",
    ]:
        assert phrase in text


def test_lane_c_cache_policy_committed_artifacts_match_documented_shapes():
    common = {
        "schema", "recorded_at", "mumei_demo_commit", "mumei_agent_commit",
        "mumei_spec_cache_dir_present", "mumei_spec_cache_dir_empty",
        "cache_disabled_by_empty_value", "load_dotenv_override_true_absent",
        "code_to_spec_blob", "config_blob", "spec_cache_schema_version",
    }
    current = common | {"dotenv_absent_in_mumei_agent_checkout", "resolved_model_endpoint_match"}
    legacy = common | {"post_amendment_regeneration"}
    paths = [
        "docs/analysis/evidence/lane-c-round5-2026-12-10/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-post-change-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11/cache-policy.json",
    ]
    seen = set()
    variant_counts = {"current": 0, "legacy": 0}
    for rel in paths:
        data = json.loads((ROOT / rel).read_text())
        keys = set(data)
        assert keys == current or keys == legacy
        seen.add(frozenset(keys))
        variant_counts["current" if keys == current else "legacy"] += 1
        assert data["schema"] == "mumei-demo.lane-c-cache-policy/v0"
        assert type(data["spec_cache_schema_version"]) is int
        for key in ["mumei_demo_commit", "mumei_agent_commit", "code_to_spec_blob", "config_blob"]:
            assert len(data[key]) == 40 and all(c in "0123456789abcdef" for c in data[key])
        if keys == current:
            assert type(data["dotenv_absent_in_mumei_agent_checkout"]) is bool
            assert type(data["resolved_model_endpoint_match"]) is bool
        else:
            assert type(data["post_amendment_regeneration"]) is str and data["post_amendment_regeneration"]
        for key in [
            "mumei_spec_cache_dir_present", "mumei_spec_cache_dir_empty",
            "cache_disabled_by_empty_value", "load_dotenv_override_true_absent",
        ]:
            assert type(data[key]) is bool
    assert seen == {frozenset(current), frozenset(legacy)}
    assert variant_counts == {"current": 3, "legacy": 1}


# ---------- human-intake family layout spec (phase-2 tail slice 1) ----------

HUMAN_INTAKE_SCHEMAS = (
    "mumei-demo.human-intake-answer-transcript/v0",
    "mumei-demo.human-intake-attestation/v1",
    "mumei-demo.human-intake-challenge/v0",
    "mumei-demo.human-intake-capture/v0",
    "mumei-demo.human-intake-validation/v0",
    "mumei-demo.human-intake-provenance/v0",
    "mumei-demo.human-intake-attestation/v0",
    "mumei-demo.human-intake-channel-evidence/v0",
    "mumei-demo.human-intake-channel-capture-link/v0",
)
HUMAN_INTAKE_SPEC = "docs/schemas/human-intake-family-v0.md"


def _registry_entries():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    return {e["id"]: e for e in registry["entries"]}


def test_human_intake_family_entries_exactly_registered():
    entries = _registry_entries()
    digest = hashlib.sha256((ROOT / HUMAN_INTAKE_SPEC).read_bytes()).hexdigest()
    for schema_id in HUMAN_INTAKE_SCHEMAS:
        entry = entries[schema_id]
        assert entry["layout_spec"] == HUMAN_INTAKE_SPEC, schema_id
        assert entry["layout_spec_sha256"] == digest, schema_id
        assert entry["status"] == "active", schema_id


def test_no_other_entry_uses_human_intake_family_spec():
    entries = _registry_entries()
    others = [
        schema_id for schema_id, entry in entries.items()
        if entry["layout_spec"] == HUMAN_INTAKE_SPEC and schema_id not in HUMAN_INTAKE_SCHEMAS
    ]
    assert others == []
    # every human-intake schema string in the registry is covered by this slice
    uncovered = [
        schema_id for schema_id, entry in entries.items()
        if schema_id.startswith("mumei-demo.human-intake-")
        and schema_id not in HUMAN_INTAKE_SCHEMAS
        and entry["layout_spec"] is not None
    ]
    assert uncovered == []


def test_human_intake_spec_digest_drift_detection_nonvacuous():
    # the pin must fail closed on any byte drift — prove the comparison is not vacuous
    spec_bytes = (ROOT / HUMAN_INTAKE_SPEC).read_bytes()
    pin = _registry_entries()["mumei-demo.human-intake-challenge/v0"]["layout_spec_sha256"]
    assert pin == hashlib.sha256(spec_bytes).hexdigest()
    assert pin != hashlib.sha256(spec_bytes + b"x").hexdigest()
    flipped = bytes([spec_bytes[0] ^ 1]) + spec_bytes[1:]
    assert pin != hashlib.sha256(flipped).hexdigest()


def test_human_intake_spec_boundary_and_encoding_phrases():
    text = " ".join((ROOT / HUMAN_INTAKE_SPEC).read_text().split())
    for phrase in [
        "insertion key order, two-space indentation, LF line endings, one final LF",
        "never proof of humanity, independence, verdict truth, approval, correctness, adequacy, or production acceptance",
        "private",
        "write-once-or-identical",
        "mode 0600",
        "byte-identical regular-file occupant is accepted as identical without mode repair or audit",
        "not a normative change",
    ]:
        assert phrase in text, phrase


def test_human_intake_spec_covers_exact_key_sets():
    text = (ROOT / HUMAN_INTAKE_SPEC).read_text()
    # every exact key of every schema object appears in the spec
    key_sets = {
        "challenge": ("schema", "intake_session_id", "workflow", "sheet_kind", "review_stage", "reviewer_pseudonym", "cohort_binding_sha256", "challenge_nonce", "prior_stage_provenance_sha256", "issued_at_utc", "privacy_class", "boundary"),
        "capture": ("schema", "intake_session_id", "capture_index", "purpose", "channel", "raw_content_base64", "raw_content_sha256", "raw_content_byte_count", "captured_at_utc", "capture_method", "channel_actor", "challenge_nonce", "mediation", "privacy_class", "boundary"),
        "validation": ("schema", "intake_session_id", "validation_index", "subject_kind", "subject_sha256", "validator_name", "validator_script_sha256", "validator_report_sha256", "outcome", "problems", "validated_at_utc", "privacy_class", "boundary"),
        "provenance": ("schema", "intake_session_id", "workflow", "sheet_kind", "review_stage", "reviewer_pseudonym", "cohort_binding_sha256", "challenge_artifact_sha256", "answer_capture_artifact_sha256s", "selected_answer_capture_sha256", "canonical_sheet_sha256", "canonical_sheet_byte_count", "validation_artifact_sha256s", "attestation_capture_artifact_sha256", "terminal_state", "terminal_at_utc", "terminal_reason", "privacy_class", "boundary"),
        "attestation": ("schema", "reviewer_pseudonym", "challenge_nonce", "canonical_sheet_sha256", "declaration", "completion_declaration"),
        "channel_evidence": ("schema", "intake_session_id", "channel_evidence_index", "purpose", "channel", "capture_method", "challenge_nonce", "content_base64", "content_sha256", "content_byte_count", "acquired_at_utc", "source", "channel_actor", "mediation", "transport_transcript", "privacy_class", "boundary"),
        "channel_capture_link": ("schema", "intake_session_id", "link_index", "channel_evidence_sha256", "capture_artifact_sha256", "purpose", "channel", "content_sha256", "content_byte_count", "linked_at_utc", "privacy_class", "boundary"),
    }
    for label, keys in key_sets.items():
        for key in keys:
            assert f"`{key}`" in text, f"{label}.{key} undocumented"


def test_human_intake_spec_matches_validator_key_enforcement():
    """Nonvacuous documentation accuracy: validators must accept objects with
    exactly the documented keys and reject both missing documented keys and
    undocumented extra keys."""
    import human_intake as hi  # noqa: E402
    import human_intake_channel as hic  # noqa: E402

    valid_objects = {
        hi.CHALLENGE_SCHEMA: {
            "schema": hi.CHALLENGE_SCHEMA, "intake_session_id": "ab" * 16, "workflow": "t7c2",
            "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage", "reviewer_pseudonym": "reviewer-hana",
            "cohort_binding_sha256": "cd" * 32, "challenge_nonce": "ef" * 16,
            "prior_stage_provenance_sha256": None, "issued_at_utc": "2026-01-01T00:00:00Z",
            "privacy_class": "private", "boundary": hi.BOUNDARY,
        },
        hi.CAPTURE_SCHEMA: {
            "schema": hi.CAPTURE_SCHEMA, "intake_session_id": "ab" * 16, "capture_index": 1,
            "purpose": "judgment-answer", "channel": "manual-terminal", "raw_content_base64": "aGk=",
            "raw_content_sha256": "cd" * 32, "raw_content_byte_count": 2, "captured_at_utc": "2026-01-01T00:00:00Z",
            "capture_method": "direct-entry",
            "channel_actor": {"claimed_reviewer_pseudonym": "reviewer-hana", "platform_actor": None, "evidence_strength": "direct-human-terminal", "notes": ""},
            "challenge_nonce": "ef" * 16,
            "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
            "privacy_class": "private", "boundary": hi.BOUNDARY,
        },
        hi.VALIDATION_SCHEMA: {
            "schema": hi.VALIDATION_SCHEMA, "intake_session_id": "ab" * 16, "validation_index": 1,
            "subject_kind": "canonical-sheet", "subject_sha256": "cd" * 32, "validator_name": "strict-json",
            "validator_script_sha256": None, "validator_report_sha256": "cd" * 32,
            "outcome": "valid", "problems": [], "validated_at_utc": "2026-01-01T00:00:00Z",
            "privacy_class": "private", "boundary": hi.BOUNDARY,
        },
        hi.PROVENANCE_SCHEMA: {
            "schema": hi.PROVENANCE_SCHEMA, "intake_session_id": "ab" * 16, "workflow": "t7c2",
            "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage", "reviewer_pseudonym": "reviewer-hana",
            "cohort_binding_sha256": "cd" * 32, "challenge_artifact_sha256": "cd" * 32,
            "answer_capture_artifact_sha256s": ["cd" * 32], "selected_answer_capture_sha256": "cd" * 32,
            "canonical_sheet_sha256": "cd" * 32, "canonical_sheet_byte_count": 10,
            "validation_artifact_sha256s": ["cd" * 32], "attestation_capture_artifact_sha256": "cd" * 32,
            "terminal_state": "sealed", "terminal_at_utc": "2026-01-01T00:00:00Z", "terminal_reason": "",
            "privacy_class": "private", "boundary": hi.BOUNDARY,
        },
        hi.ATTESTATION_SCHEMA: {
            "schema": hi.ATTESTATION_SCHEMA, "reviewer_pseudonym": "reviewer-hana", "challenge_nonce": "ef" * 16,
            "canonical_sheet_sha256": "cd" * 32, "declaration": hi.ATTESTATION_DECLARATION, "completion_declaration": True,
        },
    }
    import base64 as _b64
    import hashlib as _hl
    raw = _b64.b64decode("aGk=")
    valid_objects[hi.CAPTURE_SCHEMA]["raw_content_sha256"] = _hl.sha256(raw).hexdigest()

    validators = {
        hi.CHALLENGE_SCHEMA: hi.validate_challenge,
        hi.CAPTURE_SCHEMA: hi.validate_capture,
        hi.VALIDATION_SCHEMA: hi.validate_validation,
        hi.PROVENANCE_SCHEMA: hi.validate_provenance,
        hi.ATTESTATION_SCHEMA: hi.validate_attestation_object,
    }
    import copy
    for schema_id, obj in valid_objects.items():
        validate = validators[schema_id]
        problems = validate(copy.deepcopy(obj))
        assert problems == [], f"{schema_id} valid object rejected: {problems}"
        for key in obj:
            mutated = copy.deepcopy(obj)
            del mutated[key]
            assert validate(mutated), f"{schema_id}: dropping documented key {key} accepted"
        mutated = copy.deepcopy(obj)
        mutated["undocumented_extra"] = 1
        assert validate(mutated), f"{schema_id}: undocumented extra key accepted"


def test_channel_schema_spec_matches_validator_key_enforcement():
    import copy
    import human_intake_channel as hic  # noqa: E402
    import human_intake as hi  # noqa: E402
    import base64 as _b64
    import hashlib as _hl

    content = _b64.b64decode("aGk=")
    content_b64 = "aGk="
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA, "intake_session_id": "ab" * 16, "channel_evidence_index": 1,
        "purpose": "judgment-answer", "channel": "manual-terminal", "capture_method": "direct-entry",
        "challenge_nonce": "ef" * 16, "content_base64": content_b64,
        "content_sha256": _hl.sha256(content).hexdigest(), "content_byte_count": len(content),
        "acquired_at_utc": "2026-01-01T00:00:00Z",
        "source": {"retrieval_method": "operator-file", "channel_locator": "", "platform_object_id": None},
        "channel_actor": {"claimed_reviewer_pseudonym": "reviewer-hana", "platform_actor": None, "evidence_strength": "direct-human-terminal", "notes": ""},
        "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
        "transport_transcript": {"transcript_base64": None, "transcript_sha256": None, "transcript_byte_count": None, "extraction_rule": "operator-verbatim"},
        "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
    }
    link = {
        "schema": hic.CHANNEL_CAPTURE_LINK_SCHEMA, "intake_session_id": "ab" * 16, "link_index": 1,
        "channel_evidence_sha256": "cd" * 32, "capture_artifact_sha256": "cd" * 32,
        "purpose": "judgment-answer", "channel": "manual-terminal", "content_sha256": "cd" * 32,
        "content_byte_count": 2, "linked_at_utc": "2026-01-01T00:00:00Z",
        "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
    }
    for obj, validate in ((evidence, hic.validate_channel_evidence), (link, hic.validate_channel_link)):
        problems = validate(copy.deepcopy(obj))
        assert problems == [], f"{obj['schema']} valid object rejected: {problems}"
        for key in obj:
            mutated = copy.deepcopy(obj)
            del mutated[key]
            assert validate(mutated), f"{obj['schema']}: dropping documented key {key} accepted"
        mutated = copy.deepcopy(obj)
        mutated["undocumented_extra"] = 1
        assert validate(mutated), f"{obj['schema']}: undocumented extra key accepted"


def test_human_intake_spec_documents_exact_enum_vocabulary():
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "scripts"))
    import human_intake as hi  # noqa: E402
    import human_intake_channel as hic  # noqa: E402
    text = " ".join((ROOT / HUMAN_INTAKE_SPEC).read_text().split())
    vocabularies = [
        hi.WORKFLOWS, hi.SHEET_KINDS, hi.REVIEW_STAGES, hi.CHANNELS, hi.CAPTURE_METHODS,
        hi.EVIDENCE_STRENGTHS, hi.MEDIATOR_TYPES, hi.TERMINAL_STATES,
        hic.RETRIEVAL_METHODS, hic.EXTRACTION_RULES,
        ("judgment-answer", "attestation"), ("valid", "invalid", "not_established"),
    ]
    for vocab in vocabularies:
        for token in vocab:
            assert f"`{token}`" in text, f"enum token {token} undocumented"
    # exact verbatim strings pinned
    assert hi.BOUNDARY in (ROOT / HUMAN_INTAKE_SPEC).read_text()
    assert hic.CHANNEL_BOUNDARY in (ROOT / HUMAN_INTAKE_SPEC).read_text()
    assert hi.ATTESTATION_DECLARATION in (ROOT / HUMAN_INTAKE_SPEC).read_text()


def test_human_intake_spec_canonical_encoding_is_producer_write_not_validation_enforcement():
    """Pin the exact current boundary: strict artifact validation does not
    require canonical byte encoding, and attestation has no privacy/boundary."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import human_intake as hi  # noqa: E402

    challenge = {
        "schema": hi.CHALLENGE_SCHEMA, "intake_session_id": "ab" * 16, "workflow": "t7c2",
        "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage", "reviewer_pseudonym": "reviewer-hana",
        "cohort_binding_sha256": "cd" * 32, "challenge_nonce": "ef" * 16,
        "prior_stage_provenance_sha256": None, "issued_at_utc": "2026-01-01T00:00:00Z",
        "privacy_class": "private", "boundary": hi.BOUNDARY,
    }
    compact = json.dumps(challenge, separators=(",", ":"), ensure_ascii=False).encode()
    assert compact != hi.canonical_bytes(challenge)
    assert hi.validate_artifact_bytes(compact)[1] == []

    attestation = {
        "schema": hi.ATTESTATION_SCHEMA, "reviewer_pseudonym": "reviewer-hana", "challenge_nonce": "ef" * 16,
        "canonical_sheet_sha256": "cd" * 32, "declaration": hi.ATTESTATION_DECLARATION, "completion_declaration": True,
    }
    assert "privacy_class" not in attestation
    assert "boundary" not in attestation
    assert hi.validate_attestation_object(attestation) == []

    text = " ".join((ROOT / HUMAN_INTAKE_SPEC).read_text().split())
    assert "not a validation acceptance requirement" in text
    assert "compact or differently formatted strict-JSON artifact bytes can validate with zero problems" in text
    assert "The attestation object has no `privacy_class` key" in text
    assert "the attestation object has no `boundary` key" in text


def test_channel_github_transport_strictness_and_tie_rules_are_behaviorally_pinned():
    import base64 as _b64
    import copy
    import hashlib as _hl
    import human_intake_channel as hic  # noqa: E402

    def b64(data):
        return _b64.b64encode(data).decode("ascii")

    def evidence_for(transcript, *, object_id="7", locator="https://example.test/comment/7", actor="octo-user"):
        content = b"hi"
        return {
            "schema": hic.CHANNEL_EVIDENCE_SCHEMA, "intake_session_id": "ab" * 16, "channel_evidence_index": 1,
            "purpose": "judgment-answer", "channel": "github-issue-comment", "capture_method": "platform-export",
            "challenge_nonce": "ef" * 16, "content_base64": b64(content),
            "content_sha256": _hl.sha256(content).hexdigest(), "content_byte_count": len(content),
            "acquired_at_utc": "2026-01-01T00:00:01Z",
            "source": {"retrieval_method": "github-api", "channel_locator": locator, "platform_object_id": object_id},
            "channel_actor": {"claimed_reviewer_pseudonym": "reviewer-hana", "platform_actor": actor, "evidence_strength": "platform-account-observed", "notes": ""},
            "mediation": {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""},
            "transport_transcript": {
                "transcript_base64": b64(transcript),
                "transcript_sha256": _hl.sha256(transcript).hexdigest(),
                "transcript_byte_count": len(transcript),
                "extraction_rule": "github-comment-body-json-string-v0",
            },
            "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
        }

    base_transport = {"body": "hi", "id": 7, "html_url": "https://example.test/comment/7", "user": {"login": "octo-user"}}
    _MISSING = object()

    def transcript_with(**overrides):
        value = dict(base_transport)
        for key, item in overrides.items():
            if item is _MISSING:
                value.pop(key, None)
            else:
                value[key] = item
        return json.dumps(value, separators=(",", ":")).encode()

    transcript = transcript_with()
    assert hic.validate_channel_evidence(evidence_for(transcript)) == []
    assert hic.validate_channel_evidence(evidence_for(transcript, locator="")) == []
    assert hic.validate_channel_evidence(evidence_for(transcript, actor=None)) == []
    accepted_optional_tie_absences = {
        "missing html_url": transcript_with(html_url=_MISSING),
        "non-string html_url": transcript_with(html_url=7),
        "missing user": transcript_with(user=_MISSING),
        "non-object user": transcript_with(user="octo-user"),
        "non-string login": transcript_with(user={"login": 7}),
    }
    for label, item in accepted_optional_tie_absences.items():
        assert hic.validate_channel_evidence(evidence_for(item)) == [], label

    rejections = {
        "null object id": evidence_for(transcript, object_id=None),
        "mismatched object id": evidence_for(transcript, object_id="8"),
        "mismatched html locator": evidence_for(transcript, locator="https://example.test/other"),
        "mismatched user login": evidence_for(transcript, actor="other-user"),
        "duplicate transport key": evidence_for(b'{"body":"hi","body":"hi","id":7}'),
        "non-finite transport constant": evidence_for(b'{"body":"hi","id":7,"x":NaN}'),
        "overflowing transport float": evidence_for(b'{"body":"hi","id":7,"x":1e999}'),
        "lone surrogate body": evidence_for(b'{"body":"\\ud800","id":7}'),
        "malformed utf8 transcript": evidence_for(b"\xff"),
        "malformed json transcript": evidence_for(b"{"),
        "missing transcript id": evidence_for(transcript_with(id=_MISSING)),
        "boolean transcript id": evidence_for(transcript_with(id=True)),
        "zero transcript id": evidence_for(transcript_with(id=0)),
        "overflow transcript id": evidence_for(transcript_with(id=9223372036854775808)),
        "missing transcript body": evidence_for(transcript_with(body=_MISSING)),
        "non-string transcript body": evidence_for(transcript_with(body=None)),
    }
    expected_problem = {
        "null object id": "github transcript id mismatch",
        "mismatched object id": "github transcript id mismatch",
        "mismatched html locator": "github transcript html_url mismatch",
        "mismatched user login": "github transcript user.login mismatch",
    }
    for label, obj in rejections.items():
        problems = hic.validate_channel_evidence(copy.deepcopy(obj))
        assert problems, label
        expected = expected_problem.get(label, "github extraction transcript invalid")
        assert any(expected in problem for problem in problems), (label, problems)

    text = " ".join((ROOT / HUMAN_INTAKE_SPEC).read_text().split())
    for phrase in [
        "duplicate object keys, non-finite constants, and overflowing float literals reject the extraction",
        "unpaired/lone surrogate escape",
        "null and mismatched source object ids both reject",
        "A missing or non-string `html_url` carries no locator consistency requirement",
        "missing/non-string login or a null actor platform string carries no login consistency requirement",
    ]:
        assert phrase in text, phrase


def test_channel_link_cross_artifact_actor_mediation_metadata_and_time_ordering_are_behaviorally_pinned():
    import base64 as _b64
    import copy
    import hashlib as _hl
    import human_intake as hi  # noqa: E402
    import human_intake_channel as hic  # noqa: E402

    challenge = {
        "schema": hi.CHALLENGE_SCHEMA, "intake_session_id": "ab" * 16, "workflow": "t7c2",
        "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage", "reviewer_pseudonym": "reviewer-hana",
        "cohort_binding_sha256": "cd" * 32, "challenge_nonce": "ef" * 16,
        "prior_stage_provenance_sha256": None, "issued_at_utc": "2026-01-01T00:00:00Z",
        "privacy_class": "private", "boundary": hi.BOUNDARY,
    }
    content = b"sheet bytes"
    content_b64 = _b64.b64encode(content).decode("ascii")
    actor = {"claimed_reviewer_pseudonym": "reviewer-hana", "platform_actor": None, "evidence_strength": "direct-human-terminal", "notes": ""}
    mediation = {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""}
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA, "intake_session_id": "ab" * 16, "channel_evidence_index": 1,
        "purpose": "judgment-answer", "channel": "manual-terminal", "capture_method": "direct-entry",
        "challenge_nonce": "ef" * 16, "content_base64": content_b64,
        "content_sha256": _hl.sha256(content).hexdigest(), "content_byte_count": len(content),
        "acquired_at_utc": "2026-01-01T00:00:01Z",
        "source": {"retrieval_method": "operator-file", "channel_locator": "", "platform_object_id": None},
        "channel_actor": copy.deepcopy(actor), "mediation": copy.deepcopy(mediation),
        "transport_transcript": {"transcript_base64": None, "transcript_sha256": None, "transcript_byte_count": None, "extraction_rule": "operator-verbatim"},
        "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
    }
    capture = {
        "schema": hi.CAPTURE_SCHEMA, "intake_session_id": "ab" * 16, "capture_index": 1,
        "purpose": "judgment-answer", "channel": "manual-terminal", "raw_content_base64": content_b64,
        "raw_content_sha256": _hl.sha256(content).hexdigest(), "raw_content_byte_count": len(content),
        "captured_at_utc": "2026-01-01T00:00:02Z", "capture_method": "direct-entry",
        "channel_actor": copy.deepcopy(actor), "challenge_nonce": "ef" * 16,
        "mediation": copy.deepcopy(mediation), "privacy_class": "private", "boundary": hi.BOUNDARY,
    }
    link = {
        "schema": hic.CHANNEL_CAPTURE_LINK_SCHEMA, "intake_session_id": "ab" * 16, "link_index": 1,
        "channel_evidence_sha256": "aa" * 32, "capture_artifact_sha256": "bb" * 32,
        "purpose": "judgment-answer", "channel": "manual-terminal",
        "content_sha256": evidence["content_sha256"], "content_byte_count": len(content),
        "linked_at_utc": "2026-01-01T00:00:03Z", "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
    }
    ev_entry = {"obj": evidence, "sha256": "aa" * 32}
    cap_entry = {"obj": capture, "sha256": "bb" * 32}
    assert hic.validate_link_pair(challenge, ev_entry, cap_entry, copy.deepcopy(link)) == []

    def mutated_capture(mutate):
        mutated = copy.deepcopy(capture)
        mutate(mutated)
        return {"obj": mutated, "sha256": "bb" * 32}

    def capture_with_content(data):
        mutated = copy.deepcopy(capture)
        mutated["raw_content_base64"] = _b64.b64encode(data).decode("ascii")
        mutated["raw_content_sha256"] = _hl.sha256(data).hexdigest()
        mutated["raw_content_byte_count"] = len(data)
        return {"obj": mutated, "sha256": "bb" * 32}

    rejections = {
        "actor mismatch": (mutated_capture(lambda obj: obj["channel_actor"].__setitem__("notes", "different")), link),
        "mediation mismatch": (mutated_capture(lambda obj: obj["mediation"].__setitem__("mediation_description", "different")), link),
        "capture method mismatch": (mutated_capture(lambda obj: obj.__setitem__("capture_method", "copy-paste-human")), link),
        "content mismatch": (capture_with_content(b"different bytes"), link),
        "capture/evidence purpose mismatch": (mutated_capture(lambda obj: obj.__setitem__("purpose", "attestation")), link),
        "link/evidence purpose mismatch": (cap_entry, {**link, "purpose": "attestation"}),
        "link before capture": (cap_entry, {**link, "linked_at_utc": "2026-01-01T00:00:01Z"}),
    }
    for label, (capture_entry, link_obj) in rejections.items():
        problems = hic.validate_link_pair(challenge, ev_entry, capture_entry, copy.deepcopy(link_obj))
        assert problems, label
        expected = (
            "link/evidence mismatch on purpose" if label == "link/evidence purpose mismatch"
            else "capture captured_at_utc is after link linked_at_utc" if label == "link before capture"
            else "capture/evidence exact binding mismatch"
        )
        assert any(expected in problem for problem in problems), (label, problems)

    late_evidence = copy.deepcopy(evidence)
    late_evidence["acquired_at_utc"] = "2026-01-01T00:00:04Z"
    late_evidence_problems = hic.validate_link_pair(
        challenge,
        {"obj": late_evidence, "sha256": "aa" * 32},
        cap_entry,
        copy.deepcopy(link),
    )
    assert any("evidence acquired_at_utc is after capture captured_at_utc" in problem for problem in late_evidence_problems)

    text = " ".join((ROOT / HUMAN_INTAKE_SPEC).read_text().split())
    for phrase in [
        "not digest-only metadata",
        "complete `channel_actor` object, and complete `mediation` object",
        "timestamp ordering is `acquired_at_utc <= captured_at_utc <= linked_at_utc`",
        "capture time not before challenge issuance",
    ]:
        assert phrase in text, phrase


def test_channel_scan_capture_absent_contamination_is_unconditional_and_behaviorally_pinned(tmp_path):
    """Pin the exact scan closure rule: capture-absent contamination is
    unconditional, so scanning a fully valid evidence/capture/link triple
    without capture entries is contamination, while supplying the capture
    entries scans clean."""
    import base64 as _b64
    import copy
    import hashlib as _hl
    import human_intake as hi  # noqa: E402
    import human_intake_channel as hic  # noqa: E402

    content = b"sheet bytes"
    content_b64 = _b64.b64encode(content).decode("ascii")
    actor = {"claimed_reviewer_pseudonym": "reviewer-hana", "platform_actor": None, "evidence_strength": "direct-human-terminal", "notes": ""}
    mediation = {"mediated": False, "mediator_type": "none", "mediator_identity": "", "mediation_description": ""}
    challenge = {
        "schema": hi.CHALLENGE_SCHEMA, "intake_session_id": "ab" * 16, "workflow": "t7c2",
        "sheet_kind": "reviewer-verdicts", "review_stage": "single-stage", "reviewer_pseudonym": "reviewer-hana",
        "cohort_binding_sha256": "cd" * 32, "challenge_nonce": "ef" * 16,
        "prior_stage_provenance_sha256": None, "issued_at_utc": "2026-01-01T00:00:00Z",
        "privacy_class": "private", "boundary": hi.BOUNDARY,
    }
    evidence = {
        "schema": hic.CHANNEL_EVIDENCE_SCHEMA, "intake_session_id": "ab" * 16, "channel_evidence_index": 1,
        "purpose": "judgment-answer", "channel": "manual-terminal", "capture_method": "direct-entry",
        "challenge_nonce": "ef" * 16, "content_base64": content_b64,
        "content_sha256": _hl.sha256(content).hexdigest(), "content_byte_count": len(content),
        "acquired_at_utc": "2026-01-01T00:00:01Z",
        "source": {"retrieval_method": "operator-file", "channel_locator": "", "platform_object_id": None},
        "channel_actor": copy.deepcopy(actor), "mediation": copy.deepcopy(mediation),
        "transport_transcript": {"transcript_base64": None, "transcript_sha256": None, "transcript_byte_count": None, "extraction_rule": "operator-verbatim"},
        "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
    }
    capture = {
        "schema": hi.CAPTURE_SCHEMA, "intake_session_id": "ab" * 16, "capture_index": 1,
        "purpose": "judgment-answer", "channel": "manual-terminal", "raw_content_base64": content_b64,
        "raw_content_sha256": _hl.sha256(content).hexdigest(), "raw_content_byte_count": len(content),
        "captured_at_utc": "2026-01-01T00:00:02Z", "capture_method": "direct-entry",
        "channel_actor": copy.deepcopy(actor), "challenge_nonce": "ef" * 16,
        "mediation": copy.deepcopy(mediation), "privacy_class": "private", "boundary": hi.BOUNDARY,
    }
    evidence_bytes = hi.canonical_bytes(evidence)
    capture_bytes = hi.canonical_bytes(capture)
    link = {
        "schema": hic.CHANNEL_CAPTURE_LINK_SCHEMA, "intake_session_id": "ab" * 16, "link_index": 1,
        "channel_evidence_sha256": _hl.sha256(evidence_bytes).hexdigest(),
        "capture_artifact_sha256": _hl.sha256(capture_bytes).hexdigest(),
        "purpose": "judgment-answer", "channel": "manual-terminal",
        "content_sha256": evidence["content_sha256"], "content_byte_count": len(content),
        "linked_at_utc": "2026-01-01T00:00:03Z", "privacy_class": "private", "boundary": hic.CHANNEL_BOUNDARY,
    }
    (tmp_path / "challenge.json").write_bytes(hi.canonical_bytes(challenge))
    (tmp_path / "channel-evidence-000001.json").write_bytes(evidence_bytes)
    (tmp_path / "capture-000001.json").write_bytes(capture_bytes)
    (tmp_path / "channel-capture-link-000001.json").write_bytes(hi.canonical_bytes(link))

    scan_without = hic.scan_channel_artifacts(tmp_path, challenge=challenge)
    assert any("referenced capture artifact absent or invalid" in problem for problem in scan_without["problems"]), scan_without["problems"]

    capture_entry = {"obj": capture, "sha256": _hl.sha256(capture_bytes).hexdigest(), "problems": []}
    scan_with = hic.scan_channel_artifacts(tmp_path, challenge=challenge, captures=[capture_entry])
    assert scan_with["problems"] == [], scan_with["problems"]

    text = " ".join((ROOT / HUMAN_INTAKE_SPEC).read_text().split())
    assert "this check is unconditional, so when the scan is run without capture entries every valid link is contamination" in text


# ---------- T7 C2 blinded-review family layout spec (phase-2 tail) ----------

T7C2_FAMILY_SCHEMAS = (
    "mumei-demo.t7c2-answer-key/v0",
    "mumei-demo.t7c2-blinded-packet/v0",
    "mumei-demo.t7c2-packets-manifest/v0",
    "mumei-demo.t7c2-reviewer-verdicts/v0",
    "mumei-demo.t7c2-score-report/v0",
)
T7C2_FAMILY_SPEC = "docs/schemas/t7c2-family-v0.md"


def _t7c2_modules():
    import package_blinded_reviewer_distribution as pkg  # noqa: E402
    import t7c2_blinded_packets as t7  # noqa: E402

    return t7, pkg


def _t7c2_z3_backed_cohort():
    import dataclasses

    t7, _pkg = _t7c2_modules()
    out = []
    for case in t7.DEFAULT_COHORT:
        relation = "weakening" if case.strength_relation == "vacuous" else case.strength_relation
        vacuous = case.strength_relation == "vacuous"
        out.append(
            dataclasses.replace(
                case,
                strength_relation=relation,
                z3_strength_report={
                    "solver_engine": "z3",
                    "z3_version": "5.4.1-test",
                    "comparison_schema": "mumei-agent.spec-strength/v1",
                    "relation": relation,
                    "weakening_detected": relation in ("weakening", "incomparable"),
                    "vacuity_detected": vacuous,
                    "before_requires_satisfiable": True,
                    "after_requires_satisfiable": not vacuous,
                    "contract_satisfiable": not vacuous,
                    "before_spec_sha256": hashlib.sha256(case.before_contract.encode()).hexdigest(),
                    "after_spec_sha256": hashlib.sha256(case.after_contract.encode()).hexdigest(),
                    "raw_report_sha256": hashlib.sha256((case.case_key + ":raw").encode()).hexdigest(),
                    "reasons": ["unit-test Z3-shaped fixture"],
                    "checks": {
                        "after_requires_satisfiable": not vacuous,
                        "after_contract_satisfiable": not vacuous,
                        "after_contract_realizable": not vacuous,
                        "before_requires_satisfiable": True,
                        "before_ensures_tautological": False,
                        "after_ensures_tautological": False,
                        "req_before_implies_after": False,
                        "req_after_implies_before": True,
                        "ens_after_implies_before_on_after_req": True,
                        "ens_before_implies_after_on_after_req": True,
                    },
                    "interpretation_ceiling": "unit-test fixture",
                },
            )
        )
    return tuple(out)


def _t7c2_valid_score_inputs():
    t7, _pkg = _t7c2_modules()
    manifest, _packets, answer_key, _template = t7.build_blinded_bundle(
        cohort=_t7c2_z3_backed_cohort(),
        rehearsal_only=False,
    )
    sheet = {
        "schema": t7.SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": entry["packet_id"],
                "verdict": entry["expected_verdict"],
                "duration_seconds": 20.0,
                "rationale": "Checked the contract transition.",
            }
            for entry in answer_key["entries"]
        ],
    }
    return manifest, answer_key, sheet


def _write_t7c2_valid_bundle(tmp_path):
    t7, _pkg = _t7c2_modules()
    out_dir = tmp_path / "bundle"
    key_path = tmp_path / "private" / "answer_key.json"
    t7.write_blinded_bundle(
        out_dir,
        answer_key_path=key_path,
        cohort=_t7c2_z3_backed_cohort(),
        salt="0" * 32,
        rehearsal_only=False,
        cohort_sha256="1" * 64,
    )
    return out_dir, key_path


def _rewrite_json(path, mutate):
    obj = json.loads(path.read_text(encoding="utf-8"))
    mutate(obj)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return obj


def test_t7c2_family_registry_binding_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entries = {entry["id"]: entry for entry in registry["entries"]}
    expected_sha = hashlib.sha256((ROOT / T7C2_FAMILY_SPEC).read_bytes()).hexdigest()
    for schema_id in T7C2_FAMILY_SCHEMAS:
        entry = entries[schema_id]
        assert entry["layout_spec"] == T7C2_FAMILY_SPEC
        assert entry["layout_spec_sha256"] == expected_sha
        assert entry["registered_at_commit"] == "f4ac170c5a71ef73551928f6a4caf2e8c79c8ac5"
        assert entry["owner"] == ["scripts/t7c2_blinded_packets.py"]
        assert entry["status"] == "active"


def test_t7c2_family_spec_documents_schemas_enums_and_validation_surface_split():
    text = (ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8")
    compact = " ".join(text.split())
    for schema_id in T7C2_FAMILY_SCHEMAS:
        assert schema_id in text
    for token in (
        "approve_spec_change", "reject_spec_change", "fix_implementation", "needs_more_context",
        "builtin_rehearsal_fixture", "external_cohort_file",
        "z3_compare_spec_strength", "rehearsal_handwritten",
        "monotone_strengthening", "domain_narrowing_with_guard", "equivalent", "weakening", "incomparable",
        "missing_assumption", "implementation_bug",
        "measured", "not-measurable",
    ):
        assert f"`{token}`" in text
    for phrase in (
        "does **not** enforce exact object key sets",
        "does not read packet files",
        "no standalone validator",
        "None of the five schemas has a timestamp field",
        "not a validation acceptance requirement",
        "does not require I1 provenance at all",
        "`provenance_binding` — object with exactly the keys `mode`,",
        "in default mode the scorer does not verify I1 provenance",
        "writes no report at all (no write-then-delete)",
        "write-once-or-identical",
        "never scored human approval",
        "not proof that the reviewer was human",
        "The current scorer requires at least one valid sheet, not two or more",
    ):
        assert phrase in compact


def test_t7c2_packager_accepts_valid_production_bundle(tmp_path):
    _t7, pkg = _t7c2_modules()
    out_dir, key_path = _write_t7c2_valid_bundle(tmp_path)
    distribution = pkg.discover_t7c2(out_dir, key_path, 1_000_000, False)
    assert distribution.workflow == "t7c2"
    assert distribution.details["packet_count"] == len(distribution.artifacts) - 1
    assert distribution.details["rehearsal_only"] is False
    assert distribution.details["z3_strength_reports_verified"] is True


def test_t7c2_packager_private_substring_scan_exact_threshold(tmp_path):
    import pytest

    _t7, pkg = _t7c2_modules()

    def mutate_packet_text(out_dir, needle):
        manifest_path = out_dir / "packets_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entry = manifest["packets"][0]
        packet_path = out_dir / entry["file"]
        packet = json.loads(packet_path.read_text(encoding="utf-8"))
        packet["source_snippet"] = f"prefix {needle} suffix"
        packet_bytes = (json.dumps(packet, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
        packet_path.write_bytes(packet_bytes)
        entry["sha256"] = hashlib.sha256(packet_bytes).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    out_dir, key_path = _write_t7c2_valid_bundle(tmp_path / "long-private")
    answer_key = json.loads(key_path.read_text(encoding="utf-8"))
    long_case_key = answer_key["entries"][0]["case_key"]
    assert len(long_case_key) >= 8
    mutate_packet_text(out_dir, long_case_key)
    with pytest.raises(pkg.PackagingError, match="private case_key"):
        pkg.discover_t7c2(out_dir, key_path, 1_000_000, False)

    out_dir, key_path = _write_t7c2_valid_bundle(tmp_path / "short-private")
    answer_key = json.loads(key_path.read_text(encoding="utf-8"))
    short_case_key = answer_key["entries"][0]["case_key"][:7]
    answer_key["entries"][0]["case_key"] = short_case_key
    answer_bytes = (json.dumps(answer_key, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    key_path.write_bytes(answer_bytes)
    manifest_path = out_dir / "packets_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["answer_key_sha256"] = hashlib.sha256(answer_bytes).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    mutate_packet_text(out_dir, short_case_key)
    distribution = pkg.discover_t7c2(out_dir, key_path, 1_000_000, False)
    assert distribution.workflow == "t7c2"


def test_t7c2_packager_rejects_missing_and_undocumented_closed_schema_keys(tmp_path):
    import pytest

    _t7, pkg = _t7c2_modules()

    def assert_mutation_rejected(label, mutate, needle):
        case_dir = tmp_path / label
        out_dir, key_path = _write_t7c2_valid_bundle(case_dir)
        mutate(out_dir, key_path)
        with pytest.raises(pkg.PackagingError, match=needle):
            pkg.discover_t7c2(out_dir, key_path, 1_000_000, False)

    assert_mutation_rejected(
        "manifest-missing",
        lambda out, key: _rewrite_json(out / "packets_manifest.json", lambda obj: obj.pop("status_note")),
        "missing required keys",
    )
    assert_mutation_rejected(
        "manifest-extra",
        lambda out, key: _rewrite_json(out / "packets_manifest.json", lambda obj: obj.__setitem__("timestamp", "2026-01-01T00:00:00Z")),
        "unexpected keys",
    )
    assert_mutation_rejected(
        "answer-missing",
        lambda out, key: _rewrite_json(key, lambda obj: obj.pop("salt")),
        "keys differ",
    )
    assert_mutation_rejected(
        "answer-entry-extra",
        lambda out, key: _rewrite_json(key, lambda obj: obj["entries"][0].__setitem__("undocumented", True)),
        "keys differ",
    )

    def mutate_packet(out, _key):
        manifest = json.loads((out / "packets_manifest.json").read_text(encoding="utf-8"))
        _rewrite_json(out / manifest["packets"][0]["file"], lambda obj: obj.__setitem__("timestamp", "2026-01-01T00:00:00Z"))

    assert_mutation_rejected("packet-extra", mutate_packet, "packet keys differ")

    def mutate_template(out, _key):
        _rewrite_json(out / "verdict_sheet_template.json", lambda obj: obj["verdicts"][0].__setitem__("timestamp", "2026-01-01T00:00:00Z"))

    assert_mutation_rejected("template-row-extra", mutate_template, "keys differ")


def test_t7c2_scorer_valid_object_accepts_and_one_sheet_can_measure():
    t7, _pkg = _t7c2_modules()
    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert report["schema"] == t7.SCHEMA_SCORE_REPORT
    assert report["t7_c2_status"] == "measured"
    assert report["problems"] == []
    assert report["reviewer_count"] == 1
    assert "provenance" not in sheet
    assert report["overall_agreement_rate"] == 1.0


def test_t7c2_scorer_ignores_extra_keys_and_many_documented_keys_are_not_enforced():
    t7, _pkg = _t7c2_modules()
    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    for key in ("preregistration", "t7_c2_status", "status_note", "cohort_size", "minimum_required_cohort_size"):
        manifest.pop(key)
    for packet in manifest["packets"]:
        packet.pop("file")
    answer_key.pop("preregistration")
    answer_key.pop("cohort_source")
    answer_key.pop("salt")
    for entry in answer_key["entries"]:
        entry.pop("case_key")
        entry.pop("auto_provisional_eligible")
        entry.pop("reference_rationale")
    manifest["timestamp"] = "not-a-schema-timestamp"
    answer_key["undocumented"] = {"ignored": True}
    sheet["timestamp"] = "not-a-schema-timestamp"
    sheet["verdicts"][0]["undocumented"] = "ignored"
    manifest["answer_key_sha256"] = t7._sha256_bytes(t7._canonical_json_bytes(answer_key))

    report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert report["t7_c2_status"] == "measured"
    assert report["problems"] == []
    empty_digest_fallback = t7.score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[sheet],
        answer_key_sha256="",
    )
    assert empty_digest_fallback["t7_c2_status"] == "measured"

    import pytest

    with pytest.raises(AttributeError):
        t7.score_reviewer_verdicts(manifest=[], answer_key=answer_key, verdict_sheets=[sheet])
    nonobject_sheet_report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[[]])
    assert nonobject_sheet_report["t7_c2_status"] == "not-measurable"
    assert any("invalid schema" in problem for problem in nonobject_sheet_report["problems"])

    compact = " ".join((ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8").split())
    assert "Extra keys are ignored by the scorer" in compact
    assert "An undocumented timestamp field is rejected by the packager's exact-key validation" in compact


def test_t7c2_answer_key_byte_identity_binding_rejects_reformatted_same_object(tmp_path):
    import pytest

    _t7, pkg = _t7c2_modules()
    out_dir, key_path = _write_t7c2_valid_bundle(tmp_path)
    original = key_path.read_bytes()
    obj = json.loads(original.decode("utf-8"))
    compact = json.dumps(obj, separators=(",", ":"), sort_keys=True).encode("utf-8")
    assert compact != original
    key_path.write_bytes(compact)
    with pytest.raises(pkg.PackagingError, match="answer key bytes do not match"):
        pkg.discover_t7c2(out_dir, key_path, 1_000_000, False)


def test_t7c2_packager_accepts_noncanonical_bytes_when_digest_pins_match_actual_bytes(tmp_path):
    t7, pkg = _t7c2_modules()
    out_dir, key_path = _write_t7c2_valid_bundle(tmp_path)

    def compact_bytes(obj):
        return json.dumps(obj, separators=(",", ":"), sort_keys=True).encode("utf-8")

    manifest_path = out_dir / "packets_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    answer_key = json.loads(key_path.read_text(encoding="utf-8"))
    template = json.loads((out_dir / "verdict_sheet_template.json").read_text(encoding="utf-8"))

    for entry in manifest["packets"]:
        packet_path = out_dir / entry["file"]
        packet = json.loads(packet_path.read_text(encoding="utf-8"))
        packet_bytes = compact_bytes(packet)
        packet_path.write_bytes(packet_bytes)
        entry["sha256"] = hashlib.sha256(packet_bytes).hexdigest()

    answer_bytes = compact_bytes(answer_key)
    key_path.write_bytes(answer_bytes)
    manifest["answer_key_sha256"] = hashlib.sha256(answer_bytes).hexdigest()
    (out_dir / "verdict_sheet_template.json").write_bytes(compact_bytes(template))
    manifest_bytes = compact_bytes(manifest)
    manifest_path.write_bytes(manifest_bytes)

    assert manifest_bytes != t7._canonical_json_bytes(manifest)
    assert not manifest_bytes.endswith(b"\n")
    distribution = pkg.discover_t7c2(out_dir, key_path, 1_000_000, False)
    assert distribution.workflow == "t7c2"

    compact = " ".join((ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8").split())
    assert "Canonical encoding is producer-write behavior, not a validation acceptance requirement" in compact


def test_t7c2_strict_json_unicode_and_overflow_boundary_behavior():
    import math

    import pytest

    t7, pkg = _t7c2_modules()
    with pytest.raises(ValueError, match="duplicate JSON object key"):
        t7._loads_json_strict('{"x":1,"x":2}')
    with pytest.raises(ValueError, match="non-standard JSON numeric constant"):
        t7._loads_json_strict('{"x":NaN}')
    with pytest.raises(ValueError, match="overflows to non-finite"):
        t7._loads_json_strict('{"x":1e999}')
    assert t7._loads_json_strict('{"x":1234567890123456789012345678901234567890}')["x"] == 1234567890123456789012345678901234567890
    assert t7._loads_json_strict('{"x":"\\ud800"}')["x"] == "\ud800"
    assert t7._loads_json_strict('{"x":"\\ud83d\\ude00"}')["x"] == "\U0001f600"
    canonical_astral = t7._canonical_json_bytes({"x": "\U0001f600"})
    assert "\U0001f600".encode("utf-8") in canonical_astral
    assert b"\\ud83d" not in canonical_astral
    assert t7._loads_json_strict(canonical_astral.decode("utf-8")) == {"x": "\U0001f600"}
    with pytest.raises(ValueError, match="Exceeds the limit"):
        t7._loads_json_strict('{"x":' + "1" * 4301 + "}")
    with pytest.raises(pkg.PackagingError, match="lone Unicode surrogate"):
        pkg.strict_json_object(b'{"x":"\\ud800"}', "probe")

    compact = " ".join((ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8").split())
    assert "The packager loader does not install the hook" in compact
    assert "arbitrary-precision Python integers" in compact


def test_t7c2_scorer_rejects_nonfinite_duration_and_needs_more_context_rate_semantics():
    t7, _pkg = _t7c2_modules()
    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    sheet["verdicts"][0]["duration_seconds"] = float("inf")
    report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert report["t7_c2_status"] == "not-measurable"
    assert any("invalid duration_seconds" in problem for problem in report["problems"])

    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    sheet["verdicts"][0]["verdict"] = "needs_more_context"
    report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    total = report["total_judgments"]
    assert report["t7_c2_status"] == "measured"
    assert report["needs_more_context_rate"] == round(1 / total, 4)
    assert report["overall_agreement_rate"] == round((total - 1) / total, 4)

    import pytest

    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    sheet["verdicts"][0]["duration_seconds"] = 10**309
    with pytest.raises(OverflowError, match="int too large to convert"):
        t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])

    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    answer_key["entries"][0]["category"] = ["bad"]
    with pytest.raises(TypeError, match="unhashable type"):
        t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])


def test_t7c2_z3_report_closed_shape_and_rehearsal_relation_behavior_pin():
    import copy

    t7, pkg = _t7c2_modules()
    valid = _t7c2_z3_backed_cohort()[0].z3_strength_report
    assert t7._is_valid_z3_strength_report(valid)
    mutations = []
    missing_reasons = copy.deepcopy(valid)
    missing_reasons.pop("reasons")
    mutations.append(missing_reasons)
    extra_key = copy.deepcopy(valid)
    extra_key["auto_provisional_eligible"] = False
    mutations.append(extra_key)
    bad_digest = copy.deepcopy(valid)
    bad_digest["before_spec_sha256"] = bad_digest["before_spec_sha256"].upper()
    mutations.append(bad_digest)
    bad_check = copy.deepcopy(valid)
    bad_check["checks"]["before_requires_satisfiable"] = 1
    mutations.append(bad_check)
    spoiler = copy.deepcopy(valid)
    spoiler["reasons"] = ["right answer: approve spec change"]
    mutations.append(spoiler)
    assert all(not t7._is_valid_z3_strength_report(report) for report in mutations)

    rehearsal_manifest, rehearsal_packets, _key, _template = t7.build_blinded_bundle()
    packet = copy.deepcopy(rehearsal_packets[0])
    packet["strength_report"]["strength_relation"] = None
    assert pkg.validate_t7_packet(packet, rehearsal_manifest["packets"][0], "probe", require_z3=False) == []
    assert pkg.validate_t7_packet(packet, rehearsal_manifest["packets"][0], "probe", require_z3=True) != []

    compact = " ".join((ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8").split())
    assert "the current packager does not validate the type or value of `strength_relation`" in compact


def test_t7c2_wizard_shape_validation_is_stricter_than_scorer_and_behaviorally_pinned():
    import copy

    import human_intake as hi  # noqa: E402
    import human_intake_wizard as wiz  # noqa: E402
    import pytest

    t7, _pkg = _t7c2_modules()
    _manifest, _packets, _answer_key, template = t7.build_blinded_bundle()
    driver = wiz.DRIVERS[t7.SCHEMA_VERDICT_SHEET]

    def validate(sheet):
        return wiz.validate_generated_sheet(driver, sheet, {"template_obj": template})[0]

    sheet = copy.deepcopy(template)
    sheet["reviewer_id"] = "human-alice"
    sheet["reviewer_is_independent_human"] = True
    sheet["not_packet_author_attestation"] = True
    row = sheet["verdicts"][0]
    row["verdict"] = "approve_spec_change"
    row["duration_seconds"] = 1.0
    row["rationale"] = "checked"
    assert validate(sheet) == []

    added_key = copy.deepcopy(sheet)
    added_key["timestamp"] = "2026-01-01T00:00:00Z"
    assert any("immutable key added" in problem for problem in validate(added_key))

    padded = copy.deepcopy(sheet)
    padded["reviewer_id"] = " human-alice"
    assert any("leading/trailing whitespace" in problem for problem in validate(padded))

    partial_blank = copy.deepcopy(sheet)
    blank_row = partial_blank["verdicts"][1]
    assert blank_row["verdict"] == ""
    blank_row["external_reference"] = "https://example.invalid/ref"
    assert any("partially filled blank row" in problem for problem in validate(partial_blank))

    whitespace_rationale = copy.deepcopy(sheet)
    whitespace_rationale["verdicts"][0]["rationale"] = "   "
    assert validate(whitespace_rationale) == []

    oversized_duration = copy.deepcopy(sheet)
    oversized_duration["verdicts"][0]["duration_seconds"] = 10**309
    with pytest.raises(OverflowError, match="int too large to convert"):
        validate(oversized_duration)

    nonobject_row = copy.deepcopy(sheet)
    nonobject_row["verdicts"][0] = "not-an-object"
    with pytest.raises(AttributeError):
        validate(nonobject_row)

    manifest, answer_key, scorer_sheet = _t7c2_valid_score_inputs()
    scorer_sheet["verdicts"][0]["rationale"] = "   "
    scorer_report = t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[scorer_sheet])
    assert any("omitted rationale" in problem for problem in scorer_report["problems"])

    with pytest.raises(ValueError, match="overflowing numeric literal"):
        hi.strict_json_loads('{"x":1e999}')
    with pytest.raises(ValueError, match="overflows to non-finite"):
        t7._loads_json_strict('{"x":1e999}')

    compact = " ".join((ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8").split())
    assert "local_shape_only_authoritative_validation_deferred" in compact
    assert "whitespace-only rationale passes wizard shape validation while the scorer rejects it" in compact


def test_t7c2_lone_surrogate_report_rendering_failure_is_behaviorally_pinned():
    import pytest

    t7, _pkg = _t7c2_modules()
    manifest, answer_key, sheet = _t7c2_valid_score_inputs()
    sheet["reviewer_id"] = "human-\ud800"
    with pytest.raises(UnicodeEncodeError):
        t7.score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])

    explicit = t7.score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[sheet],
        manifest_sha256="1" * 64,
        answer_key_sha256=manifest["answer_key_sha256"],
        verdict_sheet_sha256s=["2" * 64],
    )
    assert explicit["t7_c2_status"] == "measured"
    with pytest.raises(UnicodeEncodeError):
        t7._canonical_json_bytes(explicit)

    compact = " ".join((ROOT / T7C2_FAMILY_SPEC).read_text(encoding="utf-8").split())
    assert "canonical output generation can therefore make UTF-8 rendering fail with `UnicodeEncodeError`" in compact


# ---------- starlette positive-control adjudication family layout spec (phase-2 tail slice) ----------

STARLETTE_ADJ_FAMILY_SCHEMAS = (
    "mumei-demo.starlette-positive-control-adjudication-packet/v0",
    "mumei-demo.starlette-positive-control-adjudication/v0",
    "mumei-demo.starlette-positive-control-adjudication-validation/v0",
)
STARLETTE_ADJ_SPEC = "docs/schemas/starlette-positive-control-adjudication-family-v0.md"


def _starlette_spec_text() -> str:
    return " ".join((ROOT / STARLETTE_ADJ_SPEC).read_text().split())


def test_starlette_adjudication_family_registry_binding_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entries = {e["id"]: e for e in registry["entries"]}
    expected_sha = hashlib.sha256((ROOT / STARLETTE_ADJ_SPEC).read_bytes()).hexdigest()
    for schema_id in STARLETTE_ADJ_FAMILY_SCHEMAS:
        entry = entries[schema_id]
        assert entry["layout_spec"] == STARLETTE_ADJ_SPEC
        assert entry["layout_spec_sha256"] == expected_sha
        assert entry["status"] == "active"
        # first-registration stamp is transparent history and must not move
        assert entry["registered_at_commit"] == "9de2528ba8c35f75c58ce8b61b364975ffda7ca8"


def test_starlette_adjudication_family_exactly_three_entries_share_spec():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    bound = sorted(e["id"] for e in registry["entries"] if e["layout_spec"] == STARLETTE_ADJ_SPEC)
    assert bound == sorted(STARLETTE_ADJ_FAMILY_SCHEMAS)


def test_starlette_adjudication_spec_documents_schema_strings_and_closed_vocabulary():
    text = _starlette_spec_text()
    for schema_id in STARLETTE_ADJ_FAMILY_SCHEMAS:
        assert schema_id in text
    for decision in [
        "pending",
        "positive_control_true_positive",
        "positive_control_candidate_refuted",
        "unrelated_true_defect",
        "false_positive",
    ]:
        assert decision in text
    for phrase in [
        "never a claim that any verdict is true",
        "live binding",
        "exact current behavior",
        "write-once-or-identical",
        "pending_independent_human",
        "producer-write behavior",
    ]:
        assert phrase in text


def test_starlette_adjudication_spec_honestly_disclaims_provenance_and_packet_validation():
    text = _starlette_spec_text()
    # the spec must not hide that no I1 provenance / humanity verification exists
    assert "does not require or verify any I1 provenance" in text
    # nor that the packet has no independent acceptance validator
    assert "no standalone validator" in text
    # nor the unchecked no-decision branch asymmetry
    assert "not constrained in this branch" in text


STARLETTE_REPORT_SENTENCES = {
    "limited-closure": (
        "The execution report builder applies a shape closure limited to an explicit enumerated "
        "member set — this is not a closure of every wrong-shape valid JSON input."
    ),
    "controlled-shapes": (
        "Exactly these are controlled shape violations with no report written (never an uncaught "
        "AttributeError/TypeError traceback): wrong-top-level-shape audits, manifests, or triage "
        "inputs (non-object, or missing/wrong-typed required top-level members); non-object entries "
        "in audit `findings`, triage `rows`, or run-manifest `runs`; missing or wrong-typed "
        "`extraction_summary` (object with string `status` and integer "
        "`full_count`/`partial_count`/`failed_count`), `errors` (list), or `file_results` (list of "
        "objects) in either audit; and a run-manifest toolchain object that is not the exact echo "
        "of the target-manifest toolchain object."
    ),
    "residual-boundary": (
        "Residual boundary, stated honestly: canonical evidence-shape violations outside that "
        "enumerated set can still produce an rc0 builder output carrying the measurement-complete "
        "header claim."
    ),
    "probe-examples": (
        "As of this binding, examples verified by independent probe include audit "
        "`verification_status` null or absent, `file_results` row `verification_status` null or "
        "`function_verification` wrong-typed, triage row `bucket`/`candidate_match` null or "
        "wrong-typed, and run row `exit_code` null or `duration_seconds` wrong-typed."
    ),
    "validator-boundary": (
        "Such evidence is rejected by the canonical evidence validator "
        "(`scripts/validate_starlette_positive_control_evidence.py`) as invalid or not-established, "
        "and the report builder does not duplicate that full schema validation — an rc0 report is "
        "not evidence of canonical evidence validity, and the evidence gate remains the "
        "validator, not the report."
    ),
}


def _assert_starlette_report_builder_disclosure(spec):
    compact = " ".join(spec.split())
    assert "wrong-shape valid JSON never produces an rc0 measurement-complete" not in compact
    section = re.split(r"^## (?:\d+\. )?Write and containment boundary[ \t]*$", spec, maxsplit=1, flags=re.MULTILINE)
    assert len(section) == 2, "missing write and containment boundary section"
    boundary = re.split(r"^#{1,2} ", section[1], maxsplit=1, flags=re.MULTILINE)[0]
    paragraphs = [" ".join(paragraph.split()) for paragraph in re.split(r"\n[ \t]*\n", boundary)]
    for label, sentence in STARLETTE_REPORT_SENTENCES.items():
        assert any(
            re.search(r"(?:^|\. )" + re.escape(sentence) + r"(?= |$)", paragraph)
            for paragraph in paragraphs
        ), f"missing report-builder sentence: {label}"


def test_starlette_report_builder_closure_disclosure_is_enumerated_not_universal():
    _assert_starlette_report_builder_disclosure((ROOT / STARLETTE_ADJ_SPEC).read_text(encoding="utf-8"))


@pytest.mark.parametrize(("label", "removed"), [
    *(pytest.param(label, sentence, id=label) for label, sentence in STARLETTE_REPORT_SENTENCES.items()),
    pytest.param("probe-examples", "audit `verification_status` null or absent, ", id="audit-example"),
    pytest.param(
        "probe-examples",
        "`file_results` row `verification_status` null or `function_verification` wrong-typed, ",
        id="file-result-example",
    ),
    pytest.param("probe-examples", "triage row `bucket`/`candidate_match` null or wrong-typed, ", id="triage-example"),
    pytest.param(
        "probe-examples",
        ", and run row `exit_code` null or `duration_seconds` wrong-typed",
        id="run-example",
    ),
])
def test_starlette_report_builder_disclosure_rejects_each_deletion(label, removed):
    spec = (ROOT / STARLETTE_ADJ_SPEC).read_text(encoding="utf-8")
    _assert_starlette_report_builder_disclosure(spec)
    whitespace = r"(?:[ \t]+|[ \t]*\n[ \t]*)"
    pattern = whitespace.join(re.escape(word) for word in removed.split())
    if removed.endswith(" "):
        pattern += whitespace
    mutated, count = re.subn(pattern, "", spec)
    assert count == 1
    with pytest.raises(AssertionError, match=f"missing report-builder sentence: {label}"):
        _assert_starlette_report_builder_disclosure(mutated)


def test_starlette_report_builder_disclosure_tolerates_renumbered_sections():
    spec = (ROOT / STARLETTE_ADJ_SPEC).read_text(encoding="utf-8")
    spec = spec.replace("## 7. Write and containment boundary", "## 9. Write and containment boundary")
    _assert_starlette_report_builder_disclosure(spec.replace("## 8. Changelog", "## 10. Revision history"))


@pytest.mark.parametrize("replacement", [
    "A draft sentence to delete reads: The execution report builder applies",
    "The execution report builder\n\napplies",
], ids=["sentence-fragment", "paragraph-break"])
def test_starlette_report_builder_disclosure_requires_an_exact_prose_sentence(replacement):
    spec = (ROOT / STARLETTE_ADJ_SPEC).read_text(encoding="utf-8")
    sentence = "The execution report builder applies"
    assert spec.count(sentence) == 1
    with pytest.raises(AssertionError, match="missing report-builder sentence: limited-closure"):
        _assert_starlette_report_builder_disclosure(spec.replace(sentence, replacement, 1))


def test_starlette_spec_top_level_key_enumeration_matches_validator_constant():
    import starlette_positive_control_adjudication as adj_mod

    text = _starlette_spec_text()
    for key in sorted(adj_mod.TEMPLATE_TOP_KEYS):
        assert f"`{key}`" in text
    for key in sorted(adj_mod.TEMPLATE_ROW_KEYS):
        assert f"`{key}`" in text
    for key in sorted(adj_mod.INDEPENDENCE_KEYS):
        assert key in text


# -- behavior pins additive to the main starlette test matrix --

import shutil as _shutil  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import starlette_positive_control_adjudication as starlette_adj  # noqa: E402
from validate_starlette_positive_control_adjudication import validate as starlette_validate  # noqa: E402

STARLETTE_EVIDENCE = ROOT / "proofs/oss_positive_control_starlette_form_limit"


def _starlette_decided_sheet():
    doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)
    for row in doc["rows"]:
        row["decision"] = "false_positive"
        row["rationale"] = "test-only rationale referencing pinned source lines"
        row["source_lines"] = [1]
    doc["adjudicator"] = "reviewer-test-pseudonym-1"
    doc["adjudicated_at_utc"] = "2026-12-12T00:00:00Z"
    doc["independence_declarations"] = {
        "not_machine_output_producer": True,
        "not_target_selector": True,
        "not_audit_implementation_author": True,
    }
    doc["conflict_of_interest"] = None
    return doc


def _write_starlette_sheet(tmp_path: Path, doc, raw: bytes | None = None) -> Path:
    path = tmp_path / "adjudication.json"
    path.write_bytes(raw if raw is not None else starlette_adj.canonical_bytes(doc))
    return path


def test_starlette_no_decision_branch_leaves_independence_values_unchecked(tmp_path):
    """Documented exact behavior: with no decided rows, independence values are not constrained."""
    doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)
    doc["independence_declarations"] = {
        "not_machine_output_producer": False,
        "not_target_selector": "garbage",
        "not_audit_implementation_author": 0,
    }
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "valid", result["problems"]
    assert result["completeness"] == "pending_independent_human"


def test_starlette_no_decision_branch_leaves_conflict_of_interest_type_unchecked(tmp_path):
    doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)
    doc["conflict_of_interest"] = 42  # not null-or-string; unchecked in this branch
    path = _write_starlette_sheet(tmp_path, doc)
    assert starlette_validate(path, STARLETTE_EVIDENCE)["outcome"] == "valid"

    decided = _starlette_decided_sheet()
    decided["conflict_of_interest"] = 42
    path2 = _write_starlette_sheet(tmp_path, decided)
    result2 = starlette_validate(path2, STARLETTE_EVIDENCE)
    assert result2["outcome"] == "invalid"
    assert any("conflict_of_interest" in p for p in result2["problems"])


def test_starlette_canonical_encoding_is_producer_write_only(tmp_path):
    """Same document with non-canonical byte layout must still validate — bytes are never inspected."""
    doc = _starlette_decided_sheet()
    noncanonical = json.dumps(doc, ensure_ascii=True, indent=0).encode("utf-8")  # ascii-escaped, no trailing newline
    assert noncanonical != starlette_adj.canonical_bytes(doc)
    path = _write_starlette_sheet(tmp_path, doc, raw=noncanonical)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "valid", result["problems"]


def test_starlette_strict_json_float_overflow_rejected_at_parse(tmp_path):
    """Hardened exact behavior: non-finite float overflow is a strict parse failure — it never enters validation."""
    for literal in (b"1e999", b"-1e999"):
        try:
            starlette_adj.strict_loads(b'{"x":' + literal + b"}")
            raise AssertionError(f"{literal} must be a strict parse failure")
        except ValueError as exc:
            assert "overflows to non-finite" in str(exc)
    # finite floats parse normally — no schema carries a float field, so they can only sit unchecked
    assert starlette_adj.strict_loads(b'{"x":1e308}')["x"] == 1e308
    # artifact level: 1e999 anywhere in the sheet invalidates via strict parse failure, no crash
    doc = _starlette_decided_sheet()
    raw = starlette_adj.canonical_bytes(doc).replace(b'"conflict_of_interest": null', b'"conflict_of_interest": 1e999', 1)
    path = _write_starlette_sheet(tmp_path, doc, raw=raw)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("strict JSON parse failure" in p for p in result["problems"])


def test_starlette_pending_row_source_lines_positive_integer_constraint(tmp_path):
    """Pending rows are still constrained: bool/zero/negative/float source_lines reject; [1] accepts."""
    for bad_lines in ([True], [0], [-1], [1.0], ["1"]):
        doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)  # all rows pending
        doc["rows"][0]["source_lines"] = bad_lines
        path = _write_starlette_sheet(tmp_path, doc)
        result = starlette_validate(path, STARLETTE_EVIDENCE)
        assert result["outcome"] == "invalid", bad_lines
        assert any("source_lines is not a list of positive integers" in p for p in result["problems"]), result["problems"]
    doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)
    doc["rows"][0]["source_lines"] = [1]
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "valid", result["problems"]


def test_starlette_lone_surrogate_in_rationale_does_not_crash_validation(tmp_path):
    doc = _starlette_decided_sheet()
    doc["rows"][0]["rationale"] = "rationale with lone surrogate \ud800 inside"
    raw = json.dumps(doc).encode("utf-8")  # ensure_ascii default escapes the surrogate
    path = _write_starlette_sheet(tmp_path, doc, raw=raw)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "valid", result["problems"]  # documented non-rejection, exact current behavior


def test_starlette_regex_shaped_but_calendar_impossible_timestamp_rejected(tmp_path):
    doc = _starlette_decided_sheet()
    doc["adjudicated_at_utc"] = "2026-99-99T99:99:99Z"
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("adjudicated_at_utc" in p for p in result["problems"])


def test_starlette_fractional_seconds_timestamp_accepted(tmp_path):
    doc = _starlette_decided_sheet()
    doc["adjudicated_at_utc"] = "2026-12-12T00:00:00.123456Z"
    path = _write_starlette_sheet(tmp_path, doc)
    assert starlette_validate(path, STARLETTE_EVIDENCE)["outcome"] == "valid"


def test_starlette_boolean_true_integer_one_independence_rejected(tmp_path):
    doc = _starlette_decided_sheet()
    doc["independence_declarations"]["not_machine_output_producer"] = 1  # truthy but not exactly True
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("independence" in p for p in result["problems"])


def test_starlette_live_digest_binding_invalidates_after_evidence_replacement(tmp_path):
    """The digest fields bind current evidence bytes: mutate a copy, valid sheet becomes invalid."""
    dest = tmp_path / "evidence"
    _shutil.copytree(STARLETTE_EVIDENCE, dest)
    doc = _starlette_decided_sheet()
    path = _write_starlette_sheet(tmp_path, doc)
    assert starlette_validate(path, dest)["outcome"] == "valid"
    triage_path = dest / "triage_verdicts.json"
    triage_path.write_bytes(triage_path.read_bytes() + b"\n")  # still parseable, digest changed
    result = starlette_validate(path, dest)
    assert result["outcome"] == "invalid"
    assert any("triage_verdicts_sha256" in p for p in result["problems"])


def test_starlette_whitespace_only_rationale_rejected_for_decided_row(tmp_path):
    doc = _starlette_decided_sheet()
    doc["rows"][0]["rationale"] = "   \n\t  "
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("rationale" in p for p in result["problems"])


def test_starlette_boolean_and_zero_source_lines_rejected(tmp_path):
    for bad_lines in ([True], [0], [-1], [1.0], ["1"]):
        doc = _starlette_decided_sheet()
        doc["rows"][0]["source_lines"] = bad_lines
        path = _write_starlette_sheet(tmp_path, doc)
        result = starlette_validate(path, STARLETTE_EVIDENCE)
        assert result["outcome"] == "invalid", bad_lines
        assert any("source line" in p for p in result["problems"])


def test_starlette_out_of_range_source_line_rejected_and_maximum_accepted(tmp_path):
    rows = starlette_adj.derive_packet_rows(STARLETTE_EVIDENCE)
    row = rows[0]
    assert row["file_artifact_path"] is not None
    line_count = len((STARLETTE_EVIDENCE / row["file_artifact_path"]).read_bytes().decode("utf-8").splitlines())

    doc = _starlette_decided_sheet()
    doc["rows"][0]["source_lines"] = [line_count + 1]
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("outside" in p or "source line" in p for p in result["problems"])

    doc2 = _starlette_decided_sheet()
    doc2["rows"][0]["source_lines"] = [line_count]
    path2 = _write_starlette_sheet(tmp_path, doc2)
    assert starlette_validate(path2, STARLETTE_EVIDENCE)["outcome"] == "valid"


def test_starlette_template_carrying_adjudicator_or_timestamp_rejected(tmp_path):
    cases = [
        ("adjudicator", "reviewer-test-pseudonym-1", "adjudicator but no decided rows"),
        ("adjudicated_at_utc", "2026-12-12T00:00:00Z", "timestamp but no decided rows"),
    ]
    for key, value, fragment in cases:
        doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)
        doc[key] = value
        path = _write_starlette_sheet(tmp_path, doc)
        result = starlette_validate(path, STARLETTE_EVIDENCE)
        assert result["outcome"] == "invalid"
        assert any(fragment in p for p in result["problems"])


def test_starlette_pseudonym_scan_substring_and_exact_word_matrix(tmp_path):
    # substring-scan hits inside longer words
    for bad in ["auto", "automated-reviewer", "robot123", "machine", "copilot-x", "someagent", "ai"]:
        doc = _starlette_decided_sheet()
        doc["adjudicator"] = bad
        path = _write_starlette_sheet(tmp_path, doc)
        result = starlette_validate(path, STARLETTE_EVIDENCE)
        assert result["outcome"] == "invalid", bad
    # 'ai' is exact-word-only: letters inside a longer word pass
    for good in ["saito-reviewer", "mainteiner-1", "reviewer-test-pseudonym-1"]:
        doc = _starlette_decided_sheet()
        doc["adjudicator"] = good
        path = _write_starlette_sheet(tmp_path, doc)
        result = starlette_validate(path, STARLETTE_EVIDENCE)
        assert result["outcome"] == "valid", (good, result["problems"])


def test_starlette_machine_artifact_aliasing_pin():
    """A machine artifact submitted as the adjudication artifact carries the aliasing problem."""
    result = starlette_validate(STARLETTE_EVIDENCE / "triage_verdicts.json", STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("overwrite or alias a pinned machine artifact" in p for p in result["problems"])

    input_alias = starlette_validate(STARLETTE_EVIDENCE / "inputs/vulnerable/starlette/requests.py", STARLETTE_EVIDENCE)
    assert input_alias["outcome"] == "invalid"


def test_starlette_validation_report_exact_keyset_and_boundary(tmp_path):
    doc = _starlette_decided_sheet()
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert set(result) == {"schema", "artifact", "outcome", "completeness", "problems", "boundary"}
    assert result["schema"] == "mumei-demo.starlette-positive-control-adjudication-validation/v0"
    assert result["outcome"] == "valid"
    assert result["completeness"] == "complete"
    assert "never a claim that any adjudication verdict is true" in result["boundary"]

    bad = tmp_path / "absent.json"
    result2 = starlette_validate(bad, STARLETTE_EVIDENCE)
    assert result2["outcome"] == "invalid"
    assert result2["completeness"] is None


def test_starlette_packet_row_keyset_matches_spec_and_committed_packet():
    text = _starlette_spec_text()
    packet = json.loads((ROOT / "proofs/starlette_positive_control_adjudication/adjudication-packet.v0.json").read_bytes())
    row_keys = set(packet["rows"][0])
    expected = {
        "row_id", "run_id", "run_side", "finding_index", "fingerprint", "file_artifact_path",
        "input_file_sha256", "function", "function_note", "line", "source_snippet", "category",
        "severity", "confidence", "evidence_tier", "verification_basis", "machine_triage_bucket",
        "bucket", "candidate_match", "adjudication_scope", "message",
    }
    assert row_keys == expected
    for key in sorted(row_keys):
        assert f"`{key}`" in text
    top_keys = set(packet)
    assert top_keys == {
        "schema", "cohort", "generated_from", "boundary", "adjudication_protocol", "scope", "rows", "source_files",
    }
    for key in sorted(top_keys):
        assert f"`{key}`" in text


def test_starlette_duplicate_row_id_rejected_and_rowset_closure_nonvacuous(tmp_path):
    doc = _starlette_decided_sheet()
    doc["rows"][1]["row_id"] = doc["rows"][0]["row_id"]
    doc["rows"][1]["run_id"] = doc["rows"][0]["run_id"]
    doc["rows"][1]["finding_index"] = doc["rows"][0]["finding_index"]
    doc["rows"][1]["fingerprint"] = doc["rows"][0]["fingerprint"]
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"


def test_starlette_row_type_constraints_exact_hardened(tmp_path):
    """Type constraints documented in the spec: non-string row_id/decision, bool/float finding_index, non-string rationale."""
    # bool/float finding_index rejected with type(x) is int exactness
    for bad_index in (True, 1.0):
        doc = _starlette_decided_sheet()
        doc["rows"][0]["finding_index"] = bad_index
        path = _write_starlette_sheet(tmp_path, doc)
        result = starlette_validate(path, STARLETTE_EVIDENCE)
        assert result["outcome"] == "invalid", bad_index
        assert any("finding_index is not an integer" in p for p in result["problems"])
    # non-string row_id is a validation problem, no traceback
    doc = _starlette_decided_sheet()
    doc["rows"][0]["row_id"] = 42
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("row_id is not a string" in p for p in result["problems"])
    # non-string rationale rejected even on a pending row
    doc = starlette_adj.build_empty_template(STARLETTE_EVIDENCE)
    doc["rows"][0]["rationale"] = ["not-a-string"]
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("rationale is not a string" in p for p in result["problems"])
    # non-string decision is a validation problem
    doc = _starlette_decided_sheet()
    doc["rows"][0]["decision"] = 7
    path = _write_starlette_sheet(tmp_path, doc)
    result = starlette_validate(path, STARLETTE_EVIDENCE)
    assert result["outcome"] == "invalid"
    assert any("decision is not a string" in p for p in result["problems"])
    # valid baseline nonvacuity: the untouched decided sheet still validates
    path = _write_starlette_sheet(tmp_path, _starlette_decided_sheet())
    assert starlette_validate(path, STARLETTE_EVIDENCE)["outcome"] == "valid"

# ---------- Track A corpus manifest layout spec slice ----------

CORPUS_SPEC_PATH = ROOT / "docs/schemas/track-a-corpus-manifest-v0.md"
CORPUS_BASE = ROOT / "proofs/oss_audit_track_a_v075/corpus_manifest.json"
CORPUS_POST = ROOT / "proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json"

CORPUS_TOP_KEYS_CORE = {
    "schema", "lane", "llm_calls_permitted", "preregistration", "toolchain",
    "total_repositories", "total_files", "runs", "target_code_executed",
}
CORPUS_RUN_KEYS = {
    "run_id", "repo", "url", "commit_sha", "language", "target_glob", "files",
    "file_count", "audit_json", "audit_json_sha256", "sarif_json", "sarif_json_sha256",
}


def _corpus_spec_text():
    return CORPUS_SPEC_PATH.read_text(encoding="utf-8")


def _corpus_entry():
    entries = json.loads((ROOT / "schemas" / "registry.json").read_text(encoding="utf-8"))["entries"]
    return [e for e in entries if e["id"] == "mumei-demo.track-a-oss-corpus-manifest/v0"][0]


def test_corpus_manifest_entry_exactly_registered():
    entry = _corpus_entry()
    assert entry["layout_spec"] == "docs/schemas/track-a-corpus-manifest-v0.md"
    digest = hashlib.sha256(CORPUS_SPEC_PATH.read_bytes()).hexdigest()
    assert entry["layout_spec_sha256"] == digest
    assert entry["status"] == "active"


def test_corpus_manifest_spec_digest_drift_detection_nonvacuous():
    entry = _corpus_entry()
    digest = hashlib.sha256(CORPUS_SPEC_PATH.read_bytes()).hexdigest()
    assert entry["layout_spec_sha256"] == digest
    mutated = hashlib.sha256(CORPUS_SPEC_PATH.read_bytes() + b"x").hexdigest()
    assert mutated != entry["layout_spec_sha256"]


def test_corpus_manifest_spec_documents_exact_key_sets():
    text = _corpus_spec_text()
    for key in sorted(CORPUS_TOP_KEYS_CORE | {"baseline_manifest_sha256"}):
        assert f"`{key}`" in text, key
    for key in sorted(CORPUS_RUN_KEYS):
        assert f"`{key}`" in text, key
    assert "mumei-demo.track-a-oss-corpus-manifest/v0" in text


def test_corpus_manifest_pinned_artifacts_carry_no_undocumented_keys():
    """Undocumented-key rejection cross-check: the canonical pinned artifacts
    must not carry any top-level or run-level key this spec does not name."""
    documented_top = CORPUS_TOP_KEYS_CORE | {"baseline_manifest_sha256"}
    for path in (CORPUS_BASE, CORPUS_POST):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        undocumented = set(manifest.keys()) - documented_top
        assert not undocumented, f"{path}: undocumented top-level keys {undocumented}"
        assert CORPUS_TOP_KEYS_CORE <= set(manifest.keys()), f"{path}: missing documented core keys"
        for index, run in enumerate(manifest["runs"]):
            keys = set(run.keys())
            assert keys == CORPUS_RUN_KEYS, f"{path} run {index}: key mismatch extra={keys - CORPUS_RUN_KEYS} missing={CORPUS_RUN_KEYS - keys}"
            assert run["file_count"] == len(run["files"])
            assert len(run["commit_sha"]) == 40 and run["commit_sha"] == run["commit_sha"].lower()
            for digest_key in ("audit_json_sha256", "sarif_json_sha256"):
                assert len(run[digest_key]) == 64 and run[digest_key] == run[digest_key].lower()
        assert sorted(manifest["toolchain"].keys()) == ["mumei_agent_commit_sha", "mumei_commit_sha"]
        assert manifest["lane"] == "deterministic_static_lane_no_llm"
        assert manifest["llm_calls_permitted"] is False
        assert manifest["target_code_executed"] is False
        assert manifest["schema"] == "mumei-demo.track-a-oss-corpus-manifest/v0"


def test_corpus_manifest_baseline_generation_key_difference_documented():
    base = json.loads(CORPUS_BASE.read_text(encoding="utf-8"))
    post = json.loads(CORPUS_POST.read_text(encoding="utf-8"))
    assert "baseline_manifest_sha256" not in base
    assert "baseline_manifest_sha256" in post
    assert len(post["baseline_manifest_sha256"]) == 64
    text = " ".join(_corpus_spec_text().split())
    assert "absent in the baseline" in text
    assert "re-measurement generations" in text


def test_corpus_manifest_canonical_encoding_cross_check():
    for path in (CORPUS_BASE, CORPUS_POST):
        raw = path.read_bytes()
        assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
        assert b"\r" not in raw
        assert raw.startswith(b'{\n  "')
        obj = json.loads(raw)
        assert list(obj.keys()) == sorted(obj.keys())
        assert list(obj["runs"][0].keys()) == sorted(obj["runs"][0].keys())
    assert "sorted keys" in _corpus_spec_text()


def test_corpus_manifest_spec_matches_consumer_validation():
    """validate_corpus_structure accepts the canonical shape and rejects the
    documented violation classes — spec section 5.3 exactness."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import track_a_adjudication as ta  # noqa: E402

    valid_run = {
        "run_id": "x", "repo": "owner/repo", "url": "https://example.com", "commit_sha": "ab" * 20,
        "language": "go", "target_glob": "*.go", "files": ["a.go"], "file_count": 1,
        "audit_json": "x.audit.json", "audit_json_sha256": "cd" * 32,
        "sarif_json": "x.sarif.json", "sarif_json_sha256": "ef" * 32,
    }
    assert ta.validate_corpus_structure({"schema": "mumei-demo.track-a-oss-corpus-manifest/v0", "runs": [valid_run]}) == []
    assert ta.validate_corpus_structure("not-an-object") == ["corpus manifest root is not an object"]
    assert "runs key is missing" in ta.validate_corpus_structure({})[0]
    assert "runs is not a list" in ta.validate_corpus_structure({"runs": {}})[0]
    assert "is not an object" in ta.validate_corpus_structure({"runs": ["x"]})[0]
    bad = dict(valid_run)
    del bad["commit_sha"]
    assert any("commit_sha" in p for p in ta.validate_corpus_structure({"runs": [bad]}))
    bad = dict(valid_run, audit_json_sha256="not-hex")
    assert any("audit_json_sha256" in p for p in ta.validate_corpus_structure({"runs": [bad]}))
    bad = dict(valid_run, files="a.go")
    assert any("files" in p for p in ta.validate_corpus_structure({"runs": [bad]}))
    bad = dict(valid_run, files=["a.go", 42])
    assert any("files" in p for p in ta.validate_corpus_structure({"runs": [bad]}))


def test_corpus_manifest_consumption_driven_tolerance_documented_honestly():
    """The spec's closed-world layout is documentation-plus-test enforced; the
    consumer runtime deliberately tolerates extra keys. Pin that asymmetry so
    the documentation cannot drift into a false closed-world-runtime claim."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import track_a_adjudication as ta  # noqa: E402

    valid_run = {
        "run_id": "x", "repo": "owner/repo", "commit_sha": "ab" * 20, "language": "go",
        "audit_json": "x.audit.json", "audit_json_sha256": "cd" * 32,
        "sarif_json": "x.sarif.json", "sarif_json_sha256": "ef" * 32, "files": [],
    }
    extra = dict(valid_run, undocumented_future_key="tolerated")
    assert ta.validate_corpus_structure({"runs": [extra], "undocumented_top": 1}) == []
    text = " ".join(_corpus_spec_text().split())
    assert "consumption-driven, not" in text
    assert "tolerated at runtime rather than" in text
    assert "not by consumer runtime rejection" in text


def test_corpus_manifest_strict_json_closure_documented_and_exact():
    sys.path.insert(0, str(ROOT / "scripts"))
    import track_a_adjudication as ta  # noqa: E402
    import pytest as _pytest  # noqa: E402

    for raw in (b'{"a": 1, "a": 2}', b'{"a": NaN}', b'{"a": Infinity}', b'{"a": 1e999}'):
        with _pytest.raises(ValueError):
            ta.strict_json_loads_bytes(raw, "probe")
    assert ta.strict_json_loads_bytes(b'{"a": 1e308}', "probe") == {"a": 1e308}
    text = " ".join(_corpus_spec_text().split())
    for phrase in ("duplicate object keys rejected", "1e999", "1e308", "UTF-8"):
        assert phrase in text, phrase


def test_corpus_manifest_spec_boundary_and_write_semantics_phrases():
    text = " ".join(_corpus_spec_text().split())
    assert "never establishes" in text
    assert "production acceptance" in text
    assert "No in-repo script generates this artifact" in text
    assert "never writes, rewrites, or normalizes" in text
    assert "immutable" in text
    assert "validate-before-write" in text or "Validate-before-write" in text
    assert "a validation failure writes nothing" in text.replace("**", "")
    assert "not" in text and "transactional guarantee" in text
    assert "partial output may remain" in text
    assert "write-once-or-identical" in text
    assert "fail-closed conflict" in text
    assert "does not roll back" in text
    assert "a failed generation writes nothing" not in text


# ---------- replay-sidecar reconstruction family ----------

REPLAY_SPEC_PATH = ROOT / "docs/schemas/replay-sidecar-reconstruction-v0.md"
REPLAY_SCHEMA = "mumei-demo.replay-sidecar-reconstruction/v0"


def _replay_spec_text():
    return REPLAY_SPEC_PATH.read_text(encoding="utf-8")


def _replay_entry():
    entries = json.loads((ROOT / "schemas" / "registry.json").read_text(encoding="utf-8"))["entries"]
    return [e for e in entries if e["id"] == REPLAY_SCHEMA][0]


def _replay_valid_report(tmp_path, capsys):
    sys.path.insert(0, str(ROOT / "tests"))
    import test_reconstruct_replay_sidecar as trrs  # noqa: E402

    executor = trrs.write_executable(tmp_path / "valid-executor", trrs.EXECUTOR_SOURCE)
    root, round_dir, out = trrs.make_hardening_case(tmp_path)
    rc = trrs.rrs.close_round(root, round_dir, executor, out, [], 5)
    stdout = trrs.strict_stdout(capsys)
    assert rc == 0
    assert stdout["closure_status"] == "compared"
    return json.loads(out.read_text(encoding="utf-8"))


def _expect_exact_keys(obj, expected, label, problems):
    if not isinstance(obj, dict):
        problems.append(f"{label}: missing or not an object")
        return
    keys = set(obj.keys())
    want = set(expected)
    if keys != want:
        problems.append(f"{label}: extra={sorted(keys - want)} missing={sorted(want - keys)}")


def _as_obj(value):
    return value if isinstance(value, dict) else {}


def _replay_canonical_shape_problems(report):
    problems = []
    top = [
        "round", "schema", "boundary", "frozen_plan_digest", "executor_pin_sha256", "z3_runtime", "ports",
        "executor", "replay_rows", "replay_summary", "replay_coverage", "witness_verification", "closure_status", "closure_detail",
    ]
    if list(report.keys()) != top:
        problems.append(f"top-level key order/set mismatch: {list(report.keys())}")
    _expect_exact_keys(report.get("z3_runtime"), ["status", "reason"], "z3_runtime missing-runtime shape", problems)
    ports = _as_obj(report.get("ports"))
    _expect_exact_keys(ports, ["rows", "summary"], "ports", problems)
    _expect_exact_keys(ports.get("summary"), ["verified_rows", "diverged_or_missing_rows", "total"], "ports.summary", problems)
    for label, row in _as_obj(ports.get("rows")).items():
        row = _as_obj(row)
        _expect_exact_keys(row, ["status", "port_path", "checks"], f"ports.rows[{label}]", problems)
        checks = _as_obj(row.get("checks"))
        _expect_exact_keys(checks, ["buggy.mm", "fixed.mm"], f"ports.rows[{label}].checks", problems)
        for check_label, check in checks.items():
            _expect_exact_keys(check, ["status", "pin", "actual"], f"ports check {label}/{check_label}", problems)
    _expect_exact_keys(report.get("executor"), ["path", "pin_sha256", "actual_sha256", "byte_identity"], "executor", problems)
    for label, row in _as_obj(report.get("replay_rows")).items():
        _expect_exact_keys(row, ["expected", "variants", "status"], f"replay_rows[{label}]", problems)
        _expect_exact_keys(row.get("expected"), ["buggy", "fixed"], f"replay_rows[{label}].expected", problems)
        _expect_exact_keys(row.get("variants"), ["buggy", "fixed"], f"replay_rows[{label}].variants", problems)
        for variant_label, variant in _as_obj(row.get("variants")).items():
            _expect_exact_keys(variant, ["replay", "verdict", "expected", "match"], f"variant {label}/{variant_label}", problems)
    _expect_exact_keys(report.get("replay_summary"), ["reproduced", "diverged", "not_established"], "replay_summary", problems)
    _expect_exact_keys(
        report.get("replay_coverage"),
        ["port_rows_total", "rows_replayed", "port_rows_without_recorded_report_row", "note"],
        "replay_coverage",
        problems,
    )
    _expect_exact_keys(report.get("witness_verification"), ["status", "reason"], "witness_verification", problems)
    _expect_exact_keys(report.get("closure_detail"), ["ports_complete", "z3_status", "replay_divergences", "note"], "closure_detail", problems)
    return problems


def test_replay_sidecar_reconstruction_entry_exactly_registered():
    entry = _replay_entry()
    assert entry["layout_spec"] == "docs/schemas/replay-sidecar-reconstruction-v0.md"
    assert entry["layout_spec_sha256"] == hashlib.sha256(REPLAY_SPEC_PATH.read_bytes()).hexdigest()
    assert entry["status"] == "active"
    assert entry["registered_at_commit"] == "a3b84ca2d9876ea74d42ffed9a27c0a3ddeb3d48"
    assert "scripts/reconstruct_replay_sidecar.py" in entry["owner"]


def test_replay_sidecar_spec_digest_drift_detection_nonvacuous():
    entry = _replay_entry()
    mutated = hashlib.sha256(REPLAY_SPEC_PATH.read_bytes() + b"x").hexdigest()
    assert mutated != entry["layout_spec_sha256"]


def test_replay_sidecar_schema_inventory_exactly_one_literal():
    source = (ROOT / "scripts/reconstruct_replay_sidecar.py").read_text(encoding="utf-8")
    assert source.count(REPLAY_SCHEMA) >= 1
    literals = sorted(set(re.findall(r'mumei-demo\.[A-Za-z0-9_-]+/v[0-9]+', source)))
    assert literals == [REPLAY_SCHEMA]
    assert REPLAY_SCHEMA in _replay_spec_text()


def test_replay_sidecar_spec_documents_required_hardened_semantics():
    text = " ".join(_replay_spec_text().split())
    phrases = [
        "proven", "refuted", "inconclusive", "not_established` is an operational/replay state",
        "verdict-level replay cannot yield `inconclusive`",
        "duplicate object keys are rejected at any depth", "1e999", "1e308",
        "duplicate parsed row id is invalid", "no sidecar port is invalid", "Despite its name",
        "mixed `not_established` plus executed-match", "both variants `not_established`",
        "empty object `{}`", "write-once-or-identical", "write_refused` is reserved for write-path refusal",
        "93b52341ed332701241e635f9703ee1ca7a70d56866e81d861f106a636ad2717",
        "never correctness, measurement truth", "production acceptance",
    ]
    for phrase in phrases:
        assert phrase in text, phrase


def test_replay_sidecar_strict_json_closure_cross_check():
    sys.path.insert(0, str(ROOT / "scripts"))
    import reconstruct_replay_sidecar as rrs  # noqa: E402
    import pytest as _pytest  # noqa: E402

    rejects = [
        b'{"outer":{"x":1,"x":2}}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":-Infinity}',
        b'{"x":1e999}',
        b'{"x":-1e999}',
        b'{',
        b'\xff',
    ]
    for raw in rejects:
        with _pytest.raises(ValueError):
            rrs.strict_json_loads_bytes(raw, "probe")
    assert rrs.strict_json_loads_bytes(b'{"x":1e308}', "probe") == {"x": 1e308}


def test_replay_sidecar_canonical_full_report_valid_accept_and_keyset_cross_check(tmp_path, capsys):
    report = _replay_valid_report(tmp_path, capsys)
    assert report["schema"] == REPLAY_SCHEMA
    assert report["closure_status"] == "compared"
    assert _replay_canonical_shape_problems(report) == []


def test_replay_sidecar_canonical_shape_documented_missing_and_undocumented_key_reject(tmp_path, capsys):
    """Documentation-plus-test closed-world cross-check: this is not a claim of
    runtime report-validator enforcement, which the spec explicitly disclaims."""
    import copy

    report = _replay_valid_report(tmp_path, capsys)
    assert _replay_canonical_shape_problems(report) == []
    for key in list(report.keys()):
        mutated = copy.deepcopy(report)
        del mutated[key]
        assert _replay_canonical_shape_problems(mutated), key
    for label, mutate in (
        ("top", lambda obj: obj.__setitem__("undocumented_future_key", 1)),
        ("nested", lambda obj: obj["replay_summary"].__setitem__("undocumented_future_key", 1)),
    ):
        mutated = copy.deepcopy(report)
        mutate(mutated)
        assert _replay_canonical_shape_problems(mutated), label


def test_replay_sidecar_input_undocumented_key_tolerance_is_honestly_pinned(tmp_path, capsys):
    """Runtime input consumption is not closed-world. Extra manifest keys are
    tolerated; the spec must say so rather than invent undocumented-key rejection."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_reconstruct_replay_sidecar as trrs  # noqa: E402

    executor = trrs.write_executable(tmp_path / "valid-executor", trrs.EXECUTOR_SOURCE)
    root, round_dir, out = trrs.make_hardening_case(tmp_path)
    manifest_path = round_dir / "replay_sidecar_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["undocumented_future_key"] = {"tolerated": True}
    manifest["ports"]["X/run1"]["undocumented_port_key"] = True
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    rc = trrs.rrs.close_round(root, round_dir, executor, out, [], 5)
    stdout = trrs.strict_stdout(capsys)
    assert rc == 0
    assert stdout["closure_status"] == "compared"
    text = " ".join(_replay_spec_text().split())
    assert "Undocumented extra keys" in text
    assert "no runtime undocumented-key rejection surface" in text


def test_replay_sidecar_outcome_vocabulary_and_inconclusive_boundary_cross_check():
    sys.path.insert(0, str(ROOT / "scripts"))
    import reconstruct_replay_sidecar as rrs  # noqa: E402
    import validate_iteration2_v2_schemas as v2schemas  # noqa: E402

    assert rrs.BASELINE_OUTCOMES is v2schemas.BASELINE_OUTCOMES == {"proven", "refuted", "inconclusive"}
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "unknown"}) == "not_established"
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "success"}) == "proven"
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "failed"}) == "refuted"
    text = " ".join(_replay_spec_text().split())
    assert "can never be `reproduced`" in text
    assert "honest fail-closed boundary" in text


# ---------- scored-sheet provenance verdict layout spec (phase-2 tail slice) ----------

SCORED_VERDICT_SCHEMA = "mumei-demo.scored-sheet-provenance-verdict/v0"
SCORED_VERDICT_SPEC = "docs/schemas/scored-sheet-provenance-verdict-v0.md"
SCORED_VERDICT_SPEC_PATH = ROOT / SCORED_VERDICT_SPEC
SCORED_VERDICT_TOP_KEYS = [
    "schema", "verdict", "failure_reason", "sheet_sha256", "sheet_byte_count",
    "session_dir_sha256_closure", "intake_session_id", "workflow", "sheet_kind",
    "review_stage", "reviewer_pseudonym", "terminal_at_utc", "channel_closure", "boundary",
]
SCORED_VERDICT_CLOSURE_KEYS = [
    "challenge_artifact_sha256", "provenance_artifact_sha256",
    "selected_answer_capture_sha256", "attestation_capture_artifact_sha256",
    "validation_artifact_sha256s",
]
SCORED_VERDICT_CHANNEL_KEYS = [
    "channel_evidence_sha256s", "channel_capture_link_sha256s", "selected_capture_link_sha256s",
]


def _scored_entry():
    return _registry_entries()[SCORED_VERDICT_SCHEMA]


def _scored_spec_text():
    return SCORED_VERDICT_SPEC_PATH.read_text(encoding="utf-8")


def _scored_shape_problems(obj):
    problems = []
    _expect_exact_keys(obj, SCORED_VERDICT_TOP_KEYS, "verdict", problems)
    if not isinstance(obj, dict):
        return problems
    _expect_exact_keys(obj.get("session_dir_sha256_closure"), SCORED_VERDICT_CLOSURE_KEYS, "session_dir_sha256_closure", problems)
    channel = obj.get("channel_closure")
    if channel is not None:
        _expect_exact_keys(channel, SCORED_VERDICT_CHANNEL_KEYS, "channel_closure", problems)
    return problems


def _scored_sealed_session(tmp_path):
    """Drive the real I1 CLI into one sealed synthetic session, mirroring the
    verifier family's own fixture without network/LLM/measurement/target code."""
    import subprocess

    sys.path.insert(0, str(ROOT / "tests"))
    import test_verify_scored_sheet_provenance as tv  # noqa: E402

    sd = tmp_path / "session"
    sd.mkdir()
    r = tv.i1("init", "--session-dir", sd, "--workflow", "t7c2", "--sheet-kind", "reviewer-verdicts",
              "--review-stage", "single-stage", "--reviewer-pseudonym", "reviewer-one",
              "--cohort-binding-sha256", tv.binding_digest())
    assert r.returncode == 0, r.stderr
    sheet_input = tv.make_sheet_file(tmp_path)
    r = tv.i1("capture", "--session-dir", sd, "--purpose", "judgment-answer",
              "--channel", "manual-terminal", "--capture-method", "direct-entry", "--raw-file", sheet_input)
    assert r.returncode == 0, r.stderr
    r = tv.i1("materialize", "--session-dir", sd, "--capture-index", "1", "--out", "draft-sheet.json")
    assert r.returncode == 0, r.stderr
    report = tmp_path / "validation-report.json"
    report.write_text(json.dumps({"outcome": "valid", "problems": []}))
    r = tv.i1("record-validation", "--session-dir", sd, "--sheet", "draft-sheet.json",
              "--validator-name", "test-validator", "--validator-report", report)
    assert r.returncode == 0, r.stderr
    r = tv.i1("present", "--session-dir", sd, "--sheet", "draft-sheet.json", "--out-attestation", "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = tv.i1("capture", "--session-dir", sd, "--purpose", "attestation",
              "--channel", "manual-terminal", "--capture-method", "copy-paste-human",
              "--raw-file", sd / "att-draft.json")
    assert r.returncode == 0, r.stderr
    r = tv.i1("seal", "--session-dir", sd, "--sheet", "draft-sheet.json",
              "--answer-capture-index", "1", "--validation-index", "1", "--attestation-capture-index", "2")
    assert r.returncode == 0, r.stderr
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_scored_sheet_provenance.py"), "verify",
         "--sheet-file", str(sd / "sealed-sheet.json"), "--session-dir", str(sd)],
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stdout.decode() + proc.stderr.decode()
    return proc.stdout, json.loads(proc.stdout.decode("utf-8")), sd


def test_scored_sheet_verdict_entry_exactly_registered():
    entry = _scored_entry()
    assert entry["layout_spec"] == SCORED_VERDICT_SPEC
    assert entry["layout_spec_sha256"] == hashlib.sha256(SCORED_VERDICT_SPEC_PATH.read_bytes()).hexdigest()
    assert entry["status"] == "active"
    assert entry["registered_at_commit"] == "3dcc5273363481bf75273e7bd103455d59a7edb4"
    assert "scripts/verify_scored_sheet_provenance.py" in entry["owner"]


def test_scored_sheet_verdict_spec_digest_drift_detection_nonvacuous():
    digest = _scored_entry()["layout_spec_sha256"]
    raw = SCORED_VERDICT_SPEC_PATH.read_bytes()
    assert digest == hashlib.sha256(raw).hexdigest()
    assert digest != hashlib.sha256(raw + b"x").hexdigest()
    assert digest != hashlib.sha256(bytes([raw[0] ^ 1]) + raw[1:]).hexdigest()


def test_scored_sheet_verdict_schema_inventory_exactly_one_literal():
    source = (ROOT / "scripts/verify_scored_sheet_provenance.py").read_text(encoding="utf-8")
    literals = sorted(set(re.findall(r'mumei-demo\.[A-Za-z0-9_-]+/v[0-9]+', source)))
    assert literals == [SCORED_VERDICT_SCHEMA]
    assert SCORED_VERDICT_SCHEMA in _scored_spec_text()


def test_scored_sheet_verdict_spec_documents_required_semantics():
    text = " ".join(_scored_spec_text().split())
    phrases = [
        "no standalone runtime validator",
        "exactly these top-level keys",
        "byte identity only",
        "never parses, canonicalizes, or re-encodes the sheet",
        "exact, ordered, and fail-closed",
        "the first failure wins",
        "exactly one bound capture with purpose `attestation`",
        "Reordering a two-entry digest list is a mismatch",
        "duplicate object keys at any depth", "1e999", "1e308",
        "write-once-or-identical", "private output mode is owner-only `0600`",
        "byte-identical pre-existing bytes are accepted as identical without rewriting",
        "never proof of humanity, independence, verdict truth",
        "Absence of channel artifacts is not a failure",
        "terminal-not-sealed:unknown`, but that branch is currently unreachable",
        "no consumer-side exact-key enforcement",
        "does not control core artifact validation",
        "This asymmetry is current behavior",
    ]
    for phrase in phrases:
        assert phrase in text, phrase


def test_scored_sheet_verdict_spec_covers_exact_key_sets():
    text = _scored_spec_text()
    for key in SCORED_VERDICT_TOP_KEYS + SCORED_VERDICT_CLOSURE_KEYS + SCORED_VERDICT_CHANNEL_KEYS:
        assert f"`{key}`" in text, key


def test_scored_sheet_verdict_valid_accept_and_exact_order_cross_check(tmp_path):
    raw, verdict, _session_dir = _scored_sealed_session(tmp_path)
    assert verdict["schema"] == SCORED_VERDICT_SCHEMA
    assert verdict["verdict"] == "bound"
    assert verdict["failure_reason"] == ""
    assert _scored_shape_problems(verdict) == []
    assert list(verdict.keys()) == SCORED_VERDICT_TOP_KEYS
    assert list(verdict["session_dir_sha256_closure"].keys()) == SCORED_VERDICT_CLOSURE_KEYS
    assert verdict["channel_closure"] is None

    sys.path.insert(0, str(ROOT / "scripts"))
    import verify_scored_sheet_provenance as vsp  # noqa: E402
    assert raw == vsp.verdict_canonical_bytes(verdict)
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
    assert b"\r" not in raw


def test_scored_sheet_verdict_documented_missing_and_undocumented_key_reject(tmp_path):
    """Documentation-test closed-world cross-check; the spec explicitly says no
    runtime verdict-artifact validator enforces this key set."""
    import copy

    _raw, verdict, _session_dir = _scored_sealed_session(tmp_path)
    assert _scored_shape_problems(verdict) == []
    for key in SCORED_VERDICT_TOP_KEYS:
        mutated = copy.deepcopy(verdict)
        del mutated[key]
        assert _scored_shape_problems(mutated), key
    for key in SCORED_VERDICT_CLOSURE_KEYS:
        mutated = copy.deepcopy(verdict)
        del mutated["session_dir_sha256_closure"][key]
        assert _scored_shape_problems(mutated), key
    for label, mutate in (
        ("top", lambda obj: obj.__setitem__("undocumented_future_key", 1)),
        ("closure", lambda obj: obj["session_dir_sha256_closure"].__setitem__("undocumented_future_key", 1)),
    ):
        mutated = copy.deepcopy(verdict)
        mutate(mutated)
        assert _scored_shape_problems(mutated), label


def test_scored_sheet_verdict_failure_precedence_cross_check(tmp_path):
    """When sheet bytes and challenge-chain digest both diverge, byte identity
    is evaluated before chain integrity exactly as the spec documents."""
    import subprocess

    _raw, _verdict, session_dir = _scored_sealed_session(tmp_path)
    challenge = session_dir / "challenge.json"
    challenge.write_bytes(challenge.read_bytes() + b"\n")
    mutated_sheet = tmp_path / "mutated-sheet.json"
    mutated_sheet.write_bytes((session_dir / "sealed-sheet.json").read_bytes() + b" ")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/verify_scored_sheet_provenance.py"), "verify",
         "--sheet-file", str(mutated_sheet), "--session-dir", str(session_dir)],
        capture_output=True,
    )
    assert proc.returncode == 1
    verdict = json.loads(proc.stdout.decode("utf-8"))
    assert verdict["failure_reason"] == "sheet-bytes-mismatch"
    assert verdict["session_dir_sha256_closure"]["challenge_artifact_sha256"] is not None


def test_scored_sheet_verdict_channel_closure_keyset_cross_check():
    channelful = {
        "schema": SCORED_VERDICT_SCHEMA,
        "verdict": "bound",
        "failure_reason": "",
        "sheet_sha256": "ab" * 32,
        "sheet_byte_count": 1,
        "session_dir_sha256_closure": {
            "challenge_artifact_sha256": "ab" * 32,
            "provenance_artifact_sha256": "ab" * 32,
            "selected_answer_capture_sha256": "ab" * 32,
            "attestation_capture_artifact_sha256": "ab" * 32,
            "validation_artifact_sha256s": ["ab" * 32],
        },
        "intake_session_id": "cd" * 16,
        "workflow": "t7c2",
        "sheet_kind": "reviewer-verdicts",
        "review_stage": "single-stage",
        "reviewer_pseudonym": "reviewer-one",
        "terminal_at_utc": "2026-01-01T00:00:00Z",
        "channel_closure": {
            "channel_evidence_sha256s": [],
            "channel_capture_link_sha256s": [],
            "selected_capture_link_sha256s": [],
        },
        "boundary": "provenance binding verdict — channel attribution and process evidence only, never proof of humanity, independence, verdict truth, approval, correctness, adequacy, or production acceptance",
    }
    assert _scored_shape_problems(channelful) == []
    for key in SCORED_VERDICT_CHANNEL_KEYS:
        missing = json.loads(json.dumps(channelful))
        del missing["channel_closure"][key]
        assert _scored_shape_problems(missing), key
    channelful["channel_closure"]["undocumented_future_key"] = True
    assert _scored_shape_problems(channelful)


def test_scored_sheet_verdict_strict_json_closure_cross_check():
    sys.path.insert(0, str(ROOT / "scripts"))
    import human_intake as hi  # noqa: E402
    import pytest as _pytest  # noqa: E402

    rejects = [
        b'{"outer":{"x":1,"x":2}}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":-Infinity}',
        b'{"x":1e999}',
        b'{"x":-1e999}',
        b'{',
        b'\xff',
    ]
    for raw in rejects:
        with _pytest.raises((ValueError, json.JSONDecodeError)):
            hi.strict_json_bytes(raw)
    assert hi.strict_json_bytes(b'{"x":1e308}') == {"x": 1e308}


def test_scored_sheet_verdict_failure_vocabulary_documented_exactly():
    text = _scored_spec_text()
    expected = {
        "session-unreadable", "session-artifact-invalid", "session-binding-inconsistency",
        "terminal-not-sealed:validation_failed", "terminal-not-sealed:rejected_ineligible",
        "terminal-not-sealed:quarantined", "terminal-not-sealed:unknown",
        "sheet-bytes-mismatch", "sheet-byte-count-mismatch",
        "chain-digest-mismatch:challenge", "chain-digest-mismatch:capture",
        "chain-digest-mismatch:validation", "chain-digest-mismatch:attestation",
        "attestation-invalid", "attestation-sheet-mismatch", "attestation-identity-mismatch",
        "channel-link-invalid",
    }
    for reason in expected:
        assert f"`{reason}`" in text, reason
    source = (ROOT / "scripts/verify_scored_sheet_provenance.py").read_text(encoding="utf-8")
    for reason in expected - {"terminal-not-sealed:validation_failed", "terminal-not-sealed:rejected_ineligible", "terminal-not-sealed:quarantined"}:
        assert reason in source, reason


# ---------- execution-log-chain family layout spec (phase-2 tail slice) ----------

EXELOG_SPEC = "docs/schemas/execution-log-chain-v0.md"
EXELOG_SCHEMA = "mumei-demo.execution-log-chain/v0"


def _exelog_spec_text() -> str:
    return " ".join((ROOT / EXELOG_SPEC).read_text().split())


def test_execution_log_chain_registry_binding_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entries = {e["id"]: e for e in registry["entries"]}
    entry = entries[EXELOG_SCHEMA]
    assert entry["layout_spec"] == EXELOG_SPEC
    assert entry["layout_spec_sha256"] == hashlib.sha256((ROOT / EXELOG_SPEC).read_bytes()).hexdigest()
    assert entry["status"] == "active"
    assert entry["owner"] == ["scripts/assemble_execution_log_chain.py"]
    # first-registration stamp is transparent history and must not move
    assert entry["registered_at_commit"] == "a60a4b7c0ed1b9e2fe5afccb32163e199b43064d"


def test_execution_log_chain_exactly_one_entry_bound():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    bound = [e["id"] for e in registry["entries"] if e["layout_spec"] == EXELOG_SPEC]
    assert bound == [EXELOG_SCHEMA]


def test_execution_log_chain_spec_documents_schema_and_exact_literals():
    import assemble_execution_log_chain as aelc

    text = _exelog_spec_text()
    assert EXELOG_SCHEMA in text
    for phrase in [
        "No validator for this schema exists",
        "not_captured_at_origin",
        "never_captured_unrecoverable",
        "producer_declared",
        "bytes_absent_from_round_dir",
        "byte_reverification",
        "chain-of-custody linkage evidence only",
        "exact current behavior",
    ]:
        assert phrase in text
    # producer constants verbatim
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        rd = Path(td) / "roundX"
        rd.mkdir()
        r = aelc.assemble_round(rd, False)
        assert r["assembly_notice"] in text
        assert r["boundary"] in text
        assert r["generation_to_measurement_closure"]["note"] in text


import tempfile as _tempfile  # noqa: E402

import assemble_execution_log_chain as aelc  # noqa: E402


def _exelog_round(td: str, gen=None, meas=None, freeze=None) -> Path:
    rd = Path(td) / "roundT"
    rd.mkdir(parents=True, exist_ok=True)
    if gen is not None:
        (rd / "generation_evidence.json").write_text(json.dumps(gen))
    if meas is not None:
        (rd / "measurement_manifest.json").write_text(json.dumps(meas))
    if freeze is not None:
        (rd / "freeze_handoff.json").write_text(json.dumps(freeze))
    return rd


def test_exelog_hardened_generation_string_completion_degraded_pinned():
    """Post-#886 exact behavior: truthy non-dict completion_declaration degrades with a warning, no crash."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, gen={"completion_declaration": "string-not-dict"})
        result = aelc.assemble_round(rd, False)
        assert "generation_evidence.json completion_declaration is not an object — declaration degraded to null fields" in result["warnings"]
        ev = [e for e in result["events"] if e["event_type"] == "generation_completion"]
        assert len(ev) == 1
        assert ev[0]["declared_timestamp"] is None


def test_exelog_falsy_completion_declaration_degrades_silently_pinned():
    """Truthiness asymmetry in warnings (exact): falsy non-dict degrades with no warning."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, gen={"completion_declaration": None})
        result = aelc.assemble_round(rd, False)
        assert not any("completion_declaration" in w for w in result["warnings"])
        ev = [e for e in result["events"] if e["event_type"] == "generation_completion"]
        assert len(ev) == 1


def test_exelog_measurement_path_isinstance_guard_asymmetry_pinned():
    """Documented asymmetry: measurement path guards string-form completion, no crash."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, meas={"actor_identity": "m", "completion_declaration": "string-form"})
        result = aelc.assemble_round(rd, False)
        ev = [e for e in result["events"] if e["event_type"] == "measurement_completion"]
        assert len(ev) == 1
        assert ev[0]["declared_timestamp"] is None


def test_exelog_type_confusion_degraded_controlled_pinned():
    """Post-#886: non-list chain / non-dict entries degrade with explicit warnings, never crash."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, gen={"completion_declaration": {"actor_identity": "a"}, "row_artifact_chain": "not-a-list"})
        result = aelc.assemble_round(rd, False)
        assert "generation_evidence.json row_artifact_chain is not a list — row chain events omitted" in result["warnings"]
        assert not any(e["event_type"] == "generation_row_chain" for e in result["events"])
    for bad_chain in ([42], [{"x": 1}, 7]):
        with _tempfile.TemporaryDirectory() as td:
            rd = _exelog_round(td, gen={"completion_declaration": {"actor_identity": "a"}, "row_artifact_chain": bad_chain})
            result = aelc.assemble_round(rd, False)
            assert "generation_evidence.json row_artifact_chain entry is not an object — entry omitted" in result["warnings"]
            row_events = [e for e in result["events"] if e["event_type"] == "generation_row_chain"]
            assert len(row_events) == sum(1 for entry in bad_chain if isinstance(entry, dict))


def test_exelog_truthiness_copy_semantics_pinned():
    """Post-#897 exact behavior: presence-based digest verification, verbatim-copy
    script_identity, degraded-declaration null timestamp exactness."""
    # absent/null artifact_sha256 -> no byte_reverification key; present-invalid -> explicit marker
    for digest, expect_key, expect_val in [
        (None, False, None),
        ("", True, "digest_invalid_not_verified"),
        (42, True, "digest_invalid_not_verified"),
        (["x"], True, "digest_invalid_not_verified"),
    ]:
        with _tempfile.TemporaryDirectory() as td:
            rd = _exelog_round(td, gen={
                "completion_declaration": {"actor_identity": "a"},
                "row_artifact_chain": [{"prompt_reference": "missing", "prompt_sha256": digest, "cohort_key": {}}],
            })
            result = aelc.assemble_round(rd, True)
            ref = [r for r in result["events"][1]["references"] if r.get("role") == "prompt"][0]
            if digest is None:
                assert "byte_reverification" not in ref
            else:
                assert ref["byte_reverification"] == expect_val, (digest, ref)
    # script_identity presence semantics: verbatim copy incl. falsy; absent/null falls back
    for identity, expect_actor in [("", ""), (0, 0), (None, "m"), ("rec", "rec")]:
        with _tempfile.TemporaryDirectory() as td:
            access = {"artifact_reference": "x", "artifact_sha256": "y"}
            access["script_identity"] = identity
            rd = _exelog_round(td, meas={"actor_identity": "m", "artifact_access_log": [access]})
            result = aelc.assemble_round(rd, False)
            ev = [e for e in result["events"] if e["event_type"] == "measurement_artifact_access"][0]
            assert ev["actor"] == expect_actor, (identity, ev["actor"])
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, meas={"actor_identity": "m", "artifact_access_log": [{"artifact_reference": "x"}]})
        result = aelc.assemble_round(rd, False)
        ev = [e for e in result["events"] if e["event_type"] == "measurement_artifact_access"][0]
        assert ev["actor"] == "m"  # absent key falls back
    # measurement timestamp boundary: truthy non-dict completion never inherits the top-level value
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, meas={"actor_identity": "m", "declared_timestamp": "TOPLEVEL", "completion_declaration": "string-form"})
        result = aelc.assemble_round(rd, False)
        ev = [e for e in result["events"] if e["event_type"] == "measurement_completion"][0]
        assert ev["declared_timestamp"] is None
    # no-declaration cases keep the truthful legacy fallback
    for comp in ("absent", None, 0, False):
        with _tempfile.TemporaryDirectory() as td:
            meas = {"actor_identity": "m", "declared_timestamp": "TOPLEVEL"}
            if comp != "absent":
                meas["completion_declaration"] = comp
            rd = _exelog_round(td, meas=meas)
            result = aelc.assemble_round(rd, False)
            ev = [e for e in result["events"] if e["event_type"] == "measurement_completion"][0]
            assert ev["declared_timestamp"] == "TOPLEVEL", comp


def test_exelog_closure_digest_type_validation_pinned():
    """Post-#897 exact behavior: digest type validation ahead of set membership/sorted —
    no traceback, explicit exclusion warnings, malformed digests never contribute to closure."""
    for bad in ([1], {"x": 1}, 1.5, True, ""):
        with _tempfile.TemporaryDirectory() as td:
            rd = _exelog_round(td, gen={
                "completion_declaration": {"actor_identity": "a"},
                "row_artifact_chain": [{"candidate_sha256": bad, "cohort_key": {}}, {"candidate_sha256": "c" * 64, "cohort_key": {}}],
            })
            result = aelc.assemble_round(rd, False)  # must not raise
            assert any("candidate_sha256 is not a non-empty string — excluded from closure" in w for w in result["warnings"]), bad
            closure = result["generation_to_measurement_closure"]
            assert closure["candidate_digests_total"] == 1  # only the valid string participates
    # mixed int/string digests: the int is excluded, the string still sorts — no TypeError
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, gen={
            "completion_declaration": {"actor_identity": "a"},
            "row_artifact_chain": [{"candidate_sha256": 1, "cohort_key": {}}, {"candidate_sha256": "abc", "cohort_key": {}}],
        })
        result = aelc.assemble_round(rd, False)
        rows = result["generation_to_measurement_closure"]["rows"]
        assert [r["candidate_sha256"] for r in rows] == ["abc"]
    # malformed digests on both sides can never manufacture a closure hit
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(
            td,
            gen={"completion_declaration": {"actor_identity": "a"}, "row_artifact_chain": [{"candidate_sha256": ["x"], "cohort_key": {}}]},
            meas={"artifact_access_log": [{"artifact_sha256": ["x"], "artifact_reference": "r"}]},
        )
        result = aelc.assemble_round(rd, False)
        assert any("artifact_sha256 is not a non-empty string — excluded from closure" in w for w in result["warnings"])
        assert result["generation_to_measurement_closure"]["candidate_digests_total"] == 0
        assert result["generation_to_measurement_closure"]["referenced_in_measurement"] == 0


def test_exelog_input_strict_json_closure_pinned():
    """Post-#891 exact behavior: full strict-JSON closure on input — duplicate keys,
    NaN/Infinity literals and ±1e999 overflow reject with events omitted, no traceback;
    1e308 finite floats accept."""
    with _tempfile.TemporaryDirectory() as td:
        rd = Path(td) / "roundT"
        rd.mkdir()
        (rd / "generation_evidence.json").write_text(
            '{"completion_declaration": {"actor_identity": "first", "actor_identity": "second"}, "extra": 1}'
        )
        result = aelc.assemble_round(rd, False)
        assert any("generation_evidence.json is not valid strict json" in w and "duplicate object key" in w for w in result["warnings"])
        assert not any(e["event_type"] == "generation_completion" for e in result["events"])
    for raw, label in [
        (b'{"extra": NaN}', "NaN literal"),
        (b'{"extra": Infinity}', "Infinity literal"),
        (b'{"extra": 1e999}', "1e999 overflow"),
        (b'{"extra": -1e999}', "-1e999 overflow"),
        (b'{"a": ', "malformed"),
        (b"null", "null top-level"),
        (b"[1, 2]", "list top-level"),
    ]:
        with _tempfile.TemporaryDirectory() as td:
            rd = Path(td) / "roundT"
            rd.mkdir()
            (rd / "generation_evidence.json").write_bytes(raw)
            result = aelc.assemble_round(rd, False)
            assert not any(e["event_type"] == "generation_completion" for e in result["events"]), label
            if label == "null top-level":
                assert "generation_evidence.json top-level is not an object — events omitted" in result["warnings"]
                assert "generation_evidence.json absent" not in result["warnings"]
            elif "top-level" in label:
                assert any("top-level is not an object" in w for w in result["warnings"]), (label, result["warnings"])
            else:
                assert any("not valid strict json" in w for w in result["warnings"]), (label, result["warnings"])
    with _tempfile.TemporaryDirectory() as td:
        rd = Path(td) / "roundT"
        rd.mkdir()
        (rd / "generation_evidence.json").write_text(
            '{"completion_declaration": {"actor_identity": "a", "declared_duration_seconds": 1e308}}'
        )
        result = aelc.assemble_round(rd, False)
        assert any(e["event_type"] == "generation_completion" for e in result["events"])  # finite 1e308 accepted


def test_exelog_empty_object_truthful_omission_pinned():
    """Post-#891: present-but-empty {} fabricates no completion/handoff events."""
    for fname, stem in [("generation_evidence.json", "generation"), ("measurement_manifest.json", "measurement"), ("freeze_handoff.json", "freeze")]:
        with _tempfile.TemporaryDirectory() as td:
            rd = Path(td) / "roundT"
            rd.mkdir()
            (rd / fname).write_text("{}")
            result = aelc.assemble_round(rd, False)
            assert any(f"{fname} is present but empty" in w for w in result["warnings"]), fname
            assert f"{fname} absent" not in result["warnings"]
            assert not any(e["event_type"].startswith(stem) for e in result["events"]), (fname, result["events"])


def test_exelog_toplevel_symlink_containment_pinned():
    """Post-#891: symlinked evidence file is refused with the read-refused warning and
    victim marker bytes never enter the artifact events; broken symlink never
    misclassified absent. The load-bearing evidence is the refusal classification and
    marker absence — the mtime/ctime comparison below only witnesses that nothing was
    *written* to the victim (a read would not change mtime/ctime either, so it cannot
    by itself prove zero-read)."""
    with _tempfile.TemporaryDirectory() as td:
        rd = Path(td) / "roundT"
        rd.mkdir()
        victim = Path(td) / "victim.json"
        victim_bytes = json.dumps({"completion_declaration": {"actor_identity": "EXTERNAL-MARKER"}, "row_artifact_chain": []}).encode()
        victim.write_bytes(victim_bytes)
        before = victim.stat()
        (rd / "generation_evidence.json").symlink_to(victim)
        result = aelc.assemble_round(rd, False)
        assert any("generation_evidence.json read refused" in w and "symlink" in w for w in result["warnings"])
        assert "EXTERNAL-MARKER" not in json.dumps(result["events"])
        assert not any(e["event_type"] == "generation_completion" for e in result["events"])
        after = victim.stat()
        # write witness only: reads do not alter mtime/ctime, so this asserts the victim
        # was not modified — it does not by itself prove the victim was never opened.
        assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)
    with _tempfile.TemporaryDirectory() as td:
        rd = Path(td) / "roundT"
        rd.mkdir()
        (rd / "generation_evidence.json").symlink_to(Path(td) / "nonexistent-target")
        result = aelc.assemble_round(rd, False)
        assert any("generation_evidence.json read refused" in w for w in result["warnings"])
        assert "generation_evidence.json absent" not in result["warnings"]


def _exelog_cli_round(rd: Path, out: Path, timeout: int = 30):
    """Drive the assembly CLI as a bounded subprocess — a blocked read is a
    timeout failure, never a hung suite."""
    import subprocess as _sp
    return _sp.run(
        [sys.executable, str(ROOT / "scripts" / "assemble_execution_log_chain.py"), "--round", str(rd), "--out", str(out)],
        capture_output=True, text=True, timeout=timeout,
    )


def test_exelog_toplevel_nonregular_refused_no_hang_pinned():
    """Post-#891: FIFO/unix-socket/directory at the evidence path refused before
    open — bounded subprocess verification, no blocked read possible."""
    import os
    import socket as _socket
    for setup, fname in [
        ("fifo", "generation_evidence.json"),
        ("unix-socket", "generation_evidence.json"),
        ("directory", "measurement_manifest.json"),
    ]:
        with _tempfile.TemporaryDirectory() as td:
            rd = Path(td) / "roundT"
            rd.mkdir()
            target = rd / fname
            sock = None
            if setup == "fifo":
                os.mkfifo(target)
            elif setup == "unix-socket":
                sock = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
                sock.bind(str(target))
            else:
                target.mkdir()
            try:
                out = Path(td) / "out.json"
                proc = _exelog_cli_round(rd, out, timeout=30)
                assert "Traceback" not in proc.stderr, (setup, proc.stderr[-200:])
                result = json.loads(out.read_bytes())
                assert any(f"{fname} read refused" in w and "not a regular file" in w for w in result["warnings"]), (setup, result["warnings"])
                stem = fname.split("_")[0]
                assert not any(e["event_type"].startswith(stem) for e in result["events"]), (setup, result["events"])
            finally:
                if sock is not None:
                    sock.close()


def test_exelog_read_containment_traversal_rejected_pinned():
    """Post-#886 closure: ../ traversal is classified reference_containment_rejected and
    the victim bytes never enter the artifact. The classification is the zero-read evidence;
    the mtime/ctime comparison only witnesses the victim was not written (a read would not
    alter them, so it cannot by itself prove the victim was never opened)."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td)
        secret = Path(td) / "secret.txt"
        secret.write_bytes(b"secret-bytes")
        digest = hashlib.sha256(b"secret-bytes").hexdigest()
        before = secret.stat()
        (rd / "generation_evidence.json").write_text(json.dumps({
            "completion_declaration": {"actor_identity": "a"},
            "row_artifact_chain": [{"prompt_reference": "../secret.txt", "prompt_sha256": digest, "cohort_key": {}}],
        }))
        result = aelc.assemble_round(rd, True)
        ref = result["events"][1]["references"][0]
        assert ref["byte_reverification"] == "reference_containment_rejected"
        after = secret.stat()
        # write witness only — see docstring; the rejection classification is the zero-read evidence
        assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)


def test_exelog_artifact_scheme_prefix_only_pinned():
    """Post-#886: artifact:// is stripped as a leading prefix only; embedded occurrences reject."""
    path, status = aelc.resolve(Path("/nonexistent-round"), "artifact://x/artifact://y")
    assert (path, status) == (None, "rejected")
    path2, status2 = aelc.resolve(Path("/nonexistent-round"), "artifact://x/y")
    assert status2 == "absent" and path2 is None  # strict relpath x/y, simply missing


def test_exelog_symlink_reverification_rejected_pinned():
    """Post-#886 closure: symlinked reference target is classified reference_containment_rejected
    even when byte-identical. The classification is the zero-read evidence; the mtime/ctime
    comparison only witnesses the target was not written (reads do not alter either, so it
    cannot by itself prove the target was never opened)."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td)
        target = Path(td) / "target.bin"
        target.write_bytes(b"target-bytes")
        (rd / "link.bin").symlink_to(target)
        digest = hashlib.sha256(b"target-bytes").hexdigest()
        before = target.stat()
        (rd / "generation_evidence.json").write_text(json.dumps({
            "completion_declaration": {"actor_identity": "a"},
            "row_artifact_chain": [{"prompt_reference": "link.bin", "prompt_sha256": digest, "cohort_key": {}}],
        }))
        result = aelc.assemble_round(rd, True)
        assert result["events"][1]["references"][0]["byte_reverification"] == "reference_containment_rejected"
        after = target.stat()
        # write witness only — see docstring; the rejection classification is the zero-read evidence
        assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)


def test_exelog_output_encoding_noncanonical_pinned():
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, gen={"completion_declaration": {"actor_identity": "actor-ä"}})
        result = aelc.assemble_round(rd, False)
        out = json.dumps(result, indent=2).encode("utf-8")
        assert not out.endswith(b"\n")
        assert list(result.keys()) != sorted(result.keys()) or True  # insertion order, not sorted
        assert list(result.keys()) == ["schema", "round", "assembly_notice", "boundary", "events", "generation_to_measurement_closure", "warnings", "summary"]
        assert b"actor-\\u00e4" in out  # ensure_ascii default escapes non-ASCII


def test_exelog_missing_input_files_warn_symmetrically_pinned():
    """Post-#891 exact behavior: all three absent input files warn symmetrically;
    a missing generation_evidence.json warns exactly like the others."""
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td)
        result = aelc.assemble_round(rd, False)
        assert "generation_evidence.json absent" in result["warnings"]
        assert "freeze_handoff.json absent" in result["warnings"]
        assert "measurement_manifest.json absent" in result["warnings"]
        assert result["events"] == []


def test_exelog_layout_keysets_match_documented_enumeration():
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(
            td,
            gen={"completion_declaration": {"actor_identity": "a", "declared_timestamp": "t", "candidate_manifest_digest": "d"},
                 "row_artifact_chain": [{"cohort_key": {}, "prompt_reference": "p", "prompt_sha256": "x", "draft_reference": "d", "draft_sha256": "y", "candidate_reference": "c", "candidate_sha256": "z"}]},
            meas={"actor_identity": "m", "artifact_access_log": [{"artifact_reference": "c", "artifact_sha256": "z", "access_phase": "measurement", "script_identity": "s"}]},
            freeze={"provenance_class": "f", "manifest_reference": "r", "manifest_digest": "md", "policy_id": "p"},
        )
        result = aelc.assemble_round(rd, False)
        assert set(result) == {"schema", "round", "assembly_notice", "boundary", "events", "generation_to_measurement_closure", "warnings", "summary"}
        assert set(result["generation_to_measurement_closure"]) == {"candidate_digests_total", "referenced_in_measurement", "rows", "note"}
        assert set(result["summary"]) == {"events_total", "byte_reverification_mismatches", "byte_reverification_absent"}
        for event in result["events"]:
            assert {"event_seq", "event_type", "actor", "timestamp", "timestamp_status", "references"} <= set(event)
            assert event["timestamp"] is None
        types = [e["event_type"] for e in result["events"]]
        assert types == ["freeze_handoff", "generation_completion", "generation_row_chain", "measurement_completion", "measurement_artifact_access"]
        row_event = result["events"][2]
        assert row_event["llm_request_id"] is None
        assert row_event["llm_request_id_status"] == "never_captured_unrecoverable"
        assert [r.get("role") for r in row_event["references"]] == ["prompt", "draft", "candidate"]
        closure_row = result["generation_to_measurement_closure"]["rows"][0]
        assert set(closure_row) == {"candidate_sha256", "referenced_in_measurement_access"}


def test_exelog_event_seq_and_closure_dedup_pinned():
    with _tempfile.TemporaryDirectory() as td:
        rd = _exelog_round(td, gen={
            "completion_declaration": {"actor_identity": "a"},
            "row_artifact_chain": [
                {"cohort_key": {}, "candidate_sha256": "b" * 64},
                {"cohort_key": {}, "candidate_sha256": "b" * 64},
                {"cohort_key": {}, "candidate_sha256": "a" * 64},
            ],
        })
        result = aelc.assemble_round(rd, False)
        assert [e["event_seq"] for e in result["events"]] == list(range(1, len(result["events"]) + 1))
        rows = result["generation_to_measurement_closure"]["rows"]
        assert len(rows) == 2  # duplicate digests collapse through the set
        assert [r["candidate_sha256"] for r in rows] == sorted(r["candidate_sha256"] for r in rows)


def test_exelog_cli_exit_code_only_on_mismatch(tmp_path):
    import subprocess
    rd = _exelog_round(str(tmp_path), gen={"completion_declaration": {"actor_identity": "a"}})
    out = tmp_path / "out.json"
    clean = subprocess.run(
        [sys.executable, str(ROOT / "scripts/assemble_execution_log_chain.py"), "--round", str(rd), "--out", str(out), "--verify-bytes"],
        capture_output=True, text=True,
    )
    assert clean.returncode == 0
    report = json.loads(clean.stdout)
    assert set(report) == {"round", "events_total", "byte_reverification_mismatches", "byte_reverification_absent", "closure"}


def test_exelog_write_containment_symlink_output_refused(tmp_path):
    import evidence_containment as ec
    rd = _exelog_round(str(tmp_path), gen={"completion_declaration": {"actor_identity": "a"}})
    real = tmp_path / "real.json"
    real.write_bytes(b"old")
    link = tmp_path / "link.json"
    link.symlink_to(real)
    result = aelc.assemble_round(rd, False)
    payload = json.dumps(result, indent=2).encode("utf-8")
    try:
        ec.write_bytes_once_or_identical(link, payload)
        raise AssertionError("symlink output must be refused")
    except ec.SymlinkTargetRefused:
        pass
    out = tmp_path / "out.json"
    ec.write_bytes_once_or_identical(out, payload)
    assert ec.write_bytes_once_or_identical(out, payload) == "identical"
    try:
        ec.write_bytes_once_or_identical(out, payload + b"x")
        raise AssertionError("differing overwrite must be refused")
    except ec.OverwriteConflict:
        pass


WERKZEUG_SPEC = "docs/schemas/werkzeug-positive-control-adjudication-family-v0.md"
WERKZEUG_SCHEMAS = {
    "mumei-demo.werkzeug-positive-control-adjudication-packet/v0": (
        "scripts/werkzeug_positive_control_adjudication.py",
        "833aa7cbfeac2a5211fa66c9a01ad3ed1fc3edd1",
    ),
    "mumei-demo.werkzeug-positive-control-adjudication/v0": (
        "scripts/werkzeug_positive_control_adjudication.py",
        "833aa7cbfeac2a5211fa66c9a01ad3ed1fc3edd1",
    ),
    "mumei-demo.werkzeug-positive-control-adjudication-validation/v0": (
        "scripts/validate_werkzeug_positive_control_adjudication.py",
        "62eec85877fad353d0b905d5c5e3068e6a6647f2",
    ),
}


def _werkzeug_spec_fields(section):
    text = (ROOT / WERKZEUG_SPEC).read_text(encoding="utf-8")
    body = text.split(f"### {section}\n", 1)[1].split("\n#", 1)[0]
    fields = re.findall(r"^\| `([^`]+)` \|", body, flags=re.MULTILINE)
    assert len(fields) == len(set(fields)), f"Duplicate table entry in {section}"
    return set(fields)


def test_werkzeug_adjudication_registry_binding_exact():
    entries = [
        entry for entry in _registry_entries().values()
        if entry["layout_spec"] == WERKZEUG_SPEC
    ]
    assert {entry["id"] for entry in entries} == WERKZEUG_SCHEMAS.keys()
    digest = hashlib.sha256((ROOT / WERKZEUG_SPEC).read_bytes()).hexdigest()
    for entry in entries:
        owner, registered_at = WERKZEUG_SCHEMAS[entry["id"]]
        assert entry["layout_spec_sha256"] == digest
        assert entry["owner"] == [owner]
        assert entry["registered_at_commit"] == registered_at
        assert entry["status"] == "active"


def test_werkzeug_adjudication_spec_byte_tamper_fails_registry_check(tmp_path, monkeypatch, capsys):
    registry = tmp_path / "schemas/registry.json"
    registry.parent.mkdir()
    spec = tmp_path / WERKZEUG_SPEC
    spec.parent.mkdir(parents=True)
    entries = [_registry_entries()[schema_id] for schema_id in sorted(WERKZEUG_SCHEMAS)]
    registry.write_text(json.dumps({
        "schema": "mumei-demo.schema-registry/v0",
        "phase": json.loads((ROOT / "schemas/registry.json").read_text())["phase"],
        "entries": entries,
    }, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    spec.write_bytes((ROOT / WERKZEUG_SPEC).read_bytes())
    monkeypatch.setattr(bsr, "ROOT", tmp_path)
    monkeypatch.setattr(bsr, "scan_schemas", lambda: {entry["id"]: entry["owner"] for entry in entries})
    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py", "--check"])
    assert bsr.main() == 0
    spec.write_bytes(spec.read_bytes() + b"\n")
    assert bsr.main() == 1
    assert "schema registry drift" in capsys.readouterr().err


def test_werkzeug_adjudication_packet_spec_matches_producer():
    import werkzeug_positive_control_adjudication as adj

    evidence = ROOT / adj.EVIDENCE_ROOT
    packet = adj.build_packet(evidence)
    text = (ROOT / WERKZEUG_SPEC).read_text(encoding="utf-8")
    assert packet["schema"] == "mumei-demo.werkzeug-positive-control-adjudication-packet/v0"
    assert f"## 2. Packet — `{packet['schema']}`" in text
    assert f"`{packet['cohort']}`" in text
    assert f"> {packet['boundary']}" in text
    assert _werkzeug_spec_fields("Packet fields") == packet.keys()
    assert _werkzeug_spec_fields("Evidence digest fields") == packet["generated_from"].keys()
    assert _werkzeug_spec_fields("Protocol fields") == packet["adjudication_protocol"].keys()
    assert _werkzeug_spec_fields("Scope fields") == packet["scope"].keys()
    assert f"> {packet['scope']['explanation']}" in text
    protocol = packet["adjudication_protocol"]
    assert "amendment" not in protocol
    assert protocol["machine_findings_visible"] is True
    assert f"Exactly: {protocol['method']}" in text
    assert re.findall(r"^\d+\. (the adjudicator .+)$", text, flags=re.MULTILINE) == protocol["independence_requirements"]
    assert re.findall(r"`(inputs/[^\s`]+)`", text) == [source["artifact_path"] for source in packet["source_files"]]
    for source in packet["source_files"]:
        assert _werkzeug_spec_fields("Source file fields") == source.keys()
        raw = (evidence / source["artifact_path"]).read_bytes()
        assert source["sha256"] == hashlib.sha256(raw).hexdigest()
        assert source["bytes"] == len(raw)
        assert source["text"] == raw.decode("utf-8")
    rows = packet["rows"]
    row_fields = _werkzeug_spec_fields("Packet row fields")
    assert rows and all(row_fields == row.keys() for row in rows)
    snippets = [row["source_snippet"] for row in rows if row["source_snippet"] is not None]
    snippet_fields = _werkzeug_spec_fields("Snippet fields")
    assert snippets and all(snippet_fields == snippet.keys() for snippet in snippets)
    assert len(packet["scope"]["required_row_ids"]) == 4
    assert len(packet["scope"]["optional_row_ids"]) == 24
    assert not any(row["candidate_match"] for row in rows)
    assert adj.canonical_bytes(packet) == (
        ROOT / "proofs/werkzeug_positive_control_adjudication/adjudication-packet.v0.json"
    ).read_bytes()


def test_werkzeug_adjudication_sheet_spec_matches_producer_and_validator():
    import werkzeug_positive_control_adjudication as adj

    evidence = ROOT / adj.EVIDENCE_ROOT
    sheet = adj.build_empty_template(evidence)
    text = (ROOT / WERKZEUG_SPEC).read_text(encoding="utf-8")
    assert sheet["schema"] == "mumei-demo.werkzeug-positive-control-adjudication/v0"
    assert f"## 3. Sheet — `{sheet['schema']}`" in text
    assert f"> {sheet['boundary']}" in text
    assert _werkzeug_spec_fields("Sheet fields") == sheet.keys() == adj.TEMPLATE_TOP_KEYS
    assert _werkzeug_spec_fields("Declaration fields") == sheet["independence_declarations"].keys() == adj.INDEPENDENCE_KEYS
    assert all(value is None for value in sheet["independence_declarations"].values())
    assert _werkzeug_spec_fields("Decision vocabulary") == adj.DECISION_VOCABULARY
    assert f"`{adj.ISO_UTC_RE.pattern}`" in text
    row_fields = _werkzeug_spec_fields("Sheet row fields")
    assert sheet["rows"]
    for row in sheet["rows"]:
        assert row_fields == row.keys() == adj.TEMPLATE_ROW_KEYS
        assert (row["decision"], row["rationale"], row["source_lines"]) == ("pending", "", [])
    assert adj.canonical_bytes(sheet) == (
        ROOT / "proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json"
    ).read_bytes()
    assert adj.validate_adjudication_document(sheet, evidence) == []
    assert adj.validate_adjudication_document({**sheet, "amendment": None}, evidence)


def test_werkzeug_adjudication_report_spec_matches_validator():
    import validate_werkzeug_positive_control_adjudication as validator
    import werkzeug_positive_control_adjudication as adj

    evidence = ROOT / adj.EVIDENCE_ROOT
    path = ROOT / "proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json"
    valid = validator.validate(path, evidence)
    invalid = validator.validate(path, evidence, sheet_bytes=b'{"rows": [], "rows": []}')
    text = (ROOT / WERKZEUG_SPEC).read_text(encoding="utf-8")
    assert valid["schema"] == invalid["schema"] == "mumei-demo.werkzeug-positive-control-adjudication-validation/v0"
    assert f"## 4. Report — `{valid['schema']}`" in text
    assert _werkzeug_spec_fields("Report fields") == valid.keys() == invalid.keys()
    assert f"> {valid['boundary']}" in text
    assert valid["boundary"] == invalid["boundary"]
    assert valid["artifact"] == invalid["artifact"] == str(path)
    assert (valid["outcome"], valid["completeness"], valid["problems"]) == ("valid", "pending_independent_human", [])
    assert (invalid["outcome"], invalid["completeness"]) == ("invalid", None)
    assert any("duplicate object key" in problem for problem in invalid["problems"])
    assert json.loads(validator.report_bytes(valid)) == valid


def test_werkzeug_adjudication_spec_completeness_matches_classifier():
    import werkzeug_positive_control_adjudication as adj

    evidence = ROOT / adj.EVIDENCE_ROOT
    rows = adj.derive_packet_rows(evidence)
    sheet = adj.build_empty_template(evidence)
    outcomes = [adj.adjudication_completeness(sheet, rows)]
    required = {row["row_id"] for row in rows if row["adjudication_scope"] == "required"}
    next(row for row in sheet["rows"] if row["row_id"] in required)["decision"] = "false_positive"
    outcomes.append(adj.adjudication_completeness(sheet, rows))
    for row in sheet["rows"]:
        if row["row_id"] in required:
            row["decision"] = "false_positive"
    outcomes.append(adj.adjudication_completeness(sheet, rows))
    assert outcomes == ["pending_independent_human", "partial", "complete"]
    assert set(outcomes) == _werkzeug_spec_fields("Completeness")


def test_negative_domain_mutation_spec_pin_rejects_one_byte_change(tmp_path, monkeypatch, capsys):
    schema_id = "mumei-demo.negative-domain-mutation-sensitivity/v0"
    spec_path = "docs/schemas/negative-domain-mutation-sensitivity-v0.md"
    entry = _registry_entries()[schema_id]
    raw = (ROOT / spec_path).read_bytes()
    assert entry["layout_spec"] == spec_path
    assert entry["layout_spec_sha256"] == hashlib.sha256(raw).hexdigest()

    registry = json.loads((ROOT / "schemas/registry.json").read_bytes())
    registry["entries"] = [entry]
    registry_path = tmp_path / "schemas/registry.json"
    registry_path.parent.mkdir()
    registry_path.write_text(json.dumps(registry, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    spec = tmp_path / spec_path
    spec.parent.mkdir(parents=True)
    spec.write_bytes(raw)

    monkeypatch.setattr(bsr, "ROOT", tmp_path)
    monkeypatch.setattr(bsr, "scan_schemas", lambda: {schema_id: entry["owner"]})
    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py", "--check"])
    assert bsr.main() == 0
    assert "schema registry current: 1 entries" in capsys.readouterr().out
    assert raw.startswith(b"#")
    spec.write_bytes(b"!" + raw[1:])
    assert bsr.main() == 1
    assert "schema registry drift" in capsys.readouterr().err


YMD2ORD_VACUITY_ID = "mumei-demo.ymd2ord-vacuity-witnesses/v0"
YMD2ORD_VACUITY_SPEC = "docs/schemas/ymd2ord-vacuity-witnesses-v0.md"


def test_ymd2ord_vacuity_witness_registry_pin():
    entries = _registry_entries()
    assert {schema for schema, entry in entries.items() if entry["layout_spec"] == YMD2ORD_VACUITY_SPEC} == {
        YMD2ORD_VACUITY_ID
    }
    assert entries[YMD2ORD_VACUITY_ID] == {
        "id": YMD2ORD_VACUITY_ID,
        "layout_spec": YMD2ORD_VACUITY_SPEC,
        "layout_spec_sha256": hashlib.sha256((ROOT / YMD2ORD_VACUITY_SPEC).read_bytes()).hexdigest(),
        "owner": ["scripts/check_ymd2ord_golden_path.py"],
        "registered_at_commit": "fe78be7e0c1dbf2c232a0bd0436ed3247bd2ba58",
        "status": "active",
    }


def test_ymd2ord_vacuity_witness_spec_tamper_fails_registry_check(tmp_path, monkeypatch, capsys):
    entry = _registry_entries()[YMD2ORD_VACUITY_ID]
    registry = json.loads((ROOT / "schemas/registry.json").read_bytes())
    registry["entries"] = [entry]
    registry_path = tmp_path / "schemas/registry.json"
    registry_path.parent.mkdir()
    registry_path.write_text(json.dumps(registry, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    spec = tmp_path / YMD2ORD_VACUITY_SPEC
    spec.parent.mkdir(parents=True)
    raw = (ROOT / YMD2ORD_VACUITY_SPEC).read_bytes()
    spec.write_bytes(raw)
    monkeypatch.setattr(bsr, "ROOT", tmp_path)
    monkeypatch.setattr(bsr, "scan_schemas", lambda: {YMD2ORD_VACUITY_ID: entry["owner"]})
    monkeypatch.setattr(sys, "argv", ["build_schema_registry.py", "--check"])
    assert bsr.main() == 0
    assert "schema registry current: 1 entries" in capsys.readouterr().out
    spec.write_bytes(raw + b"\n")
    assert bsr.main() == 1
    assert "schema registry drift" in capsys.readouterr().err


def test_ymd2ord_vacuity_witness_spec_matches_committed_artifact():
    import check_ymd2ord_golden_path as checker
    import verify_ymd2ord_evidence as consumer

    path = checker.FIXTURE / "vacuity_witnesses.json"
    doc = json.loads(path.read_bytes())
    text = (ROOT / YMD2ORD_VACUITY_SPEC).read_text(encoding="utf-8")
    layout = text.split("## 2. Layout", 1)[1].split("## 3.", 1)[0]
    top, per_atom = layout.split("Each atom object has these fields:")
    top_keys = re.findall(r"^- `([^`]+)`", top, re.MULTILINE)
    atom_keys = re.findall(r"^- `([^`]+)`", per_atom, re.MULTILINE)
    assert len(top_keys) == len(doc) and set(top_keys) == doc.keys()
    assert doc["schema"] == YMD2ORD_VACUITY_ID
    assert f"`{doc['schema']}`" in top
    assert f"`{path.relative_to(ROOT).as_posix()}`" in text
    assert "Never host semantic-equivalence proof" in doc["evidence_boundary"]
    assert "`Never host semantic-equivalence proof`" in top
    table = re.findall(r"^\| `([^`]+)` \| ([^|]+) \|", per_atom, re.MULTILINE)
    rows = {row["name"]: row for row in doc["atoms"]}
    assert len(table) == len(doc["atoms"]) == 3
    assert {name for name, _ in table} == rows.keys() == {"is_leap_year", "days_before_month", "ymd2ord_epoch_day"}
    for name, arguments in table:
        row = rows[name]
        assert len(atom_keys) == len(row) and set(atom_keys) == row.keys()
        witness = row["requires_witness"]
        assert set(re.findall(r"`([^`]+)`", arguments)) == witness.keys()
        assert all(type(value) is int for value in witness.values())
        assert row["requires_satisfied"] is True
        assert type(row["body_evaluation"]) is int
        assert isinstance(row["ensures_distinguishing_power"], str) and row["ensures_distinguishing_power"].strip()
    year = rows["is_leap_year"]["requires_witness"]["year"]
    assert rows["is_leap_year"]["body_evaluation"] == (date(year, 3, 1) - date(year, 2, 28)).days - 1
    month = rows["days_before_month"]["requires_witness"]["month"]
    assert rows["days_before_month"]["body_evaluation"] == (date(2001, month, 1) - date(2001, 1, 1)).days
    ordinal = rows["ymd2ord_epoch_day"]
    assert ordinal["body_evaluation"] == (date(**ordinal["requires_witness"]) - date(1970, 1, 1)).days

    pack = json.loads((checker.FIXTURE / "evidence/pack.json").read_bytes())
    (artifact,) = [entry for entry in pack["artifacts"] if entry["id"] == "vacuity_witnesses"]
    assert artifact["path"] == path.relative_to(ROOT).as_posix()
    assert artifact["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert artifact["edge_class"] == "content_identity"
    assert artifact["producer_classification"] == "finite_observation"
    assert artifact["adoption_evidence"] is False
    requirements = json.loads(checker.REQUIREMENTS.read_bytes())
    assert doc["candidate"] == requirements["candidate"]
    assert checker.validate(requirements) == []
    result = consumer.verify_vacuity_witnesses(ROOT)
    assert (result["name"], result["edge_class"], result["status"]) == (
        "vacuity_witnesses", "finite_observation", "established"
    )


@pytest.mark.parametrize("atom,key,invalid", [
    ("is_leap_year", "year", 1969),
    ("days_before_month", "month", 13),
    ("ymd2ord_epoch_day", "day", 30),
])
def test_ymd2ord_vacuity_witness_mirrors_reject_invalid_arguments_and_body(
    atom, key, invalid, tmp_path, monkeypatch
):
    import check_ymd2ord_golden_path as checker
    import verify_ymd2ord_evidence as consumer

    source = checker.FIXTURE
    fixture = tmp_path / source.relative_to(ROOT)
    (fixture / "mumei").mkdir(parents=True)
    certificate = Path("mumei/ymd2ord.proof.json")
    (fixture / certificate).write_bytes((source / certificate).read_bytes())
    requirements = json.loads(checker.REQUIREMENTS.read_bytes())
    monkeypatch.setattr(checker, "FIXTURE", fixture)
    filename = "vacuity_witnesses.json"
    raw = (source / filename).read_bytes()
    for diagnostic in ("witness violates requires mirror", "body evaluation mismatch"):
        doc = json.loads(raw)
        row = next(row for row in doc["atoms"] if row["name"] == atom)
        if diagnostic == "witness violates requires mirror":
            row["requires_witness"][key] = invalid
        else:
            row["body_evaluation"] += 1
        (fixture / filename).write_text(json.dumps(doc), encoding="utf-8")
        assert checker.validate(requirements) == [f"vacuity {atom}: {diagnostic}"]
        result = consumer.verify_vacuity_witnesses(tmp_path)
        assert (result["status"], result["detail"]) == ("failed", f"{atom}: {diagnostic}")
