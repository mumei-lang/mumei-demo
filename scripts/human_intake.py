#!/usr/bin/env python3
"""I1 core human intake: challenge/capture/validation/provenance state machine.

Direct identity materialization only — raw judgment bytes must already be the
exact canonical sheet bytes. No wizard, channel adapters, mediated mappers,
API retrieval, publication, or scoring integration. stdout is always strict
JSON and never contains raw answer content.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import math
import os
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evidence_containment as ec  # noqa: E402

CHALLENGE_SCHEMA = "mumei-demo.human-intake-challenge/v0"
CAPTURE_SCHEMA = "mumei-demo.human-intake-capture/v0"
VALIDATION_SCHEMA = "mumei-demo.human-intake-validation/v0"
PROVENANCE_SCHEMA = "mumei-demo.human-intake-provenance/v0"
ATTESTATION_SCHEMA = "mumei-demo.human-intake-attestation/v0"
BOUND_ATTESTATION_SCHEMA = "mumei-demo.human-intake-attestation/v1"

ATTESTATION_DECLARATION = (
    "I am the human reviewer named here; I independently made the judgments in the identified sheet; "
    "I attest the displayed sheet digest and challenge nonce; machine output did not decide for me."
)

BOUNDARY = (
    "human intake provenance only — channel attribution and process evidence, never proof of humanity, "
    "independence, verdict truth, approval, correctness, adequacy, or production acceptance"
)

RELEASE_DECISION = "release-decision"
WORKFLOWS = ("track-a", "t7c2", "starlette-positive-control", "werkzeug-positive-control", RELEASE_DECISION)
SHEET_KINDS = ("blinded-verdicts", "finding-adjudications", "reviewer-verdicts", "positive-control-adjudication", RELEASE_DECISION)
REVIEW_STAGES = ("blinded", "unblinded-adjudication", "single-stage")
CHANNELS = ("manual-terminal", "private-file", "devin-chat", "github-issue-comment", "github-pr-comment", "ai-agent-relay", "other-documented")
CAPTURE_METHODS = ("direct-entry", "copy-paste-human", "file-receive", "platform-export", "manual-transcription", "agent-transcription")
EVIDENCE_STRENGTHS = ("direct-human-terminal", "platform-account-observed", "agent-relayed-assertion", "weak-claimed", "unknown")
MEDIATOR_TYPES = ("none", "human-transcriber", "ai-agent", "tool-assisted")
TERMINAL_STATES = ("sealed", "validation_failed", "rejected_ineligible", "quarantined")
SYNTHETIC_TOKENS = {"ai", "auto", "bot", "claude", "devin", "gpt", "llm", "model", "synthetic"}

MAX_RAW_BYTES = 1048576  # 1 MiB decoded cap
COMPLETION_SHEET_FILENAME = "completion-sheet.json"

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


# ---------- strict JSON ----------

def _reject_constant(value):
    raise ValueError(f"non-finite constant rejected: {value}")


def _strict_object_pairs(pairs):
    seen = set()
    out = {}
    for key, val in pairs:
        if key in seen:
            raise ValueError(f"duplicate object key rejected: {key}")
        seen.add(key)
        out[key] = val
    return out


def _strict_float(literal):
    value = float(literal)
    if not math.isfinite(value):
        raise ValueError(f"overflowing numeric literal rejected: {literal}")
    return value


def strict_json_loads(text):
    """Strict JSON: duplicate object keys, non-finite constants, and numeric
    literals overflowing float range (``1e999`` → inf) are all rejected —
    an overflowed number is never silently coerced to infinity."""
    return json.loads(
        text,
        object_pairs_hook=_strict_object_pairs,
        parse_constant=_reject_constant,
        parse_float=_strict_float,
    )


def strict_json_bytes(raw: bytes):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("artifact bytes are not strict UTF-8") from exc
    return strict_json_loads(text)


def canonical_bytes(obj) -> bytes:
    """Canonical artifact byte encoding: UTF-8 JSON, insertion key order,
    two-space indentation, LF line endings, one final LF."""
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_strict_timestamp(value):
    """Real-calendar strict UTC timestamp; returns datetime or None."""
    if not isinstance(value, str) or not TS_RE.match(value):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def pseudonym_problem(value) -> str | None:
    if not isinstance(value, str) or not value:
        return "reviewer_pseudonym must be a non-empty string"
    if value != value.strip():
        return "reviewer_pseudonym must not have leading/trailing whitespace"
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", value.lower()) if tok]
    if any(tok in SYNTHETIC_TOKENS for tok in tokens):
        return "reviewer_pseudonym rejected by automated/synthetic token guardrail"
    return None


# ---------- artifact validators (return problem lists) ----------

def _exact_keys(obj, expected, label):
    problems = []
    if not isinstance(obj, dict):
        return [f"{label}: object required"]
    keys = set(obj)
    missing = set(expected) - keys
    extra = keys - set(expected)
    if missing:
        problems.append(f"{label}: missing keys {sorted(missing)}")
    if extra:
        problems.append(f"{label}: unknown keys {sorted(extra)}")
    return problems


def _sha256_field(obj, key, label, problems, allow_null=False):
    val = obj.get(key)
    if allow_null and val is None:
        return
    if not isinstance(val, str) or not SHA256_RE.match(val):
        problems.append(f"{label}.{key}: lowercase 64-hex sha256 required")


def _timestamp_field(obj, key, label, problems):
    if parse_strict_timestamp(obj.get(key)) is None:
        problems.append(f"{label}.{key}: strict real-calendar UTC timestamp required")


def validate_challenge(obj, now=None):
    problems = _exact_keys(obj, (
        "schema", "intake_session_id", "workflow", "sheet_kind", "review_stage",
        "reviewer_pseudonym", "cohort_binding_sha256", "challenge_nonce",
        "prior_stage_provenance_sha256", "issued_at_utc", "privacy_class", "boundary",
    ), "challenge")
    if problems:
        return problems
    if obj["schema"] != CHALLENGE_SCHEMA:
        problems.append("challenge.schema: exact schema mismatch")
    if not isinstance(obj["intake_session_id"], str) or not HEX32_RE.match(obj["intake_session_id"]):
        problems.append("challenge.intake_session_id: lowercase 32-hex required")
    if obj["workflow"] not in WORKFLOWS:
        problems.append("challenge.workflow: enum violation")
    if obj["sheet_kind"] not in SHEET_KINDS:
        problems.append("challenge.sheet_kind: enum violation")
    if obj["review_stage"] not in REVIEW_STAGES:
        problems.append("challenge.review_stage: enum violation")
    pseud_problem = pseudonym_problem(obj["reviewer_pseudonym"])
    if pseud_problem:
        problems.append(f"challenge.{pseud_problem}")
    _sha256_field(obj, "cohort_binding_sha256", "challenge", problems)
    if not isinstance(obj["challenge_nonce"], str) or not HEX32_RE.match(obj["challenge_nonce"]):
        problems.append("challenge.challenge_nonce: lowercase 32-hex required")
    prior = obj["prior_stage_provenance_sha256"]
    if prior is not None and (not isinstance(prior, str) or not SHA256_RE.match(prior)):
        problems.append("challenge.prior_stage_provenance_sha256: sha256 or null required")
    _timestamp_field(obj, "issued_at_utc", "challenge", problems)
    if obj["privacy_class"] != "private":
        problems.append("challenge.privacy_class: exact 'private' required")
    if obj["boundary"] != BOUNDARY:
        problems.append("challenge.boundary: exact boundary string required")
    # workflow/sheet/stage compatibility, exact
    workflow, stage, kind = obj["workflow"], obj["review_stage"], obj["sheet_kind"]
    compatible = False
    if workflow == "track-a" and stage == "blinded":
        compatible = kind == "blinded-verdicts"
    elif workflow == "track-a" and stage == "unblinded-adjudication":
        compatible = kind == "finding-adjudications" and prior is not None
    elif workflow == "t7c2":
        compatible = stage == "single-stage" and kind == "reviewer-verdicts"
    elif workflow in ("starlette-positive-control", "werkzeug-positive-control"):
        compatible = stage == "single-stage" and kind == "positive-control-adjudication"
    elif workflow == RELEASE_DECISION:
        compatible = stage == "single-stage" and kind == RELEASE_DECISION
    if workflow in WORKFLOWS and stage in REVIEW_STAGES and kind in SHEET_KINDS and not compatible:
        problems.append("challenge: workflow/sheet-kind/review-stage combination incompatible")
    if workflow == "track-a" and stage == "blinded" and prior is not None:
        problems.append("challenge: blinded track-a requires null prior provenance")
    if stage == "single-stage" and prior is not None:
        problems.append("challenge: single-stage requires null prior provenance")
    # clock guardrail
    issued = parse_strict_timestamp(obj.get("issued_at_utc"))
    if issued is not None and now is not None and issued > now:
        problems.append("challenge.issued_at_utc: timestamp in the future")
    return problems


def validate_capture(obj, now=None):
    problems = _exact_keys(obj, (
        "schema", "intake_session_id", "capture_index", "purpose", "channel",
        "raw_content_base64", "raw_content_sha256", "raw_content_byte_count",
        "captured_at_utc", "capture_method", "channel_actor", "challenge_nonce",
        "mediation", "privacy_class", "boundary",
    ), "capture")
    if problems:
        return problems
    if obj["schema"] != CAPTURE_SCHEMA:
        problems.append("capture.schema: exact schema mismatch")
    if not isinstance(obj["intake_session_id"], str) or not HEX32_RE.match(obj["intake_session_id"]):
        problems.append("capture.intake_session_id: lowercase 32-hex required")
    if not isinstance(obj["capture_index"], int) or isinstance(obj["capture_index"], bool) or obj["capture_index"] < 1:
        problems.append("capture.capture_index: positive integer required")
    if obj["purpose"] not in ("judgment-answer", "attestation"):
        problems.append("capture.purpose: enum violation")
    if obj["channel"] not in CHANNELS:
        problems.append("capture.channel: enum violation")
    raw_b64 = obj["raw_content_base64"]
    decoded = None
    if not isinstance(raw_b64, str) or not raw_b64 or re.search(r"\s", raw_b64):
        problems.append("capture.raw_content_base64: non-empty whitespace-free base64 string required")
    else:
        try:
            decoded = base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError):
            problems.append("capture.raw_content_base64: does not decode as standard base64")
    if decoded is not None:
        if not (1 <= len(decoded) <= MAX_RAW_BYTES):
            problems.append("capture.raw_content_byte_count: decoded size outside 1..1048576")
        if obj["raw_content_byte_count"] != len(decoded):
            problems.append("capture.raw_content_byte_count: exact decoded byte length mismatch")
        if obj["raw_content_sha256"] != sha256_hex(decoded):
            problems.append("capture.raw_content_sha256: digest of decoded bytes mismatch")
    if not isinstance(obj["raw_content_byte_count"], int) or isinstance(obj["raw_content_byte_count"], bool):
        problems.append("capture.raw_content_byte_count: integer required")
    if not isinstance(obj["raw_content_sha256"], str) or not SHA256_RE.match(obj["raw_content_sha256"]):
        problems.append("capture.raw_content_sha256: lowercase 64-hex required")
    _timestamp_field(obj, "captured_at_utc", "capture", problems)
    if obj["capture_method"] not in CAPTURE_METHODS:
        problems.append("capture.capture_method: enum violation")
    # channel_actor exact keys
    actor = obj["channel_actor"]
    actor_problems = _exact_keys(actor, ("claimed_reviewer_pseudonym", "platform_actor", "evidence_strength", "notes"), "capture.channel_actor")
    problems.extend(actor_problems)
    if not actor_problems:
        if not isinstance(actor["claimed_reviewer_pseudonym"], str) or not actor["claimed_reviewer_pseudonym"]:
            problems.append("capture.channel_actor.claimed_reviewer_pseudonym: non-empty string required")
        if actor["platform_actor"] is not None and not isinstance(actor["platform_actor"], str):
            problems.append("capture.channel_actor.platform_actor: string or null required")
        if actor["evidence_strength"] not in EVIDENCE_STRENGTHS:
            problems.append("capture.channel_actor.evidence_strength: enum violation")
        if not isinstance(actor["notes"], str):
            problems.append("capture.channel_actor.notes: string required")
    # mediation exact keys
    mediation = obj["mediation"]
    med_problems = _exact_keys(mediation, ("mediated", "mediator_type", "mediator_identity", "mediation_description"), "capture.mediation")
    problems.extend(med_problems)
    if not med_problems:
        if not isinstance(mediation["mediated"], bool):
            problems.append("capture.mediation.mediated: boolean required")
        if mediation["mediator_type"] not in MEDIATOR_TYPES:
            problems.append("capture.mediation.mediator_type: enum violation")
        if not isinstance(mediation["mediator_identity"], str):
            problems.append("capture.mediation.mediator_identity: string required")
        if not isinstance(mediation["mediation_description"], str):
            problems.append("capture.mediation.mediation_description: string required")
        if mediation["mediated"] is False:
            if mediation["mediator_type"] != "none":
                problems.append("capture.mediation: unmediated requires mediator_type none")
            if mediation["mediator_identity"] or mediation["mediation_description"]:
                problems.append("capture.mediation: unmediated requires empty identity and description")
        if mediation["mediated"] is True:
            if mediation["mediator_type"] == "none":
                problems.append("capture.mediation: mediated requires non-none mediator_type")
            if not mediation["mediator_identity"] or not mediation["mediation_description"]:
                problems.append("capture.mediation: mediated requires non-empty identity and description")
    if obj["channel"] == "ai-agent-relay":
        med = obj["mediation"]
        if isinstance(med, dict) and (med.get("mediated") is not True or med.get("mediator_type") != "ai-agent"):
            problems.append("capture: ai-agent-relay channel requires mediated ai-agent mediation")
    if obj["channel"] == "other-documented":
        actor_notes = obj["channel_actor"].get("notes") if isinstance(obj["channel_actor"], dict) else ""
        med_desc = obj["mediation"].get("mediation_description") if isinstance(obj["mediation"], dict) else ""
        if not actor_notes and not med_desc:
            problems.append("capture: other-documented channel requires non-empty notes or mediation_description")
    if not isinstance(obj["challenge_nonce"], str) or not HEX32_RE.match(obj["challenge_nonce"]):
        problems.append("capture.challenge_nonce: lowercase 32-hex required")
    if obj["privacy_class"] != "private":
        problems.append("capture.privacy_class: exact 'private' required")
    if obj["boundary"] != BOUNDARY:
        problems.append("capture.boundary: exact boundary string required")
    captured = parse_strict_timestamp(obj.get("captured_at_utc"))
    if captured is not None and now is not None and captured > now:
        problems.append("capture.captured_at_utc: timestamp in the future")
    return problems


def validate_validation(obj, now=None):
    problems = _exact_keys(obj, (
        "schema", "intake_session_id", "validation_index", "subject_kind", "subject_sha256",
        "validator_name", "validator_script_sha256", "validator_report_sha256",
        "outcome", "problems", "validated_at_utc", "privacy_class", "boundary",
    ), "validation")
    if problems:
        return problems
    if obj["schema"] != VALIDATION_SCHEMA:
        problems.append("validation.schema: exact schema mismatch")
    if not isinstance(obj["intake_session_id"], str) or not HEX32_RE.match(obj["intake_session_id"]):
        problems.append("validation.intake_session_id: lowercase 32-hex required")
    if not isinstance(obj["validation_index"], int) or isinstance(obj["validation_index"], bool) or obj["validation_index"] < 1:
        problems.append("validation.validation_index: positive integer required")
    if obj["subject_kind"] != "canonical-sheet":
        problems.append("validation.subject_kind: exact 'canonical-sheet' required")
    _sha256_field(obj, "subject_sha256", "validation", problems)
    if not isinstance(obj["validator_name"], str) or not obj["validator_name"]:
        problems.append("validation.validator_name: non-empty string required")
    _sha256_field(obj, "validator_script_sha256", "validation", problems, allow_null=True)
    _sha256_field(obj, "validator_report_sha256", "validation", problems)
    if obj["outcome"] not in ("valid", "invalid", "not_established"):
        problems.append("validation.outcome: enum violation")
    if not isinstance(obj["problems"], list) or any(not isinstance(x, str) for x in obj["problems"]):
        problems.append("validation.problems: list of strings required")
    if obj["outcome"] == "valid" and obj["problems"] != []:
        problems.append("validation: outcome valid requires empty problems")
    _timestamp_field(obj, "validated_at_utc", "validation", problems)
    if obj["privacy_class"] != "private":
        problems.append("validation.privacy_class: exact 'private' required")
    if obj["boundary"] != BOUNDARY:
        problems.append("validation.boundary: exact boundary string required")
    validated = parse_strict_timestamp(obj.get("validated_at_utc"))
    if validated is not None and now is not None and validated > now:
        problems.append("validation.validated_at_utc: timestamp in the future")
    return problems


def validate_provenance(obj, now=None):
    problems = _exact_keys(obj, (
        "schema", "intake_session_id", "workflow", "sheet_kind", "review_stage",
        "reviewer_pseudonym", "cohort_binding_sha256", "challenge_artifact_sha256",
        "answer_capture_artifact_sha256s", "selected_answer_capture_sha256",
        "canonical_sheet_sha256", "canonical_sheet_byte_count", "validation_artifact_sha256s",
        "attestation_capture_artifact_sha256", "terminal_state", "terminal_at_utc",
        "terminal_reason", "privacy_class", "boundary",
    ), "provenance")
    if problems:
        return problems
    if obj["schema"] != PROVENANCE_SCHEMA:
        problems.append("provenance.schema: exact schema mismatch")
    if not isinstance(obj["intake_session_id"], str) or not HEX32_RE.match(obj["intake_session_id"]):
        problems.append("provenance.intake_session_id: lowercase 32-hex required")
    for key in ("workflow", "sheet_kind", "review_stage"):
        enums = {"workflow": WORKFLOWS, "sheet_kind": SHEET_KINDS, "review_stage": REVIEW_STAGES}
        if obj[key] not in enums[key]:
            problems.append(f"provenance.{key}: enum violation")
    if not isinstance(obj["reviewer_pseudonym"], str) or not obj["reviewer_pseudonym"]:
        problems.append("provenance.reviewer_pseudonym: non-empty string required")
    _sha256_field(obj, "cohort_binding_sha256", "provenance", problems)
    _sha256_field(obj, "challenge_artifact_sha256", "provenance", problems)
    if not isinstance(obj["answer_capture_artifact_sha256s"], list) or any(
        not isinstance(x, str) or not SHA256_RE.match(x) for x in obj["answer_capture_artifact_sha256s"]
    ):
        problems.append("provenance.answer_capture_artifact_sha256s: list of sha256 required")
    _sha256_field(obj, "selected_answer_capture_sha256", "provenance", problems, allow_null=True)
    _sha256_field(obj, "canonical_sheet_sha256", "provenance", problems, allow_null=True)
    count = obj["canonical_sheet_byte_count"]
    if count is not None and (not isinstance(count, int) or isinstance(count, bool) or count < 1):
        problems.append("provenance.canonical_sheet_byte_count: positive integer or null required")
    if not isinstance(obj["validation_artifact_sha256s"], list) or any(
        not isinstance(x, str) or not SHA256_RE.match(x) for x in obj["validation_artifact_sha256s"]
    ):
        problems.append("provenance.validation_artifact_sha256s: list of sha256 required")
    _sha256_field(obj, "attestation_capture_artifact_sha256", "provenance", problems, allow_null=True)
    if obj["terminal_state"] not in TERMINAL_STATES:
        problems.append("provenance.terminal_state: enum violation")
    _timestamp_field(obj, "terminal_at_utc", "provenance", problems)
    if not isinstance(obj["terminal_reason"], str):
        problems.append("provenance.terminal_reason: string required")
    if obj["privacy_class"] != "private":
        problems.append("provenance.privacy_class: exact 'private' required")
    if obj["boundary"] != BOUNDARY:
        problems.append("provenance.boundary: exact boundary string required")
    # terminal-state composition rules
    state = obj["terminal_state"]
    if state == "sealed":
        if obj["canonical_sheet_sha256"] is None or obj["canonical_sheet_byte_count"] is None:
            problems.append("provenance: sealed requires non-null sheet digest and byte count")
        if obj["selected_answer_capture_sha256"] is None:
            problems.append("provenance: sealed requires selected answer capture")
        if obj["attestation_capture_artifact_sha256"] is None:
            problems.append("provenance: sealed requires attestation capture")
        if not obj["answer_capture_artifact_sha256s"]:
            problems.append("provenance: sealed requires at least one answer capture digest")
        if not obj["validation_artifact_sha256s"]:
            problems.append("provenance: sealed requires at least one validation artifact digest")
        if (
            obj["selected_answer_capture_sha256"] is not None
            and isinstance(obj["answer_capture_artifact_sha256s"], list)
            and obj["selected_answer_capture_sha256"] not in obj["answer_capture_artifact_sha256s"]
        ):
            problems.append("provenance: sealed selected answer digest must be a member of the answer capture digest list")
        if obj["terminal_reason"] != "":
            problems.append("provenance: sealed requires exact empty terminal_reason")
    else:
        if obj["terminal_reason"] == "":
            problems.append("provenance: non-sealed terminal state requires non-empty reason")
    if state == "rejected_ineligible":
        for key in ("selected_answer_capture_sha256", "canonical_sheet_sha256", "canonical_sheet_byte_count", "attestation_capture_artifact_sha256"):
            if obj[key] is not None:
                problems.append(f"provenance: rejected_ineligible requires null {key}")
    if state == "validation_failed" and obj["attestation_capture_artifact_sha256"] is not None:
        problems.append("provenance: validation_failed requires null attestation capture")
    terminal = parse_strict_timestamp(obj.get("terminal_at_utc"))
    if terminal is not None and now is not None and terminal > now:
        problems.append("provenance.terminal_at_utc: timestamp in the future")
    return problems


def validate_attestation_object(obj):
    """§7.2 exact attestation raw object validation."""
    if isinstance(obj, dict) and obj.get("schema") == BOUND_ATTESTATION_SCHEMA:
        return validate_bound_attestation_object(obj)
    problems = _exact_keys(obj, (
        "schema", "reviewer_pseudonym", "challenge_nonce", "canonical_sheet_sha256",
        "declaration", "completion_declaration",
    ), "attestation")
    if problems:
        return problems
    if obj["schema"] != ATTESTATION_SCHEMA:
        problems.append("attestation.schema: exact schema mismatch")
    if not isinstance(obj["reviewer_pseudonym"], str) or not obj["reviewer_pseudonym"]:
        problems.append("attestation.reviewer_pseudonym: non-empty string required")
    if not isinstance(obj["challenge_nonce"], str) or not HEX32_RE.match(obj["challenge_nonce"]):
        problems.append("attestation.challenge_nonce: lowercase 32-hex required")
    _sha256_field(obj, "canonical_sheet_sha256", "attestation", problems)
    if obj["declaration"] != ATTESTATION_DECLARATION:
        problems.append("attestation.declaration: exact declaration mismatch")
    if obj["completion_declaration"] is not True:
        problems.append("attestation.completion_declaration: exact boolean true required")
    return problems


def attestation_statement(sheet_sha256, nonce, validation_sha256, role, independence):
    return f"Attest {sheet_sha256} {nonce} {validation_sha256} as {role}; independence={independence}"


def validate_bound_attestation_object(obj, now=None):
    problems = _exact_keys(obj, (
        "schema", "reviewer_pseudonym", "challenge_nonce", "canonical_sheet_sha256",
        "validation_sha256", "validation_outcome", "self_declared_role",
        "self_declared_independence", "statement",
    ), "bound attestation")
    if problems:
        return problems
    if obj["schema"] != BOUND_ATTESTATION_SCHEMA:
        problems.append("attestation.schema: exact schema mismatch")
    if pseudonym_problem(obj["reviewer_pseudonym"]):
        problems.append("attestation reviewer pseudonym is invalid")
    if not isinstance(obj["challenge_nonce"], str) or not HEX32_RE.fullmatch(obj["challenge_nonce"]):
        problems.append("attestation.challenge_nonce: lowercase 32-hex required")
    for field in ("canonical_sheet_sha256", "validation_sha256"):
        if not isinstance(obj[field], str) or not SHA256_RE.fullmatch(obj[field]):
            problems.append(f"attestation.{field}: lowercase 64-hex required")
    if obj["validation_outcome"] != "valid":
        problems.append("attestation must bind a valid validation outcome")
    if obj["self_declared_role"] not in ("reviewer", "adjudicator"):
        problems.append("attestation role must be self-declared as reviewer or adjudicator")
    if obj["self_declared_independence"] not in ("declared", "not-declared"):
        problems.append("attestation independence must be declared or not-declared")
    if not problems and obj["statement"] != attestation_statement(
        obj["canonical_sheet_sha256"], obj["challenge_nonce"], obj["validation_sha256"],
        obj["self_declared_role"], obj["self_declared_independence"],
    ):
        problems.append("attestation statement does not exactly match its binding fields")
    return problems


def attestation_validation_entries(attestation, validation_entries):
    if attestation["schema"] == ATTESTATION_SCHEMA:
        return validation_entries
    return [
        entry for entry in validation_entries
        if entry["sha256"] == attestation["validation_sha256"]
        and entry["obj"]["outcome"] == attestation["validation_outcome"]
        and entry["obj"]["problems"] == []
        and entry["obj"]["subject_sha256"] == attestation["canonical_sheet_sha256"]
    ]


ARTIFACT_VALIDATORS = {
    CHALLENGE_SCHEMA: validate_challenge,
    CAPTURE_SCHEMA: validate_capture,
    VALIDATION_SCHEMA: validate_validation,
    PROVENANCE_SCHEMA: validate_provenance,
    BOUND_ATTESTATION_SCHEMA: validate_bound_attestation_object,
}


def validate_artifact_bytes(raw: bytes, now=None):
    """Validate any intake artifact by schema dispatch. Returns (obj, problems)."""
    try:
        obj = strict_json_bytes(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [f"strict JSON parse failure: {exc}"]
    if not isinstance(obj, dict):
        return None, ["artifact must be a JSON object"]
    schema = obj.get("schema")
    if not isinstance(schema, str):
        return obj, ["intake artifact schema must be a string"]
    validator = ARTIFACT_VALIDATORS.get(schema)
    if validator is None:
        return obj, [f"unknown intake artifact schema: {schema!r}"]
    return obj, validator(obj, now=now)


# ---------- cross-artifact session binding (centralized) ----------

def capture_binding_problems(capture_obj, challenge) -> list[str]:
    """Cross-artifact binding of one capture artifact to the session challenge.

    Schema-validity alone never establishes binding: a capture whose nonce,
    claimed reviewer, or session id does not match the challenge, or whose
    capture timestamp predates challenge issuance, is foreign or tampered
    evidence — never accepted by materialize/seal, and reported as a
    quarantine-required inconsistency by status. Centralized here so all
    three consumers apply exactly the same rules."""
    problems = []
    if capture_obj.get("intake_session_id") != challenge["intake_session_id"]:
        problems.append("capture intake_session_id does not match the challenge")
    if capture_obj.get("challenge_nonce") != challenge["challenge_nonce"]:
        problems.append("capture challenge_nonce does not match the challenge nonce")
    actor = capture_obj.get("channel_actor")
    claimed = actor.get("claimed_reviewer_pseudonym") if isinstance(actor, dict) else None
    if claimed != challenge["reviewer_pseudonym"]:
        problems.append("capture claimed reviewer does not match the challenge reviewer")
    captured = parse_strict_timestamp(capture_obj.get("captured_at_utc"))
    issued = parse_strict_timestamp(challenge.get("issued_at_utc"))
    if captured is not None and issued is not None and captured < issued:
        problems.append("capture captured_at_utc predates challenge issuance")
    return problems


def validation_binding_problems(validation_obj, challenge) -> list[str]:
    """Cross-artifact binding of one validation artifact to the challenge —
    same centralization as capture binding."""
    problems = []
    if validation_obj.get("intake_session_id") != challenge["intake_session_id"]:
        problems.append("validation intake_session_id does not match the challenge")
    validated = parse_strict_timestamp(validation_obj.get("validated_at_utc"))
    issued = parse_strict_timestamp(challenge.get("issued_at_utc"))
    if validated is not None and issued is not None and validated < issued:
        problems.append("validation validated_at_utc predates challenge issuance")
    return problems


def session_bound_captures(session, challenge):
    """Valid captures bound to this challenge: schema-valid AND binding-clean.
    Returns (bound_entries, binding_inconsistencies)."""
    bound = []
    inconsistencies = []
    for entry in session["captures"]:
        obj = entry["obj"]
        if obj is None:
            continue
        if entry["problems"]:
            continue
        problems = capture_binding_problems(obj, challenge)
        if problems:
            inconsistencies.append(f"{entry['path']}: {'; '.join(problems)}")
        else:
            bound.append(entry)
    return bound, inconsistencies


def session_integrity_problems(session, challenge) -> list[str]:
    """Structural integrity of the session artifact set, beyond per-artifact
    schema validity: binding inconsistencies (foreign/tampered artifacts) and
    duplicate capture/validation indexes across bound artifacts. A session
    with any of these is selection-ambiguous contaminated evidence — seal and
    materialize must fail closed, never pick one side of a conflict."""
    problems = []
    bound_captures, cap_inconsistencies = session_bound_captures(session, challenge)
    problems.extend(cap_inconsistencies)
    bound_validations, val_inconsistencies = session_bound_validations(session, challenge)
    problems.extend(val_inconsistencies)
    seen = {}
    for entry in bound_captures:
        idx = entry["obj"]["capture_index"]
        if idx in seen:
            problems.append(f"duplicate capture_index {idx} across bound captures ({seen[idx]} and {entry['path']})")
        else:
            seen[idx] = entry["path"]
    seen_v = {}
    for entry in bound_validations:
        idx = entry["obj"]["validation_index"]
        if idx in seen_v:
            problems.append(f"duplicate validation_index {idx} across bound validations ({seen_v[idx]} and {entry['path']})")
        else:
            seen_v[idx] = entry["path"]
    return problems


def session_bound_validations(session, challenge):
    bound = []
    inconsistencies = []
    for entry in session["validations"]:
        obj = entry["obj"]
        if obj is None or entry["problems"]:
            continue
        problems = validation_binding_problems(obj, challenge)
        if problems:
            inconsistencies.append(f"{entry['path']}: {'; '.join(problems)}")
        else:
            bound.append(entry)
    return bound, inconsistencies


# ---------- session IO ----------

def session_dir_problem(session_dir: Path) -> str | None:
    """Session storage closure: refuse the repository proofs/ tree (closed
    measurement evidence root). Upper operator-supplied components remain
    trusted deployer input — not overclaimed."""
    session_dir = Path(session_dir)
    if session_dir.is_symlink():
        return "session dir is a symlink"
    repo_proofs = (Path(__file__).resolve().parent.parent / "proofs")
    try:
        lexical = Path(os.path.abspath(session_dir))
    except OSError:
        return "session dir unresolvable"
    try:
        lexical.relative_to(repo_proofs)
        return f"session dir inside the repository proofs/ closed evidence tree is refused: {session_dir}"
    except ValueError:
        pass
    return None


def load_session_artifacts(session_dir: Path):
    """Load and validate every intake artifact in the session dir.

    Returns dict with challenge/captures/validations/provenance entries:
    artifact object, raw bytes digest, and per-artifact problems."""
    session_dir = Path(session_dir)
    out = {"challenge": None, "captures": [], "validations": [], "provenance": None, "problems": []}
    now = datetime.now(timezone.utc)

    def load_one(path):
        # read-side closure: session artifacts must be regular files. A
        # symlinked or non-regular (FIFO/socket/device) artifact path is
        # contamination evidence — never opened: reading a FIFO would block
        # the session load indefinitely, and following a symlink would read
        # bytes outside the session store. lstat-based, zero bytes read.
        try:
            st = os.lstat(path)
        except OSError:
            return None, None, ["unreadable artifact (lstat failure)"]
        import stat as _stat
        if _stat.S_ISLNK(st.st_mode):
            return None, None, ["artifact path is a symlink — never followed"]
        if not _stat.S_ISREG(st.st_mode):
            return None, None, ["artifact path is not a regular file (FIFO/socket/device) — never opened"]
        try:
            raw = path.read_bytes()
        except OSError:
            return None, None, ["unreadable artifact bytes"]
        obj, problems = validate_artifact_bytes(raw, now=now)
        return obj, sha256_hex(raw), problems

    challenge_path = session_dir / "challenge.json"
    if challenge_path.is_file():
        obj, digest, problems = load_one(challenge_path)
        out["challenge"] = {"obj": obj, "sha256": digest, "problems": problems}
    capture_paths = sorted(session_dir.glob("capture-*.json"))
    for path in capture_paths:
        obj, digest, problems = load_one(path)
        out["captures"].append({"path": path.name, "obj": obj, "sha256": digest, "problems": problems})
    validation_paths = sorted(session_dir.glob("validation-*.json"))
    for path in validation_paths:
        obj, digest, problems = load_one(path)
        out["validations"].append({"path": path.name, "obj": obj, "sha256": digest, "problems": problems})
    provenance_path = session_dir / "provenance.json"
    if provenance_path.is_file():
        obj, digest, problems = load_one(provenance_path)
        out["provenance"] = {"obj": obj, "sha256": digest, "problems": problems}
    return out


def terminal_exists(session) -> bool:
    prov = session.get("provenance")
    return bool(prov and prov["obj"] and not prov["problems"])


def fail(message, **extra):
    payload = {"status": "error", "reason": message}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True))
    return 1




# ---------- subcommands ----------

def cmd_init(args) -> int:
    session_dir = Path(args.session_dir)
    problem = session_dir_problem(session_dir)
    if problem:
        return fail(problem)
    pseud_problem = pseudonym_problem(args.reviewer_pseudonym)
    if pseud_problem:
        return fail(pseud_problem)
    if not SHA256_RE.match(args.cohort_binding_sha256 or ""):
        return fail("cohort-binding-sha256 must be lowercase 64-hex")
    prior = args.prior_stage_provenance_sha256
    if prior is not None and not SHA256_RE.match(prior):
        return fail("prior-stage-provenance-sha256 must be lowercase 64-hex")
    # preliminary compatibility check through the artifact validator itself
    challenge = {
        "schema": CHALLENGE_SCHEMA,
        "intake_session_id": secrets.token_hex(16),
        "workflow": args.workflow,
        "sheet_kind": args.sheet_kind,
        "review_stage": args.review_stage,
        "reviewer_pseudonym": args.reviewer_pseudonym,
        "cohort_binding_sha256": args.cohort_binding_sha256,
        "challenge_nonce": secrets.token_hex(16),
        "prior_stage_provenance_sha256": prior,
        "issued_at_utc": now_utc(),
        "privacy_class": "private",
        "boundary": BOUNDARY,
    }
    problems = validate_challenge(challenge, now=datetime.now(timezone.utc))
    if problems:
        return fail(problems[0])
    target = session_dir / "challenge.json"
    try:
        outcome = ec.write_bytes_once_or_identical(target, canonical_bytes(challenge), private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"challenge write failed fail-closed: {exc}")
    if outcome == "identical":
        return fail("challenge already exists — init is one-issuance per session dir")
    print(json.dumps({
        "status": "challenge_issued",
        "intake_session_id": challenge["intake_session_id"],
        "challenge_sha256": sha256_hex(canonical_bytes(challenge)),
    }, sort_keys=True))
    return 0


def _load_valid_challenge(session_dir):
    session = load_session_artifacts(session_dir)
    challenge_entry = session["challenge"]
    if challenge_entry is None or challenge_entry["obj"] is None:
        return session, None, "no valid challenge artifact in session"
    if challenge_entry["problems"]:
        return session, None, f"challenge artifact invalid: {challenge_entry['problems'][0]}"
    return session, challenge_entry["obj"], None


def cmd_capture(args) -> int:
    session_dir = Path(args.session_dir)
    problem = session_dir_problem(session_dir)
    if problem:
        return fail(problem)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return fail(error)
    if terminal_exists(session):
        return fail("terminal provenance exists — no new capture accepted")
    # read raw bytes once
    try:
        if args.raw_file == "-":
            raw = sys.stdin.buffer.read()
        else:
            raw = Path(args.raw_file).read_bytes()
    except OSError as exc:
        return fail(f"raw input unreadable: {exc.__class__.__name__}")
    mediated = bool(args.mediated)
    mediation = {
        "mediated": mediated,
        "mediator_type": args.mediator_type or ("none" if not mediated else None),
        "mediator_identity": args.mediator_identity or "",
        "mediation_description": args.mediation_description or "",
    }
    if mediation["mediator_type"] is None:
        return fail("mediated capture requires --mediator-type")
    existing_indexes = [
        entry["obj"]["capture_index"] for entry in session["captures"]
        if entry["obj"] and entry["problems"] == [] and entry["obj"].get("intake_session_id") == challenge["intake_session_id"]
    ]
    if args.purpose == "attestation" and any(
        entry["obj"] and entry["obj"].get("purpose") == "attestation" and entry["problems"] == []
        and entry["obj"].get("intake_session_id") == challenge["intake_session_id"]
        for entry in session["captures"]
    ):
        return fail("attestation capture already exists — one attestation only per session")
    capture_index = (max(existing_indexes) + 1) if existing_indexes else 1
    capture = {
        "schema": CAPTURE_SCHEMA,
        "intake_session_id": challenge["intake_session_id"],
        "capture_index": capture_index,
        "purpose": args.purpose,
        "channel": args.channel,
        "raw_content_base64": base64.b64encode(raw).decode("ascii"),
        "raw_content_sha256": sha256_hex(raw),
        "raw_content_byte_count": len(raw),
        "captured_at_utc": now_utc(),
        "capture_method": args.capture_method,
        "channel_actor": {
            "claimed_reviewer_pseudonym": challenge["reviewer_pseudonym"],
            "platform_actor": args.platform_actor,
            "evidence_strength": args.evidence_strength,
            "notes": args.notes or "",
        },
        "challenge_nonce": challenge["challenge_nonce"],
        "mediation": mediation,
        "privacy_class": "private",
        "boundary": BOUNDARY,
    }
    problems = validate_capture(capture, now=datetime.now(timezone.utc))
    if problems:
        return fail(problems[0])
    target = session_dir / f"capture-{capture_index:06d}.json"
    data = canonical_bytes(capture)
    try:
        ec.write_bytes_once_or_identical(target, data, private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"capture write failed fail-closed: {exc}")
    print(json.dumps({
        "status": "capture_recorded",
        "capture_index": capture_index,
        "capture_sha256": sha256_hex(data),
    }, sort_keys=True))
    return 0


def cmd_materialize(args) -> int:
    session_dir = Path(args.session_dir)
    problem = session_dir_problem(session_dir)
    if problem:
        return fail(problem)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return fail(error)
    if terminal_exists(session):
        return fail("terminal provenance exists — materialization closed")
    # fail-closed session integrity: duplicate indexes or any binding
    # inconsistency make the session selection-ambiguous contaminated
    # evidence — materialization never proceeds
    integrity = session_integrity_problems(session, challenge)
    if integrity:
        return fail(f"session integrity violation — materialization refused fail-closed: {integrity[0]}")
    # centralized cross-artifact binding: a schema-valid but foreign or
    # tampered capture (wrong nonce/reviewer/session, predating issuance)
    # never materializes into a canonical sheet
    bound, binding_inconsistencies = session_bound_captures(session, challenge)
    selected = None
    for entry in bound:
        obj = entry["obj"]
        if obj.get("capture_index") == args.capture_index:
            selected = obj
            break
    if selected is None:
        detail = f"no valid bound capture with index {args.capture_index}"
        if binding_inconsistencies:
            detail += f" (binding inconsistencies present: {binding_inconsistencies[0]})"
        return fail(detail)
    if selected["purpose"] != "judgment-answer":
        return fail("materialize requires a judgment-answer capture")
    # direct identity materialization — no interpretation of any kind
    raw = base64.b64decode(selected["raw_content_base64"], validate=True)
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = session_dir / out_path
    try:
        ec.atomic_replace_bytes(out_path, raw, private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"draft write failed fail-closed: {exc}")
    print(json.dumps({
        "status": "sheet_materialized",
        "sheet_sha256": sha256_hex(raw),
        "byte_count": len(raw),
    }, sort_keys=True))
    return 0


def cmd_record_validation(args) -> int:
    session_dir = Path(args.session_dir)
    problem = session_dir_problem(session_dir)
    if problem:
        return fail(problem)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return fail(error)
    if terminal_exists(session):
        return fail("terminal provenance exists — validation recording closed")
    sheet_path = Path(args.sheet)
    if not sheet_path.is_absolute():
        sheet_path = session_dir / sheet_path
    try:
        sheet_bytes = sheet_path.read_bytes()
    except OSError:
        return fail("sheet bytes unreadable")
    try:
        report_raw = Path(args.validator_report).read_bytes()
    except OSError:
        return fail("validator report unreadable")
    # mechanical extraction only — strict JSON with outcome/problems; never
    # inference from exit status or prose
    try:
        report = strict_json_bytes(report_raw)
    except (ValueError, json.JSONDecodeError) as exc:
        return fail(f"validator report is not strict mechanical JSON: {exc}")
    if not isinstance(report, dict) or "outcome" not in report:
        return fail("validator report lacks a mechanical outcome field")
    outcome = report["outcome"]
    if outcome not in ("valid", "invalid", "not_established"):
        return fail("validator report outcome outside the mechanical vocabulary")
    problems_list = report.get("problems", [])
    if not isinstance(problems_list, list) or any(not isinstance(x, str) for x in problems_list):
        return fail("validator report problems not a list of strings")
    if args.validator_script_sha256 is not None and not SHA256_RE.match(args.validator_script_sha256):
        return fail("validator-script-sha256 must be lowercase 64-hex")
    existing_indexes = [
        entry["obj"]["validation_index"] for entry in session["validations"]
        if entry["obj"] and entry["problems"] == [] and entry["obj"].get("intake_session_id") == challenge["intake_session_id"]
    ]
    validation_index = (max(existing_indexes) + 1) if existing_indexes else 1
    artifact = {
        "schema": VALIDATION_SCHEMA,
        "intake_session_id": challenge["intake_session_id"],
        "validation_index": validation_index,
        "subject_kind": "canonical-sheet",
        "subject_sha256": sha256_hex(sheet_bytes),
        "validator_name": args.validator_name,
        "validator_script_sha256": args.validator_script_sha256,
        "validator_report_sha256": sha256_hex(report_raw),
        "outcome": outcome,
        "problems": problems_list,
        "validated_at_utc": now_utc(),
        "privacy_class": "private",
        "boundary": BOUNDARY,
    }
    problems = validate_validation(artifact, now=datetime.now(timezone.utc))
    if problems:
        return fail(problems[0])
    target = session_dir / f"validation-{validation_index:06d}.json"
    data = canonical_bytes(artifact)
    try:
        ec.write_bytes_once_or_identical(target, data, private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"validation write failed fail-closed: {exc}")
    print(json.dumps({
        "status": "validation_recorded",
        "validation_index": validation_index,
        "validation_sha256": sha256_hex(data),
        "outcome": outcome,
    }, sort_keys=True))
    return 0


def cmd_present(args) -> int:
    session_dir = Path(args.session_dir)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return fail(error)
    sheet_path = Path(args.sheet)
    if not sheet_path.is_absolute():
        sheet_path = session_dir / sheet_path
    try:
        sheet_bytes = sheet_path.read_bytes()
    except OSError:
        return fail("sheet bytes unreadable")
    validation_index = getattr(args, "validation_index", None)
    if validation_index is not None:
        if args.out_attestation:
            return fail("bound presentation does not generate a respondent attestation")
        validations, problems = session_bound_validations(session, challenge)
        digest = sha256_hex(sheet_bytes)
        selected = next((entry for entry in validations if entry["obj"]["validation_index"] == validation_index), None)
        if (
            problems or session_integrity_problems(session, challenge) or selected is None
            or selected["obj"]["outcome"] != "valid" or selected["obj"]["problems"] != []
            or selected["obj"]["subject_sha256"] != digest
        ):
            return fail("bound presentation requires a clean validation over the exact sheet")
        print(json.dumps({
            "status": "digest_presented",
            "sheet_sha256": digest,
            "byte_count": len(sheet_bytes),
            "challenge_nonce": challenge["challenge_nonce"],
            "validation_sha256": selected["sha256"],
            "validation_outcome": "valid",
            "statement_format": attestation_statement(
                digest, challenge["challenge_nonce"], selected["sha256"],
                "<reviewer|adjudicator>", "<declared|not-declared>",
            ),
            "boundary": BOUNDARY,
        }, sort_keys=True))
        return 0
    attestation = {
        "schema": ATTESTATION_SCHEMA,
        "reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "challenge_nonce": challenge["challenge_nonce"],
        "canonical_sheet_sha256": sha256_hex(sheet_bytes),
        "declaration": ATTESTATION_DECLARATION,
        "completion_declaration": True,
    }
    attestation_bytes = canonical_bytes(attestation)
    if args.out_attestation:
        out_path = Path(args.out_attestation)
        if not out_path.is_absolute():
            out_path = session_dir / out_path
        try:
            ec.write_bytes_once_or_identical(out_path, attestation_bytes, private=True)
        except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
            return fail(f"attestation draft write failed fail-closed: {exc}")
    print(json.dumps({
        "status": "digest_presented",
        "sheet_sha256": sha256_hex(sheet_bytes),
        "byte_count": len(sheet_bytes),
        "attestation": attestation,
    }, sort_keys=True))
    return 0


def cmd_seal(args) -> int:
    session_dir = Path(args.session_dir)
    problem = session_dir_problem(session_dir)
    if problem:
        return fail(problem)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return fail(error)
    if terminal_exists(session):
        return fail("terminal provenance exists — session already terminal")
    sheet_path = Path(args.sheet)
    if not sheet_path.is_absolute():
        sheet_path = session_dir / sheet_path
    try:
        sheet_bytes = sheet_path.read_bytes()
    except OSError:
        return fail("sheet bytes unreadable")
    sheet_digest = sha256_hex(sheet_bytes)

    # fail-closed session integrity: a duplicate capture/validation index or
    # any binding inconsistency is selection ambiguity — sealing conflicting
    # evidence into a terminal artifact is never permitted
    integrity = session_integrity_problems(session, challenge)
    if integrity:
        return fail(f"session integrity violation — sealing refused fail-closed: {integrity[0]}")
    # centralized cross-artifact binding: schema-validity alone never
    # establishes the right to seal — nonce, claimed reviewer, session id and
    # timestamp ordering against the challenge are all verified
    bound_captures, cap_inconsistencies = session_bound_captures(session, challenge)
    bound_validations, val_inconsistencies = session_bound_validations(session, challenge)
    captures = {
        entry["obj"]["capture_index"]: entry
        for entry in bound_captures
    }
    validations = {
        entry["obj"]["validation_index"]: entry
        for entry in bound_validations
    }
    answer_entry = captures.get(args.answer_capture_index)
    if answer_entry is None or answer_entry["obj"]["purpose"] != "judgment-answer":
        detail = "selected answer capture missing, not judgment-answer, or binding-invalid"
        if cap_inconsistencies:
            detail += f" ({cap_inconsistencies[0]})"
        return fail(detail)
    # the sheet being sealed must be the exact raw bytes of the selected capture
    selected_raw = base64.b64decode(answer_entry["obj"]["raw_content_base64"], validate=True)
    if sha256_hex(selected_raw) != sheet_digest:
        return fail("sheet bytes do not match the selected answer capture raw bytes")
    validation_entry = validations.get(args.validation_index)
    if validation_entry is None:
        return fail("selected validation artifact missing")
    val_obj = validation_entry["obj"]
    if val_obj["subject_kind"] != "canonical-sheet" or val_obj["outcome"] != "valid" or val_obj["problems"] != []:
        return fail("selected validation artifact is not a valid clean canonical-sheet validation")
    if val_obj["subject_sha256"] != sheet_digest:
        return fail("validation artifact digest mismatch — valid validation for other bytes never seals this sheet")
    attestation_entry = captures.get(args.attestation_capture_index)
    if attestation_entry is None or attestation_entry["obj"]["purpose"] != "attestation":
        return fail("selected attestation capture missing or not attestation purpose")
    # §7.2 attestation validation procedure, all mandatory
    att_obj = attestation_entry["obj"]
    if att_obj["challenge_nonce"] != challenge["challenge_nonce"]:
        return fail("attestation nonce mismatch")
    if att_obj["channel_actor"]["claimed_reviewer_pseudonym"] != challenge["reviewer_pseudonym"]:
        return fail("attestation reviewer mismatch")
    att_raw = base64.b64decode(att_obj["raw_content_base64"], validate=True)
    try:
        attestation = strict_json_bytes(att_raw)
    except (ValueError, json.JSONDecodeError) as exc:
        return fail(f"attestation raw bytes are not strict JSON: {exc}")
    att_problems = validate_attestation_object(attestation)
    if att_problems:
        return fail(f"attestation invalid: {att_problems[0]}")
    if attestation["reviewer_pseudonym"] != challenge["reviewer_pseudonym"]:
        return fail("attestation reviewer mismatch with challenge")
    if attestation["challenge_nonce"] != challenge["challenge_nonce"]:
        return fail("attestation nonce mismatch with challenge")
    if attestation["canonical_sheet_sha256"] != sheet_digest:
        return fail("attestation sheet digest mismatch — the attestation binds different bytes")
    if not attestation_validation_entries(attestation, [validation_entry]):
        return fail("attestation does not bind the selected validation artifact and outcome")
    # one attestation only per session
    attestation_count = sum(
        1 for entry in bound_captures if entry["obj"].get("purpose") == "attestation"
    )
    if attestation_count != 1:
        return fail("exactly one attestation capture per session required")
    # timestamp ordering: attestation capture not before the validation artifact
    # and not before challenge issuance
    captured_at = parse_strict_timestamp(att_obj["captured_at_utc"])
    validated_at = parse_strict_timestamp(val_obj["validated_at_utc"])
    issued_at = parse_strict_timestamp(challenge["issued_at_utc"])
    if captured_at is None or validated_at is None or issued_at is None:
        return fail("timestamp ordering unverifiable")
    if captured_at < validated_at:
        return fail("attestation capture predates the validation artifact")
    if captured_at < issued_at:
        return fail("attestation capture predates challenge issuance")
    # terminal path pre-occupation check: a write-once provenance artifact —
    # even schema-invalid debris — already occupies the terminal slot, and the
    # write-once posture never rewrites it. Failing here, before the write-once
    # sealed sheet is created, avoids stranding an orphan write-once sheet in a
    # session whose seal can never complete.
    if os.path.lexists(session_dir / "provenance.json"):
        return fail(
            "terminal provenance path already occupied — write-once terminal artifacts are never rewritten; "
            "the occupying artifact is tamper evidence requiring operator recovery outside the intake state machine"
        )
    # write-once sealed sheet + provenance
    sealed_path = session_dir / "sealed-sheet.json"
    try:
        ec.write_bytes_once_or_identical(sealed_path, sheet_bytes, private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"sealed sheet write failed fail-closed: {exc}")
    challenge_digest = session["challenge"]["sha256"]
    answer_digests = [
        entry["sha256"] for entry in sorted(bound_captures, key=lambda e: e["obj"].get("capture_index", 0))
        if entry["obj"].get("purpose") == "judgment-answer"
    ]
    validation_digests = [
        entry["sha256"] for entry in sorted(bound_validations, key=lambda e: e["obj"].get("validation_index", 0))
    ]
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "intake_session_id": challenge["intake_session_id"],
        "workflow": challenge["workflow"],
        "sheet_kind": challenge["sheet_kind"],
        "review_stage": challenge["review_stage"],
        "reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "cohort_binding_sha256": challenge["cohort_binding_sha256"],
        "challenge_artifact_sha256": challenge_digest,
        "answer_capture_artifact_sha256s": answer_digests,
        "selected_answer_capture_sha256": answer_entry["sha256"],
        "canonical_sheet_sha256": sheet_digest,
        "canonical_sheet_byte_count": len(sheet_bytes),
        "validation_artifact_sha256s": validation_digests,
        "attestation_capture_artifact_sha256": attestation_entry["sha256"],
        "terminal_state": "sealed",
        "terminal_at_utc": now_utc(),
        "terminal_reason": "",
        "privacy_class": "private",
        "boundary": BOUNDARY,
    }
    problems = validate_provenance(provenance, now=datetime.now(timezone.utc))
    if problems:
        return fail(f"provenance self-validation failure: {problems[0]}")
    prov_bytes = canonical_bytes(provenance)
    try:
        ec.write_bytes_once_or_identical(session_dir / "provenance.json", prov_bytes, private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"provenance write failed fail-closed: {exc}")
    print(json.dumps({
        "status": "sealed",
        "canonical_sheet_sha256": sheet_digest,
        "provenance_sha256": sha256_hex(prov_bytes),
    }, sort_keys=True))
    return 0


def cmd_quarantine(args) -> int:
    session_dir = Path(args.session_dir)
    problem = session_dir_problem(session_dir)
    if problem:
        return fail(problem)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return fail(error)
    if terminal_exists(session):
        # honesty: a terminal artifact — even a schema-valid but cross-artifact
        # inconsistent (tampered) one — occupies the write-once terminal slot.
        # The write-once posture never rewrites it inside the state machine;
        # the junk bytes themselves are tamper evidence. Operator recovery is
        # out-of-band, never silent overwrite. Quarantine remains fully
        # reachable for every session without a terminal artifact.
        return fail(
            "terminal provenance exists — quarantine never overwrites write-once terminal artifacts; "
            "if the existing terminal artifact is cross-artifact inconsistent it is tamper evidence "
            "requiring operator recovery outside the intake state machine"
        )
    if (session_dir / "provenance.json").exists() or (session_dir / "provenance.json").is_symlink():
        # schema-invalid/corrupt provenance debris still occupies the
        # write-once path — the quarantine write would conflict. Report the
        # occupation honestly rather than as a bare write failure.
        return fail(
            "provenance.json debris occupies the write-once terminal path — quarantine cannot write; "
            "the debris is tamper evidence requiring operator recovery outside the intake state machine"
        )
    if not args.reason:
        return fail("quarantine requires a non-empty reason")
    answer_digests = [
        entry["sha256"] for entry in sorted(session["captures"], key=lambda e: e["obj"].get("capture_index", 0) if e["obj"] else 0)
        if entry["obj"] and entry["problems"] == [] and entry["obj"].get("purpose") == "judgment-answer"
        and entry["obj"].get("intake_session_id") == challenge["intake_session_id"]
    ]
    validation_digests = [
        entry["sha256"] for entry in sorted(session["validations"], key=lambda e: e["obj"].get("validation_index", 0) if e["obj"] else 0)
        if entry["obj"] and entry["problems"] == [] and entry["obj"].get("intake_session_id") == challenge["intake_session_id"]
    ]
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "intake_session_id": challenge["intake_session_id"],
        "workflow": challenge["workflow"],
        "sheet_kind": challenge["sheet_kind"],
        "review_stage": challenge["review_stage"],
        "reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "cohort_binding_sha256": challenge["cohort_binding_sha256"],
        "challenge_artifact_sha256": session["challenge"]["sha256"],
        "answer_capture_artifact_sha256s": answer_digests,
        "selected_answer_capture_sha256": None,
        "canonical_sheet_sha256": None,
        "canonical_sheet_byte_count": None,
        "validation_artifact_sha256s": validation_digests,
        "attestation_capture_artifact_sha256": None,
        "terminal_state": "quarantined",
        "terminal_at_utc": now_utc(),
        "terminal_reason": args.reason,
        "privacy_class": "private",
        "boundary": BOUNDARY,
    }
    problems = validate_provenance(provenance, now=datetime.now(timezone.utc))
    if problems:
        return fail(f"provenance self-validation failure: {problems[0]}")
    prov_bytes = canonical_bytes(provenance)
    try:
        ec.write_bytes_once_or_identical(session_dir / "provenance.json", prov_bytes, private=True)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError) as exc:
        return fail(f"provenance write failed fail-closed: {exc}")
    print(json.dumps({
        "status": "quarantined",
        "provenance_sha256": sha256_hex(prov_bytes),
    }, sort_keys=True))
    return 0


def cmd_validate_artifact(args) -> int:
    artifact_path = Path(args.artifact_path)
    # read closure: the artifact path is operator-supplied untrusted input.
    # A symlink is never followed, a FIFO/socket/device is never opened (a
    # FIFO open would block indefinitely), and a symlinked parent component
    # is refused — zero bytes are read on any contamination. lstat-based,
    # never .resolve()d, matching the session-artifact read closure.
    import stat as _stat
    if artifact_path.is_symlink():
        return fail("artifact path is a symlink — never followed")
    for parent in (artifact_path.parent, *artifact_path.parent.parents):
        if parent.is_symlink():
            return fail(f"artifact parent component is a symlink: {parent}")
    try:
        mode = os.lstat(artifact_path).st_mode
    except OSError:
        return fail("artifact unreadable")
    if not _stat.S_ISREG(mode):
        return fail("artifact path is not a regular file (FIFO/socket/device) — never opened")
    try:
        raw = artifact_path.read_bytes()
    except OSError:
        return fail("artifact unreadable")
    now = None
    if args.now:
        now = parse_strict_timestamp(args.now)
        if now is None:
            return fail("--now is not a strict UTC timestamp")
    else:
        now = datetime.now(timezone.utc)
    _obj, problems = validate_artifact_bytes(raw, now=now)
    if problems:
        print(json.dumps({"status": "invalid", "problems": problems}, sort_keys=True))
        return 1
    print(json.dumps({"status": "valid", "problems": []}, sort_keys=True))
    return 0


def cmd_status(args) -> int:
    session_dir = Path(args.session_dir)
    session = load_session_artifacts(session_dir)
    state = "NO_CHALLENGE"
    inconsistencies = []
    challenge_entry = session["challenge"]
    if challenge_entry and challenge_entry["obj"] and not challenge_entry["problems"]:
        challenge = challenge_entry["obj"]
        state = "CHALLENGE_ISSUED"
        # centralized cross-artifact binding: nonce/reviewer/session/timestamp
        bound_entries, binding_inconsistencies = session_bound_captures(session, challenge)
        inconsistencies.extend(binding_inconsistencies)
        bound_ventries, vbinding_inconsistencies = session_bound_validations(session, challenge)
        inconsistencies.extend(vbinding_inconsistencies)
        # schema-invalid artifacts are inconsistencies too, never silently dropped
        for entry in session["captures"]:
            if entry["problems"]:
                inconsistencies.append(f"{entry['path']}: schema-invalid capture artifact — quarantine-required inconsistency")
        for entry in session["validations"]:
            if entry["problems"]:
                inconsistencies.append(f"{entry['path']}: schema-invalid validation artifact — quarantine-required inconsistency")
        valid_captures = [entry["obj"] for entry in bound_entries]
        # capture_index / validation_index uniqueness across bound artifacts
        seen_indexes = {}
        for entry in bound_entries:
            idx = entry["obj"]["capture_index"]
            if idx in seen_indexes:
                inconsistencies.append(f"duplicate capture_index {idx} across bound captures — quarantine-required inconsistency")
            seen_indexes[idx] = entry["path"]
        seen_vindexes = {}
        for entry in bound_ventries:
            idx = entry["obj"]["validation_index"]
            if idx in seen_vindexes:
                inconsistencies.append(f"duplicate validation_index {idx} across bound validations — quarantine-required inconsistency")
            seen_vindexes[idx] = entry["path"]
        answers = [c for c in valid_captures if c["purpose"] == "judgment-answer"]
        attestations = [c for c in valid_captures if c["purpose"] == "attestation"]
        if len(attestations) > 1:
            inconsistencies.append("multiple attestation captures — quarantine-required inconsistency")
        if answers:
            state = "ANSWER_CAPTURED"
        draft = session_dir / COMPLETION_SHEET_FILENAME
        if not os.path.lexists(draft):
            draft = session_dir / "draft-sheet.json"
        if answers and os.path.lexists(draft) and ec.read_source_problem(draft) is not None:
            inconsistencies.append("draft sheet is not a contained regular file")
        elif answers and draft.is_file():
            state = "SHEET_MATERIALIZED"
            sheet_digest = sha256_hex(draft.read_bytes())
            good_validations = [
                entry["obj"] for entry in bound_ventries
                if entry["obj"].get("subject_sha256") == sheet_digest
                and entry["obj"].get("outcome") == "valid"
            ]
            if good_validations:
                state = "VALIDATION_RECORDED"
                # attestation binding verification: a wrong-nonce/digest/reviewer
                # attestation never advances the state — it is a quarantine-required
                # inconsistency. The raw attestation object is strict-parsed and its
                # binding fields checked against the challenge and the sheet digest.
                binding_clean_attestations = []
                for att in attestations:
                    att_problems = []
                    att_validations = []
                    try:
                        att_raw = base64.b64decode(att["raw_content_base64"], validate=True)
                        att_obj = strict_json_bytes(att_raw)
                        obj_problems = validate_attestation_object(att_obj)
                        if obj_problems:
                            att_problems.append(f"attestation object invalid: {obj_problems[0]}")
                        else:
                            if att_obj["reviewer_pseudonym"] != challenge["reviewer_pseudonym"]:
                                att_problems.append("attestation reviewer mismatch with challenge")
                            if att_obj["challenge_nonce"] != challenge["challenge_nonce"]:
                                att_problems.append("attestation nonce mismatch with challenge")
                            if att_obj["canonical_sheet_sha256"] != sheet_digest:
                                att_problems.append("attestation sheet digest does not match the materialized sheet")
                            att_validations = attestation_validation_entries(att_obj, bound_ventries)
                            if not att_validations:
                                att_problems.append("attestation does not bind a clean validation over the sheet")
                    except (ValueError, json.JSONDecodeError) as exc:
                        att_problems.append(f"attestation raw bytes are not strict JSON: {exc}")
                    captured = parse_strict_timestamp(att.get("captured_at_utc"))
                    latest_validation = max(
                        (parse_strict_timestamp(v["obj"]["validated_at_utc"]) for v in att_validations),
                        default=None,
                    )
                    issued = parse_strict_timestamp(challenge.get("issued_at_utc"))
                    if captured is not None and latest_validation is not None and captured < latest_validation:
                        att_problems.append("attestation capture predates the validation artifact")
                    if captured is not None and issued is not None and captured < issued:
                        att_problems.append("attestation capture predates challenge issuance")
                    if att_problems:
                        inconsistencies.append(
                            f"attestation capture {att['capture_index']} binding-invalid — quarantine-required inconsistency: {att_problems[0]}"
                        )
                    else:
                        binding_clean_attestations.append(att)
                if binding_clean_attestations:
                    state = "ATTESTATION_CAPTURED"
    prov_entry = session["provenance"]
    terminal_state = None
    if prov_entry and prov_entry["obj"] and not prov_entry["problems"]:
        # cross-artifact consistency: schema validity alone never establishes
        # a terminal provenance as the state derivation root — every digest
        # reference must match the artifacts actually present, the identity
        # fields must match the challenge, and terminal ordering must hold.
        # A fabricated schema-valid provenance is a quarantine-required
        # inconsistency and never derives the session state.
        prov = prov_entry["obj"]
        consistency = []
        if not (challenge_entry and challenge_entry["obj"] and not challenge_entry["problems"]):
            consistency.append("provenance exists but no valid challenge artifact is present")
        else:
            challenge_obj = challenge_entry["obj"]
            if prov["challenge_artifact_sha256"] != challenge_entry["sha256"]:
                consistency.append("provenance challenge digest does not match the actual challenge artifact")
            if prov["intake_session_id"] != challenge_obj["intake_session_id"]:
                consistency.append("provenance session id does not match the challenge")
            for field in ("workflow", "sheet_kind", "review_stage", "reviewer_pseudonym", "cohort_binding_sha256"):
                if prov[field] != challenge_obj[field]:
                    consistency.append(f"provenance {field} does not match the challenge")
            terminal_at = parse_strict_timestamp(prov.get("terminal_at_utc"))
            issued = parse_strict_timestamp(challenge_obj.get("issued_at_utc"))
            if terminal_at is not None and issued is not None and terminal_at < issued:
                consistency.append("provenance terminal timestamp predates challenge issuance")
            bound_entries2, _ = session_bound_captures(session, challenge_obj)
            bound_ventries2, _ = session_bound_validations(session, challenge_obj)
            actual_answer_entries = sorted(
                (entry for entry in bound_entries2 if entry["obj"]["purpose"] == "judgment-answer"),
                key=lambda e: e["obj"]["capture_index"],
            )
            actual_answer_digests = [entry["sha256"] for entry in actual_answer_entries]
            # exact ascending capture_index order — never a sorted-multiset
            # comparison: a reordered digest list is tampered provenance even
            # when the multiset matches
            if prov["answer_capture_artifact_sha256s"] != actual_answer_digests:
                consistency.append("provenance answer capture digests do not match the actual bound answer artifacts in ascending capture_index order")
            if prov["selected_answer_capture_sha256"] is not None and prov["selected_answer_capture_sha256"] not in actual_answer_digests:
                consistency.append("provenance selected answer digest is not an actual bound answer artifact")
            actual_validation_entries = sorted(bound_ventries2, key=lambda e: e["obj"]["validation_index"])
            actual_validation_digests = [entry["sha256"] for entry in actual_validation_entries]
            if prov["validation_artifact_sha256s"] != actual_validation_digests:
                consistency.append("provenance validation digests do not match the actual bound validation artifacts in ascending validation_index order")
            actual_attestations = [
                entry["sha256"] for entry in bound_entries2 if entry["obj"]["purpose"] == "attestation"
            ]
            if prov["attestation_capture_artifact_sha256"] is not None and prov["attestation_capture_artifact_sha256"] not in actual_attestations:
                consistency.append("provenance attestation digest is not an actual bound attestation artifact")
            if prov["canonical_sheet_sha256"] is not None:
                sealed_sheet = session_dir / "sealed-sheet.json"
                if not sealed_sheet.is_file() or sealed_sheet.is_symlink():
                    consistency.append("provenance references a canonical sheet but no regular sealed-sheet.json exists")
                else:
                    sheet_bytes = sealed_sheet.read_bytes()
                    if sha256_hex(sheet_bytes) != prov["canonical_sheet_sha256"]:
                        consistency.append("provenance canonical sheet digest does not match sealed-sheet.json")
                    elif prov["canonical_sheet_byte_count"] != len(sheet_bytes):
                        consistency.append("provenance canonical sheet byte count does not match sealed-sheet.json")
                # terminal semantic chain (spec §8): the digest match above is
                # never sufficient — the sheet bytes must actually be the raw
                # bytes of the selected capture, validated by at least one
                # valid validation artifact, and attested for this sheet digest
                if prov["terminal_state"] == "sealed":
                    selected_entries = [
                        entry for entry in actual_answer_entries
                        if entry["sha256"] == prov["selected_answer_capture_sha256"]
                    ]
                    if not selected_entries:
                        consistency.append("provenance selected answer digest matches no actual answer artifact — sheet provenance chain broken")
                    else:
                        selected_raw = base64.b64decode(selected_entries[0]["obj"]["raw_content_base64"], validate=True)
                        if sha256_hex(selected_raw) != prov["canonical_sheet_sha256"]:
                            consistency.append("selected capture raw bytes do not match the provenance canonical sheet digest — the sealed sheet did not become the sheet from this capture")
                    sheet_validations = [
                        entry for entry in actual_validation_entries
                        if entry["sha256"] in prov["validation_artifact_sha256s"]
                        and entry["obj"]["outcome"] == "valid"
                        and entry["obj"]["subject_sha256"] == prov["canonical_sheet_sha256"]
                    ]
                    if not sheet_validations:
                        consistency.append("no referenced validation artifact with outcome=valid for the canonical sheet digest — terminal validation rule unmet")
                    # terminal timestamp ordering: the terminal record cannot
                    # predate the evidence it closes over. Second precision —
                    # equality is allowed; a terminal_at before any referenced
                    # valid validation or the attestation capture means the
                    # timestamps were tampered after sealing.
                    validation_times = [
                        parse_strict_timestamp(entry["obj"]["validated_at_utc"])
                        for entry in sheet_validations
                    ]
                    att_capture_times = [
                        parse_strict_timestamp(entry["obj"]["captured_at_utc"])
                        for entry in bound_entries2
                        if entry["obj"]["purpose"] == "attestation" and entry["sha256"] == prov["attestation_capture_artifact_sha256"]
                    ]
                    reference_times = [t for t in [*validation_times, *att_capture_times] if t is not None]
                    if terminal_at is not None and reference_times and terminal_at < max(reference_times):
                        consistency.append("provenance terminal timestamp predates referenced validation/attestation capture timestamps — terminal ordering broken")
                    att_entries = [
                        entry for entry in bound_entries2
                        if entry["obj"]["purpose"] == "attestation" and entry["sha256"] == prov["attestation_capture_artifact_sha256"]
                    ]
                    if not att_entries:
                        consistency.append("provenance attestation digest matches no actual attestation artifact")
                    else:
                        try:
                            att_raw = base64.b64decode(att_entries[0]["obj"]["raw_content_base64"], validate=True)
                            att_obj = strict_json_bytes(att_raw)
                            att_problems = validate_attestation_object(att_obj)
                            if att_problems:
                                consistency.append(f"referenced attestation object invalid: {att_problems[0]}")
                            else:
                                if att_obj["challenge_nonce"] != challenge_obj["challenge_nonce"]:
                                    consistency.append("referenced attestation nonce does not match the challenge")
                                if att_obj["reviewer_pseudonym"] != challenge_obj["reviewer_pseudonym"]:
                                    consistency.append("referenced attestation reviewer does not match the challenge")
                                if att_obj["canonical_sheet_sha256"] != prov["canonical_sheet_sha256"]:
                                    consistency.append("referenced attestation binds a different sheet digest than the canonical sheet")
                                att_validations = attestation_validation_entries(att_obj, sheet_validations)
                                if not att_validations:
                                    consistency.append("referenced attestation does not bind a clean validation over the sheet")
                                elif att_obj["schema"] == BOUND_ATTESTATION_SCHEMA and att_capture_times[0] < max(
                                    parse_strict_timestamp(entry["obj"]["validated_at_utc"]) for entry in att_validations
                                ):
                                    consistency.append("referenced attestation capture predates its bound validation")
                        except (ValueError, json.JSONDecodeError) as exc:
                            consistency.append(f"referenced attestation raw bytes are not strict JSON: {exc}")
        if consistency:
            inconsistencies.append(
                f"provenance artifact is schema-valid but cross-artifact inconsistent — quarantine-required inconsistency, terminal state not derived: {consistency[0]}"
            )
            inconsistencies.extend(consistency[1:])
        else:
            terminal_state = prov["terminal_state"]
            state = terminal_state.upper()
    elif prov_entry and prov_entry["problems"]:
        inconsistencies.append("provenance artifact invalid — quarantine-required inconsistency")
    print(json.dumps({
        "status": "ok",
        "state": state,
        "terminal_state": terminal_state,
        "inconsistencies": inconsistencies,
    }, sort_keys=True))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="I1 core human intake — direct identity materialization state machine")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--workflow", required=True, choices=WORKFLOWS)
    p.add_argument("--sheet-kind", required=True, choices=SHEET_KINDS)
    p.add_argument("--review-stage", required=True, choices=REVIEW_STAGES)
    p.add_argument("--reviewer-pseudonym", required=True)
    p.add_argument("--cohort-binding-sha256", required=True)
    p.add_argument("--prior-stage-provenance-sha256")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("capture")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--purpose", required=True, choices=("judgment-answer", "attestation"))
    p.add_argument("--channel", required=True, choices=CHANNELS)
    p.add_argument("--capture-method", required=True, choices=CAPTURE_METHODS)
    p.add_argument("--raw-file", required=True)
    p.add_argument("--platform-actor")
    p.add_argument("--evidence-strength", default="unknown", choices=EVIDENCE_STRENGTHS)
    p.add_argument("--notes")
    p.add_argument("--mediated", action="store_true")
    p.add_argument("--mediator-type", choices=MEDIATOR_TYPES)
    p.add_argument("--mediator-identity")
    p.add_argument("--mediation-description")
    p.set_defaults(func=cmd_capture)

    p = sub.add_parser("materialize")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--capture-index", required=True, type=int)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_materialize)

    p = sub.add_parser("record-validation")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--sheet", required=True)
    p.add_argument("--validator-name", required=True)
    p.add_argument("--validator-script-sha256")
    p.add_argument("--validator-report", required=True)
    p.set_defaults(func=cmd_record_validation)

    p = sub.add_parser("present")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--sheet", required=True)
    p.add_argument("--out-attestation")
    p.add_argument("--validation-index", type=int)
    p.set_defaults(func=cmd_present)

    p = sub.add_parser("seal")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--sheet", required=True)
    p.add_argument("--answer-capture-index", required=True, type=int)
    p.add_argument("--validation-index", required=True, type=int)
    p.add_argument("--attestation-capture-index", required=True, type=int)
    p.set_defaults(func=cmd_seal)

    p = sub.add_parser("quarantine")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_quarantine)

    p = sub.add_parser("validate-artifact")
    p.add_argument("artifact_path")
    p.add_argument("--now")
    p.set_defaults(func=cmd_validate_artifact)

    p = sub.add_parser("status")
    p.add_argument("--session-dir", required=True)
    p.set_defaults(func=cmd_status)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
