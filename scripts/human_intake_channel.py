#!/usr/bin/env python3
"""I3a offline channel-evidence intake core.

Transport-evidence ingress for human judgment bytes across manual files,
Devin/manual exports, AI-agent relay declarations, and GitHub-exported
comments. This module records byte lineage only: it never interprets verdict
meaning, never performs network/API retrieval, and never reimplements I1
materialize/validation/attestation/seal/scoring. The only delegated I1
operation is raw-byte capture.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evidence_containment as ec  # noqa: E402
import human_intake as hi  # noqa: E402

CHANNEL_EVIDENCE_SCHEMA = "mumei-demo.human-intake-channel-evidence/v0"
CHANNEL_CAPTURE_LINK_SCHEMA = "mumei-demo.human-intake-channel-capture-link/v0"

CHANNEL_BOUNDARY = (
    "channel intake provenance only — transport attribution and byte lineage, never proof of humanity, "
    "independence, verdict truth, approval, correctness, adequacy, or production acceptance"
)

RETRIEVAL_METHODS = (
    "operator-file",
    "operator-stdin",
    "manual-export",
    "agent-export",
    "github-api",
    "other-documented",
)
EXTRACTION_RULES = ("operator-verbatim", "identity", "github-comment-body-json-string-v0")
MAX_CONTENT_BYTES = 1048576
MAX_TRANSCRIPT_BYTES = 4194304
EVIDENCE_RE = re.compile(r"^channel-evidence-(\d{6})\.json$")
LINK_RE = re.compile(r"^channel-capture-link-(\d{6})\.json$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _out(payload: dict) -> int:
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 0


def _sanitize_public_problem(problem: str) -> str:
    # Exact-key failures must not echo attacker-controlled extra key bytes into
    # stdout. Keep the failure class without carrying object content.
    return re.sub(r"(?:missing|unknown) keys \[.*\]$", "exact-keys violation", str(problem))


def _error(reason: str, **extra) -> int:
    payload = {"status": "error", "reason": _sanitize_public_problem(reason)}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 2


def _strict_json_problem(exc) -> str:
    """Return a non-echoing strict-JSON failure class for stdout/problems."""
    text = str(exc)
    if "duplicate object key" in text:
        return "strict JSON parse failure: duplicate object key rejected"
    if "non-finite constant" in text:
        return "strict JSON parse failure: non-finite constant rejected"
    if "overflowing numeric literal" in text:
        return "strict JSON parse failure: overflowing numeric literal rejected"
    if "strict UTF-8" in text:
        return "strict JSON parse failure: artifact bytes are not strict UTF-8"
    return "strict JSON parse failure"


def _strict_now(value: str | None):
    if value is None:
        return datetime.now(timezone.utc)
    parsed = hi.parse_strict_timestamp(value)
    if parsed is None:
        raise ValueError("--now must be a strict UTC timestamp")
    return parsed


def strict_utc_now() -> str:
    """Strict whole-second UTC timestamp used for newly written artifacts."""
    return hi.now_utc()


def parse_indexed_filename(name: str, prefix: str) -> int | None:
    """Parse the exact zero-padded positive index in a channel artifact filename."""
    match = re.fullmatch(re.escape(prefix) + r"(\d{6})\.json", name)
    if match is None:
        return None
    index = int(match.group(1))
    return index if 1 <= index <= 999999 else None


def next_artifact_index(session_dir: Path, prefix: str) -> int:
    """Allocate maximum existing lexical channel-artifact index + 1."""
    highest = 0
    for path in Path(session_dir).glob(prefix + "*.json"):
        index = parse_indexed_filename(path.name, prefix)
        if index is not None:
            highest = max(highest, index)
    index = highest + 1
    if index > 999999:
        raise ec.OverwriteConflict("channel artifact index space exhausted")
    return index


def read_closed_input(path_or_dash: str) -> bytes:
    """Read stdin once for ``-`` or closed-read a regular non-symlink input file."""
    if path_or_dash == "-":
        return sys.stdin.buffer.read()
    return ec.closed_read_bytes(Path(path_or_dash))


def decode_checked_base64(text: str, expected_sha256: str, expected_count: int, label: str) -> tuple[bytes | None, list[str]]:
    """Decode strict base64 and verify exact digest/byte-count metadata."""
    problems: list[str] = []
    if not isinstance(text, str) or not text or re.search(r"\s", text):
        return None, [f"{label}: non-empty whitespace-free base64 string required"]
    try:
        decoded = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None, [f"{label}: does not decode as standard base64"]
    if not decoded:
        problems.append(f"{label}: empty decoded bytes invalid")
    if not isinstance(expected_sha256, str) or not SHA256_RE.match(expected_sha256):
        problems.append(f"{label}: digest metadata must be lowercase 64-hex")
    elif hi.sha256_hex(decoded) != expected_sha256:
        problems.append(f"{label}: digest metadata mismatch")
    if not isinstance(expected_count, int) or isinstance(expected_count, bool):
        problems.append(f"{label}: byte-count metadata must be an integer")
    elif len(decoded) != expected_count:
        problems.append(f"{label}: byte-count metadata mismatch")
    return decoded, problems


def validate_source_object(obj, problems: list[str]) -> None:
    """Validate the exact transport-source object shape and closed enum."""
    initial = len(problems)
    problems.extend(hi._exact_keys(obj, ("retrieval_method", "channel_locator", "platform_object_id"), "channel_evidence.source"))
    if len(problems) != initial:
        return
    if obj["retrieval_method"] not in RETRIEVAL_METHODS:
        problems.append("channel_evidence.source.retrieval_method: enum violation")
    if not isinstance(obj["channel_locator"], str):
        problems.append("channel_evidence.source.channel_locator: string required")
    if obj["platform_object_id"] is not None and not isinstance(obj["platform_object_id"], str):
        problems.append("channel_evidence.source.platform_object_id: string or null required")


def validate_transcript_object(obj, problems: list[str]) -> None:
    """Validate exact transcript object shape, nullness closure, and digest/count bytes."""
    initial = len(problems)
    problems.extend(hi._exact_keys(
        obj,
        ("transcript_base64", "transcript_sha256", "transcript_byte_count", "extraction_rule"),
        "channel_evidence.transport_transcript",
    ))
    if len(problems) != initial:
        return
    fields = (obj["transcript_base64"], obj["transcript_sha256"], obj["transcript_byte_count"])
    if any(field is None for field in fields) and any(field is not None for field in fields):
        problems.append("channel_evidence.transport_transcript: transcript fields must be all null or all non-null")
    if obj["extraction_rule"] not in EXTRACTION_RULES:
        problems.append("channel_evidence.transport_transcript.extraction_rule: enum violation")
    if obj["transcript_base64"] is not None:
        decoded, decode_problems = decode_checked_base64(
            obj["transcript_base64"],
            obj["transcript_sha256"],
            obj["transcript_byte_count"],
            "channel_evidence.transport_transcript.transcript_base64",
        )
        problems.extend(decode_problems)
        if decoded is not None and len(decoded) > MAX_TRANSCRIPT_BYTES:
            problems.append("channel_evidence.transport_transcript: decoded size exceeds 4194304")
    if obj["extraction_rule"] == "operator-verbatim" and obj["transcript_base64"] is not None:
        problems.append("channel_evidence.transport_transcript: operator-verbatim requires null transcript")
    if obj["extraction_rule"] in ("identity", "github-comment-body-json-string-v0") and obj["transcript_base64"] is None:
        problems.append("channel_evidence.transport_transcript: extraction rule requires transcript")


def validate_artifact_bytes(raw: bytes, now=None) -> tuple[object | None, list[str]]:
    """Strictly parse and validate either I3 channel artifact schema."""
    try:
        obj = hi.strict_json_bytes(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, [_strict_json_problem(exc)]
    if not isinstance(obj, dict):
        return None, ["artifact must be a JSON object"]
    schema = obj.get("schema")
    if schema == CHANNEL_EVIDENCE_SCHEMA:
        return obj, validate_channel_evidence(obj, now=now)
    if schema == CHANNEL_CAPTURE_LINK_SCHEMA:
        return obj, validate_channel_link(obj, now=now)
    return obj, ["unknown channel artifact schema"]


def _b64decode_exact(value, label: str, problems: list[str], maximum: int) -> bytes | None:
    if not isinstance(value, str) or not value or re.search(r"\s", value):
        problems.append(f"{label}: non-empty whitespace-free base64 string required")
        return None
    try:
        decoded = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        problems.append(f"{label}: does not decode as standard base64")
        return None
    if not (1 <= len(decoded) <= maximum):
        problems.append(f"{label}: decoded size outside 1..{maximum}")
    return decoded


def _exact_mediation_problems(mediation, label: str) -> list[str]:
    problems = hi._exact_keys(
        mediation,
        ("mediated", "mediator_type", "mediator_identity", "mediation_description"),
        label,
    )
    if problems:
        return problems
    if not isinstance(mediation["mediated"], bool):
        problems.append(f"{label}.mediated: boolean required")
    if mediation["mediator_type"] not in hi.MEDIATOR_TYPES:
        problems.append(f"{label}.mediator_type: enum violation")
    if not isinstance(mediation["mediator_identity"], str):
        problems.append(f"{label}.mediator_identity: string required")
    if not isinstance(mediation["mediation_description"], str):
        problems.append(f"{label}.mediation_description: string required")
    if mediation["mediated"] is False:
        if mediation["mediator_type"] != "none":
            problems.append(f"{label}: unmediated requires mediator_type none")
        if mediation["mediator_identity"] or mediation["mediation_description"]:
            problems.append(f"{label}: unmediated requires empty identity and description")
    if mediation["mediated"] is True:
        if mediation["mediator_type"] == "none":
            problems.append(f"{label}: mediated requires non-none mediator_type")
        if not mediation["mediator_identity"] or not mediation["mediation_description"]:
            problems.append(f"{label}: mediated requires non-empty identity and description")
    return problems


def _validate_channel_evidence(obj, challenge=None, now=None) -> list[str]:
    problems = hi._exact_keys(obj, (
        "schema", "intake_session_id", "channel_evidence_index", "purpose", "channel",
        "capture_method", "challenge_nonce", "content_base64", "content_sha256",
        "content_byte_count", "acquired_at_utc", "source", "channel_actor", "mediation",
        "transport_transcript", "privacy_class", "boundary",
    ), "channel_evidence")
    if problems:
        return problems
    if obj["schema"] != CHANNEL_EVIDENCE_SCHEMA:
        problems.append("channel_evidence.schema: exact schema mismatch")
    if not isinstance(obj["intake_session_id"], str) or not hi.HEX32_RE.match(obj["intake_session_id"]):
        problems.append("channel_evidence.intake_session_id: lowercase 32-hex required")
    index = obj["channel_evidence_index"]
    if not isinstance(index, int) or isinstance(index, bool) or not (1 <= index <= 999999):
        problems.append("channel_evidence.channel_evidence_index: integer 1..999999 required")
    if obj["purpose"] not in ("judgment-answer", "attestation"):
        problems.append("channel_evidence.purpose: enum violation")
    if obj["channel"] not in hi.CHANNELS:
        problems.append("channel_evidence.channel: enum violation")
    if obj["capture_method"] not in hi.CAPTURE_METHODS:
        problems.append("channel_evidence.capture_method: enum violation")
    if not isinstance(obj["challenge_nonce"], str) or not hi.HEX32_RE.match(obj["challenge_nonce"]):
        problems.append("channel_evidence.challenge_nonce: lowercase 32-hex required")

    decoded = _b64decode_exact(obj["content_base64"], "channel_evidence.content_base64", problems, MAX_CONTENT_BYTES)
    if decoded is not None:
        if obj["content_sha256"] != hi.sha256_hex(decoded):
            problems.append("channel_evidence.content_sha256: digest of decoded bytes mismatch")
        if obj["content_byte_count"] != len(decoded):
            problems.append("channel_evidence.content_byte_count: exact decoded byte length mismatch")
    if not isinstance(obj["content_sha256"], str) or not SHA256_RE.match(obj["content_sha256"]):
        problems.append("channel_evidence.content_sha256: lowercase 64-hex required")
    if not isinstance(obj["content_byte_count"], int) or isinstance(obj["content_byte_count"], bool):
        problems.append("channel_evidence.content_byte_count: integer required")

    hi._timestamp_field(obj, "acquired_at_utc", "channel_evidence", problems)
    acquired = hi.parse_strict_timestamp(obj.get("acquired_at_utc"))
    if acquired is not None and now is not None and acquired > now:
        problems.append("channel_evidence.acquired_at_utc: timestamp in the future")

    source = obj["source"]
    source_problems = hi._exact_keys(source, ("retrieval_method", "channel_locator", "platform_object_id"), "channel_evidence.source")
    problems.extend(source_problems)
    if not source_problems:
        if source["retrieval_method"] not in RETRIEVAL_METHODS:
            problems.append("channel_evidence.source.retrieval_method: enum violation")
        if not isinstance(source["channel_locator"], str):
            problems.append("channel_evidence.source.channel_locator: string required")
        if source["platform_object_id"] is not None and not isinstance(source["platform_object_id"], str):
            problems.append("channel_evidence.source.platform_object_id: string or null required")

    actor = obj["channel_actor"]
    actor_problems = hi._exact_keys(
        actor,
        ("claimed_reviewer_pseudonym", "platform_actor", "evidence_strength", "notes"),
        "channel_evidence.channel_actor",
    )
    problems.extend(actor_problems)
    if not actor_problems:
        if not isinstance(actor["claimed_reviewer_pseudonym"], str) or not actor["claimed_reviewer_pseudonym"]:
            problems.append("channel_evidence.channel_actor.claimed_reviewer_pseudonym: non-empty string required")
        if actor["platform_actor"] is not None and not isinstance(actor["platform_actor"], str):
            problems.append("channel_evidence.channel_actor.platform_actor: string or null required")
        if actor["evidence_strength"] not in hi.EVIDENCE_STRENGTHS:
            problems.append("channel_evidence.channel_actor.evidence_strength: enum violation")
        if not isinstance(actor["notes"], str):
            problems.append("channel_evidence.channel_actor.notes: string required")

    problems.extend(_exact_mediation_problems(obj["mediation"], "channel_evidence.mediation"))

    transcript = obj["transport_transcript"]
    tr_problems = hi._exact_keys(
        transcript,
        ("transcript_base64", "transcript_sha256", "transcript_byte_count", "extraction_rule"),
        "channel_evidence.transport_transcript",
    )
    problems.extend(tr_problems)
    transcript_bytes = None
    if not tr_problems:
        fields = (transcript["transcript_base64"], transcript["transcript_sha256"], transcript["transcript_byte_count"])
        if any(field is None for field in fields) and any(field is not None for field in fields):
            problems.append("channel_evidence.transport_transcript: transcript fields must be all null or all non-null")
        if transcript["extraction_rule"] not in EXTRACTION_RULES:
            problems.append("channel_evidence.transport_transcript.extraction_rule: enum violation")
        if transcript["transcript_base64"] is not None:
            if not isinstance(transcript["transcript_sha256"], str) or not SHA256_RE.match(transcript["transcript_sha256"]):
                problems.append("channel_evidence.transport_transcript.transcript_sha256: lowercase 64-hex required")
            if not isinstance(transcript["transcript_byte_count"], int) or isinstance(transcript["transcript_byte_count"], bool):
                problems.append("channel_evidence.transport_transcript.transcript_byte_count: integer required")
            transcript_bytes = _b64decode_exact(
                transcript["transcript_base64"],
                "channel_evidence.transport_transcript.transcript_base64",
                problems,
                MAX_TRANSCRIPT_BYTES,
            )
            if transcript_bytes is not None:
                if transcript["transcript_sha256"] != hi.sha256_hex(transcript_bytes):
                    problems.append("channel_evidence.transport_transcript.transcript_sha256: digest mismatch")
                if transcript["transcript_byte_count"] != len(transcript_bytes):
                    problems.append("channel_evidence.transport_transcript.transcript_byte_count: byte count mismatch")
        elif transcript["transcript_sha256"] is not None or transcript["transcript_byte_count"] is not None:
            problems.append("channel_evidence.transport_transcript: null transcript requires null digest/count")

        rule = transcript["extraction_rule"]
        if rule == "operator-verbatim" and transcript["transcript_base64"] is not None:
            problems.append("channel_evidence.transport_transcript: operator-verbatim requires null transcript")
        if rule in ("identity", "github-comment-body-json-string-v0") and transcript["transcript_base64"] is None:
            problems.append("channel_evidence.transport_transcript: extraction rule requires transcript")
        if rule == "identity" and decoded is not None and transcript_bytes is not None and decoded != transcript_bytes:
            problems.append("channel_evidence.transport_transcript: identity extraction content/transcript byte mismatch")
        if rule == "github-comment-body-json-string-v0" and transcript_bytes is not None and decoded is not None:
            extracted, metadata, extraction_problems = extract_transcript_content(rule, transcript_bytes)
            if extraction_problems:
                problems.append("channel_evidence.transport_transcript: github extraction transcript invalid")
            else:
                if extracted != decoded:
                    problems.append("channel_evidence.transport_transcript: github extraction content mismatch")
                if isinstance(source, dict):
                    object_id = metadata.get("platform_object_id")
                    if object_id is not None and source.get("platform_object_id") != object_id:
                        problems.append("channel_evidence.source.platform_object_id: github transcript id mismatch")
                    locator = metadata.get("channel_locator")
                    if locator is not None and source.get("channel_locator") not in ("", locator):
                        problems.append("channel_evidence.source.channel_locator: github transcript html_url mismatch")
                login = metadata.get("platform_actor")
                if login is not None and isinstance(actor, dict) and actor.get("platform_actor") is not None and actor.get("platform_actor") != login:
                    problems.append("channel_evidence.channel_actor.platform_actor: github transcript user.login mismatch")

    if obj["privacy_class"] != "private":
        problems.append("channel_evidence.privacy_class: exact 'private' required")
    if obj["boundary"] != CHANNEL_BOUNDARY:
        problems.append("channel_evidence.boundary: exact boundary string required")

    if obj["channel"] == "ai-agent-relay":
        med = obj["mediation"]
        if isinstance(med, dict) and (med.get("mediated") is not True or med.get("mediator_type") != "ai-agent"):
            problems.append("channel_evidence: ai-agent-relay requires mediated ai-agent mediation")
        if obj["capture_method"] != "agent-transcription":
            problems.append("channel_evidence: ai-agent-relay requires agent-transcription capture method")
        if isinstance(actor, dict) and actor.get("evidence_strength") != "agent-relayed-assertion":
            problems.append("channel_evidence: ai-agent-relay requires agent-relayed-assertion evidence strength")

    notes = actor.get("notes", "") if isinstance(actor, dict) else ""
    med_desc = obj["mediation"].get("mediation_description", "") if isinstance(obj["mediation"], dict) else ""
    retrieval = source.get("retrieval_method") if isinstance(source, dict) else None
    if (obj["channel"] == "other-documented" or retrieval == "other-documented") and not notes and not med_desc:
        problems.append("channel_evidence: other-documented requires non-empty notes or mediation description")

    if challenge is not None:
        if obj["intake_session_id"] != challenge["intake_session_id"]:
            problems.append("channel_evidence intake_session_id does not match the challenge")
        if obj["challenge_nonce"] != challenge["challenge_nonce"]:
            problems.append("channel_evidence challenge_nonce does not match the challenge nonce")
        claimed = actor.get("claimed_reviewer_pseudonym") if isinstance(actor, dict) else None
        if claimed != challenge["reviewer_pseudonym"]:
            problems.append("channel_evidence claimed reviewer does not match the challenge reviewer")
        issued = hi.parse_strict_timestamp(challenge.get("issued_at_utc"))
        if acquired is not None and issued is not None and acquired < issued:
            problems.append("channel_evidence.acquired_at_utc predates challenge issuance")
    return problems


def validate_channel_evidence(obj, now=None) -> list[str]:
    """Validate one channel-evidence object without session/challenge binding context."""
    return _validate_channel_evidence(obj, challenge=None, now=now)


def validate_channel_link(obj, now=None) -> list[str]:
    problems = hi._exact_keys(obj, (
        "schema", "intake_session_id", "link_index", "channel_evidence_sha256",
        "capture_artifact_sha256", "purpose", "channel", "content_sha256",
        "content_byte_count", "linked_at_utc", "privacy_class", "boundary",
    ), "channel_capture_link")
    if problems:
        return problems
    if obj["schema"] != CHANNEL_CAPTURE_LINK_SCHEMA:
        problems.append("channel_capture_link.schema: exact schema mismatch")
    if not isinstance(obj["intake_session_id"], str) or not hi.HEX32_RE.match(obj["intake_session_id"]):
        problems.append("channel_capture_link.intake_session_id: lowercase 32-hex required")
    index = obj["link_index"]
    if not isinstance(index, int) or isinstance(index, bool) or not (1 <= index <= 999999):
        problems.append("channel_capture_link.link_index: integer 1..999999 required")
    for key in ("channel_evidence_sha256", "capture_artifact_sha256", "content_sha256"):
        if not isinstance(obj[key], str) or not SHA256_RE.match(obj[key]):
            problems.append(f"channel_capture_link.{key}: lowercase 64-hex required")
    if obj["purpose"] not in ("judgment-answer", "attestation"):
        problems.append("channel_capture_link.purpose: enum violation")
    if obj["channel"] not in hi.CHANNELS:
        problems.append("channel_capture_link.channel: enum violation")
    if not isinstance(obj["content_byte_count"], int) or isinstance(obj["content_byte_count"], bool) or obj["content_byte_count"] < 1:
        problems.append("channel_capture_link.content_byte_count: positive integer required")
    hi._timestamp_field(obj, "linked_at_utc", "channel_capture_link", problems)
    linked = hi.parse_strict_timestamp(obj.get("linked_at_utc"))
    if linked is not None and now is not None and linked > now:
        problems.append("channel_capture_link.linked_at_utc: timestamp in the future")
    if obj["privacy_class"] != "private":
        problems.append("channel_capture_link.privacy_class: exact 'private' required")
    if obj["boundary"] != CHANNEL_BOUNDARY:
        problems.append("channel_capture_link.boundary: exact boundary string required")
    return problems


def extract_transcript_content(rule: str, transcript: bytes) -> tuple[bytes | None, dict, list[str]]:
    """Mechanically decapsulate transport content under one exact extraction rule.

    Returns ``(content, metadata, problems)``. Metadata is transport-only and
    never authority: ``platform_object_id``, ``platform_actor`` and
    ``channel_locator`` are included only when mechanically present in the
    transcript. No verdict text is interpreted.
    """
    if rule == "identity":
        return transcript, {}, []
    if rule != "github-comment-body-json-string-v0":
        return None, {}, [f"unsupported extraction rule: {rule}"]
    try:
        obj = hi.strict_json_bytes(transcript)
    except (ValueError, json.JSONDecodeError) as exc:
        return None, {}, [_strict_json_problem(exc)]
    if not isinstance(obj, dict):
        return None, {}, ["github transcript must be an object"]
    problems = []
    if "body" not in obj or not isinstance(obj["body"], str):
        problems.append("github transcript body missing or not a JSON string")
    comment_id = obj.get("id")
    if not isinstance(comment_id, int) or isinstance(comment_id, bool) or not (1 <= comment_id <= 9223372036854775807):
        problems.append("github comment id missing or outside integer range 1..9223372036854775807")
    if problems:
        return None, {}, problems
    metadata = {"platform_object_id": str(comment_id)}
    user = obj.get("user")
    if isinstance(user, dict) and isinstance(user.get("login"), str):
        metadata["platform_actor"] = user["login"]
    html_url = obj.get("html_url")
    if isinstance(html_url, str):
        metadata["channel_locator"] = html_url
    try:
        content = obj["body"].encode("utf-8")
    except UnicodeEncodeError:
        return None, {}, ["github transcript body has no exact UTF-8 encoding"]
    return content, metadata, []


def extract_github_comment_body(transcript: bytes) -> tuple[bytes, dict]:
    content, metadata, problems = extract_transcript_content("github-comment-body-json-string-v0", transcript)
    if problems:
        raise ValueError(problems[0])
    return content, metadata


def _load_channel_file(path: Path, pattern: re.Pattern, validator, challenge, now):
    name = path.name
    match = pattern.fullmatch(name)
    if match is None:
        return {"path": name, "obj": None, "sha256": None, "problems": ["malformed channel artifact filename"]}
    try:
        st = os.lstat(path)
    except OSError:
        return {"path": name, "obj": None, "sha256": None, "problems": ["channel artifact is not stat-able"]}
    if stat.S_ISLNK(st.st_mode):
        return {"path": name, "obj": None, "sha256": None, "problems": ["channel artifact is a symlink — never followed"]}
    if not stat.S_ISREG(st.st_mode):
        return {"path": name, "obj": None, "sha256": None, "problems": ["channel artifact is not a regular file — never opened"]}
    try:
        raw = path.read_bytes()
    except OSError:
        return {"path": name, "obj": None, "sha256": None, "problems": ["channel artifact bytes unreadable"]}
    try:
        obj = hi.strict_json_bytes(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        return {"path": name, "obj": None, "sha256": hi.sha256_hex(raw), "problems": [_strict_json_problem(exc)]}
    if not isinstance(obj, dict):
        return {"path": name, "obj": None, "sha256": hi.sha256_hex(raw), "problems": ["channel artifact must be a JSON object"]}
    problems = validator(obj, challenge=challenge, now=now) if validator is _validate_channel_evidence else validator(obj, now=now)
    index_key = "channel_evidence_index" if validator is _validate_channel_evidence else "link_index"
    if isinstance(obj.get(index_key), int) and obj[index_key] != int(match.group(1)):
        problems = problems + ["channel artifact filename index does not match schema index"]
    return {"path": name, "obj": obj, "sha256": hi.sha256_hex(raw), "problems": problems}


def scan_channel_artifacts(session_dir: Path, challenge=None, now=None, captures=None):
    out = {"evidence": [], "links": [], "problems": []}
    session_dir = Path(session_dir)
    session_problem = hi.session_dir_problem(session_dir)
    if session_problem is not None:
        out["problems"].append(session_problem)
        return out
    if not session_dir.is_dir():
        out["problems"].append("session dir is absent or not a directory")
        return out
    evidence_paths = sorted(session_dir.glob("channel-evidence-*.json"))
    link_paths = sorted(session_dir.glob("channel-capture-link-*.json"))
    for path in evidence_paths:
        entry = _load_channel_file(path, EVIDENCE_RE, _validate_channel_evidence, challenge, now)
        out["evidence"].append(entry)
        out["problems"].extend(f"{entry['path']}: {problem}" for problem in entry["problems"])
    for path in link_paths:
        entry = _load_channel_file(path, LINK_RE, validate_channel_link, challenge, now)
        out["links"].append(entry)
        out["problems"].extend(f"{entry['path']}: {problem}" for problem in entry["problems"])

    valid_evidence = [entry for entry in out["evidence"] if entry["obj"] is not None and not entry["problems"]]
    seen_indexes = {}
    for entry in valid_evidence:
        idx = entry["obj"]["channel_evidence_index"]
        if idx in seen_indexes:
            out["problems"].append(f"duplicate channel evidence index {idx} across valid artifacts")
        seen_indexes[idx] = entry
    attestation = [entry for entry in valid_evidence if entry["obj"]["purpose"] == "attestation"]
    if len(attestation) > 1:
        out["problems"].append("multiple attestation-purpose channel evidence artifacts")
    valid_links = [entry for entry in out["links"] if entry["obj"] is not None and not entry["problems"]]
    link_indexes = {}
    for entry in valid_links:
        idx = entry["obj"]["link_index"]
        if idx in link_indexes:
            out["problems"].append(f"duplicate channel link index {idx} across valid artifacts")
        link_indexes[idx] = entry
    evidence_by_digest = {entry["sha256"]: entry for entry in valid_evidence}
    capture_entries = captures or []
    capture_by_digest = {
        entry["sha256"]: entry for entry in capture_entries
        if entry.get("obj") is not None and not entry.get("problems")
    }
    referenced_evidence = {}
    referenced_captures = {}
    for entry in valid_links:
        obj = entry["obj"]
        ev_digest = obj["channel_evidence_sha256"]
        cap_digest = obj["capture_artifact_sha256"]
        if ev_digest in referenced_evidence and referenced_evidence[ev_digest] != entry["path"]:
            out["problems"].append(f"multiple channel links reference evidence digest {ev_digest}")
        else:
            referenced_evidence[ev_digest] = entry["path"]
        if cap_digest in referenced_captures and referenced_captures[cap_digest] != entry["path"]:
            out["problems"].append(f"multiple channel links reference capture digest {cap_digest}")
        else:
            referenced_captures[cap_digest] = entry["path"]
        evidence = evidence_by_digest.get(ev_digest)
        if evidence is None:
            out["problems"].append(f"{entry['path']}: referenced channel evidence artifact absent or invalid")
            continue
        ev = evidence["obj"]
        mismatches = []
        for key in ("intake_session_id", "purpose", "channel", "content_sha256", "content_byte_count"):
            if obj[key] != ev[key]:
                mismatches.append(key)
        if mismatches:
            out["problems"].append(f"{entry['path']}: link/evidence mismatch on {','.join(mismatches)}")
        capture = capture_by_digest.get(cap_digest)
        if capture is None:
            out["problems"].append(f"{entry['path']}: referenced capture artifact absent or invalid")
        elif not mismatches:
            pair_problems = validate_link_pair(challenge, evidence, capture, obj) if challenge is not None else _link_cross_problems(obj, ev, capture["obj"])
            if pair_problems:
                out["problems"].append(f"{entry['path']}: {pair_problems[0]}")
    return out


def _load_valid_challenge(session_dir: Path):
    session = hi.load_session_artifacts(session_dir)
    challenge_entry = session["challenge"]
    if challenge_entry is None or challenge_entry["obj"] is None:
        return session, None, "no valid challenge artifact in session"
    if challenge_entry["problems"]:
        return session, None, f"challenge artifact invalid: {challenge_entry['problems'][0]}"
    return session, challenge_entry["obj"], None


def load_mutation_state(session_dir: Path):
    session_dir = Path(session_dir)
    problem = hi.session_dir_problem(session_dir)
    if problem:
        return None, problem
    if not session_dir.is_dir():
        return None, "session dir is absent or not a directory"
    if os.path.lexists(session_dir / "provenance.json"):
        return None, "provenance occupant exists — terminal write-once ambiguity; channel ingestion refused"
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return None, error
    integrity = hi.session_integrity_problems(session, challenge)
    if integrity:
        return None, f"session integrity violation: {integrity[0]}"
    channel = scan_channel_artifacts(
        session_dir,
        challenge=challenge,
        now=datetime.now(timezone.utc),
        captures=session["captures"],
    )
    if channel["problems"]:
        return None, f"channel artifact contamination: {channel['problems'][0]}"
    return {
        "session_dir": session_dir,
        "session": session,
        "challenge": challenge,
        "channel": channel,
    }, None


def load_validated_session(session_dir: Path) -> tuple[dict | None, dict | None, list[str]]:
    """Load the I1 session/challenge and enforce all I3 mutation guards."""
    state, error = load_mutation_state(session_dir)
    if error:
        return None, None, [error]
    return state["session"], state["challenge"], []


def scan_channel_evidence(session_dir: Path) -> list[dict]:
    """Scan channel-evidence artifacts without mutation or repair."""
    return scan_channel_artifacts(Path(session_dir))["evidence"]


def scan_channel_links(session_dir: Path) -> list[dict]:
    """Scan channel-capture-link artifacts without mutation or repair."""
    return scan_channel_artifacts(Path(session_dir))["links"]


def load_channel_evidence(session_dir: Path, index: int) -> tuple[dict | None, str | None, list[str]]:
    """Load exactly one channel-evidence artifact by exact positive index."""
    matches = [
        entry for entry in scan_channel_evidence(session_dir)
        if entry["obj"] is not None and entry["obj"].get("channel_evidence_index") == index
    ]
    if len(matches) != 1:
        return None, None, ["channel evidence absent or ambiguous"]
    entry = matches[0]
    return entry["obj"], entry["sha256"], entry["problems"]


def _next_index(session_dir: Path, pattern: re.Pattern, prefix: str) -> int:
    highest = 0
    for path in session_dir.glob(prefix + "*.json"):
        match = pattern.fullmatch(path.name)
        if match is not None:
            highest = max(highest, int(match.group(1)))
    return highest + 1


def _decode_content(evidence) -> bytes:
    return base64.b64decode(evidence["content_base64"], validate=True)


def _mediation_from_args(args) -> dict:
    mediated = bool(args.mediated)
    return {
        "mediated": mediated,
        "mediator_type": args.mediator_type or ("none" if not mediated else None),
        "mediator_identity": args.mediator_identity or "",
        "mediation_description": args.mediation_description or "",
    }


def _read_input_bytes(value: str) -> bytes:
    return read_closed_input(value)


def collect_content_bytes(args) -> tuple[bytes | None, bytes | None, dict, list[str]]:
    """Closed-read content/transcript inputs and apply exact mechanical extraction."""
    problems: list[str] = []
    if (args.content_file is None) == (not args.derive_content):
        return None, None, {}, ["exactly one of --content-file or --derive-content is required"]
    if args.transport_transcript_file == "-":
        return None, None, {}, ["--transport-transcript-file must be a closed file path, not stdin"]
    if args.derive_content:
        if not args.transport_transcript_file:
            return None, None, {}, ["--derive-content requires --transport-transcript-file"]
        if not args.extraction_rule or args.extraction_rule == "operator-verbatim":
            return None, None, {}, ["--derive-content requires an explicit non-operator extraction rule"]
    if not args.transport_transcript_file and args.extraction_rule not in (None, "operator-verbatim"):
        return None, None, {}, ["non-verbatim extraction rule requires --transport-transcript-file"]

    transcript = None
    if args.transport_transcript_file:
        try:
            transcript = read_closed_input(args.transport_transcript_file)
        except (ec.UntrustedSourceRefused, FileNotFoundError, OSError):
            problems.append("transport transcript input failed closed-read closure")
    content = None
    if args.content_file is not None:
        try:
            content = read_closed_input(args.content_file)
        except (ec.UntrustedSourceRefused, FileNotFoundError, OSError):
            problems.append("content input failed closed-read closure")
    if problems:
        return None, None, {}, problems

    extracted_meta: dict = {}
    if transcript is not None:
        rule = args.extraction_rule or "identity"
        if rule == "operator-verbatim":
            return None, None, {}, ["explicit operator-verbatim cannot carry a transport transcript"]
        extracted, extracted_meta, extraction_problems = extract_transcript_content(rule, transcript)
        if extraction_problems:
            return None, None, {}, extraction_problems
        if args.derive_content:
            content = extracted
        elif content != extracted:
            mismatch = "identity transcript/content byte mismatch" if rule == "identity" else "content does not byte-equal extraction result"
            return None, None, {}, [mismatch]
    else:
        rule = args.extraction_rule or "operator-verbatim"

    if not content:
        return None, None, {}, ["empty content is invalid"]
    if len(content) > MAX_CONTENT_BYTES:
        return None, None, {}, ["content exceeds exact byte bound"]
    if transcript is not None and (not transcript or len(transcript) > MAX_TRANSCRIPT_BYTES):
        return None, None, {}, ["transcript empty or exceeds exact byte bound"]
    return content, transcript, {"rule": rule, **extracted_meta}, []


def build_channel_evidence(args, challenge, index: int, content: bytes, transcript: bytes | None, extracted_meta: dict, now: str) -> tuple[dict | None, list[str]]:
    """Build and validate one exact channel-evidence object without writing it."""
    problems: list[str] = []
    object_id = args.platform_object_id
    extracted_object_id = extracted_meta.get("platform_object_id")
    if extracted_object_id is not None:
        if object_id is None:
            object_id = extracted_object_id
        elif object_id != extracted_object_id:
            problems.append("platform object id does not match transcript id")
    extracted_actor = extracted_meta.get("platform_actor")
    if extracted_actor is not None and args.platform_actor is not None and args.platform_actor != extracted_actor:
        problems.append("platform actor does not match transcript user login")
    platform_actor = args.platform_actor if args.platform_actor is not None else extracted_actor
    extracted_locator = extracted_meta.get("channel_locator")
    if extracted_locator is not None and args.channel_locator not in (None, "", extracted_locator):
        problems.append("channel locator does not match transcript html_url")
    channel_locator = args.channel_locator or extracted_locator or ""

    mediation = _mediation_from_args(args)
    if mediation["mediator_type"] is None:
        problems.append("mediated evidence requires --mediator-type")
    actor = {
        "claimed_reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "platform_actor": platform_actor,
        "evidence_strength": args.evidence_strength,
        "notes": args.notes or "",
    }
    source = {
        "retrieval_method": args.retrieval_method,
        "channel_locator": channel_locator,
        "platform_object_id": object_id,
    }
    evidence = {
        "schema": CHANNEL_EVIDENCE_SCHEMA,
        "intake_session_id": challenge["intake_session_id"],
        "channel_evidence_index": index,
        "purpose": args.purpose,
        "channel": args.channel,
        "capture_method": args.capture_method,
        "challenge_nonce": challenge["challenge_nonce"],
        "content_base64": base64.b64encode(content).decode("ascii"),
        "content_sha256": hi.sha256_hex(content),
        "content_byte_count": len(content),
        "acquired_at_utc": now,
        "source": source,
        "channel_actor": actor,
        "mediation": mediation,
        "transport_transcript": {
            "transcript_base64": base64.b64encode(transcript).decode("ascii") if transcript is not None else None,
            "transcript_sha256": hi.sha256_hex(transcript) if transcript is not None else None,
            "transcript_byte_count": len(transcript) if transcript is not None else None,
            "extraction_rule": extracted_meta.get("rule", args.extraction_rule or "operator-verbatim"),
        },
        "privacy_class": "private",
        "boundary": CHANNEL_BOUNDARY,
    }
    problems.extend(_validate_channel_evidence(evidence, challenge=challenge, now=hi.parse_strict_timestamp(now)))
    if problems:
        return None, problems
    return evidence, []


def write_channel_evidence(session_dir: Path, evidence: dict) -> tuple[int, str]:
    """Write one canonical private write-once evidence artifact."""
    data = hi.canonical_bytes(evidence)
    index = evidence["channel_evidence_index"]
    target = Path(session_dir) / f"channel-evidence-{index:06d}.json"
    ec.write_bytes_once_or_identical(target, data, private=True)
    return index, hi.sha256_hex(data)


def cmd_ingest_file(args) -> int:
    state, error = load_mutation_state(Path(args.session_dir))
    if error:
        return _error(error)
    if args.purpose == "attestation" and any(
        entry["obj"] is not None and not entry["problems"] and entry["obj"].get("purpose") == "attestation"
        for entry in state["channel"]["evidence"]
    ):
        return _error("attestation channel evidence already exists — one attestation evidence artifact only")

    content, transcript, extracted_meta, problems = collect_content_bytes(args)
    if problems:
        return _error(problems[0])
    try:
        index = next_artifact_index(state["session_dir"], "channel-evidence-")
    except ec.OverwriteConflict as exc:
        return _error(str(exc))
    evidence, problems = build_channel_evidence(
        args,
        state["challenge"],
        index,
        content,
        transcript,
        extracted_meta,
        strict_utc_now(),
    )
    if problems:
        return _error(problems[0])
    try:
        index, digest = write_channel_evidence(state["session_dir"], evidence)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError):
        return _error("channel evidence write failed fail-closed")
    return _out({
        "status": "channel_evidence_recorded",
        "channel_evidence_index": index,
        "channel_evidence_sha256": digest,
        "content_sha256": evidence["content_sha256"],
    })

def _capture_matches_evidence(capture, evidence) -> bool:
    actor_equal = capture.get("channel_actor") == evidence.get("channel_actor")
    mediation_equal = capture.get("mediation") == evidence.get("mediation")
    return all((
        capture.get("intake_session_id") == evidence.get("intake_session_id"),
        capture.get("challenge_nonce") == evidence.get("challenge_nonce"),
        capture.get("purpose") == evidence.get("purpose"),
        capture.get("channel") == evidence.get("channel"),
        capture.get("capture_method") == evidence.get("capture_method"),
        capture.get("raw_content_sha256") == evidence.get("content_sha256"),
        capture.get("raw_content_byte_count") == evidence.get("content_byte_count"),
        actor_equal,
        mediation_equal,
    ))


def _valid_bound_captures(state):
    bound, _ = hi.session_bound_captures(state["session"], state["challenge"])
    return [entry for entry in bound if entry["obj"] is not None and not entry["problems"]]


def _valid_links(state):
    return [entry for entry in state["channel"]["links"] if entry["obj"] is not None and not entry["problems"]]


def _link_cross_problems(link_obj, evidence, capture) -> list[str]:
    problems = []
    if not _capture_matches_evidence(capture, evidence):
        problems.append("capture/evidence exact binding mismatch")
    for key in ("intake_session_id", "purpose", "channel", "content_sha256", "content_byte_count"):
        if link_obj[key] != evidence[key]:
            problems.append(f"link/evidence mismatch on {key}")
    acquired = hi.parse_strict_timestamp(evidence.get("acquired_at_utc"))
    captured = hi.parse_strict_timestamp(capture.get("captured_at_utc"))
    linked = hi.parse_strict_timestamp(link_obj.get("linked_at_utc"))
    if acquired is not None and captured is not None and acquired > captured:
        problems.append("evidence acquired_at_utc is after capture captured_at_utc")
    if captured is not None and linked is not None and captured > linked:
        problems.append("capture captured_at_utc is after link linked_at_utc")
    return problems


def capture_matches_evidence(capture: dict, evidence: dict) -> bool:
    """Exact byte/metadata equality predicate between I1 capture and channel evidence."""
    return _capture_matches_evidence(capture, evidence)


def find_matching_captures(session: dict, evidence: dict) -> list[dict]:
    """Return valid capture entries exactly matching evidence; never choose among ambiguity."""
    capture_entries = session.get("captures", [])
    return [
        entry for entry in capture_entries
        if entry.get("obj") is not None and not entry.get("problems")
        and capture_matches_evidence(entry["obj"], evidence)
    ]


def _entry_object(entry):
    return entry.get("obj", entry) if isinstance(entry, dict) else entry


def _entry_sha256(entry):
    return entry.get("sha256") if isinstance(entry, dict) else None


def validate_link_pair(challenge, evidence_entry: dict, capture_entry: dict, link: dict) -> list[str]:
    """Validate all mandatory cross-artifact bindings for one link/evidence/capture triple."""
    problems: list[str] = []
    evidence = _entry_object(evidence_entry)
    capture = _entry_object(capture_entry)
    if not isinstance(evidence, dict) or not isinstance(capture, dict) or not isinstance(link, dict):
        return ["link pair entries must be schema objects"]
    problems.extend(validate_channel_link(link))
    evidence_problems = _validate_channel_evidence(evidence, challenge=challenge)
    if evidence_problems:
        problems.append("referenced channel evidence invalid")
    capture_problems = hi.validate_capture(capture)
    if capture_problems:
        problems.append("referenced capture invalid")
    problems.extend(hi.capture_binding_problems(capture, challenge))

    evidence_sha = _entry_sha256(evidence_entry)
    capture_sha = _entry_sha256(capture_entry)
    if evidence_sha is not None and link.get("channel_evidence_sha256") != evidence_sha:
        problems.append("link evidence digest does not match evidence artifact bytes")
    if capture_sha is not None and link.get("capture_artifact_sha256") != capture_sha:
        problems.append("link capture digest does not match capture artifact bytes")

    for key in ("intake_session_id", "challenge_nonce"):
        if evidence.get(key) != capture.get(key):
            problems.append(f"capture/evidence mismatch on {key}")
        if evidence.get(key) != challenge.get(key):
            problems.append(f"evidence/challenge mismatch on {key}")
    for key in ("intake_session_id", "purpose", "channel", "content_sha256", "content_byte_count"):
        if link.get(key) != evidence.get(key):
            problems.append(f"link/evidence mismatch on {key}")
    if not capture_matches_evidence(capture, evidence):
        problems.append("capture/evidence exact binding mismatch")

    acquired = hi.parse_strict_timestamp(evidence.get("acquired_at_utc"))
    captured = hi.parse_strict_timestamp(capture.get("captured_at_utc"))
    linked = hi.parse_strict_timestamp(link.get("linked_at_utc"))
    if acquired is not None and captured is not None and acquired > captured:
        problems.append("evidence acquired_at_utc is after capture captured_at_utc")
    if captured is not None and linked is not None and captured > linked:
        problems.append("capture captured_at_utc is after link linked_at_utc")
    return problems


def build_link_object(challenge, evidence_entry: dict, capture_entry: dict, link_index: int, now: str) -> tuple[dict | None, list[str]]:
    """Build and validate one exact link object for already validated entries."""
    evidence = _entry_object(evidence_entry)
    link = {
        "schema": CHANNEL_CAPTURE_LINK_SCHEMA,
        "intake_session_id": evidence["intake_session_id"],
        "link_index": link_index,
        "channel_evidence_sha256": _entry_sha256(evidence_entry),
        "capture_artifact_sha256": _entry_sha256(capture_entry),
        "purpose": evidence["purpose"],
        "channel": evidence["channel"],
        "content_sha256": evidence["content_sha256"],
        "content_byte_count": evidence["content_byte_count"],
        "linked_at_utc": now,
        "privacy_class": "private",
        "boundary": CHANNEL_BOUNDARY,
    }
    problems = validate_link_pair(challenge, evidence_entry, capture_entry, link)
    if problems:
        return None, problems
    return link, []


def write_channel_link(session_dir: Path, link: dict) -> tuple[int, str]:
    """Write one canonical private write-once capture-link artifact."""
    data = hi.canonical_bytes(link)
    index = link["link_index"]
    target = Path(session_dir) / f"channel-capture-link-{index:06d}.json"
    ec.write_bytes_once_or_identical(target, data, private=True)
    return index, hi.sha256_hex(data)


def _linked_capture_digests(state, exclude_evidence_sha256=None):
    evidence_by_digest = {
        entry["sha256"]: entry for entry in state["channel"]["evidence"]
        if entry["obj"] is not None and not entry["problems"]
    }
    captures = {entry["sha256"]: entry for entry in state["session"]["captures"]}
    out = set()
    for entry in _valid_links(state):
        obj = entry["obj"]
        if exclude_evidence_sha256 is not None and obj["channel_evidence_sha256"] == exclude_evidence_sha256:
            continue
        evidence_entry = evidence_by_digest.get(obj["channel_evidence_sha256"])
        capture_entry = captures.get(obj["capture_artifact_sha256"])
        if evidence_entry is not None and capture_entry is not None and capture_entry["obj"] is not None:
            if not _link_cross_problems(obj, evidence_entry["obj"], capture_entry["obj"]):
                out.add(obj["capture_artifact_sha256"])
    return out


def build_i1_capture_argv(script_path: Path, session_dir: Path, evidence: dict) -> list[str]:
    """Build the exact no-shell I1 capture delegation argv."""
    actor = evidence["channel_actor"]
    mediation = evidence["mediation"]
    cmd = [
        sys.executable,
        str(script_path),
        "capture",
        "--session-dir", str(session_dir),
        "--purpose", evidence["purpose"],
        "--channel", evidence["channel"],
        "--capture-method", evidence["capture_method"],
        "--raw-file", "-",
        "--evidence-strength", actor["evidence_strength"],
    ]
    if actor["platform_actor"] is not None:
        cmd.extend(["--platform-actor", actor["platform_actor"]])
    if actor["notes"]:
        cmd.extend(["--notes", actor["notes"]])
    if mediation["mediated"]:
        cmd.append("--mediated")
        cmd.extend(["--mediator-type", mediation["mediator_type"]])
        cmd.extend(["--mediator-identity", mediation["mediator_identity"]])
        cmd.extend(["--mediation-description", mediation["mediation_description"]])
    return cmd


def run_i1_capture(script_path: Path, session_dir: Path, evidence: dict, content: bytes) -> tuple[dict | None, list[str]]:
    """Invoke I1 capture once and independently verify the resulting artifact."""
    cmd = build_i1_capture_argv(script_path, session_dir, evidence)
    try:
        proc = subprocess.run(cmd, input=content, capture_output=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        return None, ["I1 capture subprocess timeout"]
    if proc.returncode != 0:
        return None, [f"I1 capture subprocess exited nonzero ({proc.returncode})"]
    try:
        payload = hi.strict_json_bytes(proc.stdout)
    except (ValueError, json.JSONDecodeError):
        return None, ["I1 capture stdout was not strict JSON"]
    if not isinstance(payload, dict) or set(payload) != {"status", "capture_index", "capture_sha256"}:
        return None, ["I1 capture stdout exact keys mismatch"]
    if payload.get("status") != "capture_recorded":
        return None, ["I1 capture stdout status mismatch"]
    if not isinstance(payload.get("capture_index"), int) or isinstance(payload.get("capture_index"), bool):
        return None, ["I1 capture stdout shape mismatch"]
    if not isinstance(payload.get("capture_sha256"), str) or not SHA256_RE.match(payload["capture_sha256"]):
        return None, ["I1 capture stdout digest shape mismatch"]

    refreshed = hi.load_session_artifacts(session_dir)
    matches = [
        entry for entry in refreshed["captures"]
        if entry["obj"] is not None and not entry["problems"]
        and entry["obj"].get("capture_index") == payload["capture_index"]
    ]
    if len(matches) != 1:
        return None, ["I1 capture result artifact absent or ambiguous"]
    entry = matches[0]
    if entry["sha256"] != payload["capture_sha256"]:
        return None, ["I1 capture stdout digest does not match artifact bytes"]
    if not capture_matches_evidence(entry["obj"], evidence):
        return None, ["I1 capture artifact exact binding mismatch"]
    return payload, []

def _capture_entry_by_index(state, capture_index: int):
    matches = [
        entry for entry in state["session"]["captures"]
        if entry["obj"] is not None and not entry["problems"] and entry["obj"].get("capture_index") == capture_index
    ]
    return matches[0] if len(matches) == 1 else None


def _select_capture(state, evidence_entry, capture_index=None, allow_invoke=False):
    evidence = evidence_entry["obj"]
    evidence_digest = evidence_entry["sha256"]
    links_for_evidence = [
        entry for entry in _valid_links(state)
        if entry["obj"]["channel_evidence_sha256"] == evidence_digest
    ]
    if len(links_for_evidence) > 1:
        return None, None, "multiple links already reference this evidence"
    if links_for_evidence:
        link = links_for_evidence[0]
        capture_entry = next(
            (entry for entry in state["session"]["captures"] if entry["sha256"] == link["obj"]["capture_artifact_sha256"]),
            None,
        )
        if capture_entry is None or capture_entry["obj"] is None or capture_entry["problems"]:
            return None, None, "existing link references absent or invalid capture"
        if _link_cross_problems(link["obj"], evidence, capture_entry["obj"]):
            return None, None, "existing link binding conflict"
        if capture_index is not None and capture_entry["obj"].get("capture_index") != capture_index:
            return None, None, "explicit capture index does not match the existing link"
        return capture_entry, link, None

    linked_elsewhere = _linked_capture_digests(state)
    candidates = []
    for entry in _valid_bound_captures(state):
        if entry["sha256"] in linked_elsewhere:
            continue
        if _capture_matches_evidence(entry["obj"], evidence):
            candidates.append(entry)
    if capture_index is not None:
        candidates = [entry for entry in candidates if entry["obj"].get("capture_index") == capture_index]
        if not candidates:
            return None, None, "explicit capture index absent, ineligible, or exact binding mismatch"
    if len(candidates) > 1:
        return None, None, "multiple matching captures — ambiguous; never selecting one"
    if len(candidates) == 1:
        return candidates[0], None, None
    if capture_index is not None:
        return None, None, "explicit capture index absent, ineligible, or exact binding mismatch"
    if not allow_invoke:
        return None, None, "no matching unlinked capture exists"

    script_path = Path(__file__).resolve().parent / "human_intake.py"
    payload, capture_problems = run_i1_capture(
        script_path,
        state["session_dir"],
        evidence,
        _decode_content(evidence),
    )
    if capture_problems:
        return None, None, capture_problems[0]
    refreshed = hi.load_session_artifacts(state["session_dir"])
    state["session"] = refreshed
    capture_entry = _capture_entry_by_index(state, payload["capture_index"])
    if capture_entry is None:
        return None, None, "I1 capture result artifact absent or ambiguous"
    if capture_entry["sha256"] != payload["capture_sha256"]:
        return None, None, "I1 capture stdout digest does not match artifact bytes"
    if not _capture_matches_evidence(capture_entry["obj"], evidence):
        return None, None, "I1 capture artifact exact binding mismatch"
    return capture_entry, None, None


def _write_link(state, evidence_entry, capture_entry):
    try:
        link_index = next_artifact_index(state["session_dir"], "channel-capture-link-")
    except ec.OverwriteConflict as exc:
        return None, str(exc)
    link, problems = build_link_object(
        state["challenge"],
        evidence_entry,
        capture_entry,
        link_index,
        strict_utc_now(),
    )
    if problems:
        return None, problems[0]
    try:
        link_index, link_digest = write_channel_link(state["session_dir"], link)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError):
        return None, "channel capture link write failed fail-closed"
    return {
        "capture_index": capture_entry["obj"]["capture_index"],
        "capture_sha256": capture_entry["sha256"],
        "channel_evidence_index": evidence_entry["obj"]["channel_evidence_index"],
        "link_index": link_index,
        "link_sha256": link_digest,
    }, None

def _evidence_entry(state, evidence_index: int):
    matches = [
        entry for entry in state["channel"]["evidence"]
        if entry["obj"] is not None and not entry["problems"]
        and entry["obj"].get("channel_evidence_index") == evidence_index
    ]
    return matches[0] if len(matches) == 1 else None


def cmd_capture_evidence(args) -> int:
    state, error = load_mutation_state(Path(args.session_dir))
    if error:
        return _error(error)
    evidence_entry = _evidence_entry(state, args.evidence_index)
    if evidence_entry is None:
        return _error("channel evidence absent, invalid, or ambiguous")
    capture_entry, existing_link, error = _select_capture(state, evidence_entry, allow_invoke=True)
    if error:
        return _error(error)
    if existing_link is not None:
        return _out({
            "capture_index": capture_entry["obj"]["capture_index"],
            "capture_sha256": capture_entry["sha256"],
            "channel_evidence_index": args.evidence_index,
            "link_index": existing_link["obj"]["link_index"],
            "link_sha256": existing_link["sha256"],
            "status": "channel_capture_linked",
        })
    result, error = _write_link(state, evidence_entry, capture_entry)
    if error:
        return _error(error)
    result["status"] = "channel_capture_linked"
    return _out(result)


def cmd_link(args) -> int:
    state, error = load_mutation_state(Path(args.session_dir))
    if error:
        return _error(error)
    evidence_entry = _evidence_entry(state, args.evidence_index)
    if evidence_entry is None:
        return _error("channel evidence absent, invalid, or ambiguous")
    capture_entry, existing_link, error = _select_capture(
        state,
        evidence_entry,
        capture_index=args.capture_index,
        allow_invoke=False,
    )
    if error:
        return _error(error)
    if existing_link is not None:
        return _out({
            "capture_index": capture_entry["obj"]["capture_index"],
            "capture_sha256": capture_entry["sha256"],
            "channel_evidence_index": args.evidence_index,
            "link_index": existing_link["obj"]["link_index"],
            "link_sha256": existing_link["sha256"],
            "status": "channel_capture_linked",
        })
    result, error = _write_link(state, evidence_entry, capture_entry)
    if error:
        return _error(error)
    result["status"] = "channel_capture_linked"
    return _out(result)


def cmd_validate_artifact(args) -> int:
    try:
        now = _strict_now(args.now)
    except ValueError as exc:
        return _error(str(exc))
    path = Path(args.artifact_path)
    try:
        raw = ec.closed_read_bytes(path)
    except FileNotFoundError:
        return _error("artifact missing")
    except (ec.UntrustedSourceRefused, OSError):
        return _error("artifact failed zero-byte closed-read validation")
    try:
        obj = hi.strict_json_bytes(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        return _out({"status": "invalid", "problems": [_strict_json_problem(exc)]})
    if not isinstance(obj, dict):
        return _out({"status": "invalid", "problems": ["artifact must be a JSON object"]})
    schema = obj.get("schema")
    if schema == CHANNEL_EVIDENCE_SCHEMA:
        problems = validate_channel_evidence(obj, now=now)
    elif schema == CHANNEL_CAPTURE_LINK_SCHEMA:
        problems = validate_channel_link(obj, now=now)
    else:
        problems = ["unknown channel artifact schema"]
    problems = [_sanitize_public_problem(problem) for problem in problems]
    return _out({"status": "valid" if not problems else "invalid", "problems": problems})


def _derive_evidence_states(state):
    evidence_by_digest = {
        entry["sha256"]: entry for entry in state["channel"]["evidence"]
        if entry["obj"] is not None and not entry["problems"]
    }
    captures_by_digest = {
        entry["sha256"]: entry for entry in state["session"]["captures"]
        if entry["obj"] is not None and not entry["problems"]
    }
    rows = []
    links = _valid_links(state)
    for evidence_entry in evidence_by_digest.values():
        ev = evidence_entry["obj"]
        matching_links = [entry for entry in links if entry["obj"]["channel_evidence_sha256"] == evidence_entry["sha256"]]
        if len(matching_links) > 1:
            state_name = "CONFLICT"
        elif matching_links:
            capture = captures_by_digest.get(matching_links[0]["obj"]["capture_artifact_sha256"])
            state_name = "LINKED" if capture is not None and not _link_cross_problems(matching_links[0]["obj"], ev, capture["obj"]) else "CONFLICT"
        else:
            linked_elsewhere = _linked_capture_digests(state)
            candidates = [
                entry for entry in _valid_bound_captures(state)
                if entry["sha256"] not in linked_elsewhere and _capture_matches_evidence(entry["obj"], ev)
            ]
            state_name = "CAPTURE_RECORDED" if len(candidates) == 1 else ("CONFLICT" if len(candidates) > 1 else "RECORDED")
        rows.append({
            "channel_evidence_index": ev["channel_evidence_index"],
            "state": state_name,
            "purpose": ev["purpose"],
            "channel": ev["channel"],
            "content_sha256": ev["content_sha256"],
        })
    return rows


def _public_inconsistency(problem: str) -> str:
    problem = re.sub(r"^channel-(?:evidence|capture-link)-\d{6}\.json: ", "", problem)
    problem = re.sub(r"^channel-[^:]*\.json: ", "", problem)
    problem = re.sub(r"\((?:capture|validation)-[^)]*\)", "", problem)
    problem = re.sub(r"(?:capture|validation)-\d{6}\.json", "artifact", problem)
    return _sanitize_public_problem(problem)


def derive_status(session_dir: Path) -> dict:
    session_dir = Path(session_dir)
    session, challenge, error = _load_valid_challenge(session_dir)
    if error:
        return {
            "status": "ok",
            "session_state": "conflict",
            "inconsistencies": [error],
            "evidence": [],
            "links": [],
        }
    channel = scan_channel_artifacts(
        session_dir,
        challenge=challenge,
        now=datetime.now(timezone.utc),
        captures=session["captures"],
    )
    integrity = hi.session_integrity_problems(session, challenge)
    state = {
        "session_dir": session_dir,
        "session": session,
        "challenge": challenge,
        "channel": channel,
    }
    rows = sorted(_derive_evidence_states(state), key=lambda row: row["channel_evidence_index"])
    link_rows = sorted(
        (
            {
                "link_index": entry["obj"]["link_index"],
                "channel_evidence_sha256": entry["obj"]["channel_evidence_sha256"],
                "capture_artifact_sha256": entry["obj"]["capture_artifact_sha256"],
            }
            for entry in channel["links"]
            if entry["obj"] is not None and not entry["problems"]
        ),
        key=lambda row: row["link_index"],
    )
    inconsistencies = [_public_inconsistency(problem) for problem in integrity + channel["problems"]]
    provenance_exists = os.path.lexists(session_dir / "provenance.json")
    return {
        "status": "ok",
        "session_state": "conflict" if inconsistencies else ("closed" if provenance_exists else "open"),
        "inconsistencies": inconsistencies,
        "evidence": rows,
        "links": link_rows,
    }


def cmd_status(args) -> int:
    session_dir = Path(args.session_dir)
    problem = hi.session_dir_problem(session_dir)
    if problem:
        return _error(problem)
    return _out(derive_status(session_dir))


def build_parser():
    parser = argparse.ArgumentParser(description="I3a offline channel-evidence intake core")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest-file")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--purpose", required=True, choices=("judgment-answer", "attestation"))
    p.add_argument("--channel", required=True, choices=hi.CHANNELS)
    p.add_argument("--capture-method", required=True, choices=hi.CAPTURE_METHODS)
    p.add_argument("--retrieval-method", required=True, choices=RETRIEVAL_METHODS)
    p.add_argument("--content-file")
    p.add_argument("--derive-content", action="store_true")
    p.add_argument("--transport-transcript-file")
    p.add_argument("--extraction-rule", choices=EXTRACTION_RULES)
    p.add_argument("--channel-locator")
    p.add_argument("--platform-object-id")
    p.add_argument("--platform-actor")
    p.add_argument("--evidence-strength", default="unknown", choices=hi.EVIDENCE_STRENGTHS)
    p.add_argument("--notes")
    p.add_argument("--mediated", action="store_true")
    p.add_argument("--mediator-type", choices=hi.MEDIATOR_TYPES)
    p.add_argument("--mediator-identity")
    p.add_argument("--mediation-description")
    p.set_defaults(func=cmd_ingest_file)

    p = sub.add_parser("capture-evidence")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--evidence-index", required=True, type=int)
    p.set_defaults(func=cmd_capture_evidence)

    p = sub.add_parser("link")
    p.add_argument("--session-dir", required=True)
    p.add_argument("--evidence-index", required=True, type=int)
    p.add_argument("--capture-index", type=int)
    p.set_defaults(func=cmd_link)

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
