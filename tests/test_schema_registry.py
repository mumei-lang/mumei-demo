"""phase-1 schema registry tests — inventory integrity, never enforcement."""
import hashlib
import json
import sys
from pathlib import Path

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
