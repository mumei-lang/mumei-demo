#!/usr/bin/env python3
"""Build deterministic reviewer-safe distribution archives for blinded review workflows.

The packager is deliberately fail-closed: it validates workflow-specific packet,
manifest, answer-key, and empty-template structure before writing a zip. Private
coordinator bytes are never placed in the reviewer archive; an optional inventory
records only their digests and byte lengths.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment  # noqa: E402
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import t7c2_blinded_packets as t7c2
import track_a_adjudication as track_a

SCHEMA_REPORT = "mumei-demo.reviewer-distribution-package-report/v0"
SCHEMA_PRIVATE_INVENTORY = "mumei-demo.reviewer-distribution-private-inventory/v0"
DEFAULT_MAX_FILE_BYTES = 1_000_000
FIXED_ZIP_DATETIME = (1980, 1, 1, 0, 0, 0)
SHA256_RE = re.compile(r"[0-9a-f]{64}")

# Exact keys that are never reviewer-visible in either workflow. Shape validators
# are the primary closed-world control; this scan is defense in depth against a
# schema-evolving file smuggling private labels into an otherwise valid object.
FORBIDDEN_REVIEWER_KEYS = frozenset(
    {
        "answer_key",
        "answer-key",
        "api_key",
        "auto_provisional_eligible",
        "case_key",
        "category",
        "c13_category",
        "evidence_tier",
        "expected_verdict",
        "fingerprint",
        "ground_truth",
        "is_negative_control",
        "machine_positive_rows",
        "password",
        "private_key",
        "producer_triage",
        "reference_rationale",
        "salt",
        "secret",
        "seed",
        "token",
        "triage",
        "verification_basis",
    }
)
SENSITIVE_KEY_FRAGMENT_RE = re.compile(r"(?:api[_-]?key|access[_-]?key|password|private[_-]?key|secret|token)", re.I)

TRACK_PACKET_KEYS = {
    "schema",
    "packet_id",
    "review_unit",
    "source",
    "license_notice",
    "review_instructions",
    "blinding",
    "boundary",
}
TRACK_REVIEW_UNIT_KEYS = {"repo", "commit_sha", "path", "language"}
TRACK_SOURCE_KEYS = {"text", "sha256", "byte_length", "line_count"}
TRACK_BLINDING_KEYS = {
    "machine_outputs_present",
    "producer_triage_present",
    "reviewer_must_not_inspect_coordinator_artifacts",
}
TRACK_TEMPLATE_KEYS = {"schema", "reviewer_id", "completion_declaration", "packets", "boundary"}
TRACK_TEMPLATE_ROW_KEYS = {"packet_id", "review_duration_seconds", "defect_reports", "notes"}

T7_PACKET_KEYS = {
    "schema",
    "packet_id",
    "atom",
    "domain_context",
    "source_snippet",
    "before_contract",
    "after_contract",
    "failure_classification",
    "counterexample_summary",
    "strength_report",
    "allowed_verdicts",
    "trust_boundary",
}
T7_STRENGTH_KEYS = {"provenance", "strength_relation", "summary", "z3_report"}
T7_TEMPLATE_KEYS = {
    "schema",
    "preregistration",
    "reviewer_id",
    "reviewer_is_independent_human",
    "not_packet_author_attestation",
    "verdicts",
}
T7_TEMPLATE_ROW_KEYS = {"packet_id", "verdict", "duration_seconds", "rationale", "external_reference"}
T7_MANIFEST_KEYS = {
    "schema",
    "preregistration",
    "t7_c2_status",
    "cohort_source",
    "rehearsal_only",
    "z3_strength_reports_verified",
    "status_note",
    "cohort_size",
    "minimum_required_cohort_size",
    "answer_key_sha256",
    "packets",
    "cohort_file_sha256",
}
T7_ANSWER_KEYS = {"schema", "preregistration", "cohort_source", "rehearsal_only", "salt", "entries"}
T7_MANIFEST_PACKET_KEYS = {"packet_id", "file", "sha256", "z3_strength_report_verified"}
T7_ANSWER_ENTRY_KEYS = {
    "packet_id",
    "case_key",
    "category",
    "expected_verdict",
    "auto_provisional_eligible",
    "reference_rationale",
}
T7_PACKET_ID_RE = re.compile(r"pkt-[0-9a-f]{12}")
T7_CASE_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
T7_PRODUCTION_SALT_RE = re.compile(r"[0-9a-f]{32,}")


class PackagingError(ValueError):
    """A validation or filesystem-safety failure that must block distribution."""


@dataclass(frozen=True)
class ArtifactBytes:
    path: Path
    arcname: str
    data: bytes
    role: str

    @property
    def sha256(self) -> str:
        return sha256_bytes(self.data)


@dataclass(frozen=True)
class PrivateArtifact:
    path: Path
    label: str


@dataclass(frozen=True)
class DistributionInput:
    workflow: str
    artifacts: tuple[ArtifactBytes, ...]
    private_artifacts: tuple[PrivateArtifact, ...]
    details: dict[str, Any]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_json_bytes(doc: Any) -> bytes:
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON object key {key!r}")
        out[key] = value
    return out


def _reject_nonstandard_json_constant(value: str) -> Any:
    raise ValueError(f"non-standard JSON numeric constant {value!r}")


def reject_lone_surrogates(obj: Any, label: str) -> None:
    if isinstance(obj, str):
        if any(0xD800 <= ord(char) <= 0xDFFF for char in obj):
            raise PackagingError(f"{label}: JSON string contains a lone Unicode surrogate")
    elif isinstance(obj, dict):
        for key, value in obj.items():
            reject_lone_surrogates(key, label)
            reject_lone_surrogates(value, label)
    elif isinstance(obj, list):
        for value in obj:
            reject_lone_surrogates(value, label)


def strict_json_object(data: bytes, label: str) -> dict[str, Any]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PackagingError(f"{label}: not valid UTF-8") from exc
    try:
        doc = json.loads(
            text,
            object_pairs_hook=_object_without_duplicate_keys,
            parse_constant=_reject_nonstandard_json_constant,
        )
    except (json.JSONDecodeError, ValueError) as exc:
        raise PackagingError(f"{label}: strict JSON parse failed: {exc}") from exc
    if not isinstance(doc, dict):
        raise PackagingError(f"{label}: top-level JSON value must be an object")
    reject_lone_surrogates(doc, label)
    return doc


def require_regular_file(path: Path, label: str, max_file_bytes: int) -> bytes:
    if path.is_symlink():
        raise PackagingError(f"{label}: symlink input is forbidden: {path.name}")
    if not path.is_file():
        raise PackagingError(f"{label}: required file is missing: {path}")
    size = path.stat().st_size
    if size > max_file_bytes:
        raise PackagingError(f"{label}: artifact exceeds {max_file_bytes} bytes: {path.name}")
    return path.read_bytes()


def write_owner_only_bytes(path: Path, payload: bytes) -> None:
    """Private regenerable output (digest-only private inventory): canonical
    atomic replace with owner-only 0o600 mode — symlink target/parents
    refused, no partial target, existing --overwrite CLI semantics preserved."""
    path.parent.mkdir(parents=True, exist_ok=True)
    evidence_containment.atomic_replace_bytes(path, payload, private=True)


def check_output_path(path: Path, label: str, overwrite: bool) -> None:
    if path.is_symlink():
        raise PackagingError(f"{label}: output path must not be a symlink")
    if path.exists() and not overwrite:
        raise PackagingError(f"{label}: output already exists; pass --overwrite to replace it")


def validate_arcname(arcname: str) -> None:
    if not arcname or arcname.startswith("/") or "\\" in arcname:
        raise PackagingError(f"invalid zip member path {arcname!r}")
    parts = arcname.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise PackagingError(f"zip member path is not normalized: {arcname!r}")


def walk_key_paths(obj: Any, path: str = "$"):
    if isinstance(obj, dict):
        for key, value in obj.items():
            key_path = f"{path}.{key}"
            yield key_path, str(key)
            yield from walk_key_paths(value, key_path)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from walk_key_paths(value, f"{path}[{index}]")


def walk_string_values(obj: Any):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for value in obj.values():
            yield from walk_string_values(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from walk_string_values(value)


def validate_no_sensitive_keys(doc: Any, label: str) -> list[str]:
    problems: list[str] = []
    for key_path, key in walk_key_paths(doc):
        normalized = key.lower()
        if normalized in FORBIDDEN_REVIEWER_KEYS:
            problems.append(f"{label}: forbidden reviewer-visible key at {key_path}")
        elif SENSITIVE_KEY_FRAGMENT_RE.search(normalized):
            problems.append(f"{label}: sensitive-looking key at {key_path}")
    return problems


def leakage_problems(doc: Any, private_strings: list[tuple[str, str]], label: str) -> list[str]:
    problems: list[str] = []
    values = list(walk_string_values(doc))
    for private_label, private_value in private_strings:
        if not isinstance(private_value, str) or len(private_value) < 8:
            continue
        if any(private_value in value for value in values):
            problems.append(f"{label}: contains private {private_label} bytes")
    return problems


def scan_input_tree(input_dir: Path, allowed_relative: set[str]) -> list[str]:
    problems: list[str] = []
    for root, dirnames, filenames in os.walk(input_dir, followlinks=False):
        root_path = Path(root)
        for dirname in dirnames:
            path = root_path / dirname
            if path.is_symlink():
                problems.append(f"input contains symlinked directory: {path.relative_to(input_dir)}")
        for filename in filenames:
            path = root_path / filename
            rel = path.relative_to(input_dir).as_posix()
            if path.is_symlink():
                problems.append(f"input contains symlinked file: {rel}")
            elif rel not in allowed_relative:
                problems.append(f"input contains file outside the closed distribution layout: {rel}")
    return problems


def validate_track_packet(packet: Any, entry: dict[str, Any], label: str) -> list[str]:
    problems: list[str] = []
    if not isinstance(packet, dict):
        return [f"{label}: packet is not an object"]
    if set(packet) != TRACK_PACKET_KEYS:
        problems.append(f"{label}: packet keys differ from the closed schema")
    if packet.get("schema") != track_a.SCHEMA_PACKET:
        problems.append(f"{label}: unsupported packet schema")
    if packet.get("packet_id") != entry.get("packet_id"):
        problems.append(f"{label}: packet id does not match manifest")
    review_unit = packet.get("review_unit")
    if not isinstance(review_unit, dict) or set(review_unit) != TRACK_REVIEW_UNIT_KEYS:
        problems.append(f"{label}: review_unit keys differ from the closed schema")
    else:
        for key in ("repo", "commit_sha", "path", "language"):
            if review_unit.get(key) != entry.get(key):
                problems.append(f"{label}: review_unit.{key} does not match manifest")
    source = packet.get("source")
    if not isinstance(source, dict) or set(source) != TRACK_SOURCE_KEYS:
        problems.append(f"{label}: source keys differ from the closed schema")
    elif isinstance(source.get("text"), str):
        encoded = source["text"].encode("utf-8")
        expected_lines = 0 if source["text"] == "" else source["text"].count("\n") + (0 if source["text"].endswith("\n") else 1)
        if source.get("sha256") != sha256_bytes(encoded):
            problems.append(f"{label}: source sha256 does not match embedded UTF-8 text")
        if source.get("byte_length") != len(encoded):
            problems.append(f"{label}: source byte_length does not match embedded UTF-8 text")
        if source.get("line_count") != expected_lines:
            problems.append(f"{label}: source line_count does not match embedded text")
        if source.get("sha256") != entry.get("source_sha256") or source.get("byte_length") != entry.get("source_bytes"):
            problems.append(f"{label}: source digest/bytes do not match manifest")
    else:
        problems.append(f"{label}: source.text is not a string")
    if not isinstance(packet.get("license_notice"), str) or not packet["license_notice"].strip():
        problems.append(f"{label}: license_notice is missing or empty")
    if packet.get("review_instructions") != track_a.REVIEW_INSTRUCTIONS:
        problems.append(f"{label}: review_instructions differ from the fixed protocol text")
    blinding = packet.get("blinding")
    if not isinstance(blinding, dict) or set(blinding) != TRACK_BLINDING_KEYS:
        problems.append(f"{label}: blinding keys differ from the closed schema")
    elif not (
        blinding.get("machine_outputs_present") is False
        and blinding.get("producer_triage_present") is False
        and blinding.get("reviewer_must_not_inspect_coordinator_artifacts") is True
    ):
        problems.append(f"{label}: blinding declarations are not the required fail-closed values")
    if not isinstance(packet.get("boundary"), str) or not packet["boundary"].strip():
        problems.append(f"{label}: boundary is missing or empty")
    return problems


def validate_track_template(template: Any, packet_ids: list[str]) -> list[str]:
    problems: list[str] = []
    if not isinstance(template, dict):
        return ["track-a template: not an object"]
    if set(template) != TRACK_TEMPLATE_KEYS:
        problems.append("track-a template: keys differ from the closed schema")
    if template.get("schema") != track_a.SCHEMA_BLINDED_VERDICTS:
        problems.append("track-a template: unsupported schema")
    if template.get("reviewer_id") != "":
        problems.append("track-a template: reviewer_id is pre-filled")
    if template.get("completion_declaration") is not False:
        problems.append("track-a template: completion declaration is pre-filled")
    rows = template.get("packets")
    if not isinstance(rows, list):
        problems.append("track-a template: packets is not a list")
        rows = []
    if [row.get("packet_id") if isinstance(row, dict) else None for row in rows] != packet_ids:
        problems.append("track-a template: packet coverage/order does not match manifest")
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != TRACK_TEMPLATE_ROW_KEYS:
            problems.append(f"track-a template row {index}: keys differ from the closed schema")
            continue
        if row.get("review_duration_seconds") is not None:
            problems.append(f"track-a template row {index}: duration is pre-filled")
        if row.get("defect_reports") != []:
            problems.append(f"track-a template row {index}: defect reports are pre-filled")
        if row.get("notes") != "":
            problems.append(f"track-a template row {index}: notes are pre-filled")
    if not isinstance(template.get("boundary"), str) or not template["boundary"].strip():
        problems.append("track-a template: boundary is missing or empty")
    return problems


def discover_track_a(input_dir: Path, answer_key_path: Path | None, max_file_bytes: int) -> DistributionInput:
    coordinator = input_dir / "coordinator"
    reviewer = input_dir / "reviewer"
    manifest_path = coordinator / "manifest.json"
    answer_path = answer_key_path or (coordinator / "answer-key.json")
    template_path = reviewer / "blinded-verdicts-template.json"
    packets_dir = reviewer / "packets"

    manifest_bytes = require_regular_file(manifest_path, "track-a coordinator manifest", max_file_bytes)
    answer_bytes = require_regular_file(answer_path, "track-a answer key", max_file_bytes)
    template_bytes = require_regular_file(template_path, "track-a blinded verdict template", max_file_bytes)
    manifest = strict_json_object(manifest_bytes, "track-a coordinator manifest")
    answer_key = strict_json_object(answer_bytes, "track-a answer key")
    template = strict_json_object(template_bytes, "track-a blinded verdict template")

    problems: list[str] = []
    problems.extend(f"manifest: {problem}" for problem in track_a.validate_manifest(manifest))
    problems.extend(f"answer key: {problem}" for problem in track_a.validate_answer_key(answer_key))
    problems.extend(track_a.validate_cross_manifest_answer(manifest, answer_key, answer_bytes))
    if problems:
        raise PackagingError("track-a validation failed: " + "; ".join(problems[:12]))

    entries = manifest["packets"]
    packet_ids = [entry["packet_id"] for entry in entries]
    artifact_candidates: list[ArtifactBytes] = []
    packet_docs: list[dict[str, Any]] = []
    for entry in entries:
        packet_path = packets_dir / f"{entry['packet_id']}.json"
        packet_bytes = require_regular_file(packet_path, f"track-a packet {entry['packet_id']}", max_file_bytes)
        packet_doc = strict_json_object(packet_bytes, f"track-a packet {entry['packet_id']}")
        if sha256_bytes(packet_bytes) != entry["packet_sha256"]:
            problems.append(f"packet {entry['packet_id']}: file bytes do not match pinned manifest digest")
        problems.extend(validate_track_packet(packet_doc, entry, f"packet {entry['packet_id']}"))
        packet_docs.append(packet_doc)
        artifact_candidates.append(
            ArtifactBytes(packet_path, f"packets/{entry['packet_id']}.json", packet_bytes, "review_packet")
        )
    problems.extend(validate_track_template(template, packet_ids))

    private_strings: list[tuple[str, str]] = [("salt", str(answer_key.get("salt", "")))]
    for unit in answer_key.get("units", []):
        for row in unit.get("machine_positive_rows", []):
            for key in ("fingerprint", "message", "evidence_tier", "verification_basis"):
                value = row.get(key)
                if isinstance(value, str):
                    private_strings.append((f"machine finding {key}", value))
    triage_path = Path(str(manifest["proof_dir"])) / "triage_verdicts.json"
    triage_bytes = require_regular_file(triage_path, "track-a producer triage input", max_file_bytes)
    if sha256_bytes(triage_bytes) != manifest["triage_verdicts_sha256"]:
        problems.append("track-a producer triage bytes do not match the manifest digest pin")
    else:
        triage = strict_json_object(triage_bytes, "track-a producer triage input")
        for row in triage.get("verdicts", []):
            if not isinstance(row, dict):
                continue
            for key in ("c13_category", "finding_text", "rationale", "root_cause_bucket"):
                value = row.get(key)
                if isinstance(value, str):
                    private_strings.append((f"producer triage {key}", value))
    reviewer_docs = [("track-a template", template)] + [
        (f"track-a packet {doc.get('packet_id', index)}", doc) for index, doc in enumerate(packet_docs)
    ]
    for label, doc in reviewer_docs:
        problems.extend(validate_no_sensitive_keys(doc, label))
        problems.extend(leakage_problems(doc, private_strings, label))

    artifact_candidates.append(
        ArtifactBytes(template_path, "blinded-verdicts-template.json", template_bytes, "empty_verdict_template")
    )

    allowed_relative = {"coordinator/manifest.json", "reviewer/blinded-verdicts-template.json"}
    if answer_path.resolve().is_relative_to(input_dir.resolve()):
        allowed_relative.add(answer_path.resolve().relative_to(input_dir.resolve()).as_posix())
    allowed_relative.update(f"reviewer/packets/{entry['packet_id']}.json" for entry in entries)
    problems.extend(scan_input_tree(input_dir, allowed_relative))

    if problems:
        raise PackagingError("track-a validation failed: " + "; ".join(problems[:20]))

    private = [
        PrivateArtifact(manifest_path, "track-a coordinator manifest"),
        PrivateArtifact(answer_path, "track-a answer key"),
        PrivateArtifact(triage_path, "track-a producer triage input"),
    ]
    details = {
        "packet_count": len(entries),
        "template_schema": track_a.SCHEMA_BLINDED_VERDICTS,
        "manifest_schema": track_a.SCHEMA_MANIFEST,
        "reviewer_layout": "packets/*.json plus blinded-verdicts-template.json",
        "production_gate": "not-applicable",
    }
    return DistributionInput("track-a", tuple(artifact_candidates), tuple(private), details)


def validate_t7_packet(packet: Any, entry: dict[str, Any], label: str, *, require_z3: bool) -> list[str]:
    problems: list[str] = []
    if not isinstance(packet, dict):
        return [f"{label}: packet is not an object"]
    if set(packet) != T7_PACKET_KEYS:
        problems.append(f"{label}: packet keys differ from the closed schema")
    if packet.get("schema") != t7c2.SCHEMA_PACKET:
        problems.append(f"{label}: unsupported packet schema")
    if packet.get("packet_id") != entry.get("packet_id"):
        problems.append(f"{label}: packet id does not match manifest")
    for key in (
        "atom",
        "domain_context",
        "source_snippet",
        "before_contract",
        "after_contract",
        "failure_classification",
        "counterexample_summary",
    ):
        if not isinstance(packet.get(key), str):
            problems.append(f"{label}: {key} is not a string")
    if packet.get("allowed_verdicts") != list(t7c2.VALID_VERDICTS):
        problems.append(f"{label}: allowed verdict list differs from the protocol")
    if not isinstance(packet.get("trust_boundary"), str) or not packet["trust_boundary"].strip():
        problems.append(f"{label}: trust_boundary is missing or empty")
    strength = packet.get("strength_report")
    if not isinstance(strength, dict) or not set(strength).issubset(T7_STRENGTH_KEYS):
        problems.append(f"{label}: strength_report contains unexpected keys")
    else:
        if not {"provenance", "strength_relation", "summary"}.issubset(strength):
            problems.append(f"{label}: strength_report lacks required reviewer-neutral fields")
        if strength.get("provenance") not in {"z3_compare_spec_strength", "rehearsal_handwritten"}:
            problems.append(f"{label}: unknown strength_report provenance")
        if not isinstance(strength.get("summary"), str):
            problems.append(f"{label}: strength_report.summary is not a string")
        if require_z3:
            if strength.get("provenance") != "z3_compare_spec_strength" or not isinstance(strength.get("z3_report"), dict):
                problems.append(f"{label}: production packet lacks embedded verified Z3 evidence")
            elif strength.get("strength_relation") != strength["z3_report"].get("relation"):
                problems.append(f"{label}: strength relation does not match embedded Z3 evidence")
        if "z3_report" in strength and not t7c2._is_valid_z3_strength_report(strength.get("z3_report")):
            problems.append(f"{label}: z3_report is malformed or not closed-world sanitized")
        if require_z3 and strength.get("strength_relation") not in t7c2.VALID_STRENGTH_RELATIONS:
            problems.append(f"{label}: production strength relation is not a valid comparison relation")
    visible_values = {key: packet.get(key, "") for key in t7c2.SEED_REVIEWER_VISIBLE_FIELDS}
    if isinstance(strength, dict) and isinstance(strength.get("summary"), str):
        visible_values["strength_summary"] = strength["summary"]
    problems.extend(f"{label}: {hit}" for hit in t7c2._reviewer_visible_spoiler_hits(visible_values))
    return problems


def validate_t7_template(template: Any, packet_ids: list[str]) -> list[str]:
    problems: list[str] = []
    if not isinstance(template, dict):
        return ["t7c2 template: not an object"]
    if set(template) != T7_TEMPLATE_KEYS:
        problems.append("t7c2 template: keys differ from the closed schema")
    if template.get("schema") != t7c2.SCHEMA_VERDICT_SHEET:
        problems.append("t7c2 template: unsupported schema")
    if template.get("reviewer_id") != "":
        problems.append("t7c2 template: reviewer_id is pre-filled")
    if template.get("reviewer_is_independent_human") is not False:
        problems.append("t7c2 template: independent-human attestation is pre-filled")
    if template.get("not_packet_author_attestation") is not False:
        problems.append("t7c2 template: packet-author attestation is pre-filled")
    rows = template.get("verdicts")
    if not isinstance(rows, list):
        problems.append("t7c2 template: verdicts is not a list")
        rows = []
    if [row.get("packet_id") if isinstance(row, dict) else None for row in rows] != packet_ids:
        problems.append("t7c2 template: packet coverage/order does not match manifest")
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != T7_TEMPLATE_ROW_KEYS:
            problems.append(f"t7c2 template row {index}: keys differ from the closed schema")
            continue
        if row.get("verdict") != "":
            problems.append(f"t7c2 template row {index}: verdict is pre-filled")
        if row.get("duration_seconds") is not None:
            problems.append(f"t7c2 template row {index}: duration is pre-filled")
        if row.get("rationale") != "":
            problems.append(f"t7c2 template row {index}: rationale is pre-filled")
        if row.get("external_reference") is not None:
            problems.append(f"t7c2 template row {index}: external reference is pre-filled")
    return problems


def validate_t7_manifest_shape(manifest: Any) -> list[str]:
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["t7c2 manifest: not an object"]
    if not set(manifest).issubset(T7_MANIFEST_KEYS):
        problems.append("t7c2 manifest: unexpected keys")
    required = T7_MANIFEST_KEYS - {"cohort_file_sha256"}
    if not required.issubset(manifest):
        problems.append("t7c2 manifest: missing required keys")
    if manifest.get("schema") != t7c2.SCHEMA_MANIFEST:
        problems.append("t7c2 manifest: unsupported schema")
    if manifest.get("preregistration") != t7c2.PREREGISTRATION_DOC:
        problems.append("t7c2 manifest: preregistration path differs from the canonical document")
    if manifest.get("t7_c2_status") != "not-measurable":
        problems.append("t7c2 manifest: packet generation must not claim a measured status")
    if manifest.get("cohort_source") not in {"builtin_rehearsal_fixture", "external_cohort_file"}:
        problems.append("t7c2 manifest: unknown cohort source")
    if not isinstance(manifest.get("rehearsal_only"), bool):
        problems.append("t7c2 manifest: rehearsal_only is not a boolean")
    if not isinstance(manifest.get("z3_strength_reports_verified"), bool):
        problems.append("t7c2 manifest: z3_strength_reports_verified is not a boolean")
    if not isinstance(manifest.get("status_note"), str) or not manifest["status_note"].strip():
        problems.append("t7c2 manifest: status_note is missing or empty")
    if type(manifest.get("minimum_required_cohort_size")) is not int or manifest["minimum_required_cohort_size"] <= 0:
        problems.append("t7c2 manifest: minimum_required_cohort_size is not a positive integer")
    packets = manifest.get("packets")
    if not isinstance(packets, list) or not packets:
        problems.append("t7c2 manifest: packets must be a non-empty list")
        packets = []
    if type(manifest.get("cohort_size")) is not int or manifest.get("cohort_size") != len(packets):
        problems.append("t7c2 manifest: cohort_size does not match packet entries")
    if not isinstance(manifest.get("answer_key_sha256"), str) or not SHA256_RE.fullmatch(manifest.get("answer_key_sha256", "")):
        problems.append("t7c2 manifest: answer_key_sha256 is not a lowercase sha256 digest")
    cohort_file_sha = manifest.get("cohort_file_sha256")
    if cohort_file_sha is not None and (not isinstance(cohort_file_sha, str) or not SHA256_RE.fullmatch(cohort_file_sha)):
        problems.append("t7c2 manifest: cohort_file_sha256 is not a lowercase sha256 digest")
    z3_entry_flags: list[bool] = []
    for index, entry in enumerate(packets):
        if not isinstance(entry, dict) or set(entry) != T7_MANIFEST_PACKET_KEYS:
            problems.append(f"t7c2 manifest packet entry {index}: keys differ from the closed schema")
            continue
        packet_id = entry.get("packet_id")
        if not isinstance(packet_id, str) or not T7_PACKET_ID_RE.fullmatch(packet_id):
            problems.append(f"t7c2 manifest packet entry {index}: malformed packet_id")
        if entry.get("file") != f"packets/{packet_id}.json":
            problems.append(f"t7c2 manifest packet entry {index}: file is not canonical packets/<packet-id>.json")
        if not isinstance(entry.get("sha256"), str) or not SHA256_RE.fullmatch(entry.get("sha256", "")):
            problems.append(f"t7c2 manifest packet entry {index}: sha256 is not a lowercase digest")
        if not isinstance(entry.get("z3_strength_report_verified"), bool):
            problems.append(f"t7c2 manifest packet entry {index}: z3 flag is not boolean")
        else:
            z3_entry_flags.append(entry["z3_strength_report_verified"])
    packet_ids = [entry.get("packet_id") for entry in packets if isinstance(entry, dict)]
    if all(isinstance(packet_id, str) for packet_id in packet_ids) and packet_ids != sorted(packet_ids):
        problems.append("t7c2 manifest: packet entries are not ordered by blinded packet id")
    if z3_entry_flags and all(z3_entry_flags) != manifest.get("z3_strength_reports_verified"):
        problems.append("t7c2 manifest: aggregate Z3 flag disagrees with per-packet flags")
    if manifest.get("rehearsal_only") is True and manifest.get("cohort_source") != "builtin_rehearsal_fixture":
        problems.append("t7c2 manifest: rehearsal bundle must use the builtin rehearsal source")
    if manifest.get("rehearsal_only") is False and manifest.get("cohort_source") != "external_cohort_file":
        problems.append("t7c2 manifest: production bundle must use an external cohort file")
    return problems


def validate_t7_answer_key_shape(answer_key: Any) -> list[str]:
    problems: list[str] = []
    if not isinstance(answer_key, dict):
        return ["t7c2 answer key: not an object"]
    if set(answer_key) != T7_ANSWER_KEYS:
        problems.append("t7c2 answer key: keys differ from the closed schema")
    if answer_key.get("schema") != t7c2.SCHEMA_ANSWER_KEY:
        problems.append("t7c2 answer key: unsupported schema")
    if answer_key.get("preregistration") != t7c2.PREREGISTRATION_DOC:
        problems.append("t7c2 answer key: preregistration path differs from the canonical document")
    if answer_key.get("cohort_source") not in {"builtin_rehearsal_fixture", "external_cohort_file"}:
        problems.append("t7c2 answer key: unknown cohort source")
    if not isinstance(answer_key.get("rehearsal_only"), bool):
        problems.append("t7c2 answer key: rehearsal_only is not a boolean")
    salt = answer_key.get("salt")
    if not isinstance(salt, str) or not salt:
        problems.append("t7c2 answer key: salt is missing or not a string")
    elif answer_key.get("rehearsal_only") is False and not T7_PRODUCTION_SALT_RE.fullmatch(salt):
        problems.append("t7c2 answer key: production salt is not lowercase hex of at least 32 characters")
    entries = answer_key.get("entries")
    if not isinstance(entries, list) or not entries:
        problems.append("t7c2 answer key: entries must be a non-empty list")
        return problems
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != T7_ANSWER_ENTRY_KEYS:
            problems.append(f"t7c2 answer key entry {index}: keys differ from the closed schema")
            continue
        packet_id = entry.get("packet_id")
        if not isinstance(packet_id, str) or not T7_PACKET_ID_RE.fullmatch(packet_id):
            problems.append(f"t7c2 answer key entry {index}: malformed packet_id")
        elif packet_id in seen:
            problems.append(f"t7c2 answer key entry {index}: duplicate packet_id")
        else:
            seen.add(packet_id)
        if not isinstance(entry.get("case_key"), str) or not T7_CASE_KEY_RE.fullmatch(entry.get("case_key", "")):
            problems.append(f"t7c2 answer key entry {index}: malformed case_key")
        if not isinstance(entry.get("category"), str) or not entry["category"].strip():
            problems.append(f"t7c2 answer key entry {index}: category is missing or empty")
        if entry.get("expected_verdict") not in t7c2.VALID_EXPECTED_VERDICTS:
            problems.append(f"t7c2 answer key entry {index}: invalid expected verdict")
        if not isinstance(entry.get("auto_provisional_eligible"), bool):
            problems.append(f"t7c2 answer key entry {index}: auto_provisional_eligible is not boolean")
        if not isinstance(entry.get("reference_rationale"), str) or not entry["reference_rationale"].strip():
            problems.append(f"t7c2 answer key entry {index}: reference rationale is missing or empty")
    return problems


def discover_t7c2(
    input_dir: Path,
    answer_key_path: Path | None,
    max_file_bytes: int,
    allow_rehearsal: bool,
) -> DistributionInput:
    manifest_path = input_dir / "packets_manifest.json"
    template_path = input_dir / "verdict_sheet_template.json"
    packets_dir = input_dir / "packets"
    answer_path = answer_key_path or (input_dir / "answer_key_DO_NOT_SHARE_WITH_REVIEWERS.json")

    manifest_bytes = require_regular_file(manifest_path, "t7c2 packets manifest", max_file_bytes)
    answer_bytes = require_regular_file(answer_path, "t7c2 answer key", max_file_bytes)
    template_bytes = require_regular_file(template_path, "t7c2 verdict template", max_file_bytes)
    manifest = strict_json_object(manifest_bytes, "t7c2 packets manifest")
    answer_key = strict_json_object(answer_bytes, "t7c2 answer key")
    template = strict_json_object(template_bytes, "t7c2 verdict template")

    problems = validate_t7_manifest_shape(manifest)
    problems.extend(validate_t7_answer_key_shape(answer_key))
    if sha256_bytes(answer_bytes) != manifest.get("answer_key_sha256"):
        problems.append("t7c2 answer key bytes do not match manifest answer_key_sha256")
    if answer_key.get("rehearsal_only") != manifest.get("rehearsal_only"):
        problems.append("t7c2 answer key/manifest rehearsal flags disagree")
    if answer_key.get("cohort_source") != manifest.get("cohort_source"):
        problems.append("t7c2 answer key/manifest cohort sources disagree")
    if manifest.get("rehearsal_only") is True or manifest.get("z3_strength_reports_verified") is not True:
        if not allow_rehearsal:
            problems.append(
                "t7c2 bundle is rehearsal-only or lacks verified Z3 evidence; pass --allow-rehearsal only for fixture validation"
            )
    if problems:
        raise PackagingError("t7c2 validation failed: " + "; ".join(problems[:12]))

    entries = manifest["packets"]
    packet_ids = [entry.get("packet_id") for entry in entries if isinstance(entry, dict)]
    if len(packet_ids) != len(entries) or len(set(packet_ids)) != len(packet_ids):
        raise PackagingError("t7c2 validation failed: packet ids are missing or duplicated")
    key_packet_ids = [entry.get("packet_id") for entry in answer_key.get("entries", []) if isinstance(entry, dict)]
    if key_packet_ids != packet_ids:
        problems.append("t7c2 answer key packet coverage/order does not match manifest")

    artifact_candidates: list[ArtifactBytes] = []
    packet_docs: list[dict[str, Any]] = []
    for entry in entries:
        rel_file = entry.get("file")
        expected_rel = f"packets/{entry['packet_id']}.json"
        if rel_file != expected_rel:
            problems.append(f"t7c2 packet {entry.get('packet_id')}: manifest file is not canonical {expected_rel}")
            continue
        packet_path = input_dir / rel_file
        packet_bytes = require_regular_file(packet_path, f"t7c2 packet {entry['packet_id']}", max_file_bytes)
        packet_doc = strict_json_object(packet_bytes, f"t7c2 packet {entry['packet_id']}")
        if sha256_bytes(packet_bytes) != entry.get("sha256"):
            problems.append(f"t7c2 packet {entry['packet_id']}: file bytes do not match pinned manifest digest")
        require_z3 = manifest.get("rehearsal_only") is False
        problems.extend(validate_t7_packet(packet_doc, entry, f"t7c2 packet {entry['packet_id']}", require_z3=require_z3))
        packet_docs.append(packet_doc)
        artifact_candidates.append(ArtifactBytes(packet_path, expected_rel, packet_bytes, "review_packet"))
    problems.extend(validate_t7_template(template, packet_ids))

    private_strings: list[tuple[str, str]] = [("salt", str(answer_key.get("salt", "")))]
    for entry in answer_key.get("entries", []):
        # Category names are not scanned as exact strings: the canonical schema
        # intentionally exposes failure_classification text, which may use the
        # same domain vocabulary. The category key itself remains forbidden and
        # closed-world packet validation prevents structural disclosure.
        for key in ("case_key", "reference_rationale"):
            value = entry.get(key)
            if isinstance(value, str):
                private_strings.append((key, value))
    reviewer_docs = [("t7c2 template", template)] + [
        (f"t7c2 packet {doc.get('packet_id', index)}", doc) for index, doc in enumerate(packet_docs)
    ]
    for label, doc in reviewer_docs:
        problems.extend(validate_no_sensitive_keys(doc, label))
        problems.extend(leakage_problems(doc, private_strings, label))

    artifact_candidates.append(ArtifactBytes(template_path, "verdict_sheet_template.json", template_bytes, "empty_verdict_template"))

    allowed_relative = {"packets_manifest.json", "verdict_sheet_template.json"}
    if answer_path.resolve().is_relative_to(input_dir.resolve()):
        allowed_relative.add(answer_path.resolve().relative_to(input_dir.resolve()).as_posix())
    allowed_relative.update(f"packets/{entry['packet_id']}.json" for entry in entries)
    problems.extend(scan_input_tree(input_dir, allowed_relative))

    if problems:
        raise PackagingError("t7c2 validation failed: " + "; ".join(problems[:20]))

    private = [
        PrivateArtifact(manifest_path, "t7c2 packets manifest"),
        PrivateArtifact(answer_path, "t7c2 answer key"),
    ]
    details = {
        "packet_count": len(entries),
        "template_schema": t7c2.SCHEMA_VERDICT_SHEET,
        "manifest_schema": t7c2.SCHEMA_MANIFEST,
        "reviewer_layout": "packets/*.json plus verdict_sheet_template.json",
        "rehearsal_only": manifest.get("rehearsal_only"),
        "z3_strength_reports_verified": manifest.get("z3_strength_reports_verified"),
        "production_gate": "fixture-allowed" if allow_rehearsal else "production-required",
    }
    return DistributionInput("t7c2", tuple(artifact_candidates), tuple(private), details)


def private_inventory_entries(private_artifacts: tuple[PrivateArtifact, ...], input_dir: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    input_resolved = input_dir.resolve()
    for private in private_artifacts:
        if private.path.is_symlink() or not private.path.is_file():
            raise PackagingError(f"{private.label}: private artifact is missing or is a symlink")
        digest = hashlib.sha256()
        size = 0
        with private.path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        entry: dict[str, Any] = {
            "artifact": private.label,
            "file_name": private.path.name,
            "bytes": size,
            "sha256": digest.hexdigest(),
        }
        resolved = private.path.resolve()
        if resolved.is_relative_to(input_resolved):
            entry["input_relative_path"] = resolved.relative_to(input_resolved).as_posix()
        entries.append(entry)
    return entries


def write_deterministic_zip(artifacts: tuple[ArtifactBytes, ...], output_zip: Path) -> None:
    ordered = sorted(artifacts, key=lambda artifact: artifact.arcname)
    arcnames = [artifact.arcname for artifact in ordered]
    if len(set(arcnames)) != len(arcnames):
        raise PackagingError("duplicate zip member path in closed layout")
    for arcname in arcnames:
        validate_arcname(arcname)
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.comment = b""
        for artifact in ordered:
            info = zipfile.ZipInfo(artifact.arcname, date_time=FIXED_ZIP_DATETIME)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 0
            info.external_attr = 0o444 << 16
            info.extra = b""
            info.comment = b""
            archive.writestr(info, artifact.data)
    # canonical atomic replace: the deterministic bytes land atomically —
    # never a partial zip target, symlink target/parents refused, existing
    # --overwrite semantics preserved
    evidence_containment.atomic_replace_bytes(output_zip, buffer.getvalue())


def script_sha256() -> str:
    return sha256_file(Path(__file__).resolve())


def package_distribution(args: argparse.Namespace) -> int:
    input_dir = Path(args.input_dir)
    output_zip = Path(args.output_zip)
    report_path = Path(args.report_out)
    inventory_path = Path(args.private_inventory_out) if args.private_inventory_out else None
    answer_key_path = Path(args.answer_key) if args.answer_key else None
    max_file_bytes = int(args.max_file_bytes)

    if input_dir.is_symlink() or not input_dir.is_dir():
        raise PackagingError("input directory is missing or is a symlink")
    if max_file_bytes <= 0:
        raise PackagingError("--max-file-bytes must be positive")
    check_output_path(output_zip, "reviewer zip", bool(args.overwrite))
    check_output_path(report_path, "package report", bool(args.overwrite))
    if inventory_path is not None:
        check_output_path(inventory_path, "private inventory", bool(args.overwrite))

    if args.workflow == "track-a":
        distribution = discover_track_a(input_dir, answer_key_path, max_file_bytes)
    elif args.workflow == "t7c2":
        distribution = discover_t7c2(input_dir, answer_key_path, max_file_bytes, bool(args.allow_rehearsal))
    else:
        raise PackagingError(f"unsupported workflow {args.workflow!r}")

    extra_private = tuple(
        PrivateArtifact(Path(value), f"coordinator-supplied private artifact {index + 1}")
        for index, value in enumerate(args.private_artifact or [])
    )
    private = distribution.private_artifacts + extra_private
    inventory_entries = private_inventory_entries(private, input_dir)

    inventory_info: dict[str, Any] | None = None
    if inventory_path is not None:
        inventory_doc = {
            "schema": SCHEMA_PRIVATE_INVENTORY,
            "workflow": distribution.workflow,
            "boundary": (
                "Digest inventory only. Private artifact bytes are not embedded and must not be committed or distributed."
            ),
            "excluded_private_artifacts": inventory_entries,
        }
        inventory_bytes = canonical_json_bytes(inventory_doc)
        write_owner_only_bytes(inventory_path, inventory_bytes)
        inventory_info = {
            "file_name": inventory_path.name,
            "bytes": len(inventory_bytes),
            "sha256": sha256_bytes(inventory_bytes),
            "artifact_count": len(inventory_entries),
        }

    write_deterministic_zip(distribution.artifacts, output_zip)
    zip_bytes = output_zip.read_bytes()
    report = {
        "schema": SCHEMA_REPORT,
        "workflow": distribution.workflow,
        "status": "validated",
        "packager_script_sha256": script_sha256(),
        "boundary": (
            "The zip contains only schema-validated blinded reviewer packets and an empty verdict template. "
            "Validation does not create human judgment and does not prove that operational blinding was honestly maintained."
        ),
        "workflow_details": distribution.details,
        "zip": {
            "file_name": output_zip.name,
            "sha256": sha256_bytes(zip_bytes),
            "bytes": len(zip_bytes),
            "file_count": len(distribution.artifacts),
            "compression": "stored",
            "member_metadata": "fixed-1980-01-01T00:00:00Z, create_system=0, mode=0444, no comments/extra fields",
        },
        "files": [
            {
                "path": artifact.arcname,
                "role": artifact.role,
                "bytes": len(artifact.data),
                "sha256": artifact.sha256,
            }
            for artifact in sorted(distribution.artifacts, key=lambda item: item.arcname)
        ],
        "validation": {
            "strict_json_parse": "passed",
            "closed_world_schema_and_key_scan": "passed",
            "private_string_leakage_scan": "passed",
            "input_tree_closed_layout_scan": "passed",
            "symlink_path_traversal_absolute_path_policy": "passed",
            "empty_human_judgment_template": "passed",
        },
        "private_inventory": inventory_info,
    }
    report_bytes = canonical_json_bytes(report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_containment.atomic_replace_bytes(report_path, report_bytes)
    print(
        json.dumps(
            {
                "status": "validated",
                "workflow": distribution.workflow,
                "zip_sha256": sha256_bytes(zip_bytes),
                "zip_bytes": len(zip_bytes),
                "file_count": len(distribution.artifacts),
            },
            sort_keys=True,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    package = subparsers.add_parser("package", help="validate and package a reviewer-safe blinded distribution zip")
    package.add_argument("--workflow", choices=("track-a", "t7c2"), required=True)
    package.add_argument("--input-dir", required=True, help="workflow output directory containing generated packets")
    package.add_argument("--answer-key", help="private answer-key path when it is outside the default workflow layout")
    package.add_argument("--output-zip", required=True)
    package.add_argument("--report-out", required=True)
    package.add_argument("--private-inventory-out", help="optional owner-only digest inventory of excluded private artifacts")
    package.add_argument(
        "--private-artifact",
        action="append",
        default=[],
        help="additional private artifact to include in the digest inventory; bytes are never copied",
    )
    package.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES)
    package.add_argument("--allow-rehearsal", action="store_true", help="allow T7 C2 rehearsal fixtures; never use for measurement distribution")
    package.add_argument("--overwrite", action="store_true")
    package.set_defaults(handler=package_distribution)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except PackagingError as exc:
        print(f"reviewer distribution packaging failed: {exc}", file=sys.stderr)
        return 2
    except RecursionError:
        print("reviewer distribution packaging failed: JSON nesting exceeds the parser recursion limit", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"reviewer distribution packaging failed: filesystem error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
